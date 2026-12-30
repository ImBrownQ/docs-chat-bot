# Handoff: Model chat `gemma4:12b-mlx` và cách đưa tài liệu mới (30/12/2026)

Đổi model trả lời mặc định từ `qwen3.5:9b-mlx` sang `gemma4:12b-mlx`, đưa các đoạn tìm được cho model dưới dạng kết quả tool dựng sẵn, bỏ các đoạn yếu sau re-rank và chỉnh bộ phân loại câu chào của `main` (PR #13) cho gemma.

## Trạng thái

- Đổi model và flow mới: xong, điểm eval cao hơn mốc qwen ở mọi nhóm, trừ các nhóm mốc đã tối đa hoặc nội dung không có trong kho (chỉ bằng).
- Đã rebase lên `main` sau khi PR #13 merge. Câu chào chỉ còn một cách xử lý: `generation/routing.py` của PR #13; cơ chế dấu `[0]` từng làm ở nhánh này đã gỡ hẳn.
- Flow model tự gọi tool: đã thử, trượt ngưỡng, không merge; code ở nhánh `feat/gemma-tool-calling`.

## Git

- `feat/gemma-chat-model`: PR #15 vào `main`, chưa merge, đã rebase ngày 30/12/2026.
- `feat/gemma-tool-calling` (`4aa4aca`): thử nghiệm, đã push, **không merge**.

## Cách chạy

Ollama từ bản 0.31.0, `ollama pull gemma4:12b-mlx` (7,7 GB), còn lại như `README.md`. Không cần nạp lại kho.

```bash
python -m eval.answers --questions eval/golden_questions.json --questions eval/sample_questions.json --questions eval/out_of_scope_questions.json --questions eval/contract_questions.json
python -m eval.rescore eval/reports/answers-<thời điểm>.jsonl --judge <cùng các --questions như trên>
python -m eval.routing
RUN_E2E=1 RUN_QDRANT=1 python -m unittest tests.test_qdrant_live tests.test_start_screen_layout tests.test_e2e tests.test_e2e_upload tests.test_e2e_conversations
```

## Kiến trúc và file chính

Phân loại tin nhắn (một lượt gọi ngắn, khoảng 0,4 s) → câu xã giao thì đáp luôn, không tìm. Còn lại: có lịch sử thì viết lại câu hỏi → tìm 10 đoạn → re-rank, bỏ đoạn yếu, còn tối đa 5 → **một** lượt gọi model để trả lời.

| File | Việc |
|---|---|
| `ingestion/settings.py` | `CHAT_MODEL` mặc định `gemma4:12b-mlx` |
| `generation/prompt.py` | Tin nhắn: system → câu hỏi → lời gọi `search_documents` do code dựng → kết quả (các đoạn đánh số, luật trả lời, câu hỏi). Không khai báo tool nào cho model |
| `generation/evidence.py` | Xếp các phần của một bảng theo thứ tự đọc, rút gọn hàng gạch và ô tiêu đề gộp; chỉ đổi prompt, không đổi kho |
| `generation/routing.py` | Phân loại của PR #13; thêm cho gemma: câu chỉ khen/chê/đồng ý/bỏ cuộc là `REACT`, nhận lời đề nghị của chatbot và hỏi về kho tài liệu là `ASK` |
| `retrieval/rerank.py` | Chấm từng đoạn một; bỏ đoạn vừa kém xa đoạn tốt nhất vừa có điểm thấp |

Hợp đồng: số `[n]` theo thứ tự của `Answer.chunks` (các đoạn còn lại sau re-rank).

## Kết quả test / đo

Đo trên code đã rebase, cùng một kho (287 chunk), 248 câu. LLM chấm: `qwen3.8:27b-mlx`.

| Số đo | qwen + flow cũ (mốc) | gemma + flow cũ | gemma + flow mới, trước rebase | **Bản này** |
|---|---|---|---|---|
| Đủ bằng chứng (so chuỗi) | 183/237 | 188 | 217 | **214** |
| – loại hỏi giá trị chính xác | 145/160 | 140 | 150 | **150** |
| – `ledger` | 3/6 | 0 | 6 | **6** |
| – `appendix_code` | 1/7 | 0 | 1 | **1** |
| LLM chấm `note` | 27/40 | 31 | 34 | **31** |
| LLM chấm `summary` | 32/37 | 35 | 36 | **36** |
| Ngoài tài liệu | 10/11 | 11 | 11 | **11** |
| Câu chào trả lời hợp lý | 4/5 | 2 | 5 | **5** |
| Hỏi tiếp (12 ca hai lượt) | 12 | 12 | 12 | **12** |
| Lỗi | 0 | 0 | 0 | **0** |

Bộ phân loại câu chào (`eval.routing`, 444 câu, ngưỡng câu xã giao 93% đặt ở PR #13):

| | qwen (số của PR #13) | gemma, prompt cũ | **gemma, bản này** |
|---|---|---|---|
| Câu cần tra | 342/342 | 341/342 | **342/342** |
| Câu xã giao | 87/92 | 76/92, trượt | **87/92** |

- So với mốc: mất 1 câu đủ bằng chứng (`gs_pdf_10_phieu_giao_nhan_ban_copy-note`); LLM chấm được thêm 9 câu, mất 1 (`gs_xlsx_09_phan_bo_du_an-note`).
- **`note` giảm 34 xuống 31 sau rebase:** cả 3 câu đều vì trả lời ngắn hơn nên thiếu ý. Prompt trả lời chỉ khác ở chỗ bỏ câu dặn về câu chào. Không chỉnh thêm để tránh vừa khít bộ đo.
- **Tốc độ** (29 câu, đo liền nhau): trung vị 9,0 s so với 7,6 s của mốc, trung bình 9,8 so với 7,8; chênh từng cặp trung vị 2,4 s, chậm hơn ở 18/29 câu. Mốc là flow cũ, **chưa có** lượt phân loại mà `main` hiện tại cũng có.
- Câu chào nhanh hơn hẳn vì không tìm tài liệu: 1,5–5,1 s, trước rebase 5,7–31 s.
- 100 tin nhắn viết riêng để thử bộ phân loại, không dùng khi chỉnh prompt: 50/50 câu cần tra, 47/50 câu xã giao.
- 48 câu hỏi viết riêng (đo trước rebase): cả ba bản đều đúng 47/48. Bộ này dễ nên không cho thấy bản mới trả lời tốt hơn, và điểm re-rank của nó đã được dùng để chọn ngưỡng `GOOD_SCORE`.
- Câu chào xen trong hội thoại: 4/4, câu hỏi tiếp trong cùng hội thoại: 3/3.
- Prompt và ngưỡng được chọn trên một phần câu của chính các bộ đo này, nên mức tăng thực tế có thể thấp hơn. Số so chuỗi còn tăng vì luật "giữ nguyên câu chữ" khớp bộ chấm hơn.
- Eval 248 câu chạy trước lần sửa cuối của prompt phân loại; đã kiểm lại cả 248 câu vẫn được phân loại là cần tra, nên đường trả lời không đổi.
- Unit/UI: 956 test (22 cần dịch vụ thật nên chạy riêng), `ruff`, `ty` xanh. E2E + Qdrant thật: 21/21 xanh.

## Quyết định đã chốt

- **Dựng sẵn lời gọi tool thay vì để model tự gọi:** gemma đọc đoạn dạng kết quả tool tốt hơn hẳn (7 câu từng từ chối nhầm: 0/7 lên 7/7) mà chỉ cần một lượt sinh. Flow model tự gọi tool cần hai lượt, chậm hơn khoảng 4 giây, `note` 24/40.
- **Câu chào dùng cách của PR #13:** đã merge, xử lý được khen/chê và có bộ đo riêng. Đánh đổi là mỗi tin nhắn thêm một lượt gọi ngắn.
- **Bỏ đoạn yếu:** đọc prompt chiếm phần lớn thời gian. Ngưỡng hiện tại giữ bằng chứng ở 216/216 câu eval và 47/47 câu viết riêng tìm được, bớt khoảng một phần ba chữ. Ngưỡng cũ (kém đoạn đầu quá 6 điểm là bỏ) làm mất 1 câu viết riêng nên đã thay.
- **Chấm từng đoạn một:** 10 đoạn mất 0,75 s thay vì 1,15 s, vì cả lô bị kéo dài theo đoạn dài nhất.
- Không đổi file câu hỏi eval và code chấm điểm.

## Giới hạn đã biết

- 10 câu giá trị chính xác còn trượt đều do không tìm được bằng chứng: mã phụ lục nằm trong ảnh của file Office, bản scan xoay, biểu đồ. `appendix_code` vì vậy chỉ bằng mốc (1/7).
- Phân loại câu xã giao chỉ cao hơn ngưỡng 1 câu và gemma dao động nhẹ giữa các lần chạy, nên đo lại có thể xuống sát hoặc dưới ngưỡng. Các câu sai đều là câu xã giao bị đem đi tìm.
- Ngưỡng re-rank khớp thang điểm của `RERANK_MODEL` mặc định; đổi model phải đo lại.
- Bỏ đoạn yếu cũng làm ít đi tài liệu gợi ý khi không tìm thấy và bảng nguồn cho biểu đồ.
- Nút Tóm tắt tài liệu cũng dùng gemma nhưng eval không đo.

## Việc tiếp theo

- `note`: thử bỏ yêu cầu "ngắn gọn" trong prompt trả lời, đo lại đủ bộ.
- Đọc chữ trong ảnh của file Office khi nạp tài liệu, để cứu nhóm `appendix_code`.

## File chỉ có trên máy

- `docs/plans/2026-12-29-gemma-tool-calling.md`, `docs/plans/2026-12-30-gemma-evidence-format.md`: plan và ngưỡng.
- `eval/reports/`: `answers-2026-12-29-171439` (mốc), `answers-2026-12-29-175316` (gemma + flow cũ), `answers-2026-12-30-024231` (flow mới trước rebase), `answers-2026-12-30-104132` (bản này) và bản `-rescored`; `latency-2026-12-30/`, `follow-up-2026-12-30/`, `unseen-2026-12-30/` (48 câu viết riêng).
- `docs/plans/2026-12-29-follow-up-probe.py`: script 12 ca hỏi tiếp + 5 câu chào.
- `docs/plans/2026-12-30-small-talk-in-conversation-probe.py`: script câu chào và câu hỏi tiếp trong cùng một hội thoại.
