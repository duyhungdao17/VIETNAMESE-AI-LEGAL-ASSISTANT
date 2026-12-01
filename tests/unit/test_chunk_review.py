import csv
import json
from html.parser import HTMLParser
from pathlib import Path

from legal_assistant.corpus.chunking import chunk_document
from legal_assistant.corpus.evaluation import GoldCase
from legal_assistant.corpus.normalize import normalize_document


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.links.extend(value for key, value in attrs if key == 'href')
        if tag == 'script':
            self.scripts.append(attrs)


def document(document_id='one', source_url='https://vbpl.vn/one'):
    return normalize_document(document_id, source_url, 'hash-' + document_id, {
        'title': '<script>alert(1)</script>',
        'documentContent': {'content': '<p>CHƯƠNG I</p><p>Điều 1. Quy định</p>'
            '<p>1. Nội dung &lt;img src=x onerror=alert(1)&gt;</p><p>a) Điểm thứ nhất</p>'
            '<p>Điều 2. Phạm vi</p><p>1. Quy định khác</p><p>Điều 3. Thi hành</p>'},
    }, source_identifier='vbpl')


def test_review_bundle_is_escaped_and_has_reviewable_csv_and_source(tmp_path: Path):
    from legal_assistant.corpus.review import write_review_bundle

    doc = document(source_url='javascript:alert(1)')
    chunks = chunk_document(doc)
    report = write_review_bundle(tmp_path, [doc], {'one': chunks}, {}, {'one': 'long'})
    page = (tmp_path / 'review.html').read_text(encoding='utf-8')
    parsed = Links()
    parsed.feed(page)
    assert not parsed.scripts
    assert not any(link.startswith('javascript:') for link in parsed.links)
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in page
    assert '&lt;img src=x onerror=alert(1)&gt;' in page
    assert 'lang="vi"' in page
    assert 'Đường dẫn dự đoán' in page
    assert 'accept' in page and 'discovery' in page
    assert (tmp_path / 'sources/01.txt').read_text(encoding='utf-8') == doc.source_text
    assert (tmp_path / 'review.csv').read_bytes().startswith(b'\xef\xbb\xbf')
    with (tmp_path / 'review.csv').open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(chunks)
    assert all(row['decision'] == 'pending' for row in rows)
    assert all(row['source_hash'] == doc.source_hash for row in rows)
    assert all(doc.source_text[int(row['source_start']):int(row['source_end'])] == chunk.content for row, chunk in zip(rows, chunks))
    assert report['retrieval_scores'] is None
    assert report == json.loads((tmp_path / 'report.json').read_text(encoding='utf-8'))
    assert report['documents'][0]['heading_chars_excluded'] == len('CHƯƠNG I')
    assert report['documents'][0]['normalization_coverage_complete']


def test_gold_drafts_are_schema_compatible_and_never_reviewed(tmp_path: Path):
    from legal_assistant.corpus.review import write_review_bundle

    docs = [document(str(i)) for i in range(6)]
    splits = {doc.document_id: 'test' if i >= 4 else 'dev' for i, doc in enumerate(docs)}
    write_review_bundle(tmp_path, docs, {doc.document_id: chunk_document(doc) for doc in docs}, {'document_splits': splits}, {})
    drafts = [GoldCase.model_validate_json(line) for line in (tmp_path / 'gold-draft.jsonl').read_text(encoding='utf-8').splitlines()]
    assert len(drafts) == 18
    for case in drafts:
        evidence = case.evidence[0]
        doc = next(doc for doc in docs if doc.document_id == evidence.document_id)
        assert case.split == splits[doc.document_id]
        assert not evidence.human_reviewed
        assert evidence.source_hash == doc.source_hash
        assert 'CHƯA DUYỆT' in case.query
        assert doc.source_text[evidence.start:evidence.end].strip()
    assert len({draft.evidence[0].start for draft in drafts[:3]}) == 3


def test_short_discovery_document_remains_unverified(tmp_path: Path):
    from legal_assistant.corpus.review import write_review_bundle

    doc = normalize_document('short', 'https://vbpl.vn/short', 'hash', {'documentContent': {'content': '<p>Thông báo ngắn</p>'}})
    report = write_review_bundle(tmp_path, [doc], {'short': chunk_document(doc)}, {}, {'short': 'short'})
    drafts = [GoldCase.model_validate_json(line) for line in (tmp_path / 'gold-draft.jsonl').read_text(encoding='utf-8').splitlines()]
    assert len(drafts) == 3
    assert all(case.evidence[0].article is None and not case.evidence[0].human_reviewed for case in drafts)
    assert report['discovery_chunk_count'] == 1
    assert report['quarantine_ratio'] == 1
    assert report['normalization_coverage_complete']
    assert 'https://vbpl.vn/short' in (tmp_path / 'review.html').read_text(encoding='utf-8')


def test_review_csv_binds_manual_decisions_to_chunk_configuration(tmp_path: Path):
    from legal_assistant.corpus.review import review_config_sha256, write_review_bundle

    manifest = {'max_chars': 1800, 'elapsed_seconds': 1.25}
    fingerprint = review_config_sha256(manifest)
    assert fingerprint != review_config_sha256({**manifest, 'max_chars': 900})
    assert fingerprint == review_config_sha256({**manifest, 'chunk_count': 99})
    assert fingerprint == review_config_sha256({'elapsed_seconds': 1.25, 'max_chars': 1800})
    doc = document()
    report = write_review_bundle(tmp_path, [doc], {'one': chunk_document(doc)}, manifest, {})
    with (tmp_path / 'review.csv').open(encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.DictReader(handle))
    assert all(row['review_config_sha256'] == fingerprint for row in rows)
    assert report['hierarchy_accuracy'] is None
    assert report['boundary_precision_recall_f1'] is None
    assert report['processing_elapsed_seconds'] == 1.25
