from datetime import UTC, datetime

import httpx
import pytest

from legal_assistant.cli import build_parser, main
from legal_assistant.ingestion.models import SeedRecord


def test_cli_requires_public_source_confirmation_for_crawl() -> None:
    with pytest.raises(SystemExit) as result:
        main(["crawl", "--seed", "seed.jsonl", "--dataset-version", "pilot-v1", "--source-base-url", "https://example.test"])

    assert result.value.code == 2


def test_cli_accepts_hybrid_source_profile_arguments() -> None:
    args = build_parser().parse_args(
        [
            "discover",
            "--seed-out", "seed.jsonl",
            "--source-mode", "hybrid",
            "--api-list-url", "https://api.example.test/documents",
            "--api-detail-url-template", "https://api.example.test/doc/{doc_id}",
            "--document-url-template", "https://www.example.test/doc/{doc_id}",
            "--confirm-public-source-access",
        ]
    )

    assert args.source_mode == "hybrid"
    assert args.request_delay_seconds == 1.5

def test_cli_accepts_gateway_sync_pilot_arguments() -> None:
    args = build_parser().parse_args(
        [
            "sync-vbpl",
            "--api-base-url", "https://example.test/api",
            "--dataset-version", "vbpl-gateway-pilot-v1",
            "--max-pages", "100",
            "--confirm-public-source-access",
        ]
    )

    assert args.page_size == 10
    assert args.max_pages == 100
    assert args.all_pages is False

def test_gateway_manifest_uses_config_hash_and_requires_resume(tmp_path) -> None:
    from legal_assistant import cli

    prepare = getattr(cli, "prepare_gateway_manifest")
    root = tmp_path / "raw" / "vbpl-gateway-pilot-v1"
    first = prepare(root, "vbpl-gateway-pilot-v1", "https://example.test/api", page_size=10, resume=False)
    root.mkdir(parents=True)
    (root / "manifest.json").write_text(first.model_dump_json(), encoding="utf-8")

    with pytest.raises(cli.DatasetCompatibilityError):
        prepare(root, "vbpl-gateway-pilot-v1", "https://example.test/api", page_size=10, resume=False)

    resumed = prepare(root, "vbpl-gateway-pilot-v1", "https://example.test/api", page_size=10, resume=True)
    assert resumed.seed_sha256 == first.seed_sha256

def test_cli_accepts_full_gateway_sync_arguments() -> None:
    args = build_parser().parse_args(
        [
            "sync-vbpl",
            "--api-base-url", "https://example.test/api",
            "--dataset-version", "vbpl-gateway-full-v1",
            "--status-scope", "all",
            "--all-pages",
            "--max-discovery-passes", "3",
            "--confirm-public-source-access",
        ]
    )

    assert args.status_scope == "all"
    assert args.max_discovery_passes == 3
    assert args.all_pages is True


def test_gateway_sync_timeout_saves_resumable_checkpoint(tmp_path, monkeypatch, capsys) -> None:
    from legal_assistant import cli

    client_timeout = []
    original_client = httpx.Client
    def make_client(**kwargs):
        client_timeout.append(kwargs["timeout"])
        return original_client(transport=httpx.MockTransport(lambda request: httpx.Response(200)))

    monkeypatch.setattr(cli.httpx, "Client", make_client)
    def fail_listing(*args, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(cli.VBPLGatewaySyncService, "_request", fail_listing)
    args = [
        "sync-vbpl", "--api-base-url", "https://example.test/api",
        "--dataset-version", "timeout-v1", "--data-root", str(tmp_path / "raw"),
        "--status-scope", "all", "--all-pages", "--request-timeout-seconds", "90",
        "--confirm-public-source-access",
    ]
    assert main(args) == 3
    assert client_timeout == [90]
    manifest = cli.load_manifest(tmp_path / "raw" / "timeout-v1")
    assert manifest.discovery_incomplete is True
    assert manifest.discovery_complete is False
    assert "ReadTimeout" in (manifest.checkpoint.stopped_reason or "")
    assert "resume" in capsys.readouterr().err.lower()


def test_gateway_progress_uses_separate_lines(capsys) -> None:
    from legal_assistant.cli import _render_gateway_progress
    from legal_assistant.ingestion.gateway import GatewayProgress

    _render_gateway_progress(GatewayProgress(1, 2, 3, 76, 37727, 37627, 100, False, True))
    output = capsys.readouterr().out
    assert "\r" not in output
    assert output.startswith("pass 1/2 | page 3/76")
    assert output.endswith("incomplete\n")


def test_cli_accepts_list_only_gateway_sync() -> None:
    args = build_parser().parse_args([
        "sync-vbpl", "--api-base-url", "https://example.test/api",
        "--dataset-version", "discovery-v1", "--status-scope", "all",
        "--page-size", "500", "--all-pages", "--list-only", "--full-catalog",
        "--confirm-public-source-access",
    ])
    assert args.list_only is True
    assert args.full_catalog is True


def test_full_gateway_manifest_is_incompatible_with_selected_scope(tmp_path) -> None:
    from legal_assistant import cli

    root = tmp_path / "raw" / "vbpl-gateway-full-v1"
    full = cli.prepare_gateway_manifest(
        root,
        "vbpl-gateway-full-v1",
        "https://example.test/api",
        page_size=10,
        status_scope="all",
        resume=False,
    )
    root.mkdir(parents=True)
    (root / "manifest.json").write_text(full.model_dump_json(), encoding="utf-8")

    with pytest.raises(cli.DatasetCompatibilityError):
        cli.prepare_gateway_manifest(
            root,
            "vbpl-gateway-full-v1",
            "https://example.test/api",
            page_size=10,
            status_scope="selected",
            resume=True,
        )

    with pytest.raises(cli.DatasetCompatibilityError):
        cli.prepare_gateway_manifest(
            root,
            "vbpl-gateway-full-v1",
            "https://example.test/api",
            page_size=10,
            status_scope="all",
            full_catalog=True,
            resume=True,
        )


def test_refresh_cli_writes_separate_resumable_raw_dataset(tmp_path, monkeypatch) -> None:
    from legal_assistant import cli

    seed = SeedRecord(
        source_id="vbpl:1",
        canonical_url="https://example.test/api/qtdc/public/doc/1",
        api_detail_url="https://example.test/api/qtdc/public/doc/1",
        discovered_at=datetime.now(UTC),
        selection_bucket="review",
    )
    seed_path = tmp_path / "review.jsonl"
    seed_path.write_text(seed.model_dump_json() + "\n", encoding="utf-8")
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"data": {"documentContent": {"content": "<p>Điều 1</p>"}}})

    original_client = httpx.Client
    monkeypatch.setattr(cli.httpx, "Client", lambda **kwargs: original_client(transport=httpx.MockTransport(handler)))
    args = [
        "refresh-vbpl", "--seed", str(seed_path), "--dataset-version", "refresh-v1",
        "--api-base-url", "https://example.test/api", "--data-root", str(tmp_path / "raw"),
        "--confirm-public-source-access",
    ]
    assert main(args) == 0
    assert main(args + ["--resume"]) == 0

    root = tmp_path / "raw" / "refresh-v1"
    assert calls == 1
    assert len((root / "records.jsonl").read_text(encoding="utf-8").splitlines()) == 1
    assert (root / "manifest.json").is_file()


def test_refresh_all_pending_still_has_auditable_record_log(tmp_path, monkeypatch) -> None:
    from legal_assistant import cli
    from legal_assistant.corpus.audit import audit_dataset

    seed = SeedRecord(
        source_id='vbpl:1',
        canonical_url='https://example.test/api/qtdc/public/doc/1',
        api_detail_url='https://example.test/api/qtdc/public/doc/1',
        discovered_at=datetime.now(UTC),
        selection_bucket='review',
    )
    seed_path = tmp_path / 'review.jsonl'
    seed_path.write_text(seed.model_dump_json() + '\n', encoding='utf-8')
    original_client = httpx.Client
    monkeypatch.setattr(cli.httpx, 'Client', lambda **kwargs: original_client(transport=httpx.MockTransport(lambda request: httpx.Response(400))))
    args = ['refresh-vbpl', '--seed', str(seed_path), '--dataset-version', 'all-pending',
            '--api-base-url', 'https://example.test/api', '--data-root', str(tmp_path / 'raw'),
            '--confirm-public-source-access']
    assert main(args) == 0
    root = tmp_path / 'raw' / 'all-pending'
    assert (root / 'records.jsonl').read_text(encoding='utf-8') == ''
    assert audit_dataset(root)['counts']['pending_count'] == 1
def test_chunking_ab_cli_passes_frozen_selection(tmp_path, monkeypatch, capsys):
    from legal_assistant import cli
    index = tmp_path / 'index.json'
    selection = tmp_path / 'selection.json'
    index.write_text('{"index_sha256":"index"}', encoding='utf8')
    selection.write_text('{"document_ids":["frozen"]}', encoding='utf8')
    calls = []
    def run(index_data, selection_data, output, max_chars):
        calls.append((index_data, selection_data, output, max_chars))
        return {'status': 'awaiting_independent_human_review', 'document_count': 10, 'automatic_invariants_pass': True}
    monkeypatch.setattr(cli, 'run_holdout', run)
    assert cli.main(['run-chunking-ab', '--verified-index', str(index), '--selection', str(selection), '--output', str(tmp_path/'out')]) == 0
    assert calls == [({'index_sha256':'index'}, {'document_ids':['frozen']}, tmp_path/'out', 1800)]
    assert 'awaiting_independent_human_review' in capsys.readouterr().out
