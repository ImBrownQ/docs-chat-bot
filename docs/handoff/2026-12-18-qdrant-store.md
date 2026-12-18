# Handoff: Chuyển kho sang Qdrant, Phase 2 (18/12/2026)

Đổi kho chunk và trạng thái file từ LanceDB sang Qdrant server chạy bằng Docker. Tìm hybrid giữ nguyên ý nghĩa: vector ngữ nghĩa + từ khoá BM25, trộn bằng RRF k = 60. Hợp đồng `answer_question(question, retriever, chat)`, `Chunk`, `FileStatus`, `EmptyIndexError` không đổi. Kèm sửa `requirements.lock` bị hỏng từ Phase 1.

## Trạng thái

- Docker: `docker-compose.yml`, `qdrant/qdrant:v1.15.5`, cổng `127.0.0.1:6333`, dữ liệu `.qdrant/` (gitignore), tắt thống kê: xong.
- Dependency `qdrant-client==1.15.1`, `langchain-qdrant==1.2.0`, `fastembed==0.10.0`; gỡ `lancedb` (và `lance-namespace`, `lance-namespace-urllib3-client`, `deprecation`), bỏ pin `pyarrow` (Streamlit vẫn cần, còn trong lock): xong.
- `requirements.lock` tạo lại sạch; test `TestLockFile` chặn lock hỏng: xong.
- `ServiceError` (lớp cha của `OllamaError`, `QdrantError`), `qdrant_errors()`, 7 chỗ bắt lỗi đổi sang `ServiceError`: xong.
- Kho chunk (`ingestion/store.py`), trạng thái file (`ingestion/file_status.py`), retriever (`retrieval/retriever.py`) trên Qdrant; xoá `retrieval/search.py`: xong.
- Khoá cache thêm `store.py`, `fastembed`, `SPARSE_MODEL`: xong.
- Nạp thật, eval đủ 231 câu, E2E, kiểm UI + `--force` chạy cùng lúc: xong.
- Commit, push, merge: xong (`c41e8ec`, merge fast-forward vào `main`, đã push).

## Git

- Nhánh `refactor/qdrant-store`, tách từ `main` tại `081451a`. Commit `c41e8ec refactor(ingestion): store chunks in Qdrant with client-side RRF`; nhánh đã push, đã merge fast-forward vào `main`, `main` đã push.
- File mới: `docker-compose.yml`, `ingestion/errors.py`, `ingestion/qdrant.py`, `tests/store_fakes.py`, `tests/test_qdrant.py`, `tests/test_qdrant_live.py`, file này.
- File xoá: `retrieval/search.py`, `tests/test_search.py`.

## Cách chạy

```bash
docker compose up -d qdrant                          # một lần; Docker Desktop phải đang chạy
source .venv/bin/activate
pip install -r requirements.lock
export TESSDATA_PREFIX=$PWD/.venvs/tessdata
python -m ingestion.index                            # kho Qdrant mới trống: nạp cả 44 file (~40 s); lần đầu tải Qdrant/bm25 về .venvs/fastembed/
python -m generation.ask "câu hỏi"
streamlit run ui/app.py
python -m unittest discover -s tests                 # không cần Docker, Ollama, mạng
RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v
RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload
python -m eval.answers                               # ~20 phút
```

Biến môi trường mới: `QDRANT_URL` (mặc định `http://localhost:6333`), `COLLECTION_PREFIX` (mặc định rỗng). `DB_PATH` đã bỏ.

## Kiến trúc và file chính

Luồng nạp: `index_file` → `embed_in_batches` (dense, Ollama) → `replace_source(table, chunks, vectors)`: kiểm số vector + số chiều → tạo collection nếu chưa có → tính BM25 từ `chunk.text` (`table.sparse_embedder`) → `upsert` điểm mới → xoá điểm cũ cùng `source` không có trong bản mới → `save_status` (`upsert` vào collection `files`).

Luồng hỏi: `ChunkRetriever.invoke` → `count_rows` (rỗng → `EmptyIndexError`, chưa gọi Ollama) → `QdrantVectorStore` DENSE `similarity_search(k=top_k)` + `QdrantVectorStore` SPARSE `similarity_search(k=top_k)` (trong `ollama_errors` + `qdrant_errors`) → `reciprocal_rank_fusion(k=60)` → `top_k` `Document`.

| File | Việc |
|---|---|
| `docker-compose.yml` | Service `qdrant` duy nhất |
| `ingestion/errors.py` | `ServiceError(message, hint)` |
| `ingestion/qdrant.py` | `build_client(url, transport)`, `QdrantError`, `qdrant_errors()` |
| `ingestion/store.py` | `Collection`, `open_chunks`, `replace_source`, `count_rows`, `list_sources`, `has_source`, `exists`, `point_id`, payload ↔ `Chunk` |
| `ingestion/file_status.py` | `open_files`, `save_status`, `load_statuses`, `find_status`, `cached_status`, `files_to_check` |
| `ingestion/embedding.py` | thêm `build_sparse_embedder()` (`FastEmbedSparse("Qdrant/bm25")`, cache `.venvs/fastembed/`) |
| `retrieval/retriever.py` | `ChunkRetriever`, `reciprocal_rank_fusion`, `RRF_K`, `TOP_K`, `EmptyIndexError` |
| `tests/store_fakes.py` | Qdrant trong RAM, `WordSparse` (BM25 giả), `QuestionEmbedder`, `unreachable_store` |

Hợp đồng bước sau phải giữ:
- `table` ở mọi nơi là `Collection(client, name, sparse_embedder, dimensions)`. Mở không gọi server; collection tạo ở lần ghi đầu; đọc khi chưa có collection coi như rỗng.
- Payload `{"page_content": text, "metadata": {chunk_id, source, title, heading_path, pages, element_kinds}}`: đúng định dạng `QdrantVectorStore` đọc, nên Self-query (`QdrantTranslator`) lọc được `metadata.source` (đã có payload index keyword).
- Vector tên `dense` và `sparse`; id điểm `uuid5(POINT_NAMESPACE, chunk_id)`.
- Lỗi dịch vụ: `ServiceError` có `hint`; UI chỉ hiện `str(error)`.

## Kết quả test / đo

- Sau bước dọn dẹp (gỡ `lancedb`, bỏ `DB_PATH`/`TABLE_NAME`, tạo lại lock): `python -m unittest discover -s tests`: 381 test OK, 9 skip (6 E2E, 3 `RUN_QDRANT`).
- `RUN_QDRANT=1 python -m unittest tests.test_qdrant_live`: 3 OK. BM25 thật giữ dấu: "ban giám đốc" ra "Ban giám đốc…", "giá bán" ra "Giá bán lẻ…", không ra "Cái bàn gỗ…". Câu chỉ có dấu câu ("?!"): BM25 thật cho vector rỗng, server không báo lỗi, vẫn trả đoạn từ nhánh vector (test giả `WordSparse` không bắt được ca này).
- `RUN_E2E=1 … tests.test_e2e tests.test_e2e_upload`: 6 OK sau bước dọn dẹp; một lần trước đó cũng 6 OK khi chạy **trong lúc** `python -m ingestion.index --force` nạp lại cả kho. Trong một lần `--force` khác, số điểm `chunks` luôn là 208 khi đo mỗi 5 s (không có lúc trống).
- Nạp thật: 44 file, 208 chunk, 0 lỗi (bằng LanceDB). Chạy lại: bỏ qua 44/44.
- **Chọn cách trộn** (script tạm, chỉ đo tìm kiếm, 220 câu có bằng chứng):

| Cách | Tìm ra |
|---|---|
| Chỉ vector | 184 |
| RRF của Qdrant (k = 2), 5 / 10 / 20 ứng viên mỗi nhánh | 175 / 176 / 176 |
| DBSF, 5 / 20 ứng viên | 177 / 164 |
| **RRF k = 60, 5 ứng viên (công thức LanceDB cũ, đã chọn)** | **182** |
| RRF k = 60, 20 ứng viên | 161 |

- **Eval đủ 231 câu** (`eval/reports/answers-2026-12-18-134605.jsonl`, so với mốc Phase 1 `answers-2026-12-17-221347.jsonl`):

| Số đo | Phase 1 (LanceDB) | Phase 2 (Qdrant) |
|---|---|---|
| tìm ra (trong tài liệu) | 181/221 | 182/221 (+2 câu, −1 câu) |
| đủ bằng chứng | 112/221 | 109/221 |
| ngoài tài liệu ra "không tìm thấy" | 10/10 | 10/10 |
| lỗi | 0 | 0 |
| giây TB / câu | 5,15 | 5,48 |

- Lần eval đầu với RRF có sẵn của Qdrant (k = 2): tìm ra 177/221 (`answers-2026-12-18-132310.jsonl`) → dẫn tới việc đổi sang RRF k = 60.
- **Vì sao "đủ bằng chứng" giảm 3:** nhánh vector của Qdrant trả top-5 giống hệt LanceDB ở 220/220 câu; nhánh từ khoá (BM25 của `fastembed`) khác FTS của LanceDB, nên top-5 sau khi trộn chỉ trùng tập hợp ở 79/220 câu. Trong 19 câu đổi "đủ bằng chứng" (8 lên, 11 xuống), 15 câu có top-5 khác LanceDB (đã so bằng code `main` chạy trên `.lancedb/` cũ); 4 câu còn lại cùng tập chunk, đổi do model dao động (như Phase 1).
- Số này **không** chứng minh BM25 mới tốt hơn hay kém hơn FTS cũ ở từng câu; chỉ chứng minh tỉ lệ tìm ra bằng chứng giữ nguyên. Cách chấm "đủ bằng chứng" còn lỗi đã biết (Phase 3 sửa).

## Quyết định đã chốt

- **Qdrant server bằng Docker, không chế độ local:** local khoá thư mục, UI và CLI nạp không mở cùng lúc được.
- **Trộn RRF phía client, k = 60**, hai `QdrantVectorStore` riêng (DENSE, SPARSE): RRF có sẵn của Qdrant 1.15 cố định k = 2, tụt 7 câu; thêm ứng viên hay DBSF không gỡ được (bảng trên). Không dùng `EnsembleRetriever` (`langchain-classic`) vì cùng công thức mà kéo thêm gói lớn cho ~10 dòng.
- **Ghi bằng `qdrant_client`, đọc bằng `QdrantVectorStore`:** giữ vector dense từ `embedding_text` (có heading) và BM25 từ `chunk.text`, như LanceDB cũ.
- **BM25 tính trong `replace_source`** (embedder sparse nằm trong `Collection`): như LanceDB tự dựng FTS trong `replace_source`, nên chữ ký và nơi gọi không đổi.
- **Upsert trước, xoá điểm cũ sau** (không xoá rồi thêm): UI không bao giờ thấy file trống.
- **Mở lười:** `open_chunks`/`open_files` không gọi server, để Qdrant tắt thì CLI/UI báo `QdrantError` có cách sửa thay vì traceback. Hệ quả: mỗi đọc/ghi hỏi `collection_exists` một lần (rẻ, cùng máy).
- **`validate_collection_config=False`:** bật thì `QdrantVectorStore` gọi Ollama embed "dummy_text" mỗi lần dựng.
- **`check_compatibility=False`:** client không hỏi version server mỗi lần mở; phiên bản đã pin cùng nhánh 1.15.
- **Test lỗi đi qua client thật** (`QdrantClient` + `httpx.MockTransport`), theo bài học từ lỗi stream của Phase 1. Qdrant báo mọi lỗi mạng bằng `ResponseHandlingException` (lỗi gốc ở `.source`): chỉ `httpx.ConnectError` mới được báo "Không kết nối được Qdrant." + `hint`; timeout báo khác, không `hint`.
- **Cache model BM25 ở `.venvs/fastembed/`:** mặc định của `fastembed` là thư mục tạm, mất sau khi khởi động lại máy.
- **`requirements.lock` hỏng ở `main`** (Phase 1): `grep` bị rtk viết lại, chèn dòng "2 matches in 1 files:" vào lock. Tạo lại bằng `/usr/bin/grep`; `TestLockFile` kiểm mọi dòng là `tên==phiên bản` và mọi gói pin trong `pyproject.toml` có trong lock.

## Giới hạn đã biết

- Nhánh từ khoá khác FTS cũ: top-5 hybrid khác LanceDB ở 141/220 câu; "đủ bằng chứng" 109 so với 112. Chưa thử tinh chỉnh BM25 (`fastembed` mặc định stemmer và stopword tiếng Anh, `avg_len` 256).
- Chỉ vector (184/220) cao hơn hybrid (182/220). Khoảng cách này **có từ trước Phase 2**: nhánh vector của Qdrant trùng hệt LanceDB ở 220/220 câu, nên LanceDB chỉ vector cũng 184, hybrid LanceDB 181. Chưa đọc tay vì sao.
- Hai bên cùng tạo collection lần đầu đúng một lúc (UI tải lên và CLI nạp trên server trống) có thể làm một bên lỗi `QdrantError` (`ponytail:` trong `store.py`).
- `langchain-qdrant` 1.2.0 giới hạn `qdrant-client<1.16`: chưa nâng được server/client lên 1.16+ (RRF k chỉnh được từ 1.16).
- Qdrant trong RAM (test) in cảnh báo "Payload indexes have no effect" một lần mỗi lượt test.
- Lần nạp đầu cần mạng để tải `Qdrant/bm25`; lỗi tải chưa đổi thành thông báo riêng.
- Thư mục `.lancedb/` cũ vẫn trên máy (chưa xoá, để so sánh nếu cần).

## Việc tiếp theo

1. Phase 3: sửa cách chấm (`answer_evidence`, `NOT_FOUND` không phân biệt hoa/thường), rồi đo lại "đủ bằng chứng".
2. Thí nghiệm BM25: `disable_stemmer`, tách từ, `avg_len` thật; so với 182/220.
3. Phase 4–7: re-rank, Self-query (`QdrantTranslator` trên `metadata.source`), multi-query/tóm tắt, LangGraph.
4. Xoá `.lancedb/` khi không cần so nữa.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-17-qdrant-store.md`: plan phase này.
- `eval/reports/answers-2026-12-18-132310.jsonl` (RRF k = 2), `eval/reports/answers-2026-12-18-134605.jsonl` (RRF k = 60, kết quả chính thức), `eval/reports/answers-2026-12-17-221347.jsonl` (mốc Phase 1).
- `.qdrant/` (kho Qdrant), `.venvs/fastembed/` (model BM25), `.lancedb/` (kho cũ), `.venvs/tessdata/`, `data/`.
