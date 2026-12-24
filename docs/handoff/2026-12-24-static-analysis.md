# Handoff: Lint, kiểm tra kiểu và CI (24/12/2026)

Thêm Ruff, ty và GitHub Actions để bắt lỗi tên chưa định nghĩa, import thừa và lỗi kiểu cơ bản trước khi merge; sửa 67 lỗi Ruff và 2 chẩn đoán ty có sẵn.

## Trạng thái

- Ruff: xong — cấu hình trong `pyproject.toml`, `ruff==0.17.8` pin ở extra `dev` và `requirements.lock`, sửa hết 67 lỗi (còn 0).
- CI: xong file `.github/workflows/ci.yml` với hai job `lint` và `test`; CI GitHub Actions đã chạy xanh trên PR #4 (run `51526996531`: `lint` 6s, `test` 2m52s, cài được `requirements.lock` trên Linux); chưa bật required status checks trong branch protection (chờ PR này và #1 merge để workflow có trên `main`).
- ty: xong — `ty==1.5.0` pin ở extra `dev` và `requirements.lock`, chạy trong job `test`, sửa 2 chẩn đoán (`ui/app.py:41` và `retrieval/retriever.py:49`). Chưa thêm type dần ở biên module.
- Dependencies: đã khai báo `docling-core==2.109.0` và `pydantic==2.14.4` là dependency trực tiếp; đã kiểm tra advisory Pillow, chưa có bản vá nên giữ `pillow==13.0.0`.

## Git

Nhánh `chore/static-analysis`, tách từ `feat/friendly-ui` tại `6250679`; commit `chore(ci): add Ruff, ty and CI checks`, đã push và mở PR #4 vào `feat/friendly-ui`; CI xanh.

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
- Các file sửa theo Ruff: sắp xếp import, bỏ import thừa (`tempfile`, `DIMENSIONS`, `Document`, `friendly_label`), escape ký tự vô hình `\u200b`, thêm `strict=True` cho `zip` (trong `generation/report/word.py` dùng `cells[1:-1]` cho khớp số ô dữ liệu), ngắt dòng quá 120 ký tự.
- `tests/test_app.py`: dựng `library_view`, `chat_view`, `report_view` bằng `AppTest`; test `library_view` bắt lại lỗi `on_report`.

## Kết quả test / đo

- `ruff check .`: `All checks passed!` (trước khi sửa: 67 lỗi với cùng bộ luật).
- `ty check ingestion retrieval generation ui`: `All checks passed!` (trước khi sửa: 2 chẩn đoán, `on_report` và `sorted` key ở `retrieval/retriever.py:49`).
- `python -m unittest discover -s tests`: `Ran 617 tests ... OK (skipped=15)`, gồm `tests/test_feature_map.py`, `tests/test_dependencies.py`, `tests/test_app.py`.
- CI GitHub Actions trên PR #4 (run `51526996531`): `lint` xanh (6s); `test` xanh (2m52s), `pip install -r requirements.lock` cài được trên runner Ubuntu Linux, unittest và `ty check` xanh.
- `uv pip install --dry-run --python .venv/bin/python --python-platform x86_64-unknown-linux-gnu -r requirements.lock`: phân giải được toàn bộ lock cho Linux.
- Pillow: OSV tra `CVE-2026-137940` (GHSA-rr9w-vmjp-9cg9, ImageMath chia/lấy dư mode `I` với `-1`), ảnh hưởng mọi bản `<= 13.0.0`; PyPI lúc kiểm tra (24/12/2026) mới nhất cũng là `13.0.0`, chưa có bản sửa. Dự án chỉ dùng `PIL.Image.new` tạo ảnh trắng thử Tesseract (`ingestion/documents/converter.py`), không gọi `ImageMath`; rủi ro thấp, chờ bản vá.

## Quyết định đã chốt

- Giữ đúng danh sách luật Ruff ở issue (`F`, `E`, `W`, `I`, `B`, `UP`, `C90`, `PLE`) thay vì luật mặc định rộng hơn; không thêm `ruff format` lúc này (sẽ đổi nhiều file, chờ issue #1 merge).
- Sửa lỗi có sẵn thay vì nới luật: tên `on_report` thành `open_report`; các `zip` thêm `strict=True` (chỗ `word.py` cắt `cells[1:-1]` trước khi zip vì `cells[1:]` gồm cả ô Nguồn).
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
