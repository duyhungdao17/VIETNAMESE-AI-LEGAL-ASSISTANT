from legal_assistant.corpus.normalize import normalize_document


def document(html):
    return normalize_document('doc', 'https://example.org/doc', 'hash', {'documentContent': {'content': html}})


def test_dom_amendments_keep_outer_and_quoted_paths_separate():
    doc = document('<p class="prov-article">Điều 1. Sửa đổi</p>'
        '<p class="prov-clause">1. Bổ sung khoản như sau:</p><p>“12. Nội dung mới.”</p>'
        '<p class="prov-clause">2. Bổ sung điều như sau:</p><p>“Điều 2a. Nội dung</p><p>1. Quy định.”</p>'
        '<p class="prov-clause">3. Sửa đổi điều như sau:</p><p>“Điều 8. Nội dung.”</p>'
        '<p class="prov-clause">4. Bãi bỏ quy định.</p><p class="prov-clause">5. Thay tên.</p>'
        '<p class="prov-article">Điều 2. Thi hành</p><p class="prov-article">Điều 3. Trách nhiệm</p>')
    assert [(u.article, u.clause) for u in doc.units if u.kind == 'clause' and u.scope_kind == 'body'] == [('1', '1'), ('1', '2'), ('1', '3'), ('1', '4'), ('1', '5')]
    quoted = [u for u in doc.units if u.scope_kind == 'quote']
    assert [u.quoted_path for u in quoted] == [{'clause': '12'}, {'article': '2a'}, {'article': '2a', 'clause': '1'}, {'article': '8'}]
    assert [(u.article, u.clause) for u in quoted] == [('1', '1'), ('1', '2'), ('1', '2'), ('1', '3')]
    assert all(u.target_ref == 'UNRESOLVED' and u.citation_verified for u in quoted)
    assert [u.article for u in doc.units[-2:]] == ['2', '3']
    assert all(doc.source_text[u.start:u.end] == u.text for u in doc.units)


def test_table_matrix_preserves_values_spans_and_restores_parent():
    doc = document('<p>Điều 1. Mức điều chỉnh</p><p>1. Áp dụng bảng:</p>'
        '<table><tr><th rowspan="2">Năm</th><th colspan="2">Mức điều chỉnh</th></tr>'
        '<tr><td>1,23</td><td>1.07</td></tr></table><p>2. Tiếp tục.</p><p>Điều 2. Thi hành</p>')
    assert len(doc.tables) == 1
    table = doc.tables[0]
    assert table.kind == 'data' and (table.article, table.clause) == ('1', '1')
    assert [(c.row, c.column, c.rowspan, c.colspan, c.text, c.is_header) for c in table.cells] == [(0, 0, 2, 1, 'Năm', True), (0, 1, 1, 2, 'Mức điều chỉnh', True), (1, 1, 1, 1, '1,23', False), (1, 2, 1, 1, '1.07', False)]
    assert all(doc.source_text[c.start:c.end] == c.text for c in table.cells)
    assert doc.units[-2].article == '1' and doc.units[-2].clause == '2' and doc.units[-2].citation_verified
    assert doc.units[-1].article == '2'


def test_unclosed_quote_cannot_promote_later_dom_heading():
    doc = document('<p class="prov-article">Điều 1. Sửa đổi</p><p class="prov-clause">1. Bổ sung như sau:</p>'
        '<p>“Điều 8. Chưa đóng</p><p class="prov-article">Điều 2. Chưa rõ phạm vi</p>')
    assert not doc.units[-1].citation_verified
    assert doc.units[-1].article != '2'


def test_table_pairs_repeated_year_rows_without_rewriting_values():
    doc = document('<p>Điều 1. Bảng</p><p>1. Mức áp dụng:</p>'
        '<table><tr><td>Năm</td><td>Trước 1995</td><td>1995</td></tr>'
        '<tr><td>Mức điều chỉnh</td><td>5,63</td><td>4,78</td></tr>'
        '<tr><td>Năm</td><td>2025</td><td></td></tr>'
        '<tr><td>Mức điều chỉnh</td><td>1,00</td><td></td></tr></table>')
    assert doc.tables[0].facts == [{'key': 'Trước 1995', 'value': '5,63'}, {'key': '1995', 'value': '4,78'}, {'key': '2025', 'value': '1,00'}]
    assert len(doc.tables[0].cells) == 12


def test_table_recovery_does_not_promote_plain_quoted_provision():
    doc = document('<p>Điều 1. Bảng</p><p>1. Nội dung.</p>'
        '<table><tr><td>A</td><td>=</td><td>B</td><td>x</td><td>C</td></tr></table>'
        '<p>“Điều 9. Trích dẫn</p><p>1. Chưa rõ.”</p>')
    assert all(not u.citation_verified for u in doc.units[-2:])


def test_formula_table_has_exact_source_cells_and_parent():
    doc = document('<p>Điều 1. Công thức</p><p>1. Tính:</p>'
        '<table><tr><td>A</td><td>=</td><td>B</td><td>x</td><td>C</td></tr></table><p>2. Tiếp tục.</p>')
    table = doc.tables[0]
    assert table.kind == 'formula' and table.article == '1' and table.clause == '1'
    assert [c.text for c in table.cells] == ['A', '=', 'B', 'x', 'C']
    assert doc.units[-1].citation_verified and doc.units[-1].clause == '2'


def test_layout_table_never_claims_parent_provision():
    doc = document('<p>Điều 1. Nội dung</p><table><tr><td>Nơi nhận:</td><td>KT. BỘ TRƯỞNG</td></tr></table>')
    assert doc.tables[0].kind == 'layout'
    assert not doc.tables[0].citation_verified and doc.tables[0].article is None
    assert all(not u.citation_verified for u in doc.units[1:])


def test_dom_class_cannot_turn_mismatched_text_into_legal_heading():
    doc = document('<p class="prov-article">Điều 1. Nội dung</p>'
        '<p class="prov-clause">Sửa đổi Điều 8 như sau:</p><p>Điều 8. Chưa rõ.</p>')
    assert not doc.units[-1].citation_verified


def test_unclosed_quote_keeps_every_quoted_unit_unverified():
    doc = document('<p class="prov-article">Điều 1. Sửa đổi</p>'
        '<p class="prov-clause">1. Bổ sung như sau:</p><p>“Điều 8. Chưa đóng</p><p>1. Nội dung.</p>')
    assert all(u.scope_kind == 'quote' and not u.citation_verified for u in doc.units[-2:])
    assert 'unresolved_amendment_scope' in doc.warnings


def test_table_multiblock_cell_source_span_is_exact_and_duplicates_stay_distinct():
    doc = document('<p>Điều 1. Nội dung</p><table><tr><td><p>A</p><p>A</p></td><td>=</td><td>B</td><td>x</td><td>C</td></tr></table>')
    first = doc.tables[0].cells[0]
    assert first.text == 'A\nA'
    assert doc.source_text[first.start:first.end] == 'A\nA'


def test_footer_scope_overrides_provision_classes():
    doc = document('<p class="prov-article">Điều 1. Nội dung</p><footer>'
        '<p class="prov-article">Điều 2. Chân trang</p><p class="prov-clause">1. Chân trang.</p></footer>')
    assert all(not u.citation_verified and u.article is None for u in doc.units[1:])


def test_blockquote_formula_does_not_inherit_body_parent():
    doc = document('<p class="prov-article">Điều 1. Nội dung</p><p class="prov-clause">1. Công thức:</p>'
        '<blockquote><table><tr><td>A</td><td>=</td><td>B</td><td>x</td><td>C</td></tr></table></blockquote>')
    assert doc.tables[0].kind == 'formula'
    assert doc.tables[0].article is None and not doc.tables[0].citation_verified
    assert all(not u.citation_verified and u.article is None for u in doc.units[2:])


def test_appendix_heading_prevents_later_provision_class_promotion():
    doc = document('<p class="prov-article">Điều 1. Nội dung</p><p>PHỤ LỤC I</p>'
        '<p class="prov-article">Điều 2. Phụ lục</p><p class="prov-clause">1. Quy định phụ lục.</p>')
    assert all(not u.citation_verified and u.article is None for u in doc.units[1:])


def test_explicit_unique_amendment_article_seeds_quoted_clause_only():
    doc = document('<p class="prov-article">Điều 1. Sửa đổi</p>'
        '<p class="prov-clause">1. Sửa đổi, bổ sung khoản 12 Điều 1 như sau:</p><p>“12. Nội dung</p><p>a) Điểm mới.”</p>'
        '<p class="prov-clause">4. Sửa đổi tiêu đề khoản 1 Điều 7 như sau:</p><p>“1. Tiêu đề mới.”</p>')
    quotes = [u for u in doc.units if u.scope_kind == 'quote']
    assert [u.quoted_path for u in quotes] == [{'article': '1', 'clause': '12'}, {'article': '1', 'clause': '12', 'point': 'a'}, {'article': '7', 'clause': '1'}]
    assert [(u.article, u.clause, u.target_ref) for u in quotes] == [('1', '1', 'UNRESOLVED'), ('1', '1', 'UNRESOLVED'), ('1', '4', 'UNRESOLVED')]


def test_multiple_intro_articles_do_not_guess_quoted_clause_parent():
    doc = document('<p class="prov-article">Điều 1. Sửa đổi</p>'
        '<p class="prov-clause">1. Bổ sung quy định Điều 7 và Điều 8 như sau:</p><p>“1. Nội dung mới.”</p>')
    quote = doc.units[-1]
    assert quote.quoted_path == {'clause': '1'}
    assert quote.article == '1' and quote.clause == '1' and quote.target_ref == 'UNRESOLVED'
