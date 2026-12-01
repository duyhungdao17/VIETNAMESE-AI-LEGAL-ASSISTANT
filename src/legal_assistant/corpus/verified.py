"""Versioned references to verified snapshots, with a human gate before corpus runs."""
from __future__ import annotations

import csv
import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel

from .audit import _safe_path
from .chunking import chunk_document, validate_chunk_coverage
from .normalize import normalize_document
from .pilot import PARSER_VERSION


class SnapshotRef(BaseModel):
    root: str
    dataset_version: str
    manifest_sha256: str
    record_log_sha256: str


def _digest(path: Path) -> str:
    digest = sha256()
    with path.open('rb') as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _json(path: Path, value: object) -> None:
    with path.open('w', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def _fingerprint(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def parser_fingerprint() -> str:
    return _fingerprint({name: _digest(Path(__file__).with_name(name)) for name in ('normalize.py', 'structure.py', 'chunking.py', 'verified.py', 'pilot.py')})


def build_verified_index(roots: list[Path]) -> dict[str, Any]:
    """Deduplicate references only; newest invalid snapshots never fall back silently."""
    if not roots or len({root.resolve() for root in roots}) != len(roots):
        raise ValueError('provide distinct verified dataset roots')
    sources = []
    by_id: dict[str, list[dict]] = {}
    pending: set[str] = set()
    for root in roots:
        root = root.resolve()
        manifest_path = root / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        log = _safe_path(root, manifest.get('record_log_path'))
        if log is None or not log.is_file() or not manifest.get('source_identifier'):
            raise ValueError(f'invalid manifest: {root}')
        source = SnapshotRef(root=str(root), dataset_version=manifest['dataset_version'], manifest_sha256=_digest(manifest_path), record_log_sha256=_digest(log))
        sources.append(source.model_dump())
        seen = set()
        for line in log.open(encoding='utf-8'):
            if not line.strip():
                continue
            record = json.loads(line)
            source_id = record.get('source_id')
            if not isinstance(source_id, str) or ':' not in source_id or source_id in seen:
                raise ValueError(f'invalid/duplicate source ID in {root}: {source_id}')
            seen.add(source_id)
            artifacts = [a for a in record.get('artifacts', []) if a.get('kind') == 'document_json']
            stamp = artifacts[0].get('fetched_at') if len(artifacts) == 1 else None
            try:
                fetched = datetime.fromisoformat(stamp) if isinstance(stamp, str) else None
                if fetched is None or fetched.tzinfo is None:
                    raise ValueError('missing timezone')
                stamp = fetched.astimezone(timezone.utc).isoformat()
            except ValueError:
                stamp = ''
            by_id.setdefault(source_id, []).append(dict(source_id=source_id, root=str(root), dataset_version=source.dataset_version, source_identifier=manifest['source_identifier'], source_base_url=manifest.get('source_base_url'), fetched_at=stamp, record=record))
        if len(seen) != manifest.get('record_count'):
            raise ValueError(f'record count mismatch: {root}')
        pending.update(seed['source_id'] for seed in manifest.get('pending_seeds', []))
    selected, quarantined = [], []
    for source_id, versions in sorted(by_id.items()):
        history = [dict(dataset_version=v['dataset_version'], fetched_at=v['fetched_at'], root=v['root']) for v in versions]
        if any(not version['fetched_at'] for version in versions):
            quarantined.append(dict(source_id=source_id, reason='invalid_snapshot_timestamp', history=history))
            continue
        latest = max(v['fetched_at'] for v in versions)
        winners = [v for v in versions if v['fetched_at'] == latest]
        signatures = {_fingerprint(v['record']['artifacts']) for v in winners}
        if len(signatures) > 1:
            quarantined.append(dict(source_id=source_id, reason='conflicting_latest_snapshots', history=history))
            continue
        chosen = sorted(winners, key=lambda v: v['dataset_version'])[0]
        selected.append(dict(**chosen, history=history))
    for source_id in sorted(pending - set(by_id)):
        quarantined.append(dict(source_id=source_id, reason='unverified_pending', history=[]))
    identity = dict(sources=sources, records=selected, quarantined=quarantined)
    return dict(schema_version='verified-reference-v1', index_sha256=_fingerprint(identity), **identity)


def validate_index(index: dict) -> None:
    identity = {key: index[key] for key in ('sources', 'records', 'quarantined')}
    if _fingerprint(identity) != index['index_sha256']:
        raise ValueError('verified index changed')
    for source in index['sources']:
        root = Path(source['root'])
        manifest_path = root / 'manifest.json'
        if _digest(manifest_path) != source['manifest_sha256']:
            raise ValueError('input manifest changed')
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        log = _safe_path(root, manifest.get('record_log_path'))
        if log is None or _digest(log) != source['record_log_sha256']:
            raise ValueError('input records changed')


def load_verified_document(reference: dict, *, parser_mode: Literal['legacy', 'enhanced'] = 'enhanced'):
    root = Path(reference['root']); record = reference['record']; source_id = reference['source_id']
    payloads = {}
    refs = {}
    expected = source_id.partition(':')[2]
    for kind in ('document_json', 'document_html'):
        matches = [a for a in record.get('artifacts', []) if a.get('kind') == kind]
        if len(matches) != 1:
            raise ValueError('missing_or_duplicate_artifact')
        artifact = matches[0]; path = _safe_path(root, artifact.get('relative_path'))
        if path is None or not path.is_file():
            raise ValueError('missing_or_unsafe_artifact')
        payload = path.read_bytes(); digest = sha256(payload).hexdigest()
        url = artifact.get('source_url', '')
        if digest != artifact.get('sha256') or artifact.get('artifact_id') != 'sha256:' + digest:
            raise ValueError('artifact_hash_mismatch')
        if artifact.get('source_id') != source_id or artifact.get('http_status') != 200 or not artifact.get('fetched_at'):
            raise ValueError('invalid_artifact_provenance')
        try:
            if datetime.fromisoformat(artifact['fetched_at']).tzinfo is None:
                raise ValueError('missing_timezone')
        except (TypeError, ValueError) as exc:
            raise ValueError('invalid_artifact_timestamp') from exc
        if urlsplit(url).scheme not in ('https', 'http') or urlsplit(url).hostname != urlsplit(reference['source_base_url']).hostname or urlsplit(url).path.rstrip('/').rsplit('/', 1)[-1] != expected:
            raise ValueError('artifact_source_identity_mismatch')
        payloads[kind] = payload; refs[kind] = artifact
    canonical = record.get('canonical_url', '')
    canonical_hosts = {urlsplit(reference['source_base_url']).hostname}
    if reference['source_identifier'] in {'vbpl', 'vbpl_gateway'} and 'vbpl-bientap-gateway.moj.gov.vn' in canonical_hosts:
        canonical_hosts.update({'vbpl.vn', 'www.vbpl.vn'})
    if urlsplit(canonical).scheme not in ('https', 'http') or urlsplit(canonical).hostname not in canonical_hosts or urlsplit(canonical).path.rstrip('/').rsplit('/', 1)[-1] != expected:
        raise ValueError('canonical_identity_mismatch')
    if refs['document_html']['source_url'] != refs['document_json']['source_url']:
        raise ValueError('json_html_source_mismatch')
    response = json.loads(payloads['document_json'])
    if not isinstance(response, dict):
        raise ValueError('invalid_document_shape')
    if response.get('success') is False or response.get('statusCode') not in (None, 200):
        raise ValueError('failed_api_response')
    data = response.get('data')
    if not isinstance(data, dict) or str(data.get('id')) != expected:
        raise ValueError('document_identity_mismatch')
    html = payloads['document_html'].decode('utf-8')
    if not isinstance(data.get('documentContent'), dict):
        raise ValueError('invalid_document_shape')
    if data['documentContent'].get('content') != html:
        raise ValueError('json_html_content_mismatch')
    doc = normalize_document(source_id, canonical, refs['document_html']['sha256'], data, source_identifier=reference['source_identifier'], fetched_at=refs['document_html']['fetched_at'], source_status_label=record.get('source_status_label'), parser_mode=parser_mode)
    if not doc.source_text.strip():
        raise ValueError('empty_source_text')
    return doc


def _case_group(doc) -> str:
    title = (doc.title or '').casefold()
    has_amended_provision = any(any(code in w for code in ('amendment_scope', 'quoted_provision', 'blockquote_scope')) for w in doc.warnings)
    if re.search(r'sửa đổi|bổ sung', title):
        return 'amendment' if has_amended_provision else 'unsupported_amendment'
    table_offsets = {int(w.rsplit(' ', 1)[-1]) for w in doc.warnings if w.startswith('table_scope at offset ')}
    has_legal_table = any(u.start in table_offsets and re.match(r'^(?:Điều\s+\d|\d+\.|[a-zđ]\))', u.text) for u in doc.units)
    numeric_cells = sum(u.start in table_offsets and bool(re.fullmatch(r'\d+(?:[.,]\d+)*%?', u.text)) for u in doc.units)
    has_legal_table = has_legal_table or numeric_cells >= 2
    return 'appendix_table' if has_legal_table or any('appendix_scope' in w for w in doc.warnings) else 'simple'


def select_pilot(index: dict) -> tuple[list[str], dict[str, str], dict[str, str]]:
    """Smallest source HTML first, avoiding a full-corpus parse merely to choose six."""
    sizes = {}
    for source in index['sources']:
        directory = Path(source['root']) / 'artifacts'
        if directory.is_dir():
            with os.scandir(directory) as entries:
                sizes.update((str(Path(source['root']) / 'artifacts' / entry.name), entry.stat().st_size) for entry in entries if entry.is_file() and entry.name.endswith('.html'))
    def rank(ref):
        artifact = next((a for a in ref['record'].get('artifacts', []) if a.get('kind') == 'document_html'), {})
        return (sizes.get(str(Path(ref['root']) / artifact.get('relative_path', '')), 10**15), ref['source_id'])
    groups: dict[str, list] = {'simple': [], 'amendment': [], 'appendix_table': []}
    simple_depths: Counter[str] = Counter()
    rejected = {}
    for ref in sorted(index['records'], key=rank):
        try:
            metadata = next(a for a in ref['record'].get('artifacts', []) if a.get('kind') == 'document_json')
            metadata_path = _safe_path(Path(ref['root']), metadata.get('relative_path'))
            if metadata_path is None:
                raise ValueError('unsafe_metadata_path')
            response = json.loads(metadata_path.read_bytes())
            if not isinstance(response, dict):
                raise ValueError('invalid_document_shape')
            data = response.get('data')
            if not isinstance(data, dict) or not isinstance(data.get('docType'), dict) or data['docType'].get('name') != 'Thông tư':
                continue
            doc = load_verified_document(ref)
        except (ValueError, OSError, KeyError, TypeError, StopIteration) as exc:
            rejected[ref['source_id']] = str(exc)
            continue
        if doc.document_type != 'Thông tư' or not any(u.kind == 'article' for u in doc.units):
            continue
        group = _case_group(doc)
        if group == 'unsupported_amendment':
            continue
        if group == 'simple':
            depth = 'point' if any(u.citation_verified and u.point for u in doc.units) else 'clause' if any(u.citation_verified and u.clause for u in doc.units) else 'article'
            if simple_depths[depth] >= (2 if depth == 'clause' else 1):
                continue
            simple_depths[depth] += 1
        if len(groups[group]) < (4 if group == 'simple' else 1):
            groups[group].append(ref['source_id'])
        if len(groups['simple']) == 4 and groups['amendment'] and groups['appendix_table']:
            break
    ids = [source_id for group in groups.values() for source_id in group]
    if len(ids) != 6:
        raise ValueError(f'cannot select six required pilot cases: {groups}')
    return ids, {source_id: key for key, values in groups.items() for source_id in values}, rejected


def build_verified_pilot(index: dict, output: Path, *, document_ids: list[str] | None = None, max_chars: int = 1800) -> dict:
    from .review import write_review_bundle
    validate_index(index)
    if output.exists():
        raise FileExistsError(output)
    if max_chars < 1:
        raise ValueError('max_chars must be positive')
    explicit_selection = document_ids is not None
    if document_ids is None:
        document_ids, groups, rejected = select_pilot(index)
    else:
        groups = dict.fromkeys(document_ids, 'explicit'); rejected = {}
    if not document_ids or len(set(document_ids)) != len(document_ids):
        raise ValueError('provide distinct document IDs')
    refs = {ref['source_id']: ref for ref in index['records']}
    documents = []; all_chunks = {}; start = perf_counter()
    for source_id in document_ids:
        doc = load_verified_document(refs[source_id])
        if explicit_selection:
            groups[source_id] = _case_group(doc)
        chunks = chunk_document(doc, max_chars=max_chars)
        validate_chunk_coverage(doc, chunks)
        if [c.model_dump() for c in chunks] != [c.model_dump() for c in chunk_document(doc, max_chars=max_chars)]:
            raise ValueError('unstable_chunk_output')
        documents.append(doc); all_chunks[source_id] = chunks
    output.mkdir(parents=True)
    manifest = dict(dataset_version='verified-union', input_manifest_sha256=index['index_sha256'], parser_version=PARSER_VERSION, parser_sha256=parser_fingerprint(), selection_version='explicit-source-ids-v1' if explicit_selection else 'six-short-html-strata-v1', max_chars=max_chars, document_ids=document_ids, document_count=len(documents), document_groups=groups, document_splits={sid: 'dev' if i < 4 else 'test' for i, sid in enumerate(document_ids)}, selection_rejected=rejected, elapsed_seconds=perf_counter()-start, chunk_count=sum(c.citation_verified for cc in all_chunks.values() for c in cc), discovery_chunk_count=sum(not c.citation_verified for cc in all_chunks.values() for c in cc))
    _json(output / 'verified-index.json', index)
    _json(output / 'pilot_manifest.json', manifest)
    with (output / 'documents.jsonl').open('w', encoding='utf-8') as f:
        for doc in documents:
            f.write(doc.model_dump_json() + '\n')
    for name, verified in (('chunks.jsonl', True), ('discovery_chunks.jsonl', False)):
        with (output / name).open('w', encoding='utf-8') as f:
            for chunks in all_chunks.values():
                for chunk in chunks:
                    if chunk.citation_verified == verified:
                        f.write(chunk.model_dump_json() + '\n')
    write_review_bundle(output, documents, all_chunks, manifest, groups)
    manifest['output_sha256'] = {name: _digest(output / name) for name in ('documents.jsonl', 'chunks.jsonl', 'discovery_chunks.jsonl', 'verified-index.json')}
    _json(output / 'pilot_manifest.json', manifest)
    return manifest


def validate_approval(index: dict, pilot: Path, review_csv: Path) -> dict:
    from .review import review_config_sha256
    manifest = json.loads((pilot / 'pilot_manifest.json').read_text(encoding='utf-8'))
    if manifest['input_manifest_sha256'] != index['index_sha256'] or manifest['parser_sha256'] != parser_fingerprint():
        raise ValueError('approved inputs or parser changed; rebuild pilot')
    if not {'documents.jsonl', 'chunks.jsonl', 'discovery_chunks.jsonl', 'verified-index.json'} <= manifest.get('output_sha256', {}).keys():
        raise ValueError('missing frozen output hashes')
    for name, digest in manifest['output_sha256'].items():
        path = _safe_path(pilot, name)
        if path is None or _digest(path) != digest:
            raise ValueError('pilot output changed')
    documents = [json.loads(line) for line in (pilot / 'documents.jsonl').open(encoding='utf-8') if line.strip()]
    if not all(doc.get('normalization_coverage_complete', False) for doc in documents):
        raise ValueError('normalization text retention failed; rebuild pilot')
    chunks = {}
    for name in ('chunks.jsonl', 'discovery_chunks.jsonl'):
        for line in (pilot / name).open(encoding='utf-8'):
            c = json.loads(line); chunks[c['chunk_id']] = c
    reviewed = set()
    with review_csv.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            chunk_id = row.get('chunk_id'); c = chunks.get(chunk_id)
            if row.get('review_config_sha256') != review_config_sha256(manifest):
                raise ValueError('review configuration changed; rebuild pilot')
            if c is None or chunk_id in reviewed:
                raise ValueError('unknown or duplicate review chunk')
            reviewed.add(chunk_id)
            expected = 'accept' if c['citation_verified'] else 'discovery'
            if row.get('decision') != expected or not row.get('reviewer', '').strip():
                raise ValueError('pending or rejected manual review; resolve and rebuild pilot')
            for key in ('document_id', 'source_hash', 'source_start', 'source_end', 'article', 'clause', 'point'):
                if row.get(key, '') != str(c.get(key) if c.get(key) is not None else ''):
                    raise ValueError('review path changed; fix parser and rebuild pilot')
    if reviewed != set(chunks) or not chunks:
        raise ValueError('incomplete manual review')
    return manifest


def run_verified_corpus(index: dict, output: Path, *, approved_pilot: Path, review_csv: Path) -> dict:
    """One atomic output per document; restart recomputes only unfinished documents."""
    validate_index(index)
    pilot = validate_approval(index, approved_pilot, review_csv)
    identity = dict(index_sha256=index['index_sha256'], parser_sha256=parser_fingerprint(), max_chars=pilot['max_chars'], approved_pilot_sha256=_digest(approved_pilot / 'pilot_manifest.json'), review_sha256=_digest(review_csv))
    checkpoint = output / 'checkpoint.json'
    if output.exists():
        if not checkpoint.is_file() or json.loads(checkpoint.read_text(encoding='utf-8')) != identity:
            raise ValueError('resume configuration changed')
    else:
        output.mkdir(parents=True); _json(checkpoint, identity)
    start = perf_counter(); counts = Counter(); groups = Counter()
    with (output / 'corpus-manifest.jsonl').open('w', encoding='utf-8') as log:
        for ref in index['records']:
            target = output / (sha256(ref['source_id'].encode()).hexdigest() + '.json')
            if target.exists():
                result = json.loads(target.read_text(encoding='utf-8'))
                if result.get('source_id') != ref['source_id'] or result.get('run_identity') != _fingerprint(identity) or result.get('result_sha256') != _fingerprint({k: v for k, v in result.items() if k != 'result_sha256'}):
                    raise ValueError('corrupt resume output')
            else:
                try:
                    doc = load_verified_document(ref); chunks = chunk_document(doc, max_chars=pilot['max_chars']); validate_chunk_coverage(doc, chunks)
                    if not getattr(doc, 'normalization_coverage_complete', True):
                        raise ValueError('normalization_text_mismatch')
                    result = dict(source_id=ref['source_id'], status='completed', document=doc.model_dump(mode='json'), chunks=[c.model_dump(mode='json') for c in chunks], dataset_version=ref['dataset_version'])
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    result = dict(source_id=ref['source_id'], status='quarantined', reason=str(exc), dataset_version=ref['dataset_version'])
                result['run_identity'] = _fingerprint(identity)
                result['result_sha256'] = _fingerprint(result)
                temporary = target.with_suffix('.tmp'); _json(temporary, result); temporary.replace(target)
            counts[result['status']] += 1
            if result['status'] == 'completed':
                doc = result['document']; groups[(doc.get('document_type') or 'unknown') + '|' + (doc.get('effective_status') or 'unknown')] += 1
            log.write(json.dumps({k: v for k, v in result.items() if k not in ('document', 'chunks')}, ensure_ascii=False) + '\n'); log.flush()
        for rejected in index['quarantined']:
            counts['quarantined'] += 1
            log.write(json.dumps(dict(**rejected, status='quarantined'), ensure_ascii=False) + '\n')
    result = dict(input_count=len(index['records']) + len(index['quarantined']), completed=counts['completed'], quarantined=counts['quarantined'], elapsed_seconds=perf_counter()-start, groups=dict(groups), **identity)
    if result['completed'] + result['quarantined'] != result['input_count']:
        raise ValueError('corpus count reconciliation failed')
    _json(output / 'report.json', result)
    return result
