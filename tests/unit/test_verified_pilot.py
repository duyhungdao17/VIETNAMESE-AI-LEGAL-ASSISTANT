import csv
import json
from hashlib import sha256
from pathlib import Path

import pytest

from legal_assistant.corpus.verified import build_verified_index, build_verified_pilot, run_verified_corpus
from legal_assistant.cli import main


def snapshot(path: Path, number: int, html: str, fetched: str = '2026-11-01T00:00:00Z') -> Path:
    path.mkdir()
    (path / 'artifacts').mkdir()
    data = {'id': number, 'title': 'Thông tư mẫu', 'docNum': f'{number}/TT', 'docType': {'name': 'Thông tư'}, 'documentContent': {'content': html}}
    artifacts = []
    for kind, payload, suffix in [('document_json', json.dumps({'data': data}).encode(), 'json'), ('document_html', html.encode(), 'html')]:
        digest = sha256(payload).hexdigest()
        relative = f'artifacts/{digest}.{suffix}'
        (path / relative).write_bytes(payload)
        artifacts.append(dict(kind=kind, source_id=f'vbpl:{number}', source_url=f'https://example.org/doc/{number}', fetched_at=fetched, sha256=digest, artifact_id='sha256:' + digest, relative_path=relative, http_status=200, media_type='application/json'))
    record = dict(source_id=f'vbpl:{number}', canonical_url=f'https://example.org/doc/{number}', artifacts=artifacts)
    (path / 'records.jsonl').write_text(json.dumps(record) + '\n', encoding='utf-8')
    (path / 'manifest.json').write_text(json.dumps(dict(dataset_version=path.name, source_identifier='vbpl_gateway', source_base_url='https://example.org', record_log_path='records.jsonl', record_count=1, pending_seeds=[])), encoding='utf-8')
    return path


HTML = '<p>Điều 1. Phạm vi</p><p>1. Quy tắc.</p><p>a) Nội dung.</p><p>Điều 2. Thi hành</p><p>1. Trách nhiệm.</p>'


def test_verified_cli_writes_small_review_bundle(tmp_path):
    root = snapshot(tmp_path / 'raw', 42, HTML)
    out = tmp_path / 'cli-pilot'
    assert main(['build-verified-pilot', '--dataset-roots', str(root), '--output', str(out), '--document-ids', 'vbpl:42']) == 0
    assert (out / 'review.html').is_file()


def test_index_latest_snapshot_and_rejects_equal_time_conflict(tmp_path):
    old = snapshot(tmp_path / 'old', 42, HTML)
    new = snapshot(tmp_path / 'new', 42, HTML + '<p>Tiếp.</p>', '2026-11-02T00:00:00Z')
    index = build_verified_index([old, new])
    assert len(index['records']) == 1
    assert index['records'][0]['dataset_version'] == 'new'
    assert len(index['records'][0]['history']) == 2
    conflict = snapshot(tmp_path / 'conflict', 42, HTML + '<p>Khác.</p>', '2026-11-02T00:00:00Z')
    index = build_verified_index([old, new, conflict])
    assert index['records'] == []
    assert index['quarantined'][0]['reason'] == 'conflicting_latest_snapshots'


def test_pilot_exports_review_and_full_run_refuses_pending(tmp_path):
    root = snapshot(tmp_path / 'raw', 42, HTML)
    index = build_verified_index([root])
    out = tmp_path / 'pilot'
    result = build_verified_pilot(index, out, document_ids=['vbpl:42'])
    assert result['document_count'] == 1
    assert (out / 'review.html').is_file()
    assert (out / 'review.csv').read_text(encoding='utf-8-sig').count('pending') > 0
    assert len((out / 'gold-draft.jsonl').read_text(encoding='utf-8').splitlines()) == 3
    with pytest.raises(ValueError, match='pending'):
        run_verified_corpus(index, tmp_path / 'full', approved_pilot=out, review_csv=out / 'review.csv')
    assert not (tmp_path / 'full').exists()


def test_reviewed_run_reconciles_and_resume_rejects_changed_input(tmp_path):
    root = snapshot(tmp_path / 'raw', 42, HTML)
    index = build_verified_index([root]); out = tmp_path / 'pilot'
    build_verified_pilot(index, out, document_ids=['vbpl:42'])
    with (out / 'review.csv').open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f); fields = reader.fieldnames; rows = list(reader)
    for row in rows:
        row['decision'] = 'accept' if row['citation_verified'] == 'True' else 'discovery'
        row['reviewer'] = 'human-test'
    with (out / 'review.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    result = run_verified_corpus(index, tmp_path / 'full', approved_pilot=out, review_csv=out / 'review.csv')
    assert result['completed'] + result['quarantined'] == result['input_count'] == 1
    assert result['completed'] == 1
    assert run_verified_corpus(index, tmp_path / 'full', approved_pilot=out, review_csv=out / 'review.csv')['completed'] == 1
    manifest_path = out / 'pilot_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['max_chars'] = 20
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match='configuration changed'):
        run_verified_corpus(index, tmp_path / 'unreviewed-config', approved_pilot=out, review_csv=out / 'review.csv')
    assert not (tmp_path / 'unreviewed-config').exists()
    (root / 'manifest.json').write_text('{}')
    with pytest.raises(ValueError, match='changed'):
        run_verified_corpus(index, tmp_path / 'other', approved_pilot=out, review_csv=out / 'review.csv')


def test_pilot_rejects_foreign_canonical_host(tmp_path):
    root = snapshot(tmp_path / 'raw', 42, HTML)
    record_path = root / 'records.jsonl'
    record = json.loads(record_path.read_text(encoding='utf-8'))
    record['canonical_url'] = 'https://untrusted.example/42'
    record_path.write_text(json.dumps(record) + '\n', encoding='utf-8')
    index = build_verified_index([root])
    with pytest.raises(ValueError, match='canonical_identity'):
        build_verified_pilot(index, tmp_path / 'pilot', document_ids=['vbpl:42'])


@pytest.mark.parametrize('source_identifier', ['vbpl', 'vbpl_gateway'])
def test_gateway_accepts_official_canonical_site_separate_from_api(tmp_path, source_identifier):
    root = snapshot(tmp_path / 'raw', 42, HTML)
    log = root / 'records.jsonl'; rec = json.loads(log.read_text(encoding='utf-8'))
    rec['canonical_url'] = 'https://' + 'vbpl.vn/van-ban/chi-tiet/42'
    gateway_host = 'vbpl-bientap-gateway.moj.gov.vn'
    for artifact in rec['artifacts']:
        artifact['source_url'] = artifact['source_url'].replace('example.org', gateway_host)
    log.write_text(json.dumps(rec) + '\n', encoding='utf-8')
    manifest_path = root / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest['source_identifier'] = source_identifier
    manifest['source_base_url'] = manifest['source_base_url'].replace('example.org', gateway_host)
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    result = build_verified_pilot(build_verified_index([root]), tmp_path / 'pilot', document_ids=['vbpl:42'])
    assert result['document_count'] == 1


def test_approval_requires_every_frozen_output_hash(tmp_path):
    root = snapshot(tmp_path / 'raw', 42, HTML)
    index = build_verified_index([root]); out = tmp_path / 'pilot'
    build_verified_pilot(index, out, document_ids=['vbpl:42'])
    manifest_path = out / 'pilot_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    del manifest['output_sha256']['chunks.jsonl']
    manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match='missing frozen output hashes'):
        run_verified_corpus(index, tmp_path / 'full', approved_pilot=out, review_csv=out / 'review.csv')


@pytest.mark.parametrize('response', [[], {'data': {'id': 42, 'documentContent': ['invalid']}}])
def test_malformed_document_json_raises_quarantinable_error(tmp_path, response):
    from legal_assistant.corpus.verified import load_verified_document
    root = snapshot(tmp_path / 'raw', 42, HTML)
    log = root / 'records.jsonl'; rec = json.loads(log.read_text(encoding='utf-8'))
    artifact = next(a for a in rec['artifacts'] if a['kind'] == 'document_json')
    payload = json.dumps(response).encode(); digest = sha256(payload).hexdigest()
    (root / artifact['relative_path']).write_bytes(payload)
    artifact.update(sha256=digest, artifact_id='sha256:' + digest)
    log.write_text(json.dumps(rec) + '\n', encoding='utf-8')
    index = build_verified_index([root])
    with pytest.raises(ValueError, match='invalid_document_shape'):
        load_verified_document(index['records'][0])


def test_pilot_group_distinguishes_data_table_from_letterhead():
    from legal_assistant.corpus.normalize import normalize_document
    from legal_assistant.corpus.verified import _case_group
    def doc(html):
        return normalize_document('vbpl:42', 'https://example.org/42', 'hash', {'documentContent': {'content': html}})
    header = '<table><tr><td>MINISTRY</td><td>No. 42</td></tr></table>' + HTML
    assert _case_group(doc(header)) == 'simple'
    data_table = HTML + '<table><tr><td>1995</td><td>1996</td></tr><tr><td>5,63</td><td>4,78</td></tr></table>'
    assert _case_group(doc(data_table)) == 'appendix_table'
