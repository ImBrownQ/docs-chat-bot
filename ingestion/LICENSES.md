# License của phần đọc tài liệu

| Thành phần | License |
|---|---|
| Docling (`docling`, `docling-core`, `docling-parse`, `docling-ibm-models`) | MIT |
| Model phân tích bố cục `docling-project/docling-layout-heron` | Apache-2.0 |
| Model `docling-project/docling-models` | CDLA-Permissive-2.0 và Apache-2.0 |
| Tesseract và dữ liệu `tessdata_best` (`vie`, `eng`) | Apache-2.0 |
| `pypdfium2` | BSD-3-Clause hoặc Apache-2.0 |
| `certifi`, `tqdm` | có phần MPL-2.0 (copyleft theo từng file) |

`tests/test_licenses.py` kiểm tra các gói trong `requirements.lock` không khai báo GPL hoặc AGPL. Test chỉ đọc khai báo ngắn trong metadata; gói không khai báo gì thì không được kiểm tra. Đây không phải tư vấn pháp lý.
