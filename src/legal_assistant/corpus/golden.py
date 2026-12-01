"""Versioned human-reviewed chunk regression data; never inferred retrieval gold."""
from __future__ import annotations

import json
import platform
from hashlib import sha256
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Literal

from pydantic import BaseModel

from .audit import _safe_path
from .chunking import LegalChunk, validate_chunk_coverage
from .experiment import _load_pilot
from .normalize import NormalizedDocument
from .review_audit import audit_review, _intersection, _length
from .verified import _digest


class ReviewedChunk(BaseModel):
    chunk: LegalChunk
    decision: Literal['accept', 'reject', 'discovery']
    reviewer: str
    notes: str


class GoldenSet(BaseModel):
    schema_version: Literal['human-chunk-regression-v1'] = 'human-chunk-regression-v1'
    label_scope: Literal['content_boundaries', 'content_boundaries_hierarchy']
    split: Literal['regression'] = 'regression'
    evaluation_only: Literal[True] = True
    human_legal_citation_gold: Literal[False] = False
    documents: list[NormalizedDocument]
    records: list[ReviewedChunk]


def _json(path: Path, value: object) -> None:
    with path.open('x', encoding='utf8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def freeze_golden(pilot: Path, review_csv: Path, output: Path, *,
                  label_scope: Literal['content_boundaries', 'content_boundaries_hierarchy'] = 'content_boundaries') -> dict:
    """Copy validated review labels without changing their source or legal references."""
    import csv
    import io

    if output.exists():
        raise FileExistsError(output)
    audit = audit_review(pilot, review_csv)
    if not audit['valid']:
        raise ValueError('invalid review: ' + '; '.join(audit['errors']))
    if audit['totals']['decisions']['pending'] or not audit['totals']['decisions']['accept']:
        raise ValueError('golden set requires complete review and accepted evidence')
    manifest, docs, chunks = _load_pilot(pilot)
    if not all(doc.normalization_coverage_complete for doc in docs):
        raise ValueError('normalization retention failed')
    review_bytes = review_csv.read_bytes()
    manifest_bytes = (pilot/'pilot_manifest.json').read_bytes()
    if sha256(review_bytes).hexdigest() != audit['csv_sha256'] or sha256(manifest_bytes).hexdigest() != audit['manifest_sha256']:
        raise ValueError('review or pilot changed during freeze')
    rows = {r['chunk_id']: r for r in csv.DictReader(io.StringIO(review_bytes.decode(audit['encoding'])))}
    records = [ReviewedChunk(chunk=c, decision=rows[c.chunk_id]['decision'],
                              reviewer=rows[c.chunk_id]['reviewer'], notes=rows[c.chunk_id]['notes'])
               for group in chunks.values() for c in sorted(group, key=lambda c:c.source_start)]
    golden = GoldenSet(label_scope=label_scope, documents=docs, records=records)
    result = dict(schema_version='human-chunk-regression-manifest-v1', dataset_version=output.name,
                  created_at=datetime.now(timezone.utc).isoformat(), label_scope=label_scope,
                  split='regression', evaluation_only=True, human_legal_citation_gold=False,
                  source_pilot=str(pilot), source_review_csv=str(review_csv),
                  source_review_sha256=audit['csv_sha256'], source_manifest_sha256=audit['manifest_sha256'],
                  parser_sha256=manifest.get('parser_sha256'), parser_mode=manifest.get('parser_mode'),
                  input_manifest_sha256=manifest.get('input_manifest_sha256'), max_chars=manifest.get('max_chars'),
                  document_ids=[d.document_id for d in docs], document_count=len(docs),
                  excluded_document_ids=manifest.get('failed_document_ids', []),
                  decisions=audit['totals']['decisions'], reviewed_chunk_count=len(records),
                  interpretation='Approved content/boundary regression. Path scores measure agreement with the frozen output; they are human hierarchy labels only when label_scope explicitly includes hierarchy. Discovery remains non-citable. No QA or retrieval gold.')
    output.mkdir(parents=True)
    _json(output/'golden.json', golden.model_dump(mode='json'))
    (output/'review.csv').write_bytes(review_bytes)
    (output/'source-pilot-manifest.json').write_bytes(manifest_bytes)
    _json(output/'review-audit.json', audit)
    result['output_sha256'] = {name:_digest(output/name) for name in
                              ('golden.json','review.csv','source-pilot-manifest.json','review-audit.json')}
    _json(output/'manifest.json', result)
    return result


def _read_golden(root: Path) -> tuple[dict, GoldenSet]:
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf8'))
    required = {'golden.json','review.csv','source-pilot-manifest.json','review-audit.json'}
    if set(manifest.get('output_sha256', {})) != required:
        raise ValueError('golden manifest hash bindings incomplete')
    for name, digest in manifest['output_sha256'].items():
        path = _safe_path(root, name)
        if path is None or not path.is_file() or _digest(path) != digest:
            raise ValueError(f'golden artifact hash mismatch: {name}')
    golden = GoldenSet.model_validate_json((root/'golden.json').read_bytes())
    docs = {doc.document_id:doc for doc in golden.documents}
    if len(docs) != len(golden.documents) or set(docs) != set(manifest['document_ids']):
        raise ValueError('golden document identity mismatch')
    ids = [r.chunk.chunk_id for r in golden.records]
    if len(set(ids)) != len(ids) or len(ids) != manifest['reviewed_chunk_count']:
        raise ValueError('golden reviewed chunk identity mismatch')
    if any(r.chunk.document_id not in docs or not r.reviewer.strip() for r in golden.records):
        raise ValueError('invalid golden review identity')
    for sid, doc in docs.items():
        validate_chunk_coverage(doc, [r.chunk for r in golden.records if r.chunk.document_id == sid])
    return manifest, golden


def _path(chunk: LegalChunk) -> tuple:
    # Scope/table instance IDs may be renamed without changing a legal path.
    return tuple(getattr(chunk, k) for k in ('part','chapter','section','article','clause','point',
                 'citation_verified','scope_kind','quoted_path','target_ref','table_kind','table_facts'))


def _metrics(counts: dict) -> dict:
    def ratio(numerator, denominator):
        return numerator/denominator if denominator else None
    precision = ratio(counts['boundary_matches'], counts['predicted_boundaries'])
    recall = ratio(counts['boundary_matches'], counts['expected_boundaries'])
    f1 = 2*precision*recall/(precision+recall) if precision is not None and recall is not None and precision+recall else 0 if counts['expected_boundaries'] else None
    return dict(accepted_content_recall=ratio(counts['accepted_covered_chars'],counts['accepted_chars']),
                approved_path_agreement=ratio(counts['path_matching_chars'],counts['accepted_chars']),
                accepted_boundary_precision=precision, accepted_boundary_recall=recall, accepted_boundary_f1=f1,
                discovery_citation_leakage=ratio(counts['discovery_cited_chars'],counts['discovery_chars']),
                reject_citation_leakage=ratio(counts['reject_cited_chars'],counts['reject_chars']))


def score_golden(golden_dir: Path, candidate_pilot: Path) -> dict:
    """Use source coordinates, not chunk IDs; missing documents remain in denominators."""
    started = perf_counter()
    manifest, golden = _read_golden(golden_dir)
    candidate_manifest, documents, chunks = _load_pilot(candidate_pilot)
    candidates = {doc.document_id:doc for doc in documents}
    rows = []
    incompatible = []
    missing = []
    invalid = []
    for doc in golden.documents:
        sid = doc.document_id
        prediction = candidates.get(sid)
        if prediction and any(getattr(prediction,key) != getattr(doc,key) for key in
                              ('source_hash','source_text','source_identifier','source_url')):
            incompatible.append(sid)
            rows.append(dict(document_id=sid, status='source_changed_not_comparable', metrics=None))
            continue
        if prediction is None:
            missing.append(sid)
        elif not prediction.normalization_coverage_complete:
            invalid.append(sid)
        predicted = chunks.get(sid, []) if prediction and sid not in invalid else []
        records = [r for r in golden.records if r.chunk.document_id == sid]
        intervals = {decision:[[r.chunk.source_start,r.chunk.source_end] for r in records if r.decision==decision]
                     for decision in ('accept','reject','discovery')}
        all_spans = [[c.source_start,c.source_end] for c in predicted]
        cited = [[c.source_start,c.source_end] for c in predicted if c.citation_verified]
        approved = [r.chunk for r in records if r.decision=='accept']
        matching = [[max(a.source_start,c.source_start),min(a.source_end,c.source_end)]
                    for a in approved for c in predicted if _path(a)==_path(c)
                    and max(a.source_start,c.source_start)<min(a.source_end,c.source_end)]
        expected_boundaries = {(edge,offset) for c in approved for edge,offset in [('start',c.source_start),('end',c.source_end)]}
        candidate_boundaries = {(edge,offset) for c in predicted
            if _intersection([[c.source_start,c.source_end]],intervals['accept'])
            for edge,offset in [('start',c.source_start),('end',c.source_end)]}
        counts = dict(accepted_chars=_length(intervals['accept']),
                      accepted_covered_chars=_intersection(intervals['accept'],all_spans),
                      path_matching_chars=_length(matching),
                      discovery_chars=_length(intervals['discovery']), discovery_cited_chars=_intersection(intervals['discovery'],cited),
                      reject_chars=_length(intervals['reject']), reject_cited_chars=_intersection(intervals['reject'],cited),
                      expected_boundaries=len(expected_boundaries), predicted_boundaries=len(candidate_boundaries),
                      boundary_matches=len(expected_boundaries & candidate_boundaries))
        rows.append(dict(document_id=sid, status='missing' if not prediction else 'normalization_failed' if sid in invalid else 'scored',
                         counts=counts, metrics=_metrics(counts)))
    aggregate = {key:sum(row.get('counts',{}).get(key,0) for row in rows) for key in rows[0].get('counts',{})}
    # A changed source has no safe coordinate mapping: never silently grade only the remainder.
    metrics = None if incompatible else _metrics(aggregate)
    passed = bool(metrics and not missing and not invalid and all(metrics[k]==1 for k in
        ('accepted_content_recall','approved_path_agreement','accepted_boundary_f1')) and
        all(metrics[k] in (0,None) for k in ('discovery_citation_leakage','reject_citation_leakage')))
    lock = Path(__file__).resolve().parents[3]/'uv.lock'
    return dict(schema_version='human-chunk-regression-score-v1',
                status='source_changed_not_comparable' if incompatible else 'scored_with_failures' if missing or invalid else 'scored',
                golden_version=manifest['dataset_version'], golden_manifest_sha256=_digest(golden_dir/'manifest.json'),
                golden_parser_sha256=manifest.get('parser_sha256'),
                candidate_manifest_sha256=_digest(candidate_pilot/'pilot_manifest.json'),
                candidate_parser_sha256=candidate_manifest.get('parser_sha256'), evaluator_sha256=_digest(Path(__file__)),
                dependency_lock_sha256=_digest(lock), python_version=platform.python_version(),
                label_scope=golden.label_scope, split='regression', human_legal_citation_gold=False,
                document_count=len(golden.documents), reviewed_chunk_count=len(golden.records),
                missing_document_ids=missing, invalid_document_ids=invalid, incompatible_source_ids=incompatible,
                extra_candidate_document_ids=sorted(set(candidates)-{d.document_id for d in golden.documents}),
                metrics=metrics, counts=None if incompatible else aggregate, regression_pass=passed, documents=rows,
                interpretation='Character-weighted source overlap and exact tagged boundaries. Approved path agreement preserves reviewed baseline metadata; it is not independent legal correctness. Discovery/reject citation leakage must remain zero. Missing/failed documents score zero; changed source coordinates refuse aggregate scoring. No retrieval or answer score.',
                elapsed_seconds=perf_counter()-started)
