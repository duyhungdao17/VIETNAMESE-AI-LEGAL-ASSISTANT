import json
from datetime import UTC, datetime

import httpx
import pytest

from legal_assistant.cli import main, prepare_gateway_manifest
from legal_assistant.corpus.audit import audit_dataset
from legal_assistant.ingestion.gateway import VBPLGatewaySyncService
from legal_assistant.ingestion.gateway_state import GatewaySyncState
from legal_assistant.ingestion.manifest import load_manifest, write_manifest
from legal_assistant.ingestion.models import ArtifactKind, CrawlRecord, DatasetManifest, SeedRecord
from legal_assistant.ingestion.storage import RawStore


def _source(tmp_path, name, documents, *, pending=False, discovery=False):
    root = tmp_path / name
    store = RawStore(root)
    now = datetime.now(UTC)
    manifest = DatasetManifest(
        dataset_version=name, schema_version="3", config_version="3",
        source_identifier="vbpl_gateway", source_base_url="https://example.test/api", seed_sha256="source",
        record_log_path="records.jsonl",
    )
    root.mkdir()
    with (root / "records.jsonl").open("w", encoding="utf-8") as handle:
        for document_id, html in documents.items():
            source_id = f"vbpl:{document_id}"
            url = f"https://example.test/api/qtdc/public/doc/{document_id}"
            payload = json.dumps({"data": {"id": document_id, "title": "Title", "docNum": "1", "docType": {"name": "Law"}, "effStatus": {"name": "active"}, "documentContent": {"content": html}}}).encode()
            raw_json, _ = store.persist_bytes(kind=ArtifactKind.DOCUMENT_JSON, source_id=source_id, source_url=url, fetched_at=now, payload=payload, media_type="application/json", http_status=200, suffix=".json")
            raw_html, _ = store.persist_bytes(kind=ArtifactKind.DOCUMENT_HTML, source_id=source_id, source_url=url, fetched_at=now, payload=html.encode(), media_type="text/html", http_status=200, suffix=".html")
            record = CrawlRecord(source_id=source_id, canonical_url=url, artifacts=[raw_json, raw_html], source_status_label="active")
            handle.write(record.model_dump_json() + "\n")
            manifest.record_count += 1
    manifest.checkpoint.completed_count = manifest.record_count
    if pending:
        manifest.pending_seeds = [SeedRecord(source_id="vbpl:4", canonical_url="https://example.test/doc/4", api_detail_url="https://example.test/api/qtdc/public/doc/4", discovered_at=now, selection_bucket="review")]
        manifest.checkpoint.pending_count = 1
        manifest.checkpoint.seen_count = manifest.record_count + 1
    if discovery:
        payload = json.dumps({"data": {"total": 3, "items": [{"id": 1}, {"id": 2}, {"id": 3}]}}).encode()
        artifact, _ = store.persist_bytes(kind=ArtifactKind.DISCOVERY_JSON, source_id="vbpl:list:1", source_url="https://example.test/api/qtdc/public/doc/all", fetched_at=now, payload=payload, media_type="application/json", http_status=200, suffix=".json")
        manifest.discovery_artifacts.append(artifact)
        manifest.checkpoint.observed_total = 3
    write_manifest(root, manifest)
    return root


def test_merge_vbpl_selects_review_record_and_keeps_source_lineage(tmp_path) -> None:
    from legal_assistant.ingestion.merge import merge_vbpl

    base = _source(tmp_path, "base", {1: "<p></p>", 2: "<p>Điều 2</p>"}, pending=True)
    review = _source(tmp_path, "review", {1: "<p>Điều 1</p>"})
    new = _source(tmp_path, "new", {3: "<p>Điều 3</p>"})
    discovery = _source(tmp_path, "discovery", {}, discovery=True)
    eligible = tmp_path / "eligible.jsonl"
    eligible.write_text(json.dumps({"source_id": "vbpl:1", "dataset_version": "review"}) + "\n" + json.dumps({"source_id": "vbpl:3", "dataset_version": "new"}) + "\n", encoding="utf-8")
    output = tmp_path / "merged"
    manifest = prepare_gateway_manifest(output, "merged", "https://example.test/api", page_size=500, status_scope="all", resume=False)

    result = merge_vbpl(output, manifest, base, review, new, discovery, eligible)

    assert result["record_count"] == 3
    assert result["review_replacements"] == 1
    assert result["new_records"] == 1
    records = [json.loads(line) for line in (output / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {record["source_id"] for record in records} == {"vbpl:1", "vbpl:2", "vbpl:3"}
    assert audit_dataset(output)["counts"]["usable_documents"] == 3
    assert json.loads((output / "manifest.json").read_text(encoding="utf-8"))["checkpoint"]["pending_count"] == 1
    lineage = [json.loads(line) for line in (output / "merge-lineage.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {row["source_id"]: row["selected_dataset_version"] for row in lineage} == {"vbpl:1": "review", "vbpl:2": "base", "vbpl:3": "new"}


def test_merge_vbpl_rejects_corrupt_source_without_publishing_output(tmp_path) -> None:
    from legal_assistant.ingestion.merge import merge_vbpl

    base = _source(tmp_path, "base", {1: "<p>Điều 1</p>"})
    review = _source(tmp_path, "review", {})
    new = _source(tmp_path, "new", {})
    discovery = _source(tmp_path, "discovery", {}, discovery=True)
    eligible = tmp_path / "eligible.jsonl"
    eligible.write_text("", encoding="utf-8")
    record = json.loads((base / "records.jsonl").read_text(encoding="utf-8"))
    (base / record["artifacts"][0]["relative_path"]).write_bytes(b"corrupt")
    output = tmp_path / "merged"
    manifest = prepare_gateway_manifest(output, "merged", "https://example.test/api", page_size=500, status_scope="all", resume=False)

    with pytest.raises(ValueError, match="hash mismatch"):
        merge_vbpl(output, manifest, base, review, new, discovery, eligible)
    assert not output.exists()


def test_merge_cli_creates_dataset_compatible_with_sync_resume(tmp_path) -> None:
    base = _source(tmp_path, "base", {1: "<p>Điều 1</p>"})
    review = _source(tmp_path, "review", {})
    new = _source(tmp_path, "new", {})
    discovery = _source(tmp_path, "discovery", {})
    eligible = tmp_path / "eligible.jsonl"
    eligible.write_text("", encoding="utf-8")

    assert main([
        "merge-vbpl", "--base-dataset-root", str(base), "--review-dataset-root", str(review),
        "--new-dataset-root", str(new), "--discovery-dataset-root", str(discovery),
        "--eligible-additions", str(eligible), "--dataset-version", "merged",
        "--data-root", str(tmp_path), "--page-size", "500",
    ]) == 0
    root = tmp_path / "merged"
    resumed = prepare_gateway_manifest(root, "merged", "https://example.test/api", page_size=500, status_scope="all", resume=True)
    assert resumed.record_count == 1


def test_merged_resume_skips_existing_id_and_fetches_only_new_id(tmp_path) -> None:
    from legal_assistant.ingestion.merge import merge_vbpl

    base = _source(tmp_path, "base", {1: "<p>Điều 1</p>"})
    review = _source(tmp_path, "review", {})
    new = _source(tmp_path, "new", {})
    discovery = _source(tmp_path, "discovery", {})
    eligible = tmp_path / "eligible.jsonl"
    eligible.write_text("", encoding="utf-8")
    output = tmp_path / "merged"
    manifest = prepare_gateway_manifest(output, "merged", "https://example.test/api", page_size=500, status_scope="all", resume=False)
    merge_vbpl(output, manifest, base, review, new, discovery, eligible)
    fetched = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"data": {"total": 2, "items": [{"id": 1}, {"id": 2}]}})
        fetched.append(request.url.path.rsplit("/", 1)[-1])
        return httpx.Response(200, json={"data": {"id": 2, "title": "Title", "docNum": "2", "docType": {"name": "Law"}, "effStatus": {"name": "active"}, "documentContent": {"content": "<p>Điều 2</p>"}}})

    state = GatewaySyncState(output)
    service = VBPLGatewaySyncService(client=httpx.Client(transport=httpx.MockTransport(handler)), store=RawStore(output), api_base_url="https://example.test/api", request_delay_seconds=0, state=state, status_scope="all")
    resumed = load_manifest(output)
    service.sync(resumed, page_size=500, max_pages=None)
    write_manifest(output, resumed)
    state.close()

    assert fetched == ["2"]
    assert audit_dataset(output)["counts"]["usable_documents"] == 2
    assert resumed.discovery_complete is True
