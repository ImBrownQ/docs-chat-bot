# docs-chat-bot

Chatbot hỏi đáp trên tài liệu (RAG), viết bằng Python.

## Cấu trúc thư mục

```
docs-chat-bot/
├── ingestion/   # parse, chunk, embed, lưu vào vector DB
├── retrieval/   # tìm kiếm (hybrid, rerank sau này)
├── generation/  # ghép prompt, gọi LLM
├── api/         # FastAPI
├── ui/          # Streamlit: app.py (điểm vào), views/, components/, services/, state/
├── eval/        # bộ câu hỏi mẫu + đáp án
├── data/        # tài liệu mẫu
└── specs/       # tài liệu đặc tả (project-structure.md)
```

| Thư mục | Vai trò |
|---|---|
| `ingestion/` | Đọc tài liệu, chia chunk, tạo embedding, lưu vào vector DB |
| `retrieval/` | Nhận câu hỏi, tìm chunk liên quan. Hybrid search và rerank thêm sau |
| `generation/` | Ghép prompt từ câu hỏi + chunk, gọi LLM, trả câu trả lời |
| `api/` | FastAPI expose pipeline qua HTTP |
| `ui/` | Giao diện chat Streamlit |
| `eval/` | Bộ câu hỏi mẫu + đáp án để đo chất lượng |
| `data/` | Tài liệu mẫu để thử nghiệm |

## Luồng xử lý

`data/` → `ingestion/` → vector DB → `retrieval/` → `generation/` → `ui/` (MVP gọi thẳng pipeline; `api/` để sau)

## Trạng thái

MVP chạy được hoàn toàn trên máy: nạp tài liệu (PDF, DOCX, PPTX, XLSX) bằng CLI, hỏi trên giao diện chat Streamlit, bot trả lời tiếng Việt kèm trích dẫn file / trang / heading. Giao diện v2 có hai trang Trợ lý / Tài liệu: thư viện tài liệu (tìm, lọc loại), tóm tắt một tài liệu, biểu đồ trong chat vẽ từ bảng trong nguồn. Đọc tài liệu: `ingestion/README.md`. License: `ingestion/LICENSES.md`. Bản đồ tính năng: `docs/feature-map.md`.

Đã có hội thoại nhiều lượt và lịch sử lưu bằng SQLite theo tài khoản demo được chọn thủ công. Chưa có: API (`api/`), đăng nhập/phân quyền thật.

## Chạy

Cần [Ollama](https://ollama.com) từ bản 0.31.0 (`gemma4:12b-mlx` yêu cầu) đang chạy (`ollama serve`) và đã tải model: `ollama pull bge-m3`, `ollama pull gemma4:12b-mlx`.

Cần Qdrant (kho vector) chạy bằng Docker: `docker compose up -d qdrant` (file `docker-compose.yml`; chỉ mở cổng `127.0.0.1:6333` cho máy này, dữ liệu ở `.qdrant/`, tắt gửi thống kê). Lần nạp đầu tải model BM25 `Qdrant/bm25` (vài MB) về `.venvs/fastembed/`, sau đó chạy không cần mạng. Biến môi trường: `QDRANT_URL` (mặc định `http://localhost:6333`), `COLLECTION_PREFIX` (mặc định rỗng: collection `chunks` và `files`).

Re-rank (xếp lại kết quả tìm kiếm bằng cross-encoder): mặc định bật, model `BAAI/bge-reranker-v2-m3-int8` (0,57 GB, tải về `.venvs/fastembed/` ở câu hỏi đầu tiên, sau đó không cần mạng; RAM khoảng 1,7 GB). Tắt bằng `RERANK_MODEL=` (rỗng).

```bash
source .venv/bin/activate
export TESSDATA_PREFIX=/thu/muc/tessdata          # xem mục Cài đặt
python -m ingestion.index                          # nạp cả data/ (hoặc: python -m ingestion.index <file|thư mục> ...); file không đổi được bỏ qua, --force để nạp lại hết, --kind để ép loại tài liệu
python -m generation.ask "Chính sách làm việc linh hoạt có hiệu lực từ ngày nào?"   # hỏi một câu ở terminal
streamlit run ui/app.py                            # giao diện chat: http://localhost:8501; chạy từ thư mục dự án để đọc .streamlit/config.toml (không gửi thống kê)
```

Kết quả nạp từng file lưu ở collection `files` trong Qdrant, kèm loại tài liệu (Hợp đồng / Pháp lý / Bảng giá / Khác — tự đoán theo tiêu đề, tên file, ép bằng `--kind` hoặc chọn khi tải lên); file đọc lỗi, không ra chữ hoặc có cảnh báo hiện ở đầu trang Tài liệu ("N tài liệu cần kiểm tra"), kèm chấm cạnh mục "Tài liệu" trên menu. Đổi Tesseract hoặc `vie.traineddata` thì chạy `--force` (khoá cache không bao gồm hai thứ này); kho cũ chưa có `kind` thì nạp lại bằng `--force` để có loại.

Mỗi câu hỏi (UI và CLI) và mỗi lần bấm "Hữu ích"/"Chưa đúng" được ghi vào `logs/qa.jsonl` (gitignore; đổi chỗ bằng biến môi trường `QA_LOG_PATH`).

Lịch sử hội thoại lưu trong `logs/conversations.sqlite3` (gitignore; đổi chỗ bằng `CONVERSATION_DB_PATH`). Sidebar cho chọn tài khoản demo thủ công, tạo/chuyển/đổi tên/tìm/xoá mềm hội thoại và khôi phục câu trả lời, snapshot nguồn, rating, biểu đồ sau restart. Đây không phải đăng nhập bảo mật; mọi tài khoản vẫn dùng chung kho tài liệu. Cấu hình danh sách tài khoản bằng `CONVERSATION_DEMO_USERS`, ví dụ:

```bash
export CONVERSATION_DEMO_USERS='[{"user_id":"demo-an","display_name":"Nguyễn Văn An"},{"user_id":"demo-binh","display_name":"Trần Thị Bình"}]'
```

Câu hỏi tiếp theo được viết lại theo tối đa 5 lượt gần nhất trước khi tìm tài liệu; chỉ các chunk tìm được ở lượt hiện tại được dùng làm nguồn trả lời.

Embedding và chat gọi Ollama qua LangChain (`langchain-ollama`); tìm kiếm là một retriever LangChain (`retrieval/retriever.py`) dùng `QdrantVectorStore` (`langchain-qdrant`) tìm hybrid: vector ngữ nghĩa + từ khoá BM25 (giữ dấu tiếng Việt), trộn bằng RRF. LangChain chỉ gửi trace lên LangSmith khi đặt một trong các biến `LANGSMITH_TRACING`, `LANGSMITH_TRACING_V2`, `LANGCHAIN_TRACING`, `LANGCHAIN_TRACING_V2` thành `true`; dự án không đặt biến nào, nên không có dữ liệu nào rời máy.

## Lint và kiểm tra kiểu

```bash
source .venv/bin/activate
ruff check .                                    # lint (cấu hình trong pyproject.toml)
ty check ingestion retrieval generation ui conversations   # kiểm tra kiểu; cần dependency đã cài (requirements.lock)
```

CI chạy `ruff check .`, `python -m unittest discover -s tests` và `ty check` trên mỗi pull request; cấu hình ở `.github/workflows/ci.yml`.

## Test

```bash
python -m unittest discover -s tests              # unit + giao diện (AppTest), không cần Ollama, Docker hay mạng (Qdrant chạy trong RAM)
RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v   # kho trên Qdrant thật + BM25 thật; cần docker compose up -d qdrant
python -m playwright install chromium             # một lần: tải Chromium (~100 MB); gói playwright đã có trong requirements.lock
RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload -v    # E2E: app thật trên Chromium; cần Ollama, Qdrant, kho đã nạp và TESSDATA_PREFIX (test tải lên đọc DOCX)
RUN_E2E=1 python -m unittest tests.test_e2e_conversations -v            # E2E hội thoại: hai browser context, restart, snapshot/rating/chart; DB/log/upload tạm
python -m eval.answers --limit 20                 # đo chất lượng trả lời (bỏ --limit: 231 câu, ~30 phút); cần Ollama và kho đã nạp
python -m eval.retrieval                          # chỉ đo tìm kiếm (220 câu, vài phút, không gọi model chat); --compare <file> để so lần trước
python -m eval.routing                            # đo phân loại phản hồi/xã giao: 196 câu tự soạn + 248 câu eval (~2–4 phút); cần Ollama; exit 1 nếu không đạt ngưỡng
python -m eval.challenge [--limit N] [--questions file.json] [--no-judge]   # đo hội thoại nhiều lượt (30 ca, có qwen chấm); cần Ollama, kho đã nạp; exit 1 nếu không đạt ngưỡng
python -m eval.challenge_judge_check [--half development|test] [--limit N] [--report file.jsonl] [--labels file.json]   # đo LLM chấm của eval.challenge so với nhãn đọc tay (115 câu trả lời); chỉ cần Ollama; ngưỡng tính riêng từng nửa: exit 1 nếu một nửa khớp dưới 95% (gave_in), dưới 90% (addressed) hoặc bỏ sót một câu gave_in
python -m eval.rescore eval/reports/answers-<…>.jsonl --judge   # chấm lại báo cáo cũ; --judge: qwen3.8:27b-mlx chấm câu note/summary
```

## Cài đặt

Python 3.13 (đúng phiên bản này, vì lock chỉ được kiểm cho 3.13) và Tesseract 5 với dữ liệu `vie`, `eng`, `osd`.

### macOS

```bash
brew install tesseract
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
pip install -e . --no-deps
```

Tải [`vie.traineddata`](https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata) vào một thư mục có sẵn `eng.traineddata`, `osd.traineddata`, `configs`, `tessconfigs` (chép từ `$(brew --prefix)/share/tessdata`), rồi `export TESSDATA_PREFIX=/thu/muc/do`.

### Windows (chưa được chạy thử)

1. Cài Python 3.13.
2. Cài Tesseract bản của [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki), thêm thư mục chứa `tesseract.exe` vào `PATH`.
3. Chép [`vie.traineddata`](https://github.com/tesseract-ocr/tessdata_best/raw/main/vie.traineddata) (`tessdata_best`) vào thư mục `tessdata` của Tesseract (thư mục phải có cả `eng.traineddata`, `osd.traineddata`), đặt biến môi trường `TESSDATA_PREFIX` trỏ tới thư mục đó.
4. `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements.lock`, `pip install -e . --no-deps`.
`requirements.lock` được tạo trên macOS; hai dòng cuối (`colorama`, `pywin32`, chỉ cho Windows) được thêm tay, phải thêm lại sau mỗi lần `pip freeze`.
5. Lần chạy đầu Docling tải model từ Hugging Face. Máy không có mạng: trên máy có mạng chạy `docling-tools models download -o <thư mục>`, chép thư mục sang và đặt `DOCLING_ARTIFACTS_PATH` trỏ tới nó.

### Kiểm tra trên máy Windows

- [ ] `python -m unittest discover -s tests` xanh.
- [ ] `python -m ingestion.documents.parser <file>` cho một file mỗi định dạng PDF, DOCX, PPTX, XLSX.
- [ ] Một PDF scan tiếng Việt ra chữ có dấu.
- [ ] Một đường dẫn có dấu tiếng Việt và khoảng trắng đọc được.
