# Graph Report - legal_assistant  (2026-12-01)

## Corpus Check
- 98 files · ~114,165 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 10 file(s) not represented in the graph (top: .jsonl 4, (none) 2, .csv 2)

## Summary
- 873 nodes · 2655 edges · 30 communities (26 shown, 4 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 341 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `1353e75f`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- VBPLGatewaySyncService
- manifest.json
- test_corpus_pipeline.py
- Vietnamese Legal Assistant | Trợ lý Pháp luật Việt Nam
- test_hierarchy_safety.py
- verified.py
- gateway.py
- legal-assistant
- Docker Smoke Test
- Legal Data Ingestion
- Legal Document Normalization
- Legal Hierarchical Chunking
- Legal RAG Evaluation
- Legal RAG Retrieval
- Legal Citation Audit
- test_corpus_pipeline.py
- chunk_document
- Đánh giá human review và hướng tăng cường legal chunking
- Tạo và duyệt golden set đánh giá RAG pháp luật
- golden.py
- test_structure_enhancement.py
- corpus-pipeline.md
- cli.py
- RAG pilot10 source authoring notes — DRAFT
- Vietnamese Legal Assistant — Agent Instructions
- Pilot 10 văn bản mới: A/B chunking, 18/11/2026
- Corpus audit, legal chunking, and evaluation
- Human content review comparison - 2026-11-18

## God Nodes (most connected - your core abstractions)
1. `chunk_document()` - 47 edges
2. `NormalizedDocument` - 44 edges
3. `RawStore` - 41 edges
4. `VBPLGatewaySyncService` - 40 edges
5. `GatewaySyncState` - 38 edges
6. `normalize_document()` - 36 edges
7. `main()` - 35 edges
8. `SeedRecord` - 32 edges
9. `LegalChunk` - 31 edges
10. `evaluate_variants()` - 30 edges

## Surprising Connections (you probably didn't know these)
- `1. Audit the full corpus` --references--> `SeedRecord`  [INFERRED]
  docs/corpus-pipeline.md → src/legal_assistant/ingestion/models.py
- `Frozen baseline replay` --references--> `chunk_document()`  [INFERRED]
  docs/research/chunking-default-contract.md → src/legal_assistant/corpus/chunking.py
- `Work ledger` --references--> `NormalizedDocument`  [INFERRED]
  docs/chunking-pilot-implementation.md → src/legal_assistant/corpus/normalize.py
- `4.2 Vì sao baseline thất bại` --references--> `_source_blocks()`  [INFERRED]
  docs/research/legal-chunking-human-review-20261116.md → src/legal_assistant/corpus/normalize.py
- `Parser default and offline comparison contract` --references--> `normalize_document()`  [INFERRED]
  docs/research/chunking-default-contract.md → src/legal_assistant/corpus/normalize.py

## Import Cycles
- None detected.

## Communities (30 total, 4 thin omitted)

### Community 0 - "VBPLGatewaySyncService"
Cohesion: 0.07
Nodes (28): GatewayProgress, _increment(), _is_selected_status(), _normalized(), _selection_bucket(), GatewaySyncState, _status_name(), VBPLGatewaySyncService (+20 more)

### Community 1 - "manifest.json"
Cohesion: 0.05
Nodes (36): annotation_origin, answerable_count, automation_checks, case_count, created_at, dataset_version, document_count, document_ids (+28 more)

### Community 2 - "test_corpus_pipeline.py"
Cohesion: 0.06
Nodes (56): LegalChunk, AnnotationCandidate, _baseline_chunk(), _baseline_chunks(), BM25Index, _budget_context(), _covered(), evaluate_variants() (+48 more)

### Community 3 - "Vietnamese Legal Assistant | Trợ lý Pháp luật Việt Nam"
Cohesion: 0.09
Nodes (22): Agent skills | Skills cho coding agent, Citation audit | Kiểm tra citation, Contributing | Đóng góp, Data and research references | Dataset và nghiên cứu, Data integrity | Toàn vẹn dữ liệu, Docker handoff | Bàn giao Docker, Evaluation | Đánh giá, Full gateway corpus (+14 more)

### Community 4 - "test_hierarchy_safety.py"
Cohesion: 0.24
Nodes (15): document(), test_ambiguous_scopes_do_not_inherit_precise_path(), test_coverage_rejects_chunk_crossing_distinct_paths(), test_coverage_rejects_forged_chunks(), test_extraction_preserves_all_visible_text_once_and_duplicates(), test_inline_amended_clause_and_point_do_not_inherit_outer_path(), test_inline_quoted_clause_or_point_clears_outer_path(), test_issuing_authority_in_preamble_does_not_quarantine_document() (+7 more)

### Community 5 - "verified.py"
Cohesion: 0.09
Nodes (41): Parser default and offline comparison contract, Verification, _safe_path(), validate_chunk_coverage(), _read_golden(), _export_arm(), _measure(), run_holdout() (+33 more)

### Community 6 - "gateway.py"
Cohesion: 0.11
Nodes (21): CrawlService, is_access_blocked(), _origin(), SourceAccessBlocked, SourceScopeViolation, DiscoveryService, _selection_bucket(), SeedRecord (+13 more)

### Community 10 - "Docker Smoke Test"
Cohesion: 0.29
Nodes (6): Common mistakes, Docker Smoke Test, Handoff output, Preconditions, Safety boundaries, Smoke-test contract

### Community 11 - "Legal Data Ingestion"
Cohesion: 0.29
Nodes (6): Before external work, Common mistakes, Legal Data Ingestion, Replacement rule, Required outputs, Stop conditions

### Community 12 - "Legal Document Normalization"
Cohesion: 0.29
Nodes (6): Common mistakes, Legal Document Normalization, Normalize only supported values, Output contract, Preserve first, Validate before downstream use

### Community 13 - "Legal Hierarchical Chunking"
Cohesion: 0.33
Nodes (5): Boundary policy, Common mistakes, Legal Hierarchical Chunking, Parse uncertainty, Validate

### Community 14 - "Legal RAG Evaluation"
Cohesion: 0.33
Nodes (5): Common mistakes, Legal RAG Evaluation, Metrics and report, Run contract, Split discipline

### Community 15 - "Legal RAG Retrieval"
Cohesion: 0.33
Nodes (5): Common mistakes, Experiment contract, Legal RAG Retrieval, Required report, Temporal and metadata behavior

### Community 16 - "Legal Citation Audit"
Cohesion: 0.40
Nodes (4): Audit each claim-citation pair, Common mistakes, Legal Citation Audit, Outcome policy

### Community 17 - "test_corpus_pipeline.py"
Cohesion: 0.09
Nodes (41): audit_dataset(), artifact_bytes(), issue(), _source_date(), _text_length(), _artifact(), _changed_fields(), compare_snapshots() (+33 more)

### Community 18 - "chunk_document"
Cohesion: 0.05
Nodes (75): Decisions, Verified hierarchy pilot — implementation record, Work ledger, Frozen baseline replay, Duyệt pilot hierarchy trên tập verify, Hierarchy hoạt động thế nào, Người duyệt cần làm gì, Tạo pilot (+67 more)

### Community 19 - "Đánh giá human review và hướng tăng cường legal chunking"
Cohesion: 0.04
Nodes (45): Bộ tham chiếu và phương pháp đo, Kết quả đo trước/sau tăng cường chunking trên 6 văn bản pilot, Mở artifact để xem xét, Những gì đã thay đổi, Tái lập, Từng văn bản và hai ca khó, Văn bản 5, Văn bản 6 (+37 more)

### Community 20 - "Tạo và duyệt golden set đánh giá RAG pháp luật"
Cohesion: 0.25
Nodes (6): Bạn điền CSV như thế nào, Bộ đã tạo bao gồm gì, Các trường tối thiểu, Dùng cho các điểm số của toàn hệ thống, Nên tạo bằng cách nào, Tạo và duyệt golden set đánh giá RAG pháp luật

### Community 21 - "golden.py"
Cohesion: 0.05
Nodes (49): freeze_golden(), GoldenSet, _json(), _metrics(), _path(), ReviewedChunk, score_golden(), audit_review() (+41 more)

### Community 23 - "test_structure_enhancement.py"
Cohesion: 0.23
Nodes (16): document(), test_appendix_heading_prevents_later_provision_class_promotion(), test_blockquote_formula_does_not_inherit_body_parent(), test_dom_amendments_keep_outer_and_quoted_paths_separate(), test_dom_class_cannot_turn_mismatched_text_into_legal_heading(), test_explicit_unique_amendment_article_seeds_quoted_clause_only(), test_footer_scope_overrides_provision_classes(), test_formula_table_has_exact_source_cells_and_parent() (+8 more)

### Community 25 - "cli.py"
Cohesion: 0.05
Nodes (55): build_parser(), _crawl(), DatasetCompatibilityError, _discover(), _discovery_profile(), _extract_pdf(), _load_seed(), main() (+47 more)

### Community 26 - "RAG pilot10 source authoring notes — DRAFT"
Cohesion: 0.22
Nodes (9): Frozen inputs and raw artifacts, Handoff limits, Integrity and citation policy, Negative cases requiring human review, RAG pilot10 source authoring notes — DRAFT, Scope and split limits, vbpl:139892 — 53/2019/QH14, vbpl:184065 — 283/2025/NĐ-CP (+1 more)

### Community 34 - "Vietnamese Legal Assistant — Agent Instructions"
Cohesion: 0.25
Nodes (6): Engineering practice, graphify, Purpose and safety, Retrieval, answers, and evaluation, Source and data integrity, Vietnamese Legal Assistant — Agent Instructions

### Community 35 - "Pilot 10 văn bản mới: A/B chunking, 18/11/2026"
Cohesion: 0.29
Nodes (7): File bàn giao và cách duyệt, Hai CSV đã được human review, Kết quả đủ 10 văn bản, Pilot 10 văn bản mới: A/B chunking, 18/11/2026, Thiết kế bộ mới và chống dùng lại dữ liệu, Tái lập và hướng tiếp theo, Đối chiếu các đoạn từ nguồn, độc lập với dự đoán

### Community 37 - "Corpus audit, legal chunking, and evaluation"
Cohesion: 0.40
Nodes (5): 1. Audit the full corpus, 2. Build a stratified pilot, 3. Prepare human gold labels and compare, Corpus audit, legal chunking, and evaluation, Human reviewed chunk regression golden set

### Community 38 - "Human content review comparison - 2026-11-18"
Cohesion: 0.40
Nodes (5): Document outcomes, Human content review comparison - 2026-11-18, Reproduction and checks, Scope and next review, Validation and provenance

## Knowledge Gaps
- **1 isolated node(s):** `legal-assistant`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 258 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **4 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Parser default and offline comparison contract` connect `verified.py` to `corpus-pipeline.md`, `test_corpus_pipeline.py`, `chunk_document`?**
  _High betweenness centrality (0.101) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `chunk_document()` (e.g. with `Frozen baseline replay` and `LegalUnit`) actually correct?**
  _`chunk_document()` has 3 INFERRED edges - model-reasoned connections that need verification._
- **What connects `legal-assistant` to the rest of the system?**
  _1 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `VBPLGatewaySyncService` be split into smaller, more focused modules?**
  _Cohesion score 0.06993006993006994 - nodes in this community are weakly interconnected._
- **Why does `_source_blocks()` connect `Đánh giá human review và hướng tăng cường legal chunking` to `chunk_document`?**
  _High betweenness centrality (0.092) - this node is a cross-community bridge._
- **Are the 31 inferred relationships involving `NormalizedDocument` (e.g. with `Work ledger` and `chunk_document()`) actually correct?**
  _`NormalizedDocument` has 31 INFERRED edges - model-reasoned connections that need verification._
- **Should `manifest.json` be split into smaller, more focused modules?**
  _Cohesion score 0.05405405405405406 - nodes in this community are weakly interconnected._