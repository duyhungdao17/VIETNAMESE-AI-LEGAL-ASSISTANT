import pytest

from legal_assistant.corpus.normalize import normalize_document
from legal_assistant.corpus.verified import build_verified_index, load_verified_document
from test_verified_pilot import snapshot


HTML = (
    '<p class="prov-article">Điều 1. Sửa đổi</p>'
    '<p class="prov-clause">1. Bổ sung khoản như sau:</p>'
    '<p>“12. Nội dung mới.”</p>'
    '<p class="prov-clause">2. Bãi bỏ quy định.</p>'
    '<p class="prov-article">Điều 2. Thi hành</p>'
)


def test_normalization_defaults_to_enhanced_parser():
    args = ('doc', 'https://example.org/doc', 'hash', {'documentContent': {'content': HTML}})
    default = normalize_document(*args)
    assert default == normalize_document(*args, parser_mode='enhanced')
    assert [(u.article, u.clause) for u in default.units if u.kind == 'clause' and u.scope_kind == 'body'] == [('1', '1'), ('1', '2')]
    assert default.units[-1].article == '2'


def test_legacy_keeps_amendment_labels_unrecovered():
    doc = normalize_document('doc', 'https://example.org/doc', 'hash', {'documentContent': {'content': HTML}}, parser_mode='legacy')
    assert [(u.kind, u.article, u.clause, u.citation_verified) for u in doc.units] == [
        ('article', '1', None, True),
        ('text', None, None, False),
        ('text', None, None, False),
        ('text', None, None, False),
        ('text', None, None, False),
    ]
    assert doc.tables == []
    assert all(u.quoted_path == {} for u in doc.units)


def test_verified_loader_selects_parser_and_defaults_to_enhanced(tmp_path):
    root = snapshot(tmp_path / 'raw', 42, HTML)
    reference = build_verified_index([root])['records'][0]
    enhanced = load_verified_document(reference)
    assert enhanced == load_verified_document(reference, parser_mode='enhanced')
    legacy = load_verified_document(reference, parser_mode='legacy')
    assert enhanced.units[-1].article == '2'
    assert legacy.units[-1].article is None
    assert legacy.source_text == enhanced.source_text


@pytest.mark.parametrize('mode', ['', 'baseline', 'ENHANCED', None])
def test_normalization_rejects_unknown_parser_mode(mode):
    with pytest.raises(ValueError, match='parser_mode'):
        normalize_document('doc', 'https://example.org/doc', 'hash', {}, parser_mode=mode)


def test_verified_loader_rejects_unknown_parser_mode(tmp_path):
    root = snapshot(tmp_path / 'raw', 42, HTML)
    reference = build_verified_index([root])['records'][0]
    with pytest.raises(ValueError, match='parser_mode'):
        load_verified_document(reference, parser_mode='baseline')
