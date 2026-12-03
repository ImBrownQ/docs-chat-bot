# ingestion

Đọc tài liệu, chia chunk, tạo embedding và lưu vào vector DB. Tài liệu này mô tả phần cốt lõi của các parser.

```
file ──> parser theo định dạng ──> IR ──> chunking ──> embedding ──> vector DB
              │                    ▲
              └─ chất lượng thấp ──┘  (fallback: render ảnh ──> OCR / VLM)
```

Trạng thái hiện tại: `documents/` đọc PDF, DOCX, PPTX, XLSX bằng Docling + Tesseract và xuất IR ở `models.py`. Parser PDF tự viết trước đây đã gỡ (dựa trên PyMuPDF, license AGPL). Mỗi mục dưới đây ghi rõ phần nào đã có, phần nào chưa.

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

**Đã có:** `Element` và `ParsedDocument` trong `models.py`, dùng chung cho mọi định dạng. `page` là số trang, slide hoặc sheet; DOCX không có.

**Chưa có:** định vị theo vùng ô trong Excel.

## 2. Xử lý theo điểm yếu của từng định dạng

| Định dạng | Cách xử lý hiện tại | Còn thiếu |
|---|---|---|
| PDF | Docling phân tích bố cục; Tesseract `vie` + `eng` cho vùng ảnh; trang không trắng mà không ra chữ, hoặc ra chữ rác do lỗi font, nằm trong `empty_pages` | Scan nằm ngang đọc kém (đo được 1/5) |
| DOCX, XLSX | Docling | Chưa OCR ảnh nhúng |
| PPTX | Docling; lấy cả ghi chú slide và số liệu chart gốc | Chưa OCR ảnh nhúng |

File nhận diện theo nội dung: đuôi không khớp, hoặc file Office có mật khẩu, báo lỗi rõ.

Giới hạn đã thấy: trang chỉ mất một phần chữ, hoặc chữ tràn ra ngoài mép trang, không được phát hiện là mất. Docling có thể xếp nội dung thật vào header/footer (bị bỏ), và có lúc bỏ ô khi không ghép được vào lưới bảng. Cảnh báo của Docling và trạng thái chuyển đổi dở dang được ghi vào `warnings`; nên kiểm tra trường này trước khi index.

## 3. Fallback chain

1. Parser chính chạy trước.
2. Chấm điểm chất lượng kết quả (theo trang hoặc slide).
3. Điểm thấp thì chuyển sang OCR hoặc VLM.

Render trang/slide thành ảnh rồi OCR là **đường lui chung cho mọi định dạng**, vì không phụ thuộc cấu trúc bên trong file.

**Đánh đổi:** OCR và VLM chậm hơn, tốn tài nguyên hơn và có thể đọc sai, nên chỉ dùng cho phần điểm thấp.

**Đã có:** OCR bằng Tesseract trong Docling; phát hiện trang mất nội dung hoặc chữ rác (`documents/pages.py`).

**Chưa có:** điểm chất lượng tổng quát, VLM.

## 4. Đo độ bao phủ

| Phép đo | Cách làm | Trả lời câu hỏi | Trạng thái |
|---|---|---|---|
| Độ bao phủ token | So token parser trích được với **OCR tham chiếu**, báo cáo phần bị bỏ sót | Parser bỏ mất gì? | Chưa có |
| Golden set | 30–50 file **thật**, đủ các định dạng và ca khó | Thay đổi mới có làm hỏng ca cũ không? | Có 40 file hư cấu và bộ câu hỏi ở `eval/`; chưa có file thật |
| **Retrieval hit rate** | Bộ câu hỏi mẫu, đo tỷ lệ truy hồi đúng đoạn chứa đáp án ở đầu ra RAG | Kết quả parse có dùng được không? | Chưa có |

Retrieval hit rate là phép đo quan trọng nhất: trích đủ chữ chưa có nghĩa là truy hồi đúng. Bộ câu hỏi và đáp án đặt ở `eval/`.

Độ phủ khối (chẩn đoán độ phân mảnh của parser; không phải hit rate) đo bằng `python -m eval.run`, xem `eval/README.md`.

## 5. Chunk theo cấu trúc, giữ ngữ cảnh

- Chunk theo heading/section, không cắt theo số ký tự cố định.
- Gắn đường dẫn heading vào chunk, ví dụ `Chính sách làm việc linh hoạt > Đối tượng đủ điều kiện`.
- Giữ nguyên bảng. Bảng vượt giới hạn token của model embedding thì tách theo hàng và lặp lại header ở mỗi phần.
- Lưu metadata để trích dẫn nguồn: file, trang/slide/sheet, heading path.

**Đã có:** IR đã mang `heading_path`, `page`, `source`.

**Chưa có:** module chunking.

## Lộ trình: dùng thư viện trước, tự viết sau

1. Bắt đầu bằng **Docling** hoặc **MarkItDown**.
2. Đo trên golden set (đã đo, xem `eval/README.md`).
3. Chỉ tự viết parser cho những chỗ các thư viện này yếu.

Đã chọn Docling sau khi đo; đầu ra được chuyển về IR ở mục 1.

## Chạy

Chạy từ thư mục gốc của repo, cài đặt xem `README.md`:

```bash
source .venv/bin/activate
export TESSDATA_PREFIX=/thu/muc/tessdata          # nơi có vie.traineddata
python -m ingestion.documents.parser              # mọi file được hỗ trợ trong data/
python -m ingestion.documents.parser duong/dan.docx
python -m unittest discover -s tests
```

```python
from ingestion.documents.converter import build_converter
from ingestion.documents.parser import parse_document

converter = build_converter()
result = parse_document("data/chinh_sach_lam_viec_linh_hoat_2026.pdf", converter)
print(result.empty_pages, result.warnings)
for element in result.elements:
    print(element.page, element.kind, element.heading_path, element.text)
```
