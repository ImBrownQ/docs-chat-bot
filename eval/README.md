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

Đáp án neo vào chuỗi bằng chứng, không neo vào ID chunk, nên không phụ thuộc parser hay chunker. `evidence` là chuỗi phải nằm trong đoạn tìm được (có nhãn cột); `answer_evidence` là chuỗi câu trả lời phải có (chỉ giá trị được hỏi; trống với câu `note`/`summary`). So khớp: chuẩn hóa NFC và khoảng trắng, bỏ dấu phân cách nghìn, khớp nguyên token.

## File

- `golden_questions.json`: sinh từ `data/golden_enterprise/manifest.json` (đừng sửa tay).
- `sample_questions.json`: viết tay cho 2 PDF mẫu trong `data/`.
- `out_of_scope_questions.json`: viết tay, câu không có trong tài liệu (`kind: out_of_scope`); đúng khi bot trả lời "không tìm thấy". Chỉ `eval.answers` dùng.
- `contract_questions.json`: viết tay cho 3 hợp đồng thuê mẫu (A-1205, B-0803, C-1502) trong `data/hop_dong_thue/`; câu lấy giá trị (`kind: contract`, một câu `table_row`) và 1 câu `out_of_scope` cho khoản phí quản lý không có trong hợp đồng B-0803. Kiểm tra bằng chứng bằng `tests/test_contract_questions.py` (bỏ qua kiểm tra file khi chưa có dữ liệu local). Chạy: `python -m eval.answers --questions eval/contract_questions.json`.

Dataset không được commit; chép vào `data/` trước khi chạy. Ba hợp đồng mẫu trong `data/hop_dong_thue/` được tạo bằng python-docx, chỉ có trên máy, không nằm trong git.

## Chạy

```bash
export TESSDATA_PREFIX=/thu/muc/tessdata   # nơi có vie.traineddata
python -m eval.run          # kiểm tra bằng chứng và đo parser của dự án
python -m eval.run build    # sinh lại golden_questions.json rồi đo
python -m unittest discover -s tests
python -m eval.compare /tmp/ket_qua.json    # so thêm MarkItDown, Docling (cần bench venv)
python -m eval.answers --limit 20           # đo câu trả lời bằng pipeline thật (cần Ollama, kho đã nạp)
python -m eval.retrieval                    # chỉ đo tìm kiếm, không gọi model chat
python -m eval.rescore <answers-….jsonl> --judge   # chấm lại báo cáo cũ; --judge thêm LLM chấm note/summary
```

MarkItDown và Docling chỉ dùng để so sánh, không phải dependency của dự án, nên cài ở venv riêng:

```bash
python3 -m venv .venvs/bench
.venvs/bench/bin/pip install -r eval/bench_requirements.lock    # Linux: dùng bench_requirements.txt, vì lock tạo trên macOS
```

`bench_requirements.txt` liệt kê thư viện chọn trực tiếp, `bench_requirements.lock` khóa toàn bộ.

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

- **Kiểm tra bằng chứng:** mọi chuỗi của câu `text` phải có trong file nguồn, đọc trực tiếp (pypdfium2 cho PDF, zip + XML cho Office), không qua parser của dự án.
- **Độ phủ khối:** tỷ lệ câu có đủ bằng chứng trong **một** khối đầu ra. Nó chẩn đoán parser có giữ các bằng chứng liền nhau hay không. Nó **không** phải hit rate, cũng không phải cận trên hay cận dưới của hit rate: chunker có thể gộp khối, hoặc tách bảng lớn.
- Độ phủ **thiên vị parser xuất khối to**, nên báo kèm số khối và độ dài khối.

Câu `table_row` đòi cả tên cột, vì một hàng số không kèm tên cột thì không diễn giải được. Câu `summary` đòi 4 từ mở đầu và 4 từ cuối của mỗi câu trong summary.

## Kết quả của parser dự án (`ingestion`: Docling + Tesseract)

Mỗi parser là một `Parser` trong `parsers.py` (tên, định dạng hỗ trợ, hàm parse). Khối của parser dự án là `Element`.

| Bộ | `text` | `ocr` / `vlm` |
|---|---|---|
| Golden, Office | 150/153 | `ocr` 0/6 (chưa OCR ảnh trong file Office) |
| Golden, PDF | 30/34 | `ocr` 9/17 |
| Sample, 2 PDF | 10/10 | `vlm` 0/1 |

Đo trên macOS với bộ dữ liệu hư cấu; chưa đo trên Windows và chưa có file thật.

## Giới hạn

- Mỗi định dạng chỉ 10 file, đều hư cấu và sinh từ ít công cụ.
- Kiểm tra bằng chứng tìm từng chuỗi ở bất kỳ đâu trong file. Chuỗi ngắn như `9` dễ khớp ngẫu nhiên.
- Câu `ocr` và `vlm` chưa được kiểm tra tự động; chúng dựa vào manifest.
- Câu hỏi sinh theo mẫu, chưa phải câu người dùng thật sẽ hỏi.
- Số trong XLSX là giá trị thô (`0.6`, không phải `60%`).

## Chỗ dataset lệch manifest

Xử lý trong `golden_builder.py`:

- `gs_xlsx_01`, `gs_xlsx_05`, `gs_xlsx_08`: câu `summary` không có trong file, nên bị loại.
- `gs_pdf_07`: lớp chữ ẩn đủ nội dung nhưng tràn quá mép trang. Trích mặc định cắt mất cuối câu, nên `summary` tạm gắn `ocr`.
- 5 file PPTX dùng chart gốc (`native_chart`): chart không lưu tên cột đầu, nên `table_row` không đòi tên cột đó.
