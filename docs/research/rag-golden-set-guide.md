# Tạo và duyệt golden set đánh giá RAG pháp luật

Bộ [rag-pilot10-golden-draft-v1](../../data/eval/rag-pilot10-golden-draft-v1/manifest.json)
đã có 30 mẫu: 24 câu có bằng chứng, 5 câu cần từ chối vì nguồn không đủ và
1 câu cần hỏi thêm dữ kiện. Mỗi trong ba văn bản đóng góp 8 câu có đáp án.
Đây là bản nháp có đối chiếu nguồn, chờ bạn duyệt từng câu–đáp án–bằng chứng;
nhãn accept của CSV chunking không tự phê duyệt các nhãn QA mới.

Ngày 01/12/2026, CSV QA đã được nộp với 30 nhãn accept của `hung`. Bản nộp
không còn là UTF-8 và nội dung tiếng Việt bị mất ký tự; case ID và case hash
vẫn khớp nhưng các cột nội dung không khớp bản chuẩn. Giữ nguyên bytes đã nộp
và các JSONL UTF-8; chưa chuyển trạng thái thành human-reviewed.
[Audit bản review đã nộp](../../data/eval/rag-pilot10-qa-review-audit-20261201.json)
ghi rõ hash, nhãn và lỗi; không tự khôi phục hoặc đổi trích dẫn pháp lý.

## Các trường tối thiểu

| Trường | Nội dung cần ghi |
| --- | --- |
| `case_id` | Mã mẫu duy nhất, giữ ổn định giữa các lần chạy. |
| `query` | Câu hỏi tự nhiên; nêu phạm vi nguồn hoặc mốc thời gian khi cần. |
| `answerable` | Có đủ bằng chứng/dữ kiện để trả lời trong phạm vi bộ nguồn hay không. |
| `reference_answer` | Đáp án tham chiếu đủ điều kiện và ngoại lệ; hoặc cách từ chối/hỏi lại phù hợp. |
| `evidence` | Những đoạn nguồn bắt buộc để trả lời, gắn với document ID, URL, hash nguồn, hash normalized text, offset, nguyên văn và điều/khoản/điểm. |
| `expected_behavior` | `answer`, `abstain` hoặc `clarify`. |
| `corpus_scope`, `as_of_date` | Nguồn được phép sử dụng và mốc thời gian nếu câu hỏi yêu cầu. |
| `review_status`, `reviewer` | Mẫu đang pending hay đã được ai duyệt. |

Bộ này thêm `expected_claims` để chấm các ý bắt buộc, `family_id` để nhóm câu
diễn đạt lại/dùng chung bằng chứng, và `question_type` để xem kết quả theo loại
câu. `split=regression` vì các văn bản đã được xem khi phát triển; không gọi đây
là một bộ văn bản test chưa từng thấy.

Offset là chỉ số ký tự Unicode trong `source-documents.jsonl`, bắt đầu từ 0,
end không bao gồm ký tự cuối. Không phải byte HTML. Evidence không dùng
`chunk_id`: thay chunking vẫn có thể đối chiếu cùng đoạn nguồn nếu normalized
text không đổi. Nếu đổi cả nguồn hoặc normalized text, phải kiểm tra lại ánh xạ
và phiên bản nhãn; không dùng nguyên offset cũ để công bố điểm mới.

## Nên tạo bằng cách nào

| Cách | Khi sử dụng |
| --- | --- |
| Người am hiểu tự soạn từ nguồn | Nhãn đáng tin hơn, cần nhiều thời gian đọc và kiểm tra. |
| Agent/LLM soạn từ nguồn, người duyệt lại | Cách dùng cho bản nháp này: nhanh hơn nhưng không tự coi nhãn máy là human gold. |
| Câu hỏi thực tế từ người dùng, sau khi loại thông tin riêng tư | Bổ sung sau để phản ánh nhu cầu thật; người duyệt vẫn phải xác định đáp án và đầy đủ bằng chứng. |

Quy trình đã dùng: cố định nguồn → đọc điều khoản và ngữ cảnh → soạn câu hỏi và
đáp án từ nguồn → ghi các ý cần có và từng evidence → kiểm tra tự động → xuất
HTML/CSV cho người duyệt → tạo phiên bản human-reviewed sau khi duyệt đủ.
Không lấy câu trả lời do chính RAG đang được đánh giá sinh ra làm đáp án chuẩn.

## Bộ đã tạo bao gồm gì

- [HTML đối chiếu câu hỏi, đáp án, các ý và nguyên văn nguồn](../../data/eval/rag-pilot10-golden-draft-v1/review.html).
- [CSV duyệt, 30 dòng](../../data/eval/rag-pilot10-golden-draft-v1/review.csv).
- [JSONL 30 mẫu](../../data/eval/rag-pilot10-golden-draft-v1/cases.jsonl).
- [Schema](../../data/eval/rag-pilot10-golden-draft-v1/case.schema.json),
  [manifest và hash](../../data/eval/rag-pilot10-golden-draft-v1/manifest.json),
  [snapshot nguồn](../../data/eval/rag-pilot10-golden-draft-v1/source-documents.jsonl).
- [Seed soạn câu hỏi](../../data/eval/rag-pilot10-seed-v1.json) và
  [ghi chú đối chiếu nguồn](rag-pilot10-source-authoring-notes.md).

Có 17 câu lookup, 2 câu diễn đạt lại, 5 câu cần kết hợp nhiều bằng chứng và
6 câu kiểm tra thiếu nguồn/dữ kiện. Có 26 đoạn nguồn duy nhất, xuất hiện 35 lần
trong các mẫu. Các câu dùng chung đoạn nguồn không phải những quan sát độc lập.

Nguồn gồm Nghị định 283/2025/NĐ-CP, Luật 53/2019/QH14 và Luật 39/2009/QH12
trong các bản chụp đã lưu. Câu hỏi kiểm tra nội dung bản văn, không xác nhận
mọi quy định còn hiệu lực hiện tại. Câu RAG-030 kiểm tra việc biết từ chối khi
không có đủ lịch sử hiệu lực đến ngày 30/11/2026.

Các kiểm tra tự động đã kiểm tra hash HTML/JSON, nhận dạng nguồn, nguyên văn,
offset và path BODY, các liên kết claim→evidence, cùng việc mọi evidence nằm
trong dòng CSV đã accept và không đổi binding. Không có evidence nào dùng 11
dòng `đ`→`d` còn chưa làm rõ. CSV gốc được giữ nguyên; manifest vẫn ghi toàn bộ
11 lỗi binding đó, không tuyên bố toàn CSV đã hợp lệ. Đúng hash và offset chưa
chứng minh đáp án diễn giải đúng: phần đó cần người duyệt.

## Bạn điền CSV như thế nào

Mở HTML để đọc mỗi câu cùng nguồn. Chỉ điền ba cột `decision`, `reviewer`,
`notes` trong CSV:

- `accept`: câu rõ, đáp án đúng/đủ điều kiện–ngoại lệ, bằng chứng đúng và đủ,
  hành vi answer/abstain/clarify phù hợp.
- `needs_fix`: ghi rõ câu, đáp án, bằng chứng hay hành vi cần sửa trong notes.
- `reject`: mẫu không phù hợp; ghi lý do để thiết kế lại mẫu trong phiên bản mới.

`accept` ở đây nghĩa là chấp nhận **mẫu kiểm thử**. Một câu có
`answerable=false` vẫn được accept nếu việc từ chối/hỏi lại là đúng. Không dùng
nhãn `discovery` của CSV chunking cho CSV QA này. Điền tên người duyệt, ví dụ
Hung, và lưu UTF-8. Không sửa cột query/answer/hash trong CSV rồi coi là cùng
phiên bản; nếu cần sửa nội dung, tạo seed/draft mới và duyệt lại.

Khi đủ 30 mẫu accept, lệnh sau tạo bản mới, giữ nguyên bản nháp:

```powershell
.venv/Scripts/legal-assistant finalize-rag-golden --draft-dir data/eval/rag-pilot10-golden-draft-v1 --review-csv data/eval/rag-pilot10-golden-draft-v1/review.csv --output data/eval/rag-pilot10-golden-human-v1
```

Lệnh từ chối pending, reject, thiếu người duyệt, sửa nội dung không khớp hash,
mất/trùng case ID hoặc đổi file nguồn. Không âm thầm bỏ mẫu khó. Đầu ra
`golden.jsonl` giữ toàn bộ trường QA; `retrieval-gold.jsonl` là adapter cho schema
retrieval cũ với `split=dev`, không phải một bộ test độc lập mới.

Để dựng lại bản nháp ở thư mục mới:

```powershell
.venv/Scripts/legal-assistant build-rag-golden --pilot-dir data/processed/chunking-pilot10-ab-20261118-v3/enhanced --seed-file data/eval/rag-pilot10-seed-v1.json --output data/eval/rag-pilot10-golden-draft-rebuild
```

## Dùng cho các điểm số của toàn hệ thống

| Điểm số | Dữ liệu dùng để chấm |
| --- | --- |
| Recall@5/10/20 | Query, evidence gold và danh sách đoạn nguồn được retrieve có thứ hạng. Các evidence trong bản này đều bắt buộc, không phải lựa chọn thay thế. |
| MRR, nDCG | Thứ hạng và mức liên quan đã đối chiếu evidence; ghi rõ định nghĩa relevant và granularity. |
| Faithfulness | Câu trả lời thực tế và **context thực sự gửi cho LLM**, sau rerank/lọc/cắt token. Không thay context thực tế bằng evidence gold. |
| Answer correctness/completeness | Câu trả lời thực tế so với reference_answer và expected_claims, chấp nhận diễn đạt tương đương. |
| Citation correctness | Nguồn, hierarchy và khẳng định được trích dẫn so với bằng chứng. |
| Abstention/clarification | Hành vi thực tế đối với 6 câu âm; không bịa số tiền, nhân sự, lịch cá nhân hay hiệu lực hiện hành. |

Ví dụ RAG-022 cần hai đoạn về người thọ 100 tuổi và 90 tuổi. Nếu top-5 chỉ có
một đoạn thì Recall@5=1/2; Hit Rate@5 có thể vẫn bằng 1. Với evaluator retrieval
hiện có, một evidence được tính là tìm thấy khi hợp các source span trong top-k
phủ ít nhất 80% số ký tự evidence. Khóa ngưỡng trước khi so sánh; không đổi
ngưỡng sau khi xem điểm. Phần context bổ sung ở embed prefix cần được truy vết
về nguồn nếu muốn tính như evidence, không tự ghi nhận chỉ vì giống câu chữ.

Adapter retrieval cũ chỉ chấm các câu answerable, loại 6 câu âm và không giữ
phân biệt clarify/abstain. Điểm của nó **không** đánh giá hành vi từ chối. Luồng
generation phải chạy trên `golden.jsonl` đầy đủ. Faithfulness không có mẫu số
ý nghĩa khi không có factual claim/context để đối chiếu; ghi N/A và báo riêng
hành vi từ chối, không tự gán 1 hoặc 0. Ragas dùng cặp `response` và
`retrieved_contexts` để đo độ bám nguồn, khác với độ đúng theo đáp án chuẩn.
[Định nghĩa faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/).

Nếu tích hợp Ragas, ánh xạ `query→user_input`,
`reference_answer→reference`, `evidence[].quote→reference_contexts`.
`response` và `retrieved_contexts` phải lấy từ lần chạy thực tế. Đáp án/evidence
gold là dữ liệu cho evaluator, không đưa vào prompt trả lời của hệ thống khi
đánh giá end-to-end. Dùng context gold cho LLM chỉ là phép thử oracle riêng.

Mỗi run cần lưu dataset/manifest hash, corpus/index version và phạm vi lọc,
chunker, embedding, sparse retriever, reranker, generator, prompts, judge và các
tham số/phiên bản, context thực tế, response/citations, độ trễ và chi phí. Không
gộp kết quả index ba văn bản với index toàn kho mà không ghi rõ. Các câu âm chỉ
có nhãn thiếu bằng chứng trong phạm vi ba snapshot, không phải toàn bộ pháp luật.

Chưa có điểm Recall/Faithfulness của bộ này vì QA còn pending và chưa chạy RAG.
Bộ khởi đầu dùng để kiểm thử hồi quy toàn pipeline trên phạm vi nhỏ; 30 câu
trên 3 văn bản chưa chứng minh chất lượng toàn kho. Cần bổ sung câu hỏi thực tế,
bảng, trích sửa đổi phức tạp và một bộ văn bản chưa dùng trong phát triển trước
khi công bố độ chính xác tổng quát. Giữ dữ liệu đánh giá ngoài training và
prompt-tuning; không tối ưu trên gold rồi gọi kết quả là test chưa từng thấy.
