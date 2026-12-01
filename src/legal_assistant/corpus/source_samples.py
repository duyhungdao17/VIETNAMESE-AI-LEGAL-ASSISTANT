"""Diagnostic comparison against independently selected raw-source excerpts."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .normalize import NormalizedDocument
from .verified import _digest


def score_sample(doc: NormalizedDocument, sample: dict) -> dict:
    pattern = r'\s+'.join(re.escape(word) for word in sample['match_text'].split())
    if not pattern:
        raise ValueError('empty source sample')
    matches = list(re.finditer(pattern, doc.source_text))
    row = dict(sample_id=sample['sample_id'], alignment='unique' if len(matches) == 1 else 'ambiguous' if matches else 'missing',
               evaluated_fields=sample['evaluated_fields'], fields_match={}, all_evaluated_fields_match=None)
    if len(matches) != 1:
        return row
    start, end = matches[0].span()
    units = [u for u in doc.units if u.start < end and u.end > start]
    row.update(source_start=start, source_end=end, predicted_units=[
        {field: getattr(u, field) for field in sample['evaluated_fields'] if field != 'source_cells'} for u in units])
    for field in sample['evaluated_fields']:
        if field == 'source_cells':
            actual = [' '.join(c.text.split()) for t in doc.tables for c in t.cells if start <= c.start and c.end <= end]
            row['predicted_cells'] = actual
            row['fields_match'][field] = actual == sample['expected'][field]
        else:
            row['fields_match'][field] = bool(units) and all(getattr(u, field) == sample['expected'][field] for u in units)
    if sample['evaluated_fields']:
        row['all_evaluated_fields_match'] = all(row['fields_match'].values())
    return row


def score_source_samples(run: Path, reference: Path) -> dict:
    seal = json.loads((run/'seal-manifest.json').read_text(encoding='utf8'))
    for name, digest in seal['output_sha256'].items():
        if _digest(run/name) != digest:
            raise ValueError(f'run seal mismatch: {name}')
    report = json.loads((run/'holdout-report.json').read_text(encoding='utf8'))
    frozen = json.loads((run/'frozen-config.json').read_text(encoding='utf8'))
    ref = json.loads(reference.read_text(encoding='utf8'))
    selection_file = Path(ref['selection_file'])
    if _digest(selection_file) != ref['selection_sha256']:
        raise ValueError('sample selection changed')
    if json.loads(selection_file.read_text(encoding='utf8')) != frozen['selection']:
        raise ValueError('sample selection differs from run')
    samples = ref['samples']
    if len({s['sample_id'] for s in samples}) != len(samples):
        raise ValueError('duplicate sample ID')
    arms = {}
    for mode in ('legacy', 'enhanced'):
        documents = {d.document_id: d for line in (run/mode/'documents.jsonl').read_text(encoding='utf8').splitlines()
                     if line.strip() for d in [NormalizedDocument.model_validate_json(line)]}
        rows = []
        for case in report['documents']:
            sid = case['document_id']
            doc = documents.get(sid)
            if doc is None:
                diagnostic = json.loads((run/case[mode]['diagnostic_path']).read_text(encoding='utf8'))
                doc = NormalizedDocument.model_validate(diagnostic['document'])
            for sample in (s for s in samples if s['document_id'] == sid):
                if sample['source_html_sha256'] != doc.source_hash:
                    raise ValueError('sample source hash mismatch')
                row = score_sample(doc, sample)
                row.update(document_id=sid, pipeline_status=case[mode]['status'], support_status=sample['support_status'])
                rows.append(row)
        if len(rows) != len(samples):
            raise ValueError('sample document missing from run')
        scored = [r for r in rows if r['all_evaluated_fields_match'] is not None]
        arms[mode] = dict(sample_count=len(rows), aligned=sum(r['alignment']=='unique' for r in rows),
                          supported_sample_count=sum(bool(r['evaluated_fields']) for r in rows),
                          scored_sample_count=len(scored), matching_samples=sum(r['all_evaluated_fields_match'] for r in scored),
                          unscored_samples=[r['sample_id'] for r in rows if r['all_evaluated_fields_match'] is None], rows=rows)
    return dict(annotation_origin='independent_agent_raw_source_samples', human_reviewed=False,
                sampled_not_full_accuracy=True, reference_sha256=_digest(reference),
                run_seal_sha256=_digest(run/'seal-manifest.json'), selection_sha256=ref['selection_sha256'],
                policy='Exact expected fields on every overlapping normalized unit; literal table cells in order; whitespace-only alignment. Quarantined documents remain diagnostic-only. Missing/ambiguous alignment reported without guessing. Unsupported samples have no score.',
                arms=arms)
