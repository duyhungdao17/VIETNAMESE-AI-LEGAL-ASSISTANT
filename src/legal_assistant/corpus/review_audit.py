"""Read-only audit of content review, without creating legal citation gold."""
from __future__ import annotations

import base64
import csv
import io
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .review import review_config_sha256


_DECISIONS = ('accept', 'reject', 'discovery', 'pending')
_BOUND = ('document_id', 'source_hash', 'source_start', 'source_end', 'article', 'clause', 'point')


def _length(intervals: list[list[int]]) -> int:
    merged: list[list[int]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    return sum(end - start for start, end in merged)


def _intersection(left: list[list[int]], right: list[list[int]]) -> int:
    return _length([[max(a, c), min(b, d)] for a, b in left for c, d in right if max(a, c) < min(b, d)])


def audit_review(pilotdir: Path, csvpath: Path) -> dict:
    """Validate a historical CSV against its own frozen pilot, never today's parser."""
    manifest_bytes = (pilotdir / 'pilot_manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    errors: list[str] = []
    hashes = {}
    required = {'documents.jsonl', 'chunks.jsonl', 'discovery_chunks.jsonl'}
    if not required <= manifest.get('output_sha256', {}).keys():
        errors.append('missing required frozen output hashes')
    for name, digest in manifest.get('output_sha256', {}).items():
        path = (pilotdir / name).resolve()
        if not path.is_relative_to(pilotdir.resolve()) or not path.is_file():
            errors.append(f'unsafe or missing artifact: {name}')
            continue
        hashes[name] = sha256(path.read_bytes()).hexdigest()
        if hashes[name] != digest:
            errors.append(f'artifact hash mismatch: {name}')
    documents = [json.loads(line) for line in (pilotdir / 'documents.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    chunks = [json.loads(line) for name in ('chunks.jsonl', 'discovery_chunks.jsonl')
              for line in (pilotdir / name).read_text(encoding='utf-8').splitlines() if line.strip()]
    by_id = {chunk['chunk_id']: chunk for chunk in chunks}
    docs = {doc['document_id']: doc for doc in documents}
    if len(by_id) != len(chunks):
        errors.append('duplicate frozen chunk IDs')
    if len(docs) != len(documents) or set(docs) != set(manifest.get('document_ids', [])):
        errors.append('document IDs disagree with manifest')
    for chunk in chunks:
        doc = docs.get(chunk['document_id'])
        start, end = chunk['source_start'], chunk['source_end']
        if (doc is None or chunk['source_hash'] != doc['source_hash'] or
                not 0 <= start < end <= len(doc['source_text']) or
                chunk['content'] != doc['source_text'][start:end]):
            errors.append(f'frozen chunk source binding invalid: {chunk["chunk_id"]}')
    raw = csvpath.read_bytes()
    try:
        text = raw.decode('utf-8-sig')
        encoding = 'utf-8-sig'
    except UnicodeDecodeError:
        text = raw.decode('cp1252')
        encoding = 'cp1252'
    reader = csv.DictReader(io.StringIO(text, newline=''))
    fields = ['chunk_id', *_BOUND, 'citation_verified', 'review_config_sha256', 'decision', 'reviewer', 'notes']
    if not reader.fieldnames or set(reader.fieldnames) != set(fields) or len(reader.fieldnames) != len(fields):
        errors.append('missing, unknown or duplicate CSV columns')
    rows = list(reader)
    seen: Counter = Counter()
    notes = []
    reports = {}
    for doc in documents:
        reports[doc['document_id']] = dict(document_id=doc['document_id'], source_hash=doc['source_hash'],
            source_text_sha256=sha256(doc['source_text'].encode('utf-8')).hexdigest(), source_chars=len(doc['source_text']),
            decisions={d: 0 for d in _DECISIONS}, reviewers={}, notes_count=0, accepted_parser_discovery=0,
            intervals={d: [] for d in _DECISIONS})
    config = review_config_sha256(manifest)
    for index, row in enumerate(rows, 2):
        cid = row.get('chunk_id', '')
        seen[cid] += 1
        chunk = by_id.get(cid)
        row_errors = []
        if chunk is None or seen[cid] > 1:
            row_errors.append('unknown or duplicate chunk ID')
        if row.get('review_config_sha256') != config:
            row_errors.append('configuration fingerprint changed')
        if row.get('decision') not in _DECISIONS:
            row_errors.append('unknown decision')
        if not (row.get('reviewer') or '').strip():
            row_errors.append('empty reviewer')
        if None in row or any(value is None for value in row.values()):
            row_errors.append('malformed CSV row')
        if chunk:
            for key in _BOUND:
                expected = str(chunk[key]) if chunk.get(key) is not None else ''
                if row.get(key) != expected:
                    row_errors.append(f'immutable {key} changed')
            if (row.get('citation_verified') or '').lower() != str(chunk['citation_verified']).lower():
                row_errors.append('immutable citation_verified changed')
        errors.extend(f'CSV row {index}: {error}' for error in row_errors)
        note = row.get('notes') or ''
        if note:
            notes.append(dict(csv_row=index, chunk_id=cid, document_id=row.get('document_id'), text=note,
                raw_field_base64=base64.b64encode(note.encode('cp1252' if encoding == 'cp1252' else 'utf-8')).decode('ascii')))
        report = reports.get(row.get('document_id'))
        if report:
            decision = row.get('decision', '')
            report['decisions'][decision] = report['decisions'].get(decision, 0) + 1
            reviewer = row.get('reviewer') or ''
            report['reviewers'][reviewer] = report['reviewers'].get(reviewer, 0) + 1
            report['notes_count'] += bool(note)
            if chunk and decision == 'accept' and not chunk['citation_verified']:
                report['accepted_parser_discovery'] += 1
            if not row_errors:
                report['intervals'][decision].append([chunk['source_start'], chunk['source_end']])
    missing = sorted(set(by_id) - set(seen))
    if missing:
        errors.append(f'missing review chunk IDs: {missing}')
    if not chunks:
        errors.append('empty frozen chunk set')
    totals = dict(row_count=len(rows), expected_chunk_count=len(chunks),
        decisions={d: sum(row.get('decision') == d for row in rows) for d in _DECISIONS},
        reviewers=dict(Counter(row.get('reviewer') or '' for row in rows)), notes_count=len(notes),
        parser_discovery_count=sum(not c['citation_verified'] for c in chunks),
        accepted_parser_discovery=sum(r['accepted_parser_discovery'] for r in reports.values()))
    for report in reports.values():
        report['coverage'] = {d + '_chars': _length(report['intervals'][d]) for d in _DECISIONS}
        report['coverage']['chunked_chars'] = _length([[c['source_start'], c['source_end']] for c in chunks if c['document_id'] == report['document_id']])
    totals['coverage'] = {key: sum(r['coverage'][key] for r in reports.values())
                          for key in ('accept_chars', 'reject_chars', 'discovery_chars', 'pending_chars', 'chunked_chars')}
    valid = not errors
    return dict(schema_version='human-content-review-audit-v1', pilot_path=str(pilotdir), csv_path=str(csvpath),
        manifest_sha256=sha256(manifest_bytes).hexdigest(), csv_sha256=sha256(raw).hexdigest(), artifact_sha256=hashes,
        configuration_sha256=config, parser_sha256=manifest.get('parser_sha256'), parser_version=manifest.get('parser_version'),
        dataset_version=manifest.get('dataset_version'), document_splits=manifest.get('document_splits'),
        encoding=encoding, notes_lossy=encoding == 'cp1252',
        raw_csv_base64=base64.b64encode(raw).decode('ascii') if encoding == 'cp1252' else None,
        valid=valid, errors=errors, totals=totals, documents=list(reports.values()), notes=notes,
        content_acceptance_rate=totals['decisions']['accept']/len(rows) if valid and rows else None,
        legal_citation_gold=False, interpretation='User-confirmed content acceptance only; parser citation predictions remain unverified. Discovery is a separate decision, excluded from accepted content.')


def compare_reviews(oldpilot: Path, newpilot: Path, oldcsv: Path, newcsv: Path) -> dict:
    old, new = audit_review(oldpilot, oldcsv), audit_review(newpilot, newcsv)
    olddocs = {doc['document_id']: doc for doc in old['documents']}
    newdocs = {doc['document_id']: doc for doc in new['documents']}
    comparable = old['valid'] and new['valid'] and olddocs.keys() == newdocs.keys() and all(
        olddocs[key]['source_hash'] == newdocs[key]['source_hash'] and
        olddocs[key]['source_text_sha256'] == newdocs[key]['source_text_sha256'] for key in olddocs)
    docs = []
    if comparable:
        for key, before in olddocs.items():
            after = newdocs[key]
            transitions = {f'{a}_to_{b}_chars': _intersection(before['intervals'][a], after['intervals'][b])
                           for a in _DECISIONS for b in _DECISIONS}
            matched = _intersection([span for spans in before['intervals'].values() for span in spans],
                                    [span for spans in after['intervals'].values() for span in spans])
            docs.append(dict(document_id=key, source_hash=before['source_hash'], old=before['coverage'],
                             new=after['coverage'], old_chunked_not_new_chars=before['coverage']['chunked_chars']-matched,
                             new_chunked_not_old_chars=after['coverage']['chunked_chars']-matched, **transitions))
    totals = {key: sum(doc[key] for doc in docs) for key in docs[0] if key.endswith('_chars')} if docs else {}
    return dict(schema_version='human-review-comparison-v1', split='development', old=old, new=new,
        comparable=comparable, documents=docs, transitions=totals,
        limitations=['Same six development documents; previous test-labelled documents have now informed development.',
            'Different chunk granularities: compare source-character unions and document outcomes, not chunk ID pairs.',
            'Rows and source characters are dependent observations; no significance test or population generalization.',
            'Content decisions are not hierarchy labels, retrieval gold, or verified legal citations.',
            'Legacy notes have damaged Vietnamese text; raw CSV bytes preserved without reconstruction.'])
