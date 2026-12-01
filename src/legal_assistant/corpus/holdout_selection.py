"""Select unseen sources using raw metadata only, before either parser runs."""
from __future__ import annotations

import json
import re
from hashlib import sha256
from pathlib import Path

from bs4 import BeautifulSoup

from .audit import _safe_path
from .verified import _digest, parser_fingerprint, validate_index


def text_fingerprint(html: str) -> str:
    text = BeautifulSoup(html, 'lxml').get_text(' ', strip=True)
    return sha256(re.sub(r'\s+', '', text).casefold().encode()).hexdigest()


def raw_group(title: str, html: str) -> str:
    if re.search(r'sửa đổi|bổ sung', title.casefold()):
        return 'amendment'
    soup = BeautifulSoup(html, 'lxml')
    if any(sum(bool(re.fullmatch(r'\d+(?:[.,]\d+)*%?', c.get_text(strip=True)))
               for c in table.find_all(['td', 'th'])) >= 6 for table in soup.find_all('table')):
        return 'numeric_table'
    return 'general'


def select_holdout(index: dict, prior_pilots: list[Path]) -> dict:
    validate_index(index)
    excluded_ids: set[str] = set()
    excluded_numbers: set[str] = set()
    excluded_text: set[str] = set()
    prior_hashes = {}
    for path in sorted(prior_pilots):
        prior_hashes[str(path)] = _digest(path)
        for line in path.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            doc = json.loads(line)
            excluded_ids.add(doc['document_id'])
            if doc.get('document_number'):
                excluded_numbers.add(doc['document_number'].strip().casefold())
            # Same text canonicalization as raw HTML, without interpreting text as markup.
            excluded_text.add(sha256(re.sub(r'\s+', '', doc['source_text']).casefold().encode()).hexdigest())
    # Fixed quotas prevent selecting only short, straightforward circulars.
    targets = {(kind, group): 1 for kind in ('Nghị định', 'Thông tư')
               for group in ('general', 'amendment', 'numeric_table')}
    targets[('Luật', 'general')] = 3
    targets[('Quyết định', 'general')] = 1
    seed = 'legal-unseen-pilot10-20261118-v1'
    chosen = []
    bindings = {}
    seen_text = set(excluded_text)
    seen_numbers = set(excluded_numbers)
    scanned = 0
    for ref in sorted(index['records'], key=lambda r: sha256((seed + r['source_id']).encode()).hexdigest()):
        sid = ref['source_id']
        if sid in excluded_ids:
            continue
        artifacts = {a['kind']: a for a in ref['record']['artifacts']}
        if not {'document_json', 'document_html'} <= artifacts.keys():
            continue
        paths = {kind: _safe_path(Path(ref['root']), artifacts[kind]['relative_path'])
                 for kind in ('document_json', 'document_html')}
        if any(p is None for p in paths.values()):
            raise ValueError('unsafe selection artifact path')
        # Restrict review size, not parser performance; include medium-length documents.
        if not 20000 <= paths['document_html'].stat().st_size <= 220000:
            continue
        scanned += 1
        payload = paths['document_json'].read_bytes()
        data = json.loads(payload).get('data')
        if not isinstance(data, dict):
            continue
        kind = (data.get('docType') or {}).get('name')
        number = (data.get('docNum') or '').strip().casefold()
        if kind not in {'Luật', 'Nghị định', 'Thông tư', 'Quyết định'} or number in seen_numbers:
            continue
        if not any(count for (candidate_kind, _), count in targets.items() if candidate_kind == kind):
            continue
        html_bytes = paths['document_html'].read_bytes()
        html = html_bytes.decode('utf-8-sig')
        group = raw_group(data.get('title') or '', html)
        if not targets.get((kind, group)):
            continue
        fingerprint = text_fingerprint(html)
        if fingerprint in seen_text:
            continue
        digests = {'document_json': sha256(payload).hexdigest(), 'document_html': sha256(html_bytes).hexdigest()}
        if any(digests[k] != artifacts[k]['sha256'] for k in digests):
            raise ValueError(f'selection source hash mismatch: {sid}')
        targets[(kind, group)] -= 1
        seen_text.add(fingerprint)
        seen_numbers.add(number)
        bindings[sid] = digests
        chosen.append(dict(source_id=sid, document_type=kind, group=group, title=data.get('title'),
                           document_number=data.get('docNum'), html_bytes=len(html_bytes),
                           canonical_text_sha256=fingerprint, source_url=ref['record']['canonical_url']))
        if len(chosen) == 10:
            break
    if len(chosen) != 10:
        raise ValueError(f'cannot fill frozen raw-source quotas: {targets}')
    return dict(schema_version='unseen-paired-selection-v1', selection_seed=seed,
                index_sha256=index['index_sha256'], parser_sha256=parser_fingerprint(),
                document_ids=[d['source_id'] for d in chosen], records=chosen,
                document_groups={d['source_id']: d['group'] for d in chosen},
                excluded_document_ids=sorted(excluded_ids), excluded_document_numbers=sorted(excluded_numbers),
                prior_pilot_sha256=prior_hashes, source_sha256_by_id=bindings,
                metadata_candidates_scanned=scanned, split='heldout',
                policy='Seeded SHA256 order; 20–220 KB HTML; 3 general laws, decrees/circulars each general/amendment/numeric table, 1 general decision; exclusions by ID, number and whitespace/case-normalized full text. No fuzzy semantic deduplication. No parser predictions used.')
