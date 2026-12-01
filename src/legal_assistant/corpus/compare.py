"""Read-only comparison of two VBPL raw snapshots."""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from lxml import html as lxml_html

from legal_assistant.corpus.audit import _safe_path


def _read_records(root: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]], str]:
    manifest_bytes = (root / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    log_path = _safe_path(root, manifest.get('record_log_path'))
    if log_path is None or not log_path.is_file():
        raise ValueError(f'unsafe or missing record log: {root}')
    records: dict[str, dict[str, Any]] = {}
    for line in log_path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        source_id = record['source_id']
        if source_id in records:
            raise ValueError(f'duplicate source ID: {source_id}')
        records[source_id] = record
    return manifest, records, sha256(manifest_bytes).hexdigest()


def _artifact(root: Path, record: dict[str, Any], kind: str) -> bytes | None:
    matches = [a for a in record['artifacts'] if a['kind'] == kind]
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError(f'duplicate {kind}: {record["source_id"]}')
    ref = matches[0]
    path = _safe_path(root, ref.get('relative_path'))
    if path is None or not path.is_file():
        raise ValueError(f'missing or unsafe {kind}: {record["source_id"]}')
    payload = path.read_bytes()
    digest = sha256(payload).hexdigest()
    if digest != ref.get('sha256') or ref.get('artifact_id') != f'sha256:{digest}':
        raise ValueError(f'hash mismatch for {kind}: {record["source_id"]}')
    if ref.get('source_id') != record['source_id'] or ref.get('http_status') != 200:
        raise ValueError(f'invalid {kind} reference: {record["source_id"]}')
    return payload


def _document(root: Path, record: dict[str, Any]) -> tuple[dict[str, Any], bytes | None]:
    json_bytes = _artifact(root, record, 'document_json')
    if json_bytes is None:
        raise ValueError(f'missing document JSON: {record["source_id"]}')
    response = json.loads(json_bytes)
    if response.get('success') is False or response.get('statusCode') not in (None, 200):
        raise ValueError(f'failed API response: {record["source_id"]}')
    data = response.get('data')
    if not isinstance(data, dict) or str(data.get('id')) != record['source_id'].partition(':')[2]:
        raise ValueError(f'document ID mismatch: {record["source_id"]}')
    html_bytes = _artifact(root, record, 'document_html')
    embedded = data.get('documentContent')
    content = embedded.get('content') if isinstance(embedded, dict) else None
    if html_bytes is not None and (not isinstance(content, str) or content.encode('utf-8') != html_bytes):
        raise ValueError(f'JSON/HTML mismatch: {record["source_id"]}')
    return data, html_bytes


def _text(payload: bytes | None) -> str:
    if payload is None:
        return ''
    tree = lxml_html.fromstring(payload.decode('utf-8'))
    for node in tree.xpath('//script|//style'):
        node.drop_tree()
    return re.sub(r'\s+', ' ', tree.text_content()).strip()


def _metadata(data: dict[str, Any]) -> dict[str, Any]:
    metadata = {k: v for k, v in data.items() if k != 'documentContent'}
    content = data.get('documentContent')
    if isinstance(content, dict):
        metadata['documentContent'] = {k: v for k, v in content.items() if k != 'content'}
    return metadata


def _changed_fields(old: dict[str, Any], new: dict[str, Any], prefix: str = '') -> list[str]:
    changed: list[str] = []
    for key in old.keys() | new.keys():
        field = f'{prefix}.{key}' if prefix else key
        if key not in old or key not in new:
            changed.append(field)
        elif isinstance(old[key], dict) and isinstance(new[key], dict):
            changed.extend(_changed_fields(old[key], new[key], field))
        elif old[key] != new[key]:
            changed.append(field)
    return changed


def _text_change_category(old: str, new: str) -> str:
    if old == new:
        return 'unchanged'
    old_folded = unicodedata.normalize('NFKC', old).casefold()
    new_folded = unicodedata.normalize('NFKC', new).casefold()
    if old_folded == new_folded:
        return 'case_or_unicode_form_only'
    if re.findall(r'\w+', old_folded) == re.findall(r'\w+', new_folded):
        return 'same_word_tokens'
    return 'word_tokens_changed'


def compare_snapshots(old_root: Path, new_root: Path) -> dict[str, Any]:
    old_manifest, old_records, old_hash = _read_records(old_root)
    new_manifest, new_records, new_hash = _read_records(new_root)
    old_host = urlsplit(old_manifest.get('source_base_url') or '').hostname
    new_host = urlsplit(new_manifest.get('source_base_url') or '').hostname
    if not old_host or old_host != new_host:
        raise ValueError('source hosts differ')
    counts: Counter[str] = Counter()
    rows: list[dict[str, Any]] = []
    for source_id, new_record in sorted(new_records.items()):
        if source_id not in old_records:
            raise ValueError(f'fresh ID absent from baseline: {source_id}')
        old_data, old_html = _document(old_root, old_records[source_id])
        new_data, new_html = _document(new_root, new_record)
        old_text = _text(old_html)
        new_text = old_text if old_html == new_html else _text(new_html)
        old_metadata, new_metadata = _metadata(old_data), _metadata(new_data)
        fields = sorted(_changed_fields(old_metadata, new_metadata))
        html_changed = old_html != new_html
        text_changed = old_text != new_text
        text_category = _text_change_category(old_text, new_text)
        counts['compared'] += 1
        counts['html_changed'] += html_changed
        counts['text_changed'] += text_changed
        if text_changed:
            counts[text_category] += 1
        counts['metadata_changed'] += bool(fields)
        counts['old_missing_html'] += old_html is None
        counts['new_missing_html'] += new_html is None
        rows.append({
            'source_id': source_id,
            'old_html_sha256': sha256(old_html).hexdigest() if old_html is not None else None,
            'new_html_sha256': sha256(new_html).hexdigest() if new_html is not None else None,
            'old_text_sha256': sha256(old_text.encode()).hexdigest(),
            'new_text_sha256': sha256(new_text.encode()).hexdigest(),
            'old_text_length': len(old_text),
            'new_text_length': len(new_text),
            'html_changed': html_changed,
            'text_changed': text_changed,
            'text_change_category': text_category,
            'metadata_changed_fields': fields,
        })
    return {
        'old_dataset': old_manifest.get('dataset_version'),
        'new_dataset': new_manifest.get('dataset_version'),
        'old_manifest_sha256': old_hash,
        'new_manifest_sha256': new_hash,
        'old_record_count': len(old_records),
        'new_manifest_record_count': new_manifest.get('record_count'),
        'new_record_count': len(new_records),
        'counts': dict(counts),
        'records': rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old_root', type=Path)
    parser.add_argument('new_root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = compare_snapshots(args.old_root, args.new_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report['counts'], ensure_ascii=False))


if __name__ == '__main__':
    main()
