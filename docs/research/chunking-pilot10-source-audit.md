# Independent raw-source diagnostic audit: selected ten documents

Date: 2026-11-18. Reference artifact:
[`chunking-pilot10-source-samples-20261118.json`](../../data/eval/chunking-pilot10-source-samples-20261118.json).

The agent inspected immutable raw HTML after the ten-document selection was
written. Neither normalization/parser functions nor predicted A/B documents,
chunks, or reports were loaded. The expectations were assigned by reading source
headings, surrounding provisions, quotation boundaries, and table captions.
Parser code remained frozen throughout this audit.

There are 30 bounded excerpts, three per selected document. Each contains its
source URL, raw HTML SHA256, immutable artifact path, DOM locator, full raw block
text from `BeautifulSoup.get_text(' ', strip=True)`, whitespace-collapsed matching
text, neighboring source context, expected hierarchy/scope, and a rationale.
Expected paths are explicit labels from the source, not guessed replacements for
model output. Quoted local paths remain separate from the amending provision;
their target references are `UNRESOLVED`.

| Document | Sample 1 | Sample 2 | Sample 3 |
| --- | --- | --- | --- |
| vbpl:17745 | Part I section 1 text | Part I section 5, decimal clause 5.1, item a | Part V commencement text |
| vbpl:13142 | Article 2 clause 1 | Article 2 clause 3 point a | Article 52 |
| vbpl:22927 | Issuing decision article 1 | Attached regulation article 1 clause 1 | Attached regulation article 14 |
| vbpl:157162 | Issuing circular article 1 text | Issuing circular article 3 text | Attached QCVN table 2, numeric cycle criteria row |
| vbpl:121486 | Amending article 1 clause 2 | Quoted local article 4b within article 1 clause 2 | Article 3 commencement text |
| vbpl:184065 | Amending article 1 clause 1 | Quoted local article 2 clause 1 point a within article 1 clause 1 | Article 15 clause 1 |
| vbpl:139892 | Article 2 clause 1 | Article 4 clause 1 point a | Article 41 clause 1 |
| vbpl:25164 | Article 2 text | Article 3 clause 1 point a | Article 30 clause 1 |
| vbpl:19414 | Article 1 text | Article 3 clause 1 | Article 121 clause 2 point a |
| vbpl:25898 | Article 2 clause 1 | Article 3 clause 1 point a | Article 8 clause 2, table 5 hectare conversion row |

Twenty-four samples support the stated flat host hierarchy. One supports literal
numeric table cells only. Five are explicitly unsupported for flat host scoring:
all three excerpts from vbpl:17745 use a source structure without an Điều host;
two from vbpl:22927 belong to an attached regulation that restarts article
numbering. These excerpts remain visible diagnostic evidence, with no invented
article mapping. The technical QCVN row in vbpl:157162 is partially supported:
its literal cells are explicit, but assigning it an article of the issuing
circular would be unsupported.

Only each sample's `evaluated_fields` may contribute to a score. Empty lists
exclude unsupported samples. A table row's leading row number must not become a
legal clause or point. The source row `10 000 m 2` retains its original rendered
superscript spacing; the threshold `12 000` is preserved verbatim. Numeric
comparisons should check the source cells without rewriting their values.

Raw-only replay verified all 30 SHA256 bindings, DOM locators, exact full block
texts, and unique whitespace-normalized matches in the respective raw document.
Each sample is shorter than 2,000 characters. Stable sample IDs are unique and
each selected document has exactly three samples. The parent comparison process
must independently align these excerpts to its frozen source text and report
missing or ambiguous matches; no offsets were invented during this audit.

This is **agent-source-audited**, with `human_reviewed=false`. It is sampled
diagnostic evidence, not full-document accuracy, authoritative legal advice, or
Q/A gold. Clear source labels do not establish temporal applicability or answer
support. Any disagreement exposed by the held-out run must be reported against
the frozen parser, without tuning this version on these samples.
