"""Add source-backed DOM scopes without changing normalized text or offsets."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from .normalize import LegalTable, LegalUnit, NormalizedDocument, TableCell, _HEADINGS

_BOUNDARIES = {'p', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'div', 'tr', 'td', 'th', 'ul', 'ol', 'blockquote', 'table', 'section', 'header', 'footer', 'br', 'hr'}
_PATH = ('part', 'chapter', 'section', 'article', 'clause', 'point')
_INTRO = re.compile(r'(?:sửa đổi|bổ sung|thay thế).*như sau\s*[:：]', re.I)


def _dom_blocks(soup: BeautifulSoup) -> list[tuple[str, Tag]]:
    blocks: list[tuple[str, Tag]] = []
    buffer: list[str] = []
    owner: Tag = soup

    def flush() -> None:
        value = ' '.join(' '.join(buffer).split())
        if value:
            blocks.append((value, owner))
        buffer.clear()

    def visit(node: Tag) -> None:
        nonlocal owner
        for child in node.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString):
                if child.strip():
                    if not buffer:
                        owner = node
                    buffer.append(str(child).strip())
            elif isinstance(child, Tag):
                if child.name in _BOUNDARIES:
                    flush()
                visit(child)
                if child.name in _BOUNDARIES:
                    flush()

    visit(soup)
    flush()
    return blocks


def _ancestor(node: Tag, names: set[str]) -> Tag | None:
    return node if node.name in names else node.find_parent(list(names))


def _heading(text: str) -> tuple[str, str] | None:
    for kind, pattern in _HEADINGS:
        found = pattern.match(text)
        if found:
            return kind, found.group(1)
    return None


def _set_path(path: dict[str, str | None], kind: str, label: str) -> None:
    path[kind] = label
    for key in _PATH[_PATH.index(kind) + 1:]:
        path[key] = None


def _assign(unit: LegalUnit, path: dict[str, str | None]) -> None:
    for key, value in path.items():
        setattr(unit, key, value)


def _span(value: object) -> int:
    try:
        return max(1, int(str(value)))
    except ValueError:
        return 1


def _table(document: NormalizedDocument, tag: Tag, table_id: str,
           located: list[tuple[LegalUnit, Tag]], parent: dict[str, str | None]) -> LegalTable | None:
    units = [unit for unit, node in located if _ancestor(node, {'table'}) is tag]
    if not units:
        return None
    table = LegalTable(table_id=table_id, start=units[0].start, end=units[-1].end, kind='layout')
    occupied: set[tuple[int, int]] = set()
    for row, tr in enumerate(tr for tr in tag.find_all('tr') if tr.find_parent('table') is tag):
        column = 0
        for td in tr.find_all(['td', 'th'], recursive=False):
            while (row, column) in occupied:
                column += 1
            rowspan, colspan = _span(td.get('rowspan', 1)), _span(td.get('colspan', 1))
            cell_units = [unit for unit, node in located if _ancestor(node, {'td', 'th'}) is td]
            start = cell_units[0].start if cell_units else (table.cells[-1].end if table.cells else table.start)
            end = cell_units[-1].end if cell_units else start
            table.cells.append(TableCell(row=row, column=column, rowspan=rowspan, colspan=colspan,
                text=document.source_text[start:end], start=start, end=end, is_header=td.name == 'th'))
            for r in range(row, row + rowspan):
                for c in range(column, column + colspan):
                    occupied.add((r, c))
            column += colspan
    texts = {cell.text for cell in table.cells}
    if 'Năm' in texts and 'Mức điều chỉnh' in texts:
        table.kind = 'data'
        for cell in table.cells:
            if cell.text == 'Năm':
                years = [c for c in table.cells if c.row == cell.row and c.column > cell.column]
                values = {c.column: c for c in table.cells if c.row == cell.row + 1}
                label = values.get(cell.column)
                if label is None or label.text != 'Mức điều chỉnh':
                    continue
                for year in years:
                    value = values.get(year.column)
                    if year.text and value and value.text:
                        table.facts.append({'key': year.text, 'value': value.text})
                for header in [cell, *years, label]:
                    header.is_header = True
    elif '=' in texts and texts.intersection({'x', '×', '*'}):
        table.kind = 'formula'
    if table.kind != 'layout' and parent.get('article'):
        table.article, table.clause, table.point = parent['article'], parent['clause'], parent['point']
        table.citation_verified = True
    return table


def enhance_document(document: NormalizedDocument, html: str) -> None:
    soup = BeautifulSoup(html, 'lxml')
    for tag in soup(['script', 'style']):
        tag.decompose()
    blocks = _dom_blocks(soup)
    if [text for text, _ in blocks] != [unit.text for unit in document.units]:
        document.warnings.append('dom_alignment_mismatch')
        return
    located = [(unit, node) for unit, (_, node) in zip(document.units, blocks)]
    tables = soup.find_all('table')
    table_ids = {id(tag): f'table:{index + 1}' for index, tag in enumerate(tables)}
    table_parents: dict[int, dict[str, str | None]] = {}
    outer: dict[str, str | None] = dict.fromkeys(_PATH)
    quote_path: dict[str, str | None] = dict.fromkeys(_PATH)
    quote_depth = 0
    quote_id: str | None = None
    quote_units: list[LegalUnit] = []
    awaiting_quote = False
    intro_article: str | None = None
    structured = False
    last_article: tuple[int, str] | None = None
    after_table = False
    persistent_exclusion = False
    for unit, node in located:
        table_tag = _ancestor(node, {'table'})
        if not quote_depth and (re.match(r'^PHỤ\s+LỤC\b', unit.text, re.I)
                or outer['article'] and re.match(r'^(?:Nơi\s+nhận\s*:|(?:TM\.|KT\.|TL\.|TUQ\.)\s)', unit.text, re.I)):
            persistent_exclusion = True
        excluded = persistent_exclusion or _ancestor(node, {'blockquote', 'footer'}) is not None
        if excluded:
            outer = dict.fromkeys(_PATH)
            structured, after_table = False, False
            _assign(unit, outer)
            unit.kind, unit.label, unit.citation_verified = 'text', None, False
            if table_tag is None:
                continue
        if table_tag is not None:
            table_parents.setdefault(id(table_tag), outer.copy() if not quote_depth and not awaiting_quote else dict.fromkeys(_PATH))
            unit.table_id = table_ids[id(table_tag)]
            unit.scope_id = unit.table_id
            unit.scope_kind = 'table'
            after_table = True
            continue
        paragraph = _ancestor(node, {'p'})
        classes = paragraph.get('class', []) if paragraph else []
        heading = _heading(unit.text)
        markup = heading is not None and {'article': 'prov-article', 'clause': 'prov-clause', 'point': 'prov-item'}.get(heading[0]) in classes
        starts_quote = bool(re.match(r'^[“«]\s*(?:Điều\s+\d|\d+\.\s|[a-zđ]\)\s)', unit.text, re.I))
        if structured and (quote_depth or starts_quote):
            if not quote_depth:
                quote_path = dict.fromkeys(_PATH)
                if awaiting_quote:
                    quote_path['article'] = intro_article
                quote_id = f'quote:{unit.start}'
                quote_units = []
            quoted_heading = _heading(unit.text.lstrip('“«').strip())
            if quoted_heading:
                _set_path(quote_path, *quoted_heading)
            _assign(unit, outer)
            unit.scope_kind, unit.scope_id = 'quote', quote_id
            unit.quoted_path = {key: value for key, value in quote_path.items() if value is not None}
            unit.target_ref = 'UNRESOLVED'
            unit.kind, unit.label = quoted_heading if quoted_heading else ('text', None)
            unit.citation_verified = False
            quote_units.append(unit)
            quote_depth += unit.text.count('“') + unit.text.count('«') - unit.text.count('”') - unit.text.count('»')
            if quote_depth <= 0:
                quote_depth = 0
                awaiting_quote = False
                for quoted_unit in quote_units:
                    quoted_unit.citation_verified = outer['article'] is not None
            continue
        if markup and not awaiting_quote:
            assert heading is not None
            kind, label = heading
            if kind == 'article':
                order = (int(re.match(r'\d+', label).group()), label.lstrip('0123456789').lower())
                if last_article is not None and order <= last_article:
                    structured = False
                    outer = dict.fromkeys(_PATH)
                    continue
                last_article = order
            if kind == 'article' or outer['article'] and (kind != 'point' or outer['clause']):
                _set_path(outer, kind, label)
                structured = True
                _assign(unit, outer)
                unit.kind, unit.label, unit.citation_verified = kind, label, True
                awaiting_quote = bool(_INTRO.search(unit.text))
                targets = set(re.findall(r'\bĐiều\s+(\d+[a-z]?)\b', unit.text, re.I)) if awaiting_quote else set()
                intro_article = next(iter(targets)) if len(targets) == 1 else None
                after_table = False
                continue
        if unit.citation_verified and not awaiting_quote:
            outer = {key: getattr(unit, key) for key in _PATH}
            if unit.kind == 'article' and unit.article:
                last_article = (int(re.match(r'\d+', unit.article).group()), unit.article.lstrip('0123456789').lower())
        elif not awaiting_quote and (structured or after_table) and outer['article']:
            if (starts_quote or _INTRO.search(unit.text) or _ancestor(node, {'blockquote', 'footer'}) is not None
                    or re.match(r'^(?:Nơi nhận:|PHỤ LỤC|KT\.|TM\.)', unit.text, re.I)):
                structured, after_table = False, False
                outer = dict.fromkeys(_PATH)
                continue
            if heading:
                kind, label = heading
                if kind not in {'clause', 'point'} or kind == 'point' and not outer['clause']:
                    structured, after_table = False, False
                    outer = dict.fromkeys(_PATH)
                    continue
                _set_path(outer, kind, label)
                unit.kind, unit.label = kind, label
            _assign(unit, outer)
            unit.citation_verified = True
            awaiting_quote = bool(_INTRO.search(unit.text))
    if quote_depth or awaiting_quote:
        document.warnings.append('unresolved_amendment_scope')
    for tag in tables:
        table = _table(document, tag, table_ids[id(tag)], located, table_parents.get(id(tag), dict.fromkeys(_PATH)))
        if table is None:
            continue
        document.tables.append(table)
        for unit, node in located:
            if _ancestor(node, {'table'}) is tag:
                unit.article, unit.clause, unit.point = table.article, table.clause, table.point
                unit.citation_verified = table.citation_verified
