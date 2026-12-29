# Handoff: Đổi model chat sang `gemma4:12b-mlx`, thử gọi tool (29/12/2026)

Đổi model trả lời mặc định từ `qwen3.5:9b-mlx` sang `gemma4:12b-mlx`, giữ nguyên flow. Đã thử thêm flow để model tự phân loại và gọi tool tìm tài liệu; không qua ngưỡng nên không merge.

## Trạng thái

- Đổi model: xong, đạt đủ 6 ngưỡng.
- Flow gọi tool: xong phần thử, trượt ngưỡng `note`, code chỉ nằm ở nhánh `feat/gemma-tool-calling`.

## Git

- `feat/gemma-chat-model`, tách từ `main` (`e3ac52b`): đổi model + tài liệu, mở PR vào `main`.
- `feat/gemma-tool-calling` (`4aa4aca`), tách từ cùng chỗ: code gọi tool, đã push, **không merge**.
- PR #13 (`feat/question-routing`) đang mở, phân loại câu chào bằng một lượt gọi model riêng; không đụng tới ở đây.

## Cách chạy

Ollama từ bản 0.31.0, `ollama pull gemma4:12b-mlx` (7,7 GB), còn lại như `README.md`. Quay về model cũ: `CHAT_MODEL=qwen3.5:9b-mlx`.

Đo lại (kho đã nạp, thêm bộ hợp đồng):

```bash
python -m eval.answers --questions eval/golden_questions.json --questions eval/sample_questions.json --questions eval/out_of_scope_questions.json --questions eval/contract_questions.json
python -m eval.rescore eval/reports/answers-<thời điểm>.jsonl --judge <cùng các --questions như trên>
```

## Kiến trúc và file chính

| File | Việc |
|---|---|
| `ingestion/settings.py` | `CHAT_MODEL` mặc định `gemma4:12b-mlx`, đổi được bằng biến môi trường |

Flow hỏi đáp không đổi: có lịch sử thì viết lại câu hỏi → tìm → trả lời. Tóm tắt tài liệu cũng dùng model mới.

Trên nhánh `feat/gemma-tool-calling`: một prompt có khai báo tool `search_documents`; câu chào được trả lời luôn (1 lượt sinh), câu cần tài liệu thì model tự viết câu tìm, đọc kết quả rồi trả lời (2 lượt sinh), không còn bước viết lại riêng. File chính: `generation/document_search.py`, `generation/answer.py`, `generation/prompt.py`.

## Kết quả test / đo

Cùng một kho (287 chunk), 248 câu: 237 trong tài liệu, 11 ngoài tài liệu. LLM chấm: `qwen3.8:27b-mlx`. Tốc độ: 30 câu cố định, chạy lần lượt trên cùng máy, bỏ câu đầu (nạp model).

| Số đo | A: qwen + flow cũ (mốc) | **B: gemma + flow cũ** | C0: gemma + tool | C1: + sửa câu tìm | C2: + luật giữ câu chữ |
|---|---|---|---|---|---|
| Đủ bằng chứng (so chuỗi) | 183 | **188** | 182 | 180 | 202 |
| – trong đó `note` + `summary` (77) | 38 | **48** | 36 | 34 | 54 |
| – trong đó các loại hỏi giá trị chính xác (160) | 145 | **140** | 146 | 146 | 148 |
| LLM chấm `note` (40) | 27 | **31** | 29 | 26 | 24 |
| LLM chấm `summary` (37) | 32 | **35** | 34 | 34 | 34 |
| Ngoài tài liệu (11) | 10 | **11** | 11 | 11 | 11 |
| Lỗi | 0 | **0** | 0 | 0 | 0 |
| Hỏi tiếp (12 ca hai lượt) | 12 | **12** | 12 | 12 | 12 |
| Câu chào trả lời hợp lý (5) | 4 | **2** | 5 | 5 | 5 |
| Trung vị / trung bình giây | 7,7 / 7,8 | **7,8 / 10,0** | chưa đo | 11,8 / 13,1 | 11,4 / 12,6 |

Ngưỡng (chốt trước khi có số của gemma): mọi dòng từ "đủ bằng chứng" đến "hỏi tiếp" không kém mốc, và câu trong tài liệu nào cũng phải được tìm. B đạt đủ; C0 trượt so chuỗi, C1 trượt so chuỗi và `note`, C2 trượt `note`. Câu chào không nằm trong ngưỡng.

- **202 của C2 không phải chất lượng tăng:** luật giữ câu chữ làm câu trả lời khớp bộ so chuỗi hơn, nhưng LLM chấm `note` giảm vì trả lời thiếu ý thật (đã đọc 6 câu mất). Tính so chuỗi cho loại câu khác và LLM chấm cho `note`/`summary` (cách gộp nghĩ ra sau khi có số) thì các ô gần ngang nhau: A 204, B 206, C0 209, C1 206, C2 206.
- **B đạt ngưỡng tổng nhưng lợi hại tuỳ loại câu:** tốt hơn ở `note`/`summary` (so chuỗi 48 so với 38, LLM chấm 66 so với 59), kém hơn ở câu hỏi giá trị chính xác (140 so với 145: mất 6 câu, được 1; 2 câu mất là do mốc ăn điểm may ở `gs_pdf_05`).
- **B từ chối nhầm nhiều hơn ở câu hỏi giá trị chính xác:** 12 câu "không tìm thấy" so với 5 của mốc (`ledger` 6 so với 1, `appendix_code` 3 so với 1, `table_row` 3 so với 3). `note` thì ngược lại: 0 so với 4.
- Ngưỡng trong plan viết cho flow gọi tool so với mốc, dùng lại nguyên cho B. Điều kiện "câu nào cũng được tìm" với flow cũ luôn đúng.
- Mức chênh vài câu nằm trong dao động từng đo ở các phase trước, nên không kết luận được model nào hơn hẳn.
- Mỗi cấu hình chạy một lần. Eval không có câu tóm tắt cả tài liệu (nút Tóm tắt), nên chất lượng phần đó với gemma chưa đo.

Test trên nhánh `feat/gemma-chat-model`: 834 test unit/UI, `ruff`, `ty` xanh. E2E + Qdrant thật với gemma: 21 test xanh (`RUN_E2E=1 RUN_QDRANT=1`, `test_e2e`, `test_e2e_upload`, `test_e2e_conversations`, `test_start_screen_layout`, `test_qdrant_live`).

## Quyết định đã chốt

- Chọn B: đạt mọi ngưỡng tổng đặt trước, chỉ đổi cấu hình. Đánh đổi: kém hơn ở câu tra mã, chậm hơn một chút.
- Dừng flow gọi tool sau 2 vòng chỉnh, theo giới hạn đặt trước, để không chỉnh prompt cho vừa bộ test. Nó chậm hơn khoảng 4 giây mỗi câu tra tài liệu và LLM chấm `note` thấp hơn mốc. Điểm được: không mất câu `ledger` (4/6) và trả lời tốt câu chào.
- "Gọi model một lần" không làm được đúng nghĩa với tool calling: model phải đọc kết quả tìm rồi mới trả lời, nên câu tra tài liệu cần 2 lượt sinh. Flow cũ chỉ cần 1 lượt khi chưa có lịch sử.
- Bài học khi thử tool: gemma thường bỏ dấu ngoặc quanh tên tài liệu khi viết câu tìm. Nối tên vào cuối (`keep_quoted_phrases`) làm đổi thứ tự đoạn ở 32/35 câu và đổi tập đoạn ở 20/35 câu; nhánh thử nghiệm đặt lại ngoặc đúng chỗ. `main` vẫn nối vào cuối, chỉ ảnh hưởng câu hỏi tiếp có tên trong ngoặc.

## Giới hạn đã biết

- `ledger` 0/6 (mốc 3/6) và `appendix_code` 0/7 (mốc 1/7): tìm ra đoạn đúng ở cả 6 câu `ledger` nhưng gemma trả "không tìm thấy". Chỉ xảy ra với flow cũ; cùng model với flow gọi tool được 4/6 và 1/7.
- 3/5 câu chào (cảm ơn, "bạn là ai", chúc) bị trả "không tìm thấy" (qwen: 1/5).
- Chậm hơn mốc ở 24/29 câu đo tốc độ, chênh từng cặp trung vị 2,0 giây, dù trung vị chung gần bằng nhau. Câu chào bị từ chối có lúc mất 22–33 giây.

## Việc tiếp theo

- Câu chào: xem PR #13. Khi merge cần đo lại với gemma, vì PR đó đo trên qwen.
- Xem vì sao gemma từ chối câu `ledger` trong prompt flow cũ; prompt của flow gọi tool không bị, nên so hai prompt là chỗ bắt đầu.

## File chỉ có trên máy

- `docs/plans/2026-12-29-gemma-tool-calling.md`: plan, ngưỡng, các vòng chỉnh.
- `eval/reports/answers-2026-12-29-{171439,175316,182722,195129,205348}.jsonl` (lần lượt A, B, C0, C1, C2) và bản `-rescored`.
- `eval/reports/latency-2026-12-29/` (30 câu, bỏ câu đầu; `lat_C2` là C1, `lat_C3` là C2) và `eval/reports/follow-up-2026-12-29/` (kết quả hỏi tiếp, câu chào).
- `docs/plans/2026-12-29-follow-up-probe.py`: script 12 ca hỏi tiếp + 5 câu chào (dựa trên 3 hợp đồng mẫu và hóa đơn `gs_pdf_01`).
