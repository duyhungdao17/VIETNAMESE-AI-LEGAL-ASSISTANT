from legal_assistant.corpus.source_samples import score_sample
from legal_assistant.corpus.normalize import LegalUnit, NormalizedDocument


def document(text, article='1'):
    return NormalizedDocument(document_id='d', source_url='https://example.test', source_hash='hash',
        source_text=text, units=[LegalUnit(kind='text', text=text, start=0, end=len(text), article=article)])


def test_sample_compares_independent_path_and_collapses_only_whitespace():
    sample = dict(sample_id='s', match_text='one two', evaluated_fields=['article', 'clause'],
                  expected=dict(article='2', clause=None))
    row = score_sample(document('one\n two'), sample)
    assert row['alignment'] == 'unique'
    assert row['fields_match'] == {'article': False, 'clause': True}
    assert row['all_evaluated_fields_match'] is False


def test_duplicate_or_missing_sample_is_explicitly_unscorable():
    sample = dict(sample_id='s', match_text='one', evaluated_fields=['article'], expected=dict(article='1'))
    assert score_sample(document('one one'), sample)['alignment'] == 'ambiguous'
    assert score_sample(document('two'), sample)['alignment'] == 'missing'
