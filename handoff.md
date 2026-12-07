# Handoff: docs-chat-bot

Chatbot RAG hỏi đáp trên tài liệu tiếng Việt, app nội bộ. Hiện build demo trên macOS. Chi tiết từng tính năng ở `docs/handoff/`.

| Tính năng | Trạng thái | Chi tiết |
|---|---|---|
| Đọc tài liệu (PDF, DOCX, PPTX, XLSX) bằng Docling + Tesseract | Xong; đã merge vào `main`, đã push. Bản sửa ô bảng DOCX trên `fix/docx-table-cell-duplicates`, chưa commit | [docs/handoff/2026-12-03-docling-tesseract-ingestion.md](docs/handoff/2026-12-03-docling-tesseract-ingestion.md) |
| Feature map (tính năng → file, test) cho agent, dùng cùng codegraph | Xong; đã merge vào `main` từ nhánh `chore/feature-map`, đã push | [docs/handoff/2026-12-04-feature-map.md](docs/handoff/2026-12-04-feature-map.md) |
| Chunking, embedding, vector DB | Chưa bắt đầu | Không có |
| Retrieval, generation, API, UI | Chưa bắt đầu (thư mục rỗng) | Không có |
