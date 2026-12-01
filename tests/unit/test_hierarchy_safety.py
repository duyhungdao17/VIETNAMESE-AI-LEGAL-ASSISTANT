import pytest

from legal_assistant.corpus.chunking import chunk_document, validate_chunk_coverage
from legal_assistant.corpus.normalize import normalize_document


def document(html: str):
    return normalize_document('doc', 'https://example.org/doc', 'hash', {'documentContent': {'content': html}})


def test_extraction_preserves_all_visible_text_once_and_duplicates():
    doc = document('<div>Before<p>Same</p><p>Same</p>After<ul><li>Parent<ul><li>Child</li></ul>Tail</li></ul></div>')
    assert doc.source_text.split() == ['Before', 'Same', 'Same', 'After', 'Parent', 'Child', 'Tail']
    assert doc.normalization_coverage_complete
    assert doc.normalization_visible_tokens == doc.normalization_source_tokens == 7


@pytest.mark.parametrize('unsafe', [
    '<p>“Điều 9. Quoted</p><p>1. Quoted rule.”</p>',
    '<blockquote><p>Điều 9. Quoted</p><p>1. Quoted rule.</p></blockquote>',
    '<table><tr><td>Điều 9. Table</td></tr></table>',
    '<p>PHỤ LỤC I</p><p>Điều 9. Appendix</p>',
    '<p>Nơi nhận:</p><p>1. Recipient.</p>',
    '<p>Sửa đổi, bổ sung Điều 9 như sau:</p><p>Điều 9. Replacement</p>',
    '<p>1. “Điều 9. Replacement</p><p>1. Quoted rule.”</p>',
])
def test_ambiguous_scopes_do_not_inherit_precise_path(unsafe):
    doc = document('<p>Điều 1. Scope</p><p>1. Safe.</p>' + unsafe)
    assert all(not u.citation_verified and u.article is None and u.clause is None and u.point is None for u in doc.units[2:])
    validate_chunk_coverage(doc, chunk_document(doc))


def test_quoted_heading_does_not_replace_outer_article():
    doc = document('<p>Điều 1. Scope</p><p>“Điều 9. Quoted”</p><p>Continuation</p><p>Điều 2. Safe again</p>')
    assert not doc.units[2].citation_verified
    assert doc.units[-1].article == '2' and doc.units[-1].citation_verified


@pytest.mark.parametrize('heading', ['Điều 1. Again', 'Điều 0. Backward'])
def test_repeated_or_backward_article_is_discovery_until_later_valid_heading(heading):
    doc = document(f'<p>Điều 1. First</p><p>{heading}</p><p>1. Ambiguous</p><p>Điều 2. Next</p>')
    assert not doc.units[1].citation_verified and not doc.units[2].citation_verified
    assert doc.units[-1].citation_verified


@pytest.mark.parametrize('change, message', [
    ({'source_start': -1}, 'offset'),
    ({'source_url': 'https://other.org'}, 'provenance'),
    ({'article': '99'}, 'path'),
])
def test_coverage_rejects_forged_chunks(change, message):
    doc = document('<p>Điều 1. Scope</p>')
    chunks = chunk_document(doc)
    chunks[0] = chunks[0].model_copy(update=change)
    with pytest.raises(ValueError, match=message):
        validate_chunk_coverage(doc, chunks)


def test_coverage_rejects_chunk_crossing_distinct_paths():
    doc = document('<p>Điều 1. First</p><p>Điều 2. Second</p>')
    chunks = chunk_document(doc)
    forged = chunks[0].model_copy(update={'source_end': len(doc.source_text), 'content': doc.source_text})
    with pytest.raises(ValueError, match='path'):
        validate_chunk_coverage(doc, [forged])


def test_source_audit_warns_if_extraction_diverges(monkeypatch):
    monkeypatch.setattr('legal_assistant.corpus.normalize._source_blocks', lambda html: ([('Kept', None)], ['Kept', 'Lost']))
    doc = document('<p>Kept Lost</p>')
    assert not doc.normalization_coverage_complete
    assert doc.normalization_visible_tokens == 2 and doc.normalization_source_tokens == 1
    assert 'normalization_text_mismatch' in doc.warnings


def test_table_does_not_capture_following_article_or_duplicate_nested_paragraphs():
    doc = document('<table><tr><td><p>Điều 9. Table</p></td><td>Cell</td></tr></table><p>Điều 1. Actual article</p>')
    assert doc.source_text == 'Điều 9. Table\nCell\nĐiều 1. Actual article'
    assert not doc.units[0].citation_verified
    assert doc.units[-1].citation_verified and doc.units[-1].article == '1'


def test_orphan_clause_clears_precise_path():
    doc = document('<p>1. Orphan</p><p>Continuation</p>')
    assert all(u.clause is None and not u.citation_verified for u in doc.units)


def test_issuing_authority_in_preamble_does_not_quarantine_document():
    doc = document('<p>BỘ TRƯỞNG BỘ TƯ PHÁP</p><p>Điều 1. Scope</p><p>1. Rule</p>')
    assert not doc.units[0].citation_verified
    assert all(unit.citation_verified for unit in doc.units[1:])


def test_unquoted_amendment_article_cannot_recover_on_sequential_number():
    doc = document('<p>Điều 1. Amendment</p><p>1. Sửa đổi Điều 2 như sau:</p><p>Điều 2. Replacement in another law</p><p>1. Replacement clause</p><p>Điều 3. Ambiguous outer or replacement article</p>')
    assert all(not unit.citation_verified and unit.article is None and unit.clause is None and unit.point is None for unit in doc.units[1:])


def test_nonmonotonic_article_continuation_stays_discovery():
    doc = document('<p>Điều 2. Actual</p><p>Điều 1. Backward</p><p>1. Ambiguous clause</p><p>a) Ambiguous point</p><p>Continuation</p>')
    assert all(not unit.citation_verified and unit.article is None and unit.clause is None and unit.point is None for unit in doc.units[1:])


def test_inline_amended_clause_and_point_do_not_inherit_outer_path():
    doc = document('<p>Điều 1. Amendment</p><p>1. Sửa đổi khoản 2 như sau: “2. Replacement clause</p><p>a) Replacement point.”</p>')
    assert all(not unit.citation_verified and unit.article is None and unit.clause is None and unit.point is None for unit in doc.units[1:])


@pytest.mark.parametrize('opening', ['“2. Replacement clause', '“a) Replacement point'])
def test_inline_quoted_clause_or_point_clears_outer_path(opening):
    doc = document(f'<p>Điều 1. Outer</p><p>1. Outer clause</p><p>Quoted provision: {opening}</p><p>Continuation.”</p>')
    assert all(not unit.citation_verified and unit.article is None and unit.clause is None and unit.point is None for unit in doc.units[2:])
