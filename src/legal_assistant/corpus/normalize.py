from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from pydantic import BaseModel, Field


class LegalUnit(BaseModel):
    kind: str
    label: str | None = None
    text: str
    start: int
    end: int
    part: str | None = None
    chapter: str | None = None
    section: str | None = None
    article: str | None = None
    clause: str | None = None
    point: str | None = None
    citation_verified: bool = False
    scope_kind: str = 'body'
    scope_id: str | None = None
    quoted_path: dict[str, str] = Field(default_factory=dict)
    target_ref: str | None = None
    table_id: str | None = None


class TableCell(BaseModel):
    row: int
    column: int
    rowspan: int = 1
    colspan: int = 1
    text: str
    start: int
    end: int
    is_header: bool = False


class LegalTable(BaseModel):
    table_id: str
    start: int
    end: int
    kind: str
    article: str | None = None
    clause: str | None = None
    point: str | None = None
    citation_verified: bool = False
    cells: list[TableCell] = Field(default_factory=list)
    facts: list[dict[str, str]] = Field(default_factory=list)


class NormalizedDocument(BaseModel):
    document_id: str
    source_identifier: str | None = None
    source_url: str
    source_hash: str
    fetched_at: datetime | None = None
    source_status_label: str | None = None
    title: str | None = None
    document_number: str | None = None
    document_type: str | None = None
    effective_status: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    source_text: str
    units: list[LegalUnit] = Field(default_factory=list)
    tables: list[LegalTable] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    normalization_visible_tokens: int = 0
    normalization_source_tokens: int = 0
    normalization_coverage_complete: bool = False


_HEADINGS = (
    ('part', re.compile(r'^(?:PH\u1ea6N|Ph\u1ea7n)\s+([IVXLCDM]+|\d+)\b')),
    ('chapter', re.compile(r'^(?:CH\u01af\u01a0NG|Ch\u01b0\u01a1ng)\s+([IVXLCDM]+|\d+)\b')),
    ('section', re.compile(r'^(?:M\u1ee4C|M\u1ee5c)\s+([IVXLCDM]+|\d+)\b')),
    ('article', re.compile(r'^(?:\u0110I\u1ec0U|\u0110i\u1ec1u)\s+(\d+[a-zA-Z]?)\s*[.:]?(?:\s|$)')),
    ('clause', re.compile(r'^(\d+)\.\s+')),
    ('point', re.compile(r'^([a-z\u0111])\)\s+', re.IGNORECASE)),
)


def _source_blocks(html: str) -> tuple[list[tuple[str, str | None]], list[str]]:
    soup = BeautifulSoup(html, 'lxml')
    for tag in soup(['script', 'style']):
        tag.decompose()
    blocks: list[tuple[str, str | None]] = []
    buffer: list[str] = []
    boundary_tags = {'p', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'div', 'tr', 'td', 'th', 'ul', 'ol', 'blockquote', 'table', 'section', 'header', 'footer', 'br', 'hr'}

    def flush(scope: str | None) -> None:
        value = ' '.join(' '.join(buffer).split())
        if value:
            blocks.append((value, scope))
        buffer.clear()

    def visit(node: Tag, scope: str | None = None) -> None:
        for child in node.children:
            if isinstance(child, Comment):
                continue
            if isinstance(child, NavigableString):
                if child.strip():
                    buffer.append(str(child).strip())
            elif isinstance(child, Tag):
                boundary = child.name in boundary_tags
                if boundary:
                    flush(scope)
                child_scope = {'blockquote': 'blockquote_scope', 'table': 'table_scope', 'footer': 'footer_scope'}.get(child.name, scope)
                visit(child, child_scope)
                if boundary:
                    flush(child_scope)

    visit(soup)
    flush(None)
    return blocks, ' '.join(soup.stripped_strings).split()


def _date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def normalize_document(document_id: str, source_url: str, source_hash: str, data: dict[str, object], *, source_identifier: str | None = None, fetched_at: datetime | str | None = None, source_status_label: str | None = None, parser_mode: Literal['legacy', 'enhanced'] = 'enhanced') -> NormalizedDocument:
    if parser_mode not in ('legacy', 'enhanced'):
        raise ValueError('parser_mode must be legacy or enhanced')
    content = data.get('documentContent')
    html = content.get('content') if isinstance(content, dict) else None
    blocks, visible_tokens = _source_blocks(html) if isinstance(html, str) else ([], [])
    lines = [line for line, _ in blocks]
    source_text = '\n'.join(lines)
    doc_type = data.get('docType')
    status = data.get('effStatus')
    result = NormalizedDocument(
        document_id=document_id,
        source_identifier=source_identifier,
        source_url=source_url,
        source_hash=source_hash,
        fetched_at=fetched_at,
        source_status_label=source_status_label,
        title=data.get('title') if isinstance(data.get('title'), str) else None,
        document_number=data.get('docNum') if isinstance(data.get('docNum'), str) else None,
        document_type=doc_type.get('name') if isinstance(doc_type, dict) else None,
        effective_status=status.get('name') if isinstance(status, dict) else None,
        effective_from=_date(data.get('effFrom')),
        effective_to=_date(data.get('effTo')),
        source_text=source_text,
        normalization_visible_tokens=len(visible_tokens),
        normalization_source_tokens=len(source_text.split()),
        normalization_coverage_complete=visible_tokens == source_text.split(),
    )
    if not result.normalization_coverage_complete:
        result.warnings.append('normalization_text_mismatch')
    path: dict[str, str | None] = {key: None for key in ('part', 'chapter', 'section', 'article', 'clause', 'point')}
    position = 0
    last_article: tuple[int, str] | None = None
    persistent_scope: str | None = None
    quote_open = False
    amendment_scope = False
    for line, html_scope in blocks:
        start = position
        position += len(line) + 1
        if re.match(r'^phụ\s+lục\b', line, re.IGNORECASE):
            persistent_scope = 'appendix_scope'
        elif last_article is not None and re.match(r'^(?:nơi\s+nhận\s*:|(?:TM\.|KT\.|TL\.|TUQ\.)\s|CHỦ TỊCH\b|THỦ TƯỚNG\b|BỘ TRƯỞNG\b)', line, re.IGNORECASE):
            persistent_scope = 'footer_scope'
        amendment_intro = bool(re.search(r'(?:sửa đổi|bổ sung|thay thế).*như sau\s*(?:[:：]|$)', line, re.IGNORECASE))
        if amendment_intro:
            amendment_scope = True
        starts_quote = bool(re.match(r'^[“"«]', line) or re.search(r'[“"«]\s*(?:(?:Điều|ĐIỀU)\s+\d|\d+\.\s|[a-zđ]\)\s)', line, re.IGNORECASE))
        quoted = quote_open or starts_quote
        if starts_quote:
            quote_open = True
        if quote_open and (re.search(r'[”»]\s*[.;,]?$', line) or (line.endswith('"') and (not starts_quote or line.count('"') > 1))):
            quote_open = False
        scope = persistent_scope or html_scope or ('amendment_scope' if amendment_scope else None) or ('quoted_provision' if quoted else None)
        match = next(((kind, regex.match(line)) for kind, regex in _HEADINGS if regex.match(line)), None)
        # shortcut: amendment scope has no reliable plain-text end marker; keep the remainder discovery-only until source-specific review.
        if match and match[0] == 'article' and not amendment_scope and not quoted and not html_scope and not persistent_scope:
            found = match[1]
            assert found is not None
            article_order = (int(re.match(r'\d+', found.group(1)).group()), found.group(1).lstrip('0123456789').lower())
            if last_article is not None and article_order <= last_article:
                scope = 'nonmonotonic_article'
            else:
                last_article = article_order
                scope = None
        if scope:
            path['article'] = path['clause'] = path['point'] = None
            result.warnings.append(f'{scope} at offset {start}')
            result.units.append(LegalUnit(kind='text', text=line, start=start, end=start + len(line), **path))
            continue
        if match:
            kind, found = match
            assert found is not None
            path[kind] = found.group(1)
            keys = list(path)
            for lower in keys[keys.index(kind) + 1:]:
                path[lower] = None
            verified = kind in {'article', 'clause', 'point'} and path['article'] is not None
            if kind == 'point' and path['clause'] is None:
                verified = False
                result.warnings.append(f'orphan point at offset {start}')
                path['article'] = path['point'] = None
            elif kind == 'clause' and path['article'] is None:
                result.warnings.append(f'orphan clause at offset {start}')
                path['clause'] = None
        else:
            kind, verified = 'text', path['article'] is not None
            if re.match(r'^(?:\u0110i\u1ec1u|\u0110I\u1ec0U)\b', line):
                result.warnings.append(f'unverified article heading at offset {start}')
                path['article'] = path['clause'] = path['point'] = None
                verified = False
            elif re.match(r'^\d+\.\s+', line) and path['article'] is None:
                result.warnings.append(f'orphan clause at offset {start}')
        result.units.append(LegalUnit(kind=kind, label=path.get(kind), text=line, start=start, end=start + len(line), citation_verified=verified, **path))
    if parser_mode == 'enhanced' and isinstance(html, str):
        from .structure import enhance_document

        enhance_document(result, html)
    return result
