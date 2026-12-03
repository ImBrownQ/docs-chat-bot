# data/

Thư mục chứa tài liệu mẫu tiếng Việt để thử nghiệm pipeline: `data/` → `ingestion/` (parse, chunk, embed) → `retrieval/` → `generation/`.

Các file dữ liệu **không được commit** (đã khai báo trong `.gitignore`). Sau khi clone, tự chép dataset vào thư mục này.

## Nội dung

| Đường dẫn | Mô tả |
|-----------|-------|
| `*.pdf`, `*.docx` | Tài liệu mẫu, một số được `tests/test_pdf_parser.py` đọc trực tiếp |
| `golden_enterprise/` | Bộ tài liệu doanh nghiệp hư cấu (PDF, DOCX, PPTX, XLSX) |
| `golden_enterprise/manifest.json` | Mốc nội dung, hàng dữ liệu và cấu trúc kỳ vọng của từng file trong bộ trên |
