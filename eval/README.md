# eval

Bộ câu hỏi mẫu kèm bằng chứng, dùng để đo parser (và sau này là retrieval).

## Định dạng câu hỏi

| Trường | Ý nghĩa |
|---|---|
| `question`, `answer` | câu hỏi và đáp án |
| `source` | file nguồn, tính từ `data/` |
| `evidence` | các chuỗi phải **cùng xuất hiện trong một đơn vị truy hồi** |
| `kind` | loại ca: `summary`, `note`, `table_row`, `appendix_code`, `ledger`, `chart`… |
| `requires` | `text`, `ocr` hoặc `vlm`: khả năng cần có để trả lời được |

Đáp án neo vào chuỗi bằng chứng, không neo vào ID chunk, nên không phụ thuộc parser hay chunker. So khớp: chuẩn hóa NFC và khoảng trắng, bỏ dấu phân cách nghìn, khớp nguyên token.

## File

- `golden_questions.json`: sinh từ `data/golden_enterprise/manifest.json` (đừng sửa tay).
- `sample_questions.json`: viết tay cho 2 PDF mẫu trong `data/`.

Dataset không được commit; chép vào `data/` trước khi chạy.

## Chạy

```bash
python -m eval.run          # kiểm tra bằng chứng và so các parser PDF
python -m eval.run build    # sinh lại golden_questions.json rồi đo
python -m unittest discover -s tests
python -m eval.compare /tmp/ket_qua.json    # so thêm MarkItDown, Docling (cần bench venv)
```

MarkItDown và Docling chỉ dùng để so sánh, không phải dependency của dự án, nên cài ở venv riêng:

```bash
python3 -m venv .venvs/bench
.venvs/bench/bin/pip install -r eval/bench_requirements.lock    # Linux: dùng bench_requirements.txt, vì lock tạo trên macOS
```

`bench_requirements.txt` liệt kê thư viện chọn trực tiếp, `bench_requirements.lock` khóa toàn bộ. Báo cáo: [vòng 1](reports/2026-12-03-so-sanh-parser.md), [vòng 2](reports/2026-12-03-so-sanh-engine-vong-2.md).

Các engine của vòng 2, mỗi thư viện một venv (macOS):

```bash
for ten in paddle mineru marker unstructured; do
  uv venv --python 3.12 .venvs/$ten
  uv pip install --python .venvs/$ten/bin/python -r eval/bench_$ten.lock
done
brew install tesseract pango
mkdir -p .venvs/tessdata
cp -R "$(brew --prefix)"/share/tessdata/{eng.traineddata,osd.traineddata,configs,tessconfigs} .venvs/tessdata/
curl -L -o .venvs/tessdata/vie.traineddata https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata
export MINERU_TELEMETRY_DISABLED=1
.venvs/mineru/bin/mineru-kit models download --tier standard --small-backend torch --vlm-engine llama-cpp
.venvs/mineru/bin/mineru-kit models download --tier basic --small-backend torch
```

Chạy riêng vài parser và gộp vào file kết quả sẵn có: `python -m eval.compare /tmp/ket_qua.json marker docling-tesseract`.

## Phép đo hiện có

- **Kiểm tra bằng chứng:** mọi chuỗi của câu `text` phải có trong file nguồn, đọc trực tiếp (pymupdf cho PDF, zip + XML cho Office), không qua parser của dự án.
- **Độ phủ khối (chỉ PDF):** tỷ lệ câu có đủ bằng chứng trong **một** khối đầu ra. Nó chẩn đoán parser có giữ các bằng chứng liền nhau hay không. Nó **không** phải hit rate, cũng không phải cận trên hay cận dưới của hit rate: chunker có thể gộp khối, hoặc tách bảng lớn.
- Độ phủ **thiên vị parser xuất khối to**, nên báo kèm số khối và độ dài khối.

Câu `table_row` đòi cả tên cột, vì một hàng số không kèm tên cột thì không diễn giải được. Câu `summary` đòi 4 từ mở đầu và 4 từ cuối của mỗi câu trong summary.

## So sánh parser PDF

Mỗi parser là một `Parser` trong `parsers.py` (tên, định dạng hỗ trợ, hàm parse). Khối của parser dự án là `Element`; của `pymupdf4llm` là đoạn markdown cách nhau bởi dòng trống (một code fence là một khối), đã bỏ ký hiệu markdown.

`pymupdf4llm` chạy ở **tiến trình riêng**: import nó làm đổi cài đặt toàn cục của `pymupdf` (bbox mỗi dòng thấp đi).

### Golden, 10 PDF

| Parser | `text` | `ocr` | Số khối | Trung vị / dài nhất (ký tự) |
|---|---|---|---|---|
| dự án, trước khi sửa | 25/34 | 0/17 | — | — |
| dự án, hiện tại | 34/34 | 0/17 | 55 | 33 / 270 |
| pymupdf4llm 2.2 | 32/34 | 1/17 | 60 | 36 / 232 |

### Sample, 2 PDF

| Parser | `text` | `vlm` | Số khối | Trung vị / dài nhất (ký tự) |
|---|---|---|---|---|
| dự án | 10/10 | 0/1 | 48 | 104 / 650 |
| pymupdf4llm 2.2 | 10/10 | 0/1 | 75 | 31 / 620 |

**Đọc kết quả cẩn thận:**

- Hai lỗi của parser dự án được sửa dựa trên chính các file golden này, nên 34/34 **không** nói gì về file mới. `pymupdf4llm` không được chỉnh theo bộ này và đạt gần ngang.
- Chênh lệch 34 và 32 **không** cho thấy parser dự án xử lý bảng tốt hơn. Hai câu `pymupdf4llm` trượt thuộc bảng của `gs_pdf_07`, mà **cả hai parser đều không nhận ra bảng này**. Parser dự án chỉ trúng vì gộp cả trang thành một đoạn 270 ký tự (thiên vị khối to).
- Với `gs_pdf_05`, parser dự án xuất bảng markdown, còn `pymupdf4llm` giữ các hàng trong một code fence. Luật bằng chứng không phân biệt được hai kết quả này.
- `ocr 1/17` của `pymupdf4llm` không phải OCR (không cài RapidOCR hay Tesseract). Đó là câu `summary` của `gs_pdf_07`: thư viện không cắt chữ theo mép trang nên đọc được phần cuối câu.

## Giới hạn

- Chỉ 10 PDF, đều hư cấu và sinh từ ít công cụ.
- Kiểm tra bằng chứng tìm từng chuỗi ở bất kỳ đâu trong file. Chuỗi ngắn như `9` dễ khớp ngẫu nhiên.
- Câu `ocr` và `vlm` chưa được kiểm tra tự động; chúng dựa vào manifest.
- Câu hỏi sinh theo mẫu, chưa phải câu người dùng thật sẽ hỏi.
- Số trong XLSX là giá trị thô (`0.6`, không phải `60%`).
- DOCX, XLSX, PPTX chưa có parser của dự án; độ phủ của thư viện xem trong báo cáo.

## Chỗ dataset lệch manifest

Xử lý trong `golden_builder.py`:

- `gs_xlsx_01`, `gs_xlsx_05`, `gs_xlsx_08`: câu `summary` không có trong file, nên bị loại.
- `gs_pdf_07`: lớp chữ ẩn đủ nội dung nhưng tràn quá mép trang. Trích mặc định của `pymupdf` (cả bộ kiểm tra bằng chứng lẫn parser dự án) cắt mất cuối câu, nên `summary` tạm gắn `ocr`.
- 5 file PPTX dùng chart gốc (`native_chart`): chart không lưu tên cột đầu, nên `table_row` không đòi tên cột đó.
