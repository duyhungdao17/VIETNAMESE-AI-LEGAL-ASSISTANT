from legal_assistant.corpus.holdout_selection import text_fingerprint, raw_group
import json
from hashlib import sha256

from legal_assistant.corpus import holdout_selection as selection


def test_fingerprint_excludes_whitespace_case_and_html_format_duplicates():
    assert text_fingerprint('<p>Điều 1. QUY ĐỊNH</p>') == text_fingerprint('<div> điều 1.\n quy định </div>')
    assert text_fingerprint('<p>Điều 2</p>') != text_fingerprint('<p>Điều 1</p>')


def test_raw_group_requires_numeric_table_and_prioritizes_amendment():
    assert raw_group('Quy định', '<table><td>Chính phủ</td></table>') == 'general'
    table = '<table>' + '<tr><td>2025</td><td>1,5</td></tr>' * 3 + '</table>'
    assert raw_group('Quy định', table) == 'numeric_table'
    assert raw_group('Sửa đổi, bổ sung', table) == 'amendment'


def test_selection_is_repeatable_and_skips_missing_html(tmp_path, monkeypatch):
    monkeypatch.setattr(selection, 'validate_index', lambda index: None)
    records = [dict(source_id='missing', root=str(tmp_path), record={'artifacts': []})]
    for kind, groups in [('Luật', ['general', 'general', 'general']),
                         ('Nghị định', ['general', 'amendment', 'numeric_table']),
                         ('Thông tư', ['general', 'amendment', 'numeric_table']),
                         ('Quyết định', ['general'])]:
        for group in groups:
            sid = f'{kind}-{group}-{len(records)}'
            title = 'Sửa đổi' if group == 'amendment' else 'Quy định'
            html = '<p>' + sid + ' x' * 10500 + '</p>'
            if group == 'numeric_table':
                html += '<table>' + '<tr><td>2025</td><td>1,5</td></tr>' * 3 + '</table>'
            payload = json.dumps({'data': {'docType': {'name': kind}, 'docNum': sid, 'title': title}})
            artifacts = []
            for artifact_kind, suffix, text in [('document_json', 'json', payload), ('document_html', 'html', html)]:
                name = f'{len(records)}.{suffix}'
                path = tmp_path / name
                path.write_text(text, encoding='utf8')
                artifacts.append(dict(kind=artifact_kind, relative_path=name, sha256=sha256(path.read_bytes()).hexdigest()))
            records.append(dict(source_id=sid, root=str(tmp_path), record=dict(artifacts=artifacts, canonical_url='https://example.test')))
    index = dict(records=records, index_sha256='index')
    first = selection.select_holdout(index, [])
    assert first == selection.select_holdout(index, [])
    assert len(first['document_ids']) == 10
    assert 'missing' not in first['document_ids']
