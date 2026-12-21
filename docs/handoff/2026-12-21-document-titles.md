# Handoff: sửa title tài liệu khi nạp (21/12/2026)

`document_title` (title của tài liệu, đi vào `embedding_text`, re-rank và danh sách tài liệu) sai ở 13/44 file: 3 PDF scan lấy tiêu đề công ty, 10 XLSX lấy tên file. Bản sửa chỉ sửa 10 XLSX (xem Review). Phát hiện khi đo Phase 5 (lọc theo tài liệu); sửa trên nhánh riêng vì đổi `pipeline_key` (nạp lại toàn bộ) và dời mọi mốc.

## Trạng thái

Xong: code, đo (tìm kiếm, đủ 231 câu + LLM chấm), test (unit, `RUN_QDRANT`, `RUN_RERANK`, E2E 6/6), review (7 vòng). Kho chính đã nạp lại bằng code mới.

## Git

Nhánh `fix/document-titles` tách từ `main` (`60c270a`); commit, push và merge fast-forward vào `main`.

## Cách chạy

```bash
source .venv/bin/activate
export TESSDATA_PREFIX=$PWD/.venvs/tessdata
python -m ingestion.index          # pipeline_key đổi: nạp lại cả 44 file
```

## Kiến trúc và file chính

| File | Việc |
|---|---|
| `ingestion/documents/parser.py` | `document_title(elements, path, document)`: heading đầu tiên; file `.xlsx` không có heading thì `spreadsheet_title(document)` (ô gộp phủ hết dòng đầu của bảng đầu; hoặc nhãn duy nhất trước bảng dữ liệu đầu, là đoạn chữ hoặc bảng một dòng chỉ một ô gộp, cùng sheet và phủ đúng các cột của bảng); cuối cùng là tên file |
| `tests/test_document_parser.py` | `TestDocumentTitle` (3 ca, heading), `TestSpreadsheetTitle` (8 ca, file `.xlsx` thật qua Docling) |

## Kết quả test / đo

**Tìm kiếm** (kho riêng `titles_`, `python -m eval.retrieval --compare eval/reports/retrieval-2026-12-21-145649.jsonl` → `retrieval-2026-12-21-165348.jsonl`): **192/220** (mốc Phase 4: 187); thêm 5 (`gs_xlsx_02…-ledger-first`, `gs_xlsx_05…-note`, `gs_xlsx_06…-note`, `gs_xlsx_09…-ledger-first`, `gs_xlsx_09…-ledger-last`), mất 0.

**Đủ 231 câu** (kho riêng `titles_`; `answers-2026-12-21-172639-rescored.jsonl`, so mốc Phase 4 `answers-2026-12-21-155251-rescored.jsonl`):

| Số đo | Phase 4 | Sau sửa |
|---|---|---|
| Tìm ra | 187/221 | **192/221** |
| Trích đúng file | 201/221 | **208/221** |
| Đủ bằng chứng (chuỗi) | 164/221 | 162/221 |
| `table_row` + `ledger` + `appendix_code` | 123 | 123 |
| LLM chấm `note` | 22/40 | **25/40** |
| LLM chấm `summary` | 32/37 | 32/37 |
| Ngoài tài liệu | 10/10 | 10/10 |
| giây/câu trung vị | 6,43 | 6,28 |

Chuỗi giảm 2 nằm ở `note`/`summary` (−1 mỗi nhóm), nơi LLM chấm là số tin được từ Phase 3 (LLM chấm tăng). Nhóm giá trị chính xác ngang: `ledger` +1 (`gs_xlsx_02…`, `gs_xlsx_09…-ledger-first` nay tìm ra; `gs_xlsx_05…-ledger-last` ra PO-00132 thay vì PO-00136), `table_row` −1 (`gs_docx_02…-row3`, cùng đoạn, model trả lời "chưa ghi rõ"): dao động khi ngữ cảnh đổi.

E2E 6/6, `RUN_QDRANT=1` + `RUN_RERANK=1`: OK (kho chính đã nạp lại).

**Lần lỗi (trace):**
- Phase 5 bước 1: LLM chọn tài liệu đúng 172/210 câu golden; so khớp tên trong ngoặc với `title` chỉ khớp 83/210 (0 sai).
- `title` trong kho: XLSX và PPTX = tên file (Docling không có heading), `gs_pdf_03` = tên file, `gs_pdf_02/07/10` = "CÔNG TY TNHH HAI VÂN MAU / BẢN LƯU" (tiêu đề công ty, ba file trùng nhau).
- Nguyên nhân: `document_title` lấy heading đầu tiên (kể cả heading không có nội dung bên dưới), không có heading thì lấy tên file.
- Lọc "biết trước đáp án" (lọc theo đúng file của câu hỏi, trên đường Phase 4): 202/220 (mốc 187), thêm 15, mất 0; cả 15 thuộc `gs_pdf_02` và XLSX, đúng các file sai title.
- Mô phỏng luật mới trên payload đã lưu trước khi viết code: luật `heading_path` chỉ đổi đúng 3 PDF scan; luật dòng tiêu đề bảng tính chỉ chạy ở đúng 10 XLSX.

Unit: 459 OK, 10 skip.

**Review lần 1** (2 phát hiện, cả hai sửa, test fail trước):
- R1: luật "mục đầu `heading_path` của phần nội dung đầu tiên" lấy sai title khi tài liệu có heading xếp chồng ("QUY CHẾ" → "CHƯƠNG I" → "Điều 1" → nội dung): Docling cho mọi heading PDF cùng cấp 1, nên `heading_path` chỉ còn heading gần nhất. Trường hợp tiêu đề công ty giống hệt về cấu trúc, không có luật chung phân biệt được. **Bỏ luật này**; 3 PDF scan giữ tiêu đề công ty (Giới hạn). Test `test_stacked_headings_keep_the_first` thay test tiêu đề công ty.
- R2: bảng một cột: tên cột bị lấy làm title → chỉ nhận dòng từ 2 ô trở lên (`test_single_column_name_is_not_a_title`).
- Lần đo với luật cũ (193/220 trên kho riêng) bỏ, lần `eval.answers` đang chạy dừng giữa chừng (báo cáo dở chuyển ra scratchpad).

**Review lần 2** (3 phát hiện, cả ba sửa, test fail trước):
- R3: bảng có chú thích ở trên thì dòng đầu là chú thích → lấy dòng đầu bắt đầu bằng `|` (`test_spreadsheet_title_row_under_a_caption`).
- R4: ô tiêu đề gộp qua một phần số cột để lại ô trống → bỏ ô trống khi so (`test_spreadsheet_title_merged_over_some_columns`).
- R5: luật chạy cả DOCX/PPTX/PDF, nơi ô lặp là nhóm cột → chỉ áp dụng cho `.xlsx` (`test_column_group_in_other_formats_is_not_a_title`).

**Review lần 3** (3 phát hiện, cùng một gốc: luật đoán từ chữ markdown):
- R6: tiêu đề nằm sát trên dòng tên cột thì Docling tách nó thành đoạn chữ riêng, bảng đầu là tên cột → không nhận ra.
- R7: nhóm cột (`| | Năm 2025 | Năm 2025 |`) bị nhận làm tiêu đề sau khi bỏ ô trống (R4).
- R8: dòng số liệu lặp (`0, 0, 0`) bị nhận làm tiêu đề.
- **Sửa:** bỏ luật đọc markdown, dùng cấu trúc Docling (`spreadsheet_title`): đoạn chữ Docling tách ra trước bảng đầu tiên, hoặc bảng đầu có dòng đầu là **một ô gộp phủ hết mọi cột** (`col_span == num_cols`). Test mới đọc file `.xlsx` thật (tạo bằng `openpyxl`) qua Docling thật: ô gộp phủ hết cột, tiêu đề sát dòng tên cột, nhóm cột, số lặp. 3 ca sau fail trước khi sửa. Kiểm trên file golden: bảng đầu của `gs_xlsx_02` là một ô `col_span` 5/5.
- Nạp lại kho `titles_` bằng luật cấu trúc: 208/208 đoạn giống hệt (title và chữ) bản nạp bằng luật trước, nên số đo tìm kiếm 192/220 vẫn đúng.

**Review lần 4** (1 phát hiện, sửa, test fail trước):
- R9: nhóm cột gộp từ cột A nhưng không phủ hết bảng (`A1:B1` trên bảng 3 cột) cũng được Docling tách thành đoạn chữ → bị nhận làm title. **Sửa:** đoạn chữ chỉ là title khi nó là mục có chữ duy nhất trước bảng đầu và phủ đúng các cột của bảng (Docling ghi `bbox` bảng tính theo đơn vị cột: 0–3 khi gộp hết, 0–2 khi gộp một phần). Test `test_column_group_from_the_first_column_is_not_a_title`.
- Đọc lại 10 XLSX golden bằng luật mới qua Docling: title giống hệt kho `titles_` (0 khác), nên lần eval đang chạy vẫn đúng.

**Review lần 5** (1 phát hiện, 2 ý):
- R10a: nhãn ở sheet khác bảng cũng thành title (Docling đọc sheet chỉ có ô ghi chú gộp thành bảng một dòng). **Sửa** (test `test_label_on_another_sheet_is_not_a_title` fail trước): bảng một dòng chỉ là một ô gộp được coi là nhãn như đoạn chữ, và nhãn phải cùng sheet (`page_no`) và phủ đúng các cột của bảng tiếp theo. File golden đúng dạng này (bảng tiêu đề một dòng, rồi bảng dữ liệu cùng sheet).
- R10b: nhãn cách bảng vài dòng trống vẫn thành title. **Giữ, có bằng chứng:** file golden đặt tiêu đề cách bảng một dòng trống; bắt nhãn sát bảng sẽ làm hỏng chính trường hợp này.
- Đọc lại 10 XLSX golden: title giống hệt kho `titles_`.

**Review lần 6** (2 phát hiện):
- R11: ô gộp chỉ là số/ngày ("2025") thành title. **Sửa** (`test_merged_number_is_not_a_title` fail trước): `looks_like_title` đòi có chữ cái.
- R12: ghi chú dài (~1.100 ký tự) gộp trên bảng thành title, đi vào đầu `embedding_text` của mọi đoạn. **Sửa** (`test_long_merged_note_is_not_a_title` fail trước): `MAX_TITLE_CHARS = 120`. Title dài nhất trong kho hiện có: 44 ký tự.
- Nhóm cột có chữ gộp phủ hết các cột ("Số liệu" trên "SKU | Tồn | Đếm"): **đóng, ghi vào Giới hạn**. Về cấu trúc giống hệt dòng tiêu đề của file golden; không luật nào phân biệt được mà không đoán nghĩa.

**Review lần 7: qua.** Một phát hiện: dòng chữ ngắn gộp phủ hết các cột ("Đơn vị tính: VNĐ", "Năm 2025") thành title. Cùng nhóm đã đóng ở lần 6 (giống hệt dòng tiêu đề về cấu trúc; phân biệt phải đoán nghĩa bằng danh sách từ khoá). Không còn phát hiện quan trọng ngoài các nhóm đã đóng.

## Quyết định đã chốt

- Luật chung cho mọi bộ tài liệu, không viết riêng cho bộ golden.
- Không sửa 3 PDF scan có tiêu đề công ty (R1).
- Không sửa PPTX và `gs_pdf_03`: Docling không đánh dấu tiêu đề slide, `gs_pdf_03` không có heading; không câu nào trong 15 câu của lọc "biết trước" thuộc các file này.
- Đo trên kho riêng (`COLLECTION_PREFIX=titles_`) trước, kho chính chỉ nạp lại khi bản sửa đạt.

## Giới hạn đã biết

- XLSX: dòng chữ ngắn gộp phủ hết các cột ngay trên bảng (nhóm cột "Số liệu", đơn vị "Đơn vị tính: VNĐ", "Năm 2025") được nhận làm title: giống hệt dòng tiêu đề về cấu trúc; không đoán nghĩa bằng danh sách từ khoá.
- PPTX (10 file) và `gs_pdf_03` vẫn có title là tên file; `gs_pdf_02/07/10` vẫn có title là tiêu đề công ty (trùng nhau).

## Việc tiếp theo

Phase 5 (lọc theo tài liệu) trên kho đã sửa title. Mốc mới: `eval/reports/answers-2026-12-21-172639-rescored.jsonl`, `eval/reports/retrieval-2026-12-21-165348.jsonl` (192/220).

## File chỉ có trên máy

- `eval/reports/*` (báo cáo eval, gitignore).
