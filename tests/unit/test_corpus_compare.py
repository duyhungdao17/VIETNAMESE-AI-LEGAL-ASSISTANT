import json
from pathlib import Path

import pytest

from legal_assistant.corpus.compare import compare_snapshots
from test_corpus_pipeline import _fixture


def test_compare_snapshots_distinguishes_content_and_metadata(tmp_path: Path) -> None:
    old = _fixture(tmp_path / 'old', '<p>Điều 1. Cũ</p>', {'title': 'Luật cũ'})
    new = _fixture(tmp_path / 'new', '<p>Điều 1. Mới</p>', {'title': 'Luật mới'})
    report = compare_snapshots(old, new)
    assert report['counts']['compared'] == 1
    assert report['counts']['text_changed'] == 1
    assert report['counts']['word_tokens_changed'] == 1
    assert report['records'][0]['text_change_category'] == 'word_tokens_changed'
    assert report['records'][0]['metadata_changed_fields'] == ['title']
    assert report['records'][0]['html_changed'] is True

    html = next((new / 'artifacts').glob('*.html'))
    html.write_text('tampered')
    with pytest.raises(ValueError, match='hash mismatch'):
        compare_snapshots(old, new)


def test_compare_snapshots_tracks_embedded_metadata(tmp_path: Path) -> None:
    old = _fixture(tmp_path / 'old', '<p>Same law</p>', {'organization': {'code': 'G15', 'name': 'Bộ Tư pháp'}})
    new = _fixture(tmp_path / 'new', '<p>Same law</p>', {'organization': {'code': 'BTP', 'name': 'Bộ Tư pháp'}})
    record = json.loads((new / 'records.jsonl').read_text())
    ref = next(a for a in record['artifacts'] if a['kind'] == 'document_json')
    payload = json.loads((new / ref['relative_path']).read_text())
    payload['data']['documentContent']['title'] = 'Revised heading'
    replacement = json.dumps(payload).encode()
    from hashlib import sha256
    digest = sha256(replacement).hexdigest()
    (new / ref['relative_path']).write_bytes(replacement)
    ref['sha256'] = digest
    ref['artifact_id'] = 'sha256:' + digest
    (new / 'records.jsonl').write_text(json.dumps(record) + '\n')
    report = compare_snapshots(old, new)
    assert report['records'][0]['metadata_changed_fields'] == ['documentContent.title', 'organization.code']
    assert report['counts']['text_changed'] == 0


def test_compare_snapshots_separates_same_words_from_word_changes(tmp_path: Path) -> None:
    old = _fixture(tmp_path / 'old', '<p>Điều 1</p>')
    new = _fixture(tmp_path / 'new', '<p>điều: 1</p>')
    report = compare_snapshots(old, new)
    assert report['counts']['same_word_tokens'] == 1
    assert report['records'][0]['text_change_category'] == 'same_word_tokens'
