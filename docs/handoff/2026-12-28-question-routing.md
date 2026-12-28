# Handoff: Phân loại câu hỏi trước khi tìm tài liệu (routing) (28/12/2026)

Thêm bước phân loại câu xã giao trước retrieval để trả lời ngay câu chào hỏi, cảm ơn, tạm biệt hoặc hỏi về chính trợ lý mà không tìm tài liệu và không viết lại câu hỏi; câu tài liệu vẫn đi đúng luồng cũ. Phạm vi gồm phân loại, trả lời xã giao, lọc lượt xã giao khỏi chat memory và bộ eval phân loại; không gồm streaming, trả lời câu hỏi danh sách tài liệu hay kiến thức chung. Plan gốc: `docs/plans/2026-12-28-question-routing.md` (gitignore).

## Trạng thái

Xong Bước 1–5 của plan trên nhánh `feat/question-routing`, đã push và mở PR vào `main` (chưa merge). Review độc lập bởi agent thứ hai: 0 lỗi quan trọng, 4 lỗi nhỏ — hai đã sửa trong task này (tên hai test honesty trong `tests/test_answer.py`/`tests/test_answer_memory.py`, và `eval/routing.py` không còn dừng cả lần chạy khi một câu lỗi không có `hint`), một chấp nhận là giới hạn đã biết (`Answer.is_small_talk` suy từ `chunks == ()`), một chính là handoff này.

## Git

- Nhánh hiện tại: `feat/question-routing`, tạo từ `origin/main` tại `359e593` (merge PR #10).
- Đã commit, push và mở PR vào `main` ngày 28/12/2026; chưa merge.

## Cách chạy

```bash
source .venv/bin/activate
python -m unittest discover -s tests
ruff check .
ty check ingestion retrieval generation ui conversations
python -m unittest tests.test_feature_map
python -m eval.routing            # cần Ollama, chạy một mình, tuần tự
python -m eval.answers --limit 5  # cần Ollama và kho đã nạp; ghi report vào eval/reports/ (gitignore)
```

E2E cần Ollama, Qdrant, Chromium (`python -m playwright install chromium`) và `TESSDATA_PREFIX` trỏ thư mục có `vie.traineddata` (tessdata_best) cạnh `eng`, `osd`, `configs`, `tessconfigs`:

```bash
RUN_E2E=1 TESSDATA_PREFIX="$TESSDATA_PREFIX" python -m unittest tests.test_e2e -v
RUN_E2E=1 TESSDATA_PREFIX="$TESSDATA_PREFIX" python -m unittest tests.test_e2e_upload -v
RUN_E2E=1 TESSDATA_PREFIX="$TESSDATA_PREFIX" python -m unittest tests.test_e2e_conversations -v
```

E2E chạy tuần tự vì dùng chung một Ollama; mỗi module tự mở Streamlit ở port ngẫu nhiên và tự tắt, dùng DB/QA log/upload tạm; `test_e2e_upload` và `test_e2e_conversations` dùng Qdrant prefix ngẫu nhiên và tự xoá sau khi xong. Các lệnh trên đã chạy thực tế trong lần kiểm chứng 28/12/2026; E2E dùng `TESSDATA_PREFIX` tạm tạo ngoài repo, không đụng Streamlit đang chạy trên cổng 8501.

## Kiến trúc và file chính

Luồng hỏi:

1. `answer_question(question, retriever, chat, history=())` gọi `is_small_talk(question, chat)` trên câu gốc trước `select_history`/`rewrite_question`.
2. `is_small_talk` gửi `ROUTE_SYSTEM_PROMPT` và tin nhắn user `Tin nhắn: <question>` qua `complete`; chỉ reply đúng `CHAT` sau `strip` mới là xã giao, mọi reply khác (kể cả rỗng hoặc câu dài chứa chữ `CHAT`) là tìm tài liệu. Lỗi Ollama raise `OllamaError`, không bắt lại.
3. Nếu là xã giao: `small_talk_reply(question, chat)` dùng `SMALL_TALK_SYSTEM_PROMPT` với user là nguyên câu hỏi; trả `Answer(text=reply, citations=(), cited=True, not_found=False, chunks=())`, không gọi retriever và không viết lại câu hỏi.
4. Nếu không phải xã giao: giữ nguyên luồng cũ `select_history` → `rewrite_question` (nếu có lịch sử) → retriever với câu đã viết lại → `build_messages` → chat → trích dẫn; `Answer.rewritten_question` như cũ.
5. `Answer.is_small_talk` là `not chunks and not not_found`. `turns_from_exchanges` trong `generation/history.py` bỏ lượt có `answer.is_small_talk` khi dựng lịch sử cho rewrite/answer prompt; câu trả lời dạng chuỗi vẫn giữ. Lượt xã giao vẫn lưu trong SQLite và vẫn hiện trên màn hình; schema SQLite không đổi.
6. `eval/routing.py` đo classifier trên 63 câu tự soạn (có `label` + `group`) và 248 câu eval (`golden`, `sample`, `contract`, `out_of_scope`, nhãn mong đợi `SEARCH`), gọi model tuần tự. Theo mẫu `answer_one` của `eval/answers.py`: `ServiceError` có `hint` dừng cả lần chạy; lỗi khác (timeout, Ollama 500, lỗi không hint) được ghi log, tính là câu sai của câu đó, hiện `lỗi: ...` trong danh sách câu sai và chạy tiếp.

| File | Việc |
|---|---|
| `generation/routing.py` | `ROUTE_SYSTEM_PROMPT`, `SMALL_TALK_LABEL` (`CHAT`), `route_messages`, `is_small_talk`; `SMALL_TALK_SYSTEM_PROMPT`, `small_talk_messages`, `small_talk_reply`; tất cả gọi `complete` (`generation/model_call.py`) |
| `generation/answer.py` | `answer_question` gọi classifier trước khi đọc lịch sử, nhánh xã giao trả `Answer` ngay không retrieval/rewrite; `Answer.is_small_talk` |
| `generation/history.py` | `turns_from_exchanges` bỏ lượt có `answer.is_small_talk`, vẫn nhận answer dạng chuỗi |
| `eval/routing.py` | CLI `python -m eval.routing [--limit N]`: `load_routing_questions`, `load_eval_questions`, `load_all`, `classify`, `measure_question`, `failed_row`, `measure_all`, `group_lines`, `wrong_lines`, `median_seconds`, `report_lines`, `run`, `main`; xử lý lỗi theo mẫu `answer_one` |
| `eval/routing_questions.json` | 63 câu tự soạn tay (`question`, `label`, `group`): 25 xã giao (`CHAT`), 13 nối tiếp, 15 dễ nhầm, 10 câu lai (`SEARCH`) |
| `tests/chat_fakes.py` | Helper dùng chung `route_reply(messages)`: trả `AIMessage("SEARCH")` khi system là `ROUTE_SYSTEM_PROMPT`, không ghi vào `sent` và không tiêu thụ kịch bản |
| `tests/test_routing.py`, `tests/test_eval_routing.py` | Test classifier, prompt, lỗi Ollama, đọc/ghi điểm, bảng nhóm, câu sai, trung vị, xử lý lỗi một câu và chạy tiếp; chat giả |
| `tests/test_answer.py`, `tests/test_answer_memory.py`, `tests/test_generation_history.py`, `tests/test_conversation_api.py`, `tests/test_ask.py`, `tests/test_chat_view.py` | Test nhánh xã giao/SEARCH, lọc lịch sử, CLI/UI; các chat giả `FixedChat`, `RecordingChat`, `FailOnSecond`, `DeletingChat`, `AnswerThenFail` dùng `route_reply`; test honesty đã đổi tên để nói đúng số lời gọi; fixture `answer()` trong `test_generation_history.py` thêm chunk |
| `tests/conversation_fixtures.py`, `tests/test_answers.py` | Chat giả dùng `route_reply` cho lời gọi classifier |

Hợp đồng cho bước sau: chỉ `CHAT` sau `strip` mới là xã giao; câu xã giao có `Answer.chunks == ()`, `citations == ()`, `cited=True`, `not_found=False`, `rewritten_question == ""`; lỗi phân loại là `OllamaError` (có `hint` khi Ollama tắt/thiếu model) và dừng trước retrieval/rewrite; UI/CLI chỉ cần vẽ `answer.text` vì không có nguồn/cảnh báo/biểu đồ, vẫn có nút đánh giá và "Làm tiếp". `eval.routing` phân biệt lỗi có `hint` (dừng, exit 1) với lỗi khác (một câu sai, chạy tiếp).

## Kết quả test / đo

Kiểm chứng cuối ngày 28/12/2026 trên working tree (đã chạy thật):

- Unit/UI test: **948 chạy / 0 fail / 22 skip** (86 module, chạy song song tối đa 4 tiến trình).
- `ruff check .`: **All checks passed!**
- `ty check ingestion retrieval generation ui conversations`: **All checks passed!**
- `python -m unittest tests.test_feature_map`: **5 test — OK**.
- E2E (`RUN_E2E=1`, chạy từng module một, `TESSDATA_PREFIX` tạm): `tests.test_e2e` **8/8 OK** (95,630 s), `tests.test_e2e_upload` **1/1 OK** (15,457 s), `tests.test_e2e_conversations` **6/6 OK** (73,160 s) — tổng 15/15, không fail/skip. Sau khi chạy, Qdrant chỉ còn `chunks`/`files` thật, không còn collection `e2e_*`, không còn tiến trình test; Streamlit 8501 của người dùng không bị đụng.
- `python -m eval.routing` (đầy đủ, chạy một mình): **310/311 câu đúng**, trung vị **0,34 s/lần gọi**; đạt ngưỡng (248/248 câu eval vào `SEARCH`, mọi câu `nối tiếp`/`dễ nhầm`/`câu lai` đúng, `xã giao` ≥ 23/25). Chi tiết nhóm: `xã giao` 24/25, `nối tiếp` 13/13, `dễ nhầm` 15/15, `câu lai` 10/10, `eval` 248/248. Câu sai duy nhất: **"haha hay đấy" → SEARCH (mong đợi CHAT)** — câu này được tìm tài liệu thay vì trả lời trực tiếp. 63 câu `routing_questions.json` là câu **tự soạn tay, không phải câu hỏi thật của người dùng**.
- `python -m eval.answers --limit 5`: exit 0, **5/5 tìm ra**, **4/5 đủ bằng chứng**, 0 lỗi, giây TB 9,8 s (câu `note` 0/1); report `eval/reports/answers-2026-12-28-201451.jsonl` nằm trong thư mục ignored. Lần chạy này chỉ xác nhận đường eval còn chạy, không phải đánh giá chất lượng toàn bộ.

Hội thoại thật 5 lượt qua `ApiClient.ask` (user `demo-an`, kho thật, QA log + SQLite tạm, script đặt ngoài repo; ngày 28/12/2026):

| # | Câu hỏi | Giây | Tìm tài liệu? | Câu viết lại | not_found | cited | Số nguồn | 200 ký tự đầu câu trả lời |
|---|---|---|---|---|---|---|---|---|
| 1 | `hi` | 2,60 | không | `` | false | true | 0 | Xin chào! Tôi là trợ lý hỗ trợ trả lời các câu hỏi và tóm tắt tài liệu nội bộ mà bạn đã cung cấp. Bạn cần tôi giúp gì hôm nay? |
| 2 | `làm sao để được làm việc từ xa ?` | 20,02 | có (query y nguyên câu hỏi) | `` | false | true | 3 (5 chunk) | Để được làm việc từ xa, nhân viên phải đáp ứng các điều kiện sau: `\n`1. Đã hoàn thành thử việc và không thuộc kế hoạch cải thiện hiệu suất đang có hiệu lực [2]. `\n`2. Công việc có thể thực hiện ngoài văn ph |
| 3 | `cảm ơn bạn nhé` | 2,41 | không | `` | false | true | 0 | Xin chào! Rất vui được đồng hành cùng bạn trong việc tìm kiếm và tóm tắt các tài liệu nội bộ. Bạn cần hỗ trợ gì thêm không? |
| 4 | `vậy ai duyệt ?` | 14,51 | có | Quá trình đăng ký làm việc từ xa, bước nào là Quản lý trực tiếp phê duyệt, từ chối hoặc đề nghị điều chỉnh trong năm ngày làm việc [3]? | false | true | 1 (5 chunk) | Quá trình phê duyệt được thực hiện bởi **Quản lý trực tiếp** (đánh giá nhu cầu, hiệu suất và phê duyệt trong năm ngày làm việc) [1]. Ngoài ra, nếu lịch làm việc khác với tiêu chuẩn hoặc kéo dài trên b |
| 5 | `bạn có thể làm những gì` | 3,88 | không | `` | false | true | 0 | Xin chào! Tôi là trợ lý hỗ trợ trả lời các câu hỏi từ tài liệu nội bộ và tóm tắt tài liệu cho bạn. Nếu cần hỗ trợ thêm về các lĩnh vực khác, tôi rất tiếc nhưng không thể thực hiện được. |

Kết quả đúng kỳ vọng: lượt 1, 3, 5 không tìm tài liệu; lượt 2 không bị viết lại; lượt 4 được viết lại từ câu 2 (có "làm việc từ xa", không nhắc "cảm ơn"); đọc lại SQLite thấy đủ 5 exchange, QA log tạm 5 dòng.

Trước thay đổi (coordinator đo trên cùng máy, cùng model `qwen3.5:9b-mlx`, chạy trong process): `"hi"` **21,5 s** và ra "không tìm thấy"; `"xin chào"` **13,3 s**; `"bạn có thể làm những gì"` **18,5 s** kèm câu trả lời lạc đề; `"cảm ơn bạn nhé"` **6,2 s**; khi có lịch sử, bước rewrite biến `"hi"` thành câu hỏi về làm việc từ xa.

Các số trên không chứng minh chất lượng cho câu hỏi người dùng thật: bộ 63 câu routing là câu tự soạn, bảng 5 lượt chỉ là một lần chạy đơn, `eval.routing` chỉ đo phân loại, và chưa chạy lại toàn bộ `eval.answers` đầy đủ sau thay đổi.

## Quyết định đã chốt

- Dùng LLM phân loại (không dùng danh sách từ khoá) vì từ khoá không xử lý được câu lai như "cảm ơn, ai ký hợp đồng?".
- Đặt phân loại trong `answer_question` để UI, CLI và eval cùng đi qua một chỗ; phân loại trước `rewrite_question` và chỉ nhìn câu hỏi hiện tại vì rewrite là nơi làm hỏng câu xã giao.
- Chỉ kết quả đúng `CHAT` sau `strip` mới bỏ qua tìm kiếm; mọi kết quả khác đi tìm tài liệu, vì xếp nhầm câu tài liệu vào `CHAT` là lỗi nặng nhất (người dùng mất câu trả lời). Khi không chắc, prompt chọn `SEARCH`.
- Lỗi Ollama khi phân loại thì báo `OllamaError` như cũ, không chạy tiếp vì bước sau cũng dùng cùng Ollama.
- Hai lần gọi model (phân loại rồi trả lời), không gộp một: câu trả lời xã giao không lọt vào prompt tài liệu và nhãn dễ kiểm bằng eval. Đã cân nhắc và bỏ `create_agent` (Phase 7 đo mất 2 câu, chậm thêm 5,2 s mỗi câu).
- Không đổi schema SQLite: đọc lại lượt xã giao từ snapshot cho `chunks == ()`, `cited=True`, `not_found=False`; `turns_from_exchanges` lọc theo `Answer.is_small_talk` để rewrite/answer prompt không thấy lượt xã giao, còn màn hình vẫn hiện.
- `eval.routing` xử lý lỗi giống `eval/answers.py::answer_one`: lỗi có `hint` dừng cả lần chạy; lỗi khác ghi log, tính một câu sai, hiện lỗi trong danh sách sai và chạy tiếp để không mất kết quả các câu khác.
- Sửa honesty của test: `test_empty_index_propagates_without_sending_an_answer_prompt_after_one_classifier_call` và `test_without_history_uses_the_original_question_and_one_answer_call_besides_classifier` giữ nguyên assertion cũ, thêm đếm `route_calls` trên `FixedChat`; không đổi kỳ vọng test cũ nào.
- Prompt trả lời xã giao cố ý không nhắc báo cáo so sánh vì `docs/plans/2026-12-28-remove-report.md` định gỡ tính năng đó; nếu không gỡ nữa thì thêm vào prompt.

## Giới hạn đã biết

- `Answer.is_small_talk` đang suy từ `chunks == ()` và `not not_found`, nên nếu có retriever trả về 0 tài liệu thì câu trả lời đó cũng bị coi là xã giao. Retriever hiện tại không thể trả 0 với kho không rỗng nên đã chấp nhận; nếu sau này thêm retriever có thể trả rỗng thì thay bằng một cờ tường minh trên `Answer` (cần đổi schema SQLite để cờ sống sót sau khi đọc lại từ DB).
- 63 câu trong `eval/routing_questions.json` là câu tự soạn tay, chưa phải câu người dùng thật; câu "haha hay đấy" hiện bị tìm tài liệu thay vì trả lời trực tiếp.
- "bạn có những tài liệu nào?" vẫn đi tìm chunk tài liệu và chưa được trả lời tốt (plan để nhánh thứ ba sau).
- Kiến thức chung như "thủ đô nước Pháp là gì?" cố ý vẫn báo "không tìm thấy" vì bot chỉ trả lời từ tài liệu.
- Câu hỏi tài liệu vẫn mất khoảng 14–20 s (bảng trên: 20,02 s và 14,51 s); streaming câu trả lời là bước tiếp theo được đề xuất.
- Prompt xã giao hiện không nhắc báo cáo so sánh (chờ quyết định gỡ hay giữ báo cáo).
- Một Ollama local phải chạy tuần tự; đổi `CHAT_MODEL` hoặc prompt routing cần chạy lại `python -m eval.routing`.

## Việc tiếp theo

- Thêm streaming câu trả lời để giảm thời gian chờ câu hỏi tài liệu (hiện 14–20 s).
- Rerun `python -m eval.routing` mỗi khi đổi `CHAT_MODEL` hoặc sửa prompt routing; nếu đổi model nên theo dõi các câu xã giao/dễ nhầm bằng bộ 63 câu và 248 câu eval.
- Xử lý câu hỏi danh sách tài liệu ("bạn có những tài liệu nào?") bằng nhánh riêng nếu muốn trả lời tốt hơn.
- Nếu thêm retriever có thể trả 0 tài liệu: chuyển `is_small_talk` sang cờ tường minh trên `Answer` và thêm migration SQLite để giữ cờ sau reload.
- Bổ sung dần câu người dùng thật vào bộ `routing_questions.json` sau khi có log thật (không đọc/cop từ `logs/qa.jsonl` khi chưa ẩn danh).

## File chỉ có trên máy

- `docs/plans/2026-12-28-question-routing.md`: plan của tính năng (gitignore).
- `docs/plans/2026-12-28-remove-report.md`: plan gỡ báo cáo so sánh đang chờ quyết định (gitignore), ảnh hưởng nội dung prompt xã giao.
- `logs/qa.jsonl`, `logs/conversations.sqlite3`: dữ liệu runtime thật, gitignore; test/E2E dùng đường dẫn tạm, không đọc/ghi file thật.
- `eval/reports/answers-2026-12-28-201451.jsonl`: report của lần chạy `eval.answers --limit 5` ngày 28/12/2026, nằm trong thư mục `eval/reports/` đã gitignore.
- `.venvs/tessdata/`, `.venvs/fastembed/`, `.qdrant/`, `data/`: dữ liệu OCR/model/kho/tài liệu phục vụ chạy và E2E.
