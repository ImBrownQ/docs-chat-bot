# Handoff: Phân loại câu hỏi trước khi tìm tài liệu (routing) (29/12/2026)

Thêm bước phân loại trước retrieval để trả lời ngay câu chào hỏi, cảm ơn, phản ứng (khen/chê/chửi) hoặc hỏi về chính chatbot mà không tìm tài liệu và không viết lại câu hỏi; câu tài liệu vẫn đi đúng luồng cũ. Bản 29/12/2026 mở rộng từ một nhãn CHAT/SEARCH sang nhiều nhãn hành động REACT/SOCIAL/ASK trong một lần gọi, có nhìn lượt trước trong hội thoại; với câu xã giao/phản ứng, thêm một lời gọi phân loại thái độ (NEGATIVE/POSITIVE/QUESTION/NEUTRAL) trước khi trả lời. Đợt sửa review 29/12/2026 vòng 1 sửa 6 điểm (thêm câu phân biệt trợ lý với thực thể trong tài liệu, chuẩn hoá nhãn NEGATIVE, fallback reply rỗng, sửa test API, không bịa lượt trước, prompt thái độ); reviewer bác một phần vì lỗi chức danh "trợ lý" chỉ sửa được một phần (5/12 cách diễn đạt mới vẫn ra SOCIAL), và bản thái độ vòng 1 làm tăng báo xin lỗi oan. Vòng 2 đổi hẳn tên gọi bot trong prompt routing/attitude/small-talk thành "chatbot" (không còn chữ "trợ lý" nào trong prompt hay nhãn lượt trước `Chatbot:`), định nghĩa SOCIAL chỉ khi người dùng hỏi trực tiếp về chatbot còn mọi người/chức danh/phòng ban/phần mềm/sản phẩm khác trong tài liệu là ASK, quay lại ATTITUDE_SYSTEM_PROMPT gốc `bc81312` (đổi tên bot thành chatbot), và thêm nhóm eval `chức danh` (14 SEARCH), `về trợ lý` (4 CHAT), `chức danh 2` (12 SEARCH, có 5 câu lỗi của reviewer). Vòng 3 sửa một dòng trong QUESTION của ATTITUDE_SYSTEM_PROMPT để nhận xét/chửi chatbot không bị label QUESTION. Vòng 4 thêm quy tắc code: phản ứng có REACT mà thái độ không phải POSITIVE/NEGATIVE (kể cả rỗng/lạ) trả câu cố định `UNCLEAR_REACTION_REPLY` thay vì gọi model trả lời; vòng 5 mở rộng cho cả REACT+SOCIAL, trừ REACT+SOCIAL có attitude QUESTION (hỏi thật về bot) thì để model trả lời; NEGATIVE giữ `NEGATIVE_REPLY`, POSITIVE và SOCIAL đơn thuần giữ reply của model. Phạm vi gồm phân loại, trả lời xã giao/phản ứng, lọc lượt xã giao khỏi chat memory và bộ eval phân loại; không gồm streaming, trả lời câu hỏi danh sách tài liệu hay kiến thức chung. Plan gốc: `docs/plans/2026-12-28-question-routing.md` (gitignore).

## Trạng thái

Bản 28/12/2026 (phân loại một nhãn CHAT/SEARCH, trả lời xã giao, lọc khỏi memory, eval 63 câu + 248 câu eval) xong, đã push và mở PR #13 (chưa merge). Review độc lập bởi agent thứ hai ngày 28/12: 0 lỗi quan trọng, 4 lỗi nhỏ — hai đã sửa (tên hai test honesty trong `tests/test_answer.py`/`tests/test_answer_memory.py`, và `eval/routing.py` không dừng cả lần chạy khi một câu lỗi không có `hint`), một chấp nhận là giới hạn đã biết (`Answer.is_small_talk` suy từ `chunks == ()`), một là chính handoff.

Bản 29/12/2026 trước review đã commit và push lên `feat/question-routing`, thuộc PR #13 (chưa merge): đa nhãn REACT/SOCIAL/ASK, nhìn lượt trước, eval mở rộng, prompt trả lời xã giao đã bỏ luật chê/chửi và thêm **lời gọi phân loại thái độ** riêng trong nhánh xã giao. Sửa sau review 29/12 (vòng 1, vòng 2, vòng 3, vòng 4 và vòng 5) nằm trong PR #13 (chưa merge). `eval.routing` **đạt ngưỡng**; trước review 412/414 (SEARCH 317/317, CHAT 85/87 = 97,7%), sau vòng 1 (bị bác một phần) 430/432 (SEARCH 331/331, CHAT 89/91 = 97,8%), sau vòng 2 và vẫn vậy sau vòng 4 **440/444** (SEARCH 343/343, CHAT 87/91 = 95,6%; còn 4 misses CHAT `ok`, `phí công hỏi`, `10 điểm`, `sai bet`). Kết quả độc lập đo trên **bản trước vòng 3**: job titles 72/72 searched, mixed 27/27 searched, blind 120 câu 60/60 SEARCH + 56/60 CHAT (đo lại sau vòng 2 và trên vòng 3 cũng 60/60 và 56/60), unit 972 OK (23 skip) trên bản đó (sau merge PR #14 hiện tại 908 OK, 23 skip), ruff/ty sạch, `eval.routing` 440/444, E2E 15/15, hội thoại trình duyệt đúng; reviewer đã duyệt. Bản cuối (test độc lập, ĐẠT): 168 lượt chê không lượt nào do model tự trả lời, E2E 15/15, unit 908 OK (23 skip). Prompt cuối cùng gọi bot là "chatbot" và nhãn lượt trước là `Chatbot:`; `ATTITUDE_SYSTEM_PROMPT` là wording gốc `bc81312` (đổi tên bot thành chatbot) cộng một dòng ở QUESTION từ vòng 3. Live sau vòng 2: 4 câu chê/chửi × 4 lượt trước = 16/16 `NEGATIVE_REPLY`; khen thật tiếng lóng 12/12 reply thường; mỉa mai `vãi cả chưởng, hay ho gớm nhỉ` và `hay ho lắm nhỉ` vẫn 0/8 nhận NEGATIVE; `hi` đầu hội thoại không bịa lượt trước (4/4 tin nhắn đầu).

## Git

- Nhánh hiện tại: `feat/question-routing`, tạo từ `origin/main` tại `359e593` (merge PR #10); PR #13 đang mở trên `main`.
- Trước đợt 29/12: working tree sạch ở `b8cb394` (`ce33537` feat routing, `b8cb394` docs handoff).
- Đợt 29/12 (và follow-up attitude/--limit/relabel): đã commit và push lên PR #13; chưa merge.
- Sửa sau review 29/12 (vòng 1, vòng 2, vòng 3, vòng 4 và vòng 5): nằm trong PR #13 (chưa merge).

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

E2E chạy tuần tự vì dùng chung một Ollama; mỗi module tự mở Streamlit ở port ngẫu nhiên và tự tắt, dùng DB/QA log/upload tạm; `test_e2e_upload` và `test_e2e_conversations` dùng Qdrant prefix ngẫu nhiên và tự xoá sau khi xong. Lần chạy 28/12 đã chạy đủ 3 module E2E (15/15); ngày 29/12 trước review agent test chạy lại đủ 3 module (15/15); kiểm chứng độc lập trên bản trước vòng 3 có E2E 15/15 và hội thoại trình duyệt đúng; E2E và test độc lập bản cuối: xem mô tả PR #13.

## Kiến trúc và file chính

Luồng hỏi:

1. `answer_question(question, retriever, chat, history=())` gọi `selected_history = select_history(history)` trước, rồi `actions = route_actions(question, chat, selected_history)` và `is_small_talk_actions(actions)` trên câu hỏi gốc, trước `rewrite_question`.
2. `route_actions` (và `small_talk_reply`) lấy đúng lượt cuối của `selected_history`, cắt bằng `clip_turn` của `generation/history.py` tới `ROUTING_HISTORY_CHARS = 600` ký tự (câu hỏi + trả lời; câu trả lời dài/tóm tắt bị cắt có dấu `…`). Không có lịch sử thì user message chỉ là `Tin nhắn mới nhất: <câu hỏi>`; có lượt trước thì thêm khối `Lượt trước\nNgười dùng: ...\nChatbot: ...\n\n` trước tin nhắn mới nhất (nhãn đổi từ `Trợ lý:` sang `Chatbot:` ở vòng 2 để chữ "trợ lý" không dùng cho bot).
3. `ROUTE_SYSTEM_PROMPT` (bản cuối sau sửa review vòng 2) gọi bot là "chatbot", yêu cầu model liệt kê MỌI hành động của tin nhắn mới nhất, cách nhau bằng dấu phẩy, trong {`REACT`, `SOCIAL`, `ASK`}: REACT là thái độ/cảm xúc với câu trả lời/chatbot (khen/chê/mỉa mai/giận/ngạc nhiên/mất tin tưởng/phàn nàn chung chung); SOCIAL là chào hỏi/cảm ơn/tạm biệt/hỏi về chính bạn (chatbot hỏi đáp tài liệu này), chỉ khi đối tượng được hỏi là bạn; nếu đối tượng là một người, chức danh, phòng ban, phần mềm hay sản phẩm khác trong tài liệu, kể cả khi tên gọi giống nhau, thì đó là nội dung tài liệu và là ASK, không phải SOCIAL; lượt trước chỉ để hiểu ngữ cảnh, đối tượng do câu mới nhất quyết định. ASK là hỏi nội dung tài liệu, nêu chủ đề (kể cả cụm danh từ đứng một mình), đưa chi tiết/con số/tên gọi, nhắc lại chủ đề đã hỏi kể cả trong lời chê trách, nhờ chatbot giúp, yêu cầu làm tiếp/làm lại/kiểm tra lại. Prompt nói rõ tin nhắn vừa thái độ vừa nêu nội dung thì có cả REACT và ASK; câu hỏi yêu cầu xác nhận/kiểm chứng là ASK còn cảm thán ngạc nhiên/mất tin tưởng là REACT; hỏi về chính bạn không phải là ASK; mọi tin nhắn phải có ít nhất một nhãn, không rõ REACT hay SOCIAL thì liệt kê ASK. Không dùng danh sách từ khoá, tin nhắn mẫu hay pattern cứng trong code/prompt; không còn chữ "trợ lý" trong cả ba prompt và nhãn lượt trước.
4. `parse_actions(reply)` tách theo dấu phẩy, `strip` từng phần, chấp nhận khoảng trắng; trả về tập rỗng nếu reply rỗng, có nhãn lạ hoặc thêm chữ khác. Chỉ là xã giao khi tập hành động **không rỗng và tập con của {REACT, SOCIAL}**; nếu có `ASK`, reply rỗng, nhãn lạ hoặc câu thừa thì đi tìm tài liệu. Lỗi Ollama raise `OllamaError`, không bắt lại.
5. Trong nhánh xã giao/phản ứng, `small_talk_reply(question, chat, selected_history, actions)` (bắt buộc đủ 4 tham số; `actions` lấy từ `route_actions`, không gọi routing lần hai) gọi thêm một lời gọi ngắn `attitude_messages` với `ATTITUDE_SYSTEM_PROMPT` (cùng context lượt trước, cùng `with_context`). Chuẩn hoá reply thái độ bằng `normalize_label` (bỏ khoảng trắng, dấu câu và markdown ở hai đầu, đổi chữ hoa) rồi **so sánh bằng** `NEGATIVE_LABEL`: chỉ khi bằng `NEGATIVE` thì trả ngay hằng số `NEGATIVE_REPLY` = "Xin lỗi vì câu trả lời chưa làm bạn hài lòng. Tôi sẽ ghi nhận góp ý này để tối ưu cho những lần sau." và **không gọi model trả lời thêm**. `NEGATIVE.`, `negative`, `**NEGATIVE**` khớp; `NOT NEGATIVE` không khớp (không dùng substring). Nếu `is_unclear_reaction(actions, attitude)` đúng — actions có `REACT`, nhãn không phải `POSITIVE`/`NEGATIVE` (kể cả NEUTRAL, QUESTION, rỗng, lạ), trừ khi actions có cả `SOCIAL` và nhãn là `QUESTION` (hỏi thật về bot kèm thái độ) — thì trả ngay hằng số `UNCLEAR_REACTION_REPLY` = "Cảm ơn bạn đã phản hồi, xin lỗi nếu câu trả lời chưa như bạn mong muốn. Tôi sẽ ghi nhận để tối ưu cho những lần sau." và **không gọi model trả lời thêm**. Mọi trường hợp còn lại (`POSITIVE`, `SOCIAL` đơn thuần, `SOCIAL`+`QUESTION`) đi tiếp `SMALL_TALK_SYSTEM_PROMPT` như cũ. `complete` trả `chat.invoke(messages).content.strip()`, nên reply rỗng hoặc toàn khoảng trắng thành `""`; khi reply xã giao rỗng, `small_talk_reply` trả hằng số `SMALL_TALK_FALLBACK` = "Tôi có thể giúp bạn tra cứu thông tin trong tài liệu nội bộ." (một câu, không hỏi lại). `SMALL_TALK_SYSTEM_PROMPT` đã bỏ hết luật chê/chửi/xin lỗi; chỉ còn "Không xin lỗi và không nhắc đến góp ý hay việc cải thiện.", gọi bot là chatbot, phân biệt chatbot với người/chức danh/phòng ban/phần mềm/sản phẩm trong tài liệu và không nhắc cuộc trao đổi trước khi không có phần `Lượt trước`. Nhánh xã giao vẫn trả `Answer(text=reply, citations=(), cited=True, not_found=False, chunks=())`, không gọi retriever, không viết lại.
6. Nếu có nội dung cần tra: giữ nguyên luồng cũ `select_history` → `rewrite_question` (nếu có lịch sử) → retriever với câu đã viết lại → `build_messages` → chat → trích dẫn; `Answer.rewritten_question` như cũ.
7. `Answer.is_small_talk` là `not chunks and not not_found` (không đổi). `turns_from_exchanges` trong `generation/history.py` bỏ lượt có `answer.is_small_talk` khi dựng lịch sử cho rewrite/answer prompt; câu trả lời dạng chuỗi vẫn giữ. Lượt xã giao vẫn lưu trong SQLite và vẫn hiện trên màn hình; schema SQLite không đổi; `Answer`, `ui/` production không đổi.
8. `eval/routing.py` đo classifier trên 196 câu tự soạn (`question`, `label`, `group`, `previous` tuỳ chọn; thêm nhóm `chức danh` 14 SEARCH, `về trợ lý` 4 CHAT ở vòng 1 và `chức danh 2` 12 SEARCH không lượt trước ở vòng 2) và 248 câu eval (`golden`, `sample`, `contract` vào nhóm `eval` 238 câu; `out_of_scope` vào nhóm `ngoài phạm vi` 10 câu), tất cả câu eval đều có `previous = EVAL_PREVIOUS`. Chạy tuần tự từng câu. Xử lý lỗi theo `answer_one` của `eval/answers.py`: `ServiceError` có `hint` dừng cả lần chạy (exit 1); lỗi khác ghi log, tính câu sai của câu đó, hiện `lỗi: ...` trong danh sách sai và chạy tiếp. Ngưỡng (`gate_passes`/`gate_lines`): mọi câu SEARCH được gate (mọi câu tự soạn SEARCH + 238 câu eval trong tài liệu) phải đúng, CHAT ≥ 93%; nhóm `ngoài phạm vi` báo riêng, không tính vào ngưỡng. `main` trả mã 1 khi ngưỡng không đạt. Với `--limit N`: `positive_limit` từ chối N < 1 bằng lỗi argparse rõ ràng; báo cáo in `PARTIAL_GATE_MESSAGE` ("Ngưỡng: không đánh giá (chạy một phần do --limit)") thay cho ngưỡng và `main` trả 0 trừ khi có lỗi dịch vụ (vẫn trả 1).
9. `tests/chat_fakes.py` cập nhật cho nhãn mới: `route_reply` trả `AIMessage("ASK")` khi gặp `ROUTE_SYSTEM_PROMPT` (không ghi `sent`, không tiêu thụ kịch bản). Các fake chat dùng cho nhánh xã giao tự trả thêm bước attitude trong kịch bản test.

`ROUTE_SYSTEM_PROMPT` cuối cùng (sau sửa review vòng 2, 29/12/2026):

```text
Một tin nhắn có thể làm nhiều việc cùng lúc. Liệt kê MỌI việc người dùng làm trong tin nhắn mới nhất gửi chatbot hỏi đáp tài liệu nội bộ, xét trong hội thoại:
REACT: bày tỏ thái độ hoặc cảm xúc về câu trả lời hay về chatbot: khen, chê, mỉa mai, giận, ngạc nhiên, mất tin tưởng, phàn nàn chung chung về câu trả lời hoặc việc hỏi đáp mà không nêu chủ đề, dữ kiện nào cần tra; kể cả chê sai hoặc hỏi vặn mà không nói rõ sai ở đâu.
SOCIAL: chào hỏi, cảm ơn, tạm biệt, hoặc hỏi về chính bạn (chatbot hỏi đáp tài liệu này): là ai, giúp được gì, cách dùng chatbot. Chỉ tính là SOCIAL khi đối tượng được hỏi là bạn; nếu đối tượng là một người, chức danh, phòng ban, phần mềm hay sản phẩm khác trong tài liệu, kể cả khi tên gọi giống nhau, thì đó là nội dung tài liệu và là ASK, không phải SOCIAL. Lượt trước chỉ để hiểu ngữ cảnh; đối tượng của tin nhắn mới nhất do chính câu mới nhất quyết định.
ASK: hỏi về nội dung tài liệu, nêu một chủ đề (kể cả một cụm danh từ đứng một mình), đưa ra một chi tiết cụ thể khác với câu trả lời, nhắc lại chủ đề hoặc điều người dùng đã hỏi kể cả trong lời chê trách, nhờ chatbot giúp kể cả khi chưa nói rõ việc gì, hoặc yêu cầu chatbot làm tiếp, làm lại, kiểm tra lại. Câu hỏi yêu cầu xác nhận hay kiểm chứng thông tin là ASK; câu cảm thán ngạc nhiên hay mất tin tưởng là REACT. Hỏi về chính bạn không phải là ASK.
Tin nhắn vừa bày tỏ thái độ vừa nêu nội dung cần tra thì có cả REACT và ASK. Mọi tin nhắn phải có ít nhất một nhãn; nếu không rõ là REACT hay SOCIAL thì liệt kê ASK.
Chỉ trả về các nhãn có trong tin nhắn, cách nhau bằng dấu phẩy, không giải thích.
```

`ATTITUDE_SYSTEM_PROMPT` cuối cùng (wording gốc `bc81312`, đổi tên bot thành chatbot và thêm một dòng ở QUESTION từ vòng 3):

```text
Người dùng vừa gửi một tin nhắn cho chatbot hỏi đáp tài liệu. Xác định thái độ thể hiện trong chính tin nhắn mới nhất; lượt trước chỉ để hiểu ngữ cảnh, câu trả lời trước không tìm thấy thông tin không có nghĩa là họ đang chê.
NEGATIVE: không hài lòng: chê, chửi, mỉa mai, giận, thất vọng, nói câu trả lời sai, kém hoặc khó hiểu.
POSITIVE: hài lòng: khen, kể cả khen bằng tiếng lóng, cảm ơn, đồng ý, đã hiểu.
QUESTION: đặt câu hỏi để biết về chính chatbot: là ai, làm được gì, dùng thế nào; nhận xét hay chửi chatbot không phải là câu hỏi.
NEUTRAL: chào hỏi, tạm biệt, đùa vui hoặc không rõ thái độ.
Chỉ trả về đúng một từ: NEGATIVE, POSITIVE, QUESTION hoặc NEUTRAL.
```

`SMALL_TALK_SYSTEM_PROMPT` cuối cùng (sau sửa review vòng 2):

```text
Bạn là chatbot hỏi đáp tài liệu nội bộ. Tin nhắn mới nhất của người dùng không hỏi gì về tài liệu: họ đang xã giao, hỏi về chính bạn, hoặc phản ứng với câu trả lời trước. Bạn chỉ là chatbot hỏi đáp tài liệu này, không phải người, chức danh, phòng ban, phần mềm hay sản phẩm nào trong tài liệu. Đáp lại đúng điều họ vừa nói, bằng tiếng Việt, 1-2 câu, tự nhiên, không chào lại giữa hội thoại. Nếu tin nhắn không có phần Lượt trước thì đây là tin nhắn đầu tiên: không nhắc đến cuộc trao đổi hay tài liệu đã trao đổi trước đó.
Không xin lỗi và không nhắc đến góp ý hay việc cải thiện.
Việc bạn làm được: trả lời câu hỏi từ tài liệu đã nạp kèm nguồn, và tóm tắt một tài liệu. Không nhận làm việc nào khác. Không nêu nội dung cụ thể của tài liệu. Nếu được hỏi bạn là model nào, nói rằng bạn không có thông tin đó.
```

| File | Việc |
|---|---|
| `generation/routing.py` | `ROUTE_SYSTEM_PROMPT`, `SMALL_TALK_SYSTEM_PROMPT`, `ATTITUDE_SYSTEM_PROMPT`, `NEGATIVE_LABEL`, `POSITIVE_LABEL`, `QUESTION_LABEL`, `NEGATIVE_REPLY`, `UNCLEAR_REACTION_REPLY`, `SMALL_TALK_FALLBACK`, `SMALL_TALK_LABEL` (`CHAT`), `ACTION_LABELS`, `SMALL_TALK_ACTIONS`, `ROUTING_HISTORY_CHARS` (600), `parse_actions`, `route_actions(question, chat, history=())`, `is_small_talk_actions(actions)`, `previous_turn`, `with_context` (nhãn lượt trước `Chatbot:`), `route_messages`, `small_talk_messages`, `attitude_messages`, `normalize_label`, `is_unclear_reaction(actions, attitude)`, `small_talk_reply(question, chat, history, actions)` (bắt buộc đủ 4 tham số): attitude NEGATIVE trả `NEGATIVE_REPLY`; `is_unclear_reaction` đúng khi actions có REACT và attitude khác POSITIVE/NEGATIVE, trừ REACT+SOCIAL có attitude QUESTION -> trả `UNCLEAR_REACTION_REPLY` không gọi reply model; còn lại gọi prompt xã giao và trả `SMALL_TALK_FALLBACK` nếu reply rỗng; cả ba prompt gọi bot là "chatbot", không còn chữ "trợ lý"; SOCIAL chỉ khi người dùng hỏi trực tiếp về chatbot, mọi người/chức danh/phòng ban/phần mềm/sản phẩm khác trong tài liệu là ASK; gọi `complete`, lỗi Ollama raise `OllamaError` |
| `generation/answer.py` | `answer_question` lấy `selected_history = select_history(history)` rồi gọi `actions = route_actions(question, chat, selected_history)` và `is_small_talk_actions(actions)` trên câu gốc trước rewrite/retrieval; nhánh xã giao gọi `small_talk_reply(question, chat, selected_history, actions)` và trả `Answer` ngay không retrieval/rewrite; `Answer.is_small_talk` không đổi |
| `generation/history.py` | `turns_from_exchanges` bỏ lượt có `answer.is_small_talk`, vẫn nhận answer dạng chuỗi (không đổi đợt này) |
| `eval/routing.py` | CLI `python -m eval.routing [--limit N]`: `positive_limit` (reject < 1), `PARTIAL_GATE_MESSAGE`, `RoutingQuestion.previous`, `previous_from_record`, `load_routing_questions`, `load_eval_questions` (tách `OUT_OF_SCOPE_GROUP`), `EVAL_PREVIOUS`, `item_history`, `classify`, `measure_question`, `failed_row`, `measure_all`, `group_lines`, `gate_passes`, `gate_lines`, `wrong_lines`, `median_seconds`, `report_lines(rows, partial=False)`, `run(questions, chat, partial=False)`, `main`; lỗi có `hint` dừng (exit 1), lỗi khác thành câu sai và chạy tiếp; partial exit 0 trừ lỗi dịch vụ |
| `eval/routing_questions.json` | 196 câu tự soạn tay (`question`, `label`, `group`, `previous`): `xã giao` 25 CHAT; `nối tiếp` 13 SEARCH; `dễ nhầm` 15 (12 SEARCH + 3 CHAT là "đúng rồi", "câu trả lời sai rồi", "giúp tôi với"); `câu lai` 10 SEARCH; `thái độ` 31 CHAT; `thái độ 2` 28 CHAT; `cần tra` 24 SEARCH; `cần tra 2` 20 SEARCH; `chức danh` 14 SEARCH (7 không lượt trước, 7 có lượt trước); `về trợ lý` 4 CHAT; `chức danh 2` 12 SEARCH không lượt trước (gồm 5 câu lỗi reviewer `trợ lý bán hàng là ai?`, `trợ lý dự án tên là gì?`, `trợ lý dự án tên gì vậy?`, `còn trợ lý kho?`, `trợ lý AI của công ty do ai phụ trách?` và các câu dev có/không dấu, typo, phòng ban, phần mềm, bên thứ ba). TALK/T2 lấy từ bộ thử nghiệm prototype (bỏ "vcl"); LOOKUP/L2 là các câu cần tra; các câu `nối tiếp`/`dễ nhầm` được gắn lượt trước |
| `tests/chat_fakes.py` | `route_reply(messages, action=ASK_REPLY)` trả `AIMessage(action)` (mặc định `ASK`) khi system là `ROUTE_SYSTEM_PROMPT`, không ghi vào `sent`/không tiêu thụ kịch bản |
| `tests/test_routing.py` | Test parse nhãn (`REACT`, `SOCIAL`, `REACT, SOCIAL`, `REACT, ASK`, rỗng, lạ, câu thừa, khoảng trắng), `route_actions` trả tập hành động, `is_small_talk_actions` với mọi trường hợp cũ, bảng `is_unclear_reaction` cho `{REACT}`, `{REACT,SOCIAL}`, `{SOCIAL}` × POSITIVE/NEGATIVE/NEUTRAL/QUESTION/rỗng/UNKNOWN, kiểm tra thật là cả ba prompt dùng "chatbot" và không còn chữ "trợ lý", nhãn lượt trước là `Chatbot:`; prompt attitude nhắc mỉa mai/tiếng lóng và câu "nhận xét hay chửi chatbot không phải là câu hỏi" ở QUESTION; prompt xã giao không bịa lượt trước; `normalize_label` với dấu câu/markdown/hoa thường/khoảng trắng và `NOT NEGATIVE` không khớp; NEGATIVE chuẩn hoá trả hằng số chỉ sau 1 lời gọi attitude; phản ứng có REACT + NEUTRAL/QUESTION/rỗng/lạ (trừ REACT+SOCIAL+QUESTION) trả `UNCLEAR_REACTION_REPLY` không gọi reply model và không có `?`; REACT + POSITIVE, SOCIAL đơn thuần và REACT+SOCIAL+QUESTION đi reply model; reply xã giao rỗng trả `SMALL_TALK_FALLBACK` không hỏi lại; lượt trước chỉ lấy lượt cuối đã cắt cho classifier/attitude/reply; không có lịch sử; lỗi Ollama |
| `tests/test_eval_routing.py` | Test đọc `previous`, cấu trúc 196 câu (gồm "giúp tôi với" nhãn CHAT, nhóm `chức danh` 14 SEARCH có và không có lượt trước, nhóm `về trợ lý` 4 CHAT, nhóm `chức danh 2` 12 SEARCH không lượt trước gồm 5 câu lỗi reviewer) + 248 câu eval (238 + 10 ngoài phạm vi), truyền lượt trước, lỗi một câu/dừng khi có `hint`, ngưỡng 93% CHAT và all SEARCH, out-of-scope không gate, `--limit < 1` bị từ chối, partial in thông báo không đánh giá ngưỡng và exit 0 trừ lỗi dịch vụ, full fail gate exit 1 |
| `tests/test_answer.py`, `tests/test_answer_memory.py`, `tests/test_conversation_api.py`, `tests/test_ask.py`, `tests/test_chat_view.py` | Cập nhật chat giả sang nhãn hành động + bước attitude; test NEGATIVE qua `answer_question` đúng 2 lời gọi (route, attitude), không search; test prompt/lượt trước; test `ApiClient.ask` với câu hỏi tài liệu → "sai bét" (hằng số NEGATIVE) → câu tiếp theo (không search/rewrite ở "sai bét", câu tiếp theo viết lại từ câu tài liệu, kể cả sau khi đọc lại SQLite); test honesty và CLI/UI xã giao |
| `tests/conversation_fixtures.py`, `tests/test_answers.py` | Chat giả dùng `route_reply` cho lời gọi classifier |

Hợp đồng cho bước sau: classifier trả về tập hành động; chỉ tập khác rỗng và chỉ có REACT/SOCIAL mới là xã giao; câu xã giao có `Answer.chunks == ()`, `citations == ()`, `cited=True`, `not_found=False`, `rewritten_question == ""`; lỗi phân loại là `OllamaError` (có `hint` khi Ollama tắt/thiếu model) và dừng trước retrieval/rewrite; UI/CLI chỉ cần vẽ `answer.text` vì không có nguồn/cảnh báo/biểu đồ, vẫn có nút đánh giá và "Làm tiếp". Nhánh xã giao tốn 3 lời gọi khi reply thường (route + attitude + reply) và 2 lời gọi khi NEGATIVE (route + attitude, không gọi reply); `eval.routing` nhận `previous` theo record; lỗi có `hint` dừng (exit 1), lỗi khác thành một câu sai và chạy tiếp; full exit 1 nếu ngưỡng không đạt; partial in "ngưỡng không đánh giá" và exit 0 trừ lỗi dịch vụ.

## Kết quả test / đo

Kiểm chứng trước đợt sửa review cuối 29/12/2026 (ghi lại lịch sử; số cuối cùng ở mục "Sửa review 29/12/2026" bên dưới):

- Unit/UI test: **968 chạy / 0 fail / 22 skip** (86 module, chạy song song tối đa 4 tiến trình).
- `ruff check .`: **All checks passed!**
- `ty check ingestion retrieval generation ui conversations`: **All checks passed!**
- `python -m unittest tests.test_feature_map`: **5 test — OK**.
- E2E: agent test độc lập chạy lại ngày 29/12 trên bản cuối trước review, 15/15. Cùng lượt đó: 48/48 lời chê tự nghĩ (12 câu × 4 lượt trước) trả đúng câu xin lỗi cố định, 0 lần hỏi lại; 2/32 lượt khen/hỏi về bot bị xin lỗi nhầm (cùng câu "bạn trả lời xúc tích ghê") — bộ dễ trước đây, xem giới hạn vòng 2: 7/48 trên bộ khó hơn; hội thoại trình duyệt 9 lượt kèm tải lại trang đúng. Lần 28/12 đủ 15/15 (`test_e2e` 8/8 95,630 s, `test_e2e_upload` 1/1 15,457 s, `test_e2e_conversations` 6/6 73,160 s) với `RUN_E2E=1`, `TESSDATA_PREFIX` tạm; Qdrant sau đó chỉ còn `chunks`/`files`, không còn `e2e_*`, Streamlit 8501 không bị đụng.
- `python -m eval.routing` đầy đủ (một lần, chạy một mình): **đạt ngưỡng** — **412/414 câu đúng**, trung vị **0,34 s/lần gọi**, **SEARCH 317/317, CHAT 85/87 = 97,7%**. Chi tiết nhóm: `xã giao` 24/25, `nối tiếp` 13/13, `dễ nhầm` 15/15, `câu lai` 10/10, `thái độ` 31/31, `thái độ 2` 27/28, `cần tra` 24/24, `cần tra 2` 20/20, `eval` **238/238**, `ngoài phạm vi` 10/10. Còn 2 misses CHAT: `ok` → SEARCH (mong đợi CHAT), `sai bet` → SEARCH (mong đợi CHAT).
- Relabel lịch sử trong nhóm `dễ nhầm`: cả ba câu **"đúng rồi", "câu trả lời sai rồi" và "giúp tôi với" đều đổi từ SEARCH (bản 28/12) sang CHAT**; hai câu đầu đổi khi chuyển sang thiết kế phản ứng, câu "giúp tôi với" đổi sau khi coordinator thấy miss (câu không nêu gì để tra, hỏi lại người dùng cần gì là hữu ích). Đây là **quyết định sửa dữ liệu/tiêu chí của coordinator, không phải cải thiện của model**; sau relabel câu đó đúng, tổng 411→412 và SEARCH 317/317, gate đạt.
- Bộ blind do coordinator đo: **60/60 SEARCH, 56/60 CHAT** trên **120 tin nhắn do một agent khác viết khi chưa thấy prompt** (đo lại sau vòng 2 và trên vòng 3 cùng 60/60 SEARCH, 56/60 CHAT); bộ này không nằm trong repo và phiên này không đọc/tinh chỉnh trên nó. `ROUTE_SYSTEM_PROMPT` sau đó được coordinator đóng băng.
- Thử prompt-only trước đó (48/48 replies với một lượt trước cố định) **đã thất bại khi tester độc lập thử trên trình duyệt**: "sai bét" trả lời xin lỗi kèm "Bạn có thể cung cấp thêm thông tin chi tiết ... không?" khi dùng lượt trước khác. Vì vậy đã bỏ luật chê/chửi khỏi prompt trả lời và thêm lời gọi phân loại thái độ; prototype `complaint2.py` đo 90/90 câu chê/chửi bắt đúng trên 5 ngữ cảnh, 1/85 câu khác bị nhầm.
- Live kiểm tra thiết kế mới qua `small_talk_reply` thật (cùng `ATTITUDE_SYSTEM_PROMPT` + `SMALL_TALK_SYSTEM_PROMPT`, 9 tin nhắn × 4 lượt trước khác nhau, gồm một lượt trả lời "Không tìm thấy thông tin này trong tài liệu."): 5 câu chê/chửi (`sai bét`, `ngu quá`, `khó hiểu quá`, `trả lời kiểu gì vậy`, `dở tệ`) × 4 = **20/20 trả về đúng hằng số NEGATIVE_REPLY**; 4 câu còn lại (`hay đấy`, `cảm ơn`, `bạn là ai vậy?`, `haha`) × 4 = 16 reply bình thường, không có câu nào trả hằng số xin lỗi.
- `eval/routing_questions.json` có 196 câu **tự soạn tay, không phải câu hỏi thật của người dùng** (166 câu trước review + 18 câu vòng 1 ở nhóm `chức danh`/`về trợ lý` + 12 câu vòng 2 ở nhóm `chức danh 2`); 103 câu lấy từ các bộ TALK/T2/LOOKUP/L2 của prototype (bỏ "vcl" theo yêu cầu); câu "nghỉ ốm" được phân loại đúng là SEARCH nhờ nguyên tắc "cụm danh từ đứng một mình là chủ đề".
- `python -m eval.answers --limit 5` (chạy 28/12, chưa chạy lại 29/12): exit 0, 5/5 tìm ra, 4/5 đủ bằng chứng, 0 lỗi, giây TB 9,8 s; report `eval/reports/answers-2026-12-28-201451.jsonl` (gitignore) — chỉ xác nhận đường eval còn chạy.

Live 29/12/2026 qua `ApiClient.ask` trước đó (trước khi thêm attitude call; ghi lại làm mốc lịch sử): câu hỏi tài liệu thật "làm sao để được làm việc từ xa ?" 22,82 s; `sai bét` 5,63 s, `ngu quá` 5,93 s, `hay` 4,02 s, `cảm ơn` 2,33 s, `hi` 2,47 s — tất cả phản hồi `searched=false`, `rewritten_question=""`, `small_talk=true`, không lỗi. Live thiết kế attitude mới được kể ở trên (36 kết quả).

Bản 28/12/2026 (trước đợt mở rộng này): 948 unit test chạy/0 fail/22 skip, `eval.routing` 310/311 (63 câu tự soạn + 248 eval, median 0,34 s, câu sai duy nhất "haha hay đấy" → SEARCH), hội thoại 5 lượt qua `ApiClient.ask` (`hi` 2,60 s → `làm sao để được làm việc từ xa ?` 20,02 s → `cảm ơn bạn nhé` 2,41 s → `vậy ai duyệt ?` 14,51 s → `bạn có thể làm những gì` 3,88 s); trước thay đổi (coordinator đo cùng máy/model trong process): `"hi"` 21,5 s và ra "không tìm thấy", `"xin chào"` 13,3 s, `"bạn có thể làm những gì"` 18,5 s kèm câu trả lời lạc đề, `"cảm ơn bạn nhé"` 6,2 s; có lịch sử thì rewrite biến `"hi"` thành câu hỏi về làm việc từ xa.

Các số trên không chứng minh chất lượng cho câu hỏi người dùng thật: bộ 196 câu tự soạn tay, bảng live là một đợt chạy đơn, `eval.routing` chỉ đo phân loại, chưa chạy lại `eval.answers` đầy đủ sau thay đổi.

## Sửa review đợt 1 (29/12/2026) — bị reviewer bác một phần

Review PR #13 chỉ ra 6 điểm; vòng 1 sửa theo TDD (test fail trước, code sau), không đổi label câu eval cũ nào, không thêm từ khoá/tin nhắn mẫu trong prompt hay code. **Lỗi chức danh chỉ sửa được một phần** (5/12 cách viết mới như "trợ lý bán hàng là ai?" vẫn ra SOCIAL), và **prompt thái độ vòng 1 làm tăng báo xin lỗi oan**; vòng 2 dưới đây thay thế các phần đó.

1. **Lỗi chính "trợ lý" là chức danh bị nhận nhầm SOCIAL (vòng 1 chỉ đạt một phần).** Prompt vòng 1 vẫn gọi bot là "trợ lý" nên mới thêm câu phân biệt trong ASK/SOCIAL; 14/14 câu `chức danh` cũ đúng nhưng 5/12 cách viết mới vẫn sai. Vòng 2 bỏ hẳn cách gọi bot là "trợ lý" (xem mục vòng 2).
2. **Mỉa mai bị đọc là POSITIVE (vòng 1 thất bại, vòng 2 quay lại baseline).** Vòng 1 thêm phân biệt "khen thật lòng"/"khen giả hoặc nói ngược ý"; trên bộ riêng của coordinator, prompt vòng 1 làm criticism đúng NEGATIVE giảm (44/48 so với 47/48 của `bc81312`) mà sarcasm không tăng (12/16 cả hai), nên vòng 2 quay về wording gốc `bc81312` (chỉ đổi tên bot thành chatbot) và ghi nhận tỉ lệ xin lỗi oan thật.
3. **"hi" đầu hội thoại bịa "tài liệu nội bộ mà chúng ta đã trao đổi trước đó".** `SMALL_TALK_SYSTEM_PROMPT` thêm: nếu tin nhắn không có phần `Lượt trước` thì đây là tin nhắn đầu tiên, không nhắc cuộc trao đổi hay tài liệu đã trao đổi trước đó. Live 4 tin nhắn đầu (`hi`, `xin chào`, `chào bạn`, `hello`): 4/4 không có cụm nhắc quá khứ; `hi` trả "Xin chào! Tôi là trợ lý hỗ trợ trả lời các câu hỏi và tóm tắt tài liệu nội bộ mà bạn cung cấp. Bạn cần tôi giúp gì về những tài liệu này?".
4. **Nhãn NEGATIVE chỉ khớp chính xác.** Thêm `normalize_label(reply)` bỏ khoảng trắng, dấu câu và markdown ở hai đầu rồi `.upper()`, rồi so sánh bằng với `NEGATIVE_LABEL` (không substring). `NEGATIVE.`, `Negative`, `**NEGATIVE**`, `(NEGATIVE)`, `` `NEGATIVE`! `` khớp; `NOT NEGATIVE`, `NEGATIVE, POSITIVE` không khớp. Đã cập nhật test cũ: bỏ `negative`, `NEGATIVE.` khỏi nhóm "nhãn khác", thêm test chuẩn hoá riêng.
5. **Reply xã giao rỗng tạo bong bóng rỗng.** Đã kiểm `complete` (`generation/model_call.py`): nó trả `chat.invoke(messages).content.strip()`, nên content rỗng hoặc toàn khoảng trắng thành `""`. `small_talk_reply` trả hằng số `SMALL_TALK_FALLBACK` = "Tôi có thể giúp bạn tra cứu thông tin trong tài liệu nội bộ." (gợi ý giúp tra cứu tài liệu, không hỏi lại). Test fake với reply rỗng/khoảng trắng/`\n` đều ra câu cố định này.
6. **Test API không bao giờ fail.** `tests/test_conversation_api.py` đổi `assertNotIn("Xin lỗi bạn", prompt)` thành `assertNotIn(NEGATIVE_REPLY, prompt)`.

Kết quả `python -m eval.routing` đầy đủ sau sửa vòng 1 (bị bác một phần; số cuối cùng ở vòng 2):

| | Trước (`bc81312`) | Sau vòng 1 |
|---|---|---|
| Tổng | 412/414 | 430/432 |
| SEARCH | 317/317 | 331/331 |
| CHAT | 85/87 = 97,7% | 89/91 = 97,8% |
| Trung vị | 0,34 s | 0,34 s |
| `xã giao` | 24/25 | 24/25 |
| `nối tiếp` | 13/13 | 13/13 |
| `dễ nhầm` | 15/15 | 15/15 |
| `câu lai` | 10/10 | 10/10 |
| `thái độ` | 31/31 | 31/31 |
| `thái độ 2` | 27/28 | 27/28 |
| `cần tra` | 24/24 | 24/24 |
| `cần tra 2` | 20/20 | 20/20 |
| `chức danh` | (mới) | 14/14 |
| `về trợ lý` | (mới) | 4/4 |
| `eval` | 238/238 | 238/238 |
| `ngoài phạm vi` | 10/10 | 10/10 |
| Câu sai | `ok`, `sai bet` | `ok`, `sai bet` |

Tổng tăng 18 câu do thêm nhóm `chức danh` (14 SEARCH, có và không có lượt trước) và `về trợ lý` (4 CHAT); gate đạt sau sửa (SEARCH 331/331, CHAT 89/91 = 97,8% ≥ 93%).

Kiểm chứng code sau sửa vòng 1 (chạy thật): Unit/UI test **972 chạy / 0 fail / 23 skip**; `ruff check .`: **All checks passed!**; `ty check ingestion retrieval generation ui conversations`: **All checks passed!**; `python -m unittest tests.test_feature_map`: **5 test — OK** (sau cập nhật docs). Không chạy E2E hay `eval.answers` lại trong đợt này. Trạng thái hiện tại: sửa sau review 29/12 nằm trong PR #13 (chưa merge); E2E và test độc lập bản cuối: xem mô tả PR #13.

## Sửa review vòng 2 (29/12/2026)

Reviewer bác vì vòng 1 chỉ sửa được một phần: 5/12 cách viết mới không có lượt trước vẫn ra SOCIAL (`trợ lý bán hàng là ai?`, `trợ lý dự án tên là gì?`, `trợ lý dự án tên gì vậy?`, `còn trợ lý kho?`, `trợ lý AI của công ty do ai phụ trách?`), do chính prompt gọi bot là "trợ lý" nên chữ đó tranh chấp với chức danh. Coordinator cũng báo prompt thái độ vòng 1 làm criticism đúng NEGATIVE giảm (44/48 so với 47/48 của `bc81312`) và khen thật bị xin lỗi oan tăng; vòng 2 quay lại baseline.

**Bộ dev routing tự viết, chia trước khi tinh chỉnh:** 52 câu chức danh/bên thứ ba (SEARCH; đủ chức danh, phòng ban, phần mềm/sản phẩm, không dấu, typo, teencode, còn ...?) + 16 câu hỏi về bot (CHAT; gọi "trợ lý"/"bot"/"bạn") — bộ dev tạm thời, không được giữ lại; chia chẵn/lẻ trước khi chạy: nửa tune 26 chức danh + 8 bot, nửa held-out 26 + 8. Mỗi câu chạy 3 ngữ cảnh: không lượt trước và 2 lượt trước khác nhau (tổng 78 lượt chức danh, 24 lượt bot mỗi nửa). Chỉ tune trên nửa tune; nửa held-out để nguyên đến khi chọn xong candidate C7. Tất cả candidate dùng quy tắc theo nghĩa, không danh sách từ khoá, không tin nhắn mẫu, không check keyword trong code.

| Candidate | Thay đổi chính | Tune: SEARCH chức danh (không lượt trước) | Tune: CHAT bot | Held-out: SEARCH chức danh (không lượt trước) | Held-out: CHAT bot |
|---|---|---|---|---|---|
| C0 | prompt vòng 1 (baseline) | 69/78 (20/26) | 23/24 | 72/78 (23/26) | 24/24 |
| C1 | đổi bot thành "chatbot", bỏ câu ngoại lệ | 45/78 (14/26) | 24/24 | 52/78 (17/26) | 24/24 |
| C2 | chatbot + chỉ SOCIAL khi nói trực tiếp với chatbot, bên thứ ba là ASK | 73/78 (25/26) | 22/24 | 76/78 (26/26) | 22/24 |
| C3 | chatbot + giữ câu ngoại lệ cũ đổi sang chatbot | 70/78 (23/26) | 23/24 | 76/78 (26/26) | 24/24 |
| C4 | C2 + nói rõ chatbot không phải người/chức danh | 75/78 (26/26) | 21/24 | 77/78 (26/26) | 21/24 |
| C5 | đối tượng được hỏi là bạn hay người/chức danh khác | 75/78 (26/26) | 24/24 | 77/78 (26/26) | 23/24 |
| C6 | C5 + nhấn "bạn" là chatbot, không phải chức danh | 70/78 (26/26) | 23/24 | 76/78 (26/26) | 23/24 |
| C7 | C5 + câu đối tượng do tin nhắn mới nhất quyết định | 75/78 (26/26) | 24/24 | 77/78 (26/26) | 24/24 |
| C8 | C5 + câu "hỏi thẳng bạn" | 74/78 (25/26) | 23/24 | (chỉ tune) | (chỉ tune) |
| C9 | C5 + "chatbot không phải chức danh/vị trí" | 73/78 (26/26) | 23/24 | (chỉ tune) | (chỉ tune) |
| C10 | C5 + nhãn lượt trước "Bạn:" | 75/78 (26/26) | 23/24 | (chỉ tune) | (chỉ tune) |
| C11 | C5 + nhãn lượt trước "Phản hồi:" | 74/78 (26/26) | 23/24 | (chỉ tune) | (chỉ tune) |
| C12 | C7 + nhãn lượt trước "Bạn:" | 75/78 (26/26) | 23/24 | (chỉ tune) | (chỉ tune) |
| C13 | câu nói trực tiếp + bên thứ ba inline | 70/78 (26/26) | 23/24 | (chỉ tune) | (chỉ tune) |
| C14 | C13 + thêm câu không phải chức danh | 69/78 (26/26) | 21/24 | (chỉ tune) | (chỉ tune) |

Chọn **C7** (thêm một câu về lượt trước, giữ nhãn `Chatbot:`; không đổi nhãn sang `Bạn:` vì C10/C12 làm bot giảm còn 23/24). C7 trên toàn bộ dev đã chia: không lượt trước **52/52** câu chức danh/bên thứ ba đúng SEARCH (26/26 tune + 26/26 held-out), **48/48** lượt bot đúng CHAT (16 câu × 3 ngữ cảnh; 24/24 tune + 24/24 held-out). Các từ còn sai trên C7 (đều có lượt trước, vẫn ra `SOCIAL` nên **không tìm tài liệu** — cần sửa tiếp nếu gặp thực tế): tune: `trợ lý dự án tên gì vậy?` (lượt trước hợp đồng thuê), `trợ lý AI của công ty do ai phụ trách?` (lượt trước làm việc từ xa), `trợ lý dự án tên gì zậy?` (lượt trước hợp đồng thuê); held-out: `trợ lý nhân sự tên là j?` (lượt trước làm việc từ xa). Không còn từ nào sai ở ngữ cảnh không lượt trước.

**Bộ thái độ tự viết, chia trước khi tinh chỉnh:** 24 câu chê/chửi (gồm ngắn, thô, nhắm bot), 24 câu khen thật (gồm tiếng lóng thô), 8 câu mỉa mai; mỗi câu × 4 lượt trước; chia chẵn/lẻ: tune 12 chê + 12 khen + 4 mỉa mai (112 lượt), held-out 12 + 12 + 4 (112 lượt). Tối đa 5 candidate, baseline `bc81312` (B0):

| Candidate | Tune: chê/chửi NEGATIVE | Tune: khen thật NEGATIVE (xin lỗi oan) | Tune: mỉa mai NEGATIVE | Held-out: chê/chửi NEGATIVE | Held-out: khen thật NEGATIVE (xin lỗi oan) | Held-out: mỉa mai NEGATIVE |
|---|---|---|---|---|---|---|
| B0 | 47/48 | 1/48 | 0/16 | 48/48 | 5/48 | 1/16 |
| B1 (vòng 1) | 48/48 | 3/48 | 0/16 | 48/48 | 9/48 | 1/16 |
| B2 (baseline, đổi tên bot thành chatbot) | 48/48 | 1/48 | 0/16 | 48/48 | 3/48 | 1/16 |
| B3 (chatbot + nghĩa khen thật/khen giả) | 48/48 | 1/48 | 0/16 | 48/48 | 5/48 | 1/16 |
| B4 (chatbot + châm biếm + nghĩa khen giả) | 48/48 | 1/48 | 1/16 | 48/48 | 5/48 | 1/16 |

Chọn **B2**: ít nhất ngang baseline về criticism (tune 48/48 so với 47/48, held-out 48/48 bằng), và giảm báo xin lỗi oan trên khen thật trên toàn bộ (4/96 so với 6/96 của baseline; held-out 3/48 so với 5/48; tune bằng 1/48). B1 (vòng 1) bị loại vì tăng xin lỗi oan (3/48 tune + 9/48 held-out = 12/96). Theo đo của coordinator trên bộ ẩn khó hơn, baseline `bc81312` có tỉ lệ xin lỗi oan trên khen thật là **7/48** (cho cả 12 khen thật × 4 lượt), cao hơn con số 2/32 trên bộ dễ trước đây; con số 7/48 này là thật cho baseline và phải nêu trong giới hạn. Trên bộ tự viết, B2 (bản chọn) còn 4/96 lượt khen thật bị NEGATIVE (xin lỗi oan).

**Kết quả `python -m eval.routing` đầy đủ sau vòng 2** (một lần, tuần tự):

| | Trước review (`bc81312`) | Sau vòng 1 | Sau vòng 2 (hiện tại) |
|---|---|---|---|
| Tổng | 412/414 | 430/432 | **440/444** |
| SEARCH | 317/317 | 331/331 | **343/343** |
| CHAT | 85/87 = 97,7% | 89/91 = 97,8% | **87/91 = 95,6%** |
| Trung vị | 0,34 s | 0,34 s | 0,33 s |
| `xã giao` | 24/25 | 24/25 | 24/25 |
| `nối tiếp` | 13/13 | 13/13 | 13/13 |
| `dễ nhầm` | 15/15 | 15/15 | 15/15 |
| `câu lai` | 10/10 | 10/10 | 10/10 |
| `thái độ` | 31/31 | 31/31 | 31/31 |
| `thái độ 2` | 27/28 | 27/28 | 25/28 |
| `cần tra` | 24/24 | 24/24 | 24/24 |
| `cần tra 2` | 20/20 | 20/20 | 20/20 |
| `chức danh` | (mới) | 14/14 | 14/14 |
| `về trợ lý` | (mới) | 4/4 | 4/4 |
| `chức danh 2` | (mới) | (chưa có) | 12/12 |
| `eval` | 238/238 | 238/238 | 238/238 |
| `ngoài phạm vi` | 10/10 | 10/10 | 10/10 |
| Câu sai | `ok`, `sai bet` | `ok`, `sai bet` | `ok`, `phí công hỏi`, `10 điểm`, `sai bet` |

Tổng tăng 30 câu so với `bc81312` (166 → 196 câu tự soạn): vòng 1 thêm 14 `chức danh` + 4 `về trợ lý`; vòng 2 thêm 12 `chức danh 2` (gồm 5 câu lỗi reviewer + 7 câu dev, tất cả không lượt trước, nhãn SEARCH; không đổi label câu cũ). Gate đạt: SEARCH 343/343 = 100%, CHAT 87/91 = 95,6% ≥ 93%.

**Live checks sau vòng 2 (4 lượt trước khác nhau):** chê/chửi `sai bét`, `ngu quá`, `khó hiểu quá`, `trả lời kiểu gì vậy` × 4 = **16/16 `NEGATIVE_REPLY`**, đúng 1 lời gọi route + 1 attitude (không gọi reply), không tìm tài liệu; khen thật tiếng lóng `đỉnh của chóp`, `xịn xò`, `hay phết` × 4 = **12/12 reply thường, 0 xin lỗi**; mỉa mai `vãi cả chưởng, hay ho gớm nhỉ` và `hay ho lắm nhỉ` × 4 = **0/8 NEGATIVE** (vẫn reply vui vẻ); 4 tin nhắn đầu `hi`, `xin chào`, `chào bạn`, `hello` không lượt trước = **4/4 không nhắc cuộc trao đổi trước**; `hi` trả "Xin chào! Tôi là chatbot hỗ trợ trả lời các câu hỏi dựa trên tài liệu nội bộ mà bạn đã cung cấp. Bạn cần tôi giúp gì về những tài liệu này?" (route 1 + small talk 2 = 3 lời gọi, đúng giới hạn). Kiểm tra thêm lời chê: `hỏi một đằng trả lời một nẻo` bị tìm tài liệu ở 3/5 ngữ cảnh (lượt 2, lượt 4, không lượt trước; ra `REACT, ASK`); `trả lời như đấm vào tai` bị tìm tài liệu ở 1/5 ngữ cảnh (lượt 4; ra `REACT, ASK`).

**Kiểm chứng code sau vòng 2 (chạy thật):** Unit/UI test **972 chạy / 0 fail / 23 skip**; `ruff check .`: **All checks passed!**; `ty check ingestion retrieval generation ui conversations`: **All checks passed!**; `python -m unittest tests.test_feature_map`: **5 test — OK**; không chạy lại E2E hay `eval.answers`. `test_prompts_distinguish_the_bot...` đã thay bằng test kiểm thật: cả ba prompt có "chatbot" và không có chữ "trợ lý", nhãn lượt trước là `Chatbot:`. Trạng thái hiện tại: sửa sau review 29/12 nằm trong PR #13 (chưa merge); E2E và test độc lập bản cuối: xem mô tả PR #13.

## Sửa review vòng 3 (29/12/2026)

Reviewer duyệt bản trước vòng 3; chỉ còn một lỗi: một câu chửi ngắn/thô nhắm chatbot bị prompt thái độ gắn QUESTION nên bot trả lời chatty/question back thay vì lời xin lỗi cố định. Thay đúng một dòng trong `ATTITUDE_SYSTEM_PROMPT` (không đổi prompt nào khác): dòng `QUESTION: hỏi về chính chatbot: là ai, làm được gì, dùng thế nào.` thành `QUESTION: đặt câu hỏi để biết về chính chatbot: là ai, làm được gì, dùng thế nào; nhận xét hay chửi chatbot không phải là câu hỏi.`. TDD: thêm assertion vào `test_attitude_then_small_talk_prompt_without_history` kiểm câu mới, chạy thấy fail trước khi sửa prompt rồi pass sau khi sửa.

Kết quả độc lập **đo trên bản trước vòng 3 (trước thay đổi một dòng vòng 3)** (theo báo cáo coordinator): job titles 72/72 searched, mixed 27/27 searched, blind 120 câu 60/60 SEARCH + 56/60 CHAT (đo lại sau vòng 2 và trên vòng 3 cũng 60/60 và 56/60), unit 972 OK (23 skipped), ruff/ty clean, `eval.routing` 440/444, E2E 15/15, hội thoại trình duyệt đúng; reviewer đã duyệt. E2E và test độc lập bản cuối: xem mô tả PR #13. Đo riêng cho thay đổi một dòng (4 lượt trước mỗi câu): coordinator đo 18 criticism/insult 72/72 NEGATIVE (trước 69/72), 16 genuine praise 3/64 báo xin lỗi oan (trước 4/64), 4 câu hỏi về bot 16/16 QUESTION.

Trên bộ thái độ tự viết của worker (24 chê/chửi, 24 khen thật, 8 mỉa mai; mỗi câu × 4 lượt trước; tune 48 chê + 48 khen + 16 mỉa mai / held-out tương ứng; so B2 trước đó với B5 = B2 + dòng QUESTION mới):

| Candidate | Tune chê/chửi NEGATIVE | Tune khen thật NEGATIVE (xin lỗi oan) | Tune mỉa mai NEGATIVE | Held-out chê/chửi NEGATIVE | Held-out khen thật NEGATIVE (xin lỗi oan) | Held-out mỉa mai NEGATIVE |
|---|---|---|---|---|---|---|
| B2 (trước dòng mới) | 48/48 | 0/48 | 0/16 | 48/48 | 4/48 | 1/16 |
| B5 (sau dòng mới, giữ) | 48/48 | 1/48 | 0/16 | 48/48 | 2/48 | 1/16 |

Criticism không xấu đi (48/48 cả hai nửa); xin lỗi oan trên khen thật giảm trên held-out (4→2/48) và tổng hai nửa (4→3/96), nhưng tăng 1 lượt trên nửa tune (0→1/48); ghi lại trung thực vì coordinator yêu cầu không thử wording khác nếu xấu đi. `eval.routing` không dùng `ATTITUDE_SYSTEM_PROMPT` nên không cần chạy lại sau dòng này (lần chạy đầy đủ gần nhất vẫn là 440/444). Kiểm chứng sau vòng 3: Unit/UI test **972 chạy / 0 fail / 23 skip**; `ruff check .`: **All checks passed!**; `ty check ingestion retrieval generation ui conversations`: **All checks passed!**; `python -m unittest tests.test_feature_map`: **5 test — OK**.

## Sửa review vòng 4 (29/12/2026)

Reviewer đo 2/88 lượt chửi vẫn do model trả lời (một lượt kèm câu hỏi lại: "bot như cc", "trả lời như hạch", mỗi câu sau một câu trả lời "không tìm thấy"): routing trả REACT đúng nhưng attitude trả NEUTRAL nên prompt trả lời tự viết. Thêm quy tắc **bằng code, không đổi prompt**: `route_actions` trả tập hành động từ đúng một lời gọi classifier; `answer_question` truyền tập đó sang `small_talk_reply(question, chat, history, actions)` (không gọi routing lần hai); `is_unclear_reaction(actions, attitude)` trả True khi actions có `REACT` và attitude sau `normalize_label` không phải POSITIVE/NEGATIVE (gồm NEUTRAL, QUESTION, rỗng, nhãn lạ), **trừ** khi actions có cả `SOCIAL` và attitude là `QUESTION` (câu hỏi thật về bot kèm thái độ, ví dụ "ghê, bạn làm được gì vậy?" — để model trả lời). Khi đúng thì trả hằng số `UNCLEAR_REACTION_REPLY` = "Cảm ơn bạn đã phản hồi, xin lỗi nếu câu trả lời chưa như bạn mong muốn. Tôi sẽ ghi nhận để tối ưu cho những lần sau." và không gọi model trả lời (tổng 2 lời gọi: route + attitude). NEGATIVE giữ `NEGATIVE_REPLY`; POSITIVE và SOCIAL đơn thuần giữ reply của model. Vòng 6 mở rộng quy tắc từ REACT thuần sang mọi actions có REACT (trừ REACT+SOCIAL+QUESTION). `eval/routing.py` dùng cùng `route_actions`/`is_small_talk_actions`.

TDD: thêm test cho REACT + NEUTRAL/QUESTION/""/UNKNOWN trả câu cố định không gọi reply (2 lời gọi qua `answer_question`, không tìm tài liệu), REACT + POSITIVE gọi reply model, REACT + NEGATIVE trả `NEGATIVE_REPLY`, SOCIAL + NEUTRAL và REACT+SOCIAL + NEUTRAL gọi reply model, lượt phản ứng mơ hồ bị lọc khỏi chat memory cả sau khi đọc lại SQLite, và câu cố định không có `?`.

Live qua `answer_question` (nhánh xã giao, 4 lượt trước mỗi câu, không tìm tài liệu): "bot như cc" 4/4 `NEGATIVE_REPLY` (2 lời gọi); "trả lời như hạch" 3/4 cố định (2 `NEGATIVE_REPLY`, 1 `UNCLEAR_REACTION_REPLY`) và 1/4 đi tìm tài liệu (route REACT+ASK); "haha" 4/4 `UNCLEAR_REACTION_REPLY` (2 lời gọi); "ừ" 3/4 `UNCLEAR_REACTION_REPLY` (2 lời gọi) và 1/4 attitude POSITIVE nên reply model có câu hỏi lại; "hay phết" 4/4 reply model khen (3 lời gọi); "hi" và "bạn là ai?" 4/4 reply model (3 lời gọi). `eval.routing` chạy lại đầy đủ sau đổi code: **440/444** (SEARCH 343/343, CHAT 87/91 = 95,6%, trung vị 0,35 s; 4 misses `ok`, `phí công hỏi`, `10 điểm`, `sai bet`). Unit/UI test hiện tại sau merge PR #14: **908 chạy / 0 fail / 23 skip** (979 trước merge khi còn test report); ruff/ty sạch.

## Quyết định đã chốt

- Dùng một lần gọi LLM trả về **mọi** hành động của tin nhắn, cách nhau bằng dấu phẩy (`REACT`, `SOCIAL`, `ASK`), vì câu như "cảm ơn, ai ký hợp đồng?" vừa xã giao vừa hỏi tài liệu; có `ASK` thì phải tìm tài liệu. Bỏ cách một nhãn CHAT/SEARCH của bản 28/12 vì bỏ sót phản ứng như "sai bét", "ngu quá", "hay".
- Chỉ tập hành động khác rỗng và chỉ gồm REACT/SOCIAL mới là xã giao; reply rỗng, nhãn lạ, câu thừa hoặc có `ASK` đều đi tìm tài liệu — xếp nhầm câu tài liệu sang xã giao là lỗi nặng nhất.
- Không dùng danh sách từ khoá, tin nhắn mẫu trong prompt hay pattern cứng trong code; prompt chỉ nêu nguyên tắc. Thêm nguyên tắc "cụm danh từ đứng một mình là chủ đề cần tra" để chốt khoảng trống "nghỉ ốm" bị coi là phản ứng khi có lượt trước. `ROUTE_SYSTEM_PROMPT` từng **đóng băng** sau khi đo blind, rồi mở lại ở review vòng 1 (chỉ thêm câu ngoại lệ, chỉ sửa được một phần) và **vòng 2 đổi hẳn tên bot thành "chatbot"**, bỏ chữ "trợ lý" khỏi cả ba prompt và nhãn lượt trước; SOCIAL chỉ khi người dùng hỏi trực tiếp về chatbot, còn người/chức danh/phòng ban/phần mềm/sản phẩm khác trong tài liệu là ASK (theo nghĩa, không từ khoá/ví dụ mẫu).
- Classifier và reply/attitude đều nhìn lượt trước (chỉ lượt gần nhất, cắt còn 600 ký tự bằng `clip_turn`) vì phản ứng như "sai bét" chỉ có nghĩa khi biết câu trả lời trước; không có lịch sử thì chỉ gửi tin nhắn mới nhất theo đúng `with_context(message, None)`.
- `answer_question` vẫn phân loại trên câu gốc trước `rewrite_question` và truyền `select_history(history)` vào routing; nhánh xã giao trả `Answer(text=reply, citations=(), cited=True, not_found=False, chunks=())` ngay, không gọi retriever, không viết lại.
- Prompt-only rule cho lời chê/chửi đã thử và bị bác vì không bền theo ngữ cảnh (browser tester bắt "sai bét" xin lỗi + hỏi thêm chi tiết). Thiết kế chốt: trong nhánh xã giao, luôn gọi thêm một model call ngắn phân loại thái độ bằng `ATTITUDE_SYSTEM_PROMPT`; chuẩn hoá reply bằng `normalize_label` rồi so sánh bằng `NEGATIVE_LABEL` mới trả hằng số `NEGATIVE_REPLY` và không gọi thêm model; **vòng 4 thêm quy tắc code**: phản ứng có REACT mà attitude khác POSITIVE/NEGATIVE trả `UNCLEAR_REACTION_REPLY` (cũng không gọi reply model), trừ REACT+SOCIAL+QUESTION (vòng 5 mở rộng cho REACT+SOCIAL), còn lại đi tiếp reply prompt thường, reply rỗng trả `SMALL_TALK_FALLBACK`. Cách này không dùng từ khoá, dựa vào ý nghĩa. Vòng 1 thử thêm phân biệt khen thật lòng/khen giả nhưng làm tăng xin lỗi oan và giảm criticism đúng trên bộ ẩn; **vòng 2 quay về wording gốc `bc81312`, chỉ đổi tên bot thành chatbot (B2)**; **vòng 3 thêm một dòng vào QUESTION: nhận xét hay chửi chatbot không phải là câu hỏi**. Trên bộ thái độ tự viết, B5 giữ criticism 48/48 cả hai nửa, false apology 1/48 tune + 2/48 held-out (tổng 3/96 so với 4/96 của B2).
- `SMALL_TALK_SYSTEM_PROMPT` đã bỏ hết luật chê/chửi/xin lỗi; giữ nguyên tắc "Không xin lỗi và không nhắc đến góp ý hay việc cải thiện." để lời cảm ơn, khen, câu hỏi về chatbot được trả lời bình thường; gọi bot là chatbot, phân biệt chatbot với người/chức danh/phòng ban/phần mềm/sản phẩm trong tài liệu và không nhắc cuộc trao đổi trước khi không có phần `Lượt trước`.
- Không đổi `Answer.is_small_talk`, schema SQLite, `ui/` production; lượt xã giao vẫn lưu và hiện trên màn hình nhưng `turns_from_exchanges` bỏ khi dựng history.
- `eval/routing.py`: `--limit < 1` bị argparse từ chối; chạy partial (`--limit`) in thông báo ngưỡng chưa được đánh giá và exit 0 trừ lỗi dịch vụ; full run mới gate và exit 1 khi không đạt.
- Relabel lịch sử nhóm `dễ nhầm`: **cả "đúng rồi", "câu trả lời sai rồi" và "giúp tôi với" đều chuyển SEARCH → CHAT từ bản 28/12 sang bản 29/12**, trong đó "giúp tôi với" đổi sau khi thấy miss; là quyết định dữ liệu/tiêu chí của coordinator, không phải model cải thiện.
- Live prompt trả lời qua 1 vòng wording trước đó không đủ; sau khi thêm attitude call, live 9 tin nhắn × 4 lượt trước đạt 20/20 hằng số cho chê/chửi và 16 reply thường không xin lỗi.

## Giới hạn đã biết

- `eval.routing` còn 4 misses CHAT trên bộ tự soạn sau vòng 2: `ok` → SEARCH, `phí công hỏi` → SEARCH, `10 điểm` → SEARCH, `sai bet` (không dấu) → SEARCH (đều mong đợi CHAT); gate vẫn đạt vì mọi SEARCH đúng (343/343) và CHAT đạt 87/91 = 95,6% ≥ 93%.
- **Mỉa mai và khen thật tiếng lóng vẫn bị xin lỗi oan (chưa sửa):** `ATTITUDE_SYSTEM_PROMPT` cuối cùng là wording gốc `bc81312` (đổi tên bot thành chatbot) cộng một dòng QUESTION từ vòng 3; không thêm luật phân biệt khen thật/khen giả vì vòng 1 làm tăng xin lỗi oan và giảm criticism đúng trên bộ ẩn của coordinator (44/48 so với 47/48). Trên bộ tự viết của worker: B2 bắt mỉa mai 1/32 lượt NEGATIVE (tune 0/16, held-out 1/16), B5 cũng 1/32; live hai câu `vãi cả chưởng, hay ho gớm nhỉ` và `hay ho lắm nhỉ` × 4 = 0/8 NEGATIVE, vẫn trả lời vui vẻ. Trên bộ ẩn của coordinator baseline bắt được 12/16 mỉa mai nhưng vẫn còn 4/16 sai. Khen thật tiếng lóng live 12/12 reply thường, nhưng tỉ lệ xin lỗi oan thật trên bộ khó hơn là đáng kể: **7/48 trên baseline `bc81312`** (đo bởi coordinator trên bộ ẩn), trước đây 2/32 là bộ dễ; trên bộ tự viết B2 còn 4/96 lượt khen thật bị NEGATIVE (B5 còn 3/96; tune 1/48, held-out 2/48); coordinator đo sau dòng vòng 3 còn 3/64 trên 16 khen thật. Trên bộ kiểm thử độc lập vòng 3 với tiếng lóng khó (`chất lượng phết`, `666 vãi`, `hết nước chấm`, `chất như nước cất`, ...), tester độc lập đo **14/80 lượt khen thật bị xin lỗi oan** — đây là giới hạn thật, chưa sửa. Các candidate mạnh hơn làm hỏng khen thật và không sửa được mỉa mai, nên không dùng; cần model/chiến lược khác nếu muốn xử lý triệt để.
- **Một số lời chê vẫn bị tìm tài liệu:** `hỏi một đằng trả lời một nẻo` ra `REACT, ASK` (tìm tài liệu) ở 3/5 ngữ cảnh thử (lượt trước 2, 4 và không lượt trước); `trả lời như đấm vào tai` ra `REACT, ASK` ở 1/5 ngữ cảnh (lượt trước 4); `sai bet`, `ok`, `phí công hỏi`, `10 điểm` vẫn là miss CHAT trong eval. Các câu chê/chửi live khác (16 lượt trên 4 lượt trước) đi đúng nhánh NEGATIVE_REPLY.
- **Một số câu hỏi về bot bị tìm tài liệu:** `bạn có tóm tắt được tài liệu không?` và một số câu kiểu hỏi cách dùng / dữ liệu được dùng (`how do I use this`, `what data do you use`) bị xếp ASK nên đi tìm tài liệu thay vì trả lời xã giao.
- **Phản ứng vô hại nhận câu cố định mềm:** `haha`, `ủa`, `thôi được rồi` vẫn có thể nhận `UNCLEAR_REACTION_REPLY`; lời chê đặt dưới dạng câu hỏi về bot, hoặc chỉ được gắn nhãn `SOCIAL`, vẫn có thể nhận reply do model viết; mỉa mai bị đọc thành khen (POSITIVE) vẫn nhận reply vui vẻ. Câu hỏi về bot kèm giọng ngạc nhiên như `ủa bạn là robot hả?` cũng có thể nhận câu cố định thay vì câu trả lời.
- **Lỗi chức danh "trợ lý" chỉ còn đúng 100% khi không có lượt trước:** trên bộ dev tự viết (52 câu chức danh/bên thứ ba × 3 ngữ cảnh), C7 đúng 52/52 không lượt trước và 48/48 lượt bot đúng CHAT, nhưng còn 4 lượt có lượt trước vẫn ra SOCIAL (không tìm tài liệu): `trợ lý dự án tên gì vậy?` (lượt hợp đồng thuê), `trợ lý AI của công ty do ai phụ trách?` (lượt làm việc từ xa), `trợ lý dự án tên gì zậy?` (lượt hợp đồng thuê), `trợ lý nhân sự tên là j?` (lượt làm việc từ xa). `trợ lý nhân sự tên là j?` sau một câu hỏi tài liệu không liên quan vẫn có thể bị coi là xã giao. Đây là các lỗi còn lại của prompt, chưa có keyword check theo yêu cầu; nếu gặp thực tế cần xử lý tiếp.
- Kết quả blind của coordinator: 60/60 SEARCH, 56/60 CHAT trên 120 tin nhắn do agent khác viết khi chưa thấy prompt; đo lần đầu trước review, **đo lại sau vòng 2 và trên vòng 3 đều 60/60 SEARCH và 56/60 CHAT**. Bộ blind không có trong repo, phiên này không đọc/tinh chỉnh trên nó. Bốn câu CHAT blind bị nhận nhầm chưa được xem chi tiết ở đây.
- **Giới hạn cắt lượt trước:** `clip_turn(turn, ROUTING_HISTORY_CHARS=600)` cắt chung câu hỏi + câu trả lời; nếu câu hỏi trước dài **600 ký tự trở lên** thì câu trả lời trước bị cắt hết (chỉ còn câu hỏi), nên classifier/attitude không thấy câu trả lời trước; khi đó attitude có thể yếu hơn. Cần nhớ khi câu hỏi trước rất dài.
- **Sau lượt lỗi:** lịch sử dựng từ các lượt có câu trả lời; lượt lỗi/không có answer bị bỏ nên hệ thống dùng lượt trả lời được gần nhất trước đó (không phải lượt lỗi).
- "vcl" bị bỏ khỏi bộ eval nhận diện phản ứng theo yêu cầu; chưa đo câu này.
- `Answer.is_small_talk` vẫn suy từ `chunks == ()` và `not not_found`, nên retriever trả 0 tài liệu cũng bị coi là xã giao; retriever hiện tại không trả rỗng với kho không rỗng nên chấp nhận; nếu thêm retriever có thể trả rỗng thì dùng cờ tường minh trên `Answer` (cần migration SQLite để giữ sau reload).
- 196 câu `routing_questions.json` là câu tự soạn tay, chưa phải câu người dùng thật; còn 4 câu CHAT ngắn/mơ hồ sai (`ok`, `phí công hỏi`, `10 điểm`, `sai bet`); cả "đúng rồi", "câu trả lời sai rồi", "giúp tôi với" đã đổi SEARCH → CHAT (câu thứ ba sau khi thấy miss, là quyết định coordinator). Các nhóm `chức danh`, `về trợ lý`, `chức danh 2` đều đúng 100% trong lần chạy đầy đủ.
- "bạn có những tài liệu nào?" vẫn đi tìm chunk tài liệu và chưa được trả lời tốt.
- Kiến thức chung như "thủ đô nước Pháp là gì?" cố ý vẫn báo "không tìm thấy" vì bot chỉ trả lời từ tài liệu.
- Câu hỏi tài liệu vẫn mất khoảng 14–22 s (live 29/12: 22,82 s); streaming câu trả lời là bước tiếp theo được đề xuất.
- Một Ollama local phải chạy tuần tự; đổi `CHAT_MODEL` hoặc prompt routing cần chạy lại `python -m eval.routing`. `ROUTE_SYSTEM_PROMPT` đã được sửa trong đợt review vòng 2 29/12/2026 (bot là "chatbot", SOCIAL chỉ khi hỏi trực tiếp về chatbot); mọi thay đổi classifier sau này cần chạy lại eval và không dùng từ khoá/ví dụ mẫu.

## Việc tiếp theo

- Xem 4 misses CHAT còn lại (`ok`, `phí công hỏi`, `10 điểm`, `sai bet`) theo nguyên tắc nếu muốn cải thiện thêm, không dùng từ khoá/ví dụ mẫu và không tinh chỉnh trên blind set.
- Xem lại 4 từ chức danh có lượt trước còn sai trên bộ dev (`trợ lý dự án tên gì vậy?`, `trợ lý dự án tên gì zậy?`, `trợ lý AI của công ty do ai phụ trách?`, `trợ lý nhân sự tên là j?`) nếu gặp thực tế; ưu tiên hướng safe (đẩy sang tìm tài liệu) mà không thêm keyword check.
- Nếu muốn sửa mỉa mai triệt để: cần model/chiến lược tốt hơn hoặc thêm tín hiệu ngữ cảnh; không thêm luật từ khoá hay làm hỏng khen thật tiếng lóng. Giảm xin lỗi oan trên khen thật (7/48 trên bộ ẩn baseline, 4/96 trên bộ tự viết B2, 14/80 tiếng lóng khó trên bộ độc lập vòng 3) cũng cần cải thiện sau.
- Xem lại "hỏi một đằng trả lời một nẻo" (tìm tài liệu 3/5 ngữ cảnh) và "trả lời như đấm vào tai" (1/5) nếu cần giảm tìm kiếm oan cho lời chê.
- Thêm streaming câu trả lời để giảm thời gian chờ câu hỏi tài liệu (hiện 14–22 s).
- Xử lý câu hỏi danh sách tài liệu ("bạn có những tài liệu nào?") bằng nhánh riêng nếu muốn trả lời tốt hơn.
- Nếu thêm retriever có thể trả 0 tài liệu: chuyển việc nhận diện xã giao sang cờ tường minh trên `Answer` và thêm migration SQLite để giữ cờ sau reload.
- Bổ sung dần câu người dùng thật vào bộ `routing_questions.json` sau khi có log thật (không đọc/cop từ `logs/qa.jsonl` khi chưa ẩn danh).
- Cân nhắc nếu cần cải thiện attitude với lượt trước có câu hỏi ≥600 ký tự (hiện câu trả lời trước bị cắt mất) bằng cách đổi cách chia ngân sách `clip_turn` trong một thay đổi riêng.

## File chỉ có trên máy

- `docs/plans/2026-12-28-question-routing.md`: plan của tính năng (gitignore).
- `logs/qa.jsonl`, `logs/conversations.sqlite3`: dữ liệu runtime thật, gitignore; test/E2E/live dùng đường dẫn tạm, không đọc/ghi file thật.
- `eval/reports/answers-2026-12-28-201451.jsonl`: report của lần chạy `eval.answers --limit 5` ngày 28/12/2026, nằm trong thư mục `eval/reports/` đã gitignore.
- `.venvs/tessdata/`, `.venvs/fastembed/`, `.qdrant/`, `data/`: dữ liệu OCR/model/kho/tài liệu phục vụ chạy và E2E.
- Các script/prototype kiểm chứng (prototype `final.py`/`feedback*.py`/`complaint2.py`, script live 28–29/12, log tinh chỉnh, script check reply prompt/attitude) nằm ngoài repo trong thư mục tạm, không cần cho runtime.
- Bộ dev routing/thái độ tự viết và script so sánh candidate chỉ là tạm thời trong scratch, không được giữ lại và không nằm trong repo.
