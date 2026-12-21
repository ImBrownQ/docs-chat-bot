# Handoff: Phase 5, lọc theo tài liệu (21/12/2026)

Câu hỏi nhắc tới một tài liệu thì chỉ tìm trong tài liệu đó (self-query: LLM chọn tài liệu từ danh sách có thật). Plan: `docs/superpowers/plans/2026-12-21-phase5-document-filter.md` (gitignore). Mốc: sau bản sửa title (`eval/reports/retrieval-2026-12-21-165348.jsonl`: 192/220; `answers-2026-12-21-172639-rescored.jsonl`).

## Trạng thái

Xong: đo trước (bước 1), code (TDD), tìm kiếm 200/220, đủ 231 câu + LLM chấm, test (unit 477, `RUN_QDRANT`, `RUN_RERANK`, E2E 6/6), review (5 vòng, vòng 5 không có phát hiện quan trọng).

Khác plan: thay LLM chọn tài liệu bằng so khớp tên trong ngoặc (LLM không đạt ngưỡng); lọc mềm (gộp với tìm không lọc) thay lọc cứng + "rỗng thì tìm lại"; không thêm `DocumentFilterRetriever` riêng, biến `DOCUMENT_FILTER`, phương án C.

## Git

Nhánh `feat/document-filter` tách từ `main` (`833d7da`, sau bản sửa title); commit, push và merge fast-forward vào `main`.

## Cách chạy

Không có lệnh mới: mọi entry point (`ui/app.py`, `generation/ask.py`, `eval.*`) dùng `build_retriever`, đã bật lọc. Đo: `python -m eval.retrieval --compare eval/reports/retrieval-2026-12-21-165348.jsonl`.

## Kiến trúc và file chính

Câu hỏi → `ChunkRetriever.document_filter`: `list_titles(table)` ({source: title}, đọc từ kho mỗi câu) → `quoted_source(question, titles)` → có file thì tìm thêm hai nhánh (dense, BM25) với `Filter(source == file)`; RRF gộp 4 danh sách (lọc mềm) → re-rank như cũ.

| File | Việc |
|---|---|
| `retrieval/document_filter.py` | `quoted_source`: các chữ trong ngoặc (`'…'` ở ranh giới từ, `‘…’`, `“…”`, `"…"`) khớp đúng (`clean_text` + casefold) title hoặc tên file (đường dẫn, tên, tên bỏ đuôi) của đúng **một** file → file đó; không khớp, title trùng nhiều file, hoặc nêu nhiều file → `None` |
| `retrieval/retriever.py` | `ChunkRetriever.filter_by_document` (mặc định `False`), `document_filter(query)`; có file thì gộp thêm 2 nhánh có lọc (lọc mềm) |
| `retrieval/rerank.py` | `build_retriever` bật `filter_by_document=True` |
| `ingestion/store.py` | `list_titles`; `list_sources` dùng lại nó |
| `tests/test_document_filter.py` | 13 ca chọn file, 3 ca tìm có/không lọc |

## Kết quả test / đo

**Tìm kiếm** (`python -m eval.retrieval --compare eval/reports/retrieval-2026-12-21-165348.jsonl` → `retrieval-2026-12-21-182815.jsonl`, lọc mềm): **200/220** (mốc 192), thêm 8 (`gs_xlsx_01/02/03/07/08/09/10…-note`, `gs_xlsx_02…-ledger-last`), mất 0; đúng bằng bản mô phỏng. `note` 38/40, `ledger` 6/6.

Unit: 477 OK, 10 skip. `RUN_QDRANT=1`, `RUN_RERANK=1`: OK. E2E 6/6.

**Đủ 231 câu** (`answers-2026-12-21-183713-rescored.jsonl`, so mốc `answers-2026-12-21-172639-rescored.jsonl`):

| Số đo | Mốc | Lọc mềm |
|---|---|---|
| Tìm ra | 192/221 | **200/221** |
| Đủ bằng chứng (chuỗi) | 162/221 | **167/221** |
| Trích đúng file | 208/221 | 207/221 |
| LLM chấm `note` | 25/40 | **28/40** |
| LLM chấm `summary` | 32/37 | **33/37** |
| `ledger` | 2/6 | 3/6 |
| Ngoài tài liệu | 10/10 | 10/10 |
| 11 câu mẫu (không nêu tên) | 10/11 | 10/11, câu trả lời giống hệt |
| giây/câu trung vị | 6,28 | 6,15 |

Nhóm giá trị chính xác: `table_row` +1 (`gs_docx_02…-row3`), `ledger` +2 (`gs_xlsx_02…-ledger-last` nay tìm ra; `gs_xlsx_05…-ledger-first`), −1 (`gs_xlsx_09…-ledger-first` ra DA-00133 thay vì DA-00101: đoạn vẫn tìm ra, model đọc nhầm hàng).

**Review lần 1** (3 phát hiện, sửa cả 3, test fail trước):
- R1: câu nêu tên 2 file bị khoá vào file đầu. **Sửa:** chỉ lọc khi các chữ trong ngoặc khớp đúng **một** file (`test_two_titles_mean_no_filter`).
- R2: title dạng Unicode tổ hợp (NFD) không khớp chữ gõ (NFC). **Sửa:** `comparable` chuẩn hoá NFC + casefold.
- R3: chỉ nhận ngoặc đơn thẳng. **Sửa:** nhận `'…'`, `‘…’`, `“…”`, `"…"`.
- Kiểm: bản sửa chọn đúng cùng file như bản trước ở cả 231 câu eval (137 câu được lọc), nên số đo không đổi.

**Review lần 2** (4 phát hiện):
- R4: dấu nháy trong từ ("What's") ghép nhầm với ngoặc mở → mất lọc. **Sửa:** ngoặc đơn thẳng phải ở ranh giới từ.
- R5: tự viết chuẩn hoá thay vì dùng lại `clean_text` (title được làm sạch bằng nó khi nạp); hai dấu cách hoặc NBSP trong ngoặc không khớp. **Sửa:** `comparable` = `clean_text` + casefold.
- R6: sidebar hiện đường dẫn file, không hiện title → người dùng không có cách gõ đúng. **Sửa:** khớp thêm đường dẫn, tên file, tên file bỏ đuôi (`file_names`); tên trùng nhiều file tính là nêu cả các file đó (xem R8).
- R7: chữ trong ngoặc là tên mục/giá trị trùng title của file khác → khoá nhầm file. **Đóng, ghi vào Giới hạn:** phân biệt "tên tài liệu" với "tên mục" phải đoán nghĩa (danh sách từ dẫn như "trong", "của"); golden không có ca này.
- Test mới fail trước khi sửa (R4, R5, R6: 5 ca). Bản sửa chọn cùng file như trước ở cả 231 câu eval (137 câu được lọc).

**Review lần 3** (1 phát hiện, sửa, test fail trước):
- R8: tên trùng nhiều file bị bỏ qua (từ R6) nên câu "So sánh 'Bản lưu' và 'Hóa đơn dịch vụ'" bị khoá vào file thứ hai. **Sửa:** tên trùng tính là nêu mọi file mang tên đó, nên câu thành nhiều file → không lọc (`test_shared_title_and_another_file_mean_no_filter`).

**Review lần 4** (2 phát hiện, cùng gốc với R7: lọc cứng loại hẳn các file khác):
- R9: chữ trong ngoặc là tên mục trùng title/tên file khác → chỉ tìm trong file sai.
- R10: câu so sánh nêu một file trong ngoặc, file kia không ngoặc → file kia không bao giờ được tìm.
- **Sửa: lọc mềm.** Có file được nêu thì tìm thêm hai nhánh có lọc, rồi gộp cả 4 danh sách (dense, BM25; không lọc, có lọc) bằng RRF. File được nêu được đẩy lên, file khác vẫn còn. Đo: **200/220**, thêm 8, mất 0, y như lọc cứng; top-5 đổi 94/220 câu (lọc cứng: 125). Test `test_quoted_title_brings_its_file_in_without_shutting_others_out` fail với bản lọc cứng, qua với bản mềm. R7 cũng được gỡ bằng cách này.
- Lần đủ 231 câu của bản lọc cứng bị dừng (câu 168/231), chạy lại cho bản mềm.

**Review lần 5: qua**, không có phát hiện quan trọng.

**Bước 1 (đo trước khi viết code):**

| Cách chọn tài liệu | Golden chọn đúng | Golden chọn sai | Câu không nêu tên chọn bừa (21) | Thời gian |
|---|---|---|---|---|
| LLM `qwen3.5:9b-mlx` chọn từ danh sách đánh số (kho cũ) | 172/210 (82%) | 14 | **5/21** (`pol-approval-step`, `fin-receivable-target`, `fin-delivery-cost`, `fin-action-owner`, `oos-install-python`) | 0,9 s |
| B: tên trong ngoặc khớp đúng một title (kho cũ) | 83/210 | 0 | 0/21 | 0,1 ms |
| B (kho đã sửa title) | 137/210 | 0 | 0/21 | 0,1 ms |

- LLM **không đạt** cả hai ngưỡng của plan (≥ 90% chọn đúng; ≤ 1/21 chọn bừa). Chọn sai file thì "rỗng thì tìm lại" không cứu được (file sai không rỗng).
- B chỉ khớp ít vì `title` trong kho sai (XLSX = tên file, PDF scan = tiêu đề công ty) → tách bản sửa riêng `fix/document-titles` (đã merge, xem `docs/handoff/2026-12-21-document-titles.md`).
- Lọc "biết trước đáp án" (lọc theo đúng file của câu hỏi, đường Phase 4): kho cũ 202/220 (mốc 187), kho đã sửa 202/220 (mốc 192); 0 câu mất.
- **B mô phỏng trên kho đã sửa**: 200/220 (mốc 192), thêm 8 (`gs_xlsx_01/02/03/07/08/09/10…-note`, `gs_xlsx_02…-ledger-last`), mất 0.
- Số golden là **giới hạn trên**: câu golden luôn nêu tên tài liệu trong ngoặc; câu người dùng thật hiếm khi vậy, nên lợi ích thật gần 0.

## Quyết định đã chốt

- **Phương án B thay LLM chọn tài liệu** (khác thiết kế mặc định của plan, theo luật của chính plan ở bước 1): chữ trong ngoặc (`'…'`, `‘…’`, `“…”`, `"…"`) khớp đúng title hoặc tên file (đường dẫn, tên, tên bỏ đuôi; `clean_text` + không phân biệt hoa/thường) của đúng **một** file thì chọn file đó; không khớp, tên trùng nhiều file, hoặc câu nêu nhiều file thì không chọn. Không gọi LLM.
- **Lọc mềm thay lọc cứng** (review lần 4): có file được chọn thì tìm thêm hai nhánh có lọc và gộp cả 4 danh sách bằng RRF; file được nêu được đẩy lên, file khác vẫn tìm được. Cùng 200/220 như lọc cứng nhưng không loại nhầm file. Test cũ đòi "mọi kết quả từ file được nêu" (lọc cứng) được thay bằng test đòi "file được nêu vào kết quả và file khác vẫn còn"; test mới fail với bản lọc cứng và qua với bản mềm.
- Không dùng `SelfQueryRetriever` (phương án C): cần `langchain-community` (đã ngừng phát triển) và bỏ qua RRF k = 60.

## Giới hạn đã biết

- Chỉ nhận tên tài liệu viết trong ngoặc và đúng nguyên văn title hoặc tên file (không phân biệt hoa/thường).
- Chữ trong ngoặc là tên mục/giá trị mà trùng title của file khác thì tìm nhầm file đó (không đoán nghĩa câu). Câu người dùng thật hiếm khi vậy: lợi ích đo được trên golden là giới hạn trên.
- 3 PDF scan có chung title "CÔNG TY TNHH HAI VÂN MAU / BẢN LƯU" (trùng nên không lọc); PPTX và `gs_pdf_03` có title là tên file.
- Đọc mọi title mỗi câu hỏi (208 điểm: vài ms); kho lớn thì cần cache.

## Việc tiếp theo

Phase 6 (multi-query / tóm tắt mỗi tài liệu). Mốc mới: `eval/reports/answers-2026-12-21-183713-rescored.jsonl`, `eval/reports/retrieval-2026-12-21-182815.jsonl` (200/220).

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-21-phase5-document-filter.md` (plan).
