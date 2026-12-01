"""Frozen, offline parser comparison; automatic checks are not legal accuracy."""
from __future__ import annotations

import json
import platform
import re
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from .audit import _safe_path
from .chunking import LegalChunk, chunk_document, validate_chunk_coverage
from .normalize import NormalizedDocument
from .pilot import PARSER_VERSION
from .review import _size_stats, write_review_bundle
from .verified import (
    _digest, _fingerprint, _json, load_verified_document, parser_fingerprint,
    validate_index,
)


def _validate_selection(index: dict, selection: dict) -> dict[str, dict]:
    validate_index(index)
    if selection.get('index_sha256') != index['index_sha256']:
        raise ValueError('selection index mismatch')
    if selection.get('parser_sha256') != parser_fingerprint():
        raise ValueError('selection parser mismatch')
    ids = selection.get('document_ids', [])
    if len(ids) != 10 or any(not isinstance(sid, str) for sid in ids) or len(set(ids)) != 10:
        raise ValueError('holdout requires exactly 10 distinct document IDs')
    if set(ids) & set(selection.get('excluded_document_ids', [])):
        raise ValueError('holdout overlap with excluded document IDs')
    refs = {ref['source_id']: ref for ref in index['records']}
    if not set(ids) <= refs.keys():
        raise ValueError('holdout document absent from verified index')
    bindings = selection.get('source_sha256_by_id', {})
    if set(bindings) != set(ids):
        raise ValueError('selection source bindings incomplete')
    for sid in ids:
        ref = refs[sid]
        for kind in ('document_json', 'document_html'):
            artifacts = [a for a in ref['record']['artifacts'] if a['kind'] == kind]
            if len(artifacts) != 1:
                raise ValueError('selection source artifact missing or duplicated')
            artifact = artifacts[0]
            path = _safe_path(Path(ref['root']), artifact.get('relative_path'))
            if path is None or not path.is_file() or bindings[sid].get(kind) != artifact.get('sha256') or _digest(path) != bindings[sid][kind]:
                raise ValueError('selection source binding mismatch')
    return {sid: refs[sid] for sid in ids}


def _measure(doc: NormalizedDocument, chunks: list[LegalChunk], elapsed: float) -> dict:
    citation_chars = sum(len(c.content) for c in chunks if c.citation_verified)
    discovery_chars = sum(len(c.content) for c in chunks if not c.citation_verified)
    total = citation_chars + discovery_chars
    quotes = [u for u in doc.units if u.scope_kind == 'quote']
    return dict(
        chunk_count=len(chunks), citation_chunk_count=sum(c.citation_verified for c in chunks),
        discovery_chunk_count=sum(not c.citation_verified for c in chunks),
        source_chars=len(doc.source_text), chunk_chars=total,
        citation_chars=citation_chars, discovery_chars=discovery_chars,
        citation_char_share=citation_chars / total if total else 0,
        discovery_char_share=discovery_chars / total if total else 0,
        heading_chars_excluded=sum(u.end-u.start for u in doc.units if u.kind in {'part', 'chapter', 'section'}),
        table_count=len(doc.tables), table_kinds=dict(Counter(t.kind for t in doc.tables)),
        table_fact_count=sum(len(t.facts) for t in doc.tables),
        quote_unit_count=len(quotes), quote_scope_count=len({u.scope_id for u in quotes if u.scope_id}),
        quote_host_path_count=sum(u.article is not None and u.citation_verified for u in quotes),
        quote_local_path_count=sum(bool(u.quoted_path) for u in quotes),
        content_size_chars=_size_stats([len(c.content) for c in chunks]),
        embed_size_chars=_size_stats([len(c.embed_text) for c in chunks]),
        normalization_coverage_complete=doc.normalization_coverage_complete,
        normalization_visible_tokens=doc.normalization_visible_tokens,
        normalization_source_tokens=doc.normalization_source_tokens,
        coverage_validated=True, stable_repeat=True, elapsed_seconds=elapsed,
        parser_warnings=doc.warnings,
    )


def _export_arm(output: Path, index: dict, selection: dict, mode: str,
                documents: list[NormalizedDocument], all_chunks: dict[str, list[LegalChunk]],
                max_chars: int, elapsed: float) -> dict:
    output.mkdir()
    ids = [doc.document_id for doc in documents]
    groups = {sid: selection.get('document_groups', {}).get(sid, 'explicit') for sid in ids}
    manifest = dict(dataset_version='verified-union-heldout10',
                    input_manifest_sha256=index['index_sha256'], parser_version=PARSER_VERSION,
                    parser_sha256=selection['parser_sha256'], parser_mode=mode,
                    selection_version=f'frozen-heldout10-{mode}-v1',
                    selection_sha256=_fingerprint(selection), max_chars=max_chars,
                    document_ids=ids, document_count=len(ids), document_groups=groups,
                    attempted_document_ids=selection['document_ids'],
                    failed_document_ids=[sid for sid in selection['document_ids'] if sid not in ids],
                    document_splits=dict.fromkeys(ids, 'heldout'), elapsed_seconds=elapsed,
                    chunk_count=sum(c.citation_verified for cc in all_chunks.values() for c in cc),
                    discovery_chunk_count=sum(not c.citation_verified for cc in all_chunks.values() for c in cc))
    _json(output / 'verified-index.json', index)
    _json(output / 'pilot_manifest.json', manifest)
    (output / 'documents.jsonl').write_text(''.join(d.model_dump_json() + '\n' for d in documents), encoding='utf-8')
    for filename, verified in (('chunks.jsonl', True), ('discovery_chunks.jsonl', False)):
        (output / filename).write_text(''.join(c.model_dump_json() + '\n' for cc in all_chunks.values() for c in cc if c.citation_verified == verified), encoding='utf-8')
    review = write_review_bundle(output, documents, all_chunks, manifest, groups)
    # The shared review helper drafts parser-derived questions; heldout has no query gold.
    (output / 'gold-draft.jsonl').unlink()
    review.update(gold_status='not_created', draft_case_count=0)
    _json(output / 'report.json', review)
    (output / 'report.md').write_text(
        '# Heldout structural review\n\nAutomatic consistency checks do not measure hierarchy accuracy. '
        'No query gold or retrieval scores were created. Review source text and predicted paths in review.html and review.csv.\n',
        encoding='utf-8')
    page = (output / 'review.html').read_text(encoding='utf-8')
    page = re.sub(r'(?:\s*·\s*)?<a href="gold-draft.jsonl">.*?</a>', '', page)
    (output / 'review.html').write_text(page, encoding='utf-8')
    manifest['output_sha256'] = {p.relative_to(output).as_posix(): _digest(p) for p in sorted(output.rglob('*')) if p.is_file() and p.name not in {'pilot_manifest.json', 'review.csv'}}
    _json(output / 'pilot_manifest.json', manifest)
    return manifest


def run_holdout(index: dict, selection: dict, output: Path, max_chars: int = 1800) -> dict:
    """Compare frozen legacy/enhanced parsing on ten identical, source-bound records."""
    if max_chars < 1:
        raise ValueError('max_chars must be positive')
    if output.exists():
        raise FileExistsError(output)
    refs = _validate_selection(index, selection)
    output.mkdir(parents=True)
    lock = Path(__file__).resolve().parents[3] / 'uv.lock'
    frozen = dict(schema_version='paired-heldout10-v1', selection=selection,
                  selection_sha256=_fingerprint(selection), max_chars=max_chars,
                  modes=['legacy', 'enhanced'], python_version=platform.python_version(),
                  runner_sha256=_digest(Path(__file__)),
                  selector_sha256=_digest(Path(__file__).with_name('holdout_selection.py')),
                  dependency_lock_sha256=_digest(lock),
                  dependency_versions={name: version(name) for name in ('beautifulsoup4', 'lxml', 'pydantic')},
                  frozen_at=datetime.now(timezone.utc).isoformat())
    _json(output / 'frozen-config.json', frozen)
    config_digest = _digest(output / 'frozen-config.json')
    documents = {mode: [] for mode in frozen['modes']}
    chunks_by_mode = {mode: {} for mode in frozen['modes']}
    arm_times = dict.fromkeys(frozen['modes'], 0.0)
    rows = []
    for sid, ref in refs.items():
        row = dict(document_id=sid, source_integrity_verified=True,
                   raw_sha256=selection['source_sha256_by_id'][sid],
                   review_paths={})
        original = None
        for mode in frozen['modes']:
            start = perf_counter()
            doc = load_verified_document(ref, parser_mode=mode)
            identity = (doc.source_text, doc.source_hash, doc.source_url, doc.document_id)
            if original is not None and identity != original:
                raise ValueError('paired source text or provenance mismatch')
            original = identity
            chunks = []
            failure = None
            coverage_validated = False
            stable_repeat = False
            try:
                chunks = chunk_document(doc, max_chars=max_chars)
                validate_chunk_coverage(doc, chunks)
                coverage_validated = True
                elapsed = perf_counter() - start
                repeated_doc = load_verified_document(ref, parser_mode=mode)
                repeated_chunks = chunk_document(repeated_doc, max_chars=max_chars)
                if doc.model_dump() != repeated_doc.model_dump() or [c.model_dump() for c in chunks] != [c.model_dump() for c in repeated_chunks]:
                    raise ValueError('unstable repeated parser or chunk output')
                stable_repeat = True
                if not doc.normalization_coverage_complete:
                    raise ValueError('normalization text retention failed')
            except ValueError as exc:
                failure = str(exc)
                elapsed = perf_counter() - start
            row[mode] = _measure(doc, chunks, elapsed)
            row[mode].update(status='quarantined' if failure else 'completed', error=failure,
                             metrics_validated=failure is None, coverage_validated=coverage_validated,
                             stable_repeat=stable_repeat)
            if failure:
                diagnostic_path = f'diagnostics/{mode}/{len(rows)+1:02}.json'
                path = output / diagnostic_path
                path.parent.mkdir(parents=True, exist_ok=True)
                _json(path, dict(document_id=sid, parser_mode=mode, error=failure,
                                 review_eligible=False, citation_eligible=False,
                                 metrics_validated=False, document=doc.model_dump(mode='json'),
                                 chunks=[chunk.model_dump(mode='json') for chunk in chunks]))
                row[mode]['diagnostic_path'] = diagnostic_path
            else:
                documents[mode].append(doc)
                chunks_by_mode[mode][sid] = chunks
                row['review_paths'][mode] = f'{mode}/review.html#doc-{len(documents[mode])}'
            arm_times[mode] += elapsed
        paired_success = all(row[mode]['status'] == 'completed' for mode in frozen['modes'])
        row['paired_successful'] = paired_success
        row['delta_enhanced_minus_legacy'] = {key: row['enhanced'][key] - row['legacy'][key] for key in (
            'chunk_count', 'citation_chunk_count', 'discovery_chunk_count', 'citation_chars',
            'discovery_chars', 'citation_char_share', 'table_count', 'table_fact_count',
            'quote_host_path_count', 'quote_local_path_count', 'elapsed_seconds')} if paired_success else None
        rows.append(row)
    _validate_selection(index, selection)
    if _digest(output / 'frozen-config.json') != config_digest:
        raise ValueError('frozen configuration changed during run')
    manifests = {mode: _export_arm(output / mode, index, selection, mode, documents[mode], chunks_by_mode[mode], max_chars, arm_times[mode]) for mode in frozen['modes']}
    normalization_complete = all(row[mode]['normalization_coverage_complete'] for row in rows for mode in frozen['modes'])
    failed = {mode: [row['document_id'] for row in rows if row[mode]['status'] == 'quarantined'] for mode in frozen['modes']}
    report = dict(schema_version='paired-heldout10-v1',
                  status='quarantined_failures_awaiting_review' if any(failed.values()) else 'awaiting_independent_human_review',
                  selection_sha256=frozen['selection_sha256'], frozen_config_sha256=config_digest,
                  parser_sha256=selection['parser_sha256'], index_sha256=index['index_sha256'],
                  max_chars=max_chars, document_count=10, attempted_document_count=10, split='heldout',
                  automatic_invariants_pass=normalization_complete and not any(failed.values()),
                  attempted_document_ids=selection['document_ids'], failed_document_ids=failed,
                  paired_successful_document_count=sum(row['paired_successful'] for row in rows),
                  completed_document_count={mode: len(documents[mode]) for mode in frozen['modes']},
                  normalization_coverage_complete=normalization_complete,
                  source_integrity_verified=True, hierarchy_accuracy=None, retrieval_scores=None,
                  metric_definitions=dict(
                      automatic_invariants='Source identity/hash, repeated output stability, source offsets, nonoverlap and chunk coverage; not hierarchy accuracy.',
                      char_share='Citation/discovery content characters divided by all emitted chunk content characters; Unicode characters, not tokens.',
                      table_facts='Source header/value pairs preserved by parser; not validated legal facts.',
                      quote_paths='Counts of quote units carrying predicted host/local paths, not independent correctness.',
                      failures='Quarantined outputs have unvalidated metrics and diagnostic-only document/chunks; paired deltas use only successful pairs.',
                      latency='Per-document parse plus chunk and coverage time in seconds; repeat check and export excluded; legacy runs first.',
                      accuracy='Hierarchy and retrieval quality require independent source labels/query gold; not measured.'),
                  arm_elapsed_seconds=arm_times, documents=rows,
                  arm_manifests={mode: f'{mode}/pilot_manifest.json' for mode in manifests})
    _json(output / 'holdout-report.json', report)
    _validate_selection(index, selection)
    seal = dict(schema_version='paired-heldout10-seal-v1',
                output_sha256={p.relative_to(output).as_posix(): _digest(p) for p in sorted(output.rglob('*')) if p.is_file()})
    _json(output / 'seal-manifest.json', seal)
    return report
