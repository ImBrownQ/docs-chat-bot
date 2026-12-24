# Handoff: Lint, kiểm tra kiểu, CI và developer experience (24/12/2026)

Thêm Ruff, ty và GitHub Actions để bắt lỗi tên chưa định nghĩa, import thừa và lỗi kiểu cơ bản trước khi merge; sửa 67 lỗi Ruff và 2 chẩn đoán ty có sẵn. Cùng issue #2: bắt buộc callback chuyển trang, dùng chung hàng bảng/hằng chữ của báo cáo giữa trang và Word, dọn code thừa, gom tham số nạp, tách file quá dài, gom quy ước vào `CLAUDE.md`, cập nhật README và tắt cảnh báo `ScriptRunContext` lặp lại trong test.

## Trạng thái

- Ruff: xong — cấu hình trong `pyproject.toml`, `ruff==0.17.8` pin ở extra `dev` và `requirements.lock`, sửa hết 67 lỗi (còn 0).
- CI: xong file `.github/workflows/ci.yml` với hai job `lint` và `test`; CI GitHub Actions đã chạy xanh trên PR #4 (run `51526996531`: `lint` 6s, `test` 2m52s, cài được `requirements.lock` trên Linux); chưa bật required status checks trong branch protection (chờ PR này và #1 merge để workflow có trên `main`).
- ty: xong — `ty==1.5.0` pin ở extra `dev` và `requirements.lock`, chạy trong job `test`, sửa 2 chẩn đoán (`ui/app.py:41` và `retrieval/retriever.py:49`). Chưa thêm type dần ở biên module.
- Dependencies: đã khai báo `docling-core==2.109.0` và `pydantic==2.14.4` là dependency trực tiếp; đã kiểm tra advisory Pillow, chưa có bản vá nên giữ `pillow==13.0.0`.
- Callback chuyển trang: xong — `render_chat`, `render_library`, `render_report`, `render_start_screen`, `render_exchange`, `render_new_exchange` bắt buộc callback (không mặc định `None`), test truyền hàm giả; `tests/test_app.py` kiểm chữ ký.
- Báo cáo dùng chung: xong — hằng chữ ở `generation/report/models.py`, hàng bảng ở `generation/report/table.py` dùng cho cả markdown và Word; bỏ `source_cell`.
- Dọn code: xong — bỏ `RATING_KEY_PREFIX`, `SUMMARY_CARD`, `REPORT_CARD`, `set_selected_sources`, import `friendly_label`; đổi hàm component `pinned_charts` thành `pinned_report_charts`; `IndexJob`/`FileRecord` gom tham số `run`/`index_and_record`/`record`; tách `ingestion/indexing.py` khỏi `ingestion/index.py` và `ui/services/api_types.py` khỏi `ui/services/api_client.py`.
- Docs và test: xong — quy ước project chỉ nằm ở `CLAUDE.md`, `AGENTS.md` trỏ tới; thêm lệnh chạy/test vào `CLAUDE.md`; README đổi 👍/👎 thành "Hữu ích"/"Chưa đúng"; `tests/__init__.py` lọc cảnh báo `missing ScriptRunContext` của AppTest (còn 0 cảnh báo).

## Git

Nhánh `chore/static-analysis`, tách từ `feat/friendly-ui` tại `6250679`; commit `chore(ci): add Ruff, ty and CI checks`, đã push và mở PR #4 vào `feat/friendly-ui`; CI xanh. Phần developer experience của issue #2 nằm ở nhánh `chore/dev-experience` xếp trên `chore/static-analysis`, mở PR riêng vào `chore/static-analysis`.

## Cách chạy

```bash
source .venv/bin/activate
pip install -r requirements.lock                    # đã gồm ruff, ty, dependency chạy
pip install -e . --no-deps
ruff check .                                        # lint
ty check ingestion retrieval generation ui          # kiểm tra kiểu
python -m unittest discover -s tests                # test
```

CI ở `.github/workflows/ci.yml` chạy `lint` (chỉ cài `ruff==0.17.8` rồi `ruff check .`) và `test` (cài `requirements.lock`, `pip install -e . --no-deps`, unittest rồi `ty check ingestion retrieval generation ui`) trên mọi pull request và push vào `main`.

## Kiến trúc và file chính

- `pyproject.toml`: thêm `docling-core==2.109.0`, `pydantic==2.14.4` vào dependency; extra `dev = ["ruff==0.17.8", "ty==1.5.0"]`; `[tool.ruff]` (`target-version = "py313"`, `line-length = 120`) và `[tool.ruff.lint]` (`select = ["F", "E", "W", "I", "B", "UP", "C90", "PLE"]`).
- `requirements.lock`: thêm `ruff==0.17.8`, `ty==1.5.0`; giữ các dòng marker Windows (`colorama`, `pywin32`) thêm tay như trước.
- `.github/workflows/ci.yml`: job `lint` và job `test` trên `ubuntu-latest`, Python 3.13.
- `README.md`, `CLAUDE.md`: ghi lệnh lint và kiểm tra kiểu.
- `docs/feature-map.md`: thêm mục lint/CI và `tests/test_app.py`; bỏ đường dẫn `docs/superpowers/...` (chỉ có trên máy) để `tests/test_feature_map.py` xanh trên checkout sạch.
- `ui/app.py`: `library_view` truyền `open_report` thay cho tên chưa định nghĩa `on_report`.
- `retrieval/retriever.py`: chú kiểu `scores: dict[str, float]`, `documents: dict[str, Document]` và đổi `key=scores.get` thành `key=scores.__getitem__` để ty hiểu kiểu.
- Các file sửa theo Ruff: sắp xếp import, bỏ import thừa (`tempfile`, `DIMENSIONS`, `Document`, `friendly_label`), escape ký tự vô hình `\u200b`, thêm `strict=True` cho `zip`, ngắt dòng quá 120 ký tự.
- `generation/report/models.py`, `generation/report/table.py`, `ui/components/report/table.py`, `generation/report/word.py`: hằng chữ và thứ tự ô bảng chỉ định nghĩa một lần; trang Báo cáo và file Word dùng chung `table_headers`/`table_rows`/`row_name`.
- `ingestion/index.py` (CLI) và `ingestion/indexing.py` (thân nạp, `IndexJob`, `FileRecord`); `ui/services/api_client.py` và `ui/services/api_types.py` (`Exchange`, `DocumentRow`, `UploadBusyError`).
- `ui/views/*`, `ui/components/*`: callback chuyển trang bắt buộc, không còn guard `if callback is not None`; test truyền callback giả.
- `CLAUDE.md`, `AGENTS.md`, `README.md`: một nơi giữ quy ước project; lệnh chạy/test; nút "Hữu ích"/"Chưa đúng".
- `tests/__init__.py`: filter bỏ cảnh báo `missing ScriptRunContext` của Streamlit khi AppTest chạy.
- `tests/test_app.py`: dựng `library_view`, `chat_view`, `report_view` bằng `AppTest`; test `library_view` bắt lại lỗi `on_report` và kiểm callback chuyển trang bắt buộc.

## Kết quả test / đo

- `ruff check .`: `All checks passed!` (trước khi sửa: 67 lỗi với cùng bộ luật).
- `ty check ingestion retrieval generation ui`: `All checks passed!` (trước khi sửa: 2 chẩn đoán, `on_report` và `sorted` key ở `retrieval/retriever.py:49`).
- `python -m unittest discover -s tests`: `Ran 645 tests ... OK (skipped=15)`, 0 cảnh báo `ScriptRunContext`, gồm `tests/test_feature_map.py`, `tests/test_dependencies.py`, `tests/test_app.py`.
- CI GitHub Actions trên PR #4 (run `51526996531`): `lint` xanh (6s); `test` xanh (2m52s), `pip install -r requirements.lock` cài được trên runner Ubuntu Linux, unittest và `ty check` xanh.
- `uv pip install --dry-run --python .venv/bin/python --python-platform x86_64-unknown-linux-gnu -r requirements.lock`: phân giải được toàn bộ lock cho Linux.
- Pillow: OSV tra `CVE-2026-137940` (GHSA-rr9w-vmjp-9cg9, ImageMath chia/lấy dư mode `I` với `-1`), ảnh hưởng mọi bản `<= 13.0.0`; PyPI lúc kiểm tra (24/12/2026) mới nhất cũng là `13.0.0`, chưa có bản sửa. Dự án chỉ dùng `PIL.Image.new` tạo ảnh trắng thử Tesseract (`ingestion/documents/converter.py`), không gọi `ImageMath`; rủi ro thấp, chờ bản vá.

## Quyết định đã chốt

- Giữ đúng danh sách luật Ruff ở issue (`F`, `E`, `W`, `I`, `B`, `UP`, `C90`, `PLE`) thay vì luật mặc định rộng hơn; không thêm `ruff format` lúc này (sẽ đổi nhiều file, chờ issue #1 merge).
- Sửa lỗi có sẵn thay vì nới luật: tên `on_report` thành `open_report`; các `zip` thêm `strict=True`.
- Callback chuyển trang là tham số bắt buộc thay vì mặc định `None`: nút quên nối callback sẽ lộ lỗi ngay thay vì im lặng không làm gì.
- Hàng bảng báo cáo và hằng chữ đặt ở `generation/report` để cả view và Word dùng chung, không để view phụ thuộc Word hay ngược lại.
- Quy ước project gom về `CLAUDE.md`; `AGENTS.md` chỉ trỏ sang để hai file không trôi khỏi nhau.
- Tắt cảnh báo `ScriptRunContext` bằng logging filter trong `tests/__init__.py`, không đổi cấu hình Streamlit của app.
- Khai báo `docling-core` và `pydantic` thay vì bỏ import trực tiếp, vì dự án dùng kiểu Docling và Pydantic thật.
- Giữ `ty check` cho bốn gói `ingestion`, `retrieval`, `generation`, `ui` như issue; `eval/` chưa đưa vào vì có dependency tuỳ chọn.
- `tests/test_app.py` thêm để kiểm nối callback ở `ui/app.py` (lỗi `on_report` trước đây chỉ lộ khi mở trang Tài liệu).

## Giới hạn đã biết

- Branch protection chưa bật, nên PR lỗi vẫn có thể merge cho tới khi repo admin bật required checks cho `lint` và `test` sau khi workflow đã có trên `main`.
- `ty` mới kiểm lỗi kiểu ở mức hiện có; các trường `ApiClient` vẫn là `Any`, nên lỗi kiểu qua các lời gọi đó chưa bị bắt. `eval/` và `tests/` chưa được `ty` quét.
- Không bật `ruff format` hay thêm pre-commit hook.

## Việc tiếp theo

1. Merge PR #4 vào `feat/friendly-ui` rồi PR #1 vào `main`, sau đó bật required status checks `lint` và `test` trong branch protection của `main`.
2. Thêm type dần ở biên module (bắt đầu từ `ApiClient`), sau đó mở rộng `ty check` sang `eval/`.
3. Nâng `pillow` lên bản có bản vá khi Pillow phát hành bản sửa `CVE-2026-137940`.

## File chỉ có trên máy

Không có.
