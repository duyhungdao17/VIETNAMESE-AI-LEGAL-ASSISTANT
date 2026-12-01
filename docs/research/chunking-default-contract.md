# Parser default and offline comparison contract

The corpus normalization default is `enhanced` (`hierarchy-v6`). The explicit
`legacy` mode bypasses `structure.enhance_document` and retains the preceding
`hierarchy-v5` normalization behavior. Both modes consume the same immutable raw
HTML and provenance; neither changes raw artifacts or an existing corpus.

```python
normalize_document(document_id, source_url, source_hash, data,
                   parser_mode='enhanced')
load_verified_document(reference, parser_mode='enhanced')
```

`parser_mode` is keyword-only and accepts exactly `legacy` or `enhanced`.
Unknown values raise `ValueError`. Omitting it is equivalent to explicitly
selecting `enhanced`. The verified loader keeps all existing hash, source
identity, timestamp, and JSON/HTML agreement checks in either mode.

The normal CLI corpus paths keep this default:

| Entry point | Normalization path | Default |
| --- | --- | --- |
| `build-pilot` / `build_pilot` | `normalize_document` | enhanced |
| `build-verified-pilot` / `build_verified_pilot` | `load_verified_document` | enhanced |
| `build-verified-corpus` / `run_verified_corpus` | `load_verified_document` | enhanced |

The mode switch is a Python API for paired offline evaluation. No additional CLI
flag is introduced. The repository currently implements ingestion, corpus
validation, and local retrieval evaluation. It has no runtime chatbot service or
production Qdrant integration to wire to this setting. A future service must
consume the reviewed corpus and preserve its parser/index identity.

## Frozen baseline replay

On 2026-11-18, explicit legacy normalization and the current `chunk_document`
were replayed against only the six selected raw references in
`data/processed/verified-hierarchy-pilot-20261113-v2/verified-index.json`, using
the frozen manifest's `max_chars=1800`. No new held-out documents were parsed
during this compatibility check.

All six source texts matched exactly. Ordered unit kind, label, text, offsets,
hierarchy (`part/chapter/section/article/clause/point`), and citation verification
matched the frozen `documents.jsonl`. All 53 chunks across frozen `chunks.jsonl`
and `discovery_chunks.jsonl` matched by chunk ID, content, offsets, hierarchy,
and citation verification. New model fields remain at empty/default values in
legacy mode; they do not alter this baseline identity.

| Source ID | Units | Chunks, including discovery | Replay |
| --- | ---: | ---: | --- |
| vbpl:27903 | 21 | 5 | exact |
| vbpl:167013 | 22 | 7 | exact |
| vbpl:183982 | 26 | 8 | exact |
| vbpl:186138 | 30 | 10 | exact |
| vbpl:187098 | 62 | 4 | exact |
| vbpl:176185 | 155 | 19 | exact |

This establishes compatibility with the frozen six-document baseline, not
quality on unseen documents. Paired held-out runs must select the same raw
reference for A (`legacy`) and B (`enhanced`) and record parser fingerprints,
dependency lock hash, split identity, source hashes, chunk configuration, and
per-document outputs. Parser and chunking rules must remain frozen before any
held-out result is observed; errors found afterward belong to a future version.

## Verification

`tests/unit/test_parser_modes.py` checks the enhanced default, explicit legacy
amendment behavior, verified-loader forwarding, and invalid-mode rejection.
The focused parser and corpus integration selection passed 89 tests:

```powershell
.venv/Scripts/python.exe -m pytest tests/unit/test_parser_modes.py tests/unit/test_structure_enhancement.py tests/unit/test_verified_pilot.py tests/unit/test_corpus_pipeline.py tests/unit/test_hierarchy_safety.py tests/unit/test_structured_chunks.py
```

The default remains a corpus-processing contract. A parser flag does not imply
that generated legal answers or citations have been independently verified.
