from __future__ import annotations

import json
import shutil
from collections import Counter
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .gateway_state import GatewaySyncState
from .manifest import load_manifest, write_manifest
from .models import CrawlRecord, DatasetManifest, RawArtifact


def _records(root: Path):
    with (root / "records.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                record = CrawlRecord.model_validate_json(line)
                yield record.source_id, record, line.rstrip("\n")


def merge_vbpl(
    output: Path,
    manifest: DatasetManifest,
    base_root: Path,
    review_root: Path,
    new_root: Path,
    discovery_root: Path,
    eligible_additions: Path,
) -> dict[str, int]:
    if output.exists():
        raise FileExistsError(output)
    roots = {"base": base_root, "review": review_root, "new": new_root, "discovery": discovery_root}
    sources = {name: load_manifest(root) for name, root in roots.items()}
    if len({source.dataset_version for source in sources.values()}) != 4 or any(
        source.source_base_url != manifest.source_base_url for source in sources.values()
    ):
        raise ValueError("merge sources must have distinct versions and the same gateway URL")
    if manifest.source_identifier != "vbpl_gateway" or manifest.record_log_path or manifest.record_count:
        raise ValueError("merge requires a new full-scope gateway manifest")

    review_selected: set[str] = set()
    with eligible_additions.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            if row["dataset_version"] == sources["review"].dataset_version:
                review_selected.add(row["source_id"])
            elif row["dataset_version"] != sources["new"].dataset_version:
                raise ValueError("eligible addition refers to an unexpected dataset")
    review_records = {source_id: (record, line) for source_id, record, line in _records(review_root) if source_id in review_selected}
    if set(review_records) != review_selected:
        raise ValueError("eligible review record is missing")
    new_records = list(_records(new_root))
    if len(new_records) != sources["new"].record_count:
        raise ValueError("new dataset record count does not match manifest")

    staging = output.with_name(f".{output.name}.{uuid4().hex}.tmp")
    staging.mkdir(parents=True)
    copied: dict[str, str] = {}

    def copy_artifact(root: Path, artifact: RawArtifact) -> None:
        source = (root / artifact.relative_path).resolve()
        target = (staging / artifact.relative_path).resolve()
        if not source.is_relative_to(root.resolve()) or not target.is_relative_to(staging.resolve()) or not source.is_file():
            raise ValueError(f"unsafe or missing artifact: {artifact.relative_path}")
        prior = copied.get(artifact.relative_path)
        if prior is not None:
            if prior != artifact.sha256:
                raise ValueError(f"artifact path collision: {artifact.relative_path}")
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = sha256()
        with source.open("rb") as source_file, target.open("xb") as target_file:
            while block := source_file.read(1024 * 1024):
                digest.update(block)
                target_file.write(block)
        if digest.hexdigest() != artifact.sha256:
            raise ValueError(f"artifact hash mismatch: {artifact.relative_path}")
        copied[artifact.relative_path] = artifact.sha256

    selected_counts: Counter[str] = Counter()
    seen_ids: set[str] = set()
    statuses: Counter[str] = Counter()
    try:
        with (staging / "records.jsonl").open("w", encoding="utf-8", newline="\n") as records_file, (staging / "merge-lineage.jsonl").open("w", encoding="utf-8", newline="\n") as lineage_file:
            for source_id, original, original_line in _records(base_root):
                if source_id in seen_ids:
                    raise ValueError(f"duplicate base record: {source_id}")
                seen_ids.add(source_id)
                selected_from = "review" if source_id in review_selected else "base"
                record, line = review_records[source_id] if selected_from == "review" else (original, original_line)
                for artifact in record.artifacts:
                    copy_artifact(roots[selected_from], artifact)
                records_file.write(line + "\n")
                lineage_file.write(json.dumps({"source_id": source_id, "selected_dataset_version": sources[selected_from].dataset_version}, ensure_ascii=False) + "\n")
                selected_counts[selected_from] += 1
                statuses[record.source_status_label or "unknown"] += 1
            if selected_counts["base"] + selected_counts["review"] != sources["base"].record_count:
                raise ValueError("base dataset record count does not match manifest")
            for source_id, record, line in new_records:
                if source_id in seen_ids:
                    raise ValueError(f"new record already exists in base: {source_id}")
                seen_ids.add(source_id)
                for artifact in record.artifacts:
                    copy_artifact(new_root, artifact)
                records_file.write(line + "\n")
                lineage_file.write(json.dumps({"source_id": source_id, "selected_dataset_version": sources["new"].dataset_version}, ensure_ascii=False) + "\n")
                selected_counts["new"] += 1
                statuses[record.source_status_label or "unknown"] += 1
        manifest.discovery_artifacts = sources["discovery"].discovery_artifacts.copy()
        for artifact in manifest.discovery_artifacts:
            copy_artifact(discovery_root, artifact)
        manifest.record_log_path = "records.jsonl"
        manifest.record_count = len(seen_ids)
        manifest.pending_seeds = [seed for seed in sources["base"].pending_seeds if seed.source_id not in seen_ids]
        for seed in manifest.pending_seeds:
            statuses[seed.source_status_label or "unknown"] += 1
        manifest.status_counts = dict(statuses)
        manifest.checkpoint.observed_total = sources["discovery"].checkpoint.observed_total
        manifest.discovery_incomplete = True
        state = GatewaySyncState(staging)
        try:
            state.mark_seen_many([seed.source_id for seed in manifest.pending_seeds])
            for seed in manifest.pending_seeds:
                state.mark_pending(seed.source_id)
            seen, completed, pending = state.counts()
            manifest.checkpoint.seen_count = seen
            manifest.checkpoint.completed_count = completed
            manifest.checkpoint.pending_count = pending
        finally:
            state.close()
        source_hashes = {}
        for name, root in roots.items():
            source_hashes[name] = {
                "dataset_version": sources[name].dataset_version,
                "manifest_sha256": sha256((root / "manifest.json").read_bytes()).hexdigest(),
                "record_log_sha256": sha256((root / "records.jsonl").read_bytes()).hexdigest(),
            }
        (staging / "merge-manifest.json").write_text(json.dumps({
            "dataset_version": manifest.dataset_version,
            "sources": source_hashes,
            "eligible_additions_sha256": sha256(eligible_additions.read_bytes()).hexdigest(),
            "selection_policy": "base records, eligible review replacements, all new records",
            "selected_counts": dict(selected_counts),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        write_manifest(staging, manifest)
        staging.rename(output)
    except Exception:
        if staging.resolve().parent == output.resolve().parent:
            shutil.rmtree(staging)
        raise
    return {"record_count": manifest.record_count, "review_replacements": selected_counts["review"], "new_records": selected_counts["new"], "pending_count": manifest.checkpoint.pending_count}
