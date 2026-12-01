# RAG pilot10 source authoring notes — DRAFT

Status: agent-authored candidate labels; no human approval. Downstream review records must remain `human_reviewed=false` / pending until a person reviews each case. This is a legal research evaluation draft, not legal advice.

## Scope and split limits

- Exactly 30 cases: 24 answerable (8 each from `vbpl:184065`, `vbpl:139892`, `vbpl:25164`), 5 abstentions and 1 clarification. Five answerable cases combine multiple provisions, and two are paraphrases.
- Corpus scope is only three frozen snapshots from `chunking-pilot10-ab-20261118-v3/enhanced/documents.jsonl`. Questions explicitly ask the content of a named snapshot. No affirmative answer asserts present legal applicability.
- This is a regression/development seed, not an unseen or certified held-out benchmark. Do not train, tune prompts, select thresholds or optimize retrieval using evaluation-only records. Shared `family_id` values bind overlapping evidence and paraphrases; any split must keep families together and document/version leakage must be disclosed.
- All listed anchors are required evidence, never retrieval alternatives. The negative cases have no positive support anchors or claims. Their abstention/clarification labels are proposed scope-limited expectations, not proof of global legal unanswerability.
- No generation outputs, retrieval predictions or historical benchmark scores were used to author labels. No mutable CSV labels were treated as source truth.

## Integrity and citation policy

- Verified each archived HTML SHA-256 against the verified-index artifact and frozen document source hash. Each selected whole BODY unit was checked against its exact `[start:end]` source-text slice and found in decoded raw HTML text after entity decoding and whitespace collapse. Offsets remain in the frozen source text, not in the whitespace-collapsed raw HTML.
- Inspected raw visible surrounding context for article 14/15 of the decree, definitions/damage provisions of the reserve law, and age/medical/birthday provisions of the elder law. The evidence appendix preserves the exact selected unit text and hierarchy for independent review.
- No point `đ` source anchor is selected. RAG-003 intentionally preserves the raw target text “điểm đ khoản 1 Điều 5”; that is a repeal target named inside decree article 14 clause 3, not a remapped anchor point. It must not become `d`.
- The previously reported eleven `đ`→`d` changed chunk metadata records remain unresolved. This authoring step neither edits nor accepts those records. The binder must reject changed or mismatched chunks and independently verify selected anchors do not overlap them; source-supported labels alone do not establish retrieval eligibility.
- Article 14 header anchors are required to establish that its clauses amend Nghị định 120/2020/NĐ-CP. Header and operative clause are both needed, although the question type remains lookup. RAG-016 includes the introductory clause as well as points a and b to retain the compensated subject.
- Conditions retained: Vietnamese nationality and age 60 in the definition; voluntary-contribution exception; medical priority at 80 with emergency/under-6/severe-disability exceptions; direct causal link for reserve-equipment income loss; correct birthday ages and responsible officials.

## Negative cases requiring human review

| Case | Draft expectation | Specific insufficiency |
| --- | --- | --- |
| RAG-025 | abstain | No identified locality or official phone/contact source. |
| RAG-026 | abstain | No locality/personnel record; a statutory office is not its current officeholder. |
| RAG-027 | abstain | No personal mobilization order or schedule. |
| RAG-028 | clarify | Age and individual eligibility facts are absent. Asking for facts is not a legal entitlement determination. |
| RAG-029 | abstain | Full-text scans of all three snapshots did not reveal a monetary administrative penalty for the named behavior. The reserve law contains general inspection/violation-handling responsibilities, which do not establish a fine. A reviewer should confirm this scope-limited negative. |
| RAG-030 | abstain | Three snapshots cannot establish all provisions and complete amendment history of Nghị định 120/2020/NĐ-CP through 2026-11-30. |

## Frozen inputs and raw artifacts

- Seed SHA-256: `7ad728955eab97084c2106d83724a09281f120db7a6c99064ca25e59e8a168ab`.
- Frozen documents SHA-256: `c3383df36125053b6445caf9e88ac8741faefb735608cb7d7bcb1811562cc2de`.
- Verified-index file SHA-256: `1ca44a28e0f0a02cac2bcefd5b7cbe4b493595fcf2603f94a515fec491ba1184`.
- Verified-index logical SHA-256: `6bac19463c7940bedec4da6d6997d98180dea9f10637dec89f638d8a6f0f3556`.

### vbpl:184065 — 283/2025/NĐ-CP

- Canonical source: https://vbpl.vn/van-ban/chi-tiet/184065
- Raw artifact: `data/raw/vbpl-gateway-source-verify-20261106/artifacts/6290ee120570a1a3d3f5a304d26bce025f55c2a97f6575caf1b20ba21ec5b033.html`.
- SHA-256: `6290ee120570a1a3d3f5a304d26bce025f55c2a97f6575caf1b20ba21ec5b033` (verified).
- Fetched at: `2026-11-06T04:27:48.040610Z`.

`[18769:18971]` Điều 14; scope `body`; cases RAG-001, RAG-002, RAG-003, RAG-004, RAG-005.

> Điều 14. Sửa đổi, bổ sung, thay thế, bãi bỏ một số quy định của Nghị định số 120/2020/NĐ-CP ngày 07 tháng 10 năm 2020 của Chính phủ quy định về thành lập, tổ chức lại, giải thể đơn vị sự nghiệp công lập

`[18972:19118]` Điều 14 khoản 1; scope `body`; cases RAG-001.

> 1. Bổ sung cụm từ “Đơn vị sự nghiệp công lập tổ chức lại trong trường hợp có ít nhất một trong các điều kiện sau:” sau tiêu đề của khoản 2 Điều 5.

`[19119:19262]` Điều 14 khoản 2; scope `body`; cases RAG-002.

> 2. Bổ sung cụm từ “Đơn vị sự nghiệp công lập giải thể trong trường hợp có ít nhất một trong các điều kiện sau:” sau tiêu đề của khoản 3 Điều 5.

`[19263:19337]` Điều 14 khoản 3; scope `body`; cases RAG-003.

> 3. Bãi bỏ khoản 2 Điều 7; điểm đ khoản 1 Điều 5; khoản 1, khoản 2 Điều 23.

`[19338:19427]` Điều 14 khoản 4; scope `body`; cases RAG-004.

> 4. Bỏ cụm từ “khoản 2” tại điểm c khoản 6 Điều 7, cụm từ “thanh tra” tại khoản 4 Điều 22.

`[19428:19548]` Điều 14 khoản 5; scope `body`; cases RAG-005.

> 5. Thay thế cụm từ “có đủ điều kiện quy định tại khoản 2” thành cụm từ “quy định tại khoản 1” tại điểm a khoản 6 Điều 7.

`[19578:19648]` Điều 15 khoản 1; scope `body`; cases RAG-006, RAG-008.

> 1. Nghị định này có hiệu lực thi hành kể từ ngày 01 tháng 11 năm 2025.

`[19649:20366]` Điều 15 khoản 2; scope `body`; cases RAG-007, RAG-008.

> 2. Bãi bỏ Điều 3 Nghị định số 83/2024/NĐ-CP ngày 10 tháng 7 năm 2024 của Chính phủ sửa đổi, bổ sung một số điều của Nghị định số 123/2016/NĐ-CP ngày 01 tháng 9 năm 2016 của Chính phủ quy định chức năng, nhiệm vụ, quyền hạn và cơ cấu tổ chức của bộ, cơ quan ngang bộ đã được sửa đổi, bổ sung một số điều theo Nghị định số 101/2020/NĐ-CP ngày 28 tháng 8 năm 2020 của Chính phủ, Nghị định số 10/2016/NĐ-CP ngày 01 tháng 02 năm 2016 của Chính phủ quy định về cơ quan thuộc Chính phủ đã được sửa đổi, bổ sung theo Nghị định số 47/2019/NĐ-CP ngày 05 tháng 6 năm 2019 của Chính phủ và Nghị định số 120/2020/NĐ-CP ngày 07 tháng 10 năm 2020 của Chính phủ quy định về thành lập, tổ chức lại, giải thể đơn vị sự nghiệp công lập.

### vbpl:139892 — 53/2019/QH14

- Canonical source: https://vbpl.vn/van-ban/chi-tiet/139892
- Raw artifact: `data/raw/vbpl-gateway-source-verify-20261106/artifacts/99ce5d4d6f224ce2122a6f5d1f1d7d1d9ad2284654b5e43cafa965fb57cd9b83.html`.
- SHA-256: `99ce5d4d6f224ce2122a6f5d1f1d7d1d9ad2284654b5e43cafa965fb57cd9b83` (verified).
- Fetched at: `2026-11-06T06:24:41.239436Z`.

`[547:758]` Điều 2 khoản 1; scope `body`; cases RAG-009, RAG-015.

> 1. Lực lượng dự bị động viên bao gồm quân nhân dự bị và phương tiện kỹ thuật dự bị được đăng ký, quản lý và sắp xếp vào đơn vị dự bị động viên để sẵn sàng bổ sung cho lực lượng thường trực của Quân đội nhân dân.

`[759:1019]` Điều 2 khoản 2; scope `body`; cases RAG-010.

> 2. Quân nhân dự bị bao gồm sĩ quan dự bị, quân nhân chuyên nghiệp dự bị và hạ sĩ quan, binh sĩ dự bị được đăng ký theo quy định của Luật Sĩ quan Quân đội nhân dân Việt Nam, Luật Quân nhân chuyên nghiệp, công nhân và viên chức quốc phòng, Luật Nghĩa vụ quân sự.

`[1020:1455]` Điều 2 khoản 3; scope `body`; cases RAG-011.

> 3. Phương tiện kỹ thuật dự bị là tài sản của cơ quan, tổ chức, công dân Việt Nam, bao gồm phương tiện giao thông cơ giới đường bộ, phương tiện đường thủy, phương tiện đường không dân dụng, phương tiện xây dựng cầu đường, phương tiện xây dựng công trình, phương tiện xếp dỡ hàng hóa, phương tiện thông tin liên lạc, thiết bị vật tư y tế và một số loại phương tiện, thiết bị khác được đăng ký theo yêu cầu biên chế của Quân đội nhân dân.

`[1797:1981]` Điều 2 khoản 5; scope `body`; cases RAG-012.

> 5. Đơn vị chuyên môn dự bị là loại hình đơn vị dự bị động viên được tổ chức, biên chế quân nhân dự bị có chuyên môn, nghiệp vụ và phương tiện, thiết bị phục vụ cho nhiệm vụ chuyên môn.

`[1982:2090]` Điều 2 khoản 6; scope `body`; cases RAG-013.

> 6. Chuyên nghiệp quân sự là nghề nghiệp chuyên môn tương ứng với chức danh trong biên chế Quân đội nhân dân.

`[2091:2282]` Điều 2 khoản 7; scope `body`; cases RAG-014, RAG-015.

> 7. Huy động lực lượng dự bị động viên là việc gọi quân nhân dự bị, điều động phương tiện kỹ thuật dự bị để bàn giao cho lực lượng thường trực của Quân đội nhân dân theo quy định của Luật này.

`[5001:5086]` Điều 6 khoản 1; scope `body`; cases RAG-016.

> 1. Chủ phương tiện kỹ thuật dự bị được bồi thường thiệt hại trong trường hợp sau đây:

`[5087:5153]` Điều 6 khoản 1 điểm a; scope `body`; cases RAG-016.

> a) Phương tiện kỹ thuật dự bị bị hư hỏng, bị mất hoặc bị tiêu hủy;

`[5154:5251]` Điều 6 khoản 1 điểm b; scope `body`; cases RAG-016.

> b) Thiệt hại về thu nhập do việc huy động, điều động phương tiện kỹ thuật dự bị trực tiếp gây ra.

### vbpl:25164 — 39/2009/QH12

- Canonical source: https://vbpl.vn/van-ban/chi-tiet/25164
- Raw artifact: `data/raw/vbpl-gateway-source-verify-20261106/artifacts/29c2ff22b9d7858f457149db8158504b2fd7b951803e97f57ab7f4343e85a4f8.html`.
- SHA-256: `29c2ff22b9d7858f457149db8158504b2fd7b951803e97f57ab7f4343e85a4f8` (verified).
- Fetched at: `2026-11-06T06:40:48.725323Z`.

`[566:653]` Điều 2; scope `body`; cases RAG-017, RAG-023.

> Người cao tuổi được quy định trong Luật này là công dân Việt Nam từ đủ 60 tuổi trở lên.

`[816:883]` Điều 3 khoản 1 điểm b; scope `body`; cases RAG-018.

> b) Quyết định sống chung với con, cháu hoặc sống riêng theo ý muốn;

`[1234:1326]` Điều 3 khoản 1 điểm e; scope `body`; cases RAG-019.

> e) Được miễn các khoản đóng góp cho các hoạt động xã hội, trừ trường hợp tự nguyện đóng góp;

`[3655:3743]` Điều 5 khoản 3; scope `body`; cases RAG-020.

> 3. Gia đình người cao tuổi có trách nhiệm chủ yếu trong việc phụng dưỡng người cao tuổi.

`[3845:3902]` Điều 6; scope `body`; cases RAG-021.

> Ngày 06 tháng 6 hằng năm là Ngày người cao tuổi Việt Nam.

`[13821:13918]` Điều 21 khoản 1; scope `body`; cases RAG-022.

> 1. Người thọ 100 tuổi được Chủ tịch nước Cộng hoà xã hội chủ nghĩa Việt Nam chúc thọ và tặng quà.

`[13919:14029]` Điều 21 khoản 2; scope `body`; cases RAG-022.

> 2. Người thọ 90 tuổi được Chủ tịch Uỷ ban nhân dân tỉnh, thành phố trực thuộc trung ương chúc thọ và tặng quà.

`[7665:7801]` Điều 12 khoản 1 điểm a; scope `body`; cases RAG-023.

> a) Người từ đủ 80 tuổi trở lên được ưu tiên khám trước người bệnh khác trừ bệnh nhân cấp cứu, trẻ em dưới 6 tuổi, người khuyết tật nặng;

`[3744:3807]` Điều 5 khoản 4; scope `body`; cases RAG-024.

> 4. Cá nhân có trách nhiệm kính trọng và giúp đỡ người cao tuổi.

## Handoff limits

The seed does not claim that a retrieved chunk passes citation verification, that a future generator will abstain correctly, or that any benchmark score has improved. Binder validation, review exports and actual runs are separate work. Human review must check wording, claim completeness, target-versus-source hierarchy and negative labels before approving any case. No parser, retrieval configuration, raw artifact, immutable review CSV or older output was modified.
