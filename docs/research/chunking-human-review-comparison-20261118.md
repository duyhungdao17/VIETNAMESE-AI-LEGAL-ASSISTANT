# Human content review comparison - 2026-11-18

Both reviewed CSVs pass immutable-binding validation against their respective frozen pilots. Reviewer: Hung on all 128 rows. This records user-confirmed content acceptance, not independently verified hierarchy/citation gold. CSVs and pilot artifacts were read without modification.

| Measure | Old hierarchy-v5 | Enhanced hierarchy-v6 |
|---|---:|---:|
| Rows | 53 | 75 |
| Accept | 35 | 59 |
| Reject | 7 | 0 |
| Discovery | 11 | 16 |
| Pending / empty reviewer | 0 / 0 | 0 / 0 |
| Notes | 7 | 0 |
| Parser discovery chunks | 17 | 16 |
| Accepted parser discovery chunks | 0 | 0 |
| Accepted source characters | 6,426 | 11,071 |
| Rejected source characters | 5,580 | 0 |
| Discovery source characters | 6,722 | 7,634 |
| Total chunked characters | 18,728 | 18,705 |

The old parser predicted 36 citation candidates and 17 discovery chunks. Its seven rejects include one candidate and six discovery chunks. The enhanced parser predicts 59 candidates and 16 discovery chunks; the decisions accept those 59 candidates and retain all 16 discovery decisions. These are content decisions; citation predictions are not thereby legal gold.

## Document outcomes

A/R/D denotes accept/reject/discovery decisions. Pending is zero for every document. Each old rejected row has a note; all other rows have no notes. All reviewers are Hung.

| Document | Old A/R/D | New A/R/D | Old accepted chars | New accepted chars | Old rejected to new accepted/discovery/unassigned chars |
|---|---:|---:|---:|---:|---:|
| vbpl:27903 | 3/0/2 | 3/0/3 | 1051 | 1051 | 0/0/0 |
| vbpl:167013 | 5/0/2 | 5/0/2 | 1088 | 1088 | 0/0/0 |
| vbpl:183982 | 6/0/2 | 6/0/3 | 872 | 872 | 0/0/0 |
| vbpl:186138 | 8/0/2 | 8/0/3 | 1266 | 1266 | 0/0/0 |
| vbpl:187098 | 0/3/1 | 16/0/3 | 0 | 2295 | 2295/916/15 |
| vbpl:176185 | 13/4/2 | 21/0/2 | 2149 | 4499 | 2350/0/4 |

All 6,426 previously accepted characters remain accepted. Of 5,580 previously rejected characters, 4,645 are now accepted, 916 remain discovery, and 19 are inter-unit newline characters outside new chunks. Another four previously discovery newline characters are outside new chunks: 23 fewer chunked characters in total. Direct source-coordinate inspection confirmed all 23 omitted characters are newlines and no new chunked coordinates were added. Source text and source hashes match across both pilots for all six documents.

Character coverage is the union of zero-based Unicode source intervals, end exclusive; it does not count duplicated overlap twice. The 53 and 75 rows have different boundaries, so chunk IDs are never paired. Raw acceptance fractions (35/53 versus 59/75) describe these bundles only; document/source coverage is the more useful comparison. Rows and characters are dependent observations; no significance or population claim is made.

## Validation and provenance

Checked exact row ID coverage, duplicates, unknown IDs, nonempty reviewers, known decisions, document/source hash, source offsets, article/clause/point, parser citation flag (allowing spreadsheet TRUE/FALSE casing), and review configuration fingerprint. Verified frozen output hashes and exact chunk text slices against stored normalized sources. Historical parser hashes are taken from each manifest; the currently installed parser is not substituted. Both audits have zero errors. Invalid reviews retain raw decision counts but receive no acceptance score.

The old CSV decodes as cp1252 and already contains damaged Vietnamese notes, including question-mark replacements. The report preserves its exact CSV bytes in base64, its SHA-256, and each note field as decoded text plus base64 bytes. No note was repaired or guessed. A clearly lossy excerpt is `phân c?p: chua rõ (t`; it must not be treated as a faithful transcription. The new CSV decodes as UTF-8 with BOM and contains no notes.

| Binding | Old SHA-256 | Enhanced SHA-256 |
|---|---|---|
| Reviewed CSV | `95e155255dcc451862fbf7c5dd56bb2184da0f23f58c748f8f2e162b2541419f` | `3f3f21172ee923900237eb859f30f6625b8371af29da446f102011f3bad4892d` |
| Pilot manifest | `4d6ac44822628b9c9016f8751e944091c804a07257923c9a64393abe4163905b` | `d4e6b5af593bf6a998203ef1a61f7e3df5b32aab47fc2007dc11ebb22b71d131` |
| Review configuration | `bd1001982785cb0e14f45b8ec0429c7f83bb63a53a142069b094ce1fafc617de` | `307e2570b877be68e900a892c929e6186bfc935b6b5c19301e986823d7a46b6f` |
| Historical parser | `89b9144b19450610821351cea5f29ceb914446f4ff30b50072e743be976059ae` | `d7ae13e3b37985ccf0839f642a87270b0f2e842fa580334d59488af2bbbd6169` |

Per-document raw source hashes, normalized source text hashes, frozen artifact hashes, intervals, reviewers, decisions and notes are in [the machine-readable audit](../../data/processed/human-review-comparison-20261118.json).

## Scope and next review

This is a development comparison on the same six previously inspected documents. Two old manifest entries were labelled test; all six have now informed development and cannot support a fresh held-out claim. No retrieval evaluation, citation correctness score, hierarchy accuracy, embedding/index change, or legal conclusion is produced here. Absence of new notes is not proof that all hierarchy paths were independently verified.

Proceed with a frozen-parser A/B on ten independent documents after selecting inputs without looking at outputs. Retain separate content decisions, predicted citation eligibility, and independent hierarchy/source labels; keep discovery chunks quarantined until citation support is explicitly verified. Manually inspect the amendment document vbpl:187098 and table document vbpl:176185, concentrating on the 916 rejected-to-discovery characters and quoted/table parent paths. Ask the reviewer to re-enter the seven old notes in UTF-8 in a separate annotation artifact if their exact wording matters; preserve the existing CSV.

## Reproduction and checks

Call `compare_reviews(oldpilot, newpilot, oldcsv, newcsv)` from `legal_assistant.corpus.review_audit` using the paths recorded in the JSON. The API reads inputs only. `uv run pytest tests/unit/test_review_audit.py -q` passes 14 cases, including tampered artifacts/rows, missing/duplicate/unknown IDs, reviewer/decision failures, preserved legacy notes, source-coordinate incompatibility, and accepted content on parser-discovery chunks without promoting citations. No original CSV, frozen pilot, or default parser was edited.
