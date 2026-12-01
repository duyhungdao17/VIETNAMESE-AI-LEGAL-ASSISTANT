# Vietnamese Legal Assistant — Agent Instructions

## Purpose and safety

- This repository builds a Vietnamese legal **research** assistant. It is not legal advice.
- Do not present generated content as definitive legal advice. Preserve uncertainty and abstain when authoritative evidence is insufficient.
- Do not fabricate, repair, or silently remap legal citations.

## Source and data integrity

- Prefer authoritative Vietnamese legal sources. Preserve each record's source URL, crawl time, content hash, and source identifier.
- Keep historical and expired documents. Model effective dates, status, amendments, replacements, and version lineage; never delete them merely because they are not current.
- Preserve legal hierarchy from document through article, clause, and point. Do not use token-only chunking where it loses a legal reference.
- Treat raw source data as immutable. Normalized data and indexes must be reproducible from versioned inputs and configuration.

## Retrieval, answers, and evaluation

- Retrieval changes require a reproducible comparison with the existing baseline; report dataset, split, index version, embedding version, metrics, and latency.
- Keep evaluation-only datasets out of training and prompt-tuning data.
- Legal answers must cite only retrieved, authoritative evidence and expose source identity plus available article/clause information.
- Citation verification must check source existence, referenced hierarchy, and evidence support. If any required citation cannot be verified, return a clearly marked insufficient-evidence response rather than the unsupported claim.

## Engineering practice

- Use typed Python and Pydantic schemas for public data and API boundaries when the application is introduced.
- Keep provider-specific code behind interfaces; do not bind retrieval behavior to a single LLM or embedding vendor.
- Never commit secrets, raw credentials, or production URLs. Keep `.env` ignored and document variable names only in `.env.example`.
- Ask for explicit authorization before destructive re-ingestion, schema migration, production access, or use of credentials supplied in chat.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
