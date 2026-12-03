# ingestion

Đọc tài liệu, chia chunk, tạo embedding và lưu vào vector DB. Tài liệu này mô tả phần cốt lõi của các parser.

```
file ──> parser theo định dạng ──> IR ──> chunking ──> embedding ──> vector DB
              │                    ▲
              └─ chất lượng thấp ──┘  (fallback: render ảnh ──> OCR / VLM)
```

Trạng thái hiện tại: mới có parser PDF (`pdf/`) và phần làm sạch text (`text_cleaning.py`). Mỗi mục dưới đây ghi rõ phần nào đã có, phần nào chưa.

## 1. Biểu diễn trung gian (IR)

Mọi parser (PDF, DOCX, Excel, PPT) xuất ra **cùng một cấu trúc**. Chunking và embedding chỉ làm việc trên IR, không biết file gốc là định dạng gì.

| Thông tin | Ý nghĩa | Trong `Element` hiện tại |
|---|---|---|
| Loại phần tử | heading, paragraph, list, table, figure | `kind` |
| Nội dung | text đã làm sạch; bảng ở dạng markdown | `text` |
| Vị trí | để trích dẫn nguồn | `source`, `page`, `bbox` |
| Thứ tự đọc | thứ tự người đọc tài liệu | thứ tự trong danh sách `elements` |
| Ngữ cảnh | các heading bao quanh phần tử | `heading_path` |

**Vì sao:** thêm định dạng mới chỉ cần viết thêm một parser, các bước sau không phải sửa.

**Đã có:** `Element` và `ParsedPdf` trong `pdf/models.py`.

**Chưa có:** khi thêm parser thứ hai, chuyển IR ra ngoài `pdf/` để dùng chung. Vị trí cũng cần tổng quát hơn: DOCX không có số trang cố định, Excel định vị bằng sheet và vùng ô, PPT bằng số slide.

## 2. Xử lý theo điểm yếu của từng định dạng

| Định dạng | Yêu cầu | Nếu bỏ qua | Trạng thái |
|---|---|---|---|
| PDF | Phân loại **từng trang**: có text layer hay là scan | Trang scan cho ra 0 chunk mà không ai biết | Đã có: `needs_ocr_pages` |
| PDF | Giữ đúng thứ tự cột | Câu của hai cột bị xen kẽ | Đã có (heuristic): `pdf/reading_order.py` |
| PDF | Nối đoạn văn bị lưu mỗi dòng một block; nhận bảng không đường kẻ | Câu bị chia mảnh; ô mất tên cột | Đã có (heuristic): `pdf/structure.py`, `pdf/borderless_tables.py` |
| DOCX | Duyệt theo **thứ tự phần tử thật** trong body, không đọc riêng toàn bộ paragraph rồi toàn bộ table | Bảng mất vị trí và ngữ cảnh | Chưa có parser |
| Excel | Tách bảng nhiều vùng trong một sheet, xử lý merged cell và header nhiều dòng | Ô mất liên hệ với tiêu đề cột | Chưa có parser |
| PPT | Lấy cả notes, bảng và group shape | Mất phần lớn nội dung giải thích | Chưa có parser |

Parser PDF hiện còn xử lý: bảng sang markdown, header/footer lặp, heading, danh sách, nhãn biểu đồ vector, file mã hóa hoặc hỏng.

## 3. Fallback chain

1. Parser chính chạy trước.
2. Chấm điểm chất lượng kết quả (theo trang hoặc slide).
3. Điểm thấp thì chuyển sang OCR hoặc VLM.

Render trang/slide thành ảnh rồi OCR là **đường lui chung cho mọi định dạng**, vì không phụ thuộc cấu trúc bên trong file.

**Đánh đổi:** OCR và VLM chậm hơn, tốn tài nguyên hơn và có thể đọc sai, nên chỉ dùng cho phần điểm thấp.

**Đã có:** phát hiện trang cần OCR (trang có ảnh nhưng gần như không có chữ, hoặc chữ rác do lỗi font).

**Chưa có:** điểm chất lượng tổng quát, bước render ảnh, OCR/VLM.

## 4. Đo độ bao phủ

| Phép đo | Cách làm | Trả lời câu hỏi | Trạng thái |
|---|---|---|---|
| Độ bao phủ token | So token parser trích được với **OCR tham chiếu**, báo cáo phần bị bỏ sót | Parser bỏ mất gì? | Chưa có |
| Golden set | 30–50 file **thật**, đủ các định dạng và ca khó | Thay đổi mới có làm hỏng ca cũ không? | Có 40 file hư cấu và bộ câu hỏi ở `eval/`; chưa có file thật |
| **Retrieval hit rate** | Bộ câu hỏi mẫu, đo tỷ lệ truy hồi đúng đoạn chứa đáp án ở đầu ra RAG | Kết quả parse có dùng được không? | Chưa có |

Retrieval hit rate là phép đo quan trọng nhất: trích đủ chữ chưa có nghĩa là truy hồi đúng. Bộ câu hỏi và đáp án đặt ở `eval/`.

Độ phủ khối (chẩn đoán độ phân mảnh của parser, so với `pymupdf4llm`, chỉ PDF; không phải hit rate) đo bằng `python -m eval.run`, xem `eval/README.md`.

Ngoài ra có test recall từ trong `tests/test_pdf_parser.py`, so với text layer của chính PDF trên các file mẫu ở `data/`. Phép này bắt được việc parser xóa nhầm nội dung, nhưng **không** thấy được nội dung nằm trong ảnh. Muốn thấy phần đó cần OCR tham chiếu.

## 5. Chunk theo cấu trúc, giữ ngữ cảnh

- Chunk theo heading/section, không cắt theo số ký tự cố định.
- Gắn đường dẫn heading vào chunk, ví dụ `Chính sách làm việc linh hoạt > Đối tượng đủ điều kiện`.
- Giữ nguyên bảng. Bảng vượt giới hạn token của model embedding thì tách theo hàng và lặp lại header ở mỗi phần.
- Lưu metadata để trích dẫn nguồn: file, trang/slide/sheet, heading path.

**Đã có:** IR của PDF đã mang `heading_path`, `page`, `source`.

**Chưa có:** module chunking.

## Lộ trình: dùng thư viện trước, tự viết sau

1. Bắt đầu bằng **Docling** hoặc **MarkItDown**.
2. Đo trên golden set (đã đo, xem `eval/reports/2026-12-03-so-sanh-parser.md`).
3. Chỉ tự viết parser cho những chỗ các thư viện này yếu.

Parser PDF trong `pdf/` được viết trước khi có golden set. Nó nên được đo cùng một bộ với Docling/MarkItDown để quyết định giữ, thay, hay chỉ giữ một phần. Đầu ra của thư viện cũng phải được chuyển về IR ở mục 1.

## Chạy parser PDF

Chạy từ thư mục gốc của repo:

```bash
source .venv/bin/activate
python -m ingestion.pdf.parser                  # mọi PDF trong data/
python -m ingestion.pdf.parser duong/dan.pdf
python -m unittest discover -s tests
```

```python
from ingestion.pdf.parser import PdfParseError, parse_pdf

result = parse_pdf("data/chinh_sach_lam_viec_linh_hoat_2026.pdf")
for element in result.elements:
    print(element.page, element.kind, element.heading_path, element.text)
```
