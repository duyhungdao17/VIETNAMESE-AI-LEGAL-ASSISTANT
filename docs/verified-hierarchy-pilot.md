# Duyệt pilot hierarchy trên tập verify

Luồng dữ liệu: crawl → kiểm tra/làm sạch → chuẩn hóa metadata và cấu trúc →
chunking → kiểm tra → embedding → Qdrant. Pilot này dừng trước embedding.

## Hierarchy hoạt động thế nào

`normalize_document` đọc HTML theo thứ tự, giữ đường dẫn
`document → part → chapter → section → article → clause → point`.
Điều mới xóa khoản/điểm cũ; khoản mới xóa điểm cũ. Dòng tiếp diễn kế thừa
đường dẫn hiện hành. Mỗi chunk mang ID văn bản, hash phiên bản nguồn và offset
Unicode trong văn bản chuẩn hóa, nên Điều 1 của hai thông tư không trùng nhau.

```text
Thông tư A (document_id + source_hash)
├── Điều 1
│   └── Khoản 1
│       ├── Điểm a
│       └── Điểm b
└── Điều 2
    └── Khoản 1  ← đã xóa điểm/khoản của Điều 1
```

Chunker ghép dòng tiếp diễn cùng đường dẫn; chia đơn vị dài thành các phần tối
đa 1.800 **ký tự** với `chunk_part`. Metadata và ngữ cảnh cha nằm trong
`embed_text`; giới hạn này không phải giới hạn token của mô hình embedding.

`citation_verified` chỉ có nghĩa parser nhận diện đường dẫn được hỗ trợ.
Không đồng nghĩa với xác minh pháp lý hoặc người duyệt đã chấp nhận. Bảng,
phụ lục, đoạn trích và phạm vi sửa đổi không rõ được giữ nguyên nội dung ở
`discovery_chunks.jsonl`, không tự gán sang văn bản bị sửa đổi. Phạm vi sửa đổi
chưa có dấu kết thúc đáng tin cậy được giữ là chưa rõ tới cuối văn bản.

## Tạo pilot

Từ thư mục gốc repo, dùng Python của `.venv`:

```powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli build-verified-pilot --dataset-roots data/raw/vbpl-gateway-audit-review-20261105 data/raw/vbpl-gateway-listing-review-20261106 data/raw/vbpl-gateway-source-verify-20261106 --document-ids vbpl:27903 vbpl:167013 vbpl:183982 vbpl:186138 vbpl:187098 vbpl:176185 --output data/processed/verified-hierarchy-pilot-20261113-v2
```

Đầu ra phải là thư mục mới. Lệnh trên cố định sáu ID ngắn được chọn từ danh mục
pilot 200 văn bản cũ; nội dung, metadata và hash đều lấy lại từ tập verify, không
dùng nội dung cũ làm bằng chứng. Nếu bỏ `--document-ids`, bộ chọn tự động dùng
kích thước HTML nguồn tăng dần rồi ID,
chọn bốn thông tư thường (một có điều, hai có khoản, một có điểm), một trường
hợp sửa đổi/trích dẫn thực tế, một trường hợp phụ lục/bảng. Các bảng chỉ ở phần
trình bày đầu văn bản không đủ điều kiện mẫu khó nếu không chứa nội dung pháp lý.
Manifest đóng băng các ID, phiên bản parser, hash code, kích thước chunk và splits.

Index chỉ tham chiếu raw; chọn snapshot mới nhất theo timestamp JSON, giữ lịch sử.
Snapshot cùng thời điểm có nội dung xung đột hoặc timestamp không xác định được
đưa vào quarantine. Không âm thầm quay về snapshot cũ khi bản mới hỏng.

## Người duyệt cần làm gì

1. Mở `review.html`; đọc toàn văn nguồn và đối chiếu đường dẫn dự đoán.
   `sources/NN.txt` là bản chuẩn hóa; URL nguồn và artifact lineage nằm trong
   manifest/index để đối chiếu dữ liệu gốc khi cần.
2. Trong `review.csv`, giữ nguyên ID/hash/offset/nhãn dự đoán. Điền `accept`
   cho chunk trích dẫn đúng hoặc `discovery` cho nội dung cần giữ ngoài trích dẫn;
   điền tên `reviewer`, thêm `notes`. Mọi dòng ban đầu là `pending`.
3. Nếu nhãn dự đoán sai hoặc chunk cần thay đổi, ghi `reject` và mô tả lỗi.
   Sửa parser rồi tạo pilot mới; không sửa nhãn CSV để hợp thức hóa đầu ra cũ.
4. `gold-draft.jsonl` gồm 18 câu hỏi/bằng chứng **chưa duyệt**, không phải gold.
   Đọc nguồn độc lập, sửa câu hỏi và span/nhãn sai, rồi mới đánh dấu
   `human_reviewed=true`; giữ `source_hash`. Bốn văn bản dev và hai văn bản test
   không dùng chéo; nếu dùng lỗi test để sửa hệ thống thì lần đó trở thành dev.

Trang HTML tĩnh không tự lưu quyết định. Chưa có điểm accuracy/F1/truy hồi nếu
không có nhãn người duyệt; `null` trong report nghĩa là chưa đo, không phải 0.

## Đánh giá và chạy toàn bộ sau duyệt

```powershell
.\.venv\Scripts\python.exe -m legal_assistant.cli evaluate-chunking --pilot-dir data/processed/verified-hierarchy-pilot-20261113-v2 --gold-file <gold-da-duyet.jsonl> --split test --top-k 20 --context-token-budget 2000 --require-human-reviewed --report-out <bao-cao-moi.json>
.\.venv\Scripts\python.exe -m legal_assistant.cli build-verified-corpus --approved-pilot data/processed/verified-hierarchy-pilot-20261113-v2 --review-csv data/processed/verified-hierarchy-pilot-20261113-v2/review.csv --output <thu-muc-corpus-moi>
```

Lệnh full từ chối review thiếu, pending/reject, thay đổi đường dẫn/config/code/
manifest/log, hoặc dữ liệu chuẩn hóa không giữ đủ văn bản. Kiểm tra hash artifact
khi xử lý từng văn bản. Kết quả được ghi nguyên tử theo văn bản; checkpoint khóa
cấu hình và kiểm tra hash khi resume. Chạy lại cùng lệnh để tiếp tục.

Corpus giữ cả văn bản hết hiệu lực. Văn bản lỗi vào quarantine với lý do;
chunk chưa rõ vẫn ở trạng thái không được trích dẫn. Tổng completed + quarantined
phải bằng tổng input. Đầu ra full là từng JSON theo văn bản kèm
`corpus-manifest.jsonl` và `report.json`; chưa tạo index Qdrant.

## Đọc các thang đo

- Integrity/coverage: giữ nguyên thứ tự token nhìn thấy từ HTML; span khớp nguồn,
  không trùng/chồng lấn; báo riêng tiêu đề chương/phần/mục không xuất thành chunk.
- Hierarchy accuracy và boundary precision/recall/F1: cần nhãn độc lập; pilot
  chưa được duyệt không có điểm cho các chỉ số này.
- Discovery ratio và phân bố kích thước: giúp thấy parser thận trọng ở đâu;
  tỷ lệ citation cao không tự chứng minh citation đúng.
- BM25 so sánh fixed-size/article/hierarchy trên cùng câu hỏi; Recall@5/10/20,
  Hit Rate, MRR, nDCG và exact-citation được báo riêng. Recall evidence hiện dùng
  ngưỡng phủ 80% span, không phải yêu cầu phủ tuyệt đối.
- Precision/recall/IoU theo **vị trí token nguồn**, ngân sách chung 2.000 token
  từ Unicode regex `\w+`, tính cả metadata trong ngân sách. Đây không phải
  tokenizer embedding. Báo p50/p95 thời gian tìm BM25, không phải latency Qdrant.

Tham khảo: [Chroma — Evaluating Chunking](https://www.trychroma.com/research/evaluating-chunking)
và [VLSP 2025 — Hierarchical Chunking](https://aclanthology.org/2025.vlsp-1.18/).
