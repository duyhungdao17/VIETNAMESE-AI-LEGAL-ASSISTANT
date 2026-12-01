# Kết quả đo trước/sau tăng cường chunking trên 6 văn bản pilot

Đã triển khai và chạy so sánh: `hierarchy-v5` (artifact cũ) → `hierarchy-v6` (DOM, phạm vi trích dẫn và bảng). Không chạy toàn bộ dataset, không đổi Qdrant, không ghi đè CSV người duyệt.

## Đọc kết quả trước

**Trên đúng sáu văn bản đã dùng để phát hiện lỗi, phiên bản mới khôi phục đủ các ranh giới và quan hệ được gán nhãn trong bộ tham chiếu. Truy hồi BM25 cải thiện nhưng chưa đạt đủ bằng chứng cho mọi câu hỏi.**

| Thang đo | Trước | Sau |
|---|---:|---:|
| Precision ranh giới ngoài | 38/38 = 100% | 45/45 = 100% |
| Recall ranh giới ngoài | 38/45 = 84,44% | 45/45 = 100% |
| F1 ranh giới ngoài | 91,57% | 100% |
| Recall ranh giới bên trong phần được trích | 0/8 | 8/8 |
| Đường dẫn nguồn đúng, tính theo block pháp lý | 39/184 = 21,20% | 184/184 = 100% |
| Phân biệt đúng phạm vi phần trích | 0/11 | 11/11 |
| Đường dẫn cục bộ đúng trong phần trích | 0/11 | 11/11 |
| Đối tượng bảng có đúng span, kiểu và cha | 0/11 | 11/11 |
| Cặp năm–hệ số được biểu diễn đúng | 0/50 | 50/50 |
| Giữ ký tự nội dung pháp lý | 100% | 100% |
| Recall@5 BM25 | 13/18 = 72,22% | 17/18 = 94,44% |
| MRR, giới hạn top-20 | 0,6944 | 0,8796 |
| nDCG@10 | 0,7017 | 0,9517 |
| Token-position recall, ngân sách 2.000 word-token | 72,22% | 98,66% |
| Token-position precision, cùng ngân sách | 3,63% | 6,02% |

Điểm 100% là kết quả trên **bộ tham chiếu development này**, chưa phải bằng chứng đúng trên toàn corpus. Bộ tham chiếu và 18 câu hỏi do agent đối chiếu nguồn, `human_reviewed=false`, không phải gold người dùng đã xác nhận. Một agent tạo nhãn từ nguồn độc lập với code/prediction tăng cường; việc này giảm tự chấm theo đầu ra nhưng không thay thế chuyên gia hoặc một tập test chưa từng xem.

Độ đúng đường dẫn tính cả các ô bảng: 120/184 block pháp lý thuộc nội dung bảng ở văn bản 6, nên không đọc 21,20% như tỷ lệ văn bản đúng. Baseline chưa tạo đối tượng bảng/cặp dữ liệu để đo nên số dự đoán là 0; nội dung bảng vẫn có trong chuỗi text. TEDS và độ đúng toàn bộ cell-grid chưa được triển khai; điểm fact F1 không mang tên TEDS.

## Những gì đã thay đổi

- Giữ tín hiệu DOM `prov-article`/`prov-clause`/`prov-item` khi tín hiệu phù hợp nhãn chữ và phạm vi nguồn. Giữ nguyên chuỗi chuẩn hóa cùng offset để so sánh công bằng.
- Tách đường dẫn nguồn ngoài với đường dẫn cục bộ của phần được trích. Đóng phần trích cân bằng rồi khôi phục cha ngoài; ngữ cảnh điều được ghi rõ trong câu mở được mang vào đường dẫn trích khi không mơ hồ.
- `target_ref` vẫn là `UNRESOLVED`: không tự coi văn bản đích đã được xác minh hoặc tự tạo văn bản hợp nhất.
- Giữ table/cell/row/column/rowspan/colspan và cặp nhãn–giá trị. Bảng/formula được gắn vào cha chứa nó, sau bảng khôi phục cha để nhận các khoản tiếp theo.
- Chia bảng theo hàng/ô, giữ giá trị nguyên tử và thêm tiêu đề/cặp nguồn vào `embed_text`. Ô quá dài được giữ nguyên kèm cảnh báo, có thể vượt giới hạn ký tự thay vì cắt đôi số liệu.
- Footer, blockquote hoặc phụ lục chưa đủ căn cứ không được nâng thành citation chỉ nhờ class HTML. Caption bảng được giữ trong source span; có regression test cho các trường hợp này.

## Từng văn bản và hai ca khó

| Văn bản | Block đúng đường dẫn nguồn trước → sau | Số chunk trước → sau |
|---|---:|---:|
| 1 — `vbpl:27903` | 4/4 → 4/4 | 5 → 6 |
| 2 — `vbpl:167013` | 5/5 → 5/5 | 7 → 7 |
| 3 — `vbpl:183982` | 8/8 → 8/8 | 8 → 9 |
| 4 — `vbpl:186138` | 8/8 → 8/8 | 10 → 11 |
| 5 — `vbpl:187098` | 1/21 → 21/21 | 4 → 19 |
| 6 — `vbpl:176185` | 13/138 → 138/138 | 19 → 23 |
| Tổng chunk | | 53 → 75 |

### Văn bản 5

Baseline nhận một ranh giới ngoài, bỏ sót bảy ranh giới ngoài khác và không nhận được tám ranh giới trong phần trích. Phiên bản mới phân biệt được Điều 1 có năm khoản ngoài, các cấu trúc khoản 12/Điều 2a/Điều 8 được trích, rồi quay lại Điều 2 và Điều 3 của chính thông tư. Khoản 1 được trích trong phần sửa Điều 7 giữ ngữ cảnh Điều 7 từ câu mở rõ ràng; không biến nó thành khoản 1 của một điều ngoài mới.

Nguồn citation là vị trí chứa nội dung trong thông tư đang đọc. Đường dẫn đến cấu trúc được nhắc trong văn bản khác là metadata riêng, còn đích chưa được xác minh. Ví dụ xem phần được trích dưới Điều 1 khoản 1 và Điều 1 khoản 4 ở trang duyệt mới.

### Văn bản 6

Phiên bản mới giữ hai công thức và hai bảng số liệu với cha tương ứng Điều 2 khoản 1 và Điều 3 khoản 1. Cả 50 cặp năm–hệ số khớp nguyên văn tham chiếu, gồm nhãn `Trước 1995` và dấu phẩy thập phân. Các khoản 2 sau bảng không còn mồ côi.

Ngoài bốn bảng nội dung này, bộ tham chiếu có bảy bảng trình bày tiêu đề/phần ký trong các mẫu khác. Chúng được nhận là layout, không tự có cha pháp lý hoặc quyền trích dẫn.

## Điều chưa đạt và cách đọc số truy hồi

Truy hồi dùng cùng 18 câu hỏi, BM25, top-k và ngân sách; chỉ index chunk có đường dẫn nguồn được parser hỗ trợ của mỗi phiên bản. Do vậy kết quả phản ánh thay đổi cả segmentation và khả năng đưa đúng nội dung vào tập chunk đủ điều kiện, không chỉ việc thay kích thước.

Câu `pilot6-source-5-1` vẫn chưa thu đủ 80% evidence ở top-5, top-10 hoặc top-20. Evidence của câu này bao gồm một phần trích nhiều block, trong khi các điểm số BM25 và ngân sách ngữ cảnh chưa đảm bảo gom đủ cả đoạn. Không chỉnh câu hỏi hoặc thu hẹp gold để làm điểm đẹp hơn. Parent–child retrieval hoặc tập hợp lại cùng phạm vi là hướng thử tiếp, chưa được áp dụng trong kết quả này.

nDCG dùng ngưỡng relevance khác với Recall: một chunk được tính relevant khi phủ ít nhất 50% span, còn Recall cần hợp các chunk phủ ít nhất 80%. Vì vậy nDCG cao không chứng minh đã tìm đủ evidence. Token recall 98,66% và evidence Recall@5 94,44% cũng đo hai đơn vị khác nhau.

Token precision còn thấp, dù tăng lên khoảng 6,02%. Chunk/ngữ cảnh còn chứa nhiều nội dung ngoài evidence ngắn. Không gọi kết quả này là chất lượng RAG hoàn chỉnh hoặc suy ra câu trả lời pháp lý đã đúng. Không có generator, reranker hay embedding trong lần đo.

Latency tìm kiếm từng query được ghi với ba lượt lặp; không dùng số mili giây của corpus rất nhỏ làm SLO. Thời gian end-to-end của parser baseline cũ không suy ra được từ output, nên được để `null`, không đem thời gian lưu cũ so với thời gian chạy mới.

## Bộ tham chiếu và phương pháp đo

- Cùng thứ tự sáu ID của pilot cũ, cùng raw source hash và cùng `source_text`/offset. Giới hạn nội dung giữ 1.800 ký tự.
- 316 block, 11 bảng, 144 ô DOM nguồn, 50 cặp năm–hệ số, 18 câu hỏi. Chỉ các mối quan hệ có định nghĩa đo được mới được báo điểm; chưa chấm TEDS hay toàn bộ grid spans.
- Các nhãn cũ của `Hung`: 46 accept, 7 reject, nghĩa là chấp nhận nội dung. Không lấy chúng làm gold hierarchy và không tự gán nhãn mới. Chưa có human acceptance sau tăng cường; CSV mới để `pending`.
- Sáu mẫu đã được dùng để phát hiện và sửa lỗi nên chỉ là development/regression. Không giữ tên held-out test cho hai mẫu khó trong báo cáo này.
- Mỗi kết quả có numerators/denominators, per-document/per-stratum, thời điểm chạy, phiên bản/code hash, Python/dependency versions và dependency lock hash. Không thay người duyệt bằng LLM judge.

Thang đo được tìm và lựa chọn từ các nguồn sơ cấp: [Chroma về token precision/recall/IoU](https://www.trychroma.com/research/evaluating-chunking), [LegalBench-RAG về source spans](https://arxiv.org/abs/2408.10343), [StrucChunk về đánh giá cấu trúc và truy hồi](https://arxiv.org/abs/2610.26313), [PubTabNet/TEDS về bảng](https://www.ecva.net/papers/eccv_2020/papers_ECCV/html/3802_ECCV_2020_paper.php), và [hierarchical chunking tại VLSP 2025](https://aclanthology.org/2025.vlsp-1.18/). Các định nghĩa exact hierarchy, quoted hierarchy và fact F1 là lựa chọn vận hành được công bố của dự án, không mạo nhận là chuẩn chung của mọi benchmark.

## Mở artifact để xem xét

- [Báo cáo đầy đủ do lệnh chạy sinh ra](../../data/processed/chunking-pilot6-comparison-v2/report.md).
- [Kết quả máy đọc được, số đếm và từng câu hỏi](../../data/processed/chunking-pilot6-comparison-v2/report.json).
- [Trang duyệt mới: cây nguồn, cấu trúc được trích, bảng và embed_text](../../data/processed/chunking-pilot6-comparison-v2/enhanced-pilot/review.html).
- [CSV duyệt mới, chưa gán nhãn](../../data/processed/chunking-pilot6-comparison-v2/enhanced-pilot/review.csv).
- [Manifest SHA-256 của artifact đầu ra](../../data/processed/chunking-pilot6-comparison-v2/run-manifest.json).
- [Tham chiếu nguồn v2](../../data/eval/chunking-pilot6-reference-v2.json) và [ghi chú người/agent tạo nhãn](chunking-pilot6-reference-notes.md).
- [Tài liệu thiết kế và phân tích human review ban đầu](legal-chunking-human-review-20261116.md).

Hash baseline manifest: `4d6ac44822628b9c9016f8751e944091c804a07257923c9a64393abe4163905b`.

Hash tham chiếu v2: `c87e55c4b1c0e3cbc0f41967ed604da95c84ce5cb9e8931f2e82d0d7146656fa`.

Hash CSV gốc: `2e233c44afa7ee2889e5e1e5ab48fbb0c6328b24d31c1ecc4f78196f2e13198e`. Giữ nguyên bản CP1252 mất dấu để truy vết, không ghi đè bằng một bản tự đoán lại ghi chú.

## Tái lập

Từ thư mục gốc, chọn một thư mục đầu ra mới:

```powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli compare-chunking --baseline-pilot data/processed/verified-hierarchy-pilot-20261113-v2 --reference data/eval/chunking-pilot6-reference-v2.json --output data/processed/chunking-pilot6-comparison-replay-v1
```

Lệnh kiểm tra hash baseline và binding của tham chiếu, đo và ghi `baseline-structure.json` trước khi áp dụng pipeline mới, rồi xử lý lại đúng các raw artifact đã chọn. Lệnh từ chối ghi đè thư mục đã có. Kết quả số học phải tái lập; thời gian chạy có thể khác theo máy/tải.

Chưa chạy full corpus và chưa tạo index Qdrant. Các giới hạn còn lại gồm HTML class sai, quote hỏng/không rõ, tham chiếu đích chưa xác minh và bảng phức tạp ngoài mẫu. Cần bạn duyệt lại kết quả cùng một tập test độc lập trước khi cân nhắc áp dụng rộng.
