# Handoff: Embedding qua Ollama (07/12/2026)

Biến danh sách text (thường là `embedding_text(chunk)`) thành vector bằng `bge-m3` chạy trên Ollama local. Phạm vi: Task 2 của plan MVP RAG; chưa lưu vector, chưa tìm kiếm.

## Trạng thái

| Phần | Trạng thái |
|---|---|
| `OllamaEmbedder.embed()` gọi `/api/embed`, chia lô 32, giữ thứ tự | Xong |
| Lỗi rõ: Ollama chưa chạy, thiếu model, lỗi server khác → `OllamaError` | Xong |
| Khai báo `httpx==0.29.0` trong `pyproject.toml` | Xong |
| Lưu LanceDB (Task 3) | Chưa làm |

## Git

- Nhánh `feat/embedding`, tách từ `main` tại `3f2e408`.
- **Chưa commit, chưa push.** Thay đổi trong working tree: `ingestion/embedding.py`, `ingestion/settings.py`, `tests/test_embedding.py` (mới); `pyproject.toml`, `docs/feature-map.md`, `handoff.md` (sửa); file handoff này.

## Cách chạy

```bash
ollama serve                 # nếu chưa chạy
ollama pull bge-m3
source .venv/bin/activate
python -m unittest tests.test_embedding -v      # không cần Ollama
python -c "from ingestion.embedding import *; print(len(OllamaEmbedder(ollama_client()).embed(['xin chào'])[0]))"   # → 1024
```

Đổi địa chỉ Ollama bằng biến môi trường `OLLAMA_URL` (mặc định `http://localhost:11434`): chưa chạy thử với địa chỉ khác.

```python
from ingestion.chunking import chunk_document, embedding_text
from ingestion.embedding import OllamaEmbedder, ollama_client

vectors = OllamaEmbedder(ollama_client()).embed([embedding_text(chunk) for chunk in chunk_document(document)])
```

## Kiến trúc và file chính

```
list[str] ─> chia lô 32 ─> POST /api/embed {"model": "bge-m3", "input": [...]} ─> "embeddings" ─> list[list[float]]
              ConnectError → OllamaError("... `ollama serve`")
              404          → OllamaError("... `ollama pull <model>`")
              4xx/5xx khác → OllamaError("Ollama answered <status>: <body>")
```

| File | Việc |
|---|---|
| `ingestion/embedding.py` | `OllamaEmbedder`, `OllamaError`, `ollama_client(url, timeout=300)`, `EMBED_BATCH_SIZE = 32` |
| `ingestion/settings.py` | `OLLAMA_URL` (đọc biến môi trường), `EMBED_MODEL = "bge-m3"` |
| `tests/test_embedding.py` | 6 test, Ollama giả bằng `httpx.MockTransport` |

Hợp đồng cho bước sau (lưu trữ, retrieval):
- `embed(texts)` trả đúng một vector cho mỗi text, **cùng thứ tự**; `embed([])` trả `[]`, không gọi mạng.
- Vector `bge-m3`: 1024 số, độ dài L2 = 1 (đo thật), nên cosine = tích vô hướng; cột vector LanceDB phải là 1024 chiều.
- Câu hỏi và chunk phải embed **cùng model**. Đổi model thì embed lại toàn bộ kho.
- Embedder nhận `httpx.Client` từ ngoài (dependency inversion): pipeline truyền vào, test truyền client giả.
- Mọi lỗi Ollama là `OllamaError`, message nói cách sửa; caller in message, không in traceback httpx.

## Kết quả test / đo

Chạy ngày 07/12/2026 trên macOS:
- `python -m unittest tests.test_embedding -v`: 6 test OK.
- `python -m unittest discover -s tests`: 149 test OK.
- Chạy thật với Ollama local:
  - `embed(['xin chào'])` → 1024 số.
  - Sai cổng (`http://localhost:1`) → `OllamaError: Cannot reach Ollama at http://localhost:1: start it with `ollama serve``.
  - Model không tồn tại → `OllamaError: Model khong-co-model is missing: run `ollama pull khong-co-model``.
  - `chinh_sach_lam_viec_linh_hoat_2026.pdf`: 15 chunk → 15 vector × 1024, 0,70 s; `quy_trinh_xu_ly_khieu_nai_khach_hang.docx`: 14 chunk → 14 vector × 1024, 0,70 s.
  - 90 text: gửi từng cái 3,88 s, lô 32 3,38 s.

Số liệu này **không** chứng minh: vector tìm đúng chunk (chưa đo hit rate; mới thử tay 6 câu trên file chính sách, top-1 đều đúng); 32 là kích thước lô tối ưu; chạy được với Ollama trên máy khác.

## Quyết định đã chốt

- **Ollama qua HTTP bằng `httpx`, không dùng SDK `ollama`:** chỉ cần một endpoint; `httpx` đã có trong lock (Docling kéo theo), nên không thêm gói mới; `MockTransport` cho test không cần server.
- **Lô 32:** gửi từng text tốn chi phí cố định mỗi request; gửi cả kho một lần tốn bộ nhớ, dễ quá timeout, hỏng là mất hết. 32 là điểm khởi đầu, chưa tối ưu bằng đo.
- **`timeout=300`:** lần gọi đầu Ollama phải nạp model vào bộ nhớ.
- **404 → gợi ý `ollama pull`:** Ollama trả 404 `{"error":"model '...' not found"}` khi thiếu model (đã kiểm bằng curl).
- **Thêm test lỗi 500** ngoài 5 test của plan: nhánh `response.is_error` cần một test riêng.
- **Hoãn `lancedb` sang Task 3 và chỉ đưa vào `settings.py` hằng số đang dùng:** plan đặt `lancedb==0.42.1`, `CHAT_MODEL`, `DB_PATH`, `TABLE_NAME`, `EMBED_DIMENSIONS` vào Task 2, nhưng chưa code nào dùng; task cần thì thêm.
- **Không tạo lại `requirements.lock`:** `httpx==0.29.0` đã có trong lock. `pip freeze` lệch lock ở `flatbuffers`, `onnxruntime`, `protobuf` (có trong venv, không có trong lock); lệch này có từ trước, không thuộc task này.

## Giới hạn đã biết

- Không bắt `httpx.TimeoutException` (vd. máy quá chậm, text quá dài): lỗi đó vẫn ra traceback httpx.
- Không thử lại khi một lô lỗi; lô lỗi làm hỏng cả lần `embed`.
- Không kiểm số vector Ollama trả về khớp số text gửi đi.
- `OllamaError` cho model thiếu chỉ dựa vào status 404.

## Việc tiếp theo

1. Commit trên `feat/embedding` khi người dùng duyệt, rồi merge vào `main`.
2. Task 3 `feat/vector-store`: thêm `lancedb==0.42.1`, lưu chunk + vector (1024 chiều), thay chunk theo `source`, dựng FTS.

## File chỉ có trên máy

| Đường dẫn | Nội dung |
|---|---|
| `docs/superpowers/plans/2026-12-04-mvp-rag-local.md`, `docs/superpowers/specs/2026-12-04-mvp-rag-local-design.md` | Plan và spec MVP (gitignore) |
| `learn/` | Ghi chú bài học chunking, embedding và script đo (gitignore) |
| Model `bge-m3` trong Ollama | Bắt buộc để chạy thật (`ollama pull bge-m3`) |
| `data/` | File mẫu để chạy thật |
