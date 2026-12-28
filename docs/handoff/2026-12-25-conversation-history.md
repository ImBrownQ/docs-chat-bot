# Handoff: Lưu lịch sử hội thoại (25/12/2026)

Lưu hội thoại theo tài khoản demo bằng SQLite, khôi phục snapshot nguồn/rating/biểu đồ và chat memory bằng rewrite trước retrieval. Ban đầu làm theo `specs/2026-12-25-conversation-history.md` (S1–S9, U1–U9); sau review đã sửa theo `specs/2026-12-25-conversation-history-fixes.md` (F1–F15, C1–C5, V1).

## Trạng thái

Xong toàn bộ plan gốc và plan sửa lỗi sau review. Đã xử lý lỗi DB lịch sử không kéo sập app, schema v2 lưu chunk bảng cho biểu đồ, snapshot biểu đồ không phụ thuộc Qdrant, giữ/lưu câu hỏi và câu trả lời khi rerun bị ngắt hoặc hội thoại bị xoá, history đọc lỗi/dùng lượt chưa lưu đúng thứ tự, rewrite giữ tên trong ngoặc kép, rating lưu lỗi vẫn phản ánh nút bấm, tìm kiếm NFC/NFD, sidebar không trống khi trả lời, và dọn cấu trúc/test.

Bố cục sidebar đã thiết kế lại (xem "Quyết định đã chốt") và đã commit/push. Đợt sửa review 2 PR #10 (flag `from_library`, upload dialog, gọn code) đang ở working tree, chưa commit/push.

## Git

- Nhánh hiện tại: `feat/conversation-history`, đã rebase lên `origin/main` (`a63aa92`, sau PR #11/#12).
- Commit của tính năng trên nhánh: `a6a458b` (history), `7ad4723` (sidebar), `47830b3` (sửa review 1), `93f7b35` (quy ước plan).
- Push: đã push PR #10 tới `93f7b35`. Đợt sửa review 2 đang ở working tree, chưa commit/push.

## Cách chạy

```bash
source .venv/bin/activate
export TESSDATA_PREFIX="$PWD/.venvs/tessdata"
# Tuỳ chọn:
export CONVERSATION_DB_PATH="$PWD/logs/conversations.sqlite3"
export CONVERSATION_DEMO_USERS='[{"user_id":"demo-an","display_name":"Nguyễn Văn An"},{"user_id":"demo-binh","display_name":"Trần Thị Bình"}]'
streamlit run ui/app.py
```

Mặc định DB ở `logs/conversations.sqlite3`, hai tài khoản demo `demo-an`/`demo-binh`. Đây là chọn tài khoản thủ công, không phải đăng nhập bảo mật. Package `conversations` mới được thêm vào `pyproject.toml`; venv cũ cần chạy `pip install -e . --no-deps` một lần để editable finder nhận package mới (nếu không `streamlit run` báo `ModuleNotFoundError: No module named 'conversations'`).

Các lệnh đã chạy:

```bash
python -m unittest discover -s tests
ruff check .
ty check ingestion retrieval generation ui conversations
RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v
RUN_RERANK=1 python -m unittest tests.test_rerank -v
RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload tests.test_e2e_conversations tests.test_start_screen_layout -v
python -m unittest tests.test_feature_map -v
```

## Kiến trúc và file chính

Luồng hỏi: tài khoản/hội thoại đang chọn → đọc history SQLite + các runtime `unsaved` exchange đang hiển thị → sắp theo `created_at`, chọn tối đa 5 lượt/4.000 ký tự → rewrite câu follow-up (giữ cụm ngoặc kép) → retrieval bằng rewritten query → prompt có history giới hạn và chunk mới → QA JSONL → lưu exchange + snapshot vào SQLite. Chỉ chunk hiện tại là bằng chứng/citation. Lỗi đọc history hoặc rewrite thì không retrieval/answer, trả `SAFE_REWRITE_ERROR`.

| File | Việc |
|---|---|
| `conversations/store.py` | Schema `user_version=2`: bảng `users`, `conversations`, `exchanges`, `exchange_chunks` (`role` retrieved/chart_table), `exchange_charts`; migration v1→v2; `search_text` chuẩn hoá NFC/NFD; WAL, foreign key, busy timeout 5 s, connection riêng mỗi operation, transaction `BEGIN IMMEDIATE` |
| `conversations/repository.py` | CRUD/search (NFC/NFD)/rating scope theo user; soft delete; đọc chunk retrieved/chart_table riêng |
| `conversations/service.py` | Use case hội thoại/exchange/rating/chart; tạo hội thoại ở câu hỏi đầu; lưu `table_chunks` role `chart_table`; `append_exchange` tách `_stored_exchange`/`_insert_snapshots` cho gọn |
| `conversations/models.py`, `snapshots.py` | Round-trip Answer/Chunk/citation/chart/snapshot; `InvalidExchangeError` khi exchange không có outcome |
| `conversations/settings.py` | `CONVERSATION_DB_PATH`, `CONVERSATION_DEMO_USERS` |
| `generation/history.py`, `rewrite.py` | History giới hạn; prompt rewrite giữ ngoặc kép; `keep_quoted_phrases` phục hồi cụm từ bị model bỏ |
| `generation/answer.py`, `prompt.py` | Retrieval bằng rewritten query; history không phải nguồn; không history giữ CLI/eval |
| `ui/services/connection.py` | `connect` best-effort: DB hỏng/log lỗi trả `None`, không cache `None`; client/model/bảng/khoá dùng `st.cache_resource` |
| `ui/services/chart_sources.py` | `asks_for_chart`, `TABLE_KIND` (nguồn duy nhất), `chart_table_chunks` chụp bảng lúc hỏi |
| `ui/services/exchange_flow.py` | Ask/summarize (+`unsaved`), QA log, lưu best-effort, xoá hội thoại khi trả lời tạo hội thoại mới, rating reject/failure, logger `ui.services.exchange_flow` |
| `ui/services/conversation_service.py` | Adapter stored models ↔ UI `Exchange`; `history_exchanges`; chuyển `table_chunks` |
| `ui/services/api_types.py` | `Exchange` (thêm `table_chunks`), `LoadedConversation`, `RatingRejectedError`, re-export `InvalidTitleError`/chart models |
| `ui/components/account.py` | Menu tài khoản ở đáy sidebar: tài khoản demo, hướng dẫn |
| `ui/components/conversations.py` | Sidebar list/new/search, menu ⋯; không còn dialog |
| `ui/components/conversation_dialogs.py` | Dialog đổi tên/xoá mềm; chỉ hiện nguyên văn `InvalidTitleError`, log kỹ thuật ở logger riêng |
| `ui/components/reply_context.py` | `ReplyContext(api, user_id, exchange_id, saved_charts, chart_key)` + property `persist_charts`; giảm tham số chuỗi vẽ biểu đồ xuống ≤7 |
| `ui/components/charts/maker.py`, `answer.py`, `storage.py` | Chọn bảng theo `table_key`, vẽ từ snapshot, lưu/cập nhật một chart row; `render_chart_maker` nhận `ReplyContext` |
| `ui/components/exchange.py` | `AnsweredExchange` (chat mặc định `from_library=False`) box ghi kết quả an toàn khi bị ngắt, `waiting_questions`, render/rating an toàn, nguồn snapshot ưu tiên, sao chép/làm tiếp |
| `ui/state/session.py` | Lựa chọn tài khoản/hội thoại, transient, `AnsweredExchange`/`answered_box`/`settle_answered`, `WaitingHandle`/`begin_waiting`/`end_waiting` (dọn list/dict thuần, không đọc session state trong `finally`), `upload_dialog_open`/`mark_upload_dialog_open`/`reset_upload_dialog_open`, reset trạng thái báo cáo khi đổi tài khoản |
| `ui/records.py` | `merge_records` dùng chung cho `ui/views/chat.py` và `ui/services/exchange_flow.py` (bỏ trùng `merge_history`/`merge_exchanges`) |
| `ui/state/report.py` | Thêm `clear_report_state` xoá biểu đồ ghim/tài liệu chọn/bản nháp/phiên bản khi đổi tài khoản |
| `ui/views/chat.py` | `render_chat`; `settle_answered`; `load_history_for_view` giữ câu đang gõ/pending khi hội thoại bị xoá; `chat_input` key; gọi watcher dùng chung `watch_pending_answers`; sidebar dùng `st.container` |
| `ui/components/answer_watcher.py` | Fragment `watch_for_answer`/`watch_pending_answers` mỗi giây dùng chung cho Trợ lý và Tài liệu; không rerun khi `upload_dialog_open` |
| `ui/components/upload.py` | Dialog đánh dấu `upload_dialog_open` khi mở và clear qua `on_dismiss=close_upload_dialog`; view reset flag ở đầu full-script run để tránh kẹt `True` |
| `ui/views/library.py` | `summarize_into_history` dùng `ensure_active_user`, `AnsweredExchange(..., from_library=True)`/`settle_answered`, `WaitingHandle`; nhánh không có users capture `current_history()` trước khi tóm tắt; `render_library` settle `answered_box` và chỉ `open_chat()` khi item `from_library` còn đúng `generation`, gắn watcher dùng chung |
| `tests/conversation_ui_helpers.py` | Helper AppTest dùng chung cho 4 file test UI hội thoại (sidebar/restore/chart/memory) |

Hợp đồng: mọi thao tác có `user_id`; `ask/summarize` với `conversation_id=""` tạo hội thoại và trả ID trên `Exchange`; `ask(question, user_id, conversation_id, unsaved=())`. `Exchange.table_chunks` là tuple `Chunk` chụp lúc hỏi, không vào prompt/history/QA log; exchange cũ không có `table_chunks` fallback `answer.chunks`. `qa.jsonl` vẫn append-only. Exchange tạm không có `exchange_id`; exchange đã persist có `conversation_id` và `exchange_id`.

## Kết quả test / đo

Sau khi sửa review đợt 2 PR #10 (28/12):

- `python -m unittest discover -s tests`: **Ran 906 tests — OK (skipped=22)**.
- `ruff check .`: **All checks passed**; `ty check ingestion retrieval generation ui conversations`: **All checks passed**.
- `RUN_E2E=1 tests.test_e2e_conversations`: **6/6 OK** (thêm test answer về khi đang mở dialog Thêm tài liệu).

Sau khi thiết kế lại sidebar (đã commit):

- Unit/UI test, chạy thành 4 phần song song: 885 test, OK, `skipped=20`. `ruff`, `ty` sạch.
- `RUN_E2E=1`, `tests.test_e2e_conversations tests.test_e2e tests.test_e2e_upload`: 13/13 trong 167,7 giây. `tests.test_start_screen_layout`: 3/3.
- Căn trái tên trong menu tài khoản (chỉ CSS) sửa khi E2E đang chạy; đã kiểm lại bằng ảnh chụp trình duyệt.

Trước khi thiết kế lại sidebar:

Lần chạy cuối sau khi rebase lên `origin/main` (`9bb2997`, có responsive PR #9):

- `python -m unittest discover -s tests`: **Ran 879 tests in 30.148s — OK**, `skipped=21` là các test live/E2E/model có điều kiện; từng nhóm được chạy riêng bên dưới.
- `ruff check .`: **All checks passed**.
- `ty check ingestion retrieval generation ui conversations`: **All checks passed**.
- `RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v`: **3 tests — OK**.
- `RUN_RERANK=1 python -m unittest tests.test_rerank -v`: **9 tests — OK**, gồm model thật.
- `RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload tests.test_e2e_conversations tests.test_start_screen_layout -v`: **17 tests in 185.405s — OK**, không skip/fail (gồm 3 layout test responsive mới từ main).
- `python -m unittest tests.test_feature_map -v`: **5 tests — OK**.
- `git diff --check`: sạch.

Kiểm tra thực tế ngoài unit/AppTest:

- **Model thật, follow-up ngoặc kép:** hỏi `Hợp đồng thuê căn hộ A-1205 có thời hạn bao lâu?` → nguồn `data/hop_dong_thue/hop_dong_thue_can_A-1205.docx`; hỏi tiếp `Nội dung chính của “Hợp đồng thuê căn hộ A-1205” là gì?` → rewritten giữ đúng ngoặc kép, nguồn chỉ còn file A-1205, `quoted_source` trả đúng file.
- **DB lịch sử hỏng trên trình duyệt thật:** khởi động app với `CONVERSATION_DB_PATH` trỏ file rác; cả `/`, `/tai-lieu`, `/bao-cao` mở được, không có `stException`; log có `Opening the conversation database failed`; file DB hỏng không bị xoá/sửa.
- **E2E trình duyệt thật:** nút hội thoại vẫn hiện khi spinner đang chạy; gõ ô tìm hội thoại khi câu trả lời đang chạy thì câu trả lời tự hiện không cần bấm; trình duyệt B xoá hội thoại khi trình duyệt A đang gõ thì câu được giữ ở ô hero; hai browser context đồng bộ sau refresh/thao tác; restart Streamlit khôi phục hội thoại/snapshot/rating/chart sau khi xoá file gốc và collection tạm.
- **Biểu đồ nhiều bảng:** AppTest `ChartPersistenceUiTest` kiểm tra hỏi "Vẽ biểu đồ" với 2 bảng, retrieval chỉ trả một bảng, chọn bảng 2, chạy lại vẫn bảng 2; bảng 2 phần 4 dòng đổi qua lại vẫn đủ dòng; mở lại Qdrant rỗng vẫn đủ lựa chọn; exchange cũ fallback `answer.chunks` (chưa chạy tay riêng trên trình duyệt cho kịch bản nhiều bảng).

Các số test không phải số đo chất lượng câu trả lời/retrieval; chưa chạy lại bộ eval 231 câu cho thay đổi memory.

## Quyết định đã chốt

- SQLite stdlib trên một server/instance: đủ cho demo nhiều thiết bị qua cùng backend, không thêm dependency/service.
- Tài khoản cấu hình sẵn, chọn thủ công: chỉ tách dữ liệu logic/UI, không giả lập authentication.
- F1: DB lịch sử lỗi thì app chạy không lịch sử, chỉ log, không cảnh báo UI; không tự xoá/tạo lại DB.
- F2–F4: snapshot `table_chunks` lúc hỏi, role riêng trong `exchange_chunks`; schema v2 không sửa schema v1; không cứu snapshot cũ đã thiếu dòng; chart chỉ đọc snapshot/fallback chunks, chọn bảng theo key.
- F6: đổi tài khoản xoá cả state báo cáo tạm; đổi hội thoại cùng tài khoản giữ nguyên.
- F7–F11: giữ box kết quả ngoài tham chiếu session, `settle_answered` idempotent/không clear list; câu hỏi bị ngắt hoặc hội thoại bị xoá không làm mất câu trả lời; hội thoại bị xoá khi trả lời lưu vào hội thoại mới; câu đang gõ giữ ở ô hero, câu từ nút được queue lại; history đọc lỗi không fallback câu gốc.
- F12: giữ cụm ngoặc kép bằng prompt + code; model thật trong lần kiểm tra đã tự giữ dấu ngoặc, fallback code vẫn được unit test bảo đảm.
- F13: rating lưu lỗi vẫn sáng nút theo click trong session và ghi QA; rating bị từ chối raise `RatingRejectedError`, không ghi QA, không sáng nút; lưu thành công xoá override session.
- F14: tìm kiếm dùng `clean_text` NFC cho cả dữ liệu lẫn query, không tìm không dấu.
- F15: danh sách hội thoại dùng `st.container` (không dùng `st.empty`), đã xác nhận trên Chromium thật.
- Sidebar chỉ giữ thứ để di chuyển (trang, hội thoại); thứ để đọc hoặc cài đặt chuyển đi. Bỏ mục "Tài liệu (N)" vì trùng trang Tài liệu; cảnh báo file chuyển sang đầu trang Tài liệu, để lại chấm trên menu; tài khoản demo và hướng dẫn vào menu ở đáy, có ở cả ba trang. User đã duyệt cách phân loại này.
- Đổi tên/xoá nằm trong menu ⋯ của hội thoại đang mở. Hai menu (⋯ và tài khoản) đổi key khi mở dialog để tự đóng: popover thường ở lại sau lưng dialog, còn `on_change="rerun"` đã thử và vẫn sót khi bấm nhanh.
- Câu hỏi đầu tiên hiện ngay trong danh sách bằng dòng tạm chưa bấm được; không tạo hội thoại trong SQLite trước khi trả lời, để lỗi giữa chừng không để lại hội thoại rỗng.
- C1: chỉ backend kiểm tra tiêu đề; UI bắt `InvalidTitleError` qua re-export `api_types`.
- C2–C5: dialog tách file, `ReplyContext` gom tham số, cleanup session/logger/chuỗi, test UI tách 4 file + helper (47 test trước và sau bằng nhau).

## Giới hạn đã biết

- CSS sidebar dựa vào DOM của Streamlit 1.68.0; chiều cao danh sách trừ cứng 400px cho các phần còn lại.
- Bấm icon tìm phải bấm thêm vào ô nhập mới gõ được (Streamlit không có autofocus).
- Khi đang lọc mà hội thoại đang mở không có trong kết quả thì không có menu ⋯; xoá chữ tìm để hiện lại.
- Không bảo mật danh tính: người dùng có thể tự chọn tài khoản demo khác.
- Một instance/SQLite local; chưa phù hợp nhiều replica, realtime hoặc đồng bộ tức thì.
- Xoá mềm chỉ ẩn; chưa có khôi phục, xoá thật hoặc retention/purge.
- Exchange tạm khi DB lỗi có thể mất sau refresh/restart và không có cảnh báo UI theo yêu cầu; nếu hội thoại bị xoá thì chưa khôi phục hội thoại cũ.
- Không snapshot file gốc; file đã xoá chỉ còn excerpt/chunk snapshot, nút tải file bị khoá.
- Không lưu snapshot biểu đồ đã bị ghi thiếu dòng trước F2; không persist report draft/pinned report charts, không export hội thoại, không search semantic, không phân quyền tài liệu.
- Chưa chạy lại bộ eval chất lượng câu trả lời đầy đủ sau thay đổi memory.

## Việc tiếp theo

- Nếu đưa lên production: thay tài khoản demo bằng authentication thật, bổ sung authorization và DB dùng chung khi cần nhiều instance.
- Chạy eval chất lượng/retrieval cho các kịch bản follow-up trước khi thay đổi thêm memory.
- Nếu có yêu cầu vòng đời dữ liệu: thiết kế khôi phục/xoá thật và retention cho hội thoại xoá mềm.

## File chỉ có trên máy

- `logs/conversations.sqlite3`, các file `-wal`/`-shm` khi app chạy: dữ liệu hội thoại runtime, gitignore; test không dùng file này.
- `logs/qa.jsonl`: QA log thật, gitignore.
- `.venvs/tessdata/`, `.venvs/fastembed/`, `.qdrant/`: OCR/model/kho phục vụ chạy và live/E2E test.
