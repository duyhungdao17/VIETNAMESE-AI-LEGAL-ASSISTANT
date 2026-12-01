import csv
import json
from hashlib import sha256
from pathlib import Path

import pytest

from legal_assistant.corpus import holdout
from legal_assistant.corpus.verified import build_verified_index, parser_fingerprint
from legal_assistant.corpus.review_audit import audit_review
from test_verified_pilot import snapshot


@pytest.fixture
def inputs(tmp_path):
    html = '<p>Điều 1. Quy tắc</p><p>1. Nội dung.</p><table><tr><th>Năm</th><th>Phí</th></tr><tr><td>2026</td><td>12</td></tr></table>'
    roots = [snapshot(tmp_path / f'raw-{i}', i, html) for i in range(10)]
    index = build_verified_index(roots)
    selection = dict(document_ids=[f'vbpl:{i}' for i in range(10)], excluded_document_ids=['vbpl:99'],
                     index_sha256=index['index_sha256'], parser_sha256=parser_fingerprint(),
                     source_sha256_by_id={r['source_id']: {a['kind']: a['sha256'] for a in r['record']['artifacts']} for r in index['records']})
    return index, selection


@pytest.mark.parametrize('mutation,match', [('overlap', 'overlap'), ('parser', 'parser'), ('index', 'index'), ('source', 'source'), ('count', '10')])
def test_rejects_unfrozen_or_contaminated_inputs(tmp_path, inputs, mutation, match):
    index, selection = inputs
    if mutation == 'overlap':
        selection['excluded_document_ids'].append('vbpl:0')
    elif mutation == 'count':
        selection['document_ids'].pop()
    elif mutation == 'source':
        selection['source_sha256_by_id']['vbpl:0']['document_html'] = '0' * 64
    else:
        selection[mutation + '_sha256'] = '0' * 64
    with pytest.raises(ValueError, match=match):
        holdout.run_holdout(index, selection, tmp_path / 'output')


def test_paired_runner_freezes_before_parse_and_seals_review_outputs(tmp_path, inputs, monkeypatch):
    index, selection = inputs
    output = tmp_path / 'output'
    original = holdout.load_verified_document

    def load(reference, *, parser_mode):
        frozen = json.loads((output / 'frozen-config.json').read_text(encoding='utf-8'))
        assert frozen['selection'] == selection
        assert frozen['max_chars'] == 1800
        return original(reference, parser_mode=parser_mode)

    monkeypatch.setattr(holdout, 'load_verified_document', load)
    report = holdout.run_holdout(index, selection, output)
    frozen = json.loads((output / 'frozen-config.json').read_text(encoding='utf-8'))
    assert frozen['dependency_versions']['beautifulsoup4']
    assert frozen['dependency_versions']['lxml']
    assert frozen['dependency_versions']['pydantic']
    assert frozen['dependency_lock_sha256'] == sha256((Path(__file__).parents[2] / 'uv.lock').read_bytes()).hexdigest()
    assert frozen['runner_sha256'] == sha256(Path(holdout.__file__).read_bytes()).hexdigest()
    assert frozen['selector_sha256'] == sha256(Path(holdout.__file__).with_name('holdout_selection.py').read_bytes()).hexdigest()
    assert len(report['documents']) == 10
    assert report['hierarchy_accuracy'] is None
    assert report['retrieval_scores'] is None
    for row in report['documents']:
        assert row['source_integrity_verified']
        assert row['legacy']['stable_repeat'] and row['enhanced']['stable_repeat']
        assert row['enhanced']['table_count'] == 1
    for mode in ('legacy', 'enhanced'):
        manifest = json.loads((output / mode / 'pilot_manifest.json').read_text(encoding='utf-8'))
        assert set(manifest['document_splits'].values()) == {'heldout'}
        assert (output / mode / 'review.csv').is_file()
        assert (output / mode / 'review.html').is_file()
        assert 'href="gold-draft.jsonl"' not in (output / mode / 'review.html').read_text(encoding='utf-8')
        assert not (output / mode / 'gold-draft.jsonl').exists()
    seal = json.loads((output / 'seal-manifest.json').read_text(encoding='utf-8'))
    for relative, digest in seal['output_sha256'].items():
        assert sha256((output / relative).read_bytes()).hexdigest() == digest
    assert 'holdout-report.json' in seal['output_sha256']


def test_rejects_raw_bytes_changed_after_selection(tmp_path, inputs):
    index, selection = inputs
    ref = index['records'][0]
    artifact = next(a for a in ref['record']['artifacts'] if a['kind'] == 'document_html')
    (Path(ref['root']) / artifact['relative_path']).write_text('changed', encoding='utf-8')
    with pytest.raises(ValueError, match='source binding'):
        holdout.run_holdout(index, selection, tmp_path / 'output')


def test_rejects_parser_change_during_paired_run(tmp_path, inputs, monkeypatch):
    index, selection = inputs
    original = holdout.load_verified_document

    def load(reference, *, parser_mode):
        monkeypatch.setattr(holdout, 'parser_fingerprint', lambda: 'changed')
        return original(reference, parser_mode=parser_mode)

    monkeypatch.setattr(holdout, 'load_verified_document', load)
    with pytest.raises(ValueError, match='parser mismatch'):
        holdout.run_holdout(index, selection, tmp_path / 'output')
    assert not (tmp_path / 'output' / 'seal-manifest.json').exists()


def test_normalization_retention_failure_is_reported(tmp_path, inputs, monkeypatch):
    index, selection = inputs
    original = holdout.load_verified_document

    def load(reference, *, parser_mode):
        doc = original(reference, parser_mode=parser_mode)
        doc.normalization_coverage_complete = False
        return doc

    monkeypatch.setattr(holdout, 'load_verified_document', load)
    report = holdout.run_holdout(index, selection, tmp_path / 'output')
    assert report['normalization_coverage_complete'] is False
    assert report['automatic_invariants_pass'] is False
    assert report['completed_document_count'] == {'legacy': 0, 'enhanced': 0}
    assert report['paired_successful_document_count'] == 0
    for mode in ('legacy', 'enhanced'):
        assert report['failed_document_ids'][mode] == selection['document_ids']
        manifest = json.loads((tmp_path / 'output' / mode / 'pilot_manifest.json').read_text(encoding='utf-8'))
        assert manifest['document_count'] == 0
        assert manifest['document_ids'] == []
        assert (tmp_path / 'output' / mode / 'documents.jsonl').read_text(encoding='utf-8') == ''
        assert (tmp_path / 'output' / mode / 'chunks.jsonl').read_text(encoding='utf-8') == ''
        assert (tmp_path / 'output' / mode / 'discovery_chunks.jsonl').read_text(encoding='utf-8') == ''
        for row in report['documents']:
            assert row[mode]['status'] == 'quarantined'
            assert row[mode]['error'] == 'normalization text retention failed'
            assert row[mode]['coverage_validated'] is True
            assert row[mode]['stable_repeat'] is True
            assert row[mode]['metrics_validated'] is False
            assert mode not in row['review_paths']
            diagnostic = json.loads((tmp_path / 'output' / row[mode]['diagnostic_path']).read_text(encoding='utf-8'))
            assert diagnostic['chunks']
            assert diagnostic['review_eligible'] is False
            assert diagnostic['citation_eligible'] is False


def test_completed_review_csv_does_not_invalidate_frozen_pilot(tmp_path, inputs):
    index, selection = inputs
    output = tmp_path / 'output'
    holdout.run_holdout(index, selection, output)
    for mode in ('legacy', 'enhanced'):
        path = output / mode / 'review.csv'
        with path.open(encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            fields, rows = reader.fieldnames, list(reader)
        for row in rows:
            row.update(reviewer='Hung', decision='accept' if row['citation_verified'] == 'True' else 'discovery')
        with path.open('w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        result = audit_review(output / mode, path)
        assert result['valid'], result['errors']


def test_validation_failure_is_quarantined_without_replacing_holdout(tmp_path, inputs, monkeypatch):
    index, selection = inputs
    original = holdout.validate_chunk_coverage

    def validate(doc, chunks):
        if doc.document_id == 'vbpl:0' and not doc.tables:
            raise ValueError('synthetic frozen legacy coverage failure')
        return original(doc, chunks)

    monkeypatch.setattr(holdout, 'validate_chunk_coverage', validate)
    output = tmp_path / 'output'
    report = holdout.run_holdout(index, selection, output)
    assert report['document_count'] == 10
    assert report['automatic_invariants_pass'] is False
    assert report['paired_successful_document_count'] == 9
    failed = report['documents'][0]
    assert failed['document_id'] == 'vbpl:0'
    assert failed['legacy']['status'] == 'quarantined'
    assert failed['legacy']['coverage_validated'] is False
    assert failed['legacy']['metrics_validated'] is False
    assert failed['enhanced']['status'] == 'completed'
    assert failed['delta_enhanced_minus_legacy'] is None
    diagnostic = json.loads((output / failed['legacy']['diagnostic_path']).read_text(encoding='utf-8'))
    assert diagnostic['document']['document_id'] == 'vbpl:0'
    assert diagnostic['chunks']
    assert diagnostic['review_eligible'] is False
    assert 'synthetic frozen legacy coverage failure' in diagnostic['error']
    manifest = json.loads((output / 'legacy' / 'pilot_manifest.json').read_text(encoding='utf-8'))
    assert manifest['document_count'] == 9
    assert manifest['attempted_document_ids'] == selection['document_ids']
    assert manifest['failed_document_ids'] == ['vbpl:0']
    assert 'vbpl:0' not in manifest['document_ids']
    assert all(json.loads(line)['document_id'] != 'vbpl:0' for line in (output / 'legacy' / 'documents.jsonl').read_text(encoding='utf-8').splitlines())
    with (output / 'legacy' / 'review.csv').open(encoding='utf-8-sig', newline='') as handle:
        assert all(row['document_id'] != 'vbpl:0' for row in csv.DictReader(handle))
    assert report['documents'][-1]['legacy']['status'] == 'completed'
    assert report['documents'][-1]['enhanced']['status'] == 'completed'


def test_four_retention_failures_leave_only_six_reviewable_documents(tmp_path, inputs, monkeypatch):
    index, selection = inputs
    original = holdout.load_verified_document
    failures = {'vbpl:0', 'vbpl:1', 'vbpl:2', 'vbpl:3'}

    def load(reference, *, parser_mode):
        doc = original(reference, parser_mode=parser_mode)
        if doc.document_id in failures:
            doc.normalization_coverage_complete = False
        return doc

    monkeypatch.setattr(holdout, 'load_verified_document', load)
    output = tmp_path / 'output'
    report = holdout.run_holdout(index, selection, output)
    assert report['attempted_document_ids'] == selection['document_ids']
    assert report['completed_document_count'] == {'legacy': 6, 'enhanced': 6}
    assert report['paired_successful_document_count'] == 6
    for mode in ('legacy', 'enhanced'):
        assert set(report['failed_document_ids'][mode]) == failures
        with (output / mode / 'review.csv').open(encoding='utf-8-sig', newline='') as handle:
            reviewed_ids = {row['document_id'] for row in csv.DictReader(handle)}
        assert reviewed_ids == set(selection['document_ids']) - failures
