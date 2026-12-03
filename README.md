# docs-chat-bot

Chatbot hỏi đáp trên tài liệu (RAG), viết bằng Python.

## Cấu trúc thư mục

```
docs-chat-bot/
├── ingestion/   # parse, chunk, embed, lưu vào vector DB
├── retrieval/   # tìm kiếm (hybrid, rerank sau này)
├── generation/  # ghép prompt, gọi LLM
├── api/         # FastAPI
├── ui/          # Streamlit/Chainlit
├── eval/        # bộ câu hỏi mẫu + đáp án
├── data/        # tài liệu mẫu
└── specs/       # tài liệu đặc tả (project-structure.md)
```

| Thư mục | Vai trò |
|---|---|
| `ingestion/` | Đọc tài liệu, chia chunk, tạo embedding, lưu vào vector DB |
| `retrieval/` | Nhận câu hỏi, tìm chunk liên quan. Hybrid search và rerank thêm sau |
| `generation/` | Ghép prompt từ câu hỏi + chunk, gọi LLM, trả câu trả lời |
| `api/` | FastAPI expose pipeline qua HTTP |
| `ui/` | Giao diện chat (Streamlit hoặc Chainlit, chưa chọn) |
| `eval/` | Bộ câu hỏi mẫu + đáp án để đo chất lượng |
| `data/` | Tài liệu mẫu để thử nghiệm |

## Luồng xử lý

`data/` → `ingestion/` → vector DB → `retrieval/` → `generation/` → `api/` → `ui/`

## Trạng thái

Đã có phần đọc tài liệu (PDF, DOCX, PPTX, XLSX) bằng Docling + Tesseract, xem `ingestion/README.md`. License: `ingestion/LICENSES.md`.

## Cài đặt

Python 3.13 (đúng phiên bản này, vì lock chỉ được kiểm cho 3.13) và Tesseract 5 với dữ liệu `vie`, `eng`, `osd`.

### macOS

```bash
brew install tesseract
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
pip install -e . --no-deps
```

Tải [`vie.traineddata`](https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata) vào một thư mục có sẵn `eng.traineddata`, `osd.traineddata`, `configs`, `tessconfigs` (chép từ `$(brew --prefix)/share/tessdata`), rồi `export TESSDATA_PREFIX=/thu/muc/do`.

### Windows (chưa được chạy thử)

1. Cài Python 3.13.
2. Cài Tesseract bản của [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki), thêm thư mục chứa `tesseract.exe` vào `PATH`.
3. Chép [`vie.traineddata`](https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata) (`tessdata_best`) vào thư mục `tessdata` của Tesseract (thư mục phải có cả `eng.traineddata`, `osd.traineddata`), đặt biến môi trường `TESSDATA_PREFIX` trỏ tới thư mục đó.
4. `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements.lock`, `pip install -e . --no-deps`.
`requirements.lock` được tạo trên macOS; hai dòng cuối (`colorama`, `pywin32`, chỉ cho Windows) được thêm tay, phải thêm lại sau mỗi lần `pip freeze`.
5. Lần chạy đầu Docling tải model từ Hugging Face. Máy không có mạng: trên máy có mạng chạy `docling-tools models download -o <thư mục>`, chép thư mục sang và đặt `DOCLING_ARTIFACTS_PATH` trỏ tới nó.

### Kiểm tra trên máy Windows

- [ ] `python -m unittest discover -s tests` xanh.
- [ ] `python -m ingestion.documents.parser <file>` cho một file mỗi định dạng PDF, DOCX, PPTX, XLSX.
- [ ] Một PDF scan tiếng Việt ra chữ có dấu.
- [ ] Một đường dẫn có dấu tiếng Việt và khoảng trắng đọc được.
