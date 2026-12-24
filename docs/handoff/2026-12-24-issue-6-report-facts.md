# Handoff: Sửa issue #6 — facts báo cáo và các lỗi còn lại (24/12/2026)

Sửa các lỗi nêu trong issue #6: so sánh ngày hết hạn theo ngày kết thúc, chỉ so tiền cùng loại tiền và kỳ hạn, lưu việc người dùng tự chọn loại tài liệu để đoán lại khi chưa chọn, giữ highlight không có nguồn khi rút gọn báo cáo, và tải file gốc một lần bấm đọc file tươi mỗi lần bấm.

## Trạng thái

Xong cả 5 mục của issue #6; đã có test cho từng lỗi và đã qua review của subagent khác (PASS), test/lint/kiểm tra kiểu đều xanh. Chưa commit/push tại lúc viết handoff này; commit được tạo sau review và test.

## Git

- Nhánh: `fix/issue-6-report-facts`, tách từ `origin/main` (`0491d6b`).
- Chưa có commit riêng cho tính năng này; chưa push.
- Thay đổi trong working tree: `generation/report/facts.py`, `generation/report/highlights.py`, `ingestion/file_status.py`, `ingestion/indexing.py`, `ingestion/source_files.py`, `ui/components/sources.py`, `ui/components/answer.py`, `ui/components/exchange.py`, `ui/services/api_client.py`, xoá `ui/state/downloads.py`, tests liên quan và `docs/feature-map.md`.

## Cách chạy

- Test thường: `.venv/bin/python -m unittest discover -s tests`
- Ruff: `.venv/bin/ruff check .`
- Kiểm tra kiểu: `.venv/bin/ty check ingestion retrieval generation ui`
- Live Qdrant / E2E giữ nguyên như `CLAUDE.md`; chưa chạy thêm trong đợt này.

## Kiến trúc và file chính

| File | Việc |
|---|---|
| `generation/report/facts.py` | `parse_date` lấy ngày muộn nhất khi ô có nhiều ngày (ngày kết thúc khoảng `Từ … đến …`); `parse_amount_detail` trả `Amount(value, currency, period)`, chuẩn hoá loại tiền/kỳ hạn; `extreme_highlights` chỉ so tiền khi mọi giá trị cùng `(currency, period)`; regex tiền chặn `đ` dính vào chữ khác (`(?!\w)`) |
| `generation/report/highlights.py` | `shorten_highlights` chỉ gửi highlight có nguồn cho model, gộp kết quả theo đúng thứ tự và giữ nguyên highlight không có nguồn |
| `ingestion/file_status.py` | `FileStatus` thêm `kind_chosen: bool = False`; `payload_to_status` đọc mặc định `False` cho bản ghi cũ |
| `ingestion/indexing.py` | `index_and_record`/`record` lưu `kind_chosen`; loại do người dùng chọn (`--kind`/upload) được giữ, loại chỉ đoán thì đoán lại khi nạp lại; cache kiểm thêm `kind_chosen` khi `--kind` trùng loại đã đoán |
| `ingestion/source_files.py` | Thêm `source_exists(source, root)`: kiểm tra file trên đĩa mà không đọc nội dung, vẫn chặn đường dẫn ra ngoài dự án |
| `ui/components/sources.py` | Bỏ nút chuẩn bị hai bước và cache session; `st.download_button` nhận callable deferred (`partial(load_file_data, load_file, source)`) đọc file lúc bấm; thiếu file thì kiểm tra `file_exists` mỗi lần render và hiện nút khoá + chú thích |
| `ui/services/api_client.py` | Thêm `source_file_exists`; `documents` chỉ dùng `status.kind` khi `kind_chosen`, nếu không thì đoán lại từ title/tên file |
| `ui/components/answer.py`, `ui/components/exchange.py` | Truyền thêm callback `file_exists` xuống card nguồn |
| `ui/state/downloads.py` | Đã xoá; không còn cache file gốc theo session |

Hợp đồng mới: `Amount(value, currency, period)` nội bộ trong `facts.py`; `parse_amount(text)` vẫn trả số như cũ; `FileStatus.kind_chosen` trong payload collection `files`; `source_exists(source, root=PROJECT_ROOT)`; `ApiClient.source_file_exists(source)`.

## Kết quả test / đo

- `.venv/bin/python -m unittest discover -s tests`: `Ran 665 tests in 19.314s`, `OK (skipped=14)`.
- `.venv/bin/ruff check .`: `All checks passed!`
- `.venv/bin/ty check ingestion retrieval generation ui`: `All checks passed!`
- Review subagent độc lập: PASS (lỗi blocking: không có); sau đó có sửa thêm biên `đ` trong regex tiền và test `1000 đến 2000` để không bị đọc thành VND, đã nhờ review lại.
- Các test skip là test live Qdrant / E2E / rerank model thật theo mặc định của repo; không thêm skip hay nới lỏng test cũ.

## Quyết định đã chốt

- Ngày trong một ô: dùng ngày muộn nhất (`max`) thay vì ngày đầu tiên; đủ đúng cho khoảng `Từ ngày bắt đầu đến ngày kết thúc` như issue nêu.
- Tiền: không quy đổi tỷ giá hay kỳ hạn; chỉ so khi mọi giá trị cùng loại tiền và cùng kỳ hạn, khác thì không nêu highlight thay vì so sai.
- Highlight không nguồn (dòng `Không tài liệu nào ghi …`) không gửi qua model rút gọn; parse output model vẫn bỏ dòng không nguồn để không nhận highlight bịa từ model (nhất là điều khoản phạt).
- Loại tài liệu: lưu cờ `kind_chosen`; bản ghi cũ thiếu cờ coi như chưa chọn nên được đoán lại; `--kind` trùng loại đoán vẫn đánh dấu đã chọn.
- Tải file gốc: dùng deferred callable của `st.download_button` (Streamlit 1.68) thay vì cache session; kiểm tra tồn tại bằng `source_exists` mỗi lần render để file thiếu được phục hồi khi có lại.
- Regex tiền thêm `(?!\w)` sau nhóm tiền tệ để `đ` không khớp vào `đến`/`đặt`; thêm nhận diện USD/EUR/GBP và kỳ hạn `/tháng|/quý|/năm|/ngày`, `mỗi/một …`.

## Giới hạn đã biết

- `parse_date` vẫn là heuristic ngày muộn nhất; ô có ngày ký sau ngày hết hạn hiếm gặp có thể chọn sai (chưa parse theo từ khoá `"đến"`/`"hết hạn"`).
- Chưa quy đổi ngoại tệ hoặc kỳ hạn (quý ↔ tháng); chỉ bỏ so sánh khi khác đơn vị.
- Nếu file bị xoá đúng giữa lúc render và lúc bấm tải, deferred callable trả bytes rỗng thay vì báo thiếu.
- Chưa chạy E2E Playwright/live Qdrant cho thay đổi nút tải file gốc.

## Việc tiếp theo

- Có thể cải thiện nhận ngày kết thúc theo từ khoá (`đến`, `hết hạn`) nếu dữ liệu thật có nhiều mốc ngày không theo thứ tự.
- Chạy E2E trên app thật để kiểm tra trực tiếp một cú bấm tải file, file thiếu được phục hồi và file bị thay thế tải nội dung mới.

## File chỉ có trên máy

Không có file mới chỉ có trên máy cho thay đổi này.
