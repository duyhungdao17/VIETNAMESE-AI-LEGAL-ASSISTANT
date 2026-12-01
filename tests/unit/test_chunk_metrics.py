import json
import math
from hashlib import sha256
from pathlib import Path

import pytest

from legal_assistant.corpus.chunking import chunk_document
from legal_assistant.corpus.evaluation import GoldCase, GoldEvidence, _baseline_chunks, _ndcg_from_ranks, evaluate_variants
from legal_assistant.corpus.normalize import LegalUnit, normalize_document


def _pilot(tmp_path: Path):
    doc = normalize_document('doc', 'https://example.org/doc', 'source-hash', {'documentContent': {'content': '<p>Điều 1. Scope</p><p>1. banana banana banana</p><p>2. unrelated words</p>'}})
    (tmp_path / 'documents.jsonl').write_text(doc.model_dump_json() + '\n', encoding='utf-8')
    (tmp_path / 'chunks.jsonl').write_text('\n'.join(c.model_dump_json() for c in chunk_document(doc)), encoding='utf-8')
    (tmp_path / 'pilot_manifest.json').write_text(json.dumps({'max_chars': 1800}), encoding='utf-8')
    start = doc.source_text.index('banana')
    evidence = GoldEvidence(document_id='doc', start=start, end=start + 6, article='1', clause='1')
    return doc, evidence


def test_ndcg_counts_relevant_chunks_missing_from_results():
    assert _ndcg_from_ranks([1], relevant_count=2, top_k=5) == pytest.approx(1 / (1 + 1 / math.log2(3)))


def test_evaluation_ndcg_includes_relevant_corpus_chunks_with_no_query_match(tmp_path):
    _, evidence = _pilot(tmp_path)
    path = tmp_path / 'chunks.jsonl'
    chunks = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
    relevant = next(c for c in chunks if c['clause'] == '1')
    chunks.append(dict(relevant, chunk_id='extra-relevant', embed_text='no matching terms'))
    path.write_text('\n'.join(json.dumps(c) for c in chunks), encoding='utf-8')
    result = evaluate_variants(tmp_path, [GoldCase(query='banana', split='test', evidence=[evidence])], top_k=5)
    assert result['hierarchy']['ndcg'] == pytest.approx(1 / (1 + 1 / math.log2(3)))


def test_article_baseline_keeps_repeated_article_scopes_separate():
    doc = normalize_document('doc', 'https://example.org/doc', 'hash', {'documentContent': {'content': '<p>Chương I</p><p>Điều 1. First</p><p>1. alpha</p><p>Chương II</p><p>Điều 1. Second</p><p>1. beta</p>'}})
    # Supply verified scopes explicitly: conservative normalization may abstain on repeated numbers.
    second_start = doc.source_text.index('Điều 1. Second')
    doc.units = [
        LegalUnit(kind='article', text='first', start=doc.source_text.index('Điều 1. First'), end=doc.source_text.index('\nChương II'), chapter='I', article='1', citation_verified=True),
        LegalUnit(kind='chapter', text='Chương II', start=doc.source_text.index('Chương II'), end=second_start - 1, chapter='II'),
        LegalUnit(kind='article', text='second', start=second_start, end=len(doc.source_text), chapter='II', article='1', citation_verified=True),
    ]
    chunks = _baseline_chunks(doc, 'article', 1800)
    assert len(chunks) == 2
    assert all('Chương II' not in c.content for c in chunks)
    assert 'alpha' in chunks[0].content and 'beta' not in chunks[0].content


def test_token_metrics_use_positions_and_budget_is_independent_of_top_k(tmp_path):
    _, evidence = _pilot(tmp_path)
    gold = [GoldCase(query='banana', split='test', evidence=[evidence])]
    report = evaluate_variants(tmp_path, gold, top_k=5, context_token_budget=2000)
    hierarchy = report['hierarchy']
    assert hierarchy['token_recall'] == 1
    assert hierarchy['token_precision'] == pytest.approx(1 / 4)
    assert hierarchy['token_iou'] == pytest.approx(1 / 4)
    assert hierarchy['hit_rate_at_5'] == 1
    assert hierarchy['runtime']['retriever'] == 'BM25'
    assert hierarchy['runtime']['context_token_budget'] == 2000
    assert hierarchy['per_query'][0]['budget_tokens_used'] <= 2000
    assert hierarchy['metric_definitions']['token_precision']
    assert hierarchy['recall_at_5'] == 1


def test_budget_can_stop_before_relevant_content(tmp_path):
    _, evidence = _pilot(tmp_path)
    report = evaluate_variants(tmp_path, [GoldCase(query='banana', split='test', evidence=[evidence])], context_token_budget=1)
    assert report['hierarchy']['token_recall'] == 0
    assert report['hierarchy']['per_query'][0]['budget_tokens_used'] <= 1


def test_human_reviewed_mode_requires_review_and_source_hash(tmp_path):
    doc, evidence = _pilot(tmp_path)
    gold = [GoldCase(query='banana', split='test', evidence=[evidence])]
    with pytest.raises(ValueError, match='human-reviewed'):
        evaluate_variants(tmp_path, gold, require_human_reviewed=True)
    reviewed = evidence.model_copy(update={'human_reviewed': True, 'source_hash': doc.source_hash})
    report = evaluate_variants(tmp_path, [gold[0].model_copy(update={'evidence': [reviewed]})], require_human_reviewed=True)
    assert report['hierarchy']['token_recall'] == 1
    wrong_hash = reviewed.model_copy(update={'source_hash': 'changed'})
    with pytest.raises(ValueError, match='human-reviewed'):
        evaluate_variants(tmp_path, [gold[0].model_copy(update={'evidence': [wrong_hash]})], require_human_reviewed=True)


def test_reviewed_evidence_does_not_require_parser_labels(tmp_path):
    doc, evidence = _pilot(tmp_path)
    reviewed = evidence.model_copy(update={'human_reviewed': True, 'source_hash': doc.source_hash, 'article': 'human-corrected'})
    gold = [GoldCase(query='banana', split='test', evidence=[reviewed])]
    assert evaluate_variants(tmp_path, gold, require_human_reviewed=True)['hierarchy']['token_recall'] == 1
    outside = reviewed.model_copy(update={'end': len(doc.source_text) + 1})
    with pytest.raises(ValueError, match='unresolvable'):
        evaluate_variants(tmp_path, [gold[0].model_copy(update={'evidence': [outside]})], require_human_reviewed=True)


def test_budget_rankings_continue_past_top_k_and_deduplicate_gold(tmp_path):
    content = '<p>Điều 1. Scope</p>' + ''.join(f'<p>{i}. banana rule {i}</p>' for i in range(1, 8))
    doc = normalize_document('doc', 'https://example.org/doc', 'source-hash', {'documentContent': {'content': content}})
    (tmp_path / 'documents.jsonl').write_text(doc.model_dump_json() + '\n', encoding='utf-8')
    (tmp_path / 'chunks.jsonl').write_text('\n'.join(c.model_dump_json() for c in chunk_document(doc)), encoding='utf-8')
    (tmp_path / 'pilot_manifest.json').write_text(json.dumps({'max_chars': 1800}), encoding='utf-8')
    start = doc.source_text.index('banana')
    evidence = GoldEvidence(document_id='doc', start=start, end=start + 6, article='1', clause='1')
    gold = [GoldCase(query='banana', split='test', evidence=[evidence, evidence])]
    small = evaluate_variants(tmp_path, gold, top_k=1)['hierarchy']
    larger = evaluate_variants(tmp_path, gold, top_k=5)['hierarchy']
    assert len(small['per_query'][0]['ranked_chunk_ids']) == 1
    assert len(small['per_query'][0]['budget_source_spans']) == 7
    assert small['token_recall'] == larger['token_recall'] == 1
    assert small['token_precision'] == larger['token_precision'] == pytest.approx(1 / 28)


@pytest.mark.parametrize('budget', [0, -1])
def test_nonpositive_context_budget_rejected(tmp_path, budget):
    with pytest.raises(ValueError, match='context_token_budget'):
        evaluate_variants(tmp_path, [], context_token_budget=budget)


@pytest.mark.parametrize('tampered', ['documents.jsonl', 'chunks.jsonl'])
def test_evaluation_rejects_pilot_outputs_changed_after_review(tmp_path, tampered):
    doc, evidence = _pilot(tmp_path)
    manifest = {'max_chars': 1800, 'output_sha256': {name: sha256((tmp_path / name).read_bytes()).hexdigest() for name in ('documents.jsonl', 'chunks.jsonl')}}
    (tmp_path / 'pilot_manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    reviewed = evidence.model_copy(update={'human_reviewed': True, 'source_hash': doc.source_hash})
    gold = [GoldCase(query='banana', split='test', evidence=[reviewed])]
    assert evaluate_variants(tmp_path, gold, require_human_reviewed=True)['hierarchy']['token_recall'] == 1
    path = tmp_path / tampered
    path.write_text(path.read_text(encoding='utf-8').replace('banana', 'papaya'), encoding='utf-8')
    with pytest.raises(ValueError, match='pilot output hash mismatch'):
        evaluate_variants(tmp_path, gold, require_human_reviewed=True)


@pytest.mark.parametrize('missing', ['documents.jsonl', 'chunks.jsonl'])
def test_evaluation_requires_both_hashes_when_manifest_binds_outputs(tmp_path, missing):
    _, evidence = _pilot(tmp_path)
    hashes = {name: sha256((tmp_path / name).read_bytes()).hexdigest() for name in ('documents.jsonl', 'chunks.jsonl') if name != missing}
    (tmp_path / 'pilot_manifest.json').write_text(json.dumps({'max_chars': 1800, 'output_sha256': hashes}), encoding='utf-8')
    with pytest.raises(ValueError, match='pilot output hash mismatch'):
        evaluate_variants(tmp_path, [GoldCase(query='banana', split='test', evidence=[evidence])])
