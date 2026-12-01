"""Intrinsic development metrics against independently source-audited spans.

The reference is development evidence, not a human-verified legal benchmark.
All offsets refer to the frozen, exact NormalizedDocument.source_text.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from typing import Any

from .chunking import LegalChunk
from .normalize import NormalizedDocument


_PATH = ('article', 'clause', 'point')
_STRATA = {'vbpl:27903': 'easy', 'vbpl:167013': 'easy', 'vbpl:183982': 'easy', 'vbpl:186138': 'easy', 'vbpl:187098': 'amendment', 'vbpl:176185': 'table'}
_DEFINITIONS = {
    'heading_boundaries': 'Exact (source start, article/clause/point kind) outer-body heading matches; size-based chunk splits are not headings.',
    'quote_heading_boundaries': 'Exact heading starts and kinds within quotation scope, scored separately from outer-body headings.',
    'host_hierarchy': 'Reference legal units with non-null host article whose entire span is covered by predicted units all carrying the same host article/clause/point; extra reference hierarchy levels are also checked when present. Preamble/footer units with null article are excluded.',
    'quote_scope': 'Reference quotation units entirely covered by predicted units explicitly marked quote.',
    'quoted_hierarchy': 'Reference quotation units entirely covered by predicted quote-scope units whose local quoted_path article/clause/point exactly match the reference; omitted keys and explicit null are equivalent. This measures quoted local references separately from host hierarchy.',
    'table_parent': 'Reference tables exactly matched by source span with correct kind and full host article/clause/point.',
    'table_facts': 'Exact (table source span, key, value) multiset matches for data-table header/value facts. Decimal strings are never normalized.',
    'legal_character_coverage': 'Unique non-whitespace source characters in reference legal units covered by validated exact-source chunks / all such reference characters.',
    'source_integrity': 'Exact-source non-whitespace chunk characters / all emitted non-whitespace chunk characters; invalid text, offsets or provenance reject evaluation.',
    'discovery_only_share': 'Non-whitespace characters in unverified chunks / all emitted chunk characters; descriptive, not a quality score.',
}


def _ratio(numerator: int, denominator: int) -> dict[str, Any]:
    return {'numerator': numerator, 'denominator': denominator, 'value': numerator / denominator if denominator else None}


def _prf(matched: int, predicted: int, reference: int) -> dict[str, Any]:
    return {'matched': matched, 'predicted': predicted, 'reference': reference,
            'precision': matched / predicted if predicted else None,
            'recall': matched / reference if reference else None,
            'f1': 2 * matched / (predicted + reference) if predicted + reference else None}


def _span(item: Any) -> tuple[int, int]:
    if isinstance(item, dict):
        return item.get('source_start', item.get('start')), item.get('source_end', item.get('end'))
    return getattr(item, 'source_start', getattr(item, 'start', None)), getattr(item, 'source_end', getattr(item, 'end', None))


def _valid_span(start: Any, end: Any, length: int) -> bool:
    return type(start) is int and type(end) is int and 0 <= start < end <= length


def _get(item: Any, key: str, default: Any = None) -> Any:
    return item.get(key, default) if isinstance(item, dict) else getattr(item, key, default)


def _same_path(predicted: Any, gold: dict[str, Any]) -> bool:
    keys = (*_PATH, *(key for key in ('part', 'chapter', 'section') if key in gold))
    return all(_get(predicted, key) == gold.get(key) for key in keys)


def _covered_units(doc: NormalizedDocument, gold: dict[str, Any], *, quote: bool = False, quoted_path: bool = False) -> bool:
    start, end = gold['start'], gold['end']
    cursor = start
    for unit in sorted((u for u in doc.units if u.start < end and u.end > start), key=lambda u: u.start):
        if unit.start > cursor or (getattr(unit, 'scope_kind', 'body') != 'quote' if quote else not _same_path(unit, gold)):
            return False
        if quoted_path and not _same_path(getattr(unit, 'quoted_path', {}), gold.get('quoted_path', {})):
            return False
        cursor = max(cursor, unit.end)
    return cursor >= end


def _heading_set(units: list[Any], quoted: bool) -> set[tuple[int, str]]:
    return {(_get(u, 'start'), _get(u, 'kind')) for u in units
            if _get(u, 'kind') in _PATH and ((_get(u, 'scope_kind', 'body') == 'quote') == quoted)
            and (quoted or _get(u, 'scope_kind', 'body') in {None, 'body'})}


def _facts(tables: list[Any]) -> Counter:
    facts: Counter = Counter()
    for table in tables:
        if _get(table, 'kind') != 'data':
            continue
        for fact in _get(table, 'facts', []):
            key, value = _get(fact, 'key'), _get(fact, 'value')
            if not isinstance(key, str) or not isinstance(value, str):
                raise ValueError('table facts require exact string keys and values')
            facts[(*_span(table), key, value)] += 1
    return facts


def _measure(doc: NormalizedDocument, chunks: list[LegalChunk], entry: dict[str, Any]) -> dict[str, Any]:
    source = doc.source_text
    previous_unit_end = 0
    for unit in sorted(doc.units, key=lambda u: u.start):
        if not _valid_span(unit.start, unit.end, len(source)) or unit.start < previous_unit_end:
            raise ValueError('invalid or overlapping predicted unit span')
        previous_unit_end = unit.end
    emitted: set[int] = set()
    discovery: set[int] = set()
    previous_end = 0
    ids: set[str] = set()
    for chunk in sorted(chunks, key=lambda c: c.source_start):
        start, end = _span(chunk)
        if chunk.chunk_id in ids or not _valid_span(start, end, len(source)) or start < previous_end:
            raise ValueError('invalid, duplicate or overlapping chunk source span')
        ids.add(chunk.chunk_id)
        if chunk.content != source[start:end]:
            raise ValueError('chunk source text mismatch')
        for key in ('document_id', 'source_hash', 'source_url', 'source_identifier', 'fetched_at', 'source_status_label'):
            if getattr(chunk, key) != getattr(doc, key):
                raise ValueError('chunk provenance mismatch')
        positions = {i for i in range(start, end) if not source[i].isspace()}
        emitted.update(positions)
        if not chunk.citation_verified:
            discovery.update(positions)
        previous_end = end
    gold_units = entry['units']
    legal = [u for u in gold_units if u.get('article') is not None]
    legal_chars = {i for u in legal for i in range(u['start'], u['end']) if not source[i].isspace()}
    quotes = [u for u in gold_units if u.get('scope_kind') == 'quote']
    result = {}
    for name, quoted in (('heading_boundaries', False), ('quote_heading_boundaries', True)):
        predicted, gold = _heading_set(doc.units, quoted), _heading_set(gold_units, quoted)
        result[name] = _prf(len(predicted & gold), len(predicted), len(gold))
    result['host_hierarchy'] = _ratio(sum(_covered_units(doc, u) for u in legal), len(legal))
    result['quote_scope'] = _ratio(sum(_covered_units(doc, u, quote=True) for u in quotes), len(quotes))
    result['quoted_hierarchy'] = _ratio(sum(_covered_units(doc, u, quote=True, quoted_path=True) for u in quotes), len(quotes))
    gold_tables = entry.get('tables', [])
    predicted_tables = list(getattr(doc, 'tables', []))
    for table in predicted_tables:
        if not _valid_span(*_span(table), len(source)):
            raise ValueError('invalid predicted table span')
    result['table_parent'] = _ratio(sum(any(_span(t) == _span(g) and _get(t, 'kind') == g['kind'] and _same_path(t, g) for t in predicted_tables) for g in gold_tables), len(gold_tables))
    predicted_facts, gold_facts = _facts(predicted_tables), _facts(gold_tables)
    result['table_facts'] = _prf(sum((predicted_facts & gold_facts).values()), sum(predicted_facts.values()), sum(gold_facts.values()))
    result['legal_character_coverage'] = _ratio(len(legal_chars & emitted), len(legal_chars))
    result['source_integrity'] = _ratio(len(emitted), len(emitted))
    result['discovery_only_share'] = _ratio(len(discovery), len(emitted))
    return result


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result = {}
    for key in _DEFINITIONS:
        metrics = [row['metrics'][key] for row in rows]
        if key in {'heading_boundaries', 'quote_heading_boundaries', 'table_facts'}:
            result[key] = _prf(*(sum(m[field] for m in metrics) for field in ('matched', 'predicted', 'reference')))
        else:
            result[key] = _ratio(*(sum(m[field] for m in metrics) for field in ('numerator', 'denominator')))
    return result


def measure_structure(documents: list[NormalizedDocument], chunks: dict[str, list[LegalChunk]], reference: dict) -> dict:
    """Measure the same frozen documents; reject unbound or malformed references."""
    if reference.get('schema_version') != 'source-reference-v1' or reference.get('annotation_origin') != 'agent_source_audited' or reference.get('human_reviewed') is not False or not reference.get('baseline_manifest_sha256'):
        raise ValueError('unsupported or unbound source reference')
    entries = reference.get('documents', [])
    ids = [d.document_id for d in documents]
    ref_ids = [e['document_id'] for e in entries]
    if len(set(ids)) != len(ids) or len(set(ref_ids)) != len(ref_ids) or set(ids) != set(ref_ids) or set(chunks) != set(ids):
        raise ValueError('duplicate or missing reference/document/chunk IDs')
    by_id = {d.document_id: d for d in documents}
    rows = []
    for entry in entries:
        doc = by_id[entry['document_id']]
        if entry.get('source_hash') != doc.source_hash or entry.get('source_text_sha256') != sha256(doc.source_text.encode('utf-8')).hexdigest():
            raise ValueError('reference source hash or text digest mismatch')
        spans: set[tuple[int, int]] = set()
        for unit in entry['units']:
            span = unit['start'], unit['end']
            if not _valid_span(*span, len(doc.source_text)) or span in spans:
                raise ValueError('invalid or duplicate reference unit span')
            if unit.get('excluded_reason') or unit.get('review_status') in {'unknown', 'needs_review', 'unresolved'}:
                raise ValueError('unresolved reference unit requires explicit adjudication')
            spans.add(span)
        table_ids = [t['table_index'] for t in entry.get('tables', [])]
        if len(set(table_ids)) != len(table_ids) or any(not _valid_span(*_span(t), len(doc.source_text)) for t in entry.get('tables', [])):
            raise ValueError('invalid or duplicate reference table span/index')
        stratum = entry.get('stratum', _STRATA.get(doc.document_id, 'unassigned'))
        rows.append({'document_id': doc.document_id, 'stratum': stratum, 'metrics': _measure(doc, chunks[doc.document_id], entry)})
    return {'schema_version': 'structural-metrics-v1', 'annotation_origin': reference['annotation_origin'], 'human_reviewed': False,
            'baseline_manifest_sha256': reference['baseline_manifest_sha256'], 'document_count': len(rows),
            'metric_definitions': _DEFINITIONS, 'per_document': rows, 'aggregate': _aggregate(rows),
            'per_stratum': {group: _aggregate([r for r in rows if r['stratum'] == group]) for group in ('easy', 'amendment', 'table')}}
