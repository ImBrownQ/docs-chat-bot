# Handoff: Trạng thái nạp file (U11) + cache hash (17/12/2026)

Mỗi lần nạp, kết quả của từng file (thành công, có cảnh báo, lỗi đọc, không ra chữ) được lưu vào bảng `files` trong `.lancedb/`. Bảng này dùng cho hai việc:

- **UI:** thanh bên hiện "N file cần kiểm tra" kèm danh sách file và lý do (U11).
- **CLI nạp:** bỏ qua file có nội dung và pipeline không đổi kể từ lần nạp thành công gần nhất. Cờ `--force` để nạp lại tất cả.

## Trạng thái

- Bảng `files` (`ingestion/file_status.py`): xong.
- Khoá cache (`ingestion/fingerprint.py`, `model_digest` trong `ingestion/ollama.py`): xong.
- CLI `ingestion.index` (ghi trạng thái, bỏ qua file không đổi, `--force`): xong.
- Cảnh báo trên thanh bên (`ui/file_warnings.py`): xong.
- Chạy thật trên bản sao kho: xong.
- Chưa làm (ngoài phạm vi):
  - Dọn file đã xoá khỏi đĩa (`--prune`).
  - Nhận ra file đổi tên.

## Git

- Nhánh `feat/index-status`, tách từ `main` tại `750a22e`. Không chứa plan eval (nhánh `feat/answer-eval` riêng).
- Một commit `feat(ingestion): record indexing status per file and skip unchanged files`. Đã rebase lên `main`, merge fast-forward và push (17/12/2026).
- Làm trong git worktree ở thư mục scratchpad; worktree đã gỡ sau khi commit.

## Cách chạy

```bash
source .venv/bin/activate
export TESSDATA_PREFIX=/thu/muc/tessdata
python -m ingestion.index             # file không đổi in "= <file>: không đổi, bỏ qua"
python -m ingestion.index --force     # nạp lại tất cả (sau khi đổi Tesseract, vie.traineddata)
streamlit run ui/app.py               # thanh bên: "N file cần kiểm tra"
python -m unittest tests.test_index tests.test_file_status tests.test_fingerprint tests.test_ollama tests.test_file_warnings tests.test_chat_page
```

Kho tạo trước bản này chưa có bảng `files`, nên lần nạp đầu sau khi cập nhật sẽ nạp lại mọi file.

## Kiến trúc và file chính

Luồng `python -m ingestion.index`:

1. `main` lấy digest model embed (`model_digest`, Ollama `/api/tags`) rồi tính `pipeline_key`. Ollama tắt thì dừng với mã 1, trước khi dựng converter.
2. `run` gọi `index_and_record` cho từng file:
   - `source_name` → `content_hash`.
   - Nếu không có `--force`, **và** `cached_status` khớp, **và** bảng `chunks` còn hàng của file (`has_source`) → bỏ qua.
   - Ngược lại → `index_file` → `record` (ghi hàng `files` **sau** `replace_source`).

| File | Việc |
|---|---|
| `ingestion/file_status.py` | `FileStatus`, `open_files_table`, `save_status` (`merge_insert`, một commit), `load_statuses`, `cached_status`, `files_to_check` |
| `ingestion/fingerprint.py` | `content_hash` (sha256 nội dung), `pipeline_files`, `package_versions`, `pipeline_key` |
| `ingestion/ollama.py` | `model_digest` (tên không có tag hiểu là `:latest`); `connection_error`, `missing_model_error` dùng chung với `post_json` |
| `ingestion/store.py` | `connect` (dùng chung cho hai bảng), `has_source` |
| `ingestion/index.py` | `index_and_record`, `record`, `status_of`, `hash_or_empty`, `parse_arguments` (`--force`) |
| `ui/file_warnings.py` | `render_file_warnings`, `describe` |
| `ui/chat_page.py`, `ui/app.py` | `render_page(table, files_table, embedder, chat, log_path)`; app giữ bảng `files` bằng `cache_resource` |

**Hợp đồng:**

- **Một hàng `files` cho mỗi `source`.** `status` là một trong:
  - `ok`;
  - `warning`: đã nạp nhưng parser có cảnh báo;
  - `parse_error`: không đọc được file;
  - `no_text`: không ra chữ.

  Với `parse_error` và `no_text`, kho giữ bản cũ của file. `in_store` cho biết bảng `chunks` có hàng của file hay không. `content_hash` và `pipeline_key` chỉ được ghi khi nạp thành công.
- **Bỏ qua một file** chỉ khi: `status` là `ok`/`warning`, hash khác rỗng và trùng, khoá pipeline trùng, và `chunks` còn hàng của file.
- **`pipeline_key`** là sha256 của:
  - đường dẫn tương đối và nội dung các file `ingestion/documents/*.py`, `chunking.py`, `embedding.py`, `models.py`, `text_cleaning.py`;
  - phiên bản `docling`, `docling-core`, `docling-parse`, `docling-ibm-models`, `pypdfium2`;
  - `EMBED_MODEL`, digest model, `EMBED_DIMENSIONS`.
- **UI:** `files_to_check` trả mọi hàng có `status != ok`, sắp theo `source`. Mỗi hàng hiện một dòng: tên file, tình trạng, lý do hoặc cảnh báo, và "đang dùng bản cũ" / "chưa có trong kho" / "đã nạp".

## Kết quả test / đo

- `python -m unittest discover -s tests` (trong worktree): 294 test, 4 skip. Có 1 lỗi giả: `test_feature_map` không thấy `docs/superpowers/plans/2026-12-04-mvp-rag-local.md`, file bị gitignore nên không có trong worktree.
- Chạy thật trên **bản sao** `.lancedb/` và `data/` (44 file), ngày 17/12/2026:

| Lần | Kết quả | Thời gian |
|---|---|---|
| 1 (kho cũ, chưa có `files`) | 44 file, 208 chunk, 0 lỗi, 0 bỏ qua | 37,8 s |
| 2 | 0 chunk, 44 bỏ qua | 3,5 s |

- 3,5 s còn lại gần như là import (1,9 s). Dựng converter Docling chỉ 0,28 s, nên không cần dựng "khi cần".
- Thêm `data/hong.pdf` (không phải PDF) → mã thoát 2, hàng `parse_error`, `in_store=False`.
- App thật (Playwright): thanh bên hiện "2 file cần kiểm tra":
  - `hong.pdf`: "chưa có trong kho";
  - `chinh_sach_lam_viec_linh_hoat_2026.pdf`: cảnh báo thật của Docling ("6 of 8 pdf cells … dropped from the table"), "đã nạp".
- `RUN_E2E=1 python -m unittest tests.test_e2e`: 4/4 OK, trên bản sao kho.
- Chưa thử: hai process (UI đọc, CLI ghi) cùng lúc trên kho thật.

## Quyết định đã chốt

Thiết kế ban đầu lấy từ `learn/04-index-cli.md` mục "Cache hash" (gitignore):

- **Bảng riêng `files`, không thêm cột vào `chunks`.** File ra 0 chunk thì không có hàng chunk nào để giữ trạng thái.
- **Ghi hàng `files` sau `replace_source`.** Nếu sập giữa chừng, lần sau chỉ nạp lại thừa (vô hại). Ghi trước thì chunk cũ nằm mãi mà không ai biết.
- **Chỉ cache khi thành công.** Lỗi có thể do môi trường (Ollama, tessdata); sửa xong phải được thử lại.
- **Khoá suy ra lúc chạy, không tăng phiên bản bằng tay.** Không bị quên khi sửa code chưa commit, khi nâng thư viện hay khi `ollama pull`.
- **Không so `mtime` trước khi băm.** Băm cả `data/` chỉ mất khoảng 9 ms.

Thêm sau review:

- **Bỏ qua chỉ khi bảng `chunks` còn hàng của file.** Lỗi quan trọng nhất review tìm ra. Nếu `--force` chết giữa `delete` và `add`, hoặc bảng `chunks` bị dựng lại, file sẽ bị bỏ qua mãi mà không có chunk nào.
- **Thêm `docling-parse`, `docling-ibm-models`, `pypdfium2` vào khoá.** Ba gói này đổi kết quả đọc PDF, và `pypdfium2` quyết định cảnh báo trang trống.
- **Băm đường dẫn tương đối thay vì tên file.** Tránh hai file cùng tên ở hai thư mục.
- **`save_status` dùng `merge_insert`.** Một commit; UI không thấy khoảnh khắc hàng bị xoá.
- **Hash rỗng (không đọc được file) không bao giờ khớp cache.**
- **Đặt tên module là `fingerprint.py` thay vì `pipeline_key.py` như plan.** Module chứa cả hash nội dung lẫn khoá pipeline.

## Giới hạn đã biết

- **Hàng của file đã xoá hoặc đổi tên nằm lại mãi.** File lỗi rồi bị xoá vẫn hiện trong "N file cần kiểm tra". Chunk của file đã xoá cũng nằm lại, nhưng vấn đề đó có từ trước.
- **UI tạo bảng `files` rỗng nếu kho chưa có.** Một lần ghi từ process vốn chỉ đọc; review đánh giá chấp nhận được.
- **Khoá không gồm Tesseract, `vie.traineddata` và trọng số model trong cache Hugging Face.** Đổi mấy thứ này phải chạy `--force`.
- **`reason` của `parse_error` lặp tên file**, vì thông báo của parser đã có tên file ở đầu.
- **`ingestion/index.py` đã 197 dòng.** Tính năng sau nên tách phần ghi trạng thái ra module riêng.

## Việc tiếp theo

1. `--prune` (hoặc UI chỉ hiện file còn trên đĩa) cho file đã xoá. Cẩn thận rủi ro xoá nhầm, đã ghi trong `learn/04`.
2. U7 (tải lên) dùng `index_and_record` để báo kết quả từng file.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-17-index-status-cache.md`: plan (gitignore).
- `learn/04-index-cli.md`: thiết kế cache gốc (gitignore); các quyết định chính đã chép vào mục trên.
- `data/`, `.lancedb/`: kho thật **chưa** được nạp bằng bản này; lần nạp đầu sẽ tạo bảng `files` và nạp lại tất cả.
