# Handoff: Sửa issue #6 — facts báo cáo và các lỗi còn lại (24/12/2026)

Sửa các lỗi nêu trong issue #6 và các góp ý review trên PR #7: so sánh ngày hết hạn theo ngày kết thúc và bỏ ngày bắt đầu đơn lẻ, chỉ so tiền khi cùng loại tiền và kỳ hạn nhưng vẫn giữ các so sánh hợp lệ, lưu việc người dùng tự chọn loại tài liệu để đoán lại khi chưa chọn hoặc khi chọn lại "Tự nhận diện", giữ highlight không có nguồn khi rút gọn báo cáo, và tải file gốc một lần bấm đọc file tươi mỗi lần bấm.

## Trạng thái

Xong cả 5 mục của issue #6 và các góp ý review trên PR #7. Đã commit và push nhánh; PR #7 mở vào `main`. Test/lint/kiểm tra kiểu đều xanh; đợt sửa góp ý review được subagent khác review lại trước khi commit.

## Git

- Nhánh: `fix/issue-6-report-facts`, tách từ `origin/main` (`0491d6b`); đã push và tạo PR #7.
- Commit ban đầu: `aae8057 fix(report): correct report facts and issue 6 bugs`; các commit sửa góp ý review nằm sau trên cùng nhánh (`d965e10` và commit mới nhất sửa review vòng cuối).
- Thay đổi chính: `generation/report/facts.py`, `generation/report/highlights.py`, `ingestion/file_status.py`, `ingestion/indexing.py`, `ingestion/source_files.py`, `ingestion/upload.py`, `ui/components/sources.py`, `ui/components/answer.py`, `ui/components/exchange.py`, `ui/components/upload.py`, `ui/services/api_client.py`, xoá `ui/state/downloads.py`, tests liên quan và `docs/feature-map.md`.

## Cách chạy

- Test thường: `.venv/bin/python -m unittest discover -s tests`
- Ruff: `.venv/bin/ruff check .`
- Kiểm tra kiểu: `.venv/bin/ty check ingestion retrieval generation ui`
- Live Qdrant / E2E giữ nguyên như `CLAUDE.md`; chưa chạy thêm trong đợt này.

## Kiến trúc và file chính

| File | Việc |
|---|---|
| `generation/report/facts.py` | `parse_date` lấy ngày muộn nhất khi ô có nhiều ngày (ngày kết thúc khoảng `Từ … đến …`), trả `None` khi ô chỉ có một ngày đứng sau `từ`/`kể từ` hoặc có thời hạn bằng số/chữ ngoài phạm vi ngày (`24 tháng`, `một năm`, `mười hai tháng`; che span ngày để không bắt nhầm `30 tháng 06 năm 2027`); `parse_amount_detail` trả `Amount(value, currency, period)`, nhận loại tiền trước hoặc sau số (`$`, `USD`, `đồng`…), coi `triệu`/`nghìn` không ghi loại tiền là VND, bỏ qua khi có mã tiền 3 chữ lạ sát khoản tiền hoặc kỳ hạn rõ ràng chưa khớp kể cả sau ghi chú (`/đêm`, `/quý`, `mỗi quý`, `một lần`, `mỗi giờ`), nhưng bỏ qua cụm thời lượng dạng `2 tháng tiền thuê` / ghi chú trong ngoặc; chuẩn hoá `/1 tháng`, `/01 tháng` thành `tháng`, `/3 tháng`, `mỗi/hàng/theo quý`…; `extreme_highlights` dùng kỳ hạn của tên trường khi ô thiếu kỳ hạn (ví dụ `Tiền thuê/tháng`) và chỉ so khi mọi giá trị cùng `(currency, period)` |
| `generation/report/highlights.py` | `shorten_highlights` chỉ gửi highlight có nguồn cho model, gộp kết quả theo đúng thứ tự và giữ nguyên highlight không có nguồn |
| `ingestion/file_status.py` | `FileStatus` thêm `kind_chosen: bool = False`; `payload_to_status` đọc mặc định `False` cho bản ghi cũ |
| `ingestion/indexing.py` | `IndexJob` thêm `auto_kind`; `index_and_record`/`record` lưu `kind_chosen`; loại do người dùng chọn (`--kind`/upload) được giữ, loại chỉ đoán thì đoán lại khi nạp lại, `auto_kind=True` bỏ lựa chọn cũ để đoán lại; cache kiểm thêm `kind_chosen` khi `--kind` trùng loại đã đoán |
| `ingestion/upload.py` | `index_uploads` nhận `auto_kind` và truyền vào `IndexJob` |
| `ingestion/source_files.py` | Thêm `source_exists(source, root)`: kiểm tra file trên đĩa mà không đọc nội dung, vẫn chặn đường dẫn ra ngoài dự án |
| `ui/components/sources.py` | Bỏ nút chuẩn bị hai bước và cache session; `st.download_button` nhận callable deferred (`partial(load_file_data, load_file, source)`) đọc file lúc bấm; `load_file_data` raise `FileNotFoundError` nếu file biến mất trước lúc bấm; thiếu file thì kiểm tra `file_exists` mỗi lần render và hiện nút khoá + chú thích |
| `ui/services/api_client.py` | Thêm `source_file_exists`; `documents` chỉ dùng `status.kind` khi `kind_chosen`, nếu không thì đoán lại từ title/tên file; `index_files` nhận `auto_kind` |
| `ui/components/upload.py` | `KEEP_KIND` ("Giữ loại hiện tại") là lựa chọn mặc định → `(None, False)` giữ kind đã chọn; `auto_kind=True` chỉ khi người dùng chủ động chọn `Tự nhận diện`, truyền xuống `add_files`/`index_with_progress`/`ApiClient.index_files` |
| `ui/components/answer.py`, `ui/components/exchange.py` | Truyền thêm callback `file_exists` xuống card nguồn |
| `ui/state/downloads.py` | Đã xoá; không còn cache file gốc theo session |

Hợp đồng mới: `Amount(value, currency, period)` nội bộ trong `facts.py`; `parse_amount(text)` vẫn trả số như cũ; `FileStatus.kind_chosen` trong payload collection `files`; `IndexJob.auto_kind`/`index_uploads(..., auto_kind=False)`; `source_exists(source, root=PROJECT_ROOT)`; `ApiClient.source_file_exists(source)`.

## Kết quả test / đo

- `.venv/bin/python -m unittest discover -s tests`: `Ran 680 tests in 19.280s`, `OK (skipped=14)`.
- `.venv/bin/ruff check .`: `All checks passed!`
- `.venv/bin/ty check ingestion retrieval generation ui`: `All checks passed!`
- Review subagent độc lập: PASS (lần 1) và PASS qua các vòng review lại sau khi sửa góp ý PR #7 (bỏ ngày bắt đầu kể cả thời hạn bằng số/chữ, kỳ hạn/loại tiền lạ, giữ so sánh hợp lệ kể cả ghi chú, `KEEP_KIND`/`auto_kind`, lỗi tải file, handoff).
- Các test skip là test live Qdrant / E2E / rerank model thật theo mặc định của repo; không thêm skip hay nới lỏng test cũ.

## Quyết định đã chốt

- Ngày trong một ô: dùng ngày muộn nhất (`max`) khi có nhiều ngày; chỉ có một ngày sau `từ`/`kể từ`, hoặc có thời hạn bằng số/chữ như `24 tháng`, `một năm`, `mười hai tháng` bên ngoài span ngày, thì coi là ngày bắt đầu và trả `None` để không so sai như ngày hết hạn. Che span ngày giúp `30 tháng 06 năm 2027` không bị nhận nhầm `30 tháng` là thời hạn.
- Tiền: không quy đổi tỷ giá hay kỳ hạn; chỉ so khi mọi giá trị cùng loại tiền và cùng kỳ hạn. `triệu`/`nghìn` không ghi loại tiền an toàn là VND; thiếu kỳ hạn thì lấy kỳ hạn của tên trường (ví dụ `Tiền thuê/tháng`); kỳ hạn rõ ràng chưa khớp (`/đêm`, `/quý`, `mỗi quý`, `một lần`, `mỗi giờ`, mã 3 chữ lạ sát khoản tiền) thì bỏ so kể cả khi đứng sau ghi chú; cụm thời lượng như `2 tháng tiền thuê` không bị coi là kỳ hạn nên ghi chú `(2 tháng tiền thuê)`, `, bằng 02 tháng tiền thuê`, `tương đương 2 tháng tiền thuê` hay `(năm mươi lăm triệu đồng)` không làm mất so sánh hợp lệ. `1 tháng`/`01 tháng` chuẩn hoá thành `tháng`. Mã 3 chữ chỉ bị coi là loại tiền khi đứng sát trước/sau khoản tiền, nên ghi chú như `(chưa gồm VAT)` không làm mất so sánh hợp lệ. Nhờ vậy vẫn giữ các so sánh hợp lệ `18 triệu/tháng` với `20.000.000 đồng/tháng`, `18.000.000 đồng/tháng` với `20.000.000 đồng`, và `20.000.000 đồng/01 tháng` với `18.000.000 đồng/tháng`.
- Highlight không nguồn (dòng `Không tài liệu nào ghi …`) không gửi qua model rút gọn; parse output model vẫn bỏ dòng không nguồn để không nhận highlight bịa từ model (nhất là điều khoản phạt).
- Loại tài liệu: lưu cờ `kind_chosen`; bản ghi cũ thiếu cờ coi như chưa chọn nên được đoán lại; `--kind` trùng loại đoán vẫn đánh dấu đã chọn; upload mặc định `Giữ loại hiện tại` (`KEEP_KIND`) giữ kind đã chọn, chỉ khi người dùng chủ động chọn "Tự nhận diện" mới gửi `auto_kind=True` để bỏ lựa chọn đã lưu và đoán lại.
- Tải file gốc: dùng deferred callable của `st.download_button` (Streamlit 1.68) thay vì cache session; kiểm tra tồn tại bằng `source_exists` mỗi lần render để file thiếu được phục hồi khi có lại; file biến mất giữa chừng thì raise `FileNotFoundError` thay vì tải file rỗng.
- Regex tiền thêm `(?!\w)` sau nhóm tiền tệ để `đ` không khớp vào `đến`/`đặt`; thêm nhận diện USD/EUR/GBP (trước hoặc sau số) và kỳ hạn `/tháng|/quý|/năm|/ngày`, số kỳ, `mỗi/một/hàng/hằng/theo …`.

## Giới hạn đã biết

- `parse_date` vẫn là heuristic ngày muộn nhất; ô có ngày ký sau ngày hết hạn hiếm gặp có thể chọn sai (chưa ưu tiên từ khoá `"đến"`/`"hết hạn"`).
- Chưa quy đổi ngoại tệ hoặc kỳ hạn (quý ↔ tháng, 3 tháng ↔ tháng); chỉ bỏ so sánh khi khác đơn vị.
- Chưa chạy E2E Playwright/live Qdrant cho thay đổi nút tải file gốc và upload lại với "Tự nhận diện".

## Việc tiếp theo

- Có thể cải thiện nhận ngày kết thúc theo từ khoá (`đến`, `hết hạn`) nếu dữ liệu thật có nhiều mốc ngày không theo thứ tự.
- Chạy E2E trên app thật để kiểm tra trực tiếp một cú bấm tải file, file thiếu được phục hồi, file bị thay thế tải nội dung mới và upload lại với "Tự nhận diện".

## File chỉ có trên máy

Không có file mới chỉ có trên máy cho thay đổi này.
