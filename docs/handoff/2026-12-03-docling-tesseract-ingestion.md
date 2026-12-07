# Handoff: Đọc tài liệu bằng Docling + Tesseract (03/12/2026)

Đọc PDF (cả PDF scan), DOCX, PPTX, XLSX tiếng Việt ra một IR chung (`Element`) để chunking dùng. Phạm vi: chỉ phần `ingestion/`; demo chạy trên macOS.

## Trạng thái

| Phần | Trạng thái |
|---|---|
| Đọc 4 định dạng ra IR | Xong |
| OCR trang scan (Tesseract `vie` + `eng`) | Xong, chất lượng trung bình |
| Báo mất nội dung (trang rỗng, chữ rác, ô bảng bị bỏ, chuyển đổi dở dang) | Xong |
| Báo lỗi rõ cho file hỏng, rỗng, sai đuôi, Office có mật khẩu, thiếu Tesseract | Xong |
| Gỡ PyMuPDF (AGPL) và parser PDF tự viết | Xong |
| Sửa ô bảng DOCX định dạng bị lặp thành paragraph (07/12/2026) | Xong; nhánh `fix/docx-table-cell-duplicates`, chưa commit |
| Chạy trên Windows | Chưa làm (demo không cần) |

## Git

- Làm trên nhánh `feature/docling-tesseract` (tách từ `6f8c905`), đã merge fast-forward vào `main` rồi xóa nhánh.
- Commit của tính năng:
  - `6b7557e` Replace PyMuPDF parser with Docling + Tesseract ingestion
  - `b5349a2` Fix minor ingestion issues found in review
  - `1a162d0` Harden file type and blank page detection
  - Commit handoff này.
- **Chưa push.** Remote `origin` đang trống.
- Thay đổi chưa commit, không thuộc tính năng này: `CLAUDE.md`, `.claude/`.
- Bản sửa 07/12/2026: nhánh `fix/docx-table-cell-duplicates` (tách từ `main` tại `d740360`), chưa commit, chưa push. Đổi `ingestion/documents/elements.py`, `tests/test_elements.py` và file này.

## Cách chạy

```bash
brew install tesseract
source .venv/bin/activate
export TESSDATA_PREFIX=$PWD/.venvs/tessdata    # thư mục có vie, eng, osd
python -m ingestion.documents.parser           # mọi file được hỗ trợ trong data/
python -m unittest discover -s tests
python -m eval.run                             # đo trên eval/golden_questions.json và eval/sample_questions.json
```

Bốn lệnh cuối đã chạy ngày 03/12/2026. Cài venv mới (`pip install -r requirements.lock`, `pip install -e . --no-deps`) theo `README.md`: **chưa chạy thử** trên máy khác. `data/` không nằm trong git, phải chép sang.

```python
from ingestion.documents.converter import build_converter
from ingestion.documents.parser import parse_document

result = parse_document("data/chinh_sach_lam_viec_linh_hoat_2026.pdf", build_converter())
```

## Kiến trúc và file chính

```
file ─> file_type: nội dung khớp đuôi? ─> Docling + Tesseract ─> elements: DoclingDocument → Element
     ─> pages: trang rỗng, chữ rác ─> ParsedDocument(source, title, page_count, elements, empty_pages, warnings)
```

| File | Việc |
|---|---|
| `ingestion/models.py` | IR: `Element(source, page, kind, text, heading_path, bbox)`, `ParsedDocument`, `ParseError` |
| `ingestion/documents/parser.py` | `parse_document(path, converter)`, CLI |
| `ingestion/documents/converter.py` | `build_converter()`; kiểm tra lệnh `tesseract` và dữ liệu `vie`/`eng`/`osd` (thiếu hoặc hỏng thì báo lỗi) |
| `ingestion/documents/elements.py` | Heading path, bảng → markdown, ghi chú slide, số liệu chart PPTX, bỏ header/footer và caption trùng |
| `ingestion/documents/pages.py` | Trang có nội dung mà không ra chữ; trang chữ rác |
| `ingestion/documents/diagnostics.py` | Cảnh báo của Docling và trạng thái dở dang → `warnings` |
| `ingestion/documents/file_type.py` | Nhận diện file theo nội dung |
| `eval/parsers.py` (`INGESTION`) | Parser dự án trong bộ đo |
| `tests/tiny_pdf.py`, `tests/tiny_docx.py` | Tạo file mẫu cho test, không cần thư viện |

Hợp đồng cho bước sau (chunking):
- `kind` ∈ `heading`, `paragraph`, `list`, `table`; bảng là markdown, mỗi hàng một dòng; text đã chuẩn hóa NFC.
- `page` là số trang, slide hoặc sheet, bắt đầu từ 1; DOCX là `None`. `bbox` gốc trên-trái hoặc `None`.
- **Phải đọc `warnings` và `empty_pages`** trước khi index: trang trong `empty_pages` bị mất nội dung hoặc chứa chữ rác (elements chữ rác vẫn được giữ).
- Lỗi đọc file luôn là `ParseError` có đường dẫn; một file lỗi không được làm dừng cả lô.
- Converter được truyền vào `parse_document`; test dùng converter giả, không cần model.

## Kết quả test / đo

Chạy ngày 03/12/2026 trên macOS:
- `python -m unittest discover -s tests`: 121 test, OK.
- `python -m eval.run`, bộ golden (210 câu, 0 câu thiếu bằng chứng):

| Loại câu | Kết quả |
|---|---|
| Cần chữ, Office | 150/153 |
| Cần chữ, PDF | 30/34 |
| Cần OCR, PDF scan | 9/17 |
| Cần OCR, ảnh trong Office | 0/6 (không hỗ trợ) |
| Bộ sample, cần chữ | 10/10 (câu cần đọc biểu đồ: 0/1) |

7 câu cần chữ còn trượt: summary `gs_pdf_04`; 3 hàng bảng `gs_pdf_05`; 3 hàng bảng `gs_xlsx_08`. CLI trên 4 file `data/`: chỉ `chinh_sach_lam_viec_linh_hoat_2026.pdf` có cảnh báo (Docling bỏ 6/8 ô một bảng).

Bản sửa ô bảng DOCX, chạy ngày 07/12/2026: `python -m eval.run` trước/sau giống hệt (golden 189/210, 380 khối; mẫu 10/11); 30 file Office golden vẫn 273 element, tức bộ golden không có ô định dạng. Trên `data/`: `quy_trinh_xu_ly_khieu_nai_khach_hang.docx` 66 → 39 element (paragraph 33 → 6), `de_xuat_trien_khai_he_thong_quan_ly_tai_lieu.docx` 56 → 28 (paragraph 36 → 8); markdown bảng giữ nguyên; cả 55/55 đoạn bị bỏ đều có trong text bảng (so sau `normalize_for_match`, bỏ `**`). `python -m unittest discover -s tests`: 127 test OK.

Số liệu này **không** chứng minh:
- Truy hồi tốt: "độ phủ khối" chỉ đếm câu có đủ bằng chứng trong **một** element, không phải hit rate.
- Chất lượng trên file thật: bộ golden toàn file hư cấu, mỗi định dạng 10 file.
- Chạy được trên Windows.

## Quyết định đã chốt

- **Docling (MIT) + Tesseract (Apache-2.0):** cân bằng và không cần license thương mại. Marker đọc scan tốt hơn nhưng model có điều kiện license; MinerU có điều khoản riêng và từng bị treo khi đo; PaddleOCR (Latin) thiếu phần lớn ký tự tiếng Việt.
- **Gỡ PyMuPDF (AGPL):** mất parser PDF tự viết (đạt 34/34 PDF có chữ, nhưng chỉ đọc PDF). Code cũ còn ở `6f8c905`. `tests/test_licenses.py` chặn gói GPL/AGPL trong `requirements.lock`.
- **Lấy cả chữ nằm dưới phần tử ảnh:** Docling coi trang scan là một ảnh. Báo cáo vòng 2 từng kết luận sai rằng Docling ra "0 khối"; đã đính chính.
- **Đã thử rồi bỏ:**
  - Xoay trang scan nằm ngang trước khi đọc: điểm không đổi (1/5).
  - Đánh dấu trang mất quá nửa lớp chữ: báo sai khi đoạn văn kéo sang trang sau và trên trang có header/footer dài.
- **Không làm:**
  - Hỗ trợ mật khẩu: file có mật khẩu chỉ báo lỗi rõ.
  - Lọc đốm trong ảnh scan: lọc sẽ ăn mất nét chữ mảnh khi render ở 72 dpi.
- **Bỏ item nằm trong bảng (07/12/2026):** Docling DOCX treo text của ô có định dạng (vd. chữ đậm) dưới bảng (`TableItem` → `GroupItem` → text), và `iterate_items()` trả lại chúng sau bảng thành paragraph thừa (vd. `Mức`, `Tiêu chí`...), làm thành chunk chỉ có tên cột. `inside_table()` bỏ mọi item có tổ tiên là `TableItem`; markdown của bảng đã có chữ đó. Không bỏ con của ảnh (chữ trong trang scan vẫn cần). Sửa ở parser, không lọc ở chunking, để eval và mọi bước sau cùng sạch.
- **Phát hiện trang trắng:** bỏ 5% lề mỗi cạnh, so mỗi điểm ảnh với nền làm mờ xung quanh nó.

## Giới hạn đã biết

- Bỏ header/footer, nên mất mã tài liệu chỉ nằm ở đó (`FIN-Q3`, `HR-03`, `SOP-CS-07` trong file mẫu). Docling đôi khi xếp nhầm nội dung thật vào header/footer.
- OCR tiếng Việt: scan nằm ngang mất nhiều dấu, bảng vỡ thành từng chữ (`gs_pdf_03` 1/5).
- Không OCR ảnh trong file Office; không đọc biểu đồ dạng ảnh.
- Không phát hiện được trang chỉ mất một phần chữ, hoặc chữ tràn ra ngoài mép trang (`gs_pdf_07`).
- Trang chỉ có chữ trong 5% lề bị coi là trang trắng; scan có nhiều đốm dày đặc bị coi là có nội dung.
- Ô bảng Docling bỏ đi đã có cảnh báo trong `warnings`, nhưng nội dung vẫn mất.
- Bắt cảnh báo của Docling qua root logger: nếu chạy nhiều chuyển đổi song song bằng thread, cảnh báo sẽ lẫn giữa các file.

## Việc tiếp theo

1. Push `main` lên `origin` khi cần chia sẻ.
2. Chunking theo `heading_path`, giữ nguyên bảng, lặp header khi tách bảng lớn (`ingestion/README.md` mục 5).
3. Đo retrieval hit rate bằng bộ câu hỏi trong `eval/`.
4. Thử trên vài file thật.

## File chỉ có trên máy

| Đường dẫn | Nội dung |
|---|---|
| `data/` (trừ `README.md`, `.gitkeep`) | File mẫu và bộ golden `data/golden_enterprise/`; bắt buộc để chạy `eval.run` |
| `.venvs/tessdata/` | Dữ liệu Tesseract `vie`, `eng`, `osd`; bắt buộc nếu không cài vào thư mục mặc định |
| `~/.cache/huggingface/` | Model Docling, tự tải ở lần chạy đầu |
| `.venv/` | Venv dự án |
| `eval/reports/` | Báo cáo so sánh parser vòng 1, vòng 2 |
| `specs/2026-12-03-docling-tesseract.md`, `docs/superpowers/` | Thiết kế và plan |
| `.superpowers/sdd/` | Sổ ghi quyết định và log đo khi làm |
| `.venvs/{bench,marker,mineru,paddle,unstructured}/` (~6 GB) | Venv của các engine đã so sánh; chỉ cần khi đo lại so sánh |
