from __future__ import annotations

from bisect import bisect_left, bisect_right
from hashlib import sha256
from datetime import datetime

from pydantic import BaseModel, Field

from .normalize import LegalTable, LegalUnit, NormalizedDocument


class LegalChunk(BaseModel):
    chunk_id: str
    document_id: str
    source_identifier: str | None = None
    source_url: str
    source_hash: str
    fetched_at: datetime | None = None
    source_status_label: str | None = None
    source_start: int
    source_end: int
    content: str
    embed_text: str
    heading: str | None = None
    part: str | None = None
    chapter: str | None = None
    section: str | None = None
    article: str | None = None
    clause: str | None = None
    point: str | None = None
    chunk_part: int = 1
    citation_verified: bool = False
    effective_status: str | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    warnings: list[str] = Field(default_factory=list)
    scope_kind: str = 'body'
    scope_id: str | None = None
    quoted_path: dict[str, str] = Field(default_factory=dict)
    target_ref: str | None = None
    table_id: str | None = None
    table_kind: str | None = None
    table_facts: list[dict[str, str]] = Field(default_factory=list)


def _pieces(text: str, limit: int) -> list[tuple[int, int]]:
    if limit < 1:
        raise ValueError('max_chars must be positive')
    return [(i, min(i + limit, len(text))) for i in range(0, len(text), limit)]


def _table_pieces(table: LegalTable, unit: LegalUnit, limit: int) -> list[tuple[int, int]]:
    cells = sorted((c for c in table.cells if c.start < c.end), key=lambda c: c.start)
    if not cells:
        return _pieces(unit.text,limit)
    if cells[0].start < unit.start or cells[-1].end > unit.end:
        raise ValueError('table cells do not bound source block')
    rows: list[list] = []
    for cell in cells:
        if not rows or rows[-1][-1].row != cell.row:
            rows.append([])
        rows[-1].append(cell)
    spans = [(unit.start,cells[0].start-1)] if cells[0].start-1 > unit.start else []
    for row in rows:
        if row[-1].end-row[0].start <= limit:
            spans.append((row[0].start,row[-1].end))
        else:
            # Keep even an oversized cell atomic; a numeric value must never be cut in half.
            spans.extend((cell.start,cell.end) for cell in row)
    if cells[-1].end+1 < unit.end:
        spans.append((cells[-1].end+1,unit.end))
    merged = []
    for start,end in spans:
        if merged and end-merged[-1][0] <= limit:
            merged[-1] = (merged[-1][0],end)
        else:
            merged.append((start,end))
    return [(start-unit.start,end-unit.start) for start,end in merged]


def _unit_chunks(doc: NormalizedDocument, unit: LegalUnit, max_chars: int, context: str) -> list[LegalChunk]:
    path = {key: getattr(unit, key) for key in ('part', 'chapter', 'section', 'article', 'clause', 'point')}
    verified = unit.article is not None and unit.citation_verified
    if not verified:
        path['article'] = path['clause'] = path['point'] = None
    prefix = ' | '.join(str(value) for value in (doc.document_number, doc.title) if value)
    hierarchy = ' / '.join(f'{key}:{value}' for key, value in path.items() if value)
    heading = unit.text if unit.kind in {'article', 'clause', 'point'} else None
    table = next((t for t in doc.tables if t.table_id == unit.table_id), None) if unit.table_id else None
    pieces = _table_pieces(table, unit, max_chars) if table else _pieces(unit.text, max_chars)
    parts = []
    for sequence, (start, end) in enumerate(pieces, 1):
        content = unit.text[start:end]
        source_start, source_end = unit.start + start, unit.start + end
        key = '|'.join(str(value) for value in (doc.document_id, doc.source_hash, source_start, source_end, hierarchy))
        if unit.scope_id:
            key += '|' + unit.scope_id
        scope_context = ''
        if unit.scope_kind == 'quote':
            local_path = ' / '.join(f'{key}:{value}' for key, value in unit.quoted_path.items())
            scope_context = f'quote within source provision; quoted local path {local_path}; target reference unverified'
        elif table:
            headers = list(dict.fromkeys(c.text for c in table.cells if c.is_header and c.text))
            facts = ' ; '.join(f'{f["key"]} -> {f["value"]}' for f in table.facts)
            scope_context = f'table {table.table_id} ({table.kind}) | headers: {" / ".join(headers)}'
            if facts:
                scope_context += ' | source header/value pairs: ' + facts
        warnings = [] if verified else ['unverified_citation_path']
        if table and len(content) > max_chars:
            warnings.append('oversized_table_cell')
        parts.append(LegalChunk(
            chunk_id=sha256(key.encode('utf-8')).hexdigest(),
            document_id=doc.document_id,
            source_identifier=doc.source_identifier,
            source_url=doc.source_url,
            source_hash=doc.source_hash,
            fetched_at=doc.fetched_at,
            source_status_label=doc.source_status_label,
            source_start=source_start,
            source_end=source_end,
            content=content,
            embed_text=' | '.join(value for value in (prefix, hierarchy, context, scope_context, content) if value),
            heading=heading,
            chunk_part=sequence,
            citation_verified=verified,
            effective_status=doc.effective_status,
            effective_from=doc.effective_from.isoformat() if doc.effective_from else None,
            effective_to=doc.effective_to.isoformat() if doc.effective_to else None,
            warnings=warnings,
            scope_kind=unit.scope_kind,
            scope_id=unit.scope_id,
            quoted_path=unit.quoted_path,
            target_ref=unit.target_ref,
            table_id=unit.table_id,
            table_kind=table.kind if table else None,
            table_facts=table.facts if table else [],
            **path,
        ))
    return parts


def chunk_document(doc: NormalizedDocument, *, max_chars: int = 1800) -> list[LegalChunk]:
    if max_chars < 1:
        raise ValueError('max_chars must be positive')
    chunks = []
    headings: dict[str, str] = {}
    def emit(unit: LegalUnit) -> None:
        if unit.kind in {'part', 'chapter', 'section'}:
            headings.clear()
            return
        if unit.scope_kind == 'body' and unit.kind == 'article':
            headings.clear()
        elif unit.scope_kind == 'body' and unit.kind == 'clause':
            headings.pop('clause', None)
            headings.pop('point', None)
        elif unit.scope_kind == 'body' and unit.kind == 'point':
            headings.pop('point', None)
        context = ' | '.join(headings[key][:300] for key in ('article', 'clause', 'point') if key in headings)
        chunks.extend(_unit_chunks(doc, unit, max_chars, context))
        if unit.citation_verified and unit.scope_kind == 'body' and unit.kind in {'article', 'clause', 'point'}:
            headings[unit.kind] = unit.text.split('\n', 1)[0]

    pending: LegalUnit | None = None
    for unit in doc.units:
        if pending is not None and pending.kind not in {'part', 'chapter', 'section'} and unit.kind == 'text' and pending.citation_verified == unit.citation_verified and all(
            getattr(pending, key) == getattr(unit, key) for key in ('part', 'chapter', 'section', 'article', 'clause', 'point', 'scope_kind', 'scope_id', 'table_id', 'quoted_path')
        ) and unit.start == pending.end + 1:
            pending = pending.model_copy(update={'text': doc.source_text[pending.start:unit.end], 'end': unit.end})
            continue
        if pending is not None:
            emit(pending)
        pending = unit
    if pending is not None:
        emit(pending)
    return chunks


def validate_chunk_coverage(doc: NormalizedDocument, chunks: list[LegalChunk]) -> None:
    spans = sorted(chunks, key=lambda chunk: (chunk.source_start, chunk.source_end))
    ids: set[str] = set()
    previous_end = 0
    unit_starts = [unit.start for unit in doc.units]
    unit_ends = [unit.end for unit in doc.units]
    path_keys = ('part', 'chapter', 'section', 'article', 'clause', 'point', 'scope_kind', 'scope_id', 'table_id', 'quoted_path')
    for chunk in spans:
        if chunk.chunk_id in ids:
            raise ValueError('duplicate chunk ID')
        ids.add(chunk.chunk_id)
        if any(getattr(chunk, key) != getattr(doc, key) for key in ('document_id', 'source_hash', 'source_url', 'source_identifier', 'fetched_at', 'source_status_label')):
            raise ValueError('chunk provenance mismatch')
        if not 0 <= chunk.source_start < chunk.source_end <= len(doc.source_text):
            raise ValueError('chunk source offset mismatch')
        if chunk.source_start < previous_end:
            raise ValueError('overlapping chunk spans')
        if chunk.source_end > len(doc.source_text) or doc.source_text[chunk.source_start:chunk.source_end] != chunk.content:
            raise ValueError('chunk source offset mismatch')
        table = next((t for t in doc.tables if t.table_id == chunk.table_id), None) if chunk.table_id else None
        if chunk.table_id and (table is None or chunk.table_kind != table.kind or chunk.table_facts != table.facts or not table.start <= chunk.source_start < chunk.source_end <= table.end):
            raise ValueError('chunk table metadata mismatch')
        underlying = doc.units[bisect_right(unit_ends, chunk.source_start):bisect_left(unit_starts, chunk.source_end)]
        if not underlying or chunk.source_start < underlying[0].start or chunk.source_end > underlying[-1].end:
            raise ValueError('chunk source offset outside units')
        if any(any(getattr(unit, key) != getattr(underlying[0], key) for key in path_keys) or unit.citation_verified != underlying[0].citation_verified for unit in underlying):
            raise ValueError('chunk crosses citation paths')
        if chunk.citation_verified:
            if not chunk.article or any(not unit.citation_verified or any(getattr(chunk, key) != getattr(unit, key) for key in path_keys) for unit in underlying):
                raise ValueError('chunk citation path mismatch')
        elif any(getattr(chunk, key) is not None for key in ('article', 'clause', 'point')):
            raise ValueError('unverified chunk has precise citation path')
        previous_end = chunk.source_end
    position = 0
    for unit in doc.units:
        if unit.kind in {'part', 'chapter', 'section'}:
            continue
        while position < len(spans) and spans[position].source_end <= unit.start:
            position += 1
        cursor = unit.start
        next_position = position
        while cursor < unit.end:
            if next_position >= len(spans) or spans[next_position].source_start > cursor:
                raise ValueError(f'uncovered source span at {unit.start}')
            cursor = min(unit.end, spans[next_position].source_end)
            if cursor < unit.end:
                next_position += 1
