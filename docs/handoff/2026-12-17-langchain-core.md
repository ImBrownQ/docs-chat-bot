# Handoff: Chuyển sang LangChain, Phase 1 (17/12/2026)

Đổi phần gọi Ollama (embedding, chat) và phần tìm kiếm sang interface của LangChain (`OllamaEmbeddings`, `ChatOllama`, `BaseRetriever`). Hành vi giữ nguyên, đã chứng minh bằng eval. Kho vẫn là LanceDB; chưa thêm kỹ thuật RAG mới nào. Đây là nền cho các phase sau (Qdrant, re-rank, self-query, LangGraph).

## Trạng thái

- Dependency `langchain-core`, `langchain-ollama`, `ollama` (pin, lock): xong.
- `ollama_errors(model)` đổi lỗi thư viện `ollama` thành `OllamaError` kèm `hint`: xong.
- Embedding qua `OllamaEmbeddings` (`build_embedder`, `embed_in_batches`): xong.
- Chat qua `ChatOllama` (`build_chat`): xong.
- `ChunkRetriever` (`BaseRetriever` bọc `search`), `answer_question(question, retriever, chat)`: xong.
- Khoá cache `pipeline_key` thêm `langchain-ollama`, `ollama`: xong.
- Nạp lại kho thật, eval đủ 231 câu, E2E: xong.
- Feature map, README: xong.
- Commit, push, merge vào `main`: xong.

## Git

- Nhánh `refactor/langchain-core`, tách từ `main` tại `492a87e`. Một commit `refactor(generation): call Ollama and search through LangChain`, đã push; merge fast-forward vào `main` và push (17/12/2026).
- Bản trước LangChain được giữ ở nhánh `v1` (cùng commit `492a87e` với `main` lúc tách), đã push.
- Nội dung commit:
  - Code: `ingestion/ollama.py`, `ingestion/embedding.py`, `ingestion/index.py`, `ingestion/fingerprint.py`, `retrieval/search.py`, `retrieval/retriever.py` (mới), `generation/ollama_chat.py`, `generation/answer.py`, `generation/ask.py`, `eval/answers.py`, `ui/app.py`, `ui/chat_page.py`.
  - Test: `tests/test_ollama.py`, `test_embedding.py`, `test_ollama_chat.py`, `test_retriever.py` (mới), `test_search.py`, `test_index.py`, `test_answer.py`, `test_ask.py`, `test_chat_page.py`, `test_answers.py`, `test_fingerprint.py`.
  - Khác: `pyproject.toml`, `requirements.lock`, `README.md`, `docs/feature-map.md`.

## Cách chạy

Không đổi lệnh so với trước:

```bash
source .venv/bin/activate
pip install -r requirements.lock                    # thêm langchain-core, langchain-ollama, ollama và gói phụ
export TESSDATA_PREFIX=$PWD/.venvs/tessdata         # cần cho ingestion.index
python -m ingestion.index                           # lần đầu sau khi merge: nạp lại cả 44 file (pipeline_key đổi), ~40 s
python -m generation.ask "câu hỏi"
streamlit run ui/app.py
python -m unittest discover -s tests
RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload
python -m eval.answers                              # ~20 phút, cần Ollama và kho đã nạp
```

## Kiến trúc và file chính

Luồng hỏi: `answer_question(question, retriever, chat)` → `retriever.invoke(question)` (`ChunkRetriever` → `search` → `embed_query` trong `ollama_errors`) → `document_to_chunk` → `build_messages` → `chat.invoke(messages).content` trong `ollama_errors` → trích dẫn như cũ.

Luồng nạp: `index_file` → `embed_in_batches(embedder, texts)` (lô 32, `embed_documents`, trong `ollama_errors`) → `replace_source` như cũ.

| File | Việc |
|---|---|
| `ingestion/ollama.py` | `OllamaError`, `REQUEST_TIMEOUT` (300 s), `ollama_errors(model)` (thay `post_json`), `ollama_client`, `model_digest` (vẫn dùng `httpx` cho `/api/tags`) |
| `ingestion/embedding.py` | `build_embedder(url, transport)` → `OllamaEmbeddings`; `embed_in_batches` |
| `generation/ollama_chat.py` | `build_chat(url, model, transport)` → `ChatOllama(reasoning=False, num_ctx=8192, temperature=0, keep_alive="10m")` |
| `retrieval/retriever.py` | `ChunkRetriever(table, embedder, top_k, mode)`, `chunk_to_document`, `document_to_chunk` |
| `generation/answer.py` | `answer_question(question, retriever, chat)` |
| `ui/app.py` | `cache_resource` thêm `shared_embedder`, `shared_chat`; dựng `ChunkRetriever` mỗi lần chạy trang (rẻ) |

Hợp đồng bước sau phải giữ:
- `answer_question` nhận **retriever LangChain bất kỳ** mà document có `page_content = chunk.text` và metadata là các trường còn lại của `Chunk` dưới dạng giá trị thường (list, str). Re-rank/multi-query ở phase sau chỉ cần bọc retriever này.
- Model nào cũng phải có thuộc tính `model` (dùng cho thông báo "Chưa có model X"). Embedder có `embed_query`/`embed_documents`; chat có `invoke` trả message có `.content`.
- `EmptyIndexError` đi xuyên `retriever.invoke` giữ đúng kiểu (có test).
- `run`/`answer_all`/`render_page` nhận `retriever` thay cho `embedder`; `render_page` và `eval.answers.run` vẫn nhận `table` (đếm chunk, thanh bên).
- `build_embedder`/`build_chat` nhận `transport` để test chèn `httpx.MockTransport`; lỗi trong test đi qua thư viện `ollama` thật.

## Kết quả test / đo

- `python -m unittest discover -s tests`: 361 test OK, 6 skip (E2E).
- `RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload`: 6 test OK (31 s).
- **Vector:** chụp 208 vector trước khi nạp lại, so sau khi nạp qua `OllamaEmbeddings`: 208/208 giống hệt (chênh tối đa 0.0).
- **Eval** (`python -m eval.answers`, 231 câu, `qwen3.5:9b-mlx`, file `eval/reports/answers-2026-12-17-221347.jsonl`), so theo `id` với mốc `answers-2026-12-17-161009.jsonl`:

| Số đo | Mốc | Phase 1 | Câu đổi |
|---|---|---|---|
| tìm ra (trong tài liệu) | 181/221 | 181/221 | 0 |
| đủ bằng chứng | 112/221 | 112/221 | 4 (2 lên, 2 xuống) |
| ngoài tài liệu ra "không tìm thấy" | 10/10 | 10/10 | 0 |
| đúng file | 192 | 194 | 4 |
| không tìm thấy (cả 231 câu) | 35 | 35 | 2 |
| lỗi | 0 | 0 | — |
| giây TB / câu | 5,10 | 5,15 | — |
| câu trả lời giống hệt chữ | — | 195/231 | — |

- **36 câu khác chữ không do LangChain** (đã kiểm 2/4 câu đổi "đủ bằng chứng", mỗi chiều một câu): gửi riêng 3 lần bằng request cũ (`/api/chat`, `stream: false`) và 3 lần qua `ChatOllama` → cả 6 lần ra cùng một câu, trùng câu ở lần đo mốc. Vậy khác biệt là dao động giữa các lần chạy dài của Ollama (MLX), không phải do request khác. Chưa kiểm 34 câu còn lại theo cách này.
- Số này **không** chứng minh chất lượng tăng hay giảm; chỉ chứng minh Phase 1 không làm đổi tìm kiếm và giữ mức trả lời.

## Quyết định đã chốt

- **Giữ LanceDB, không dùng vector store LanceDB của LangChain.** `langchain_community.vectorstores.LanceDB` dựng FTS mặc định với `ascii_folding=True` (đã chạy thử: "ban" khớp cả "bán", "bàn"), dựng lại chỉ mục mỗi lần tìm (`create_fts_index` trả `None`), schema metadata khác bảng `chunks`. `langchain-lancedb` 0.1.0 không có hybrid. Thay vào đó bọc `search` sẵn có bằng `ChunkRetriever`.
- **Đổi lỗi ở chỗ gọi (`ollama_errors`), không viết lớp con của `ChatOllama`/`OllamaEmbeddings`:** đó là pydantic model, ghi đè method dễ vỡ khi nâng phiên bản.
- **Giữ chia lô 32:** `embed_documents` gửi mọi text trong một request.
- **`answer_question` nhận retriever** (đổi hợp đồng duy nhất), để phase sau thay retriever (rerank, Qdrant) mà không sửa hàm.
- **Metadata của `Document` là giá trị thường, không phải object `Chunk`:** Phase 2 (Qdrant) phải lưu và đọc lại metadata.
- **Để `ChatOllama` gửi `stream: true` (mặc định của nó)** thay vì ép `stream: false` như code cũ: câu trả lời giống hệt (đã kiểm ở trên), ít cấu hình riêng hơn, và sau này UI có thể hiện chữ dần.
- **`ollama` khai báo trực tiếp** trong `pyproject.toml` vì `ingestion/ollama.py` import nó (bắt `ollama.ResponseError`).
- **Khoá cache thêm `langchain-ollama` và `ollama`:** hai gói này dựng request `/api/embed`. Hệ quả: nạp lại toàn bộ một lần sau khi merge.
- **Lock:** `onnxruntime`, `flatbuffers` có sẵn trong venv nhưng không gói nào cần, lock cũ cũng không có, nên không đưa vào lock mới.
- **Không dùng `langchain-classic`, `langchain-community`, `langgraph` ở phase này** (YAGNI); thêm khi phase cần.
- Đã nghiên cứu và bỏ: Chroma (local không có BM25/Search API: "Sparse vector indexing is not enabled in local", "Search is not implemented for Local Chroma"). Qdrant được chọn cho Phase 2, plan riêng.

## Giới hạn đã biết

- `httpx` timeout (300 s) vẫn không đổi thành `OllamaError` (như trước; thư viện `ollama` để lọt `httpx.TimeoutException`).
- **Đã sửa (18/12, nhánh `fix/ollama-stream-errors`):** `ChatOllama` luôn stream, và nhánh stream của thư viện `ollama` để lọt `httpx.ConnectError` thay vì đổi thành `ConnectionError`. Khi Ollama tắt giữa lúc tìm xong và lúc gọi chat, lỗi lọt ra người dùng không có `hint`. `ollama_errors` giờ bắt thêm `httpx.ConnectError`; test mới `test_connection_refused_while_chatting_says_how_to_start_it` chạy qua `ChatOllama` thật với `MockTransport`. Test cũ trong `tests/test_answer.py` không bắt được vì hàm giả tự ném `ConnectionError`.
- `NOT_FOUND in text` phân biệt hoa/thường: ở `gs_docx_07_ta_trinh_mua_sam-note` model viết "…, không tìm thấy thông tin này…" (chữ thường, có câu dẫn) nên bị tính `not_found=False`. Có từ trước, để lại cho phase sửa cách chấm.
- Kết quả eval dao động giữa các lần chạy dù `temperature: 0` (xem trên): so sánh hai lần chạy cần nhìn theo nhóm, không theo từng câu.
- LangSmith chỉ gửi trace khi đặt một trong `LANGSMITH_TRACING`, `LANGSMITH_TRACING_V2`, `LANGCHAIN_TRACING`, `LANGCHAIN_TRACING_V2` = `true`; dự án không đặt.

## Việc tiếp theo

1. Phase 2: đổi kho sang Qdrant server (Docker). Plan: `docs/superpowers/plans/2026-12-17-qdrant-store.md`.
2. Phase 3: sửa cách chấm (`answer_evidence`, so `NOT_FOUND` không phân biệt hoa/thường).
3. Phase 4–7: re-rank, lọc theo tài liệu (Self-query), multi-query/tóm tắt, LangGraph CRAG.
4. Sửa `learn/scripts/*.py` (gitignore) nếu còn dùng: `hybrid_search.py`, `streamlit_basics.py`, `index_pipeline.py`, `generation_basics.py` vẫn import `OllamaEmbedder`/`OllamaChat` đã xoá.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-17-langchain-phase1.md`: plan phase này.
- `docs/superpowers/plans/2026-12-17-qdrant-store.md`: plan Phase 2.
- `eval/reports/answers-2026-12-17-161009.jsonl` (mốc), `eval/reports/answers-2026-12-17-221347.jsonl` (Phase 1).
- `.lancedb/` (đã nạp lại bằng code mới), `.venvs/tessdata/`, `data/`.
