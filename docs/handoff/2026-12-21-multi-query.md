# Handoff: Phase 6, multi-query (RAG-Fusion) và tóm tắt mỗi tài liệu (21/12/2026)

Hai thí nghiệm theo plan `docs/superpowers/plans/2026-12-21-phase6-multi-query-summary.md`: 6A sinh thêm cách hỏi rồi trộn RRF; 6B tóm tắt mỗi tài liệu lúc nạp. Mỗi cái đo trước bằng script tạm, chỉ viết code thật khi qua ngưỡng.

## Trạng thái

Xong: cả hai thí nghiệm đã đo trước và **dừng theo luật chốt trước** (không có lợi). Không có code mới; chỉ merge handoff.

| Bước | Việc | Trạng thái |
|---|---|---|
| 6A.1 | Đo trước RAG-Fusion (script tạm, 220 câu) | xong: **không đạt**, dừng 6A, không viết code |
| 6B.1 | Đo trước tóm tắt mỗi tài liệu (collection tạm) | xong: **không đạt**, dừng 6B, không viết code |

## Git

Nhánh `feat/multi-query` tách từ `main` (`205732c`, sau Phase 5); chỉ có handoff; commit, push và merge fast-forward vào `main`.

## Cách chạy

Không có lệnh mới. Hai script đo nằm ngoài repo (xem File chỉ có trên máy); chạy lại bằng `python <script> <output>` từ thư mục repo với `.venv`, Qdrant và Ollama đang chạy.

## Kiến trúc và file chính

Không đổi (không merge code).

## Kết quả test / đo

**Mốc (sau Phase 5):** `eval/reports/retrieval-2026-12-21-182815.jsonl` 200/220; `answers-2026-12-21-183713-rescored.jsonl`: đủ bằng chứng 167/221, LLM chấm `note` 28/40, `summary` 33/37.

**Số trong plan đã cũ.** Plan ghi `summary` tìm ra 32/37, `note` 25/40, khoảng 18 câu tổng quát trượt; nay `summary` 34/37, `note` 38/40, chỉ còn **5 câu** trượt và cả 5 nằm trên PDF scan:
- `gs_pdf_02…-summary`, `gs_pdf_02…-note` (title trùng tiêu đề công ty với `gs_pdf_07`, `gs_pdf_10`; chỉ lọc "biết trước đáp án" gỡ được),
- `gs_pdf_03…-note` (scan xoay), `gs_pdf_04…-summary`, `gs_pdf_10…-summary`.
15 câu trượt còn lại: `table_row` trên PDF scan (`gs_pdf_03`, `05`, `10`) và `appendix_code`; cách hỏi lại hay tóm tắt không gỡ được lỗi OCR.

**Luật quyết định 6A (chốt trước khi có số):** merge chỉ khi đủ cả ba:
1. thêm ít nhất 1 câu `summary`/`note`;
2. không mất câu nào ở mọi `kind` (nhất là `table_row`);
3. thời gian thêm (trung vị, so với tìm thường trên cùng câu) ≤ 3 s.
Không đạt thì dừng, ghi số; không chỉnh prompt nhiều vòng để gỡ 1–2 trong 5 câu (khớp theo bộ test), không thêm định tuyến theo loại câu.

**6A, đo trước** (script tạm `fusion_probe.py`): `qwen3.5:9b-mlx` (`with_structured_output`) viết 3 cách hỏi khác (giữ tên trong ngoặc, mã, số); tìm câu gốc + 3 câu (mỗi câu 10 ứng viên, có lọc mềm), RRF còn 10, re-rank còn 5.

| Số đo | Mốc | RAG-Fusion | Ngưỡng |
|---|---|---|---|
| Tìm ra | 200/220 | 194/220 | — |
| Thêm `summary`/`note` | — | 0 | ≥ 1 ✗ |
| Mất | — | 6 (`note`: `gs_pdf_10`, `gs_docx_06`, `gs_xlsx_01/02/06/09`) | 0 ✗ |
| Thời gian sinh câu hỏi (trung vị) | — | 5,29 s | ≤ 3 s ✗ |

- Sinh lỗi định dạng: 0/220 (số đo là của fusion thật, không phải mốc).
- Model thêm chi tiết không có trong câu gốc, ví dụ `gs_xlsx_01…-note` được viết lại thành "…công nợ phải thu (Mã số: 102-TR)": mã bịa kéo tìm kiếm lệch.
- **Dừng 6A theo luật, không merge, không chỉnh prompt.**

**Luật 6B:** đo bằng collection tạm trước (44 tóm tắt, hai cách tìm: nhánh RRF thứ 3, trỏ về chunk đầu của tài liệu). Chỉ sửa nạp, `pipeline_key`, nạp lại khi số đo có lợi, cùng ba điều kiện như 6A (điều kiện 3 tính thời gian nạp thêm).

**6B, đo trước** (script tạm `summary_probe.py`, collection tạm `p6probe_chunks`, đã xoá): `qwen3.5:9b-mlx` tóm tắt 3–5 câu từ tối đa 6.000 ký tự đầu của mỗi file (44 file: trung vị 7,6 s/file, tổng 377 s thêm khi nạp). Tóm tắt lưu như một đoạn (`heading_path=("Tóm tắt",)`), embed `embedding_text` + BM25.

| Cách dùng | Tìm ra | Thêm | Mất |
|---|---|---|---|
| Mốc | 200/220 | — | — |
| Nhánh RRF thứ 3 (top-3 tóm tắt vào cùng ứng viên) | 198/220 | 3 (`gs_pdf_10…-row1/2/3`) | 5 (`gs_docx_01…-summary`, `gs_docx_08…-summary`, `gs_xlsx_02/07/09…-note`) |
| Trỏ về 3 đoạn đầu của tài liệu có tóm tắt khớp | 200/220 | 1 (`gs_pdf_02…-summary`) | 1 (`pol-effective-date`) |

- Cả hai cách vi phạm điều kiện 2 (không mất câu). Cách 1 còn đẩy tóm tắt máy sinh chiếm chỗ đoạn gốc trong top-5.
- **Dừng 6B theo luật, không merge.**

**Review script đo** (agent mới, chỉ được đưa code và đường dẫn mốc): không có lỗi làm đổi quyết định.
- Đường tìm của `fusion_probe.py` và `summary_probe.py` giống hệt `build_retriever` lúc tạo mốc `retrieval-2026-12-21-182815.jsonl`: 10 ứng viên, lọc mềm, re-rank còn 5, nhãn `evidence`.
- Một điểm làm lệch số: ở cách "nhánh RRF thứ 3" của 6B, chữ của bản tóm tắt cũng được tính khi kiểm bằng chứng. Vì vậy 3 câu "thêm" có thể bị thổi lên, tức là có lợi cho 6B. 5 câu mất vẫn là mất thật, nên kết luận giữ nguyên.

## Quyết định đã chốt

- 6A dừng: không đạt cả 3 điều kiện chốt trước (xem bảng). Không thêm `FusionRetriever`, không thêm `langchain-classic`.
- 6B dừng: cả hai cách tìm đều mất câu. Không sửa nạp, không đổi `pipeline_key`, không nạp lại.
- Phase 6 hoàn tất theo plan ở dạng "không có lợi thì không merge": chỉ merge handoff này.

## Giới hạn đã biết

- 20 câu trượt còn lại chủ yếu do OCR trên PDF scan (`gs_pdf_02/03/05/10`) và `appendix_code`; cần sửa ở khâu đọc tài liệu, không phải khâu tìm.

## Việc tiếp theo

Phase 7 (LangGraph CRAG). Mốc giữ nguyên: `eval/reports/answers-2026-12-21-183713-rescored.jsonl`, `eval/reports/retrieval-2026-12-21-182815.jsonl`.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-21-phase6-multi-query-summary.md` (plan).
- Script đo tạm ngoài repo (scratchpad): `fusion_probe.py`, `summary_probe.py`; kết quả `fusion.json`, `summary.txt`.
