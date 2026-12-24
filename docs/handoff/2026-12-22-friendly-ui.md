# Handoff: Giao diện thân thiện cho người dùng doanh nghiệp, giai đoạn 1 và 2 (24/12/2026)

Đổi giao diện chat thành trợ lý có màn hình bắt đầu, câu hỏi mẫu, vẽ biểu đồ nhanh từ bảng trong nguồn, gợi ý khi không tìm thấy; giai đoạn 2 chuyển thiết kế v2 thành ba trang Trợ lý / Tài liệu / Báo cáo: thư viện chọn tài liệu, tóm tắt một tài liệu, báo cáo so sánh nhiều tài liệu có biểu đồ và tải file Word. Nhóm dùng thử đầu tiên: sale bất động sản.

## Trạng thái

- Giai đoạn 1 (giao diện, biểu đồ nhanh trong chat): xong; gồm cả phần gom bảng nhiều trang/nhiều phần theo `table_id` khi chunking, biểu đồ vẽ đủ mọi trang, bỏ giới hạn 20 dòng.
- Giai đoạn 2 (thiết kế v2): xong — khung ba trang, màn bắt đầu có ô hỏi đầu trang và ba thẻ hành động, card nguồn (Xem đoạn gốc / Tải file gốc / Sao chép), hai nút Hữu ích / Chưa đúng, mục "Làm tiếp", card biểu đồ (Tải hình PNG / Đưa vào báo cáo), thư viện tài liệu (tìm, lọc loại, chọn nhiều, metadata loại tài liệu lưu lúc nạp), dialog Thêm tài liệu, tóm tắt một tài liệu, báo cáo so sánh nhiều tài liệu có điểm cần chú ý, bảng, biểu đồ, nút chỉnh (Ngắn hơn / Thêm điều khoản phạt / Thêm tài liệu) và tải file Word.
- Giai đoạn 3 (đăng nhập và phân quyền, hỏi nối tiếp, lưu lịch sử): chưa bắt đầu.
- Bổ sung 24/12/2026: tạo 3 hợp đồng thuê mẫu (chỉ có trên máy, `data/hop_dong_thue/`), viết `eval/contract_questions.json` (17 câu) và `tests/test_contract_questions.py`; nạp lại toàn bộ kho bằng `--force`; chạy eval bằng model thật và kiểm tra báo cáo/tóm tắt bằng model thật (script tạm).

## Git

Nhánh `feat/friendly-ui`, tách từ `main` tại `47226ad`. Commit giai đoạn 1 là `0396ed3`; chưa push, chưa merge. Toàn bộ giai đoạn 2, phần gom bảng nhiều trang và cập nhật tài liệu đang nằm trong working tree, chưa commit (người dùng chưa yêu cầu). `AGENTS.md` người dùng mới thêm, chưa được theo dõi (untracked).

## Cách chạy

```bash
source .venv/bin/activate
export TESSDATA_PREFIX=$PWD/.venvs/tessdata
streamlit run ui/app.py
python -m ingestion.index --force                 # nạp lại để có kind (và table_id) cho kho cũ
python -m ingestion.index --kind "Hợp đồng" ...  # ép loại khi nạp CLI; không có --kind thì tự đoán theo tiêu đề/tên file
python -m unittest discover -s tests
python -m eval.answers --questions eval/contract_questions.json   # eval 17 câu trên 3 hợp đồng mẫu (cần kho đã nạp, Ollama)
RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload   # chưa chạy lại lần này
```

Ba hợp đồng mẫu ở `data/hop_dong_thue/` (A-1205, B-0803, C-1502) sinh bằng python-docx, không nằm trong git; mỗi file có các điều khoản tiền thuê, đặt cọc, thời hạn, phí quản lý (B-0803 cố ý không ghi phí quản lý), phạt vi phạm và một bảng tổng hợp các khoản thanh toán.

Phụ thuộc đã thêm vào `pyproject.toml` và `requirements.lock`: `vl-convert-python==1.9.0.post1` (Altair 6.4 khai báo extra `save` cần `>=1.9.0`; BSD-3-Clause, không kéo theo phụ thuộc runtime, có wheel `cp37-abi3` cho macOS/Linux/Windows; chạy local, không cần mạng) và `python-docx==1.2.0` (đã có trong lock, thêm làm phụ thuộc trực tiếp). Gói Python mới khai báo trong `[tool.setuptools] packages`: `generation.report`, `ui.components.report`.

## Kiến trúc và file chính

`ui/` chia theo lớp (người dùng chốt): `views/` (màn hình) → `components/` (mảnh giao diện) → `state/`; `services/api_client.py` là nơi duy nhất gọi backend; `api/` còn trống nên `ApiClient` gọi thẳng pipeline trong cùng tiến trình. `ui/app.py` dựng ba `st.Page` (Trợ lý, Tài liệu `/tai-lieu`, Báo cáo `/bao-cao`), giữ trong `PAGES` và truyền callback `open_chat` / `open_library` / `open_report` (gọi `st.switch_page`).

Luồng chính:

- Trợ lý: `render_chat` → `render_start_screen` (ô hỏi đầu trang, ba thẻ, câu hỏi mẫu) hoặc `render_new_exchange` → `ApiClient.ask` → `render_answer` (câu trả lời, card nguồn có Xem đoạn gốc / Tải file gốc / Sao chép, biểu đồ) → hai nút Hữu ích / Chưa đúng → mục "Làm tiếp" mở Tài liệu. Ô hỏi vẫn dùng `st.bottom.chat_input`; câu hỏi từ ô đầu trang hoặc thẻ đi qua `queue_question`/`take_question`.
- Tài liệu: `render_library` → `ApiClient.documents()` (ghép title trong `chunks` với `FileStatus` trong `files`) → bảng có checkbox, tìm theo tên, lọc loại; chọn 1 → nút Tóm tắt gọi `ApiClient.summarize` → thêm `Exchange` vào `ui.state.session.current_history()` rồi `open_chat`; chọn ≥2 → lưu `selected_sources` và `open_report`. Nút Thêm tài liệu mở `open_upload_dialog` (chọn file, chọn Loại tài liệu, gọi `ApiClient.index_files(paths, kind)`).
- Báo cáo: `render_report` → nếu chưa đủ 2 tài liệu thì hướng dẫn; ngược lại lấy/đổi bản nháp theo `ApiClient.build_report(sources)` (chỉ dựng lại khi danh sách nguồn đổi, lưu ở `ui.state.report.DRAFT_KEY`) → header có Tải file Word / Đổi tài liệu → banner bản nháp → Điểm cần chú ý → bảng markdown → biểu đồ (biểu đồ đã ghim từ chat + tối đa 3 bảng số liệu của tài liệu được chọn) → Chỉnh báo cáo (Ngắn hơn, Thêm điều khoản phạt, Thêm tài liệu).

Bảng file và hợp đồng chi tiết: `docs/feature-map.md`, các mục "Giao diện chat (Streamlit)", "Tải tài liệu lên (U7)", "Tóm tắt một tài liệu", "Báo cáo so sánh nhiều tài liệu". Các file chính:

| File | Việc |
|---|---|
| `ui/views/library.py`, `ui/components/upload.py` | Thư viện tài liệu và dialog thêm tài liệu |
| `ui/views/report.py`, `ui/components/report/table.py`, `ui/components/report/charts.py` | Màn báo cáo, bảng, biểu đồ, nút chỉnh, tải Word |
| `ui/components/start_screen.py`, `exchange.py`, `sources.py`, `charts/maker.py`, `charts/drawing.py` | Màn bắt đầu, lượt hỏi đáp, card nguồn, card biểu đồ, PNG biểu đồ |
| `ui/services/api_client.py` | `documents`, `source_file`, `summarize`, `build_report`, `shorten_report`, `add_penalty_points`, `report_word`, `index_files(..., kind)` |
| `ui/state/report.py` | Lựa chọn tài liệu, biểu đồ đã ghim, bản nháp báo cáo |
| `ingestion/document_kind.py`, `ingestion/file_status.py`, `ingestion/index.py`, `ingestion/upload.py` | `kind` lưu trong `FileStatus` lúc nạp; đoán theo tiêu đề/tên file, ép bằng `--kind` hoặc ô chọn khi tải lên; cache so cả `kind` |
| `ingestion/source_files.py` | `read_source(source, root)`: đọc file gốc cho nút Tải file gốc, chặn đường dẫn tương đối ra ngoài dự án |
| `generation/model_call.py`, `generation/summary.py` | Gọi chat có đổi lỗi Ollama; tóm tắt toàn bộ chunk theo lô + gộp, giữ trích dẫn |
| `generation/report/models.py`, `extract.py`, `highlights.py`, `build.py`, `word.py` | Trường báo cáo mặc định, trích từng tài liệu, điểm cần chú ý, chỉnh báo cáo, xuất Word |
| `eval/contract_questions.json`, `tests/test_contract_questions.py` | Bộ 17 câu eval cho 3 hợp đồng mẫu (16 câu giá trị + 1 câu `out_of_scope`), test cấu trúc và kiểm bằng chứng khi có dữ liệu local |

Hợp đồng cần nhớ: `FileStatus.kind` mặc định rỗng với bản ghi cũ (UI hiện "Khác"); `guess_kind(title, source)` chỉ đoán từ từ khoá; `Report` gồm `fields` (mặc định `FIELDS`: Tiền thuê/tháng, Đặt cọc, Hết hạn, Phí quản lý — đổi danh sách trường không phải sửa view), `rows` (mỗi tài liệu một hàng, số hiệu 1-based là `[n]` dùng để trích), `highlights` (chỉ giữ dòng có bullet và trích `[n]` hợp lệ trong khoảng số tài liệu) và `documents` (chunk của từng tài liệu để vẽ biểu đồ, chỉnh báo cáo). Mỗi ô bảng chỉ được giữ khi model trích `[n]` hợp lệ trỏ tới chunk trong ngữ cảnh đã gửi; ngược lại là `NOT_IN_DOCUMENT` ("Không thấy trong tài liệu"). Prompt trích (`extract.py`) bắt buộc ghi `[n]` cuối mỗi dòng có giá trị, có ví dụ mẫu và nhắc lại ở cuối câu hỏi — thêm sau khi thử model thật thấy `qwen3.5:9b-mlx` đôi khi bỏ `[n]`. `build_report_docx(report, names, chart_images)` chỉ nhận ảnh PNG đã dựng sẵn. `summarize_document(chunks, chat)` trả `Answer` có `chunks` là toàn bộ chunk tài liệu để card nguồn hoạt động như câu trả lời thường.

## Kết quả test / đo

- `python -m unittest discover -s tests` (sau khi thêm câu hỏi hợp đồng): xanh, 614 test, 14 skip (E2E, live Qdrant/rerank). Trước đó 609 test; test mới: `tests/test_document_kind.py` (4), `tests/test_source_files.py` (4), `tests/test_library_view.py` (11, AppTest), `tests/test_document_summary.py` (9), `tests/test_report.py` (13), `tests/test_word_export.py` (5, đọc lại DOCX bằng python-docx), `tests/test_report_view.py` (9, AppTest), `tests/test_contract_questions.py` (5); các test cũ của chat/charts/documents/upload/index/file_status được cập nhật theo UI và `kind`.
- Nạp lại kho thật 24/12/2026: `python -m ingestion.index --force` → exit 0, **50 file, 287 chunk, 0 lỗi**; 3 hợp đồng mẫu ghi `kind = Hợp đồng`, 11 chunk/file, mỗi file có 1 chunk bảng; các file cũ cũng đã có `kind` (không còn rỗng).
- Eval hợp đồng (`python -m eval.answers --questions eval/contract_questions.json`, model `qwen3.5:9b-mlx`, rerank bật, báo cáo ở `eval/reports/answers-2026-12-24-101607.jsonl`): **16/16 câu trong tài liệu đều đúng** (tìm ra đủ bằng chứng 16/16, đúng file 16/16, có `[n]` 16/16, trung bình 6,4 s/câu; gồm 15 câu `contract`, 1 câu `table_row`). 1 câu `out_of_scope` (`hdt-b-management-fee-missing`: hỏi hợp đồng B-0803 có ghi bên nào trả phí quản lý không) bị chấm ✗: model trả lời đúng nghĩa "tài liệu không đề cập đến khoản phí quản lý tòa nhà… [2]" nhưng không dùng đúng câu `NOT_FOUND`, nên luật chấm `out_of_scope` không tính đúng.
- Kiểm tra báo cáo/tóm tắt bằng model thật (script tạm, không phải test tự động): sau khi siết prompt trích, chạy 5 lần trên 3 hợp đồng: A-1205 và C-1502 đủ 4/4 trường cả 5 lần, B-0803 3/4 (thiếu đúng "Phí quản lý" như thiết kế). Báo cáo 3 tài liệu ra highlights có `[n]` (sources `(1,)`, `(2,)`, `(3,)`), `build_report_docx` ra file ~37 KB mở lại được; `summarize_document` trên A-1205 ra tóm tắt có 9 trích dẫn `[n]` hợp lệ. Highlights do model viết vẫn có thể tính so sánh sai (một lần ghi "A-1205 dài nhất" dù C-1502 kết thúc muộn hơn; "gấp đôi" cho 66/36) — banner "Bản nháp do máy lập" là cần thiết; chưa có kiểm tra số học cho highlights.
- E2E: chạy lại 24/12/2026 với Ollama/Qdrant/Tesseract/Chromium thật: 10/10 xanh (`tests/test_e2e.py` 9, `tests/test_e2e_upload.py` 1); đã cập nhật selector cho màn bắt đầu một ô hỏi, card nguồn inline, nút rating mới, trang `/tai-lieu` + dialog thêm tài liệu.
- Chưa chạy giao diện `streamlit run ui/app.py` trên trình duyệt thật với dữ liệu hợp đồng mới; toàn bộ test đơn vị của UI dùng chat giả, bảng trong Qdrant bộ nhớ.
- Không chứng minh: hoạt động của nút Sao chép bằng clipboard JS trên trình duyệt thật; chất lượng highlights trên hợp đồng dài/phức tạp; hành vi khi kho có nhiều hơn các tài liệu mẫu.

## Quyết định đã chốt

- Làm theo pha, mỗi pha xong phải test xanh rồi mới sang pha sau; pha 1 (khung + 3 màn Trợ lý), pha 2 (thư viện), pha 3 (tóm tắt), pha 4 (báo cáo + Word) đều đã làm.
- Hiển thị tổng quát: giữ tên "Trợ lý tài liệu", chữ trên UI không gắn bất động sản. Báo cáo dùng danh sách trường cấu hình trong `generation/report/models.py`; bộ mặc định vẫn là 4 mục của hợp đồng thuê vì handoff trước chốt báo cáo đầu tiên là so sánh hợp đồng thuê.
- Loại tài liệu lưu theo metadata lúc nạp (`FileStatus.kind`), không đoán lại lúc hiển thị; người dùng chấp nhận nạp lại kho local (`python -m ingestion.index --force` hoặc xoá `.qdrant/`). Cache tính cả `kind` nên đổi loại sẽ nạp lại file; bản ghi cũ thiếu `kind` hiện "Khác".
- Xuất ảnh biểu đồ bằng `vl-convert-python==1.9.0.post1` sau khi kiểm tra: bản ổn định 21/01/2026, BSD-3-Clause, không dependency runtime, wheel cho macOS/Linux/Windows, Altair 6.4 khai báo đúng ràng buộc `>=1.9.0`, chạy local không cần mạng. Chỉ chuyển spec do code dựng từ bảng nguồn (dữ liệu inline), không nhận spec từ người dùng; bản 2.0.0rc (pre-release) không dùng.
- Chấp nhận sai lệch nhỏ so với design khi Streamlit không làm được pixel-perfect (bong bóng, nút, khoảng cách), nhưng giữ đúng ý nghĩa và thứ tự các khối.
- Số trên biểu đồ chỉ lấy từ bảng nguồn (`read_table_parts`). Giá trị trong bảng so sánh do model trích nhưng chỉ giữ khi có trích dẫn hợp lệ tới chunk; còn lại hiện "Không thấy trong tài liệu"; báo cáo luôn có banner "Bản nháp do máy lập…".
- Tóm tắt một tài liệu đọc toàn bộ chunk của tài liệu (lô 6000 ký tự, gộp khi nhiều lô), không dùng top-k như câu hỏi thường; kết quả là một lượt `Exchange` trong lịch sử Trợ lý.
- Báo cáo: biểu đồ gồm biểu đồ đã bấm "Đưa vào báo cáo" trong chat và tối đa 3 bảng số liệu đầu tiên trong tài liệu được chọn; "Ngắn hơn" chỉ viết lại highlights; "Thêm điều khoản phạt" chỉ thêm highlight từ các chunk có từ khoá phạt/bồi thường/chậm thanh toán/vi phạm.
- Bảng nhiều trang/nhiều phần (từ giai đoạn 1): gắn `table_id`/`table_part` ngay khi chunking; không giới hạn số dòng sau khi gom; bảng cũ không có `table_id` coi mỗi chunk một bảng.
- Hợp đồng mẫu và bộ eval: 3 hợp đồng thuê A-1205, B-0803, C-1502 tạo bằng python-docx trong `data/hop_dong_thue/` (local-only theo `.gitignore`); B-0803 cố ý không có phí quản lý để thử ô "Không thấy trong tài liệu"; mỗi hợp đồng có một bảng thanh toán để thử biểu đồ báo cáo. `eval/contract_questions.json` đặt `kind: contract`/`table_row` (không dùng `note`/`summary` để tránh LLM chấm), `answer_evidence` là giá trị số/ngày cụ thể; câu thiếu phí quản lý để `out_of_scope`.

## Giới hạn đã biết

- Đã chạy lại app thật/E2E với Ollama/Qdrant (10/10) và smoke Chromium; nút Sao chép mới chỉ được kiểm tra sự hiện diện + fallback trong mã/AppTest, chưa thao tác clipboard thật trên trình duyệt.
- Ba hợp đồng mẫu chỉ nằm trên máy (gitignore); test `test_evidence_is_found_in_the_local_contract_files` sẽ skip khi clone mới chưa có `data/hop_dong_thue/`. Báo cáo/tóm tắt mới được đo bằng model thật qua script tạm, chưa có test tự động nào chạy model thật (theo luật bộ test không cần Ollama).
- `eval/contract_questions.json` có 1 câu `out_of_scope` bị chấm trượt do model trả lời diễn giải ("không đề cập") thay vì đúng câu `NOT_FOUND`; đây là hạn chế luật chấm `out_of_scope` hiện tại, không phải câu trả lời sai về nội dung. Câu này giữ lại làm ca đo.
- Điểm cần chú ý chính giờ tính bằng code từ bảng đã trích (trường thiếu, giá trị cao nhất, ngày sớm nhất), không cho model so sánh — nên ít rủi ro sai số học nhưng cũng ít câu diễn đạt phong phú hơn design; "Ngắn hơn" vẫn gọi model viết lại và có thể đổi chữ, còn điểm "Thêm điều khoản phạt" vẫn do model trích từ chunk (chỉ giữ dòng có `[n]` hợp lệ).
- Chunk DOCX không có số trang (`pages=()`), nên cột "Nguồn" của báo cáo trên hợp đồng DOCX chỉ hiện `[1]`, `[2]`, `[3]` mà không có "trang N" như design; PDF có trang thì vẫn hiện trang.
- Prompt trích báo cáo đã siết `[n]` nhưng `qwen3.5:9b-mlx` vẫn có thể bỏ `[n]` trong một số lần chạy (khi đó ô thành "Không thấy trong tài liệu"); 5 lần đo gần nhất ổn định nhưng chưa phải bảo đảm.
- Chưa có E2E tự động cho luồng báo cáo/tải Word (mới kiểm bằng smoke Chromium và unit/AppTest); E2E thư viện chỉ kiểm tra hiển thị và chọn.
- Bộ trường báo cáo mặc định vẫn là 4 mục của hợp đồng thuê (Tiền thuê/tháng, Đặt cọc, Hết hạn, Phí quản lý); tài liệu loại khác sẽ ra "Không thấy trong tài liệu" ở các cột này cho tới khi cấu hình bộ trường khác trong `FIELDS`.
- Biểu đồ báo cáo không tự sinh tiêu đề nhận định như design ("C-1502 có tiền cọc cao nhất"); chưa có nút "Thêm biểu đồ" ở trang Báo cáo và chưa chọn được bảng biểu đồ trong báo cáo (chỉ ghim từ chat hoặc tự lấy tối đa 3 bảng đầu).
- Tóm tắt một tài liệu hiện dưới dạng một lượt hỏi đáp trong Trợ lý, không có màn rút gọn riêng.
- "Thêm điều khoản phạt" chỉ thêm vào "Điểm cần chú ý", chỉ đọc các chunk có từ khoá phạt/bồi thường/chậm thanh toán/vi phạm (tối đa 4000 ký tự mỗi tài liệu, báo rõ nếu không có điểm mới), không thêm mục mới vào bảng so sánh hay file Word ngoài highlights.
- Chưa có đăng nhập, phân quyền; ai mở được app cũng hỏi được mọi tài liệu và tải file lên. F5 mất lịch sử và bản nháp báo cáo (nằm trong session state). Ô chọn file còn chữ tiếng Anh ("Upload", "50MB per file").
- E2E đã có test thư viện chọn tài liệu nhưng chưa có luồng báo cáo/tải Word.
- Câu mẫu "Nội dung chính của …" vẫn chỉ đọc 5 đoạn như trước, chưa nối với `summarize_document`.

## Sửa theo review PR #1 (24/12/2026)

Review PR #1 nêu 1 Blocker, 8 High, 9 Medium, 2 Low và 8 điểm lệch design; đã xử lý hết trong working tree (chưa commit):

- Blocker: `ui/app.py` dùng `open_report` thay `on_report`; thêm `tests/test_app.py` smoke cả ba view (`library_view`, `chat_view`, `report_view`) và kiểm sidebar dùng chung.
- High: `extract.py` dùng `cited_numbers`/`CITATION_PATTERN` (`[1, 2]`), ngân sách ngữ cảnh riêng từng trường đồng thời tổng không vượt `max_chars` (bỏ chunk quá cỡ, fallback cũng giới hạn), nhận nhãn markdown/đánh số, chỉ coi cả giá trị là câu phủ định ngắn (không có "nhưng", dấu phẩy/chấm phẩy; "Không áp dụng" vẫn giữ) là "không thấy", giá trị rỗng sau khi bỏ citation thành "Không thấy", hỏi rõ "Bên nào trả phí quản lý" (chỉ tên bên); `facts.py` tính điểm cần chú ý trực tiếp từ bảng đã trích (không cho model so sánh ngày/tiền, không gửi "không có"); `report_versions` trong `state/report.py` + `ui/views/report.py` làm mới bản nháp khi `content_hash`/`indexed_at`/`pipeline_key` đổi; `answer.py` chỉ vẽ bảng logic của chunk bảng được trích khi không hỏi "biểu đồ"; `chunking.py` không coi tiêu đề cột chỉ là năm (`2025`, `2026`) là dữ liệu.
- Medium: `shorten_highlights` giữ đủ số dòng hiện có; `add_penalty_points` có ngân sách riêng từng tài liệu và UI báo `NO_PENALTY_FOUND` khi không có điểm mới; biểu đồ ghim lọc theo tài liệu trong báo cáo, bỏ trùng với biểu đồ tự động, có nút "Bỏ khỏi báo cáo"; chiều cao cột theo số dòng; `st.pills` cắt tối đa 3 cột; Sao chép chuyển cạnh Hữu ích/Chưa đúng, copy câu trả lời, có fallback `execCommand('copy')`; tải file gốc chỉ đọc khi bấm và cache trong `ui.state.downloads` (thao tác nguồn là `@st.fragment` để bấm không làm cuộn trang); dialog Thêm tài liệu đặt `on_dismiss="rerun"`; `ingestion/indexing.py` giữ `kind` đã lưu khi nạp lại không truyền `kind`.
- Low: `summary.py` reduce nhiều tầng, mỗi prompt giới hạn `reduce_chars`, có `MAX_REDUCE_ROUNDS` + `pair_notes` ghép cặp (cắt input theo `pair_budget`) khi model không rút gọn nên không treo; `note_batches` reset kích thước sau mỗi lần cắt lô; `EMPTY_STORE_TIP` trỏ trang Tài liệu → Thêm tài liệu.
- Design: font Be Vietnam Pro local (`ui/static/fonts/be-vietnam-pro`, khai báo `[[theme.fontFaces]]` + `server.enableStaticServing`), `layout="wide"` + `stMainBlockContainer` max-width 1000px, sidebar dùng chung ở cả 3 trang (`render_app_sidebar`), màn bắt đầu chỉ còn một ô hỏi (chat_input chỉ dựng sau câu đầu/khi kho rỗng), bong bóng user `max-width: 85%`, đoạn trích bảng bỏ `|---|`, gộp khai báo `st-key-home-card-` trùng trong `ui/style.css`.

Kết quả kiểm tra sau sửa: `python -m unittest discover -s tests` 650 test xanh, 14 skip; `ruff check .` và `ty check ingestion retrieval generation ui` sạch; `RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload` 10/10 xanh (gồm tải file lên, chọn tài liệu, hỏi đáp thật, nguồn, đánh giá, mở đoạn gốc không cuộn trang); `python -m ingestion.index --force` 50 file/287 chunk/0 lỗi; kiểm tra Chromium với kho thật: font Be Vietnam Pro load (`document.fonts.check` true), nội dung rộng 980px, màn bắt đầu chỉ 1 ô hỏi, bong bóng user ~0.68 chiều rộng, không còn `|---|` trong đoạn trích bảng, sidebar đủ tên app/ghi chú/hướng dẫn ở cả 3 trang, trang Tài liệu không crash, "Tải file Word" nằm trong màn hình, báo cáo 2 hợp đồng có "Bên thuê"/"Không thấy trong tài liệu", 2 biểu đồ, banner + điểm cần chú ý; kiểm tra model thật trên 3 hợp đồng: ô Phí quản lý ra "Bên thuê trả phí quản lý tòa nhà" (A/C) và "Không thấy trong tài liệu" (B), highlights tính đúng "B không ghi Phí quản lý", "C có Tiền thuê/Đặt cọc cao nhất", "B hết hạn sớm nhất".

## Việc tiếp theo

1. Chạy `streamlit run ui/app.py` trên trình duyệt thật với 3 hợp đồng mẫu (đã nạp): thử lọc/chọn ở Tài liệu → Tóm tắt một tài liệu → chọn 3 tài liệu → Báo cáo → tải Word; kiểm tra nút Sao chép và biểu đồ (bảng thanh toán mỗi hợp đồng + ghim một biểu đồ từ chat).
2. Bổ sung E2E cho báo cáo/tải Word (dùng 3 hợp đồng mẫu, có thể upload hoặc dùng kho riêng); E2E hiện có đã xanh 10/10.
3. Xem lại câu `out_of_scope` (`hdt-b-management-fee-missing`): hoặc chấp nhận nó là ca đo cho luật `NOT_FOUND`, hoặc nới luật `says_not_found` để câu "không đề cập" cũng tính là không tìm thấy (cần đo lại eval cũ trước khi đổi).
4. Giảm rủi ro highlights suy luận sai: chỉ cho model nêu ý từ bảng đã trích hoặc tự sinh nhận định từ số liệu có kiểm tra; cân nhắc thêm một lượt kiểm chứng.
5. Nhóm sale dùng thử, đọc 👍/👎 và câu "không tìm thấy" trong `logs/qa.jsonl`; phân quyền trước khi đưa dữ liệu khách hàng thật vào kho.
6. Cân nhắc nối câu mẫu "Nội dung chính của …" với tóm tắt toàn tài liệu, và thêm nút "Thêm biểu đồ" ở trang Báo cáo.

## File chỉ có trên máy

- Như các tính năng trước: `.venvs/` (gồm `tessdata/`, `fastembed/` tải model), `.venv/`, `data/`, `.qdrant/`, `.lancedb/`, `logs/qa.jsonl`.
- `vl-convert-python` được thêm vào `.venv/` khi cài `requirements.lock` (không có file dữ liệu riêng).
- `data/hop_dong_thue/hop_dong_thue_can_A-1205.docx`, `hop_dong_thue_can_B-0803.docx`, `hop_dong_thue_can_C-1502.docx`: 3 hợp đồng mẫu sinh bằng python-docx (không commit).
- `eval/reports/answers-2026-12-24-101607.jsonl`: kết quả eval hợp đồng (thư mục `eval/reports/` gitignore).
