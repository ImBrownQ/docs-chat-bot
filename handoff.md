# Handoff: docs-chat-bot

Chatbot RAG hỏi đáp trên tài liệu tiếng Việt, app nội bộ. Hiện build demo trên macOS. Chi tiết từng tính năng ở `docs/handoff/`.

| Tính năng | Trạng thái | Chi tiết |
|---|---|---|
| Đọc tài liệu (PDF, DOCX, PPTX, XLSX) bằng Docling + Tesseract | Xong; đã merge vào `main`, đã push (gồm bản sửa ô bảng DOCX 07/12/2026) | [docs/handoff/2026-12-03-docling-tesseract-ingestion.md](docs/handoff/2026-12-03-docling-tesseract-ingestion.md) |
| Feature map (tính năng → file, test) cho agent, dùng cùng codegraph | Xong; đã merge vào `main` từ nhánh `chore/feature-map`, đã push | [docs/handoff/2026-12-04-feature-map.md](docs/handoff/2026-12-04-feature-map.md) |
| Chunking (`Element` → `Chunk` theo heading) | Xong; đã merge vào `main` từ nhánh `feat/chunking`, đã push | [docs/handoff/2026-12-05-chunking.md](docs/handoff/2026-12-05-chunking.md) |
| Embedding qua Ollama (`bge-m3`) | Xong; đã merge vào `main` từ nhánh `feat/embedding`, đã push | [docs/handoff/2026-12-07-embedding.md](docs/handoff/2026-12-07-embedding.md) |
| Lưu trữ vector LanceDB (chunk + vector + FTS) | Xong; đã merge vào `main` từ nhánh `feat/vector-store`, đã push | [docs/handoff/2026-12-07-vector-store.md](docs/handoff/2026-12-07-vector-store.md) |
| CLI nạp tài liệu (`python -m ingestion.index`) | Xong; đã merge vào `main` từ nhánh `feat/index-cli`, đã push | [docs/handoff/2026-12-09-index-cli.md](docs/handoff/2026-12-09-index-cli.md) |
| Retrieval (hybrid vector + FTS, RRF) | Xong; đã merge vào `main` từ nhánh `feat/retrieval`, đã push | [docs/handoff/2026-12-11-retrieval.md](docs/handoff/2026-12-11-retrieval.md) |
| Generation + CLI hỏi (`python -m generation.ask`), trích dẫn `[n]` | Xong; đã merge vào `main` từ nhánh `feat/generation`, đã push | [docs/handoff/2026-12-13-generation.md](docs/handoff/2026-12-13-generation.md) |
| Giao diện chat Streamlit + E2E Playwright; MVP chạy được đầu-cuối | Xong; đã merge vào `main` từ nhánh `feat/chat-ui`, đã push | [docs/handoff/2026-12-14-chat-ui.md](docs/handoff/2026-12-14-chat-ui.md) |
| API (FastAPI) | Ngoài MVP, chưa bắt đầu (thư mục rỗng) | Không có |
