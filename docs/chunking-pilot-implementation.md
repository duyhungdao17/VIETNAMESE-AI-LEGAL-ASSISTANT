# Verified hierarchy pilot — implementation record

Approved scope: six source-backed documents (four short ordinary circulars,
one amendment, one appendix/table case), a reviewable hierarchy/chunk bundle,
automatic integrity checks and an explicit human gate before corpus processing.

## Decisions

- Work on `feat/chunking-review-pilot` in the current checkout: existing uncommitted
  ingestion work and ignored raw datasets are required inputs. Nothing is stashed,
  reset, committed, or copied to a disconnected worktree.
- Union references to the three verification snapshots. Preserve raw and lineage;
  newest timestamp wins, equal-time conflicting snapshots are quarantined.
- Select by ascending source HTML byte length and source ID within case groups,
  rather than parsing the entire corpus just to choose six. The exact IDs and
  criterion are frozen in the pilot manifest before evaluation.
- For the delivered pilot, explicitly shortlist six small IDs from the earlier
  200-document pilot inventory to avoid an unnecessary full-corpus selection
  scan. Reload their content and provenance from the verified union. The manifest
  records `explicit-source-ids-v1`; the old text is not ground truth.
- Keep source identifiers verbatim (`vbpl` or legacy `vbpl_gateway`). The official
  canonical site and the API gateway use different hosts; validate that explicit
  host pairing and the same document ID instead of requiring identical hosts.
- Citation eligibility means a supported parser path, not independent legal
  verification. Quotes, tables, appendices and uncertain scopes are discovery-only.
- No retrieval scores until human-reviewed evidence is supplied. The 18 drafts
  are annotation aids, not ground truth. Dev/test documents are disjoint.
- No Qdrant, embedding provider, network crawl, production write, new dependency,
  or full real-corpus chunk run before the user reviews the generated pilot.

## Work ledger

| Work | Interfaces / checks |
|---|---|
| Parser safety | `NormalizedDocument` coverage fields are backward compatible; chunk shape retained; `hierarchy-v5`; regression tests first. |
| Verified input / runner | References manifests and records, validates bytes at use time; per-document atomic output with fingerprinted restart; review gate. |
| Review bundle | Reads documents/chunks; emits HTML, CSV, source text, structural report and unreviewed gold drafts. |
| Retrieval metrics | Reuses BM25 and baseline variants; reviewed hash-bound evidence mode; token-position metrics and nDCG correction. |
| Integration | Existing CLI preserved; new verified commands; all existing changes retained. |

Initial baseline: 84 tests passed. Final test/run evidence is recorded in the
task handoff and the generated pilot report.
