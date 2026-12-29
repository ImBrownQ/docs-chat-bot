# Handoff: Gỡ tính năng báo cáo so sánh (29/12/2026)

Gỡ trang Báo cáo, nút "Đưa vào báo cáo", xuất Word và package `generation/report/`. App còn hai trang: Trợ lý và Tài liệu. Hỏi đáp, tóm tắt, biểu đồ trong chat và lịch sử hội thoại giữ nguyên.

## Trạng thái
Xong phần code, test và tài liệu. Chưa push, chưa mở PR, chưa merge, chưa đóng issue #8.

## Git
Nhánh `refactor/remove-report`, tách từ `origin/main` (`359e593`), chỉ có trên máy:
- `f5d091d` refactor(ui): move document selection out of report state
- `77b99b5` refactor(ui): remove chart pinning
- `6b02374` refactor(ui): remove report page and its entry points
- `e95c0a5` refactor(generation): remove report package
- docs: remove report feature (commit chứa file này)

## Cách chạy
Như `README.md`. Test: `python -m unittest discover -s tests`. E2E: `TESSDATA_PREFIX=$PWD/.venvs/tessdata RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload tests.test_e2e_conversations tests.test_start_screen_layout -v`.

## Kiến trúc và file chính

| File | Việc |
|---|---|
| `ui/state/selection.py` | Tài liệu đang chọn ở thư viện (`selected_sources`, `toggle_source`, `clear_selection`) |
| `ui/views/library.py` | Thanh chọn chỉ còn nút Tóm tắt, bật khi chọn đúng 1 file |
| `ui/components/charts/maker.py` | Card biểu đồ, chỉ còn nút Tải hình |

Đã xoá: `ui/views/report.py`, `ui/components/report/`, `ui/state/report.py`, `generation/report/`, `source_ref`, các hàm báo cáo của `ApiClient`, `tests/test_report.py`, `tests/test_report_view.py`, `tests/test_word_export.py`, phụ thuộc trực tiếp `python-docx` trong `pyproject.toml`.

## Kết quả test / đo
Chạy ngày 29/12/2026:
- `ruff check .`, `ty check ingestion retrieval generation ui conversations`: sạch.
- Unit/UI: 834 test xanh, 22 bỏ qua (trước khi gỡ: 906, 22 bỏ qua).
- `RUN_QDRANT=1 ... tests.test_qdrant_live`: 3 xanh.
- E2E (4 file ở trên): 18 xanh, gồm tải và đọc một DOCX trên kho tạm.
- `git grep -niE "báo cáo" -- ui` và lệnh grep tên cũ trong plan: không ra kết quả.
- `git merge-tree` với `origin/feat/question-routing` (PR #13): xung đột một chỗ ở `handoff.md` (mỗi nhánh thêm một dòng vào bảng; giữ cả hai). Các file khác tự merge được.

Mở app tạm (DB hội thoại và log tạm, kho thật) bằng Playwright: menu có đúng Trợ lý và Tài liệu; vẽ và tải PNG biểu đồ; tóm tắt một tài liệu; mở lại hội thoại có biểu đồ sau khi tải lại trang: đều chạy.

E2E chạy trên `.venv` đang có sẵn `python-docx` (Docling vẫn cần, còn trong `requirements.lock`), chưa thử cài mới từ đầu.

## Quyết định đã chốt
- Gỡ vì báo cáo chỉ có 4 mục cố định của hợp đồng thuê, và phần đọc tiền/ngày gây issue #6, #8.
- Không làm tính năng thay thế; so sánh nhiều tài liệu và xuất Word không còn trong app.
- Giữ checkbox ở thư viện. Khoá session vẫn là `report_sources` (plan yêu cầu chuyển nguyên).
- Cần lại thì `git revert` các commit của nhánh.

## Giới hạn đã biết
- Địa chỉ `/bao-cao` đã lưu không còn trang.
- Session đang mở khi cập nhật mất bản nháp và biểu đồ đã ghim; biểu đồ lưu theo hội thoại (SQLite) không đổi.

## Việc tiếp theo
- Báo nhóm dùng thử (sale bất động sản) trước khi merge.
- Push, mở PR, merge, rồi đóng issue #8 với lý do tính năng đã gỡ.

## File chỉ có trên máy
- `docs/plans/2026-12-28-remove-report.md`: plan (gitignore).
