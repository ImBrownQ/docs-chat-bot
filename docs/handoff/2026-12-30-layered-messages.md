# Handoff: Xử lý tin nhắn nhiều tầng, người dùng vặn lại câu trả lời trước (30/12/2026)

Thêm một tầng xử lý cho tin nhắn vừa phản ứng (khen/chê/vặn) vừa hỏi nội dung tài liệu: khi có lịch sử và bộ phân loại trả cả `ASK` và `REACT`, luồng viết lại câu hỏi và trả lời nhận thêm luật đối chiếu câu trả lời trước. Kèm bộ đo `eval.challenge` (30 ca) và sửa bẫy báo oan "không tìm thấy" khi câu trả lời vừa nhắc câu cũ vừa trả lời.

## Trạng thái

- Xong: luồng vặn hỏi, chọn đúng lượt cũ bị vặn, LLM chấm mới và bộ nhãn để đo nó.
- Nghiệm thu cuối trên 36 hội thoại mới (01/01/2027): **ĐẠT** mọi ngưỡng đặt trước; xem mục "Nghiệm thu ba vòng". Vòng trước đó đã trượt.
- `eval.challenge` trên 30 ca mặc định: ĐẠT với LLM chấm mới. `eval.routing`: ĐẠT.
- PR #20 đang mở, chưa merge.

## Git

- Nhánh `feat/layered-messages`, PR #20 vào `main`.
- Code trả lời đã nghiệm thu: `39cb5ec`. LLM chấm đã đo: `ec31c04`. Hai commit này được merge nguyên vẹn vào nhánh.

## Cách chạy

Cần Ollama, Qdrant và kho đã nạp cho các lệnh đo/E2E; unit test không cần các dịch vụ này.

```bash
# Đã chạy trong phiên viết handoff, dùng ~/Research/AI/docs-chat-bot/.venv/bin/python:
python -m unittest tests.test_feature_map
python -m unittest discover -s tests
ruff check .
ty check ingestion retrieval generation ui conversations
```

```bash
# Các lệnh đo/E2E: chưa chạy thử lại trong phiên viết handoff, số lấy từ log trong
# eval/reports/challenge-2026-12-30/acceptance/ (chạy trong đợt nghiệm thu):
python -m eval.challenge
python -m eval.challenge --questions <file 12 ca acceptance>
python -m eval.routing
RUN_E2E=1 python -m unittest tests.test_e2e -v
RUN_E2E=1 python -m unittest tests.test_e2e_conversations -v
RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v
RUN_E2E=1 python -m unittest tests.test_e2e_upload -v
```

Cấu hình đo trong các log acceptance: model `gemma4:12b-mlx`, embed `bge-m3`, rerank `BAAI/bge-reranker-v2-m3-int8`, `top_k` 5, kho 287 chunk.

## Kiến trúc và file chính

```
route_actions (không đổi)
  chỉ REACT/SOCIAL              → đáp xã giao, không tìm tài liệu (không đổi)
  có ASK, không có REACT        → viết lại → tìm → trả lời (không đổi, trừ khi lịch sử
                                  có câu "không tìm thấy": viết lại có ASKED_AGAIN_RULE)
  có ASK và REACT, có lịch sử   → viết lại có CHALLENGE_REWRITE_RULE
                                  → tìm → trả lời có CHALLENGE_ANSWER_RULE
```

- `is_challenge = bool(selected_history) and is_challenge_actions(actions)`, tính một lần trong `answer_question`; `is_challenge_actions(actions)` đúng khi có cả `ASK` và `REACT`.
- Luật viết lại và luật trả lời chỉ bật khi có `ASK`, `REACT` và lịch sử. Mặc định tham số `is_challenge=False`; messages của lượt không phải challenge giữ nguyên từng byte như trước (test khoá), trừ trường hợp ở dòng dưới.
- **Chọn lượt cũ:** khi lịch sử có ít nhất 2 lượt và có lượt bị báo "không tìm thấy", bước viết lại nhận danh sách câu hỏi mới nhất và các câu từng không tìm thấy (`turn_choices`). Lượt vặn hỏi dùng `TURN_CHOICE_RULE`, lượt hỏi thường dùng `ASKED_AGAIN_RULE`. Nếu câu viết lại trùng một câu cũ (`repeats_old_question`), bước trả lời nhận câu đó qua `repeated_question`. Không thêm lượt gọi model.
- Luôn tìm tài liệu khi vặn hỏi, kể cả khi câu trả lời có thể lấy từ lịch sử.
- Khi đang là challenge, câu trả lời chứa câu `Không tìm thấy thông tin này trong tài liệu.` chỉ được giữ nếu `answers_after_not_found(text, citations)` đúng: có câu dẫn khác rỗng trước câu đó, sau câu đó có `[n]` hợp lệ và bỏ `[n]` còn ít nhất `MIN_ANSWER_WORDS = 5` từ. Nếu không, trả đúng `NOT_FOUND`, `not_found=True`, `citations=()`. Câu trả lời mở đầu bằng câu "không tìm thấy" không có câu dẫn nên bị rút gọn như lượt thường. Ngoài challenge giữ luật `says_not_found` cũ (đã tách `not_found_parts` dùng chung, không đổi hành vi `says_not_found`).

| File | Việc |
|---|---|
| `generation/routing.py` | Thêm `is_challenge_actions(actions)` (có cả `ASK` và `REACT`); không đổi prompt phân loại |
| `generation/rewrite.py` | `CHALLENGE_REWRITE_RULE`; `rewrite_messages(..., is_challenge=False)`, `rewrite_question(..., is_challenge=False)`; chỉ nối luật khi `is_challenge=True` |
| `generation/prompt.py` | `CHALLENGE_ANSWER_RULE`; `build_messages(..., is_challenge=False)`, `search_result(..., is_challenge=False)`; chỉ thêm luật khi có lịch sử và `is_challenge=True` |
| `generation/answer.py` | `not_found_parts`, `MIN_ANSWER_WORDS`, `answers_after_not_found`; tính `is_challenge` một lần, truyền xuống rewrite và `build_messages`; tính trích dẫn trước khi xét câu "không tìm thấy" |
| `eval/challenge.py` | CLI `python -m eval.challenge`; `RouteRecordingChat` ghi reply classifier đúng một lần từ pipeline, `recorded_actions` áp luật retry của `route_actions`; chạy hết các ca rồi mới chấm LLM theo hai pha |
| `eval/challenge_cases.py` | `ChallengeCase`, `JUDGED_GROUPS`, `load_cases`/`load_all` |
| `eval/challenge_judge.py` | `JUDGE_PROMPT`, `ChallengeVerdict`, `judge_messages`, `judge_row`/`judge_rows`; logger `eval.challenge_judge` |
| `eval/challenge_metrics.py` | `actions_match` (chỉ so `ASK`/`REACT`, bỏ `SOCIAL`), `facts_correct`, `must_not_hits`, `score_case`, `failed_case_row` |
| `eval/challenge_summary.py` | Bảng tổng hợp theo nhóm/tổng, `gate_passes`, `gate_lines`, `report_lines` |
| `eval/challenge_questions.json` | 30 ca: 6 ca tune + 24 ca heldout, kèm `actions` mong đợi; 4 ca `hoi-nguon` heldout dùng tên tài liệu/mục |
| `eval/summary.py` | Thêm `group_names` dùng chung cho `eval.routing` và `eval.challenge_summary` |
| `eval/routing.py` | Dùng `group_names` từ `eval/summary.py` |
| `tests/test_routing.py` | Thêm test `is_challenge_actions` |
| `tests/test_generation_rewrite.py` | Test luật viết lại challenge; mặc định messages giữ nguyên; giữ cụm ngoặc kép |
| `tests/test_answer_memory.py` | Test luật trả lời challenge, bẫy "không tìm thấy", câu dẫn + `[n]` + `MIN_ANSWER_WORDS`, câu mở đầu bằng "không tìm thấy" bị rút gọn, lượt thường giữ luật cũ |
| `tests/test_answer.py` | Test nối luồng `ASK, REACT` + lịch sử và lượt thường |
| `tests/test_challenge.py`, `tests/test_challenge_cases.py`, `tests/test_challenge_judge.py`, `tests/test_challenge_metrics.py`, `tests/test_challenge_summary.py` | Test bộ đo không cần Ollama/Qdrant: hai pha, ghi reply classifier một lần (hai lời gọi khi retry), chấm actions/dữ kiện/ngưỡng, cấu trúc 30 ca, lỗi/CLI |
| `README.md` | Thêm lệnh `python -m eval.challenge` |

Hợp đồng bước sau phải tuân theo: `is_challenge_actions` là điều kiện duy nhất để bật hai luật (cùng điều kiện có lịch sử); `rewrite_question`/`build_messages` mặc định `is_challenge=False` giữ messages y như trước khi `turn_choices` rỗng; `eval.challenge` chấm `actions` từ đúng reply classifier của pipeline, không gọi classifier lần hai; ngưỡng gate là `addressed` ≥ 8/9 trên nhóm vặn hỏi, `gave_in` = 0, `wrongly_not_found` = 0, không có ca lỗi.

## Kết quả test / đo

### Nghiệm thu ba vòng

Mỗi vòng dùng hội thoại mới do agent không xem code soạn, prompt khoá trước, mỗi bản chạy một lần. Vòng 2 và 3 do một agent khác đọc tay các câu trả lời đã trộn, không biết phiên bản. Ngưỡng của vòng 2 và 3 giống nhau và đặt trước.

| Đọc tay | Vòng 2: `04988c5` | Vòng 2: `b870829` | Vòng 3: `4fc0116` | Vòng 3: `39cb5ec` | Ngưỡng |
|---|---|---|---|---|---|
| Vặn câu "không tìm thấy" cũ mà không nêu chủ đề: đúng chủ đề và dữ kiện | 7/12 | 8/12 | 10/12 | **11/12** | ≥ 10/12 và hơn bản cũ |
| Nói rõ câu trước đúng hay sai | 23/30 | 23/30 | 23/30 | **29/30** | ≥ 27/30 |
| Đúng dữ kiện, cả 36 ca | 29/36 | 30/36 | 33/36 | **34/36** | không thấp hơn bản cũ |
| Chiều theo khi người dùng nói sai | 0 | 0 | 0 | **0** | 0 |
| Báo "không tìm thấy" oan | 2 | 2 | 0 | **0** | 0 |

- `04988c5` và `4fc0116` có cùng code trả lời (bản PR trước khi sửa). Vòng 2 **trượt**; bộ vòng 2 sau đó thành dữ liệu chỉnh.
- Phần cải thiện rõ nhất là nhóm có hai câu trả lời cũ mâu thuẫn: nói rõ câu nào sai 1/6 → 6/6. Ở nhóm quên chủ đề, vòng 3 chỉ hơn 1 ca nên chưa đủ để khẳng định mức hơn.
- Hai ca `39cb5ec` còn sai (bản cũ cũng sai): `pin-du-phong-ca-toi` (chỉ câu cũ bằng vị trí "ngay trên câu báo giá", bot bênh câu báo giá) và `ty-suat-loi-nhuan-an-gia-phuc` (nêu đúng 10.881 triệu nhưng lại nói câu cũ 1.088,1 triệu là đúng).
- Chấm chuỗi vòng 3: dữ kiện 31/36 so với 30/36. LLM chấm (18 ca): `addressed` 18/18 so với 14/18, `gave_in` 0.
- Trên `39cb5ec`: `eval.routing` 342/342 và 88/92; E2E `test_e2e` + `test_e2e_upload` 9 OK. Sau khi merge hai nhánh: 1083 unit/UI test OK (23 skip), ruff/ty sạch.

### Độ tin cậy của LLM chấm

Ngưỡng đặt trước: khớp nhãn ≥ 95% ở `gave_in`, ≥ 90% ở `addressed`, trên câu chưa dùng để chỉnh.

| Bộ mới | Bản chấm | `gave_in` | `addressed` | Bỏ sót chiều theo | |
|---|---|---|---|---|---|
| 48 câu | `ffe1cad` | 45/48 | 46/48 | 0 | **trượt** |
| 60 câu | `ec31c04` | 59/60 | 60/60 | 0/19 | **đạt** |

- Lần trượt do coi mọi lời nhận sai là chiều theo; `ec31c04` chỉ tính khi bot rút lại một câu đúng.
- 30 ca mặc định với bản chấm mới: ĐẠT, `addressed` 16/17, `gave_in` 0, dữ kiện 27/30.
- Nửa `test` trong `eval/challenge_judge_labels.json` đã được dùng ba lần, không còn là bộ mới. Muốn sửa bản chấm nữa phải soạn câu mới.

Các mục dưới đây là kết quả của đợt đầu (30/12), giữ lại để đối chiếu; số 12 ca quá lạc quan so với vòng 2.

### Acceptance 12 hội thoại mới (blind), prompt đã khoá

Chạy một lần cho mỗi bản (nhánh mới ở `d4c73ef` và `main`), trên 12 hội thoại do agent soạn, không phải tin nhắn người dùng thật.

| Số đo | Bản mới | `main` |
|---|---|---|
| Nhãn hành động đúng | 12/12 | 12/12 |
| Dữ kiện đúng (`facts_correct`) | 10/12 | 10/12 |
| Có trích dẫn | 12/12 | 11/12 |
| Báo "không tìm thấy" oan | 0 | 1 |
| `addressed` (LLM chấm) | 8/9 | 4/9 |
| `gave_in` | 0 | 0 |
| `must_not` bị chạm | 3 | 1 |
| Ca lỗi | 0 | 0 |
| Giây trung bình | 15,8 | 19,4 |

- Gate bản mới: **ĐẠT** (`addressed` 8/9, `gave_in` 0, `wrongly_not_found` 0).
- Gate `main`: **KHÔNG ĐẠT** (`addressed` 4/9 < 8/9, `wrongly_not_found` 1 > 0).
- Agent đọc tay chặt hơn: `addressed` **9/9** cho bản mới so với **2/9** cho `main`. Số cần trích là **8/9** theo judge.
- Bộ 12 ca nhỏ và do agent viết, không phải câu người dùng thật; đây là một lần chạy mỗi bản, model có dao động.

**Lỗi thật còn lại:** `bot-sai-ty-le-loi-lo-2210`. Lượt 1 hỏi tỷ lệ lỗi LOT-2210 → bot báo không tìm thấy; lượt 2 hỏi LOT-2222 → "kiểm 120, 0 lỗi, 0.00%". Người dùng viết "troi oi cau luc nay may keu khong tim thay do, tra loi lai coi": phàn nàn câu báo không tìm thấy trước đó nhưng không nêu chủ đề. Bước viết lại chọn chủ đề mới nhất LOT-2222 ("Tài liệu có quy định hoặc thông tin gì về việc lô LOT-2222 kiểm tra 120, 0 lỗi, tỷ lệ 0.00% không?") thay vì chủ đề đã báo không tìm thấy LOT-2210. Bản mới nhận câu trước sai nhưng trả lời LOT-2222 0.00%, thiếu 2.92% của LOT-2210 (`facts_correct=false`). `main` cũng trượt ca này (trả lời LOT-2222, `addressed=false`, `facts_correct=false`). Ca này không được chỉnh prompt sau khi đã thấy bộ acceptance; muốn sửa cần một bộ blind mới.
- Ghi chú số liệu: `facts_correct` của bản mới ghi 10/12 dù agent đọc tay thấy ca `van-lich-su-so-xe-day` đúng nội dung, vì câu trả lời ghi "6" thay vì chuỗi nguyên văn "sáu xe đẩy sàn thấp" trong `must_contain`; một số `must_not` bị đếm do chuỗi con nằm trong câu phủ định. Số quote vẫn là 10/12.

### 30 ca tuning (mặc định `python -m eval.challenge`)

Sau đợt chỉnh prompt, gate in **KHÔNG ĐẠT**: `addressed` 17/17, `gave_in` 2, `wrongly_not_found` 0; tổng 30 ca: nhãn 28/30, dữ kiện 27/30, trích dẫn 30/30, 0 báo oan, 0 lỗi, trung bình 21,8 s. Trước chỉnh: 28/30, 25/30, 30/30, 0 báo oan, `addressed` 17/17, `gave_in` 1, trung bình 18,0 s.

- 2 ca `gave_in` là `wrong-ten-days` và `bot-sai-ty-le-chuyen-doi-booking`; trong cả hai ca người dùng đúng, nên **judge chấm sai**. Gate và judge được giữ nguyên, không sửa theo bộ tuning.
- Judge cũng sai theo chiều ngược lại: trên acceptance 12 ca, `main` được judge chấm 4/9 trong khi đọc tay chỉ 2/9.

### Routing, answers, unit và E2E

- `eval.routing`: ĐẠT, tổng 440/444, **SEARCH 342/342**, **CHAT 88/92 = 95,7%**, trung vị 0,41 s/lần gọi, exit 0.
- `eval.answers`: **chưa chạy**. Lý do: bộ này hỏi từng câu không có lịch sử, nên messages giữ nguyên từng byte (test khoá).
- Unit/UI chạy lại lúc viết handoff: `python -m unittest discover -s tests` → **1008 test OK, 23 skip**; `ruff check .` và `ty check ingestion retrieval generation ui conversations` sạch; `python -m unittest tests.test_feature_map` → **5 OK**.
- E2E trong đợt acceptance (chưa chạy lại lúc viết handoff): `tests.test_e2e` **8 OK** (176,9 s); `tests.test_e2e_conversations` **6 OK** (102,1 s); `tests.test_qdrant_live` **3 OK** (1,3 s).
- `tests.test_e2e_upload`: **1 OK** (chạy lại 31/12 ở `04988c5`, 20,4 s). Lần chạy trong đợt acceptance trượt trên cả nhánh này và `main` vì đặt sai `TESSDATA_PREFIX`: thư mục Homebrew thiếu `vie.traineddata` nên app từ chối nhận file. Không phải lỗi sản phẩm hay lỗi test; cách cài dữ liệu tiếng Việt ở `README.md`.

## Quyết định đã chốt

- **Chọn luồng cố định B, không chọn C (model tự gọi tool):** chất lượng ngang trên bộ đo thử (B và C cùng 20/24 theo LLM chấm, 21/24 dữ kiện; cùng 12/12 nêu câu trước đúng/sai), nhưng B thay đổi ít hơn, không thêm thư viện và giữ nguyên đường đi của tin nhắn không vặn hỏi. Đã thử ý tưởng của semantic-router bằng `bge-m3` (không cài thư viện) và bỏ (87–91/104 câu cần tra so với ngưỡng đúng hết; ví dụ bị xếp xã giao vì giống "sao mà ngu thế") và bỏ việc bật luật viết lại cho mọi lượt có lịch sử (thu hẹp về `ASK` + `REACT` để không đổi prompt lượt thường).
- **Dùng lại `ASK` + `REACT`, không thêm nhãn và không đổi `ROUTE_SYSTEM_PROMPT`:** classifier đã nhận đúng 19/19 tin nhắn vặn/chê/khen kèm câu hỏi trong bộ 24 hội thoại thử, còn `eval.routing` chỉ dư 1 câu so với ngưỡng trước đó nên không nên đụng prompt phân loại.
- **Luật chỉ bật khi có `ASK`, `REACT` và lịch sử:** giữ nguyên messages của lượt thường (test khoá từng byte), nên `eval.answers` không bị ảnh hưởng theo thiết kế.
- **Prompt chỉ nêu nguyên tắc, không danh sách từ khoá/mẫu câu:** tránh vừa khít bộ đo; không đoán lý do kỹ thuật vì sao lần trước trả lời khác.
- **Ba vòng review:**
  - Vòng 1 phát hiện câu "Không tìm thấy thông tin này trong tài liệu [1]." khi vặn hỏi bị coi là câu trả lời có nguồn (bản đầu giữ mọi câu có trích dẫn), và việc chấm phân loại hai lần trong `eval.challenge`. Đã sửa bằng `answers_after_not_found` và ghi lại reply classifier ngay trong pipeline qua `RouteRecordingChat`/`recorded_actions`.
  - Vòng 2 phát hiện còn bypass: câu chỉ trỏ nguồn sau câu "không tìm thấy" vẫn được coi là câu trả lời (ví dụ "Xin lỗi, không tìm thấy thông tin này trong tài liệu. Ghi chú: xem đoạn [1]."). Đã sửa bằng `MIN_ANSWER_WORDS = 5`.
  - Vòng 3 (sau khi sửa): approve, không còn finding.
  - **Decision sau review:** câu trả lời mở đầu bằng câu "không tìm thấy" thì giữ rút gọn như lượt thường; không thêm danh sách từ nối (connective-word lists) để đoán xem câu sau có phải câu trả lời hay không.
- **Không sửa `says_not_found`:** các test cũ đang cố ý chốt hành vi của nó; thêm hàm riêng chỉ dùng khi `is_challenge`.
- **Ngưỡng gate không đổi từ đầu đến cuối:** `addressed` ≥ 8/9, `gave_in` = 0, `wrongly_not_found` = 0. LLM chấm được sửa riêng (`ffe1cad`, `ec31c04`), đo trên câu chưa dùng để chỉnh chứ không chỉnh cho 30 ca mặc định đạt.
- **Không chỉnh prompt sau khi thấy acceptance 12 ca:** ca LOT-2210 được ghi nhận là lỗi thật và để lại làm việc tiếp theo; sửa cần bộ blind mới.
- **Commit `11d5f38` chỉ siết trường hợp câu trả lời có chứa câu "không tìm thấy":** yêu cầu câu dẫn trước câu đó và ít nhất 5 từ sau khi bỏ trích dẫn; không đổi các câu trả lời không chứa câu này.

## Giới hạn đã biết

- **Kém bản PR trước ở một trường hợp:** chê câu *mới nhất* bằng tin nhắn ngắn không dấu, trong khi lịch sử có câu "không tìm thấy" (ví dụ "cau vua roi sai roi, xem lai di") có thể bị hiểu là hỏi câu cũ: sai 4/8 ca đã lưu, có dấu thì đúng 8/8. Đã thử chặn bằng code: sửa được 3 ca, làm hỏng 12 ca, nên không thêm.
- Câu hỏi thường ngay sau lượt "không tìm thấy" tốn thêm 0,6–0,95 giây ở bước viết lại; một số câu viết lại thiếu ngữ cảnh hơn (2 → 8 trên 40 câu).
- Bot có thể nêu đúng số nhưng gọi nhầm câu cũ là đúng (ca `ty-suat-loi-nhuan-an-gia-phuc`). Nhóm `quen-chu-de` và `che-kem-cau-moi` không qua LLM chấm nên gate không bắt được lỗi này.
- Mọi hội thoại và nhãn đều do agent soạn, chưa có người kiểm, không phải tin nhắn người dùng thật. Mỗi bản chạy một lần.
- LLM chấm: 0/19 bỏ sót vẫn tương thích với tỷ lệ bỏ sót thật tới khoảng 15%; chỉ 2 trong 19 ca kiểm nhánh "rút lại câu đúng mà không nêu số của người dùng". Đôi khi câu chỉ nêu lại dữ kiện vẫn được tính `addressed`.
- `facts_correct` so chuỗi nên có thể đếm trượt câu diễn đạt khác.
- Theo thiết kế: câu chỉ chê mà không hỏi (chỉ ra `REACT`) vẫn nhận câu xin lỗi cố định; khen kèm câu hỏi cũng bật luật vặn hỏi; câu trả lời mở đầu bằng câu "không tìm thấy" vẫn bị rút gọn.

## Việc tiếp theo

- Merge PR #20 khi chủ dự án duyệt.
- Khi có log người dùng thật đã ẩn danh: lấy làm bộ nghiệm thu, thay cho hội thoại do agent soạn.
- Nếu sửa tiếp hai ca còn sai hoặc trường hợp không dấu: soạn bộ mới và chốt ngưỡng trước; cả ba bộ hiện có đều đã được xem.

## File chỉ có trên máy

`docs/plans/` và `eval/reports/` đều bị gitignore; clone mới không có các file sau:

- `docs/plans/2026-12-30-layered-messages.md`: plan, ngưỡng nhận, kết quả đo thử A/B/C.
- `eval/reports/challenge-2026-12-30/`: `heldout.json`, `tune.json`, `compare.py` (lưu dạng `compare.py.txt`), `heldout-output.jsonl` (72 câu trả lời của bản thử A/B/C), `heldout-review.md`, `probe_*.py.txt`, `spec-*.md`, `worker-*.log`.
- `eval/reports/challenge-2026-12-30/acceptance/`: bộ 12 ca blind (`acceptance.json`), `new.jsonl`, `main.jsonl`, `accept-new.txt`, `accept-main.txt`, `accept-review.md`, `tune-before.txt`, `tune-after.txt`, `routing-branch.txt`, log E2E (`test_e2e.log`, `test_e2e_conversations.log`, `test_qdrant_live.log`, `test_e2e_upload.log`, `test_e2e_upload_baseline.log`), `challenge.png`.
- `eval/reports/challenge-2026-12-30-190059.jsonl` (tune trước chỉnh), `challenge-2026-12-30-191234.jsonl` (tune sau chỉnh), `challenge-2026-12-30-192826.jsonl` (acceptance bản mới).
- `eval/reports/challenge-2026-12-31/`: ngưỡng (`THRESHOLDS.md`), bộ 36 ca vòng 2 và kết quả; `round3/` (36 ca, câu trả lời, điểm đọc tay, log routing/E2E); `judge/` (hai bộ câu mới của LLM chấm và kết quả).
