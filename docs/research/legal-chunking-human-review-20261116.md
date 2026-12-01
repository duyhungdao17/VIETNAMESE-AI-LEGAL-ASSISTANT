# Đánh giá human review và hướng tăng cường legal chunking

Ngày đánh giá: 16/11/2026. Trạng thái: tài liệu nghiên cứu và thiết kế, **chưa triển khai thuật toán mới**.

Tài liệu phục vụ xây dựng trợ lý nghiên cứu pháp luật, không xác nhận hiệu lực văn bản hoặc đưa ra tư vấn pháp luật. Phân tích ví dụ dựa trên snapshot nguồn đã lưu, không phải lần xác minh nguồn trực tuyến mới.

## 1. Kết luận để ra quyết định

**Nên giữ hierarchy chunking, nhưng bổ sung parser hiểu DOM, phạm vi sửa đổi và bảng.** Hai văn bản khó cho thấy bộ nhận diện hiện tại chưa biểu diễn được cấu trúc đầu vào đầy đủ. Chưa có bằng chứng cần thay toàn bộ bằng semantic chunking hay LLM.

- Văn bản 5: phạm vi sửa đổi không được đóng lại; cấu trúc của thông tư đang đọc bị lẫn với cấu trúc được trích từ văn bản khác. Quy tắc thận trọng hiện tại giữ phần còn lại ở discovery, làm giảm mạnh khả năng chia đúng.
- Văn bản 6: các ô bảng bị trải phẳng; đường dẫn cha bị xóa khi vào bảng và không được khôi phục sau bảng. Các khoản tiếp theo thành khoản mồ côi.
- Phương án ưu tiên: giữ thông tin DOM → nhận diện loại block → gán cha bằng ngăn xếp phạm vi → xử lý bảng riêng → tạo chunk → kiểm tra.
- Chưa thay đổi parser, schema, metadata, nhãn CSV, embedding, Qdrant hoặc dữ liệu pilot. Các thuật toán, thang đo và bước thử nghiệm bên dưới là **đề xuất**, không phải tính năng đã có.

## 2. Đầu vào và cách hiểu human review

### 2.1 Bằng chứng có thể truy ngược

Pilot: [verified-hierarchy-pilot-20261113-v2](../../data/processed/verified-hierarchy-pilot-20261113-v2/). Các nguồn kiểm tra:

- [Manifest](../../data/processed/verified-hierarchy-pilot-20261113-v2/pilot_manifest.json): thứ tự sáu văn bản, phiên bản parser, cấu hình và hash đầu ra.
- [Báo cáo tự động](../../data/processed/verified-hierarchy-pilot-20261113-v2/report.json): số chunk, cảnh báo và kiểm tra bảo toàn văn bản.
- [CSV người duyệt](../../data/processed/verified-hierarchy-pilot-20261113-v2/review.csv): nhãn của `Hung`, 53 dòng.
- [Trang duyệt](../../data/processed/verified-hierarchy-pilot-20261113-v2/review.html), [toàn văn số 5](../../data/processed/verified-hierarchy-pilot-20261113-v2/sources/05.txt), [toàn văn số 6](../../data/processed/verified-hierarchy-pilot-20261113-v2/sources/06.txt).

| Thành phần | Định danh tại thời điểm đánh giá |
|---|---|
| Parser | `hierarchy-v5` |
| Giới hạn nội dung | 1.800 ký tự, không phải token mô hình |
| CSV SHA-256 | `2e233c44afa7ee2889e5e1e5ab48fbb0c6328b24d31c1ecc4f78196f2e13198e` |
| Manifest SHA-256 | `4d6ac44822628b9c9016f8751e944091c804a07257923c9a64393abe4163905b` |
| Index tham chiếu SHA-256 trong manifest | `6bac19463c7940bedec4da6d6997d98180dea9f10637dec89f638d8a6f0f3556` |
| Parser/code fingerprint trong manifest | `89b9144b19450610821351cea5f29ceb914446f4ff30b50072e743be976059ae` |

Các hash trên cố định **bản được đánh giá**, không phải tuyên bố nội dung pháp lý đã được xác minh. Raw HTML được truy ngược bằng artifact reference trong `verified-index.json`; không sửa raw để khớp với kết luận.

### 2.2 Ý nghĩa và chất lượng của nhãn

Người duyệt đã xác nhận: `accept` nghĩa là **chấp nhận nội dung/cách chia chunk**, chưa đồng nghĩa xác minh mọi điều/khoản/điểm. Vì vậy không dùng nhãn này trực tiếp làm gold cho citation accuracy.

CSV hiện không đọc được bằng UTF-8; giải mã CP1252 cho phép đọc các nhãn ASCII và một phần ghi chú. Đây là lựa chọn đọc tạm cho phân tích, không phải chứng minh encoding gốc. Cả bảy ghi chú không rỗng đều có dấu `?`, một số ký tự đã bị thay thế. Không tự đoán lại nguyên văn; giữ nguyên bytes và hash của file.

Đã đối chiếu các trường ID, hash, offset và điều/khoản/điểm trong CSV với chunk gốc: không có khác biệt ở các trường này. Tuy nhiên, việc ghi chú mất dấu và chưa có ranh giới/nhãn chuẩn độc lập giới hạn mức độ chấm điểm.

## 3. Trước và sau human review

### 3.1 Baseline trước khi đọc nhãn

Baseline tạo **53 chunk**: 36 chunk có đường dẫn parser hỗ trợ và 17 chunk discovery. Cả sáu văn bản đạt kiểm tra giữ thứ tự token văn bản nhìn thấy theo định nghĩa hiện tại; kiểm tra span cũng đã chạy trong pilot. Có 215 cảnh báo parser, phần lớn liên quan bảng và phần ký.

Điều này chứng minh một số bất biến kỹ thuật, **không chứng minh phân cấp đúng hoặc bảng giữ đúng quan hệ dữ liệu**. Ví dụ, nối đầy đủ các năm rồi nối đầy đủ các hệ số vẫn có thể giữ đủ chữ nhưng làm mất cặp năm–hệ số.

### 3.2 Kết quả người duyệt

| STT | ID văn bản | Nhóm pilot | Accept | Reject | Chấp nhận nội dung |
|---:|---|---|---:|---:|---:|
| 1 | `vbpl:27903` | Thông thường | 5 | 0 | 100% |
| 2 | `vbpl:167013` | Thông thường | 7 | 0 | 100% |
| 3 | `vbpl:183982` | Thông thường | 8 | 0 | 100% |
| 4 | `vbpl:186138` | Thông thường | 10 | 0 | 100% |
| 5 | `vbpl:187098` | Sửa đổi/trích dẫn | 1 | 3 | 25% |
| 6 | `vbpl:176185` | Có bảng | 15 | 4 | 78,9% |
| **Tổng** | | | **46** | **7** | **86,8%** |

Công thức: số dòng `accept` / tổng dòng được duyệt = 46/53. Bốn văn bản thường có 30/30 dòng được chấp nhận; hai văn bản khó có 16/23. Không coi 100% của bốn văn bản thường là bằng chứng parser đúng trên mọi văn bản dễ.

| Trạng thái parser trước review | Accept về nội dung | Reject | Tổng |
|---|---:|---:|---:|
| Có đường dẫn parser hỗ trợ | 35 | 1 | 36 |
| Discovery | 11 | 6 | 17 |
| Tổng | 46 | 7 | 53 |

Đây không phải confusion matrix đúng/sai pháp lý: hai trục đang đo hai khái niệm khác nhau. Không nâng tự động 11 dòng discovery được accept thành citation hợp lệ.

**Sau human review ở đây là đánh giá lại baseline bằng phản hồi người duyệt. Chưa có lần chạy thuật toán cải tiến, nên chưa có mức tăng chất lượng sau sửa.**

### 3.3 Giới hạn thống kê và workflow

- Sáu văn bản được chọn có chủ đích, không phải mẫu ngẫu nhiên đại diện cho toàn corpus.
- Chấm theo chunk chịu ảnh hưởng của cách chia: một chunk quá lớn có thể che nhiều ranh giới bị bỏ sót. Acceptance rate không thay thế boundary recall.
- Nhãn hiện tại chưa đủ tính hierarchy accuracy, boundary F1, table accuracy hoặc retrieval recall. Các điểm đó là **chưa đo**, không phải 0.
- Bộ chặn chạy full hiện mong `accept` cho chunk có citation và `discovery` cho chunk chưa có citation; CSV hiện dùng `accept` theo nghĩa rộng hơn. Đây là khác biệt hợp đồng workflow, không phải lý do sửa nhãn của người duyệt bằng máy. Xem [validate_approval](../../src/legal_assistant/corpus/verified.py).
- Sau khi dùng phản hồi để thiết kế sửa lỗi, cả sáu văn bản chỉ nên dùng làm development/regression. Hai mẫu khó từng mang nhãn test không còn là held-out sạch cho lần cải tiến này.

## 4. Chẩn đoán văn bản 5: cần hai tầng phạm vi

### 4.1 Những gì quan sát được trong nguồn đã lưu

Văn bản `vbpl:187098` là thông tư sửa đổi. Cấu trúc ngoài có Điều 1 chứa năm khoản, tiếp đến Điều 2 và Điều 3. Trong các khoản sửa đổi có phần được trích mang đánh số riêng: khoản 12, Điều 2a và Điều 8 của văn bản đích được nhắc đến.

HTML có các paragraph mang class `prov-clause` cho các khoản 1–5 ngoài, và `prov-article` cho Điều 2, Điều 3 ngoài. Không có `ol`, `li` hoặc `blockquote` trong mẫu này. Vì vậy, chỉ bổ sung xử lý HTML list hoặc chỉ tìm thẻ blockquote sẽ chưa giải quyết trường hợp thực tế.

### 4.2 Vì sao baseline thất bại

Trong [normalize.py](../../src/legal_assistant/corpus/normalize.py), `_source_blocks` giữ chữ nhưng không mang theo class pháp lý của paragraph. Sau đó, khi gặp câu sửa đổi có “như sau”, parser bật `amendment_scope` và không đóng lại. Các dòng trong phạm vi đó bị xóa `article`, `clause`, `point` và đổi thành text chưa xác minh.

Kết quả là năm khoản ngoài và các điều tiếp theo không được phân tích đúng. Nội dung Điều 2 có thể vẫn nằm trong một chunk discovery, nên cần phân biệt **mất nhãn/ranh giới Điều 2** với **mất toàn bộ chữ của Điều 2**. Không có bằng chứng rằng phản hồi “mất điều” luôn có nghĩa mất text.

Quy tắc này trước đây được chọn để ngăn trích dẫn nhầm. Nó tránh một kiểu gán sai nhưng tạo ra quá nhiều trường hợp không nhận diện được. Cách cải tiến phải giữ yêu cầu an toàn mà thu hẹp phạm vi chưa rõ.

### 4.3 Cấu trúc cần biểu diễn

```text
Thông tư đang đọc
├── Điều 1
│   ├── Khoản 1: hành vi sửa đổi
│   │   └── Phần được trích: khoản 12 của văn bản đích
│   │       ├── Điểm a
│   │       └── Điểm b
│   ├── Khoản 2: hành vi bổ sung
│   │   └── Phần được trích: Điều 2a
│   │       ├── Khoản 1
│   │       └── Khoản 2
│   ├── Khoản 3
│   ├── Khoản 4
│   └── Khoản 5: có phần trích Điều 8
├── Điều 2 của chính thông tư
└── Điều 3 của chính thông tư
```

Điểm a trong phần trích khoản 12 không phải điểm a trực tiếp của khoản 1 ngoài. Cần giữ ba thông tin khác nhau: vị trí trích dẫn trong nguồn đang đọc, cấu trúc cục bộ của phần trích, và tham chiếu đến văn bản đích. Tham chiếu được nhắc trong câu chưa phải liên kết đích đã xác minh; không tự hợp nhất nội dung sửa đổi vào văn bản đích.

Ghi chú CSV có nhắc Điều 4/5, còn bản nguồn lưu chỉ có các Điều ngoài 1–3. Các số 4/5 có thể đang nói đến khoản ngoài hoặc phần trích; không chuyển trực tiếp ghi chú này thành nhãn chuẩn khi chưa làm rõ.

## 5. Chẩn đoán văn bản 6: cần bảo toàn đối tượng bảng và cha ngoài

Văn bản `vbpl:176185` có bốn bảng HTML: hai bảng trình bày công thức, hai bảng số liệu. Bảng số liệu thứ nhất có sáu hàng HTML, bảng thứ hai có bốn hàng; các đoạn năm–hệ số được trình bày theo nhiều khối cột.

Baseline xuất từng ô thành dòng text và gắn `table_scope`; khi vào phạm vi đó parser xóa đường dẫn cha. Khi ra bảng, khoản sau bảng không còn điều hiện hành. Báo cáo ghi đúng hai cảnh báo `orphan clause` cho mẫu này.

Ví dụ chuỗi phẳng có thể thành:

```text
Năm → 1995 → 1996 → Mức điều chỉnh → 4,78 → 4,51
```

Biểu diễn đề xuất phải giữ được các cặp tương ứng, kể cả khi bảng có nhiều khối:

```text
Bảng thuộc điều/khoản đã xác định
├── Tiêu đề: Năm | Mức điều chỉnh
├── Cặp nguồn: 1995 | 4,78
└── Cặp nguồn: 1996 | 4,51
```

Các số trên minh họa liên kết trong snapshot đã lưu, không dùng để trả lời về mức áp dụng hiện hành.

Theo bản nguồn lưu, Bảng 1 thuộc khoản 1 Điều 2; Bảng 2 thuộc khoản 1 Điều 3. Ghi chú người duyệt nói Điều 3 cho cả hai. Tài liệu ghi nhận khác biệt để đối chiếu, không âm thầm sửa CSV.

Hướng sửa: bảng là một block con của cha đã xác định, có cell/row/column và span nguồn riêng. Lưu cha ngoài trước khi vào bảng; kết thúc bảng thì khôi phục cha đó. Ô chứa số không tự trở thành điều hoặc khoản. Công thức giữ vai trò toán hạng/toán tử và thứ tự thay vì bị xử lý như bảng số liệu thông thường.

## 6. Nghiên cứu công khai trên thế giới và tại Việt Nam

Các nguồn dưới đây được truy cập ngày 16/11/2026. Phân biệt chuẩn biểu diễn, công cụ và nghiên cứu thực nghiệm; không suy ra mức độ phổ biến trong triển khai thương mại từ vài bài báo.

### 6.1 Quốc tế

| Nguồn | Phương pháp hoặc đóng góp liên quan | Giới hạn khi áp dụng |
|---|---|---|
| OASIS Akoma Ntoso 1.0, 2018 | Tách cấu trúc của văn bản, phần sửa đổi và phần trích; có `mod`, `quotedText`, `quotedStructure` và tham chiếu. Đây là mô hình tham khảo phù hợp cho văn bản 5. [Đặc tả, mục 5.8.2](https://docs.oasis-open.org/legaldocml/akn-core/v1.0/akn-core-v1.0-part1-vocabulary.html) | Chuẩn biểu diễn XML, không phải parser tự động cho HTML Việt Nam. Chỉ mượn nguyên tắc phân phạm vi, chưa cần chuyển cả corpus sang XML. |
| Prior và cộng sự, *Chunking German Legal Code*, 2026, v2 | So sánh các đơn vị cấu trúc, fixed-size, semantic, contextual, Lumber và RAPTOR trên luật dân sự Đức. Chia bám cấu trúc có kết quả recall tốt trong thí nghiệm của tác giả. [Bài báo](https://arxiv.org/abs/2605.19806) | Một ngôn ngữ và corpus luật cụ thể; không chứng minh giải quyết bảng hoặc thông tư sửa đổi Việt Nam. Không bê nguyên kích thước chunk hoặc kết quả sang dự án. |
| Docling, tài liệu hiện hành | `HybridChunker` điều chỉnh token trên nền cấu trúc; chia bảng có thể lặp tiêu đề. Hữu ích cho cách biểu diễn bảng và quản lý kích thước. [Tài liệu chính thức](https://docling-project.github.io/docling/concepts/chunking/) | Không phải bộ phân tích ngữ nghĩa pháp luật. Với HTML đã có, ưu tiên tận dụng parser/dependency hiện hữu; chưa có lý do cài thêm Docling chỉ để sửa hai lỗi này. |
| Singh và cộng sự, *StrucChunk*, 2026 | Dùng cấu trúc đơn vị pháp lý và quan hệ tham chiếu, kết hợp truy hồi sparse/dense. [Preprint](https://arxiv.org/abs/2610.26313) | Kết quả do tác giả công bố, chủ yếu về retrieval; chưa xác nhận trên pilot Việt Nam. Không coi graph hoặc cross-reference detection là tự động xác minh pháp lý. |

### 6.2 Việt Nam

| Nguồn | Điều có thể học | Điều chưa được chứng minh |
|---|---|---|
| *Data Augmentation and Hierarchical Chunking for Deep Retrieval in the Expansive Legal Landscape*, VLSP 2025 | Điều được chia thành khoản/điểm, lấy lá làm chunk và bổ sung đường dẫn cha; đơn vị quá dài được chia thêm. [PDF, mục 3.1–3.2](https://aclanthology.org/2025.vlsp-1.18.pdf) | Đầu vào đã tách theo điều. Ablation kết hợp augmentation và chunking, không tách riêng công lao từng thành phần; chưa mô tả bằng chứng xử lý hai ca lỗi của dự án. Tiêu đề sinh bằng LLM không được đưa thành nguồn pháp lý trong dự án này. |
| *EDM Team’s Approach in DRiLL@VLSP 2025*, VLSP 2025 | Tiền xử lý theo luật–điều–khoản, bổ sung mô tả và dùng tín hiệu tham chiếu trong truy hồi. [PDF, mục 3.2](https://aclanthology.org/2025.vlsp-1.19.pdf) | Thành công retrieval không chứng minh parser hiểu đầy đủ sửa đổi lồng nhau hoặc bảng thô. Cần phân biệt segmentation với reranking và query expansion. |

Trong các nguồn đã kiểm tra, có căn cứ cho việc chia theo điều/khoản và thêm ngữ cảnh cha ở tiếng Việt. Chưa có đủ bằng chứng công khai ở các nguồn này để tuyên bố một thuật toán đã giải quyết trọn vẹn bảng và sửa đổi lồng nhau cho corpus hiện tại.

### 6.3 Những lựa chọn chưa nên ưu tiên

| Lựa chọn | Có thể giúp | Không tự giải quyết |
|---|---|---|
| Semantic chunking | Tìm chỗ thay đổi chủ đề trong nội dung dài | Ranh giới pháp lý, phần được trích và bảng có thể cùng chủ đề; độ tương đồng không chứng minh cha pháp lý. |
| Parent–child retrieval hoặc thêm ngữ cảnh | Truy hồi chunk nhỏ rồi cung cấp đoạn cha | Không sửa cây cha đã gán sai; dùng sau khi cấu trúc đáng tin cậy. |
| LLM-assisted parsing | Đề xuất nhãn/span cho bố cục bất thường | Có thể bịa nhãn, đổi số hoặc đóng phạm vi sai. Chỉ thử trên vùng chưa rõ, yêu cầu span có thật và kiểm tra độc lập. Chưa chọn model hoặc gọi API. |
| Knowledge graph | Mô hình hóa tham chiếu và hỗ trợ truy hồi nhiều bước | Không khôi phục được quan hệ nguồn đã mất nếu đầu vào sai. Cây cấu trúc trong tài liệu khác với knowledge graph codebase của graphify. |
| Layout/OCR hoặc VLM | Hữu ích khi chỉ còn PDF scan/bố cục ảnh | Chưa cần cho hai mẫu đã có HTML; tăng chi phí và vẫn cần kiểm tra số liệu, quan hệ ô. |

## 7. Thiết kế đề xuất: DOM + ngăn xếp phạm vi + bảng

Phần này là thiết kế riêng cho dự án từ các ca lỗi đã quan sát, không phải tuyên bố đây là một thuật toán nguyên bản đã được thực nghiệm xác nhận.

```mermaid
flowchart TD
    A[HTML raw bất biến] --> B[Trích block và giữ DOM/source mapping]
    B --> C[Phân loại tiêu đề, khoản, điểm, trích dẫn, bảng, phần ký]
    C --> D[Ngăn xếp phạm vi và đường dẫn cha]
    D --> E[Cây pháp lý và quan hệ phần được trích]
    E --> F[Chunk văn xuôi / bảng / công thức]
    F --> G[Kiểm tra nội dung, ranh giới, cha và nguồn]
    G --> H[Đủ bằng chứng: ứng viên citation]
    G --> I[Chưa rõ: discovery và human review]
```

### 7.1 Trích xuất có giữ cấu trúc

Tận dụng BeautifulSoup đã có. Giữ paragraph class/ID, quan hệ DOM, thứ tự block, vị trí text và cấu trúc bảng trước khi tạo chuỗi chuẩn hóa. Mỗi block cần truy ngược được về raw artifact, không chỉ một offset trong chuỗi đã mất cấu trúc.

`prov-article`/`prov-clause` là tín hiệu, không là chân lý. Đối chiếu nhãn chữ, vị trí DOM và phạm vi trích dẫn. Một paragraph có class điều nhưng nằm trong phần được trích không tự trở thành điều ngoài. Class thiếu hoặc mâu thuẫn thì ghi cảnh báo.

### 7.2 Phân tích bằng ngăn xếp

Mỗi phạm vi giữ đường dẫn hiện hành riêng: văn bản ngoài, phần được trích, bảng/công thức. Không dùng một biến trạng thái để bao phủ mọi nội dung.

1. Nhận Điều 1 ngoài từ tín hiệu đồng thuận và tạo phạm vi ngoài.
2. Nhận khoản 1 là hành vi sửa đổi; giữ cha ngoài ngay cả khi sau đó mở phần trích.
3. Khi có dấu mở và căn cứ cấu trúc tương ứng, đẩy phạm vi trích lên stack. Đánh số 12/a/b chỉ cập nhật phạm vi con.
4. Khi dấu đóng và cấu trúc nguồn cho phép kết luận phạm vi con kết thúc, lấy nó ra khỏi stack và khôi phục cha ngoài.
5. Khoản 2/3/4/5 tiếp theo được phân tích trong phạm vi ngoài. Điều 2, Điều 3 ngoài mở đường dẫn mới, không kế thừa số điều trong phần trích.
6. Nếu dấu đóng thiếu, lồng không cân bằng hoặc DOM mâu thuẫn, chỉ vùng bị ảnh hưởng cần duyệt. Không đoán kết thúc bằng việc số điều tăng dần; không ép mọi phần còn lại thành citation hợp lệ.

Giữ vị trí nguồn và tham chiếu đích riêng. Chưa giải được văn bản/điều/khoản đích thì lưu tham chiếu chưa xác minh; vẫn có thể biểu diễn nguồn chứa câu sửa đổi mà không tự nhận là nội dung hợp nhất hiện hành.

### 7.3 Bảng và công thức

- Bảng tiêu đề/cơ quan và bảng dữ liệu cần được phân biệt bằng vị trí, nội dung và quan hệ với điều/khoản, không chỉ có thẻ `table`.
- Lưu cell, hàng, cột, `rowspan`/`colspan`; ánh xạ tiêu đề với giá trị. Với nhiều khối năm–hệ số, mỗi khối phải có mapping riêng.
- Lưu cha ngoài trước bảng. Kết thúc bảng thì khôi phục nó, giúp khoản 2 sau bảng tiếp tục thuộc đúng điều.
- Bảng nhỏ giữ nguyên đơn vị. Bảng lớn chia thành các nhóm hàng hoặc khối cột với tiêu đề và nhãn cha lặp lại; không cắt đứt cặp tiêu đề–giá trị. Không tự làm tròn hay đổi dấu phẩy thập phân.
- Công thức giữ các toán hạng/toán tử theo nguồn và thuộc khoản chứa công thức. Không dùng LLM để tính lại hoặc viết lại giá trị.

### 7.4 Nội dung và embedding sau cải tiến

`content` tiếp tục phục vụ truy ngược nội dung nguồn; `embed_text` thêm ngữ cảnh được hỗ trợ. Nếu cần biểu diễn bảng thành chuỗi có lặp tiêu đề, giữ bản bảng gốc và mapping riêng: chuỗi bổ sung không được giả vờ là một substring liên tục của nguồn.

Đây là điểm có thể cần mở rộng contract hiện tại vì chunk đang dùng một cặp `source_start`/`source_end`. Chưa thay schema trong giai đoạn tài liệu; bước triển khai phải quyết định và kiểm thử mapping cho bảng trước khi dùng chung validator cũ.

### 7.5 Phạm vi có thể giải quyết và phần vẫn khó

Thiết kế nhắm trực tiếp việc mất DOM, mất cha sau bảng và không quay về phạm vi ngoài. Nó chưa bảo đảm xử lý mọi trường hợp: quote hỏng, HTML gán class sai, bảng lồng/ô gộp khó, phụ lục độc lập, đánh số thiếu, OCR sai hoặc tham chiếu ngầm vẫn cần review. Không có kết quả đo để tuyên bố cải thiện bao nhiêu phần trăm.

## 8. Cách thử nghiệm để quyết định có triển khai rộng hay không

### 8.1 Chuẩn hóa annotation cho lần tiếp theo

Giữ CSV hiện tại như phản hồi gốc. Tạo bản annotation có phiên bản riêng ở bước triển khai sau, không sửa ý nghĩa nhãn cũ. Tách ba trục: nội dung/cách chia; đường dẫn và phạm vi; khả năng dùng làm citation. Nhãn chuẩn cần span nguồn, đường dẫn ngoài, cấu trúc phần trích nếu có và cha bảng.

Những chỗ chưa rõ hoặc ghi chú bị mất ký tự giữ trạng thái cần xác nhận. Ví dụ Bảng 1/2 và các số điều/khoản trong văn bản 5 phải đối chiếu với nguồn, không lấy nguyên note làm gold. Các chunk bị bỏ sót ranh giới cần được gán nhãn từ toàn văn, không chỉ duyệt danh sách chunk parser đã sinh.

### 8.2 So sánh có tách nguyên nhân

| Biến thể | Thành phần thay đổi |
|---|---|
| A — baseline | `hierarchy-v5`, giữ nguyên kết quả cũ |
| B — DOM + scope | Giữ DOM và phân biệt phạm vi ngoài/phần trích; chưa thêm bảng chuyên biệt |
| C — bảng | Bảo toàn cấu trúc bảng và cha trước/sau bảng; chưa thêm parser sửa đổi đầy đủ |
| D — kết hợp | DOM + scope + bảng |

Dùng cùng đầu vào, nhãn chuẩn và cấu hình kích thước để so sánh B/A, C/A và D/A. Ghi từng lỗi, không chỉ điểm trung bình; kiểm tra lại bốn văn bản thường để tránh hồi quy. Chưa thử LLM nếu D chưa được đo và chưa biết lỗi còn lại có cần đến mô hình hay không.

### 8.3 Thang đo

| Nhóm | Định nghĩa cần báo | Trạng thái hiện tại |
|---|---|---|
| Giữ nội dung/provenance | Span/DOM mapping khớp nguồn, không mất hoặc lặp nội dung ngoài chính sách đã công bố | Baseline đạt các kiểm tra text/span hiện có; chưa chứng minh giữ quan hệ bảng |
| Boundary precision/recall/F1 | Ranh giới dự đoán đúng / ranh giới dự đoán; ranh giới đúng / ranh giới gold; F1 của hai giá trị. Chấm riêng điều/khoản/điểm trên tọa độ nguồn chung | Chưa đo |
| Đúng đường dẫn | Đơn vị có toàn bộ đường dẫn nguồn đúng / số đơn vị được gán nhãn độc lập; báo thêm tỷ lệ đơn vị gold được biểu diễn đúng để tránh bỏ sót | Chưa đo |
| Lẫn phạm vi | Số đơn vị trích bị gán vào scope ngoài hoặc ngược lại / tổng đơn vị gold thuộc các phạm vi tương ứng | Chưa đo |
| Bảng | Độ đúng cha bảng, header–cell mapping và cặp nhãn–giá trị trên các liên kết gold; báo số bảng/ô được kiểm tra | Chưa đo |
| Review và chi phí | Tỷ lệ discovery/cần duyệt, số lỗi, thời gian chuẩn bị và xử lý, bộ nhớ/cost nếu dùng mô hình | Baseline có 17/53 chunk discovery; chưa có benchmark cải tiến |
| Truy hồi | Evidence Recall@k, MRR, nDCG, exact citation, precision/recall/IoU theo vị trí evidence; latency với cùng hệ truy hồi và ngân sách ngữ cảnh | Chưa có gold đã duyệt nên chưa đo |

Định nghĩa ranh giới phải khóa trước khi chạy: đầu mỗi điều/khoản/điểm hoặc thay đổi scope trong nguồn. Không dùng ranh giới chia thêm vì giới hạn kích thước làm gold ranh giới pháp lý. Khi normalization mới thay offset, ánh xạ cả baseline và biến thể về cùng vị trí nguồn; không so offset của hai chuỗi khác nhau một cách trực tiếp.

[LegalBench-RAG](https://arxiv.org/abs/2408.10343) nhấn mạnh evidence ở vị trí cụ thể thay vì chỉ tìm đúng văn bản. [Chroma](https://www.trychroma.com/research/evaluating-chunking) cung cấp cách đánh giá độ phủ và lượng nội dung thừa theo token. Đây là căn cứ chọn thang đo; điểm trên các benchmark đó không phải điểm của dự án.

Không dùng LLM judge thay thế gold hierarchy hoặc gold mapping ô bảng. Độ rõ nghĩa có thể được người duyệt chấm riêng bằng rubric: giữ đủ điều kiện/câu dẫn, phân biệt được nguồn và cha, đọc được header/đơn vị tính, không có ngữ cảnh gây hiểu sai.

### 8.4 Điều kiện thử và đưa ra quyết định

Sáu văn bản hiện tại là dev/regression. Cần một tập test mới, có văn bản dễ, sửa đổi/trích dẫn và bảng, được khóa trước khi sửa/điều chỉnh parser; không dùng cùng văn bản hoặc phiên bản gần trùng ở cả hai phía. Nếu quan sát lỗi test để sửa thì lần đó trở thành development và phải thay test độc lập.

Trước mỗi lần đánh giá ghi hash dataset, split, gold, parser/config và index; giữ nguyên retriever/embedding/reranker khi muốn đo riêng chunking. Giai đoạn structural-only ghi các thành phần chưa dùng là không áp dụng; không gọi kết quả BM25 là kết quả Qdrant/dense retrieval.

Điều kiện bắt buộc là không phát sinh mất nội dung/provenance hoặc citation sai phạm vi trên các regression đã duyệt. Mẫu chưa đủ bằng chứng tiếp tục bị tách khỏi citation. Chỉ cân nhắc chạy rộng sau khi giải thích được các ca lỗi, có so sánh trên test mới và người dùng duyệt kết quả; không đặt một ngưỡng accuracy tùy ý để hợp thức hóa pilot nhỏ.

## 9. Lộ trình sau khi đọc tài liệu

1. Xác nhận lại bảy nhận xét bị mất dấu và các xung đột nguồn/ghi chú; tạo gold độc lập có phiên bản khi cần đánh giá định lượng.
2. Chốt contract block/scope/table và source mapping; viết test từ các ca lỗi đã duyệt.
3. Thử B, C, D trên dev, khóa cấu hình rồi đo trên tập test mới.
4. Xuất pilot mới để duyệt; giữ baseline và CSV gốc. Chưa thay pointer/index và chưa chạy full corpus chỉ vì tỷ lệ discovery giảm.

Tài liệu này không triển khai các bước 1–4. Chưa có điểm sau cải tiến và chưa chứng minh khả năng tổng quát hóa ngoài sáu văn bản đã xem.
