from legal_assistant.corpus.chunking import chunk_document
from legal_assistant.corpus.normalize import normalize_document
from legal_assistant.corpus.review import write_review_bundle


def test_review_shows_quoted_path_and_source_table_grid(tmp_path):
    html='<p class="prov-article">Điều 1. Scope</p><p class="prov-clause">1. Sửa đổi khoản 12 như sau:</p><p>“12. Replacement.”</p><table><tr><td>Năm</td><td>1995</td></tr><tr><td>Mức điều chỉnh</td><td>4,78</td></tr></table>'
    doc=normalize_document('doc','https://example.org/doc','hash',{'documentContent':{'content':html}})
    write_review_bundle(tmp_path,[doc],{'doc':chunk_document(doc)},{'document_splits':{'doc':'dev'}},{'doc':'amendment'})
    page=(tmp_path/'review.html').read_text(encoding='utf-8')
    assert 'Phạm vi: quote' in page
    assert 'Đường dẫn trong phần trích' in page
    assert 'UNRESOLVED' in page
    assert '<table' in page and 'Mức điều chỉnh' in page and '4,78' in page
    assert 'Bảng nguồn' in page
