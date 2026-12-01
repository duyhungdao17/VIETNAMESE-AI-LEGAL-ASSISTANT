import importlib.util
import json
from datetime import UTC, datetime

import httpx
import pytest

from legal_assistant.ingestion.gateway import VBPLGatewaySyncService
from legal_assistant.ingestion.models import DatasetManifest
from legal_assistant.ingestion.storage import RawStore


ALLOWED = {"Còn hiệu lực", "Hết hiệu lực một phần", "Chưa có hiệu lực"}


def _manifest() -> DatasetManifest:
    return DatasetManifest(
        dataset_version="vbpl-gateway-pilot-v1",
        schema_version="2",
        config_version="2",
        source_identifier="vbpl_gateway",
        source_base_url="https://example.test/api",
        seed_sha256="config-hash",
    )


def test_gateway_sync_service_is_available() -> None:
    spec = importlib.util.find_spec("legal_assistant.ingestion.gateway")

    assert spec is not None


def test_gateway_sync_stores_list_artifact_and_fetches_only_selected_statuses(tmp_path) -> None:
    statuses = ["Còn hiệu lực", "Hết hiệu lực một phần", "Chưa có hiệu lực", "Hết hiệu lực toàn bộ"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            assert request.url.path == "/api/qtdc/public/doc/all"
            return httpx.Response(200, json={"data": {"total": 20, "pageNumber": 1, "pageSize": 10, "items": [{"id": index + 1, "effStatus": {"name": status}, "document_url": f"https://example.test/doc/{index + 1}"} for index, status in enumerate(statuses)]}})
        document_id = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json={"data": {"documentContent": {"content": f"<article>{document_id}</article>"}}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = VBPLGatewaySyncService(client=client, store=RawStore(tmp_path / "raw"), api_base_url="https://example.test/api", request_delay_seconds=0)
    manifest = _manifest()

    service.sync(manifest, max_pages=1)

    assert [record.source_id for record in manifest.records] == ["vbpl:1", "vbpl:2", "vbpl:3"]
    assert [artifact.kind.value for artifact in manifest.discovery_artifacts] == ["discovery_json"]
    assert manifest.status_counts == {status: 1 for status in statuses}
    assert manifest.skipped_status_counts == {"Hết hiệu lực toàn bộ": 1}
    assert manifest.checkpoint.last_completed_page == 1
    assert manifest.checkpoint.observed_total == 20
    assert manifest.discovery_complete is False
    assert manifest.discovery_incomplete is False
    assert all(record.artifacts[0].kind.value == "document_json" for record in manifest.records)

def test_gateway_sync_stops_when_a_selected_document_is_blocked(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "total": 1,
                        "pageNumber": 1,
                        "pageSize": 10,
                        "items": [{"id": 1, "effStatus": {"name": "Còn hiệu lực"}}],
                    }
                },
            )
        return httpx.Response(403)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = VBPLGatewaySyncService(
        client=client,
        store=RawStore(tmp_path / "raw"),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
    )

    from legal_assistant.ingestion.crawler import SourceAccessBlocked

    with pytest.raises(SourceAccessBlocked):
        service.sync(_manifest(), max_pages=1)

def test_full_scope_fetches_details_for_every_status_and_writes_record_log(tmp_path) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState

    statuses = ["active", "partially_expired", "future", "fully_expired", "unknown"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "data": {
                        "total": len(statuses),
                        "pageNumber": 1,
                        "pageSize": 10,
                        "items": [
                            {"id": index, "effStatus": {"name": status}}
                            for index, status in enumerate(statuses, start=1)
                        ],
                    }
                },
            )
        document_id = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json={"data": {"documentContent": {"content": f"<p>{document_id}</p>"}}})

    state = GatewaySyncState(tmp_path / "raw")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = VBPLGatewaySyncService(
        client=client,
        store=RawStore(tmp_path / "raw"),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
        state=state,
        status_scope="all",
    )
    manifest = _manifest()

    service.sync(manifest, max_pages=None, max_discovery_passes=1)

    assert state.counts() == (5, 5, 0)
    assert len((tmp_path / "raw" / "records.jsonl").read_text(encoding="utf-8").splitlines()) == 5
    assert manifest.discovery_complete is True
    state.close()


def test_full_sync_repeats_discovery_until_unique_ids_match_total(tmp_path) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState

    listing_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal listing_calls
        if request.method == "POST":
            listing_calls += 1
            page = json.loads(request.content)["pageNumber"]
            document_id = 1 if listing_calls <= 2 else page
            return httpx.Response(
                200,
                json={"data": {"total": 2, "pageNumber": page, "pageSize": 1, "items": [{"id": document_id, "effStatus": {"name": "active"}}]}},
            )
        document_id = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json={"data": {"documentContent": {"content": document_id}}})

    state = GatewaySyncState(tmp_path / "raw")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    service = VBPLGatewaySyncService(
        client=client,
        store=RawStore(tmp_path / "raw"),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
        state=state,
        status_scope="all",
    )
    manifest = _manifest()

    service.sync(manifest, page_size=1, max_pages=None, max_discovery_passes=2)

    assert listing_calls == 4
    assert state.counts()[0] == 2
    assert manifest.discovery_complete is True
    state.close()

def test_full_sync_marks_manifest_incomplete_after_pass_limit(tmp_path) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                200,
                json={"data": {"total": 2, "pageNumber": 1, "pageSize": 10, "items": [{"id": 1, "effStatus": {"name": "active"}}]}},
            )
        return httpx.Response(200, json={"data": {"documentContent": {"content": "1"}}})

    state = GatewaySyncState(tmp_path / "raw")
    service = VBPLGatewaySyncService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=RawStore(tmp_path / "raw"),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
        state=state,
        status_scope="all",
    )
    manifest = _manifest()

    service.sync(manifest, max_pages=None, max_discovery_passes=3)

    assert manifest.discovery_complete is False
    assert manifest.discovery_incomplete is True
    state.close()

def test_full_sync_reports_progress_after_each_page(tmp_path) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState

    events = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"data": {"total": 1, "pageNumber": 1, "pageSize": 10, "items": [{"id": 1, "effStatus": {"name": "active"}}]}})
        return httpx.Response(200, json={"data": {"documentContent": {"content": "1"}}})

    state = GatewaySyncState(tmp_path / "raw")
    service = VBPLGatewaySyncService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=RawStore(tmp_path / "raw"),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
        state=state,
        status_scope="all",
        progress_reporter=events.append,
    )

    manifest = _manifest()
    manifest.checkpoint.stopped_reason = "ReadTimeout from previous run"
    service.sync(manifest, max_pages=None, max_discovery_passes=1)

    assert len(events) == 2  # one completed page and one final status
    assert manifest.checkpoint.stopped_reason is None
    assert events[-1].page_number == 1
    assert events[-1].total_pages == 1
    assert events[-1].completed_count == 1
    assert events[-1].discovery_complete is True
    state.close()


def test_refresh_vbpl_retries_review_seed_without_duplicate_record(tmp_path) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState
    from legal_assistant.ingestion.models import SeedRecord

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"data": {"documentContent": {"content": "<p>Điều 1. Nội dung</p>"}}})

    root = tmp_path / "refresh"
    state = GatewaySyncState(root)
    service = VBPLGatewaySyncService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=RawStore(root),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
        state=state,
        status_scope="all",
    )
    seed = SeedRecord(
        source_id="vbpl:1",
        canonical_url="https://example.test/api/qtdc/public/doc/1",
        api_detail_url="https://example.test/api/qtdc/public/doc/1",
        discovered_at=datetime.now(UTC),
        selection_bucket="review",
        source_status_label="active",
    )
    manifest = _manifest()
    service.refresh(manifest, [seed])
    manifest.record_count = 0  # Simulate a checkpoint write failing after SQLite committed.
    service.refresh(manifest, [seed])

    assert calls == 1
    assert state.counts() == (1, 1, 0)
    assert manifest.record_count == 1
    assert len((root / "records.jsonl").read_text(encoding="utf-8").splitlines()) == 1
    assert manifest.pending_seeds == []
    state.close()


def test_refresh_vbpl_clears_pending_seed_after_success(tmp_path) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState
    from legal_assistant.ingestion.models import SeedRecord

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(500)
        return httpx.Response(200, json={"data": {"documentContent": {"content": "<p>Điều 1</p>"}}})

    root = tmp_path / "refresh"
    state = GatewaySyncState(root)
    service = VBPLGatewaySyncService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=RawStore(root),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
        max_attempts=1,
        state=state,
        status_scope="all",
    )
    seed = SeedRecord(
        source_id="vbpl:1",
        canonical_url="https://example.test/api/qtdc/public/doc/1",
        api_detail_url="https://example.test/api/qtdc/public/doc/1",
        discovered_at=datetime.now(UTC),
        selection_bucket="review",
    )
    manifest = _manifest()
    service.refresh(manifest, [seed])
    assert state.counts() == (1, 0, 1)
    assert [item.source_id for item in manifest.pending_seeds] == [seed.source_id]

    service.refresh(manifest, [seed])
    assert state.counts() == (1, 1, 0)
    assert manifest.pending_seeds == []
    state.close()


@pytest.mark.parametrize('full_catalog', [False, True])
def test_list_only_discovery_records_ids_without_fetching_details(tmp_path, full_catalog: bool) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        payload = json.loads(request.content)
        assert payload['sortBy'] == ('issueDate' if full_catalog else 'viewCount')
        assert payload['sortByViewCount'] is (not full_catalog)
        return httpx.Response(200, json={"data": {"total": 2, "items": [
            {"id": 1, "effStatus": {"name": "active"}},
            {"id": 2, "effStatus": {"name": "expired"}},
        ]}})

    root = tmp_path / "discovery"
    state = GatewaySyncState(root)
    service = VBPLGatewaySyncService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=RawStore(root),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
        state=state,
        status_scope="all",
        full_catalog=full_catalog,
    )
    manifest = _manifest()
    service.sync(manifest, page_size=500, max_pages=None, list_only=True)

    assert state.counts() == (2, 0, 0)
    assert manifest.discovery_complete is True
    assert len(manifest.discovery_artifacts) == 1
    state.close()


def test_discovery_completion_uses_current_pass_when_historical_ids_remain(tmp_path) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"data": {"total": 1, "items": [{"id": 1, "effStatus": {"name": "active"}}]}})
        return httpx.Response(200, json={"data": {"documentContent": {"content": "<p>Điều 1</p>"}}})

    root = tmp_path / "raw"
    state = GatewaySyncState(root)
    state.mark_seen("vbpl:historical")
    service = VBPLGatewaySyncService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=RawStore(root),
        api_base_url="https://example.test/api",
        request_delay_seconds=0,
        state=state,
        status_scope="all",
    )
    manifest = _manifest()
    service.sync(manifest, page_size=10, max_pages=None)

    assert state.counts() == (2, 1, 0)
    assert manifest.discovery_complete is True
    state.close()


def test_sync_retries_pending_id_once_when_listing_contains_it(tmp_path) -> None:
    from legal_assistant.ingestion.gateway_state import GatewaySyncState
    from legal_assistant.ingestion.models import SeedRecord

    detail_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal detail_calls
        if request.method == "POST":
            return httpx.Response(200, json={"data": {"total": 1, "items": [{"id": 1, "effStatus": {"name": "active"}}]}})
        detail_calls += 1
        return httpx.Response(500)

    root = tmp_path / "raw"
    state = GatewaySyncState(root)
    state.mark_seen("vbpl:1")
    state.mark_pending("vbpl:1")
    manifest = _manifest()
    manifest.pending_seeds = [SeedRecord(
        source_id="vbpl:1", canonical_url="https://example.test/doc/1",
        api_detail_url="https://example.test/api/qtdc/public/doc/1",
        discovered_at=datetime.now(UTC), selection_bucket="review", source_status_label="active",
    )]
    service = VBPLGatewaySyncService(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        store=RawStore(root), api_base_url="https://example.test/api",
        request_delay_seconds=0, max_attempts=1, state=state, status_scope="all",
    )
    service.sync(manifest, page_size=10, max_pages=None)

    assert detail_calls == 1
    assert state.counts() == (1, 0, 1)
    state.close()
