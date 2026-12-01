# Pilot 10 văn bản mới: A/B chunking, 18/11/2026

Bản tăng cường có cải thiện trên văn bản chưa dùng trong các pilot trước, nhưng
chưa đủ điều kiện áp dụng toàn dataset. Tính đủ kiểm tra nguồn, giữ văn bản,
offset, coverage và tính ổn định, A đạt **2/10**, B đạt **3/10**. Tất cả 10 văn
bản đều được thử; không thay văn bản lỗi bằng văn bản dễ hơn.

Trong code, `enhanced` đã là mặc định của normalization và các đường build
corpus; `legacy` chỉ phục vụ đối chứng offline. Điều này không có nghĩa toàn
dataset hoặc chatbot production đã được chuyển đổi. Repository hiện chưa có
runtime chatbot/Qdrant để triển khai. Xem [hợp đồng mặc định](chunking-default-contract.md).

## Hai CSV đã được human review

[Báo cáo kiểm tra CSV](chunking-human-review-comparison-20261118.md) và
[audit JSON](../../data/processed/human-review-comparison-20261118.json)
xác nhận cả hai CSV khớp các chunk, hash nguồn, offset, đường dẫn và cấu hình
đã khóa. Reviewer Hung đã điền toàn bộ 128 dòng.

| Nhãn | Cũ | Tăng cường |
|---|---:|---:|
| Accept | 35 | 59 |
| Reject | 7 | 0 |
| Discovery | 11 | 16 |
| Tổng | 53 | 75 |

Toàn bộ 6.426 ký tự nguồn từng được chấp nhận vẫn được chấp nhận. Trong 5.580
ký tự từng bị từ chối, bản mới có 4.645 ký tự được chấp nhận, 916 ký tự vẫn ở
discovery và 19 ký tự xuống dòng không còn nằm trong chunk. Không so cặp các
dòng CSV vì ranh giới/số chunk khác nhau. Accept là đánh giá nội dung của người
duyệt, chưa phải gold xác minh điều/khoản/điểm. Bảy ghi chú CSV cũ bị hỏng mã
tiếng Việt từ trước; giữ nguyên bytes và hash, không đoán lại nội dung.

## Thiết kế bộ mới và chống dùng lại dữ liệu

[Selection đã khóa](../../data/eval/chunking-pilot10-selection-20261118.json)
được tạo từ metadata/HTML gốc trước khi xem đầu ra parser. Thứ tự ứng viên dùng
SHA-256 với seed `legal-unseen-pilot10-20261118-v1`; giới hạn HTML 20–220 KB.
Chọn 3 luật thường, nghị định và thông tư mỗi loại gồm thường/sửa đổi/bảng số,
và 1 quyết định. Tiêu chí nhận dạng nhóm chỉ là heuristic từ nguồn, không phải
nhãn chất lượng parser. Kế hoạch quota được đơn giản hóa trước lần parse đầu,
từ yêu cầu cả ba dạng cho mỗi loại văn bản; chưa có điểm A/B nào khi thay đổi.

Loại 252 ID từ các pilot trước, đồng thời loại trùng số văn bản và toàn văn
chuẩn hóa khoảng trắng/chữ hoa. Không khẳng định đã loại mọi văn bản gần trùng
về ngữ nghĩa. Đã kiểm tra độc lập không có giao ID/số/toàn văn trong bộ chọn.
Pilot sáu văn bản cũ được coi là development dù manifest lịch sử từng ghi test.

A dùng legacy tương thích bản cũ; replay khớp nguyên sáu tài liệu và 53 chunk
cũ. B dùng enhanced, giữ nguyên quy tắc từ trước khi quan sát bộ mới. Cùng
nguồn, cùng `max_chars=1800`, cùng chunker/validator. Không dùng nhãn bộ mới để
sửa parser, chunker hay ngưỡng rồi chấm lại như dữ liệu chưa từng thấy.

## Kết quả đủ 10 văn bản

`Offset` nghĩa là validator chặn chunk có biên nằm ngoài đơn vị nguồn.
`Retention` nghĩa là phép kiểm tra giữ nguyên token nguồn không khớp.
`Đạt` chỉ là đạt các kiểm tra kỹ thuật, chưa xác nhận đúng pháp lý.

| ID VBPL | Văn bản | A | B |
|---|---|---|---|
| 17745 | 05/2005/TT-BTNMT | Offset | Offset |
| 13142 | 159/2007/NĐ-CP | Retention | Retention |
| 22927 | 99/2001/QĐ-TTg | Retention | Retention |
| 157162 | 27/2022/TT-BCT | Offset | Offset |
| 121486 | 05/2017/TT-BTP | Offset | Offset |
| 184065 | 283/2025/NĐ-CP | Đạt | Đạt |
| 139892 | 53/2019/QH14, lực lượng dự bị động viên | Offset | Đạt |
| 25164 | 39/2009/QH12, người cao tuổi | Đạt | Đạt |
| 19414 | 16/2003/QH11, xây dựng | Retention | Retention |
| 25898 | 134/2007/NĐ-CP, đơn vị đo lường | Retention | Retention |

Chỉ tính chunk/offset, A có 6/10 và B có 7/10 qua kiểm tra. Khi thêm retention,
chỉ còn 2/10 và 3/10; chỉ hai văn bản đủ điều kiện so cặp toàn bộ kiểm tra.
Không dùng tổng chunk trên các tập thành công khác nhau để tuyên bố B tốt hơn.

Ở 17745, cả hai nhánh tạo chunk `14507:16307`, bắt đầu bằng newline trong khi
đơn vị đầu bắt đầu tại `14508`. Đây là lỗi tương tác giữa split và biên unit,
không tự nới validator để coi là đạt. Các lỗi offset khác vẫn được giữ nguyên
trong diagnostics, chưa sửa trên bộ thử này.

Ở bốn ca retention, kiểm tra độc lập xác nhận chênh lệch duy nhất là token
`html` thêm từ DOCTYPE; chưa thấy mất nội dung pháp luật trong bốn so sánh đó.
Số token visible/normalized lần lượt: 18.461/18.462, 2.100/2.101,
22.433/22.434, 3.901/3.902. Vẫn cách ly vì không đạt hợp đồng toàn vẹn hiện tại;
không đánh tráo lỗi giữ văn bản với lỗi mất điều/khoản.

## Đối chiếu các đoạn từ nguồn, độc lập với dự đoán

Một agent riêng chọn và gán nhãn 30 đoạn, ba đoạn mỗi văn bản, chỉ đọc raw
HTML; không import parser hoặc đọc đầu ra A/B. Đã replay hash, DOM locator,
đoạn nguyên văn và tính duy nhất của cả 30 đoạn. Có 24 đoạn hỗ trợ nhãn phân
cấp, một đoạn chỉ hỗ trợ ô bảng, năm đoạn chưa đủ căn cứ ánh xạ vào schema
Điều/khoản/điểm. Năm đoạn đó liên quan cấu trúc phần La Mã/số thập phân và quy
chế kèm quyết định có số Điều bắt đầu lại; không tự tạo cha pháp lý.

| Kiểm tra mẫu | A | B |
|---|---:|---:|
| Đoạn căn được vào normalized source | 30/30 | 30/30 |
| Khớp toàn bộ trường được gán nhãn, gồm ca lỗi kỹ thuật | 16/25 | 21/25 |
| Không chấm do nguồn chưa hỗ trợ ánh xạ rõ | 5 | 5 |

Đây là **sampled field matches**, do agent kiểm tra nguồn và chưa human review;
không phải accuracy toàn văn, citation accuracy, hay bằng chứng đạt production.
Đặc biệt, việc chấm dùng cả normalized units trong diagnostics của văn bản đã
bị cách ly. Không biến các điểm này thành tỷ lệ thành công của output dùng cho
retrieval. Các đoạn cùng văn bản phụ thuộc nhau; không tuyên bố ý nghĩa thống kê.

Các lỗi B được nguồn đối chiếu xác nhận:

- 121486: hai mẫu phần sửa đổi/trích dẫn vẫn chưa có host và local path đúng;
  ví dụ Điều `4b` còn chưa được xử lý như nguồn mong đợi.
- 184065: host Điều 1/khoản 1 đúng và quote scope được nhận diện, nhưng thiếu
  `article=2` trong `quoted_path` của điểm a, khoản 1 được trích.
- 25898: ô dòng bảng được giữ đúng, nhưng mất cha Điều 8/khoản 2 dù nguồn có
  câu dẫn tới Bảng 5. Không được lấy việc giữ đúng ô để kết luận đúng citation.

Tham khảo [nhãn nguồn](../../data/eval/chunking-pilot10-source-samples-20261118.json),
[ghi chú audit](chunking-pilot10-source-audit.md) và
[điểm mẫu final](../../data/processed/chunking-pilot10-source-score-20261118-v3.json).
Không có retrieval gold, embedding, reranker hoặc bộ câu hỏi độc lập cho pilot
này; Recall/MRR/nDCG và độ trễ Qdrant chưa đo. Thời gian parse/chunk mỗi nhánh
có trong JSON nhưng chỉ là quan sát một lần trên máy local, A chạy trước,
có tác vụ kiểm thử khác cùng máy; không coi là benchmark hiệu năng.

## File bàn giao và cách duyệt

[Báo cáo JSON final](../../data/processed/chunking-pilot10-ab-20261118-v3/holdout-report.json)
ghi đủ 10 lần thử, trạng thái/lỗi từng nhánh, chỉ số kiểm tra và link diagnostics.
[Frozen config](../../data/processed/chunking-pilot10-ab-20261118-v3/frozen-config.json)
giữ selection, parser hash, mã runner/selector, Python, lock hash và phiên bản
dependency. [Seal](../../data/processed/chunking-pilot10-ab-20261118-v3/seal-manifest.json)
khóa các file đầu ra trước human review.

- B: [HTML](../../data/processed/chunking-pilot10-ab-20261118-v3/enhanced/review.html),
  [CSV](../../data/processed/chunking-pilot10-ab-20261118-v3/enhanced/review.csv).
  Chỉ chứa ba văn bản qua đủ kiểm tra: 184065, 139892, 25164.
- A: [HTML](../../data/processed/chunking-pilot10-ab-20261118-v3/legacy/review.html),
  [CSV](../../data/processed/chunking-pilot10-ab-20261118-v3/legacy/review.csv).
  Chỉ chứa hai văn bản qua đủ kiểm tra: 184065, 25164.
- Bảy văn bản B còn lại nằm trong `diagnostics/enhanced/` của thư mục final:
  `01.json`, `02.json`, `03.json`, `04.json`, `05.json`, `09.json`, `10.json`.
  Chúng giữ document/units/chunks và lỗi để điều tra; **không đủ điều kiện
  citation hoặc đưa vào corpus chỉ nhờ người duyệt accept**.

Trong CSV chỉ sửa `decision`, `reviewer`, `notes`; giữ nguyên cột định danh/hash/
offset/path. Dùng accept cho nội dung đạt, reject cho nội dung sai, discovery
cho phần chưa xác minh. Khi thấy lỗi phân cấp, ghi ví dụ
`expected_article=2; expected_clause=1; expected_point=a; issue=missing_local_article`
trong notes và đối chiếu nguồn. Nhãn accept hiện vẫn là đánh giá nội dung.
Lưu UTF-8 để tránh hỏng tiếng Việt. Hash CSV ban đầu nằm trong outer seal;
manifest pilot không khóa file CSV cần điền, nên việc điền nhãn không làm audit
pilot thất bại. Toàn bộ nhãn bộ mới hiện còn pending.

Giữ lại lịch sử thực nghiệm: thư mục không hậu tố chứa lần đầu bị chặn ở
17745; `-v2` ghi đủ ca nhưng từng gọi thành công theo kiểm tra chunk trước khi
chặn retention ở cấp từng tài liệu. `-v3` là bản báo cáo/CSV cuối. Chỉ sửa bộ
điều phối ghi lỗi/cách ly giữa các lần; source selection, parser fingerprint,
quy tắc chunking và max_chars không đổi. Không lấy v2 làm corpus được duyệt.

## Tái lập và hướng tiếp theo

```powershell
.venv/Scripts/legal-assistant select-chunking-holdout --verified-index data/processed/verified-hierarchy-pilot-20261113-v2/verified-index.json --prior-pilots (Get-ChildItem data/processed/*/documents.jsonl | Select-Object -ExpandProperty FullName) --output data/eval/new-selection.json
.venv/Scripts/legal-assistant run-chunking-ab --verified-index data/processed/verified-hierarchy-pilot-20261113-v2/verified-index.json --selection data/eval/chunking-pilot10-selection-20261118.json --output data/processed/new-ab-run
.venv/Scripts/python -m pytest
```

Lệnh chọn lại trên là công cụ chung: muốn tái lập đúng selection lịch sử phải
dùng chính danh sách file trong `prior_pilot_sha256`, chưa thêm pilot khác vào
pool loại trừ. Lệnh chạy từ selection đã khóa từ chối overwrite hoặc parser/
index/source hash khác. Hàm `score_source_samples(run_path, reference_path)`
trong `corpus.source_samples` tái lập điểm mẫu từ snapshot trước human review.

Bước phát triển tiếp theo nên sửa token DOCTYPE, split tại dấu phân cách unit,
nhãn Điều có hậu tố, ngữ cảnh Điều trích và cha bảng/annex. Thêm regression bằng
các lỗi này, sau đó coi pilot 10 hiện tại là development và chọn một bộ chưa
quan sát khác để xác nhận phiên bản sửa. Chưa chạy full dataset, embedding hay
Qdrant; giữ gate toàn vẹn và human review trước khi mở rộng.

Kiểm thử code cuối: **217 passed**. Graphify AST đã được cập nhật. Các kiểm tra
code đi qua không có nghĩa dữ liệu pilot đã đạt chất lượng pháp lý.
