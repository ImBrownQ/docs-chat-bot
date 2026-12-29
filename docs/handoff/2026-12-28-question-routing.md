# Handoff: Phân loại câu hỏi trước khi tìm tài liệu (routing) (29/12/2026)

Thêm bước phân loại trước retrieval để trả lời ngay câu chào hỏi, cảm ơn, phản ứng (khen/chê/chửi) hoặc hỏi về chính trợ lý mà không tìm tài liệu và không viết lại câu hỏi; câu tài liệu vẫn đi đúng luồng cũ. Bản 29/12/2026 mở rộng từ một nhãn CHAT/SEARCH sang nhiều nhãn hành động REACT/SOCIAL/ASK trong một lần gọi, có nhìn lượt trước trong hội thoại; với câu xã giao/phản ứng, thêm một lời gọi phân loại thái độ (NEGATIVE/POSITIVE/QUESTION/NEUTRAL) trước khi trả lời. Phạm vi gồm phân loại, trả lời xã giao/phản ứng, lọc lượt xã giao khỏi chat memory và bộ eval phân loại; không gồm streaming, trả lời câu hỏi danh sách tài liệu hay kiến thức chung. Plan gốc: `docs/plans/2026-12-28-question-routing.md` (gitignore).

## Trạng thái

Bản 28/12/2026 (phân loại một nhãn CHAT/SEARCH, trả lời xã giao, lọc khỏi memory, eval 63 câu + 248 câu eval) xong, đã push và mở PR #13 (chưa merge). Review độc lập bởi agent thứ hai ngày 28/12: 0 lỗi quan trọng, 4 lỗi nhỏ — hai đã sửa (tên hai test honesty trong `tests/test_answer.py`/`tests/test_answer_memory.py`, và `eval/routing.py` không dừng cả lần chạy khi một câu lỗi không có `hint`), một chấp nhận là giới hạn đã biết (`Answer.is_small_talk` suy từ `chunks == ()`), một là chính handoff.

Bản 29/12/2026 đã commit và push lên `feat/question-routing`, thuộc PR #13 (chưa merge): đa nhãn REACT/SOCIAL/ASK, nhìn lượt trước, eval mở rộng, prompt trả lời xã giao đã bỏ luật chê/chửi và thêm **lời gọi phân loại thái độ** riêng trong nhánh xã giao. `eval.routing` **đạt ngưỡng** (412/414; SEARCH 317/317, CHAT 85/87 = 97,7%; còn 2 misses CHAT `ok`, `sai bet`); `ROUTE_SYSTEM_PROMPT` đã được coordinator **đóng băng**. Blind 120 câu của coordinator: **60/60 SEARCH, 56/60 CHAT**. Reply prompt + attitude call đã qua live 9 tin nhắn × 4 lượt trước khác nhau (20/20 câu chê/chửi trả về đúng hằng số, 16 reply còn lại bình thường) và qua đủ unit/ruff/ty.

## Git

- Nhánh hiện tại: `feat/question-routing`, tạo từ `origin/main` tại `359e593` (merge PR #10); PR #13 đang mở trên `main`.
- Trước đợt 29/12: working tree sạch ở `b8cb394` (`ce33537` feat routing, `b8cb394` docs handoff).
- Đợt 29/12 (và follow-up attitude/--limit/relabel): đã commit và push lên PR #13; chưa merge.

## Cách chạy

```bash
source .venv/bin/activate
python -m unittest discover -s tests
ruff check .
ty check ingestion retrieval generation ui conversations
python -m unittest tests.test_feature_map
python -m eval.routing            # cần Ollama, chạy một mình, tuần tự; exit 1 nếu ngưỡng không đạt; --limit N in "ngưỡng không đánh giá" và exit 0 (trừ lỗi dịch vụ)
python -m eval.answers --limit 5  # cần Ollama và kho đã nạp; ghi report vào eval/reports/ (gitignore)
```

E2E cần Ollama, Qdrant, Chromium (`python -m playwright install chromium`) và `TESSDATA_PREFIX` trỏ thư mục có `vie.traineddata` (tessdata_best) cạnh `eng`, `osd`, `configs`, `tessconfigs`:

```bash
RUN_E2E=1 TESSDATA_PREFIX="$TESSDATA_PREFIX" python -m unittest tests.test_e2e -v
RUN_E2E=1 TESSDATA_PREFIX="$TESSDATA_PREFIX" python -m unittest tests.test_e2e_upload -v
RUN_E2E=1 TESSDATA_PREFIX="$TESSDATA_PREFIX" python -m unittest tests.test_e2e_conversations -v
```

E2E chạy tuần tự vì dùng chung một Ollama; mỗi module tự mở Streamlit ở port ngẫu nhiên và tự tắt, dùng DB/QA log/upload tạm; `test_e2e_upload` và `test_e2e_conversations` dùng Qdrant prefix ngẫu nhiên và tự xoá sau khi xong. Lần chạy 28/12 đã chạy đủ 3 module E2E (15/15); ngày 29/12 agent test chạy lại đủ 3 module (15/15); worker viết code không chạy lại E2E, chỉ chạy unit/ruff/ty/feature_map, `eval.routing` và live attitude/reply.

## Kiến trúc và file chính

Luồng hỏi:

1. `answer_question(question, retriever, chat, history=())` gọi `selected_history = select_history(history)` trước, rồi `is_small_talk(question, chat, selected_history)` trên câu hỏi gốc, trước `rewrite_question`.
2. `is_small_talk` lấy đúng lượt cuối của `selected_history`, cắt bằng `clip_turn` của `generation/history.py` tới `ROUTING_HISTORY_CHARS = 600` ký tự (câu hỏi + trả lời; câu trả lời dài/tóm tắt bị cắt có dấu `…`). Không có lịch sử thì user message chỉ là `Tin nhắn mới nhất: <câu hỏi>`; có lượt trước thì thêm khối `Lượt trước\nNgười dùng: ...\nTrợ lý: ...\n\n` trước tin nhắn mới nhất (giống `with_context` của prototype).
3. `ROUTE_SYSTEM_PROMPT` (đã đóng băng) yêu cầu model liệt kê MỌI hành động của tin nhắn mới nhất, cách nhau bằng dấu phẩy, trong {`REACT`, `SOCIAL`, `ASK`}: REACT là thái độ/cảm xúc với câu trả lời/trợ lý (khen/chê/mỉa mai/giận/ngạc nhiên/mất tin tưởng/phàn nàn chung chung); SOCIAL là chào hỏi/cảm ơn/tạm biệt/hỏi về chính trợ lý; ASK là hỏi nội dung tài liệu, nêu chủ đề (kể cả cụm danh từ đứng một mình), đưa chi tiết/con số/tên gọi, nhắc lại chủ đề đã hỏi kể cả trong lời chê trách, nhờ trợ lý giúp, yêu cầu làm tiếp/làm lại/kiểm tra lại. Prompt nói rõ tin nhắn vừa thái độ vừa nêu nội dung thì có cả REACT và ASK; câu hỏi yêu cầu xác nhận/kiểm chứng là ASK còn cảm thán ngạc nhiên/mất tin tưởng là REACT; mọi tin nhắn phải có ít nhất một nhãn, không rõ REACT hay SOCIAL thì liệt kê ASK. Không dùng danh sách từ khoá, tin nhắn mẫu hay pattern cứng trong code/prompt.
4. `parse_actions(reply)` tách theo dấu phẩy, `strip` từng phần, chấp nhận khoảng trắng; trả về tập rỗng nếu reply rỗng, có nhãn lạ hoặc thêm chữ khác. Chỉ là xã giao khi tập hành động **không rỗng và tập con của {REACT, SOCIAL}**; nếu có `ASK`, reply rỗng, nhãn lạ hoặc câu thừa thì đi tìm tài liệu. Lỗi Ollama raise `OllamaError`, không bắt lại.
5. Trong nhánh xã giao/phản ứng, `small_talk_reply(question, chat, selected_history)` (giữ nguyên chữ ký cho `answer.py`) gọi thêm một lời gọi ngắn `attitude_messages` với `ATTITUDE_SYSTEM_PROMPT` (cùng context lượt trước, cùng `with_context`). Chỉ khi reply **đúng chính xác** `NEGATIVE` (sau `strip`) thì trả ngay hằng số `NEGATIVE_REPLY` = "Xin lỗi vì câu trả lời chưa làm bạn hài lòng. Tôi sẽ ghi nhận góp ý này để tối ưu cho những lần sau." và **không gọi model trả lời thêm**. Mọi reply khác (POSITIVE, QUESTION, NEUTRAL, rỗng, lạ, câu thừa) đi tiếp `SMALL_TALK_SYSTEM_PROMPT` như cũ. `SMALL_TALK_SYSTEM_PROMPT` đã bỏ hết luật chê/chửi/xin lỗi; chỉ còn "Không xin lỗi và không nhắc đến góp ý hay việc cải thiện." Nhánh xã giao vẫn trả `Answer(text=reply, citations=(), cited=True, not_found=False, chunks=())`, không gọi retriever, không viết lại.
6. Nếu có nội dung cần tra: giữ nguyên luồng cũ `select_history` → `rewrite_question` (nếu có lịch sử) → retriever với câu đã viết lại → `build_messages` → chat → trích dẫn; `Answer.rewritten_question` như cũ.
7. `Answer.is_small_talk` là `not chunks and not not_found` (không đổi). `turns_from_exchanges` trong `generation/history.py` bỏ lượt có `answer.is_small_talk` khi dựng lịch sử cho rewrite/answer prompt; câu trả lời dạng chuỗi vẫn giữ. Lượt xã giao vẫn lưu trong SQLite và vẫn hiện trên màn hình; schema SQLite không đổi; `Answer`, `ui/` production không đổi.
8. `eval/routing.py` đo classifier trên 166 câu tự soạn (`question`, `label`, `group`, `previous` tuỳ chọn) và 248 câu eval (`golden`, `sample`, `contract` vào nhóm `eval` 238 câu; `out_of_scope` vào nhóm `ngoài phạm vi` 10 câu), tất cả câu eval đều có `previous = EVAL_PREVIOUS`. Chạy tuần tự từng câu. Xử lý lỗi theo `answer_one` của `eval/answers.py`: `ServiceError` có `hint` dừng cả lần chạy (exit 1); lỗi khác ghi log, tính câu sai của câu đó, hiện `lỗi: ...` trong danh sách sai và chạy tiếp. Ngưỡng (`gate_passes`/`gate_lines`): mọi câu SEARCH được gate (mọi câu tự soạn SEARCH + 238 câu eval trong tài liệu) phải đúng, CHAT ≥ 93%; nhóm `ngoài phạm vi` báo riêng, không tính vào ngưỡng. `main` trả mã 1 khi ngưỡng không đạt. Với `--limit N`: `positive_limit` từ chối N < 1 bằng lỗi argparse rõ ràng; báo cáo in `PARTIAL_GATE_MESSAGE` ("Ngưỡng: không đánh giá (chạy một phần do --limit)") thay cho ngưỡng và `main` trả 0 trừ khi có lỗi dịch vụ (vẫn trả 1).
9. `tests/chat_fakes.py` cập nhật cho nhãn mới: `route_reply` trả `AIMessage("ASK")` khi gặp `ROUTE_SYSTEM_PROMPT` (không ghi `sent`, không tiêu thụ kịch bản). Các fake chat dùng cho nhánh xã giao tự trả thêm bước attitude trong kịch bản test.

`ATTITUDE_SYSTEM_PROMPT` cuối cùng (chép nguyên từ prototype `complaint2.py`):

```text
Người dùng vừa gửi một tin nhắn cho trợ lý hỏi đáp tài liệu. Xác định thái độ thể hiện trong chính tin nhắn mới nhất; lượt trước chỉ để hiểu ngữ cảnh, câu trả lời trước không tìm thấy thông tin không có nghĩa là họ đang chê.
NEGATIVE: không hài lòng: chê, chửi, mỉa mai, giận, thất vọng, nói câu trả lời sai, kém hoặc khó hiểu.
POSITIVE: hài lòng: khen, kể cả khen bằng tiếng lóng, cảm ơn, đồng ý, đã hiểu.
QUESTION: hỏi về chính trợ lý: là ai, làm được gì, dùng thế nào.
NEUTRAL: chào hỏi, tạm biệt, đùa vui hoặc không rõ thái độ.
Chỉ trả về đúng một từ: NEGATIVE, POSITIVE, QUESTION hoặc NEUTRAL.
```

`SMALL_TALK_SYSTEM_PROMPT` cuối cùng (sau khi bỏ luật chê/chửi):

```text
Bạn là trợ lý hỏi đáp tài liệu nội bộ. Tin nhắn mới nhất của người dùng không hỏi gì về tài liệu: họ đang xã giao, hỏi về chính bạn, hoặc phản ứng với câu trả lời trước. Đáp lại đúng điều họ vừa nói, bằng tiếng Việt, 1-2 câu, tự nhiên, không chào lại giữa hội thoại.
Không xin lỗi và không nhắc đến góp ý hay việc cải thiện.
Việc bạn làm được: trả lời câu hỏi từ tài liệu đã nạp kèm nguồn, và tóm tắt một tài liệu. Không nhận làm việc nào khác. Không nêu nội dung cụ thể của tài liệu. Nếu được hỏi bạn là model nào, nói rằng bạn không có thông tin đó.
```

| File | Việc |
|---|---|
| `generation/routing.py` | `ROUTE_SYSTEM_PROMPT` (đóng băng), `SMALL_TALK_SYSTEM_PROMPT`, `ATTITUDE_SYSTEM_PROMPT`, `NEGATIVE_LABEL`, `NEGATIVE_REPLY`, `SMALL_TALK_LABEL` (`CHAT`), `ACTION_LABELS`, `SMALL_TALK_ACTIONS`, `ROUTING_HISTORY_CHARS` (600), `parse_actions`, `previous_turn`, `with_context`, `route_messages`, `is_small_talk(question, chat, history=())`, `small_talk_messages`, `attitude_messages`, `small_talk_reply(question, chat, history=())` (attitude call rồi fixed reply nếu NEGATIVE, còn lại gọi prompt xã giao); gọi `complete`, lỗi Ollama raise `OllamaError` |
| `generation/answer.py` | `answer_question` lấy `selected_history = select_history(history)` rồi gọi `is_small_talk(question, chat, selected_history)` trên câu gốc trước rewrite/retrieval; nhánh xã giao gọi `small_talk_reply(question, chat, selected_history)` và trả `Answer` ngay không retrieval/rewrite; `Answer.is_small_talk` không đổi |
| `generation/history.py` | `turns_from_exchanges` bỏ lượt có `answer.is_small_talk`, vẫn nhận answer dạng chuỗi (không đổi đợt này) |
| `eval/routing.py` | CLI `python -m eval.routing [--limit N]`: `positive_limit` (reject < 1), `PARTIAL_GATE_MESSAGE`, `RoutingQuestion.previous`, `previous_from_record`, `load_routing_questions`, `load_eval_questions` (tách `OUT_OF_SCOPE_GROUP`), `EVAL_PREVIOUS`, `item_history`, `classify`, `measure_question`, `failed_row`, `measure_all`, `group_lines`, `gate_passes`, `gate_lines`, `wrong_lines`, `median_seconds`, `report_lines(rows, partial=False)`, `run(questions, chat, partial=False)`, `main`; lỗi có `hint` dừng (exit 1), lỗi khác thành câu sai và chạy tiếp; partial exit 0 trừ lỗi dịch vụ |
| `eval/routing_questions.json` | 166 câu tự soạn tay (`question`, `label`, `group`, `previous`): `xã giao` 25 CHAT; `nối tiếp` 13 SEARCH; `dễ nhầm` 15 (12 SEARCH + 3 CHAT là "đúng rồi", "câu trả lời sai rồi", "giúp tôi với"); `câu lai` 10 SEARCH; `thái độ` 31 CHAT; `thái độ 2` 28 CHAT; `cần tra` 24 SEARCH; `cần tra 2` 20 SEARCH. TALK/T2 lấy từ bộ thử nghiệm prototype (bỏ "vcl"); LOOKUP/L2 là các câu cần tra; các câu `nối tiếp`/`dễ nhầm` được gắn lượt trước |
| `tests/chat_fakes.py` | `route_reply(messages)` trả `AIMessage("ASK")` khi system là `ROUTE_SYSTEM_PROMPT`, không ghi vào `sent`/không tiêu thụ kịch bản |
| `tests/test_routing.py` | Test parse nhãn (`REACT`, `SOCIAL`, `REACT, SOCIAL`, `REACT, ASK`, rỗng, lạ, câu thừa, khoảng trắng), prompt attitude/small-talk, NEGATIVE trả hằng số chỉ sau 1 lời gọi attitude, nhãn khác/rỗng/lạ đi tiếp reply thường, lượt trước chỉ lấy lượt cuối đã cắt cho classifier/attitude/reply, không có lịch sử, lỗi Ollama |
| `tests/test_eval_routing.py` | Test đọc `previous`, cấu trúc 166 câu (gồm "giúp tôi với" nhãn CHAT) + 248 câu eval (238 + 10 ngoài phạm vi), truyền lượt trước, lỗi một câu/dừng khi có `hint`, ngưỡng 93% CHAT và all SEARCH, out-of-scope không gate, `--limit < 1` bị từ chối, partial in thông báo không đánh giá ngưỡng và exit 0 trừ lỗi dịch vụ, full fail gate exit 1 |
| `tests/test_answer.py`, `tests/test_answer_memory.py`, `tests/test_conversation_api.py`, `tests/test_ask.py`, `tests/test_chat_view.py` | Cập nhật chat giả sang nhãn hành động + bước attitude; test NEGATIVE qua `answer_question` đúng 2 lời gọi (route, attitude), không search; test prompt/lượt trước; test `ApiClient.ask` với câu hỏi tài liệu → "sai bét" (hằng số NEGATIVE) → câu tiếp theo (không search/rewrite ở "sai bét", câu tiếp theo viết lại từ câu tài liệu, kể cả sau khi đọc lại SQLite); test honesty và CLI/UI xã giao |
| `tests/conversation_fixtures.py`, `tests/test_answers.py` | Chat giả dùng `route_reply` cho lời gọi classifier |

Hợp đồng cho bước sau: classifier trả về tập hành động; chỉ tập khác rỗng và chỉ có REACT/SOCIAL mới là xã giao; câu xã giao có `Answer.chunks == ()`, `citations == ()`, `cited=True`, `not_found=False`, `rewritten_question == ""`; lỗi phân loại là `OllamaError` (có `hint` khi Ollama tắt/thiếu model) và dừng trước retrieval/rewrite; UI/CLI chỉ cần vẽ `answer.text` vì không có nguồn/cảnh báo/biểu đồ, vẫn có nút đánh giá và "Làm tiếp". Nhánh xã giao tốn 3 lời gọi khi reply thường (route + attitude + reply) và 2 lời gọi khi NEGATIVE (route + attitude, không gọi reply); `eval.routing` nhận `previous` theo record; lỗi có `hint` dừng (exit 1), lỗi khác thành một câu sai và chạy tiếp; full exit 1 nếu ngưỡng không đạt; partial in "ngưỡng không đánh giá" và exit 0 trừ lỗi dịch vụ.

## Kết quả test / đo

Kiểm chứng cuối ngày 29/12/2026 trên working tree (đã chạy thật):

- Unit/UI test: **968 chạy / 0 fail / 22 skip** (86 module, chạy song song tối đa 4 tiến trình).
- `ruff check .`: **All checks passed!**
- `ty check ingestion retrieval generation ui conversations`: **All checks passed!**
- `python -m unittest tests.test_feature_map`: **5 test — OK**.
- E2E: agent test độc lập chạy lại ngày 29/12 trên bản cuối, 15/15. Cùng lượt đó: 48/48 lời chê tự nghĩ (12 câu × 4 lượt trước) trả đúng câu xin lỗi cố định, 0 lần hỏi lại; 2/32 lượt khen/hỏi về bot bị xin lỗi nhầm (cùng câu "bạn trả lời xúc tích ghê"); hội thoại trình duyệt 9 lượt kèm tải lại trang đúng. Lần 28/12 đủ 15/15 (`test_e2e` 8/8 95,630 s, `test_e2e_upload` 1/1 15,457 s, `test_e2e_conversations` 6/6 73,160 s) với `RUN_E2E=1`, `TESSDATA_PREFIX` tạm; Qdrant sau đó chỉ còn `chunks`/`files`, không còn `e2e_*`, Streamlit 8501 không bị đụng.
- `python -m eval.routing` đầy đủ (một lần, chạy một mình): **đạt ngưỡng** — **412/414 câu đúng**, trung vị **0,34 s/lần gọi**, **SEARCH 317/317, CHAT 85/87 = 97,7%**. Chi tiết nhóm: `xã giao` 24/25, `nối tiếp` 13/13, `dễ nhầm` 15/15, `câu lai` 10/10, `thái độ` 31/31, `thái độ 2` 27/28, `cần tra` 24/24, `cần tra 2` 20/20, `eval` **238/238**, `ngoài phạm vi` 10/10. Còn 2 misses CHAT: `ok` → SEARCH (mong đợi CHAT), `sai bet` → SEARCH (mong đợi CHAT).
- Relabel lịch sử trong nhóm `dễ nhầm`: cả ba câu **"đúng rồi", "câu trả lời sai rồi" và "giúp tôi với" đều đổi từ SEARCH (bản 28/12) sang CHAT**; hai câu đầu đổi khi chuyển sang thiết kế phản ứng, câu "giúp tôi với" đổi sau khi coordinator thấy miss (câu không nêu gì để tra, hỏi lại người dùng cần gì là hữu ích). Đây là **quyết định sửa dữ liệu/tiêu chí của coordinator, không phải cải thiện của model**; sau relabel câu đó đúng, tổng 411→412 và SEARCH 317/317, gate đạt.
- Bộ blind do coordinator đo: **60/60 SEARCH, 56/60 CHAT** trên **120 tin nhắn do một agent khác viết khi chưa thấy prompt**; bộ này không nằm trong repo và phiên này không đọc/tinh chỉnh trên nó. `ROUTE_SYSTEM_PROMPT` sau đó được coordinator đóng băng.
- Thử prompt-only trước đó (48/48 replies với một lượt trước cố định) **đã thất bại khi tester độc lập thử trên trình duyệt**: "sai bét" trả lời xin lỗi kèm "Bạn có thể cung cấp thêm thông tin chi tiết ... không?" khi dùng lượt trước khác. Vì vậy đã bỏ luật chê/chửi khỏi prompt trả lời và thêm lời gọi phân loại thái độ; prototype `complaint2.py` đo 90/90 câu chê/chửi bắt đúng trên 5 ngữ cảnh, 1/85 câu khác bị nhầm.
- Live kiểm tra thiết kế mới qua `small_talk_reply` thật (cùng `ATTITUDE_SYSTEM_PROMPT` + `SMALL_TALK_SYSTEM_PROMPT`, 9 tin nhắn × 4 lượt trước khác nhau, gồm một lượt trả lời "Không tìm thấy thông tin này trong tài liệu."): 5 câu chê/chửi (`sai bét`, `ngu quá`, `khó hiểu quá`, `trả lời kiểu gì vậy`, `dở tệ`) × 4 = **20/20 trả về đúng hằng số NEGATIVE_REPLY**; 4 câu còn lại (`hay đấy`, `cảm ơn`, `bạn là ai vậy?`, `haha`) × 4 = 16 reply bình thường, không có câu nào trả hằng số xin lỗi.
- `eval/routing_questions.json` có 166 câu **tự soạn tay, không phải câu hỏi thật của người dùng**; 103 câu mới lấy từ các bộ TALK/T2/LOOKUP/L2 của prototype (bỏ "vcl" theo yêu cầu); câu "nghỉ ốm" được phân loại đúng là SEARCH nhờ nguyên tắc "cụm danh từ đứng một mình là chủ đề".
- `python -m eval.answers --limit 5` (chạy 28/12, chưa chạy lại 29/12): exit 0, 5/5 tìm ra, 4/5 đủ bằng chứng, 0 lỗi, giây TB 9,8 s; report `eval/reports/answers-2026-12-28-201451.jsonl` (gitignore) — chỉ xác nhận đường eval còn chạy.

Live 29/12/2026 qua `ApiClient.ask` trước đó (trước khi thêm attitude call; ghi lại làm mốc lịch sử): câu hỏi tài liệu thật "làm sao để được làm việc từ xa ?" 22,82 s; `sai bét` 5,63 s, `ngu quá` 5,93 s, `hay` 4,02 s, `cảm ơn` 2,33 s, `hi` 2,47 s — tất cả phản hồi `searched=false`, `rewritten_question=""`, `small_talk=true`, không lỗi. Live thiết kế attitude mới được kể ở trên (36 kết quả).

Bản 28/12/2026 (trước đợt mở rộng này): 948 unit test chạy/0 fail/22 skip, `eval.routing` 310/311 (63 câu tự soạn + 248 eval, median 0,34 s, câu sai duy nhất "haha hay đấy" → SEARCH), hội thoại 5 lượt qua `ApiClient.ask` (`hi` 2,60 s → `làm sao để được làm việc từ xa ?` 20,02 s → `cảm ơn bạn nhé` 2,41 s → `vậy ai duyệt ?` 14,51 s → `bạn có thể làm những gì` 3,88 s); trước thay đổi (coordinator đo cùng máy/model trong process): `"hi"` 21,5 s và ra "không tìm thấy", `"xin chào"` 13,3 s, `"bạn có thể làm những gì"` 18,5 s kèm câu trả lời lạc đề, `"cảm ơn bạn nhé"` 6,2 s; có lịch sử thì rewrite biến `"hi"` thành câu hỏi về làm việc từ xa.

Các số trên không chứng minh chất lượng cho câu hỏi người dùng thật: bộ 166 câu tự soạn tay, bảng live là một đợt chạy đơn, `eval.routing` chỉ đo phân loại, chưa chạy lại `eval.answers` đầy đủ sau thay đổi.

## Quyết định đã chốt

- Dùng một lần gọi LLM trả về **mọi** hành động của tin nhắn, cách nhau bằng dấu phẩy (`REACT`, `SOCIAL`, `ASK`), vì câu như "cảm ơn, ai ký hợp đồng?" vừa xã giao vừa hỏi tài liệu; có `ASK` thì phải tìm tài liệu. Bỏ cách một nhãn CHAT/SEARCH của bản 28/12 vì bỏ sót phản ứng như "sai bét", "ngu quá", "hay".
- Chỉ tập hành động khác rỗng và chỉ gồm REACT/SOCIAL mới là xã giao; reply rỗng, nhãn lạ, câu thừa hoặc có `ASK` đều đi tìm tài liệu — xếp nhầm câu tài liệu sang xã giao là lỗi nặng nhất.
- Không dùng danh sách từ khoá, tin nhắn mẫu trong prompt hay pattern cứng trong code; prompt chỉ nêu nguyên tắc. Thêm nguyên tắc "cụm danh từ đứng một mình là chủ đề cần tra" để chốt khoảng trống "nghỉ ốm" bị coi là phản ứng khi có lượt trước. `ROUTE_SYSTEM_PROMPT` hiện **đóng băng** theo quyết định coordinator sau khi đo blind.
- Classifier và reply/attitude đều nhìn lượt trước (chỉ lượt gần nhất, cắt còn 600 ký tự bằng `clip_turn`) vì phản ứng như "sai bét" chỉ có nghĩa khi biết câu trả lời trước; không có lịch sử thì chỉ gửi tin nhắn mới nhất theo đúng `with_context(message, None)`.
- `answer_question` vẫn phân loại trên câu gốc trước `rewrite_question` và truyền `select_history(history)` vào routing; nhánh xã giao trả `Answer(text=reply, citations=(), cited=True, not_found=False, chunks=())` ngay, không gọi retriever, không viết lại.
- Prompt-only rule cho lời chê/chửi đã thử và bị bác vì không bền theo ngữ cảnh (browser tester bắt "sai bét" xin lỗi + hỏi thêm chi tiết). Thiết kế chốt: trong nhánh xã giao, luôn gọi thêm một model call ngắn phân loại thái độ bằng `ATTITUDE_SYSTEM_PROMPT` **nguyên văn prototype**; chỉ reply đúng chính xác `NEGATIVE` mới trả hằng số `NEGATIVE_REPLY` và không gọi thêm model; mọi reply khác (kể cả rỗng/lạ) đi tiếp reply prompt thường. Cách này không dùng từ khoá, dựa vào ý nghĩa.
- `SMALL_TALK_SYSTEM_PROMPT` đã bỏ hết luật chê/chửi/xin lỗi; giữ nguyên tắc "Không xin lỗi và không nhắc đến góp ý hay việc cải thiện." để lời cảm ơn, khen, câu hỏi về trợ lý được trả lời bình thường.
- Không đổi `Answer.is_small_talk`, schema SQLite, `ui/` production; lượt xã giao vẫn lưu và hiện trên màn hình nhưng `turns_from_exchanges` bỏ khi dựng history.
- `eval/routing.py`: `--limit < 1` bị argparse từ chối; chạy partial (`--limit`) in thông báo ngưỡng chưa được đánh giá và exit 0 trừ lỗi dịch vụ; full run mới gate và exit 1 khi không đạt.
- Relabel lịch sử nhóm `dễ nhầm`: **cả "đúng rồi", "câu trả lời sai rồi" và "giúp tôi với" đều chuyển SEARCH → CHAT từ bản 28/12 sang bản 29/12**, trong đó "giúp tôi với" đổi sau khi thấy miss; là quyết định dữ liệu/tiêu chí của coordinator, không phải model cải thiện.
- Live prompt trả lời qua 1 vòng wording trước đó không đủ; sau khi thêm attitude call, live 9 tin nhắn × 4 lượt trước đạt 20/20 hằng số cho chê/chửi và 16 reply thường không xin lỗi.

## Giới hạn đã biết

- `eval.routing` còn 2 misses CHAT trên bộ tự soạn: `ok` → SEARCH (mong đợi CHAT) và `sai bet` (không dấu) → SEARCH (mong đợi CHAT); gate vẫn đạt vì mọi SEARCH đúng (317/317) và CHAT đạt 85/87 = 97,7% ≥ 93%. `ROUTE_SYSTEM_PROMPT` đang đóng băng nên không sửa tiếp trong đợt này.
- Kết quả blind của coordinator: 60/60 SEARCH, 56/60 CHAT trên 120 tin nhắn do agent khác viết khi chưa thấy prompt; bộ blind không có trong repo, phiên này không đọc/tinh chỉnh trên nó. Bốn câu CHAT blind bị nhận nhầm chưa được xem chi tiết ở đây.
- **Giới hạn cắt lượt trước:** `clip_turn(turn, ROUTING_HISTORY_CHARS=600)` cắt chung câu hỏi + câu trả lời; nếu câu hỏi trước dài **600 ký tự trở lên** thì câu trả lời trước bị cắt hết (chỉ còn câu hỏi), nên classifier/attitude không thấy câu trả lời trước; khi đó attitude có thể yếu hơn. Cần nhớ khi câu hỏi trước rất dài.
- **Sau lượt lỗi:** lịch sử dựng từ các lượt có câu trả lời; lượt lỗi/không có answer bị bỏ nên hệ thống dùng lượt trả lời được gần nhất trước đó (không phải lượt lỗi).
- "vcl" bị bỏ khỏi bộ eval nhận diện phản ứng theo yêu cầu; chưa đo câu này.
- `Answer.is_small_talk` vẫn suy từ `chunks == ()` và `not not_found`, nên retriever trả 0 tài liệu cũng bị coi là xã giao; retriever hiện tại không trả rỗng với kho không rỗng nên chấp nhận; nếu thêm retriever có thể trả rỗng thì dùng cờ tường minh trên `Answer` (cần migration SQLite để giữ sau reload).
- 166 câu `routing_questions.json` là câu tự soạn tay, chưa phải câu người dùng thật; còn 2 câu CHAT ngắn/mơ hồ sai (`ok`, `sai bet`); cả "đúng rồi", "câu trả lời sai rồi", "giúp tôi với" đã đổi SEARCH → CHAT (câu thứ ba sau khi thấy miss, là quyết định coordinator).
- "bạn có những tài liệu nào?" vẫn đi tìm chunk tài liệu và chưa được trả lời tốt.
- Kiến thức chung như "thủ đô nước Pháp là gì?" cố ý vẫn báo "không tìm thấy" vì bot chỉ trả lời từ tài liệu.
- Câu hỏi tài liệu vẫn mất khoảng 14–22 s (live 29/12: 22,82 s); streaming câu trả lời là bước tiếp theo được đề xuất.
- Prompt xã giao cố ý không nhắc báo cáo so sánh vì `docs/plans/2026-12-28-remove-report.md` định gỡ tính năng đó; nếu không gỡ nữa thì thêm vào prompt.
- Một Ollama local phải chạy tuần tự; đổi `CHAT_MODEL` hoặc prompt routing cần chạy lại `python -m eval.routing`. `ROUTE_SYSTEM_PROMPT` đóng băng nên mọi thay đổi classifier sau này phải có quyết định mở lại từ coordinator.

## Việc tiếp theo

- Giữ nguyên `ROUTE_SYSTEM_PROMPT` đang đóng băng; nếu sau này được phép mở lại, xem 2 misses CHAT còn lại (`ok`, `sai bet`) theo nguyên tắc, không dùng từ khoá/ví dụ mẫu và không tinh chỉnh trên blind set.
- Thêm streaming câu trả lời để giảm thời gian chờ câu hỏi tài liệu (hiện 14–22 s).
- Xử lý câu hỏi danh sách tài liệu ("bạn có những tài liệu nào?") bằng nhánh riêng nếu muốn trả lời tốt hơn.
- Nếu thêm retriever có thể trả 0 tài liệu: chuyển `is_small_talk` sang cờ tường minh trên `Answer` và thêm migration SQLite để giữ cờ sau reload.
- Bổ sung dần câu người dùng thật vào bộ `routing_questions.json` sau khi có log thật (không đọc/cop từ `logs/qa.jsonl` khi chưa ẩn danh).
- Cân nhắc nếu cần cải thiện attitude với lượt trước có câu hỏi ≥600 ký tự (hiện câu trả lời trước bị cắt mất) bằng cách đổi cách chia ngân sách `clip_turn` trong một thay đổi riêng.

## File chỉ có trên máy

- `docs/plans/2026-12-28-question-routing.md`: plan của tính năng (gitignore).
- `docs/plans/2026-12-28-remove-report.md`: plan gỡ báo cáo so sánh đang chờ quyết định (gitignore), ảnh hưởng nội dung prompt xã giao.
- `logs/qa.jsonl`, `logs/conversations.sqlite3`: dữ liệu runtime thật, gitignore; test/E2E/live dùng đường dẫn tạm, không đọc/ghi file thật.
- `eval/reports/answers-2026-12-28-201451.jsonl`: report của lần chạy `eval.answers --limit 5` ngày 28/12/2026, nằm trong thư mục `eval/reports/` đã gitignore.
- `.venvs/tessdata/`, `.venvs/fastembed/`, `.qdrant/`, `data/`: dữ liệu OCR/model/kho/tài liệu phục vụ chạy và E2E.
- Các script/prototype kiểm chứng (prototype `final.py`/`feedback*.py`/`complaint2.py`, script live 28–29/12, log tinh chỉnh, script check reply prompt/attitude) nằm ngoài repo trong thư mục tạm, không cần cho runtime.
