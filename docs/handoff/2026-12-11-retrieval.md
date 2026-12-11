# Handoff: Retrieval (11/12/2026)

`search(question, table, embedder)` tìm top-k `Chunk` cho một câu hỏi trong bảng LanceDB: mặc định hybrid (vector + full-text, trộn bằng RRF (Reciprocal Rank Fusion)), có `mode="vector"` để so. Task 5 của `docs/superpowers/plans/2026-12-04-mvp-rag-local.md`.

## Trạng thái

- `retrieval/search.py`: xong (`search`, `fts_safe`, `EmptyIndexError`, `TOP_K = 5`).
- Test: 8 test trong `tests/test_search.py`, toàn bộ 185 test xanh.
- Chạy thật trên kho 208 chunk: xong (mục Kết quả).
- Đã merge vào `main`.
- Chưa có CLI hỏi; gọi `search` từ Task 6 (`generation/answer.py`).

## Git

- Nhánh `feat/retrieval`, tách từ `main` tại `0251cdf feat(ingestion): add document indexing CLI`.
- Commit `feat(retrieval): add hybrid search` trên nhánh (gồm `retrieval/search.py`, `tests/test_search.py`, `docs/feature-map.md`, `handoff.md`, file này). Đã push nhánh, đã merge (fast-forward) vào `main`, đã push.

## Cách chạy

```bash
source .venv/bin/activate
python -m unittest tests.test_search          # 8 test, không cần Ollama
python -m unittest discover -s tests          # 185 test
```

Dùng trong code (cần Ollama chạy và kho đã nạp bằng `python -m ingestion.index`):

```python
from ingestion.embedding import OllamaEmbedder, ollama_client
from ingestion.settings import DB_PATH
from ingestion.store import open_table
from retrieval.search import search

chunks = search("Chính sách làm việc linh hoạt có hiệu lực từ ngày nào?", open_table(DB_PATH), OllamaEmbedder(ollama_client()))
```

Đã chạy đoạn trên (11/12/2026). Đo lại: `python learn/scripts/hybrid_search.py` (thư mục `learn/` không có trong git).

## Kiến trúc và file chính

```
search(question, table, embedder, top_k=5, mode="hybrid")
  mode không hợp lệ        → ValueError
  count_rows(table) == 0   → EmptyIndexError (trước khi gọi embedder)
  embedder.embed([question])[0]
  vector:  table.search(v, vector_column_name="vector").limit(top_k)
  hybrid:  table.search(query_type="hybrid", vector_column_name="vector", fts_columns="text")
             .vector(v).text(fts_safe(question)).rerank(RRFReranker()).limit(top_k)
  → [row_to_chunk(row) ...]
```

| File | Việc |
|---|---|
| `retrieval/search.py` | `search`, `fts_safe`, `EmptyIndexError`, `TOP_K`, `HYBRID`/`VECTOR` |
| `tests/test_search.py` | Embedder giả (mọi câu một vector), LanceDB thật trong thư mục tạm, vector chunk tăng dần theo hạng để không hoà điểm |

Hợp đồng cho Task 6:
- Trả `list[Chunk]` theo thứ tự liên quan giảm dần, tối đa `top_k`; không kèm điểm.
- `EmptyIndexError` message cố định `"Chưa có tài liệu nào để hỏi."` (`EMPTY_INDEX_MESSAGE`), hiện thẳng cho người dùng nên **không chứa lệnh**; CLI hỏi (Task 6) tự in thêm gợi ý `python -m ingestion.index` ra terminal; raise trước khi gọi Ollama, nên kho rỗng + Ollama tắt vẫn ra lỗi kho rỗng.
- `OllamaError` từ embedder không bị bắt, đi thẳng lên.
- Câu hỏi chỉ toàn dấu câu (`"?!"`) không raise: phía FTS rỗng, trả kết quả của phía vector (thường là rác; LLM nên trả `NOT_FOUND`). Câu hỏi rỗng `""` thì LanceDB raise `ValueError: Text query must be provided for hybrid search.`: UI bỏ qua câu rỗng (UI map U1).

## Kết quả test / đo

- `python -m unittest discover -s tests`: `Ran 185 tests ... OK`.
- RED đã thấy trước khi code: thiếu module; rồi `test_question_wrapped_in_quotes_does_not_raise` fail với `ValueError: Invalid input, position is not found but required for phrase queries` khi hybrid chưa dùng `fts_safe`.
- Chạy thật, kho 208 chunk (44 file), 221 câu (`eval/golden_questions.json` + `eval/sample_questions.json`), evidence@5 (top-5 chứa đủ bằng chứng, `eval/text_match.py`):

| mode | evidence@5 |
|---|---|
| vector | 184/221 |
| hybrid | 181/221 |

- "Chính sách làm việc linh hoạt có hiệu lực từ ngày nào?" → `#5, #6, #3, #11, #1`; đáp án ở `#3` (hạng 3; vector-only để ở hạng 1).
- `'"Ngày hiệu lực"'` (bọc ngoặc kép) → không lỗi, `#3` đứng đầu.
- Kho rỗng → `EmptyIndexError("Chưa có tài liệu nào để hỏi.")`.
- Số liệu không chứng minh hybrid tốt hơn vector: bộ câu sinh theo mẫu, luôn chứa tên tài liệu; hybrid thắng 3 câu, thua 6 câu (FTS nhiễu ở câu "Nội dung chính…", "…có lưu ý gì…"). Đo đầy đủ ở `learn/05-hybrid-search.md`.

## Quyết định đã chốt

- **Hybrid là mặc định** (spec): bảo hiểm cho mã số, tên riêng (QT-07); chấp nhận nhiễu ở câu chung chung. `mode="vector"` để so.
- **RRF, K = 60 mặc định**: điểm vector và BM25 khác thang, không cộng được. Đo K = 1/60/200: tập top-5 không đổi trên 221 câu.
- **`limit(top_k)` cũng là số ứng viên mỗi bên** (mã nguồn LanceDB 0.42.1: `sub_query_limit = limit + offset`). Đã thử lấy sâu rồi cắt 5: 5 → 181, 10 → 174, 20 → 163; giữ `limit(top_k)`. Đổi `TOP_K` phải đo lại.
- **Đã thử rồi bỏ (giảm nhiễu FTS)**: trọng số vector 2 : FTS 1 (= tắt FTS trá hình, top-5 luôn là top-5 vector); ngưỡng điểm BM25 (không tác dụng); bỏ chữ chung khỏi câu FTS (183, tốt nhất, nhưng danh sách chọn theo chính bộ câu đo, tiếng Việt cắt theo âm tiết) → để sau MVP, đo bằng câu hỏi thật.
- **`fts_safe` chỉ áp cho phía FTS**, vector nhận câu gốc. Chỉ câu bọc toàn bộ trong ngoặc kép làm LanceDB lỗi (phrase query, index không lưu vị trí); các ký tự khác đo đều chạy được. `fts_safe` không `.strip()`: câu toàn dấu câu thành khoảng trắng, không thành chuỗi rỗng.
- **Kho rỗng raise, không trả `[]`** (tranh luận 11/12): trả `[]` thì bước sau chỉ nói được "Không tìm thấy thông tin này trong tài liệu", là kết luận sai. Cách hiển thị thuộc UI: UI map sửa lại, kho rỗng là trạng thái trống (`st.info`, khoá ô hỏi, kiểm `count_rows` khi mở app), `EmptyIndexError` chỉ là lưới chặn cuối.
- `mode` không hợp lệ → `ValueError` (không âm thầm chạy hybrid).
- **Message kho rỗng không chứa lệnh** (người dùng yêu cầu 11/12): UI hiện message nguyên văn, người dùng thường không chạy lệnh terminal. Lệnh nạp chỉ in ở CLI hỏi (Task 6).

## Giới hạn đã biết

- Hybrid đẩy chunk đúng mà chỉ một phía tìm thấy xuống dưới chunk cả hai phía cùng thấy (đáp án vector #1 xuống hạng 3). `TOP_K` nhỏ hơn 3 dễ mất đáp án.
- FTS nhiễu với câu chung chung; câu không dấu cho FTS ra nhiễu (âm tiết trùng chữ khác), không rỗng.
- 23 câu `requires: ocr`: hybrid chỉ đạt 7; lỗi ở parse, retrieval không cứu được.
- Câu hỏi `""` raise `ValueError` của LanceDB.
- Không trả điểm số; cần cho debug/UI (U8) thì thêm sau.

## Việc tiếp theo

- Task 6: generation (`generation/answer.py` gọi `search`, bắt `EmptyIndexError`/`OllamaError` ở CLI hỏi).
- Task 6: áp luật "không lệnh trên UI" cho `OllamaError` (chốt 11/12): message tiếng Việt không lệnh, lệnh sửa vào `OllamaError.hint`, CLI nạp và CLI hỏi in `Cách sửa: <hint>`. Hiện `ingestion/embedding.py` vẫn để lệnh trong message (tiếng Anh).
- Sau MVP: stop word phía truy vấn FTS (có tách từ), đo bằng câu hỏi thật.

## File chỉ có trên máy

- `.lancedb/`: kho đã nạp, cần để chạy thật (`python -m ingestion.index`).
- `learn/05-hybrid-search.md`, `learn/scripts/hybrid_search.py`: bài học và số đo (gitignore).
- `docs/superpowers/specs/2026-12-04-ui-map.md`: UI map, đã sửa luật kho rỗng (U4, U5) ngày 11/12 (gitignore).
- `docs/superpowers/plans/2026-12-04-mvp-rag-local.md`: plan (gitignore).
