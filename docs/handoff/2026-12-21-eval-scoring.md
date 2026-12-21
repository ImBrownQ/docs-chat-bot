# Handoff: Phase 3, sửa cách chấm eval và lệnh đo riêng tìm kiếm (21/12/2026)

Sửa cách chấm "đủ bằng chứng", nhận "không tìm thấy" không phân biệt hoa/thường, thêm `python -m eval.retrieval` và `python -m eval.rescore`. Plan: `docs/superpowers/plans/2026-12-21-phase3-eval-scoring.md` (gitignore).

## Trạng thái

Xong: code, đo, test (unit, `RUN_QDRANT`, E2E) và review (7 vòng, xem các mục Review).

| Bước | Việc | Trạng thái |
|---|---|---|
| 1 | `Question.answer_evidence` + `golden_builder`, sinh lại `golden_questions.json` | xong (kiểm bằng code: cùng id, cùng thứ tự, chỉ thêm trường mới) |
| 2 | `evidence_share` dùng `answer_evidence`, bỏ dấu chấm cuối | xong |
| 3 | `eval.rescore`, chấm lại mốc Phase 1 và Phase 2 | xong |
| 4 | Kiểm cách chấm mới bằng 20 câu đọc tay | xong |
| 5 | Thử LLM chấm `note`/`summary` (ngưỡng 18/20, nhãn tay trên chính hai nhóm này) | xong: `qwen3.8:27b-mlx` 20/20 (dùng), `qwen3.5:9b-mlx` 13/20 (bỏ) |
| 6 | `says_not_found` không phân biệt hoa/thường | xong |
| 7 | `eval.retrieval` + `--compare` | xong: 182/220, cùng danh sách câu trượt như Phase 2 |
| 8 | `eval.answers` đủ 231 câu, so mốc đã chấm lại | xong |
| 9 | (tuỳ kết quả) sửa prompt "không tìm thấy dù đã tìm ra" | xong, giữ (đúng thêm 10 câu) |
| 10 | Tài liệu, test đủ (unit + E2E + `RUN_QDRANT`), review | xong |

## Review lần 1 (code-review high) và plan sửa

| # | Lỗi | Plan sửa (test viết trước) |
|---|---|---|
| R1 | `says_not_found` tìm câu "không tìm thấy" ở **bất kỳ đâu**: câu trả lời đúng một phần ("Hạn nộp 15/12 [1]. Về người ký, không tìm thấy …") bị thay bằng câu "không tìm thấy", mất ý đúng | Chỉ coi là không tìm thấy khi **câu đầu tiên** của câu trả lời chứa câu đó (cho phép câu dẫn "Dựa trên tài liệu, …"). Test: câu trả lời đúng một phần giữ nguyên |
| R2 | Số trích dẫn `[2]` khớp nhầm giá trị "2" trong `answer_evidence` | Bỏ `[n]` khỏi câu trả lời trước khi chấm. Test: "Có 3 chuyến, 95.000 đồng [2]." với giá trị `2` là sai |
| R3 | Một lần LLM chấm lỗi làm hỏng cả `eval.rescore --judge`, không lưu gì | Ghi báo cáo chấm chuỗi trước; lỗi từng câu để `judge_correct = None` và ghi log; chỉ dừng khi lỗi có `hint` |
| R4 | `write_report` không tạo `eval/reports/` (clone mới chưa có) | `mkdir(parents=True, exist_ok=True)` |
| R5 | Giá trị đã có trong câu hỏi (vd "3" trong "Mốc 'Ngày 3'") luôn khớp vì model lặp lại câu hỏi | Bỏ khỏi `answer_evidence` giá trị nằm trong chính câu hỏi; sinh lại `golden_questions.json`, kiểm bằng code |

Lần `eval.answers` đang chạy bị dừng (R1 đổi production); chạy lại sau khi sửa.

## Review lần 2 (sau khi sửa R1–R5) và plan sửa

| # | Lỗi | Plan sửa |
|---|---|---|
| R6 | Quy tắc "câu đầu tiên" (R1) bỏ sót: câu dẫn riêng một dòng ("Theo tài liệu:\nKhông tìm thấy…"), chữ viết tắt "TP. HCM: không tìm thấy…" | Bỏ việc tách câu. Quy tắc mới: tìm câu "không tìm thấy" ở bất kỳ đâu; **không** coi là không tìm thấy nếu trước nó đã có trích dẫn `[n]` (câu trả lời đúng một phần) |
| R7 | Câu chưa kết thúc ("…trong tài liệu, nhưng theo đoạn [2] mức phạt là 5 triệu [2].") bị coi là không tìm thấy | Câu "không tìm thấy" phải kết thúc câu: sau nó là hết, dấu chấm hoặc xuống dòng |
| R8 | R5 bỏ hẳn giá trị trùng câu hỏi nên câu trả lời sai giá trị đó vẫn được tính đúng; nếu bỏ hết sẽ quay về chấm theo `evidence` | Hoàn tác R5. Khi chấm, xoá khỏi câu trả lời các chuỗi trong ngoặc đơn của câu hỏi (tên tài liệu, khoá hàng như "Ngày 3") rồi mới tìm giá trị |

## Review lần 3 và plan sửa

Nguyên tắc chốt cho `says_not_found` (sau 3 vòng review, mỗi quy tắc đều có ca ngược): **khi không chắc thì giữ câu trả lời.** Câu "không tìm thấy" bị hiện như câu trả lời thường thì UI vẫn cảnh báo "không có trích dẫn"; xoá ý đúng của người dùng thì mất dữ liệu.

| # | Lỗi | Plan sửa |
|---|---|---|
| R9 | "Phần A là 5 triệu đồng. Phần B: không tìm thấy …" (không có `[n]`) bị thay bằng câu "không tìm thấy", mất phần A | Câu dẫn trước câu "không tìm thấy" không được có trích dẫn **và** không được có dấu kết thúc câu (`.`, `!`, `?` rồi khoảng trắng/xuống dòng). Hệ quả chấp nhận: "TP. HCM: không tìm thấy…" hiện như câu trả lời (kèm cảnh báo không trích dẫn); test R6 cho ca này đổi kỳ vọng, ghi ở "Giới hạn đã biết" |
| R10 | `eval.retrieval`: một câu lỗi làm mất cả lần chạy | Như `eval.answers`: lỗi không có `hint` thành dòng lỗi (`error`, `retrieved = None`), ghi từng dòng ngay khi đo (`append_record`) |
| R11 | `eval.rescore`: câu ngoài tài liệu mới nhận là "không tìm thấy" giữ `cited` cũ; câu trong tài liệu giữ nguyên văn cũ | Khi `not_found`: `cited = None`, `answer = NOT_FOUND` cho mọi loại câu, như `measure` |

## Review lần 4 và tiêu chí qua review

`says_not_found` là luật đoán trên văn bản tự do: vòng review nào cũng tự nghĩ ra được ca ngược mới. Từ vòng 4, **dữ liệu thật quyết định**:

**Tiêu chí qua review:** mỗi phát hiện hoặc được sửa (viết test fail trước), hoặc được đóng bằng bằng chứng trên câu trả lời thật. Một phase qua review khi một vòng review không còn phát hiện quan trọng nào ngoài các nhóm đã đóng. Không test nào bị sửa để đóng một phát hiện.

| # | Phát hiện | Cách đóng |
|---|---|---|
| R12 | "Giá là 5 triệu, còn hạn chót thì không tìm thấy …" (không `[n]`, không hết câu) bị coi là không tìm thấy | **Đóng bằng dữ liệu.** Kiểm 1078 câu trả lời thật (4 báo cáo đủ, 3 báo cáo dở trong scratchpad, `logs/qa.jsonl`): 177 câu chứa cụm "không tìm thấy", chỉ 6 câu cho kết quả khác luật cũ (`NOT_FOUND in text`). Cả 6 đều là "Dựa trên (các) tài liệu được cung cấp, không tìm thấy …": nhận đúng là không tìm thấy. Không câu thật nào có dạng trên. Plan đã chấp nhận rủi ro này: "câu trả lời có ý hữu ích kèm 'không tìm thấy' phần khác sẽ bị thay bằng câu chuẩn" |
| R13 | "Xin lỗi. Không tìm thấy …" và "1. Không tìm thấy …" bị coi là câu trả lời | **Đóng bằng dữ liệu** (không có trong 1078 câu thật). Hướng sai này an toàn: UI vẫn hiện chữ kèm cảnh báo "không có trích dẫn" |
| R14 | `answer_evidence` là danh sách giá trị phẳng: giá trị lặp (`['9', '9']`) chỉ cần xuất hiện một lần, đảo cột vẫn khớp | **Đóng bằng dữ liệu.** Đọc hết 30 câu (Phase 1) và 32 câu (Phase 2) lật từ sai sang đúng: tất cả đều đúng thật. 15 câu giá trị lặp: câu trả lời thật đều đúng. Không đếm số lần: model viết đúng "đều là 684000", "đều là Đạt" (một lần), đếm sẽ chấm sai các câu này |

## Review lần 5

| # | Phát hiện | Cách đóng |
|---|---|---|
| R15 | "Rất tiếc. Không tìm thấy …", "**Không tìm thấy … tài liệu**." bị coi là câu trả lời | Nhóm R13 (câu dẫn đã hết câu), đã đóng bằng dữ liệu |
| R16 | Prompt mới làm câu ngoài tài liệu bị trả lời bịa | **Đóng bằng số đo:** ngoài tài liệu 10/10 trước và sau; 3 câu sai nói như thật đã ghi ở Kết quả |
| R17 | "Không tìm thấy … . Tuy nhiên, đoạn [2] …" bị cắt mất phần sau | **Đóng bằng dữ liệu:** lấy nguyên văn model (prompt mới) cho 12 câu "không tìm thấy" + 10 câu ngoài tài liệu: 3 câu có `[n]` sau câu "không tìm thấy", cả 3 là ghi chú giải thích ("*Lưu ý: tài liệu [1] chỉ có tiêu đề…*"), không phải câu trả lời. Cắt bỏ là đúng (thiết kế từ Phase generation) |
| R18 | `without_echo` xoá không theo ranh giới từ: 'Tuần 1' ăn vào "Tuần 12" | **Sửa** (test fail trước): khớp nguyên từ `(?<!\w)…(?!\w)`. Chấm lại hai mốc: số không đổi |

## Review lần 6

| # | Phát hiện | Cách đóng |
|---|---|---|
| R19 | Câu "không tìm thấy" rồi câu trả lời có `[n]` phía sau bị cắt | Nhóm R17, đã đóng bằng dữ liệu |
| R20 | Câu dẫn đã hết câu ("Mã phụ lục là gì? Không tìm thấy …") | Nhóm R13, đã đóng bằng dữ liệu |
| R21 | Giá trị ngắn của câu bảng khớp nhầm số khác (trang, ngày) | Nhóm R14, đã đóng bằng dữ liệu (62 câu lật đều đúng thật) |
| R22 | `eval.rescore` không có `--questions`: báo cáo chạy bằng file câu hỏi riêng làm văng `KeyError` | **Sửa** (test fail trước): thêm `--questions` như `eval.answers`; thiếu câu thì in id thiếu và cách sửa, thoát mã 1 |

## Review lần 7: qua

Một phát hiện: "- Hạn nộp: 15/12\n- Người ký: không tìm thấy …" (câu trả lời một phần không có `[n]`) bị thay bằng câu "không tìm thấy". Thuộc nhóm R12 (đã đóng bằng dữ liệu). Không còn phát hiện quan trọng nào ngoài các nhóm đã đóng: **Phase 3 qua review.**

## Git

Nhánh `fix/eval-scoring` tách từ `main` (`59e8e93`). Người dùng cho phép (21/12/2026): mỗi phase qua test + review thì commit, push nhánh và merge vào `main`.

## Cách chạy

```bash
source .venv/bin/activate
python -m eval.retrieval [--compare eval/reports/retrieval-<…>.jsonl]   # chỉ tìm kiếm, ~1 phút
python -m eval.answers                                                  # đủ 231 câu, ~25 phút
python -m eval.rescore eval/reports/answers-<…>.jsonl --judge           # chấm lại + LLM chấm note/summary (~6 phút)
python -m unittest discover -s tests
RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v
export TESSDATA_PREFIX=$PWD/.venvs/tessdata
RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload -v
```

## Kiến trúc và file chính

| File | Việc |
|---|---|
| `eval/question.py` | `Question.answer_evidence` (mặc định `[]`, file cũ vẫn đọc được) |
| `eval/golden_builder.py` | Câu bảng: `answer_evidence = row[1:]`; câu mã: chính mã; `note`/`summary`: trống |
| `eval/answer_metrics.py` | `score_answer_text`: chấm theo `answer_evidence` (hoặc `evidence`), bỏ `[n]` và phần câu trả lời lặp lại từ câu hỏi (chuỗi trong ngoặc đơn) trước khi so; bỏ dấu chấm cuối của bằng chứng; cột `judge_correct` |
| `eval/judge.py` | LLM chấm: `Verdict`, `judge_answer`, `JUDGE_MODEL` (mặc định `qwen3.8:27b-mlx`) |
| `eval/rescore.py` | CLI chấm lại báo cáo cũ (cùng luật với `answer_question` + `measure`), `--judge`; lỗi model chấm từng câu chỉ bỏ câu đó |
| `eval/retrieval.py` | CLI đo riêng tìm kiếm, ghi từng dòng ngay khi đo, `--compare` |
| `generation/answer.py` | `says_not_found`: câu "không tìm thấy" không phân biệt hoa/thường, sau câu dẫn; không tính nếu câu dẫn có `[n]` hoặc đã hết câu, hoặc câu đó chưa kết thúc |
| `generation/prompt.py` | Có thông tin liên quan thì trả lời dù chưa chắc đủ; chỉ khi không đoạn nào liên quan mới ra câu "không tìm thấy" |

Hợp đồng cho phase sau: mốc so sánh là `eval/reports/answers-2026-12-21-115606-rescored.jsonl` (đã LLM chấm) và `eval/reports/retrieval-2026-12-21-110253.jsonl`. Phase 4–6 lặp bằng `eval.retrieval --compare`, cuối phase chạy `eval.answers` + `eval.rescore --judge`.

## Kết quả test / đo

Unit: 439 OK, 9 skip (3 `RUN_QDRANT` + 6 E2E). `RUN_QDRANT=1`: 3/3 OK. E2E: 6/6 OK (cần `TESSDATA_PREFIX`; thiếu biến này thì test tải lên fail, cả trên `main`).

**Chấm lại mốc cũ** (cùng câu trả lời, cách chấm mới; LLM chấm `qwen3.8:27b-mlx`):

| Báo cáo | Tìm ra | Đủ bằng chứng (cũ → mới) | `table_row` mới | LLM `note` | LLM `summary` | Ngoài tài liệu |
|---|---|---|---|---|---|---|
| Phase 1 `answers-2026-12-17-221347` | 181/221 | 112 → 151 | 116/124 | 15/40 | 28/37 | 10/10 |
| Phase 2 `answers-2026-12-18-134605` | 182/221 | 109 → 149 | 116/124 | 17/40 | 27/37 (chấm lại: 26/37) | 10/10 |

**Chạy mới đủ 231 câu:**

| Lần chạy | Tìm ra | Đủ bằng chứng | LLM `note` | LLM `summary` | Không tìm thấy | Ngoài tài liệu | giây/câu |
|---|---|---|---|---|---|---|---|
| Prompt cũ `answers-2026-12-21-111957` | 182/221 | 149 | 18/40 | 27/37 | 26 | 10/10 | 5,2 |
| Prompt mới `answers-2026-12-21-115606` | 182/221 | 160 | 22/40 (chấm lại: 23/40) | 28/37 | 12 | 10/10 | 6,2 |

- `eval.retrieval`: 182/220 (OCR 7/23), cùng 38 câu trượt như Phase 2. Khác 221 ở `eval.answers` chỉ do câu biểu đồ `fin-chart-top-channel` (không có bằng chứng, luôn tính "không tìm ra").
- Prompt mới: 12 câu sai → đúng, 2 câu đúng → sai (mức dao động model). Đọc tay 13 câu trước "không tìm thấy" nay trả lời: 6 đúng, phần lớn còn lại là giải thích trung thực ("cột để trống"), **3 câu sai nói như thật** (mã phụ lục `gs_pptx_09…-appendix` ra mã khác; `gs_xlsx_01…-note`, `gs_xlsx_03…-note` liệt kê lưu ý không liên quan). Câu `note` dài hơn: 6,5 → 9,6 s.
- Số này không chứng minh: độ đúng tuyệt đối (LLM chấm chỉ kiểm trên 20 nhãn tay); câu bảng đảo cột (xem Giới hạn).

## Quyết định đã chốt

- Cổng LLM chấm (bước 5) đo trên nhãn tay của chính câu `note`/`summary`, không phải 20 câu trộn (đa số `table_row`) như plan ghi: 18/20 trên mẫu trộn không chứng minh được gì cho hai nhóm này. Nhãn tay ghi **trước** khi chạy model chấm. Nếu `qwen3.5:9b-mlx` không qua cổng, thử `qwen3.8:27b-mlx` (đã có trên máy) trước khi kết luận giữ so khớp chuỗi.
- Câu thật dùng làm test `says_not_found`: `gs_docx_07_ta_trinh_mua_sam-note` trong `answers-2026-12-17-221347.jsonl`, model viết "Dựa trên tài liệu được cung cấp, không tìm thấy thông tin này trong tài liệu. …" nên bị tính là trả lời thường.
- LLM chấm chỉ chạy trong `eval.rescore --judge`, không gắn vào `eval.answers` (khác plan): một đường chấm, lỗi model chấm không làm hỏng lần chạy 20 phút.
- Không dùng model 9B để chấm: 13/20, kém so khớp chuỗi (15/20). Không chỉnh prompt chấm theo 20 nhãn tay (tránh học tủ).
- Giữ prompt mới: đúng thêm 10 câu, câu ngoài tài liệu vẫn 10/10; đổi lại có 3 câu sai nói như thật (trước là "không tìm thấy").
- Số thập phân trong bảng: chỉ 3 giá trị (`gs_xlsx_08_pipeline_kinh_doanh`, xác suất 0.6 / 0.25 / 0.8); model ở báo cáo Phase 2 viết đúng "0.6", "0.25", "0.8" nên không cần đổi so khớp.

## Giới hạn đã biết

- `says_not_found`: câu dẫn có dấu kết thúc câu ("TP. HCM: không tìm thấy …", "Xin lỗi. Không tìm thấy …", "1. Không tìm thấy …") thì coi là câu trả lời (UI kèm cảnh báo không trích dẫn). Câu trả lời một phần không có `[n]` và chưa hết câu ("Giá là 5 triệu, còn … không tìm thấy …") bị thay bằng câu "không tìm thấy". Cả hai không có trong 1078 câu trả lời thật đã kiểm. **Test R6 "TP. HCM:" đã đổi kỳ vọng** từ "không tìm thấy" sang "câu trả lời" (R9): quyết định thiết kế "khi không chắc thì giữ câu trả lời", không phải nới test để qua.
- Chấm câu bảng: giá trị lặp chỉ cần xuất hiện một lần; đảo giá trị giữa hai cột vẫn tính đúng (so khớp chuỗi không ghép giá trị với cột). Đã kiểm trên câu trả lời thật: chưa gặp ca sai nào được tính đúng.
- LLM chấm (`qwen3.8:27b-mlx`) chỉ kiểm trên 20 nhãn tay; không tất định: chấm hai lần cùng báo cáo `answers-2026-12-21-115606` ra `note` 22/40 rồi 23/40 (dù `temperature` 0). Chênh 1–2 câu giữa hai lần chạy không có ý nghĩa.

## Việc tiếp theo

Phase 4 (re-rank): `docs/superpowers/plans/2026-12-21-phase4-rerank.md`, mốc ở mục Kiến trúc.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-21-phase3-eval-scoring.md` (plan).
- `eval/reports/*` (báo cáo eval, nhãn tay `hand_labels-2026-12-21.json`; gitignore).
- `.venvs/tessdata/` (dữ liệu Tesseract, cần cho nạp tài liệu và E2E tải lên).
