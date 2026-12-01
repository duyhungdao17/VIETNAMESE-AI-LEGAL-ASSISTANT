from hashlib import sha256

import pytest

from legal_assistant.corpus.chunking import chunk_document
from legal_assistant.corpus.normalize import LegalTable, LegalUnit, NormalizedDocument
from legal_assistant.corpus.structural_metrics import measure_structure


def fixture():
    text = 'Article 1\n1. text\nfooter'
    units = [
        LegalUnit(kind='article', label='1', text='Article 1', start=0, end=9, article='1', citation_verified=True),
        LegalUnit(kind='clause', label='1', text='1. text', start=10, end=17, article='1', clause='1', citation_verified=True),
        LegalUnit(kind='text', text='footer', start=18, end=24),
    ]
    doc = NormalizedDocument(document_id='doc', source_url='https://example.org', source_hash='raw', source_text=text, units=units)
    ref = {'schema_version': 'source-reference-v1', 'annotation_origin': 'agent_source_audited', 'human_reviewed': False, 'baseline_manifest_sha256': 'manifest', 'documents': [{
        'document_id': 'doc', 'stratum': 'easy', 'source_hash': 'raw', 'source_text_sha256': sha256(text.encode()).hexdigest(),
        'units': [dict(u.model_dump(), scope_kind='body') for u in units], 'tables': [],
    }]}
    return doc, ref


def test_perfect_structure_and_empty_metrics_are_undefined():
    doc, ref = fixture()
    report = measure_structure([doc], {'doc': chunk_document(doc)}, ref)
    metrics = report['aggregate']
    assert metrics['heading_boundaries']['f1'] == 1
    assert metrics['host_hierarchy'] == {'numerator': 2, 'denominator': 2, 'value': 1}
    assert metrics['quote_scope']['value'] is None
    assert metrics['table_facts']['precision'] is None
    assert metrics['table_facts']['recall'] is None
    assert metrics['legal_character_coverage']['value'] == 1


def test_missing_heading_and_wrong_full_parent_path_count_as_errors():
    doc, ref = fixture()
    doc.units[1] = doc.units[1].model_copy(update={'kind': 'text', 'article': '2'})
    metrics = measure_structure([doc], {'doc': chunk_document(doc)}, ref)['aggregate']
    assert metrics['heading_boundaries']['recall'] == .5
    assert metrics['host_hierarchy']['value'] == .5


@pytest.mark.parametrize('corruption', ['hash', 'text', 'duplicate', 'span', 'missing'])
def test_reference_validation(corruption):
    doc, ref = fixture()
    entry = ref['documents'][0]
    if corruption == 'hash':
        entry['source_hash'] = 'bad'
    elif corruption == 'text':
        entry['source_text_sha256'] = 'bad'
    elif corruption == 'duplicate':
        ref['documents'].append(entry)
    elif corruption == 'span':
        entry['units'][0]['end'] = 1000
    else:
        ref['documents'] = []
    with pytest.raises(ValueError):
        measure_structure([doc], {'doc': chunk_document(doc)}, ref)


def test_invalid_chunk_text_and_provenance_are_rejected():
    doc, ref = fixture()
    chunks = chunk_document(doc)
    for updates in ({'content': 'fake'}, {'source_hash': 'other'}):
        bad = [chunks[0].model_copy(update=updates), *chunks[1:]]
        with pytest.raises(ValueError):
            measure_structure([doc], {'doc': bad}, ref)


def test_no_predictions_never_get_perfect_score():
    doc, ref = fixture()
    doc.units = []
    metrics = measure_structure([doc], {'doc': []}, ref)['aggregate']
    assert metrics['heading_boundaries']['precision'] is None
    assert metrics['heading_boundaries']['recall'] == 0
    assert metrics['heading_boundaries']['f1'] == 0
    assert metrics['host_hierarchy']['value'] == 0
    assert metrics['legal_character_coverage']['value'] == 0


def test_gold_table_without_predictions_has_zero_fact_recall():
    doc, ref = fixture()
    ref['documents'][0]['tables'] = [{'table_index': 0, 'source_start': 10, 'source_end': 17, 'kind': 'data', 'article': '1', 'clause': '1', 'point': None, 'facts': [{'key': 'rate', 'value': '1,20'}]}]
    metrics = measure_structure([doc], {'doc': chunk_document(doc)}, ref)['aggregate']
    assert metrics['table_facts']['precision'] is None
    assert metrics['table_facts']['recall'] == 0
    assert metrics['table_parent']['value'] == 0


def test_quote_scope_is_separate_from_outer_heading_boundaries():
    doc, ref = fixture()
    ref['documents'][0]['units'][1]['scope_kind'] = 'quote'
    before = measure_structure([doc], {'doc': chunk_document(doc)}, ref)['aggregate']
    assert before['quote_scope']['value'] == 0
    assert before['quote_heading_boundaries']['recall'] == 0
    assert before['heading_boundaries']['precision'] == .5
    doc.units[1] = doc.units[1].model_copy(update={'scope_kind': 'quote'})
    after = measure_structure([doc], {'doc': chunk_document(doc)}, ref)['aggregate']
    assert after['quote_scope']['value'] == 1
    assert after['quote_heading_boundaries']['f1'] == 1
    assert after['heading_boundaries']['f1'] == 1


def test_table_facts_require_exact_value_and_parent_requires_exact_span():
    doc, ref = fixture()
    table = {'table_index': 0, 'source_start': 10, 'source_end': 17, 'kind': 'data', 'article': '1', 'clause': '1', 'point': None, 'facts': [{'key': 'rate', 'value': '1,20'}]}
    ref['documents'][0]['tables'] = [table]
    doc = doc.model_copy(update={'tables': [dict(table, facts=[{'key': 'rate', 'value': '1.20'}])]})
    metrics = measure_structure([doc], {'doc': chunk_document(doc)}, ref)['aggregate']
    assert metrics['table_parent']['value'] == 1
    assert metrics['table_facts']['f1'] == 0
    doc = doc.model_copy(update={'tables': [table]})
    assert measure_structure([doc], {'doc': chunk_document(doc)}, ref)['aggregate']['table_facts']['f1'] == 1
    doc = doc.model_copy(update={'tables': [dict(table, source_start=11)]})
    assert measure_structure([doc], {'doc': chunk_document(doc)}, ref)['aggregate']['table_parent']['value'] == 0


def test_micro_aggregation_sums_counts_and_keeps_empty_stratum_undefined():
    doc, ref = fixture()
    doc2 = doc.model_copy(update={'document_id': 'second', 'units': []})
    ref['documents'].append(dict(ref['documents'][0], document_id='second', stratum='amendment'))
    report = measure_structure([doc, doc2], {'doc': chunk_document(doc), 'second': []}, ref)
    assert report['aggregate']['host_hierarchy'] == {'numerator': 2, 'denominator': 4, 'value': .5}
    assert report['per_stratum']['easy']['host_hierarchy']['value'] == 1
    assert report['per_stratum']['amendment']['host_hierarchy']['value'] == 0
    assert report['per_stratum']['table']['host_hierarchy']['value'] is None


def test_actual_table_model_start_end_offsets_are_supported():
    doc, ref = fixture()
    table = LegalTable(table_id='t', start=10, end=17, kind='data', article='1', clause='1', facts=[{'key': 'rate', 'value': '1,20'}])
    doc.tables = [table]
    ref['documents'][0]['tables'] = [dict(table.model_dump(), table_index=0, source_start=10, source_end=17)]
    metrics = measure_structure([doc], {'doc': chunk_document(doc)}, ref)['aggregate']
    assert metrics['table_parent']['value'] == 1
    assert metrics['table_facts']['f1'] == 1


def test_invalid_predicted_unit_span_cannot_cover_reference():
    doc, ref = fixture()
    doc.units[0] = doc.units[0].model_copy(update={'end': 1000})
    with pytest.raises(ValueError, match='predicted unit'):
        measure_structure([doc], {'doc': []}, ref)


def test_quoted_hierarchy_requires_local_article_even_with_correct_host_and_scope():
    doc, ref = fixture()
    gold = ref['documents'][0]['units'][1]
    gold.update(scope_kind='quote', quoted_path={'article': '7', 'clause': '1'})
    doc.units[1] = doc.units[1].model_copy(update={'scope_kind': 'quote', 'quoted_path': {'clause': '1'}})
    report = measure_structure([doc], {'doc': chunk_document(doc)}, ref)
    assert report['aggregate']['host_hierarchy']['value'] == 1
    assert report['aggregate']['quote_scope']['value'] == 1
    assert report['aggregate']['quoted_hierarchy'] == {'numerator': 0, 'denominator': 1, 'value': 0}
    doc.units[1] = doc.units[1].model_copy(update={'quoted_path': {'article': '7', 'clause': '1', 'point': None}})
    report = measure_structure([doc], {'doc': []}, ref)
    assert report['aggregate']['quoted_hierarchy']['value'] == 1
    assert report['per_stratum']['easy']['quoted_hierarchy']['value'] == 1
    assert report['per_stratum']['amendment']['quoted_hierarchy']['value'] is None


def test_quoted_hierarchy_requires_quote_scope_and_all_covering_units_to_match():
    doc, ref = fixture()
    gold = ref['documents'][0]['units'][1]
    gold.update(scope_kind='quote', quoted_path={'clause': '1', 'article': None, 'point': None})
    doc.units[1] = doc.units[1].model_copy(update={'quoted_path': {'clause': '1'}})
    assert measure_structure([doc], {'doc': []}, ref)['aggregate']['quoted_hierarchy']['value'] == 0
    doc.units[1] = doc.units[1].model_copy(update={'scope_kind': 'quote'})
    assert measure_structure([doc], {'doc': []}, ref)['aggregate']['quoted_hierarchy']['value'] == 1
    original = doc.units[1]
    doc.units[1:2] = [original.model_copy(update={'end': 12}), original.model_copy(update={'start': 12, 'quoted_path': {'clause': '2'}})]
    assert measure_structure([doc], {'doc': []}, ref)['aggregate']['quoted_hierarchy']['value'] == 0
