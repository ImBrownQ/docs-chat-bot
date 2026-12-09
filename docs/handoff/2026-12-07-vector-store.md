# Handoff: Lưu trữ vector LanceDB (07/12/2026)

Lưu `Chunk` cùng vector vào bảng LanceDB `chunks` trên đĩa, nạp lại một file thì thay chứ không cộng dồn, dựng full-text index giữ dấu tiếng Việt. Phạm vi: Task 3 của plan MVP RAG; chưa có CLI nạp (Task 4), chưa có tìm kiếm (Task 5).

## Trạng thái

| Phần | Trạng thái |
|---|---|
| `open_table`: tạo bảng nếu chưa có, mở nếu đã có; schema 7 trường `Chunk` + `vector` float32 cố định chiều | Xong |
| `replace_source`: xoá hàng cùng `source` (escape `'`), thêm hàng mới, dựng lại FTS | Xong |
| `rebuild_text_index`: FTS trên `text`, giữ dấu, không stem, không stop word | Xong |
| `row_to_chunk`, `count_rows`, `list_sources` | Xong |
| Khai báo `lancedb==0.42.1`, `pyarrow==26.0.1`; cập nhật `requirements.lock` | Xong |
| Dọn phiên bản cũ (`optimize`) | Chưa làm (cố ý, xem Giới hạn) |

## Git

- Nhánh `feat/vector-store`, tách từ `main` tại `ea6eb1d`.
- Commit `feat(ingestion): add LanceDB vector store` gồm `.gitignore` (thêm `.lancedb/`), `docs/feature-map.md`, `ingestion/settings.py`, `pyproject.toml`, `requirements.lock`, `ingestion/store.py`, `tests/test_store.py`, file handoff này, `handoff.md`.
- Đã push nhánh `feat/vector-store`; đã merge (fast-forward) vào `main` và push.

## Cách chạy

```bash
source .venv/bin/activate
pip install -r requirements.lock                 # thêm lancedb, pyarrow, lance-namespace, deprecation
python -m unittest tests.test_store -v           # LanceDB thật trong thư mục tạm, không cần Ollama
python -m unittest discover -s tests
```

```python
from ingestion.settings import DB_PATH
from ingestion.store import open_table, replace_source, count_rows

table = open_table(DB_PATH)                      # thư mục .lancedb/
replace_source(table, chunks, vectors)           # vectors = OllamaEmbedder(...).embed([embedding_text(c) for c in chunks])
```

CLI nạp tài liệu là Task 4, chưa có.

## Kiến trúc và file chính

```
chunks + vectors ─> replace_source
                     ├─ len khác nhau → ValueError
                     ├─ rỗng → không làm gì
                     ├─ dựng bảng Arrow theo schema (vector sai chiều → ValueError, chưa xoá gì)
                     ├─ delete "source = '<escape ' thành ''>'" cho từng source
                     ├─ add (Chunk → hàng: tuple → list)
                     └─ rebuild_text_index: create_index("text", config=FTS(...), replace=True)
hàng (to_arrow / search) ─> row_to_chunk ─> Chunk (list → tuple; bỏ vector, _distance, _score...)
```

| File | Việc |
|---|---|
| `ingestion/store.py` | `chunk_schema`, `open_table`, `replace_source`, `rebuild_text_index`, `row_to_chunk`, `count_rows`, `list_sources` |
| `ingestion/settings.py` | Thêm `DB_PATH = ".lancedb"`, `TABLE_NAME = "chunks"`, `EMBED_DIMENSIONS = 1024` |
| `tests/test_store.py` | 10 test, bảng thật trong `tempfile.TemporaryDirectory()`, vector 4 chiều |

Hợp đồng cho bước sau (Task 4 nạp, Task 5 tìm):
- Cột: `chunk_id`, `source`, `title`, `heading_path` (`list<string>`), `text`, `pages` (`list<int32>`), `element_kinds` (`list<string>`), `vector` (`fixed_size_list<float32>[1024]`). Vector sai số chiều bị LanceDB từ chối (`Cannot cast to FixedSizeList(1024)`).
- `replace_source` thay **theo file** (`source`), không theo `chunk_id`: file có ít chunk hơn lần trước thì chunk thừa cũng mất.
- `delete` và `add` là hai lệnh riêng, không phải giao dịch. Task 4 phải parse + embed **xong** rồi mới gọi `replace_source`, để Ollama lỗi không làm mất file cũ khỏi kho.
- Tìm vector: metric mặc định `l2`; `_distance` càng nhỏ càng gần, bằng `2 − 2·cos` vì vector đã chuẩn hoá. `cosine`/`dot` cho cùng thứ hạng.
- FTS: tokenizer `simple` tách ở dấu câu, nên `QT-07` thành `qt` hoặc `07`; chunk QT-07 lên đầu, QT-08 vẫn có mặt.
- `row_to_chunk` nhận cả hàng kết quả tìm kiếm (thừa cột thì bỏ qua).

## Kết quả test / đo

Chạy ngày 07/12/2026 trên macOS:
- `python -m unittest tests.test_store -v`: 10 test OK. Kiểm thử đột biến: bỏ escape → `test_source_with_quote` lỗi; `ascii_folding=True` → `test_text_index_keeps_diacritics` fail; bỏ bước delete → 3 test fail.
- `python -m unittest discover -s tests`: 159 test OK.
- `python -m unittest tests.test_licenses tests.test_dependencies`: 5 test OK.
- Chạy thật `chinh_sach_lam_viec_linh_hoat_2026.pdf` (15 chunk, vector `bge-m3`, thư mục tạm): nạp 2 lần (mở lại bảng) → 15 hàng; `list_sources` → 1 file; vector "Mất laptop thì báo ai?" → #10, #7, #12; FTS `mất` → #10; đọc lại 15 `Chunk` bằng đúng bản gốc.
- Đo cho bài học (`learn/scripts/lancedb_basics.py`): flat search 1 000 / 10 000 / 100 000 hàng = 3 / 17 / 123 ms mỗi câu; nạp lại 5 lần làm thư mục bảng từ 70 KB lên 420 KB, `optimize` đưa về 69 KB.

Số liệu này **không** chứng minh: tìm kiếm hybrid chạy đúng (Task 5); nạp cả `data/` ổn (Task 4); FTS tốt với câu hỏi gõ không dấu (không khớp, xem Giới hạn).

## Quyết định đã chốt

- **LanceDB nhúng, không server**; schema pyarrow khai báo tường minh để cột vector cố định chiều.
- **Không tạo index vector** (IVF-PQ, HNSW): flat search 100k hàng ~123 ms, kho dự án nhỏ hơn nhiều; index vector là tìm xấp xỉ.
- **`ascii_folding=False`, `stem=False`, `remove_stop_words=False`:** cấu hình mặc định của LanceDB làm `bán` khớp cả `bàn`, `ban` (đã đo); stem và stop word là của tiếng Anh.
- **`table.create_index("text", config=FTS(...), replace=True)` với tên cột ở vị trí đầu:** `create_fts_index` bị deprecated từ 0.25.0; dạng keyword `vector_column_name="text"` lỗi (`Field path l2 not found`) vì tham số đầu của bản sync là `metric`.
- **Escape `'` thành `''` trong bộ lọc delete:** không escape thì `o'neil.pdf` lỗi cú pháp; tên file `x' OR '1'='1` xoá sạch bảng (đã đo: 15 → 0).
- **Dựng lại FTS sau mỗi `replace_source`:** không phải để thấy hàng mới (LanceDB tự quét phần chưa index, hàng đã xoá cũng không bị trả về; đã đo) mà để nhanh và thống kê BM25 đúng.
- **`list_sources` đọc cột qua `to_arrow()`**, không qua query builder `table.search()`: đọc thẳng dữ liệu bảng, không cần nghĩ tới tham số của query (thử `table.search()` trên 15 hàng vẫn trả đủ 15).
- **Kiểm `len(chunks) == len(vectors)`** (thêm ngoài plan): `zip` thường cắt im lặng khi lệch.
- **Chuyển hàng sang bảng Arrow theo schema trước khi `delete`** (thêm ngoài plan): trước đó vector sai chiều làm xoá hàng cũ rồi mới lỗi, file mất khỏi kho; `test_wrong_dimension_keeps_old_rows` đã đỏ (0 != 1) trước khi sửa.
- **Thêm test mở lại bảng** (ngoài plan): Task 4 "chạy lần hai không đổi số hàng" dựa vào `exist_ok=True`.
- **Khai báo `pyarrow==26.0.1`:** `store.py` import trực tiếp. `requirements.lock` không đưa `onnxruntime`, `flatbuffers`, `protobuf` vào: có trong venv từ 02/12, không gói nào của dự án cần (`pip show` → `Required-by` rỗng).

## Giới hạn đã biết

- Không dọn phiên bản cũ: mỗi lần nạp lại một file thêm vài chục KB tới khi gọi `table.optimize(...)`.
- `delete` + `add` không nguyên tử: lỗi giữa hai lệnh làm file biến khỏi kho tới lần nạp sau.
- FTS khớp đúng dấu: câu hỏi gõ không dấu không khớp từ khoá; chỉ còn vector search.
- Không lưu tên model embedding trong bảng: đổi model cùng 1024 chiều không bị phát hiện (phải xoá `.lancedb/` và nạp lại).
- Nạp lại một file mà lần này ra 0 chunk: `replace_source` thoát sớm vì không có `source` để xoá → hàng cũ của file vẫn còn. Task 4 `index_file` cần xoá theo đường dẫn khi danh sách chunk rỗng.
- `list_sources` đọc cả bảng (kể cả vector) vào bộ nhớ; ổn với vài nghìn chunk.

## Việc tiếp theo

1. Commit trên `feat/vector-store`, merge vào `main` khi người dùng duyệt.
2. Task 4 `ingestion/index.py`: CLI nạp tài liệu, embed xong mới `replace_source`, file lỗi in `!!!` rồi nạp tiếp; xử lý file ra 0 chunk (xem Giới hạn).

## File chỉ có trên máy

| Đường dẫn | Nội dung |
|---|---|
| `docs/superpowers/plans/2026-12-04-mvp-rag-local.md`, `docs/superpowers/specs/2026-12-04-mvp-rag-local-design.md` | Plan và spec MVP (gitignore) |
| `learn/03-lancedb.md`, `learn/scripts/lancedb_basics.py` | Bài học LanceDB và script đo (gitignore) |
| `.lancedb/` | Kho dữ liệu khi chạy thật (gitignore, Task 4 tạo) |
| Model `bge-m3` trong Ollama | Cần để tạo vector thật |
