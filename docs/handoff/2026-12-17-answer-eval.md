# Handoff: Eval chất lượng trả lời (17/12/2026)

Lệnh `python -m eval.answers` chạy cả pipeline thật (search → LLM) trên câu hỏi vàng, câu mẫu và câu ngoài tài liệu. Mỗi câu được chấm bằng so khớp chuỗi, không dùng LLM chấm điểm. Kết quả in ra thành bảng theo nhóm, kèm bảng chéo tách lỗi do tìm kiếm với lỗi do model.

## Trạng thái

- `Answer.chunks` (mọi chunk đã tìm, kể cả chunk không được trích): xong.
- Số đo từng câu `eval/answer_metrics.py` và bảng tổng hợp `eval/answer_summary.py`: xong.
- CLI `eval/answers.py` (`--limit`, `--questions`): xong.
- `eval/out_of_scope_questions.json` (10 câu ngoài tài liệu): xong.
- Chạy thật đủ 231 câu và đọc tay 20 câu "tìm ra mà thiếu": xong.
- Chưa làm (ngoài phạm vi):
  - LLM-as-judge.
  - Lệnh đọc 👎 từ `logs/qa.jsonl` (`eval.review_log`): chỉ làm khi log đã có đủ câu.

## Git

- Nhánh `feat/answer-eval`, tách từ `main` tại `750a22e`.
- Một commit `feat(eval): measure answer quality with the real pipeline`. Chưa push, chưa merge (người dùng chọn: commit mỗi plan vào nhánh riêng, không push).

## Cách chạy

```bash
source .venv/bin/activate          # cần Ollama đang chạy và kho đã nạp
python -m eval.answers --limit 20                          # chạy thử nhanh
python -m eval.answers                                     # đủ 231 câu, ~20 phút
python -m eval.answers --questions eval/sample_questions.json
python -m unittest tests.test_answer_metrics tests.test_answer_summary tests.test_answers
```

Kết quả từng câu: `eval/reports/answers-<YYYY-MM-DD-HHMMSS>.jsonl` (gitignore). Bảng tổng hợp chỉ in ra terminal.

## Kiến trúc và file chính

Luồng: `answers.main` → `run` (đọc câu hỏi, `--limit`) → `answer_all` → từng câu `answer_one` (`answer_question` rồi `measure`, hoặc `failed_row`) → `append_record` vào JSONL → `summary_lines`.

| File | Việc |
|---|---|
| `generation/answer.py` | `Answer.chunks`: tuple các chunk `search` trả về, theo thứ tự |
| `eval/answer_metrics.py` | `measure`, `failed_row`, `evidence_share`, `OUT_OF_SCOPE` |
| `eval/answer_summary.py` | `group_table` (theo `requires`/`kind`), `cross_table` (tìm ra × đủ bằng chứng), `summary_lines` |
| `eval/answers.py` | CLI |
| `eval/out_of_scope_questions.json` | 10 câu viết tay, `kind: out_of_scope`, `evidence` rỗng |
| `eval/question.py` | Thêm hằng số dùng chung `DATA_DIRECTORY`, `GOLDEN_QUESTIONS`, `SAMPLE_QUESTIONS` (chuyển từ `eval/run.py`) |

**Hợp đồng số đo từng câu** (mọi so khớp đều bỏ qua hoa/thường, dùng `eval/text_match.py`):

| Trường | Ý nghĩa |
|---|---|
| `retrieved` | Top-5 chunk chứa đủ mọi chuỗi bằng chứng |
| `answer_evidence` | Tỉ lệ chuỗi bằng chứng có trong câu trả lời |
| `answer_correct` | Cột "đủ bằng chứng": câu trả lời có đủ mọi chuỗi. Với câu `out_of_scope`: câu trả lời là "không tìm thấy" |
| `cited_right_source` | Có trích ít nhất một chunk của `data/<source>` |
| `cited` | Có `[n]` hợp lệ; `None` khi câu trả lời là "không tìm thấy" |
| `not_found`, `seconds`, `error` | Như tên |

- Số đo không áp dụng là `None` và không được tính vào mẫu số của tỉ lệ.
- Lỗi có `hint` (Ollama tắt, thiếu model, kho rỗng) dừng cả lần chạy, mã thoát 1.
- Lỗi khác (timeout, Ollama 500) chỉ làm hỏng câu đó; câu lỗi được đếm ở cột "lỗi", và cuối báo cáo in cảnh báo.

## Kết quả test / đo

- `python -m unittest discover -s tests`: 280 test OK, 4 skip (E2E).
- Chạy thật ngày 17/12/2026:
  - Cấu hình: `qwen3.5:9b-mlx`, `bge-m3`, top_k 5, kho 208 chunk (44 file), `temperature: 0`.
  - Thời gian: 1178,9 s cho 231 câu (5,1 s/câu), 0 câu lỗi.

| Nhóm | câu | tìm ra | đủ bằng chứng | bằng chứng TB | đúng file | có [n] | không tìm thấy |
|---|---|---|---|---|---|---|---|
| trong tài liệu | 221 | 181/221 | 112/221 | 0.63 | 192/221 | 193/196 | 25/221 |
| text | 197 | 174/197 | 109/197 | 0.68 | 175/197 | 176/179 | 18/197 |
| ocr | 23 | 7/23 | 3/23 | 0.31 | 17/23 | 17/17 | 6/23 |
| table_row | 124 | 115/124 | 90/124 | 0.89 | 117/124 | 117/117 | 7/124 |
| summary | 37 | 32/37 | 18/37 | 0.67 | 35/37 | 36/37 | 0/37 |
| note | 40 | 25/40 | 1/40 | 0.03 | 30/40 | 30/31 | 9/40 |
| out_of_scope | 10 | — | 10/10 | — | — | — | 10/10 |

Bảng chéo:

| | đủ bằng chứng | thiếu |
|---|---|---|
| tìm ra | 112 | 69 |
| không tìm ra | 0 | 40 |

Những gì đọc được từ số đo:

- `tìm ra` 181/221 khớp số hybrid evidence@5 đo trước đây (`2026-12-11-retrieval.md`).
- Câu ngoài tài liệu: 10/10 ra "không tìm thấy", không bịa.
- Câu OCR yếu nhất (7/23 tìm ra); lỗi nằm ở retrieval/parse, không phải ở model.

**Đọc tay 20 câu "tìm ra mà thiếu"** (chọn ngẫu nhiên, seed 1):

- **Khoảng 13/20 trả lời đúng nhưng bị chấm thiếu.** Lý do: model không lặp lại nhãn cột hay trường ("Ngày hiệu lực", "Mốc", "Giờ"), diễn đạt lại câu tóm tắt, hoặc chỉ lệch dấu chấm cuối câu ("tuần 51 [1]." so với bằng chứng "tuần 51.").
- **Khoảng 7/20 sai thật hoặc thiếu ý:**
  - 4 câu trả lời "không tìm thấy" dù đoạn chứa đáp án đã nằm trong top-5: note, phụ lục, một hàng bảng XLSX.
  - 3 câu loại "có lưu ý gì" mà model liệt kê lưu ý khác. Loại câu này mơ hồ: tài liệu có nhiều lưu ý, bằng chứng chỉ là một câu.

Hệ quả: "đủ bằng chứng" thấp hơn độ đúng thật nhiều. Dùng nó để **so sánh giữa các lần chạy** (đổi prompt, model, chunk), không phải làm độ chính xác tuyệt đối. Cột `note` gần như vô nghĩa (1/40).

## Quyết định đã chốt

- **Chấm bằng so khớp chuỗi, không dùng LLM chấm.** Tất định, rẻ, chạy lại so sánh được. Giá phải trả là cột "đủ bằng chứng" bị chấm thấp hơn thật, như đã đo ở trên.
- **Thêm `Answer.chunks` thay vì gọi `search` riêng.** Tránh embed hai lần và đảm bảo đúng các chunk model đã thấy. Cũng là thứ U8 (bảng debug) cần sau này.
- **Bỏ qua hoa/thường cho cả `retrieved` lẫn câu trả lời.** Review chỉ ra nếu chỉ câu trả lời bỏ qua hoa/thường thì bảng chéo có ô vô lý ("không tìm ra" mà "đủ bằng chứng"). Số `tìm ra` vẫn ra 181, khớp số cũ.
- **Đổi tên cột "đúng" thành "đủ bằng chứng"** (theo review): con số đo việc lặp lại bằng chứng, không đo độ đúng.
- **`cited = None` khi "không tìm thấy"** (theo review): nếu không, một lần chạy toàn "không tìm thấy" sẽ hiện "có [n]" 100%.
- **Chỉ dừng cả lần chạy khi lỗi có `hint`** (theo review): một lỗi Ollama 500 thoáng qua không làm hỏng 20 phút chạy.
- **Tên file báo cáo có giây** (theo review): hai lần chạy trong cùng một phút không ghi chung một file.
- **Hằng số đường dẫn câu hỏi chuyển sang `eval/question.py`.** Import `eval.run` sẽ kéo cả bộ parser (Docling), và `DATA_DIRECTORY` đang bị khai báo hai lần.
- **Dùng lại `append_record` (`generation/qa_log.py`) để ghi JSONL** và `table_header`/`table_row` (`eval/summary.py`) để vẽ bảng.

## Giới hạn đã biết

- Bằng chứng viết cho chunk (có nhãn cột/trường), không phải cho câu trả lời, nên câu đúng mà diễn đạt khác vẫn bị chấm thiếu. Cách sửa sau này:
  - thêm trường tuỳ chọn `answer_evidence` cho mỗi câu, chỉ chứa giá trị cần có; hoặc
  - dùng LLM-as-judge.
- Bộ golden được sinh theo mẫu, câu hỏi luôn chứa tên tài liệu, nên dễ hơn câu hỏi thật.
- Khi chạy bị dừng vì lỗi có `hint`, không in bảng cho các câu đã xong (JSONL vẫn có đủ).
- Các hàm `answer_one`, `answer_all`, `load_all` nằm trong file CLI `eval/answers.py`, giống cách `eval/run.py` đang làm. Review ghi nhận, chưa tách.

## Việc tiếp theo

1. Sửa 4 câu "không tìm thấy" dù đã tìm ra (prompt quá chặt?): cùng lúc thử đổi prompt và đo lại bằng `python -m eval.answers`.
2. Thêm `answer_evidence` cho câu `table_row` (bỏ nhãn cột) để cột "đủ bằng chứng" sát độ đúng thật hơn.
3. Khi `logs/qa.jsonl` đủ câu: làm `eval.review_log` để đưa câu bị 👎 vào bộ eval.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-17-answer-eval.md`: plan (gitignore).
- `eval/reports/answers-2026-12-17-161009.jsonl`: kết quả lần chạy đủ ở trên (gitignore).
- `data/`, `.lancedb/`: cần để chạy thật.
