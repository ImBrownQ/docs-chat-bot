# Handoff: Phase 7, CRAG bằng LangGraph (21/12/2026)

Chấm độ liên quan của đoạn tìm được, chỉ đưa đoạn liên quan cho model; không đoạn nào liên quan thì viết lại câu hỏi và tìm lại một lần. Plan: `docs/superpowers/plans/2026-12-21-phase7-langgraph-crag.md`. Đo trước bằng script tạm, chỉ viết code thật khi qua ngưỡng.

## Trạng thái

Bước 1 dừng phương án chấm để lọc (bỏ sót 6,8% > 5%). Theo plan, khi đó dùng **phương án lùi** (chấm chỉ để quyết định viết lại) và làm tiếp bước 2–7 trên nhánh `feat/langgraph-crag-graph`. Xong cả 7 bước; eval đủ 231 câu **không qua ngưỡng** nên code chỉ nằm trên nhánh, không merge vào `main`.

| Bước | Việc | Trạng thái |
|---|---|---|
| 1 | Đo trước: bộ chấm + mô phỏng (script tạm) | xong: chấm để lọc không đạt → phương án lùi |
| 2 | `langgraph==1.3.5` (+4 gói kèm), lock, license | xong |
| 3–4 | Node `retrieve`, `grade`, `rewrite`, các cạnh điều kiện, giới hạn `MAX_REWRITES = 1` | xong, TDD (`tests/test_graph.py`, 16 ca) |
| 5 | `answer_question(..., mode=ANSWER_MODE)`: `simple` (mặc định) / `graph` | xong, TDD (`GraphModeTest`, 4 ca) |
| 6 | `ANSWER_MODE=graph python -m eval.answers` + `eval.rescore --judge` | xong: không đạt (xem Kết quả) |
| 6b | So sánh `create_agent` trên 30 câu | xong: không đạt |
| 7 | E2E, review, tài liệu | xong: 497 test OK kể cả E2E/Qdrant/rerank; review 6 vòng, vòng 6 qua |

## Git

- `feat/langgraph-crag` tách từ `main` (`d14d73d`): chỉ có handoff bước 1; đã merge fast-forward vào `main`.
- `feat/langgraph-crag-graph` tách từ `main` (`6c409a7`): code phương án lùi (`generation/graph.py`, `ANSWER_MODE`, `langgraph==1.3.5`); đã commit và push, **không merge** (không qua ngưỡng). Bản handoff này được chép riêng sang `main` (commit chỉ có tài liệu).

## Cách chạy

Trên nhánh `feat/langgraph-crag-graph`: `pip install -r requirements.lock`, rồi `ANSWER_MODE=graph python -m eval.answers` (mặc định `simple`, chạy như cũ). Script đo nằm ngoài repo (xem File chỉ có trên máy): `python crag_probe.py <output.json>` từ thư mục repo, cần Qdrant, Ollama (`qwen3.5:9b-mlx`, `qwen3.8:27b-mlx`).

## Kiến trúc và file chính

```mermaid
graph TD;
	__start__([__start__]) --> retrieve;
	retrieve -.-> grade;
	retrieve -.-> __end__([__end__]);
	grade -.-> rewrite;
	grade -.-> __end__;
	rewrite -.-> retrieve;
	rewrite -.-> __end__;
```
(vẽ bằng `build_search_graph(...).get_graph().draw_mermaid()`)

| File | Việc |
|---|---|
| `generation/graph.py` | `SearchState`; node `retrieve` (lần 2 gộp với lần 1 bằng `reciprocal_rank_fusion`, giữ mọi đoạn), `grade` (chấm gộp các đoạn một lần gọi, đoạn hiện như model trả lời thấy: `numbered_chunk`), `rewrite` (rỗng → giữ lần đầu); `ask_structured` (lỗi định dạng hoặc Ollama lỗi không có cách sửa → rơi về luồng thường); `after_retrieve` (hết lượt → `END`, không chấm lại), `after_grade` (có đoạn liên quan → `END`, không thì `rewrite`), `after_rewrite` (viết lại lỗi → `END`); `search_with_grading` |
| `generation/answer.py` | `answer_question(question, retriever, chat, mode=None)` (đọc `ANSWER_MODE` lúc gọi): `graph` luôn để model trả lời trên `documents` của graph (model tự nói "không tìm thấy"); mode lạ → `ServiceError` kèm `hint`, dừng eval/CLI; `answer_from_documents` |
| `ingestion/settings.py` | `ANSWER_MODE` (env, mặc định `simple`), `SIMPLE_MODE`, `GRAPH_MODE` |

- Khác plan: node `generate` nằm ngoài graph (trong `answer.py`), để chỉ một nơi dựng `Answer` và tránh import vòng; hết lượt viết lại thì **không** tự trả `NOT_FOUND` mà để model trả lời (review lần 1: bộ chấm bỏ sót 6,8% đoạn đúng).
- Chấm và trả lời luôn dùng câu hỏi gốc; chỉ câu tìm kiếm được viết lại.
- Lỗi định dạng khi chấm → coi là liên quan (trả lời như `simple`); khi viết lại → giữ kết quả lần tìm đầu. Lỗi kết nối → `OllamaError`.

**Review lần 1** (4 phát hiện, sửa cả 4, test viết trước và fail):
- R1: hết lượt mà bộ chấm vẫn chấm "không liên quan" thì trả `NOT_FOUND` không hỏi model → câu có đáp án mất vì bộ chấm bỏ sót. **Sửa:** luôn để model trả lời.
- R2: bộ chấm chỉ thấy chữ của đoạn, không thấy file/heading như model trả lời. **Sửa:** dùng lại `numbered_chunk`.
- R3: viết lại xong thì bỏ kết quả lần đầu. **Sửa:** gộp hai lần tìm bằng RRF; lần tìm cuối không chấm lại.
- R4: `ANSWER_MODE` sai thì lỗi ở mọi câu mà không dừng. **Sửa:** `ServiceError` kèm `hint`.

**Review lần 2** (4 phát hiện, sửa cả 4, test viết trước):
- R5: gộp hai lần tìm nhưng cắt còn 5 đoạn → mất đoạn 4–5 của lần đầu (đúng loại đoạn bộ chấm bỏ sót). **Sửa:** giữ mọi đoạn của cả hai lần (tối đa 10), xếp theo RRF.
- R6: câu viết lại rỗng vẫn đem đi tìm. **Sửa:** coi như viết lại lỗi, giữ lần tìm đầu.
- R7: Ollama báo lỗi phía server (không có cách sửa, ví dụ 500) khi chấm/viết lại làm hỏng cả câu. **Sửa:** `ask_structured` rơi về luồng thường; lỗi có cách sửa (Ollama tắt, thiếu model) vẫn báo.
- R8: `export ANSWER_MODE=graph` làm 38 test cũ fail (fake chat không chấm được). **Sửa:** `answer_question(mode=None)` đọc `ANSWER_MODE` lúc gọi; 4 module test đi qua đường thường ghim `simple` (`setUpModule`). Kiểm: 495 OK cả khi có và không có `ANSWER_MODE=graph`.

**Review lần 3** (1 phát hiện, cùng loại R7, sửa): timeout khi chấm/viết lại làm hỏng cả câu. **Sửa:** `ask_structured` coi `httpx.TimeoutException` như lỗi không sửa được → rơi về luồng thường (`test_timeout_while_grading_keeps_the_plain_flow`, fail trước). Chỉ đổi hành vi khi timeout nên lần eval đang chạy vẫn đúng.

**Review lần 4** (1 phát hiện, đóng bằng cách báo cáo): sau khi viết lại, model nhận tới 10 đoạn nên `retrieved` của chế độ `graph` không so được với mốc (5 đoạn). Luật quyết định không dùng `retrieved`; bảng kết quả ghi số câu có hơn 5 đoạn bên cạnh.

**Review lần 5** (1 phát hiện, sửa): rơi về luồng thường mà không có dòng log nào, nên một lần chạy ghi "graph" có thể thật ra là `simple`. **Sửa:** `logger.warning` mỗi lần rơi về (`test_falling_back_is_logged`, fail trước). Chỉ thêm log, kết quả eval không đổi.

**Review lần 6: qua**, không có phát hiện quan trọng.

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

**Eval phương án lùi** (`ANSWER_MODE=graph`, `eval/reports/answers-2026-12-21-212852-rescored.jsonl`) so với mốc:

| Số đo | Mốc | Graph | Ngưỡng | Đạt |
|---|---|---|---|---|
| Đủ bằng chứng | 167/221 | 167/220 (1 câu lỗi timeout) | > 167 | không |
| LLM chấm `note` | 28/40 | 29/40 | ≥ 28 | có |
| LLM chấm `summary` | 33/37 | 32/36 (câu lỗi là `summary` mốc trả đúng) | ≥ 33 | không |
| Ngoài tài liệu | 10/10 | 10/10 | 10/10 | có |
| Thêm giây (trung vị) | 6,15 s | 10,24 s (+4,09) | ≤ 4 s | không |

- Theo câu (chuỗi hoặc LLM chấm): được 3 (`gs_pdf_06-note`, `gs_docx_05-summary`, `gs_xlsx_01-note`, câu này mốc trả "không tìm thấy"), mất 5 (`gs_pdf_05-row2`, `gs_docx_09-summary`, `gs_xlsx_02-ledger-last`, `gs_xlsx_05-note`, và `gs_pptx_08-summary` lỗi timeout).
- `retrieved` 199/220 so với 200: không câu nào nhận hơn 5 đoạn trong lần chạy này, nên số này so được với mốc (review lần 4).
- Không dòng log "falling back" nào: bộ chấm và viết lại đều trả đúng định dạng ở cả 231 câu.
- Câu lỗi là timeout của lần gọi trả lời cuối (300 s), không phải của bộ chấm; mốc trả lời câu này trong 6 s. Lỗi chỉ gặp một lần, chưa tái hiện.
- Số này không chứng minh graph tệ hơn: 3 được, 5 mất nằm trong mức dao động đã đo giữa hai lần chạy cùng cấu hình (Phase 4). Nhưng nó cũng không cho thấy lợi, mà chậm thêm hơn 4 s mỗi câu.

## Quyết định đã chốt

- 6b (`create_agent`) dừng: mất 2 câu và chậm thêm 5,2 s/câu.
- Chấm để lọc dừng ở bước 1: không đạt 3/5 điều kiện.
- Phương án lùi làm đủ theo plan nhưng không merge: trượt 3/5 ngưỡng (đủ bằng chứng, `summary`, thời gian). `main` không có `langgraph`, `answer_question` không đổi; code để trên nhánh `feat/langgraph-crag-graph` cho ai muốn học LangGraph trên dự án.
- Không chỉnh prompt chấm theo bộ test (bỏ sót 6,8% gần ngưỡng, nhưng mất 12 câu không đến từ riêng bỏ sót).

## Giới hạn đã biết

- Model 9B chấm độ liên quan giữ 29,7% đoạn không liên quan và bỏ 6,8% đoạn đúng: chưa đủ tin để lọc ngữ cảnh.
- 7 câu "không tìm thấy" còn lại không đến từ việc tìm sai câu hỏi (bộ chấm thấy đoạn liên quan), nên viết lại câu hỏi không gỡ được.

## Việc tiếp theo

Hết các phase của roadmap (3–7). Nếu muốn dùng lại graph: merge `feat/langgraph-crag-graph`, giữ mặc định `simple`. Hướng có lợi nhất còn lại theo số đo: sửa OCR cho PDF scan (`gs_pdf_02/03/05/10`) và `appendix_code`, nơi nằm phần lớn 20 câu tìm trượt.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-21-phase7-langgraph-crag.md` (plan).
- Script đo tạm (scratchpad): `crag_probe.py`, `agent_probe.py` (chạy với `PYTHONPATH` trỏ tới `langchain` 1.7.1 + `langgraph` 1.3.5 cài tạm bằng `pip install --no-deps --target`); kết quả `crag.json`, `crag.txt`, `agent.json`, `agent_ids.json`.
