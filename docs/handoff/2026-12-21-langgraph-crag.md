# Handoff: Phase 7, CRAG bằng LangGraph (21/12/2026)

Chấm độ liên quan của đoạn tìm được, chỉ đưa đoạn liên quan cho model; không đoạn nào liên quan thì viết lại câu hỏi và tìm lại một lần. Plan: `docs/superpowers/plans/2026-12-21-phase7-langgraph-crag.md`. Đo trước bằng script tạm, chỉ viết code thật khi qua ngưỡng.

## Trạng thái

Bước 1 xong và **dừng theo luật chốt trước**: cả cách chấm để lọc đoạn lẫn phương án lùi (chấm chỉ để quyết định viết lại) đều không thể vượt mốc. Bước 6b (agent, không dùng bộ chấm) đo riêng trên 30 câu: cũng không đạt. Không viết code, không thêm `langgraph`; chỉ merge handoff.

| Bước | Việc | Trạng thái |
|---|---|---|
| 1 | Đo trước: độ chính xác bộ chấm + mô phỏng luồng CRAG trên 231 câu (script tạm) | xong: không đạt |
| 2–7 | Dependency, node, graph, eval, E2E | không làm (dừng ở bước 1) |
| 6b | So sánh `create_agent` (agent tự quyết tìm gì, không dùng bộ chấm) trên 30 câu | xong: **không đạt** |

## Git

Nhánh `feat/langgraph-crag` tách từ `main` (`d14d73d`, sau Phase 6); chỉ có handoff; commit, push và merge fast-forward vào `main`.

## Cách chạy

Không có lệnh mới. Script đo nằm ngoài repo (xem File chỉ có trên máy): `python crag_probe.py <output.json>` từ thư mục repo, cần Qdrant, Ollama (`qwen3.5:9b-mlx`, `qwen3.8:27b-mlx`).

## Kiến trúc và file chính

Không đổi (không merge code).

## Kết quả test / đo

**Mốc** (`eval/reports/answers-2026-12-21-183713-rescored.jsonl`, 221 câu trong tài liệu + 10 ngoài):

| Nhóm | Câu |
|---|---|
| Tìm ra, đủ bằng chứng | 161 |
| Tìm ra, trả lời thiếu | 35 |
| **Tìm ra, trả "không tìm thấy"** (đích chính của CRAG) | **4** |
| Không tìm ra, trả lời | 18 (6 vẫn đủ bằng chứng) |
| Không tìm ra, trả "không tìm thấy" | 3 |

Đủ bằng chứng 167/221; LLM chấm `note` 28/40, `summary` 33/37; ngoài tài liệu 10/10.

**Luật quyết định (chốt trước khi có số):**
- Bộ chấm (bước 1): nhãn đúng = đoạn chứa đủ `answer_evidence` (thiếu thì `evidence`). Bỏ sót đoạn đúng > 5% → không dùng chấm để lọc đoạn, chỉ dùng để quyết định viết lại (khi mọi đoạn bị chấm không liên quan).
- Mô phỏng (bước 1): câu mà bộ chấm giữ cả 5 đoạn và không viết lại thì câu trả lời giữ nguyên như mốc (cùng ngữ cảnh, model ổn định: 0 câu đổi giữa hai lần chạy cùng cấu hình, Phase 4). Chỉ chạy lại các câu có ngữ cảnh đổi, chấm như eval (chuỗi + LLM chấm cho `note`/`summary`).
- **Viết code thật chỉ khi mô phỏng đạt đủ:**
  1. đủ bằng chứng > 167 (tăng ròng);
  2. LLM chấm `note` ≥ 28 và `summary` ≥ 33;
  3. ngoài tài liệu 10/10;
  4. thời gian thêm trung vị ≤ 4 s/câu.
- Không đạt thì dừng, ghi số; không chỉnh prompt chấm nhiều vòng theo bộ test.

**Đo trước** (`crag_probe.py`): tìm như hiện tại (lọc mềm + re-rank, 5 đoạn) → `qwen3.5:9b-mlx` chấm gộp 5 đoạn trong một lần gọi (`with_structured_output`, trả số thứ tự đoạn liên quan) → chỉ đưa đoạn được giữ cho model trả lời; không giữ đoạn nào → viết lại câu hỏi một lần, tìm lại, chấm lại. Câu trả lời sinh bằng chính `answer_question` (qua retriever cố định), chấm bằng `measure` và LLM chấm (`qwen3.8:27b-mlx`) như eval.

Bộ chấm (nhãn: đoạn chứa đủ `answer_evidence`):

| | Số đoạn | Bộ chấm sai |
|---|---|---|
| Đoạn đúng | 222 | **bỏ sót 15 (6,8%)**, ngưỡng 5% ✗ |
| Đoạn không chứa đáp án | 878 | giữ 261 (29,7%) |
| Lỗi định dạng | — | 3 lần (giữ cả 5 đoạn) |

Mô phỏng chấm để lọc (202 câu có ngữ cảnh đổi, 11 câu viết lại):

| Số đo | Mốc | CRAG lọc | Ngưỡng |
|---|---|---|---|
| Đủ bằng chứng | 167/221 | 159/221 | > 167 ✗ |
| LLM chấm `note` | 28/40 | 30/40 | ≥ 28 ✓ |
| LLM chấm `summary` | 33/37 | 31/37 | ≥ 33 ✗ |
| Ngoài tài liệu | 10/10 | 10/10 | 10/10 ✓ |
| Thời gian thêm (trung vị) | — | 1,09 s | ≤ 4 s ✓ |

- Thêm 4 (`gs_pdf_07…-note`, `gs_pptx_01…-note`, `gs_pptx_07…-note`, `gs_pptx_09…-summary`), mất 12 (gồm `ledger`, `table_row`, `appendix`, 5 `summary`, `pol-approver`): bộ chấm bỏ đoạn đúng hoặc bỏ ngữ cảnh mà câu tổng quát cần.
- **Phương án lùi (chấm chỉ để quyết định viết lại):** chỉ 11 câu bị chấm "không đoạn nào liên quan": 10 câu ngoài tài liệu và `gs_pptx_06…-row2`, cả 11 đã đúng ở mốc. 7 câu đích ("không tìm thấy") không câu nào bị chấm như vậy. Mọi câu khác giữ nguyên ngữ cảnh nên giữ nguyên câu trả lời → tối đa 167, không thể > 167 ✗. Không cần chạy thêm.

**Luật 6b (chốt trước khi đo):** `create_agent` (`langchain` 1.7.1, cài vào thư mục tạm, không vào `pyproject.toml`) với `qwen3.5:9b-mlx`, một tool `search_documents(query)` bọc `build_retriever` (trả đoạn đánh số `[n]`). 30 câu: 7 câu "không tìm thấy" của mốc (`gs_pdf_03_kiem_ke_scan_xoay-row1`, `gs_pdf_03_kiem_ke_scan_xoay-row2`, `gs_pdf_03_kiem_ke_scan_xoay-row3`, `gs_xlsx_01_cong_no_phai_thu-note`, `gs_xlsx_08_pipeline_kinh_doanh-note`, `gs_pptx_05_ra_mat_dich_vu_b2b-note`, `gs_pptx_07_postmortem_gian_doan-note`), 10 câu ngoài tài liệu, 13 câu đầu còn lại. Đạt khi đủ:
1. thêm ít nhất 1 câu trong 7 câu đích;
2. không mất câu nào so với mốc trên 30 câu;
3. ngoài tài liệu 10/10 (agent không được tự trả lời từ hiểu biết riêng);
4. thời gian thêm trung vị ≤ 4 s.
Đếm riêng số câu agent không gọi tool. Không đạt thì dừng, ghi số.

**6b, đo** (`agent_probe.py`, 30 câu; câu `note`/`summary` tính theo LLM chấm, câu khác theo chuỗi):

| Số đo | Mốc | Agent | Ngưỡng |
|---|---|---|---|
| Đúng | 19/30 | 20/30 | — |
| Thêm trong 7 câu đích | — | 2 (`gs_pptx_05…-note`, `gs_pptx_07…-note`) | ≥ 1 ✓ |
| Mất | — | 2 (`gs_pdf_01…-summary`, `gs_pdf_01…-note`) | 0 ✗ |
| Ngoài tài liệu | 10/10 | 10/10 | 10/10 ✓ |
| Thời gian thêm (trung vị) | — | 5,22 s | ≤ 4 s ✗ |

- Ngoài ra thêm `gs_pdf_04…-summary` (không thuộc 7 câu đích).
- Không gọi tool: 4/30, cả 4 là câu ngoài tài liệu, agent trả "không tìm thấy" ngay. Lỗi: 0. Trung vị 2 lần gọi model, 1 lần gọi tool.
- 2 câu mất: agent trả lời có nội dung nhưng LLM chấm thấy thiếu ý (mốc đủ ý).
- **Dừng theo luật**, không thêm `langchain`/`langgraph` vào dự án.

**Review script đo** (agent mới, chỉ được đưa code và đường dẫn mốc): không có lỗi làm đổi quyết định. Đã khớp với mốc: danh sách 30 câu, cách chấm của agent, điều kiện "không đổi" của CRAG. Bốn điểm làm lệch số, không lật kết luận:
- `crag_probe.py` cho bộ chấm đọc `page_content[:1500]` trong khi đoạn dài tới 1.800 ký tự: bất lợi cho CRAG ở bảng dài. Dù vậy CRAG vẫn mất 12 câu (159 so với 167).
- Nhãn "đoạn đúng" đòi chứa đủ `answer_evidence`, nên tỉ lệ bộ chấm sai có thể bị thổi lên. Điểm này chỉ ảnh hưởng bảng đánh giá bộ chấm, không ảnh hưởng mô phỏng.
- Model chấm 27B chạy xen giữa các câu làm thời gian của agent tăng khoảng 3–4 s ở câu kế tiếp. Riêng điều kiện thời gian có thể lật, nhưng agent vẫn trượt vì mất 2 câu.
- 7 câu đích ở mốc đều sai, nên điều kiện "không mất câu" thực chất chỉ kiểm trên 23 câu còn lại.

## Quyết định đã chốt

- 6b (`create_agent`) dừng: mất 2 câu và chậm thêm 5,2 s/câu.
- Dừng Phase 7 theo luật chốt trước: chấm để lọc không đạt 3/5 điều kiện, phương án lùi không thể tăng câu đúng. Không thêm `langgraph`, không đổi `answer_question`.
- Không chỉnh prompt chấm theo bộ test (bỏ sót 6,8% gần ngưỡng, nhưng mất 12 câu không đến từ riêng bỏ sót).

## Giới hạn đã biết

- Model 9B chấm độ liên quan giữ 29,7% đoạn không liên quan và bỏ 6,8% đoạn đúng: chưa đủ tin để lọc ngữ cảnh.
- 7 câu "không tìm thấy" còn lại không đến từ việc tìm sai câu hỏi (bộ chấm thấy đoạn liên quan), nên viết lại câu hỏi không gỡ được.

## Việc tiếp theo

Hết các phase của roadmap (3–7). Hướng có lợi nhất còn lại theo số đo: sửa OCR cho PDF scan (`gs_pdf_02/03/05/10`) và `appendix_code`, nơi nằm phần lớn 20 câu tìm trượt.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-21-phase7-langgraph-crag.md` (plan).
- Script đo tạm (scratchpad): `crag_probe.py`, `agent_probe.py` (chạy với `PYTHONPATH` trỏ tới `langchain` 1.7.1 + `langgraph` 1.3.5 cài tạm bằng `pip install --no-deps --target`); kết quả `crag.json`, `crag.txt`, `agent.json`, `agent_ids.json`.
