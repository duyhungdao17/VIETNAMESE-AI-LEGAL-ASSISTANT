from datetime import UTC, datetime
from pathlib import Path

import legal_assistant.ingestion.manifest as manifest_module
from legal_assistant.ingestion.manifest import load_manifest, write_manifest
from legal_assistant.ingestion.models import CrawlCheckpoint, DatasetManifest


def test_manifest_round_trips_atomically(tmp_path) -> None:
    manifest = DatasetManifest(
        dataset_version="pilot-v1",
        schema_version="1",
        config_version="1",
        source_identifier="vbpl",
        source_base_url="https://example.test",
        seed_sha256="b" * 64,
        checkpoint=CrawlCheckpoint(completed_source_ids=["vbpl:1"]),
    )

    write_manifest(tmp_path, manifest)
    loaded = load_manifest(tmp_path)

    assert loaded.dataset_version == "pilot-v1"
    assert loaded.checkpoint.completed_source_ids == ["vbpl:1"]
    assert not list(tmp_path.glob("*.tmp"))


def test_manifest_retries_transient_windows_replace_lock(tmp_path, monkeypatch) -> None:
    manifest = DatasetManifest(
        dataset_version="retry-v1", schema_version="1", config_version="1",
        source_identifier="vbpl", source_base_url="https://example.test", seed_sha256="b" * 64,
    )
    original_replace = Path.replace
    attempts = 0

    def replace_once_locked(path: Path, target: Path) -> Path:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            error = PermissionError("temporarily locked")
            error.winerror = 5
            raise error
        return original_replace(path, target)

    monkeypatch.setattr(Path, "replace", replace_once_locked)
    monkeypatch.setattr(manifest_module, "sleep", lambda _: None, raising=False)
    write_manifest(tmp_path, manifest)

    assert attempts == 2
    assert load_manifest(tmp_path).dataset_version == "retry-v1"
    assert not list(tmp_path.glob("*.tmp"))
