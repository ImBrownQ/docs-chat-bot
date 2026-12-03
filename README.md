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

Mới có khung thư mục, chưa có code.
