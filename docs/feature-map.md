# Feature map

Mục lục: tính năng → file, test, hợp đồng. Đọc khi việc chạm nhiều file hoặc chưa rõ code thuộc tính năng nào; sau đó dùng path/symbol ở đây làm query cho `codegraph_explore` để lấy source. Chỉ ghi file có trong git. Thêm, xoá hay đổi tên file thì cập nhật map (`tests/test_feature_map.py` sẽ báo nếu quên).

## Đọc tài liệu

Đọc PDF, DOCX, PPTX, XLSX bằng Docling + Tesseract, xuất IR dùng chung cho các bước sau. Trạng thái: xong. Handoff: `docs/handoff/2026-12-03-docling-tesseract-ingestion.md`. Chi tiết: `ingestion/README.md`.

- Điểm vào: `parse_document(path, converter)` và `build_converter()`; CLI `python -m ingestion.documents.parser [file ...]`.
- Hợp đồng với bước sau: `ParsedDocument` (`source`, `title`, `page_count`, `elements`, `empty_pages`, `warnings`; `title` do `document_title`: heading đầu tiên → với `.xlsx`, `spreadsheet_title` (ô gộp phủ hết dòng đầu của bảng đầu; hoặc nhãn duy nhất trước bảng dữ liệu đầu, cùng sheet và phủ đúng các cột của bảng) → tên file) chứa danh sách `Element`; mọi lỗi (đầu vào, convert, kiểm trang, thiếu Tesseract/dữ liệu ngôn ngữ) raise `ParseError`.

| File | Việc |
|---|---|
| `ingestion/models.py` | IR: `Element`, `ParsedDocument`, `ParseError`; `Chunk` cho chunking |
| `ingestion/documents/parser.py` | Luồng chính: kiểm đầu vào → convert → elements → trang trống/rác → warnings |
| `ingestion/documents/converter.py` | Tạo Docling converter, kiểm Tesseract và dữ liệu `vie`/`eng`/`osd` |
| `ingestion/documents/elements.py` | Docling document → danh sách `Element` (loại, text, bảng, chú thích, vị trí, heading) |
| `ingestion/documents/file_type.py` | Nhận diện định dạng theo nội dung, báo lỗi đuôi sai / file có mật khẩu |
| `ingestion/documents/pages.py` | Tìm trang PDF không trắng nhưng mất chữ hoặc chữ rác |
| `ingestion/documents/diagnostics.py` | Gom cảnh báo của Docling vào `warnings` |

Test: `tests/test_document_parser.py`, `tests/test_converter.py`, `tests/test_elements.py`, `tests/test_file_type.py`, `tests/test_pages.py`, `tests/test_diagnostics.py`.

## Eval câu hỏi vàng

Bộ câu hỏi kèm chuỗi bằng chứng; kiểm bằng chứng có trong tài liệu gốc, rồi đo parser của dự án giữ được bao nhiêu bằng chứng trong cùng một đơn vị. Trạng thái: chạy được. Chi tiết: `eval/README.md`.

- Điểm vào: `python -m eval.run` (`build` để sinh lại câu hỏi).
- Hợp đồng: `Question` (`eval/question.py`); parser nào cũng trả `ParseOutput` (`eval/parsers.py`).

| File | Việc |
|---|---|
| `eval/run.py` | CLI: sinh/đọc câu hỏi, kiểm bằng chứng, in độ phủ |
| `eval/question.py` | `Question`, đọc/ghi file JSON câu hỏi; `DATA_DIRECTORY`, `GOLDEN_QUESTIONS`, `SAMPLE_QUESTIONS` dùng chung |
| `eval/golden_builder.py` | Sinh câu hỏi vàng từ manifest dataset |
| `eval/validation.py` | Kiểm bằng chứng có trong text gốc của tài liệu |
| `eval/reference_text.py` | Đọc text gốc DOCX/PPTX/XLSX/PDF độc lập với parser |
| `eval/element_coverage.py` | Đo câu hỏi có đủ bằng chứng trong một đơn vị |
| `eval/parsers.py` | Bọc các parser về chung `ParseOutput`; parser ngoài chạy qua `eval/library_worker.py` |
| `eval/markdown_units.py` | Tách markdown thành đơn vị, bỏ định dạng, thống kê đơn vị (`unit_stats`) |
| `eval/text_match.py` | Chuẩn hoá và so khớp bằng chứng (dùng `ingestion/text_cleaning.py`) |
| `eval/report.py` | Bảng độ phủ |
| `eval/golden_questions.json` | Câu hỏi vàng, sinh tự động (đừng sửa tay) |
| `eval/sample_questions.json` | Câu hỏi viết tay cho 2 PDF mẫu |

Test: `tests/test_golden_builder.py`, `tests/test_validation.py`, `tests/test_reference_text.py`, `tests/test_element_coverage.py`, `tests/test_parsers.py`, `tests/test_markdown_units.py`, `tests/test_text_match.py`.

## Eval chất lượng trả lời

Chạy pipeline thật (search → LLM) trên câu hỏi vàng + câu mẫu + câu ngoài tài liệu, chấm bằng so khớp chuỗi; LLM chấm thêm câu `note`/`summary` khi chấm lại với `--judge`. Đo riêng tìm kiếm không cần model chat. Trạng thái: chạy được. Handoff: `docs/handoff/2026-12-17-answer-eval.md`, `docs/handoff/2026-12-21-eval-scoring.md`.

- Điểm vào: `python -m eval.answers [--limit N] [--questions file.json ...]` (cần Ollama, kho đã nạp). Kết quả từng câu: `eval/reports/answers-<thời điểm>.jsonl` (gitignore); bảng tổng hợp in ra terminal.
- `python -m eval.rescore <answers-….jsonl> [--judge] [--questions file.json ...]`: chấm lại báo cáo cũ bằng cách chấm hiện tại, không gọi model chat; ghi `<tên>-rescored.jsonl`. `--judge` gọi `JUDGE_MODEL` (mặc định `qwen3.8:27b-mlx`) cho câu `note`/`summary`.
- `python -m eval.retrieval [--compare retrieval-….jsonl] [--limit N]`: chỉ tìm kiếm (cần Ollama embed + Qdrant), 220 câu có bằng chứng; ghi `eval/reports/retrieval-<thời điểm>.jsonl` (`id`, `kind`, `requires`, `retrieved`, `chunk_ids`); `--compare` in câu thêm/mất và số câu đổi top-5.
- Hợp đồng: `Answer.chunks` (`generation/answer.py`) giữ mọi chunk đã tìm, kể cả không được trích. Số đo từng câu (so khớp bỏ qua hoa/thường): `retrieved` (top-k chứa đủ bằng chứng), `answer_evidence` (tỉ lệ chuỗi `Question.answer_evidence` có trong câu trả lời, không có thì dùng `evidence`; bỏ dấu chấm cuối của chuỗi), `answer_correct` (cột "đủ bằng chứng": đủ 100%; câu `out_of_scope` thì là ra "không tìm thấy"), `judge_correct` (chỉ `eval.rescore --judge` điền, câu `note`/`summary`), `cited_right_source` (trích `data/<source>`), `cited` (`None` khi "không tìm thấy"), `not_found`, `seconds`, `error`; số đo không áp dụng là `None`, không tính vào tỉ lệ. `Question.answer_evidence`: câu bảng là các giá trị được hỏi (`row[1:]`, không có nhãn cột), câu mã là chính mã, `note`/`summary` để trống (so khớp chuỗi không chấm được câu diễn đạt lại; xem `judge_correct`). `retrieved` vẫn dùng `evidence` (có nhãn cột). "Không tìm thấy" nhận theo `says_not_found` (`generation/answer.py`). Lỗi có `hint` (Ollama tắt, thiếu model, kho rỗng) dừng cả lần chạy; lỗi khác (timeout, Ollama 500) chỉ hỏng câu đó.

| File | Việc |
|---|---|
| `eval/answers.py` | CLI: đọc câu hỏi, gọi `answer_question` từng câu, ghi JSONL, in bảng |
| `eval/answer_metrics.py` | `measure`, `failed_row`, `evidence_share`, `OUT_OF_SCOPE` |
| `eval/answer_summary.py` | Bảng theo nhóm (`requires`, `kind`), bảng chéo tìm ra × đúng, bảng LLM chấm (`judge_lines`) |
| `eval/rescore.py` | CLI: chấm lại báo cáo cũ (`rescore_rows`), LLM chấm (`judge_rows`); `read_report`/`write_report` dùng chung |
| `eval/judge.py` | LLM chấm: `Verdict`, `judge_answer`, `JUDGE_MODEL`, `JUDGED_KINDS` |
| `eval/retrieval.py` | CLI: đo riêng tìm kiếm (`measure_all`), bảng (`retrieval_lines`), so hai lần chạy (`compare_lines`) |
| `eval/out_of_scope_questions.json` | 10 câu không có trong tài liệu (`kind: out_of_scope`, `evidence` rỗng) |

Test: `tests/test_answer_metrics.py`, `tests/test_answer_summary.py`, `tests/test_answers.py`, `tests/test_rescore.py`, `tests/test_retrieval.py` (chat/embedder/model chấm giả, Qdrant trong RAM).

## Eval so sánh parser

Chạy nhiều parser (dự án, Docling biến thể, MarkItDown, Marker, MinerU, Paddle, Unstructured) trên cùng bộ câu hỏi, lưu kết quả thô và in bảng so sánh. Dùng lại từ mục trên: `eval/parsers.py`, `eval/element_coverage.py`, `eval/run.py`, `eval/question.py`, `eval/markdown_units.py`, `eval/text_match.py`; sửa các file đó thì chạy cả test của mục này.

- Điểm vào: `python -m eval.compare <raw_output.json> [parser ...]`.
- Parser ngoài chạy trong venv riêng (`.venvs/`, không có trong git) qua `python -m eval.library_worker`.

| File | Việc |
|---|---|
| `eval/compare.py` | CLI: chọn parser, chạy, lưu/đọc kết quả thô, in bảng |
| `eval/summary.py` | Bảng tổng hợp theo định dạng, loại câu hỏi, câu trượt, chi phí |
| `eval/diagnosis.py` | Phân loại lý do câu trượt |
| `eval/library_worker.py` | Chạy một thư viện parser trong process riêng |
| `eval/engine_loaders.py` | Bọc Marker, MinerU, Paddle, Unstructured (chỉ `library_worker` dùng) |
| `eval/docling_setup.py` | Cấu hình Docling + OCR tiếng Việt cho bench (chỉ `library_worker` dùng) |
| `eval/bench_requirements.txt` | Dependency của venv bench |
| `eval/bench_requirements.lock` | Lock venv bench chung |
| `eval/bench_marker.lock` | Lock venv Marker |
| `eval/bench_mineru.lock` | Lock venv MinerU |
| `eval/bench_paddle.lock` | Lock venv Paddle |
| `eval/bench_unstructured.lock` | Lock venv Unstructured |

Test: `tests/test_compare.py`, `tests/test_summary.py`, `tests/test_diagnosis.py`, `tests/test_library_worker.py`, `tests/test_engine_loaders.py`.

## Chunking, index, hỏi đáp

Gom `Element` thành `Chunk` theo heading, rồi embed, lưu Qdrant, tìm và trả lời có trích dẫn. Trạng thái: chunking, embedding, lưu Qdrant (Phase 2, trước đó LanceDB), CLI nạp tài liệu, retrieval, generation (CLI hỏi) xong; UI ở mục "Giao diện chat". Plan: `docs/superpowers/plans/2026-12-04-mvp-rag-local.md`.

- Điểm vào: `python -m generation.ask "câu hỏi"` (mã thoát 0 trả lời, 1 kho rỗng/Ollama/Qdrant lỗi, 2 thiếu câu hỏi), `answer_question(question, retriever, chat)`, `python -m ingestion.index [--force] [file|thư mục ...]` (mặc định `data/` của dự án; mã thoát 0 xong, 1 Ollama/Qdrant lỗi, 2 có file lỗi; file không đổi được bỏ qua, `--force` nạp lại hết), `chunk_document(document, max_chars)`, `embedding_text(chunk)`, `embed_in_batches(build_embedder(), texts)`, `ChunkRetriever(table=..., embedder=..., top_k=5)`, `open_chunks(build_client(), build_sparse_embedder())`, `open_files(client)`, `replace_source(table, chunks, vectors)`. Qdrant chạy bằng `docker compose up -d qdrant` (`docker-compose.yml`, image `qdrant/qdrant:v1.15.5`, cổng `127.0.0.1:6333`, dữ liệu ở `.qdrant/`).
- Hợp đồng: `Chunk` (`chunk_id`, `source`, `title`, `heading_path`, `text`, `pages`, `element_kinds`) trong `ingestion/models.py`. Heading không nằm trong `text`; bảng luôn là chunk riêng, bảng dài tách theo hàng và lặp header; `embedding_text` thêm tên tài liệu và đường heading lên đầu. Gọi Ollama qua LangChain (`langchain-ollama`): `build_embedder()` trả `OllamaEmbeddings`, `build_chat()` trả `ChatOllama`; nơi gọi dùng interface của LangChain (`embed_query`, `embed_documents`, `invoke`). `embed_in_batches` trả mỗi text một vector 1024 số (`bge-m3`, độ dài 1), đúng thứ tự, gửi theo lô 32 (`embed_documents` tự nó không chia lô); lỗi của thư viện `ollama` đổi thành `OllamaError` có cách sửa bằng `ollama_errors(model)` ở ba chỗ gọi model (embed khi nạp, embed câu hỏi trong `ChunkRetriever`, chat trong `answer_question`). Collection Qdrant `<COLLECTION_PREFIX>chunks`: mỗi chunk một điểm, id `uuid5` của `chunk_id`, vector dense `dense` (1024, cosine, từ `embedding_text`) + vector sparse `sparse` (BM25, `modifier=IDF`, từ `chunk.text` qua `FastEmbedSparse("Qdrant/bm25")`, model lưu ở `.venvs/fastembed/`), payload `{"page_content": text, "metadata": {chunk_id, source, title, heading_path, pages, element_kinds}}` (định dạng `QdrantVectorStore` đọc), payload index keyword `metadata.source`. `open_chunks`/`open_files` không gọi server; collection được tạo ở lần ghi đầu, đọc khi chưa có collection coi như rỗng. `replace_source` kiểm số vector và số chiều **trước** khi ghi, upsert điểm mới rồi xoá điểm cũ cùng `source` không còn trong bản mới (UI không bao giờ thấy file trống); `payload_to_chunk`/`metadata_to_chunk` đổi về `Chunk`. Mọi lỗi Qdrant qua `qdrant_errors()` thành `QdrantError`. `source` do `source_name` chuẩn hoá: tương đối so với thư mục dự án (`data/x.pdf`), tuyệt đối nếu nằm ngoài. File lỗi parse hoặc ra 0 chunk: in `!!!`, giữ nguyên điểm cũ. Collection `<COLLECTION_PREFIX>files` (không có vector, `ingestion/file_status.py`): mỗi `source` một điểm (id `uuid5` của `source`) có payload `FileStatus` (`status` `ok`/`warning`/`parse_error`/`no_text`, `reason`, `warnings`, `chunk_count`, `in_store`, `content_hash`, `pipeline_key`, `indexed_at`), ghi **sau** `replace_source` bằng `upsert` (một lần ghi). Bỏ qua file khi hàng có `status` `ok`/`warning`, trùng `content_hash` (sha256 nội dung, rỗng thì không bao giờ khớp) + `pipeline_key` (sha256 đường dẫn + mã nguồn `ingestion/documents/*.py`, `ingestion/chunking.py`, `ingestion/embedding.py`, `ingestion/models.py`, `ingestion/text_cleaning.py`, `ingestion/store.py` + phiên bản `docling`, `docling-core`, `docling-parse`, `docling-ibm-models`, `pypdfium2`, `langchain-ollama`, `ollama`, `fastembed` + digest model embed từ Ollama `/api/tags` + `EMBED_MODEL`/`EMBED_DIMENSIONS` + `SPARSE_MODEL`) **và** collection `chunks` còn điểm của file; lỗi không bao giờ được cache. Không nằm trong khoá: Tesseract, `vie.traineddata`, trọng số model trong cache Hugging Face (dùng `--force`). `ChunkRetriever` (`BaseRetriever`) tìm hai nhánh riêng qua hai `QdrantVectorStore` (`RetrievalMode.DENSE` và `SPARSE`, `validate_collection_config=False`), mỗi nhánh `top_k` ứng viên, rồi trộn phía client bằng `reciprocal_rank_fusion` (`RRF_K = 60`, như LanceDB cũ; hoà điểm giữ thứ tự nhánh dense). Không dùng RRF có sẵn của Qdrant 1.15 vì k = 2 cố định: 175/220 câu tìm ra so với 182/220; kho rỗng raise `EmptyIndexError` trước khi gọi embedder; lỗi Ollama → `OllamaError`, lỗi Qdrant → `QdrantError`. `ServiceError` (`OllamaError`, `QdrantError`) và `EmptyIndexError`: `str(error)` hiện cho người dùng, không chứa lệnh; lệnh sửa ở `error.hint`, chỉ CLI in (`Cách sửa: …`). `ChunkRetriever` trả `Document(page_content=chunk.text, metadata=<các trường khác của Chunk, giá trị thường> + `_id`, `_collection_name`)`; `chunk_to_document`/`document_to_chunk` đổi hai chiều; `EmptyIndexError` đi xuyên `retriever.invoke` giữ đúng kiểu. `answer_question` nhận retriever LangChain bất kỳ có document dạng trên, trả `Answer(text, citations, cited, not_found)`: `citations` là tuple `(n, Chunk)` giữ đúng số `[n]` của model, bỏ số ngoài khoảng; `cited` = có trích dẫn hợp lệ hoặc `not_found`; câu trả lời chứa câu `NOT_FOUND` (không phân biệt hoa/thường, dấu chấm cuối tuỳ ý: `says_not_found`) thì `text` chỉ còn đúng câu đó, `citations = ()`. Chat gửi `think: false`, `num_ctx: 8192`, `temperature: 0`, `keep_alive: "10m"`, timeout 300 s; `ChatOllama` gửi `stream: true` rồi tự ghép (câu trả lời như `stream: false`).

| File | Việc |
|---|---|
| `ingestion/chunking.py` | `ParsedDocument` → `list[Chunk]`, tách bảng dài, text để embed |
| `ingestion/errors.py` | `ServiceError(message, hint)`: lớp cha của `OllamaError`, `QdrantError`; entry point bắt lớp này |
| `ingestion/qdrant.py` | `build_client(url, transport)` (`QdrantClient`), `QdrantError`, `qdrant_errors()` (`ResponseHandlingException` có `httpx.ConnectError` → "Không kết nối được Qdrant." + `hint` `docker compose up -d qdrant`; lỗi mạng khác, `UnexpectedResponse` → `QdrantError` không `hint`) |
| `ingestion/ollama.py` | Dùng chung cho embed và chat: `OllamaError(ServiceError)`, `ollama_client()`, `REQUEST_TIMEOUT`, `ollama_errors(model)` (lỗi kết nối / thiếu model / lỗi khác của thư viện `ollama` → `OllamaError`), `model_digest` (`/api/tags`, tên không tag = `:latest`) |
| `ingestion/embedding.py` | `build_embedder` (`OllamaEmbeddings`), `embed_in_batches` (lô 32, lỗi → `OllamaError`) |
| `ingestion/index.py` | CLI nạp: `find_documents`, `source_name`, `index_file` (parse → chunk → embed → `replace_source`), `index_and_record` (cache, ghi `files`), `status_of`, `run` (lỗi từng file đi tiếp, `OllamaError` dừng), `--force` |
| `ingestion/store.py` | `Collection(client, name, sparse_embedder, dimensions)`, `open_chunks`, `point_id`, `replace_source` (dense + BM25), `chunk_payload`, `payload_to_chunk`, `metadata_to_chunk`, `count_rows`, `list_titles` ({source: title}), `list_sources`, `has_source`, `exists` |
| `ingestion/file_status.py` | Collection `files`: `FileStatus`, `open_files`, `save_status`, `load_statuses`, `find_status`, `cached_status`, `files_to_check` |
| `ingestion/fingerprint.py` | `content_hash`, `pipeline_files`, `pipeline_key` |
| `retrieval/retriever.py` | `ChunkRetriever` (`BaseRetriever`, hai nhánh `QdrantVectorStore` + `reciprocal_rank_fusion`; `filter_by_document=True` gộp thêm hai nhánh lọc theo file mà `quoted_source` chọn (lọc mềm), đọc title bằng `list_titles`), `RRF_K`, `EmptyIndexError`, `TOP_K`, `chunk_to_document`, `document_to_chunk` |
| `retrieval/document_filter.py` | `quoted_source(question, titles)`: chữ trong ngoặc (`'…'`, `‘…’`, `“…”`, `"…"`) khớp đúng title hoặc tên file (`clean_text`, không phân biệt hoa/thường) của đúng **một** file → file đó; không khớp, title trùng nhiều file, hoặc câu nêu nhiều file → `None` (tìm mọi file) |
| `retrieval/rerank.py` | `build_retriever(table, embedder)` (mọi entry point dùng; bật lọc theo tài liệu): `RERANK_MODEL` rỗng → `ChunkRetriever`; có model → `RerankRetriever` lấy `RERANK_CANDIDATES` ứng viên, cross-encoder `fastembed` chấm `embedding_text` (tên tài liệu + heading + chữ), giữ `TOP_K`. `load_reranker` (nạp một lần mỗi process), `RerankError` (`ServiceError`, `hint` tắt bằng `RERANK_MODEL=`) |
| `generation/prompt.py` | `SYSTEM_PROMPT`, `NOT_FOUND`, `build_messages` (system + chunk đánh số `[n] (nhãn)` + câu hỏi cuối) |
| `generation/citations.py` | `source_label` (file · trang · heading), `cited_numbers`, `cited_chunks`, `excerpt` (đầu chunk trên một dòng; CLI và UI dùng) |
| `generation/ollama_chat.py` | `build_chat` (`ChatOllama`: `reasoning=False`, `num_ctx`, `temperature`, `keep_alive`) |
| `generation/answer.py` | `Answer` (kèm `chunks`: mọi chunk đã tìm), `answer_question(question, retriever, chat, mode=ANSWER_MODE)`: `simple` (retriever → prompt → chat → trích dẫn) hoặc `graph` (`search_with_grading`, rồi model trả lời trên các đoạn đó); mode lạ → `ServiceError`; `answer_from_documents` |
| `generation/graph.py` | LangGraph `StateGraph` `retrieve → grade → (rewrite → retrieve)`, tối đa `MAX_REWRITES = 1`; `grade` chỉ quyết định tìm lại, không bỏ đoạn; lần tìm sau gộp với lần đầu bằng RRF; lỗi định dạng của chấm → coi là liên quan; `search_with_grading` |
| `generation/ask.py` | CLI hỏi một câu: câu trả lời, nguồn, cảnh báo thiếu trích dẫn, lỗi kèm `Cách sửa`; ghi log hỏi đáp (`channel` `cli`) |
| `generation/qa_log.py` | Log hỏi đáp JSONL (chỉ ghi thêm): `answer_record` (câu hỏi, trả lời/lỗi, trích dẫn không kèm `text`, `id`), `rating_record` (`up`/`down`/`None`, cùng `id`), `append_record` (ghi lỗi thì log, không raise). UI và CLI dùng |
| `ingestion/settings.py` | Cấu hình chung: `OLLAMA_URL` (biến môi trường), `EMBED_MODEL`, `CHAT_MODEL` (biến môi trường, mặc định `qwen3.5:9b-mlx`), `PROJECT_ROOT`, `UPLOAD_FOLDER`, `QDRANT_URL`, `COLLECTION_PREFIX` (biến môi trường), `SPARSE_MODEL`, `SPARSE_CACHE`, `EMBED_DIMENSIONS`, `QA_LOG_PATH` (biến môi trường, mặc định `<dự án>/logs/qa.jsonl`, gitignore) |

Test: `tests/test_chunking.py`, `tests/test_embedding.py` (Ollama giả bằng `httpx.MockTransport`), `tests/test_store.py` (Qdrant trong RAM), `tests/test_index.py` (converter, embedder giả; Qdrant trong RAM; cache, collection `files`), `tests/test_file_status.py`, `tests/test_fingerprint.py`, `tests/test_ollama.py` (`httpx.MockTransport`), `tests/test_qdrant.py` (`QdrantClient` thật qua `httpx.MockTransport`), `tests/test_qdrant_live.py` (server Qdrant thật + BM25 thật, collection prefix ngẫu nhiên; chỉ chạy khi `RUN_QDRANT=1`), `tests/test_settings.py`, `tests/test_retriever.py` (Qdrant trong RAM, embedder giả), `tests/test_document_filter.py` (chọn file theo tên trong ngoặc; tìm có lọc trên Qdrant trong RAM), `tests/test_rerank.py` (cross-encoder giả ghi lại đoạn được chấm; lỗi tải model qua `fastembed` thật với cache trống, không mạng; model thật chỉ khi `RUN_RERANK=1`), `tests/test_citations.py`, `tests/test_prompt.py`, `tests/test_ollama_chat.py` (`httpx.MockTransport`), `tests/test_answer.py` và `tests/test_ask.py` (chat giả, Qdrant trong RAM), `tests/test_graph.py` (retriever và chat giả theo kịch bản); `tests/store_fakes.py` là helper dùng chung (`QdrantClient(":memory:")`, `WordSparse` giả BM25, `QuestionEmbedder`, `unreachable_store`), không cần Docker, Ollama hay tải model, `tests/test_qa_log.py` (file log tạm).

## Giao diện chat (Streamlit)

Trang chat gọi thẳng pipeline (không qua API): thanh bên số tài liệu/đoạn, lịch sử hỏi đáp, nguồn trích dẫn, trạng thái không tìm thấy/thiếu trích dẫn, lỗi Ollama, trạng thái trống khi kho rỗng. Trạng thái: xong (MVP U1–U5 của UI map; U6 xem đoạn nguồn đầy đủ; U9 👍/👎 + log hỏi đáp; U11 cảnh báo file nạp lỗi). Handoff: `docs/handoff/2026-12-14-chat-ui.md`.

- Điểm vào: `streamlit run ui/app.py` (cổng mặc định 8501); `render_page(table, files_table, retriever, chat, log_path)` cho test (`table` cho thanh bên, `retriever` để hỏi).
- Hợp đồng: `ui/app.py` chỉ nối (client Ollama, embedder, chat model và bảng dựng một lần bằng `st.cache_resource`, chung mọi session). Lịch sử là list `Exchange(question, record_id, answer, error, notice)` trong `st.session_state["history"]`, chỉ để hiển thị, không đưa vào prompt. `ServiceError` (Ollama hoặc Qdrant) → `st.error(str(error))` (không hiện `hint`); Qdrant tắt khi mở trang → chỉ `st.error`, không traceback; `EmptyIndexError` lúc hỏi → `st.info`; lỗi khác → `st.error(UNEXPECTED_ERROR)` + traceback ra log. Kho rỗng lúc mở → `st.info(EMPTY_INDEX_MESSAGE)`, ô hỏi khoá. `chat_input(submit_mode="disable")`: không gửi câu mới khi câu trước chưa xong. `.streamlit/config.toml`: không gửi thống kê sử dụng, headless. Mỗi câu hỏi (kể cả lỗi) ghi một dòng `answer` vào `log_path`; dưới câu trả lời (cả "không tìm thấy", không có khi lỗi/kho rỗng) có `st.feedback("thumbs")` key `rating-<id>`, bấm thì ghi thêm dòng `rating` cùng `id`. Thanh bên đọc `files_to_check` mỗi lần chạy: có file `status != ok` thì `st.warning("N file cần kiểm tra")` + expander liệt kê file, tình trạng, lý do/cảnh báo, "đang dùng bản cũ"/"chưa có trong kho"/"đã nạp". Mỗi nguồn trong expander có nút "Xem đầy đủ" (key `full-<record_id>-<n>`) mở `st.dialog` (`width="large"`) hiện toàn bộ `chunk.text`: chunk bảng (`"table"` trong `element_kinds`) bằng `st.markdown`, còn lại bằng `st.text` (giữ nguyên `$`, `~`, `*`). Câu trả lời mới được thêm vào lịch sử ngay sau `ask`, trước mọi lệnh `st` khác: bấm nút khác lúc đang trả lời làm script chạy lại nhưng câu trả lời không mất.

| File | Việc |
|---|---|
| `ui/app.py` | Entry point: `cache_resource` cho client Ollama, bảng `chunks` và bảng `files`, converter, khoá tải lên; `st.navigation` hai trang (chat, tải lên) |
| `ui/file_warnings.py` | U11: `render_file_warnings`, `describe` (một dòng cho một file cần kiểm tra) |
| `ui/chat_page.py` | `render_page`, `Exchange`, `ask` (bắt lỗi thành thứ hiển thị, ghi log), `render_rating`/`save_rating` (👍/👎), vẽ câu trả lời, nguồn (`show_full_source`: dialog đoạn đầy đủ), thanh bên |
| `.streamlit/config.toml` | Tắt gửi thống kê, chạy headless |

Test: `tests/test_chat_page.py` (`streamlit.testing.v1.AppTest`, chat/embedder giả, Qdrant trong RAM; không cần Ollama, Docker), `tests/test_file_warnings.py`.

E2E: `tests/test_e2e.py` (Playwright + Chromium, app thật trên cổng trống, Qdrant (kho thật đã nạp) và Ollama thật; chỉ chạy khi `RUN_E2E=1`, gói `playwright` khai báo ở extra `e2e` của `pyproject.toml`, có sẵn trong `requirements.lock`; tải trình duyệt bằng `python -m playwright install chromium`). Kiểm happy case: thanh bên, câu hỏi có nguồn đúng file, câu thứ hai giữ câu trước và ra "không tìm thấy", bấm 👍 ghi dòng `rating`, "Xem đầy đủ" mở dialog có tên file nguồn (app chạy với `QA_LOG_PATH` tạm, không ghi vào `logs/`).

## Tải tài liệu lên (U7)

Trang thứ hai của app: chọn file, bấm "Nạp vào kho", file được lưu vào `data/uploads/` rồi nạp như CLI (cùng cache hash, cùng bảng `files`). Trạng thái: xong. Handoff: `docs/handoff/2026-12-17-upload.md`.

- Điểm vào: trang "Tải tài liệu lên" (`/upload_view`) trong `streamlit run ui/app.py`; `render_upload_page(table, files_table, client, embedder, converter, lock, folder)` cho test; `index_uploads(paths, converter, embedder, table, files_table, key, root)` cho code.
- Hợp đồng: `safe_file_name` chỉ giữ phần tên cuối (bỏ thư mục, cả `\`), chuẩn hoá NFC, chỉ nhận đuôi trong `SUPPORTED_SUFFIXES`, cần có phần tên; sai → `UploadError`. File trùng tên bị ghi đè; cache hash quyết định có nạp lại không. `UploadResult(source, status, chunk_count, detail)`: `status` là trạng thái của bảng `files` hoặc `skipped`. Một khoá (`threading.Lock`, `cache_resource`) cho cả app: chỉ một lượt nạp chạy một lúc, lượt khác nhận `BUSY_MESSAGE` ngay. Hỏi đáp không bị khoá. `ServiceError` → `st.error`, không traceback. Converter Docling dựng ở lần mở trang tải lên đầu tiên; thiếu Tesseract → `st.error`. `COLLECTION_PREFIX` và `UPLOAD_FOLDER` đổi được bằng biến môi trường (E2E dùng prefix ngẫu nhiên, xoá collection khi xong).

| File | Việc |
|---|---|
| `ingestion/upload.py` | `safe_file_name`, `save_upload`, `index_uploads`, `UploadResult`, `UploadError` |
| `ui/upload_page.py` | `render_upload_page`, `save_all`, `render_result`, `index_with_progress` |

Test: `tests/test_upload.py` (tên an toàn, ghi đè, nạp/bỏ qua/lỗi đọc), `tests/test_upload_page.py` (AppTest: nút khoá khi chưa chọn file, nạp thành công, lỗi đọc, Ollama tắt, lỗi embed, đang có lượt khác).

E2E: `tests/test_e2e_upload.py` (`RUN_E2E=1`): app thật trên kho tạm rỗng, tải một DOCX, hỏi về nó ở trang chat, nguồn đúng file.

## Dùng chung

| File | Việc |
|---|---|
| `ingestion/text_cleaning.py` | Làm sạch text, phát hiện chữ rác; dùng bởi ingestion và eval |
| `tests/tiny_pdf.py` | Tạo PDF nhỏ cho test |
| `tests/tiny_docx.py` | Tạo DOCX nhỏ cho test |
| `tests/test_text_cleaning.py` | Test `ingestion/text_cleaning.py` |
| `tests/test_dependencies.py` | Cấm PyMuPDF (AGPL): không import, không khai báo, không lock; Python khớp lock |
| `tests/test_licenses.py` | Kiểm license dependency (không GPL mạnh) |
| `tests/test_feature_map.py` | Kiểm map này khớp code |
| `pyproject.toml` | Package và dependency (pin chính xác) |
| `requirements.lock` | Lock toàn bộ dependency |

## Chưa có code

Thư mục mới chỉ có file init rỗng; vai trò theo `README.md`.

- `api/`: FastAPI expose pipeline (ngoài MVP; UI gọi thẳng pipeline).
