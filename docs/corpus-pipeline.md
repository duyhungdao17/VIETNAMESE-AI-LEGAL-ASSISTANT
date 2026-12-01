# Corpus audit, legal chunking, and evaluation

This workflow is for legal research. Raw responses are immutable; all reports and chunks are derived versions. JSON preserves source metadata and response provenance. HTML preserves the document content used to reconstruct legal hierarchy. A file's presence alone does not prove that it contains usable law text.

Keeping both files is appropriate here: JSON is the structured source response and metadata record; HTML is the exact document body used by the parser. The HTML currently duplicates content embedded in JSON, which costs storage but permits independent hash, readability, and parser checks. Do not drop either raw artifact merely to save space; any deduplicated storage format would need a separate, reproducible derived version.

## 1. Audit the full corpus

~~~powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli audit-corpus --dataset-root data/raw/vbpl-gateway-full-20260926 --report-out data/processed/audit-vbpl-gateway-full-20260926.json
~~~

The command reads the record log, manifest, and every referenced document and discovery artifact. It checks paths, existence, SHA-256, JSON/UTF-8 validity, HTML text, JSON-to-HTML agreement, provenance, duplicate IDs, manifest counts, and orphan files. The report contains counts, source-status distribution, and per-ID issue codes. It does not fetch or rewrite source data. A new report path is required for each run.

Read discovery completeness separately from content usability. The observed gateway total can change during a crawl, so a stable complete listing pass and resolved pending details are needed before claiming snapshot completeness. Records with missing or empty content remain in raw storage but cannot enter citation-capable chunks.

`--status-scope all` includes every status returned by a listing, but the default listing still uses the gateway's smaller view-count subset. Add `--full-catalog` with a new dataset version to discover the much larger issue-date catalog; `--list-only --page-size 500` can audit its IDs before downloading details. The configuration hash prevents resuming an existing view-count dataset with the broader scope.

`sync-vbpl --resume --status-scope all --page-size 10 --all-pages` retries pending details first, then walks the list again to find unseen IDs. It skips completed IDs, including records whose content or metadata failed the audit. To fetch those IDs again without replacing historical raw records, use a fixed `SeedRecord` JSONL file and a new dataset version:

When the original page size makes a full rewalk expensive, `sync-vbpl --list-only --status-scope all --page-size 500 --all-pages` can record a fresh listing in a new dataset version without fetching detail records. Compare its seen IDs with the original checkpoint, then fetch only the missing IDs into another new dataset using `refresh-vbpl`. The list-only dataset records its page size in the configuration hash and preserves every listing response.

~~~powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli refresh-vbpl --seed data/processed/vbpl-review-v4-seeds.jsonl --api-base-url $env:LEGAL_ASSISTANT_GATEWAY_BASE_URL --dataset-version vbpl-gateway-review-v4 --data-root data/raw --confirm-public-source-access
~~~

Add `--resume` with the same seed and dataset version after an interrupted refresh. The refresh output is a separate raw dataset; audit it before selecting replacement content. A new response can still have missing HTML or inconsistent metadata.

To make one self-contained dataset from the audited versions, merge them into a new raw version, then resume the normal gateway sync. The merge keeps one record per ID: the original record, an eligible reviewed replacement where available, or a newly discovered record. It copies and verifies each selected artifact and writes `merge-manifest.json` plus `merge-lineage.jsonl`; the source datasets are unchanged.

~~~powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli merge-vbpl --base-dataset-root data/raw/vbpl-gateway-full-20260926 --review-dataset-root data/raw/vbpl-gateway-review-v4 --new-dataset-root data/raw/vbpl-gateway-new-20261101 --discovery-dataset-root data/raw/vbpl-gateway-discovery-20261031 --eligible-additions data/processed/eligible-additions-20261101.jsonl --dataset-version vbpl-gateway-merged-20261101 --page-size 500
$gatewayBaseUrl = (Get-Content -Raw data/raw/vbpl-gateway-merged-20261101/manifest.json | ConvertFrom-Json).source_base_url
.\.venv\Scripts\python.exe -m legal_assistant.cli sync-vbpl --api-base-url $gatewayBaseUrl --dataset-version vbpl-gateway-merged-20261101 --page-size 500 --status-scope all --all-pages --max-discovery-passes 2 --resume --confirm-public-source-access
~~~

`sync-vbpl` starts listing at page 1 and skips completed IDs in the merged checkpoint. It retries pending IDs and fetches newly listed IDs. An API listing total is not proof of complete coverage; use `audit-corpus` on the merged version and keep unresolved IDs visible.

If the public gateway times out, the CLI saves the last completed page, marks discovery incomplete, and exits with code 3. Retry the same `--resume` command when the API responds; `--request-timeout-seconds 90` can help with slow responses. The next run starts listing at page 1 because the API's page order can change, but completed document IDs are skipped.

The 2026-11-02 merged sync added four records. The final audit at `data/processed/audit-vbpl-gateway-merged-20261101-final.json` reports 37,627 records, 36,280 usable documents, zero artifact hash mismatches, zero orphan artifacts, and 100 pending details. Each of the two latest full listing passes contained 37,710 unique IDs while the API reported 37,711. The unknown listing gap remains unresolved, so the manifest correctly retains `discovery_incomplete=true`.

The 2026-11-05 audit of the updated merged dataset is at `data/processed/audit-vbpl-gateway-merged-20261105-v4.json`. It checked all 37,631 records and found 36,284 with usable JSON/HTML content. There are 1,296 empty HTML responses, 51 missing HTML artifacts, 65 missing effective-status values, 34 reversed effective-date ranges, two missing document numbers, one missing title, and four mismatches between the listing status and detail JSON. There are 36,192 records without any audit issue and 100 additional pending IDs. All referenced hashes, artifact IDs, source hosts, document IDs and URLs, existing JSON/HTML pairs, API failure flags, and SQLite ID sets passed their checks; no orphan artifacts were found. `data/processed/vbpl-merged-audit-review-20261105-seeds.jsonl` contains the 1,439 flagged IDs plus the 100 pending IDs for a separate, resumable refresh. These are local consistency and provenance checks; verifying that the current public source still shows the same text requires a fresh source comparison.

The third full read-only audit of vbpl-gateway-full-20260926 found 37,357 completed records and 35,892 usable JSON/HTML pairs. It found 1,404 empty HTML documents, 61 missing HTML documents, 65 missing effective-status values, 34 records with an effective-end date earlier than the effective-start date, two missing document numbers, and one missing title. One reversed-date example was checked against the source JSON and is a source-value anomaly, not a parser correction. Referenced artifact hash mismatches, orphan artifacts, missing provenance, non-200 artifacts, and source ID/URL mismatches were all zero; SQLite seen/completed/pending counts matched the manifest. The crawl checkpoint reported 37,470 observed, 37,457 seen, 100 pending details, and 13 not seen relative to the observed total. Therefore this is not a complete, fully usable snapshot: the pending details and listing gap need a separate, authorized crawl continuation. The raw files are retained unchanged. See the versioned report in data/processed/audit-vbpl-gateway-full-20260926-v3.json for individual source IDs and issue codes.

## 2. Build a stratified pilot

~~~powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli build-pilot --dataset-root data/raw/vbpl-gateway-full-20260926 --output data/processed/vbpl-pilot-v5 --limit 200 --seed pilot-v1 --max-chars 1800
~~~

The selection is deterministic and balances source status, document type, and HTML length across all eligible records, not an early per-status cap. The builder validates JSON/HTML hashes and their content agreement before stratifying, then revalidates selected artifacts. It writes normalized documents, citation-capable chunks, discovery-only chunks, and a pilot manifest recording input manifest hash, parser and selection versions, selection, warnings, and counts. It refuses to overwrite an existing pilot version. Pilot v5 has 200 documents, 39,501 citation-capable chunks from 173 documents, 27 discovery-only documents, 1,982 discovery-only chunks, and 583 parser warnings; 514 annotation candidates were exported. Pilot v4 remains an exploratory historical version made with the capped candidate pool.

The parser reads document, part, chapter, section, article, clause, and point boundaries. It keeps a verified ancestor path with each chunk. The smallest supported unit is used where possible; unusually long units split into ordered parts inside their parent. Fixed-size windows and whole-article chunks are comparison baselines only. Unverified paths are marked and kept out of the citation-capable chunk file. Tables, annexes, malformed headings, and dates still require manual review; neither the parser nor a retrieval score verifies legal applicability.

The primary retrieval boundary is the smallest verified legal unit, normally a point or clause and otherwise an article. Each unit carries its document identity, version/provenance, ancestor headings, source-text offsets, and available effective dates. A long unit may become ordered subchunks, but never crosses its legal parent. Short continuation paragraphs are joined to their preceding unit when the verified path is unchanged. The embed text adds a short document/hierarchy context; the cited content and offsets remain the source excerpt.

Whole-resolution or whole-chapter chunks are too broad for precise evidence retrieval and can mix provisions with different conditions. Pure semantic segmentation may group related language, but its boundaries can cross an article or clause and make exact legal references ambiguous. Semantic similarity is better tested later for candidate retrieval or reranking over these citation-safe units, not as the only source of truth for chunk boundaries. If a heading cannot be verified, retain the text in discovery-only output, surface a parser warning, and do not manufacture an article/clause/point citation.

## 3. Prepare human gold labels and compare

~~~powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli prepare-gold-candidates --pilot-dir data/processed/vbpl-pilot-v5 --output data/eval/runs/vbpl-pilot-v5-candidates.jsonl
~~~

Candidates contain source ID, URL/hash, exact offsets, path, and text. They are annotation aids, not gold labels. Have a reviewer write approximately 120 answerable questions plus 20 insufficient-evidence questions spanning article lookup, clause/point detail, definitions, time-sensitive cases, and cross-references. Each gold JSONL line uses the GoldCase schema: query, split (dev or test), answerable, and evidence entries with document_id, start, end, article, clause, and point. Verify each question against the source document. Keep document families and versions in only one split; freeze test labels before choosing settings.

~~~powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli evaluate-chunking --pilot-dir data/processed/vbpl-pilot-v5 --gold-file data/eval/gold-v1.jsonl --split test --top-k 20 --report-out data/eval/runs/chunking-bm25-test-v1.json
~~~

The evaluator requires each labeled span to resolve inside a verified article path before scoring. It compares fixed windows, article chunks, and hierarchical chunks using the same local BM25 implementation and corpus. Evidence coverage and exact-citation credit require at least 80% of the gold span; citation credit additionally requires a verified matching legal path. The report includes Recall@5/10/20, exact citation rate, MRR, NDCG, per-query ranks, p50/p95 query latency, chunk counts, pilot manifest hash, and gold hash. Missing human labels are a missing evaluation result, not a zero score. Dense embeddings and answer-generation/abstention metrics need separate frozen configurations and labels before those claims can be made.

An eight-question provisional dev smoke set is included at data/eval/dev-smoke-v1.jsonl. Its spans and legal paths were checked against the generated candidates, but the questions were drafted during implementation, not independently reviewed. It is not a sealed test set or a representative legal benchmark. Run it with:

~~~powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli evaluate-chunking --pilot-dir data/processed/vbpl-pilot-v5 --gold-file data/eval/dev-smoke-v1.jsonl --split dev --top-k 20 --report-out data/eval/runs/chunking-bm25-dev-smoke-pilot-v5.json
~~~

On pilot v5 and this smoke set, fixed/article/hierarchy Recall@10 was 0.75/0.875/0.75, MRR was 0.466/0.629/0.576, and exact citation@10 was 0/0/0.75. Their p95 local BM25 query latencies were approximately 29/84/227 ms. These are diagnostic numbers only. The article baseline retrieves broader spans more easily; the hierarchical variant preserves clause and point identity but creates more chunks and has higher lexical-search latency. The hierarchy variant missed both questions about source ID vbpl:176350 in its top 10, so document-level aggregation or lexical normalization is worth testing next. Use an independently reviewed, document-disjoint test set to choose a production method.

Run the local tests with:

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
~~~

The default normalization mode is now `enhanced`; `legacy` is available only for
controlled offline comparison. See [the parser contract](research/chunking-default-contract.md),
[the reviewed six-document comparison](research/chunking-human-review-comparison-20261118.md),
and [the unseen ten-document A/B report](research/chunking-pilot10-ab-20261118.md).
The paired runner preserves validation failures as quarantined cases; passing
source checks does not establish legal hierarchy accuracy.

## Human reviewed chunk regression golden set

For end-to-end retrieval and answer evaluation, use the separate
[RAG QA golden-set guide](research/rag-golden-set-guide.md). It provides 30
source-bound question/reference/evidence drafts and a human review workflow;
chunk acceptance alone is not QA gold.

Use `freeze-chunking-golden` to version a completed review and
`score-chunking-golden` to compare a future pilot on the same sources. Frozen
data includes the reviewed CSV bytes, normalized documents, chunks and labels,
the original pilot manifest, audit and SHA-256 bindings. Existing versions cannot
be overwritten. Keep this evaluation-only data out of training and prompt examples.

On 2026-11-30, the pilot10 v3 enhanced CSV has 576 reviewed rows from **three**
documents: 550 accept and 26 discovery, all by Hung. The other seven pilot
documents remain quarantined and are not human-labelled golden data. Eleven
`point` cells differ from their frozen chunks (`đ` became `d`). The
[submitted CSV and integrity issues](../data/eval/chunking-pilot10-review-submission-20261130-v1/issues.json)
are preserved separately; an official golden version must wait for those legal
reference differences to be clarified. Neither the CSV nor the parser is
silently repaired, and a failed binding cannot receive a golden score.

After a source-bound review passes validation:

```powershell
.venv/Scripts/legal-assistant freeze-chunking-golden --pilot-dir data/processed/chunking-pilot10-ab-20261118-v3/enhanced --review-csv <validated-review.csv> --output data/eval/chunking-pilot10-human-v1
.venv/Scripts/legal-assistant score-chunking-golden --golden-dir data/eval/chunking-pilot10-human-v1 --candidate-pilot <new-pilot-directory> --report-out data/eval/runs/new-chunking-regression.json
```

The default `--label-scope content_boundaries` records approved content and
segmentation. Use `content_boundaries_hierarchy` only when the reviewer explicitly
confirmed hierarchy too. Neither scope creates question/answer retrieval gold or
independently verified legal citation gold. This is a regression set, not a new
unseen test set after its examples have informed development.

| Metric | Meaning |
| --- | --- |
| `accepted_content_recall` | Accepted source characters still present in any candidate chunks / all accepted source characters. |
| `accepted_boundary_precision/recall/f1` | Exact start/end boundary agreement on chunks intersecting accepted content. New chunk IDs do not matter; new splits/merges do. |
| `approved_path_agreement` | Accepted source characters with unchanged hierarchy, citation eligibility, scope, quoted path/target and table metadata. This measures agreement with the approved output, not independent legal correctness. |
| `discovery_citation_leakage` | Reviewed discovery characters appearing in candidate citation-eligible chunks / all reviewed discovery characters. Must remain zero. |
| `reject_citation_leakage` | Reviewed rejected characters appearing in candidate citation-eligible chunks / all rejected characters. Undefined when there are no rejected labels. |

The report includes per-document counts, micro aggregates, dataset/candidate/
evaluator hashes, parser identities, Python and dependency lock identity.
Missing documents or failed retention receive zero preservation credit; changed
source identity/text/coordinates make the aggregate incomparable instead of
grading only the remaining documents. Invalid chunk bindings stop evaluation.
The command writes a report and exits 1 when strict regression checks fail.

Preserving the current baseline should produce recall/path/F1 of 1 and discovery
leakage of 0. A deliberate improvement may change boundaries or repair a known
baseline path; review that change and create a new version instead of editing
old golden labels to make a run pass. Retrieval Recall/MRR/nDCG still require
independent queries and source evidence and are not produced by these commands.
