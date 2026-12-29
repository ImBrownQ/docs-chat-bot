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
| `eval/contract_questions.json` | 17 câu viết tay cho 3 hợp đồng thuê mẫu (16 câu lấy giá trị + 1 câu `out_of_scope` cho phí quản lý của B-0803); chạy bằng `python -m eval.answers --questions eval/contract_questions.json` |

Test: `tests/test_answer_metrics.py`, `tests/test_answer_summary.py`, `tests/test_answers.py`, `tests/test_rescore.py`, `tests/test_retrieval.py` (chat/embedder/model chấm giả, Qdrant trong RAM), `tests/test_contract_questions.py` (cấu trúc bộ câu hỏi hợp đồng; kiểm bằng chứng trong file local khi có).

## Eval phân loại câu hỏi (routing)

Chạy bộ phân loại hành động (`generation/routing.py`) trên 196 câu tự soạn có nhãn (nhóm `xã giao` 25, `thái độ` 31, `thái độ 2` 28 là CHAT; nhóm `nối tiếp` 13, `câu lai` 10, `cần tra` 24, `cần tra 2` 20, `chức danh` 14, `chức danh 2` 12 là SEARCH; nhóm `về trợ lý` 4 CHAT; nhóm `dễ nhầm` 15 câu = 12 SEARCH + 3 CHAT là "đúng rồi", "câu trả lời sai rồi", "giúp tôi với" — cả ba đổi từ SEARCH sang CHAT so với 28/12, riêng "giúp tôi với" đổi sau khi thấy miss theo quyết định coordinator), mỗi câu có thể có `previous` là lượt trước; và 248 câu eval (`golden`/`sample`/`contract` 238 câu nhóm `eval`, `out_of_scope` 10 câu nhóm `ngoài phạm vi`; mọi câu eval chạy với `previous = EVAL_PREVIOUS`). Chạy tuần tự từng câu vì chỉ có một Ollama local. Trạng thái: code/test/docs xong; sau review vòng 2, cả ba prompt gọi bot là "chatbot" (không còn "trợ lý" trong prompt hay nhãn lượt trước `Chatbot:`) và SOCIAL chỉ khi hỏi trực tiếp về chatbot, người/chức danh/phòng ban/phần mềm/sản phẩm khác trong tài liệu là ASK; `ATTITUDE_SYSTEM_PROMPT` là wording gốc `bc81312` đổi tên bot thành chatbot và thêm một dòng QUESTION từ vòng 3 (nhận xét/chửi chatbot không phải câu hỏi); `eval.routing` 29/12/2026 đạt ngưỡng **440/444** (SEARCH 343/343, CHAT 87/91 = 95,6%; 4 misses CHAT `ok`, `phí công hỏi`, `10 điểm`, `sai bet`); kết quả độc lập trên bản trước vòng 3: job titles 72/72, mixed 27/27, blind 60/60 SEARCH + 56/60 CHAT (đo lại sau vòng 2 và vòng 3 cùng số), E2E 15/15. Handoff: `docs/handoff/2026-12-28-question-routing.md`.

- Điểm vào: `python -m eval.routing [--limit N]`; in số đúng theo nhóm, mọi câu sai (kèm lỗi nếu có), ngưỡng và trung vị thời gian mỗi lần gọi. Full run exit 1 nếu lỗi có `hint` hoặc ngưỡng không đạt; `--limit < 1` bị argparse từ chối; partial run (`--limit`) in `PARTIAL_GATE_MESSAGE` ("Ngưỡng: không đánh giá (chạy một phần do --limit)") và exit 0 trừ lỗi dịch vụ. Ngưỡng: mọi câu SEARCH được gate (mọi câu tự soạn SEARCH + 238 câu eval trong tài liệu) phải đúng, CHAT ≥ 93%; nhóm `ngoài phạm vi` báo riêng, không gate.
- Hợp đồng: `ROUTE_SYSTEM_PROMPT` yêu cầu model liệt kê MỌI hành động của tin nhắn mới nhất, cách nhau bằng dấu phẩy, trong `REACT`, `SOCIAL`, `ASK`; gọi bot là "chatbot", SOCIAL chỉ khi đối tượng được hỏi là chatbot (bạn) đang trò chuyện trực tiếp, còn người/chức danh/phòng ban/phần mềm/sản phẩm khác trong tài liệu là nội dung tài liệu nên là `ASK`, lượt trước chỉ để hiểu ngữ cảnh, đối tượng do câu mới nhất quyết định. `parse_actions` trả tập rỗng nếu reply rỗng, nhãn lạ hoặc có chữ thừa; chỉ tập khác rỗng và tập con của `{REACT, SOCIAL}` mới là xã giao (có `ASK` thì tìm tài liệu). `route_actions(question, chat, history=())` trả tập hành động từ một lời gọi classifier; `is_small_talk_actions(actions)` đúng khi tập khác rỗng và con của `{REACT, SOCIAL}`; `is_small_talk` là wrapper bool; `small_talk_reply(question, chat, history=(), actions=None)` nhận actions đã tính để không gọi routing lần hai. Các lời gọi gửi lượt cuối của `history` (cắt còn `ROUTING_HISTORY_CHARS = 600` ký tự bằng `clip_turn`), không có lịch sử chỉ gửi tin nhắn mới nhất; lượt trước có nhãn `Chatbot:`; gọi `complete` (`generation/model_call.py`); lỗi Ollama raise `OllamaError`. Trong `small_talk_reply`: gọi thêm `attitude_messages` với `ATTITUDE_SYSTEM_PROMPT` cùng context lượt trước; chuẩn hoá reply bằng `normalize_label` (bỏ khoảng trắng, dấu câu, markdown ở hai đầu, đổi chữ hoa) rồi so sánh bằng với `NEGATIVE_LABEL` (không substring: `NOT NEGATIVE` không khớp) mới trả hằng số `NEGATIVE_REPLY` và không gọi model thêm; nếu `actions == {"REACT"}` (phản ứng thuần, không SOCIAL) và nhãn không phải `POSITIVE`/`NEGATIVE` (kể cả rỗng, NEUTRAL, QUESTION, lạ) trả hằng số `UNCLEAR_REACTION_REPLY` và không gọi reply model; POSITIVE và câu có SOCIAL đi tiếp `SMALL_TALK_SYSTEM_PROMPT`; reply xã giao rỗng sau `complete` trả hằng số `SMALL_TALK_FALLBACK` (một câu gợi ý giúp tra cứu tài liệu, không hỏi lại); prompt xã giao chỉ còn "Không xin lỗi và không nhắc đến góp ý hay việc cải thiện", không còn luật chê/chửi; prompt xã giao phân biệt chatbot với người/chức danh/phòng ban/phần mềm/sản phẩm trong tài liệu và không nhắc cuộc trao đổi trước khi không có phần `Lượt trước`; prompt thái độ là baseline `bc81312` đổi tên bot thành chatbot và thêm một dòng QUESTION từ vòng 3 (nhận xét/chửi chatbot không phải câu hỏi). `Answer.is_small_talk` suy từ `chunks == ()` và `not not_found`; retriever hiện tại không trả 0 tài liệu với kho không rỗng, nếu thêm retriever có thể trả rỗng thì đổi sang cờ tường minh trên `Answer` (cần migration SQLite để giữ sau reload). Trong `eval.routing`, lỗi có `hint` dừng cả lần chạy; lỗi khác (timeout, Ollama 500 không hint) được ghi log, tính là câu sai của câu đó, hiện `lỗi: …` trong danh sách câu sai và chạy tiếp.

| File | Việc |
|---|---|
| `eval/routing.py` | CLI: `positive_limit` (từ chối `--limit < 1`), `PARTIAL_GATE_MESSAGE`, `RoutingQuestion.previous`, đọc hai bộ câu có `previous` (dùng `load_questions` của `eval/question.py`; tách `OUT_OF_SCOPE_GROUP`), `EVAL_PREVIOUS`, gọi model tuần tự (`measure_question`, `failed_row`, `measure_all`), bảng theo nhóm (`group_lines`), câu sai (`wrong_lines`), trung vị giây (`median_seconds`), ngưỡng (`gate_passes`, `gate_lines`), `report_lines(rows, partial=False)`, `main` (partial exit 0 trừ lỗi dịch vụ); lỗi một câu không `hint` ghi log và chạy tiếp, lỗi có `hint` dừng |
| `eval/routing_questions.json` | 196 câu tự soạn (`question`, `label`, `group`, `previous`): 25 xã giao CHAT, 13 nối tiếp SEARCH, 15 dễ nhầm (12 SEARCH + 3 CHAT là "đúng rồi", "câu trả lời sai rồi", "giúp tôi với" — các câu này đổi từ SEARCH sang CHAT so với 28/12; "giúp tôi với" đổi sau khi thấy miss theo quyết định coordinator, không phải model cải thiện), 10 câu lai SEARCH, 31 thái độ CHAT, 28 thái độ 2 CHAT, 24 cần tra SEARCH, 20 cần tra 2 SEARCH, 14 chức danh SEARCH (có và không có lượt trước; gồm trợ lý giám đốc/tổng giám đốc/hành chính/kế toán/nhân sự, phòng ban, phần mềm/sản phẩm), 4 về trợ lý CHAT, 12 chức danh 2 SEARCH không lượt trước (5 câu lỗi reviewer + 7 câu dev) |

Test: `tests/test_routing.py` (chat giả: parse nhãn `REACT`/`SOCIAL`/`ASK`, kiểm thật cả ba prompt có "chatbot" và không có "trợ lý", nhãn lượt trước `Chatbot:`, lượt trước, attitude/NEGATIVE chuẩn hoá nhãn/fallback reply rỗng/reply thường, lỗi Ollama); `tests/test_eval_routing.py` (chat giả, không gọi Ollama thật: `previous`, cấu trúc 196 câu, `--limit` < 1 và partial, gate, xử lý lỗi).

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

Gom `Element` thành `Chunk` theo heading, rồi embed, lưu Qdrant, tìm và trả lời có trích dẫn. Trạng thái: chunking, embedding, lưu Qdrant (Phase 2, trước đó LanceDB), CLI nạp tài liệu, retrieval, generation (CLI hỏi) xong; UI ở mục "Giao diện chat". Chưa ghi plan: `docs/plans/` chỉ có trên máy (gitignore).

- Điểm vào: `python -m generation.ask "câu hỏi"` (mã thoát 0 trả lời, 1 kho rỗng/Ollama/Qdrant lỗi, 2 thiếu câu hỏi), `answer_question(question, retriever, chat)`, `python -m ingestion.index [--force] [--kind <Hợp đồng|Pháp lý|Bảng giá|Khác>] [file|thư mục ...]` (mặc định `data/` của dự án; mã thoát 0 xong, 1 Ollama/Qdrant lỗi, 2 có file lỗi; file không đổi được bỏ qua, `--force` nạp lại hết; `--kind` ép loại tài liệu, không có thì đoán theo title/tên file), `chunk_document(document, max_chars)`, `embedding_text(chunk)`, `embed_in_batches(build_embedder(), texts)`, `ChunkRetriever(table=..., embedder=..., top_k=5)`, `open_chunks(build_client(), build_sparse_embedder())`, `open_files(client)`, `replace_source(table, chunks, vectors)`. Qdrant chạy bằng `docker compose up -d qdrant` (`docker-compose.yml`, image `qdrant/qdrant:v1.15.5`, cổng `127.0.0.1:6333`, dữ liệu ở `.qdrant/`).
- Hợp đồng: `Chunk` (`chunk_id`, `source`, `title`, `heading_path`, `text`, `pages`, `element_kinds`, `table_id`, `table_part`) trong `ingestion/models.py`. Heading không nằm trong `text`; bảng luôn là chunk riêng, bảng dài tách theo hàng và lặp header; các phần của cùng một bảng logic (bảng dài bị tách hoặc bảng nối tiếp qua trang: cùng `heading_path`, cùng header, hoặc trang kế tiếp không lặp header nhưng cùng số cột) dùng chung `table_id` (`<source>#table-<n>`) và `table_part` tăng từ 0; chunk ngoài bảng có `None`; `embedding_text` thêm tên tài liệu và đường heading lên đầu. Gọi Ollama qua LangChain (`langchain-ollama`): `build_embedder()` trả `OllamaEmbeddings`, `build_chat()` trả `ChatOllama`; nơi gọi dùng interface của LangChain (`embed_query`, `embed_documents`, `invoke`). `embed_in_batches` trả mỗi text một vector 1024 số (`bge-m3`, độ dài 1), đúng thứ tự, gửi theo lô 32 (`embed_documents` tự nó không chia lô); lỗi của thư viện `ollama` đổi thành `OllamaError` có cách sửa bằng `ollama_errors(model)` ở ba chỗ gọi model (embed khi nạp, embed câu hỏi trong `ChunkRetriever`, chat trong `answer_question`). Collection Qdrant `<COLLECTION_PREFIX>chunks`: mỗi chunk một điểm, id `uuid5` của `chunk_id`, vector dense `dense` (1024, cosine, từ `embedding_text`) + vector sparse `sparse` (BM25, `modifier=IDF`, từ `chunk.text` qua `FastEmbedSparse("Qdrant/bm25")`, model lưu ở `.venvs/fastembed/`), payload `{"page_content": text, "metadata": {chunk_id, source, title, heading_path, pages, element_kinds, table_id, table_part}}` (định dạng `QdrantVectorStore` đọc), payload index keyword `metadata.source`. `open_chunks`/`open_files` không gọi server; collection được tạo ở lần ghi đầu, đọc khi chưa có collection coi như rỗng. `replace_source` kiểm số vector và số chiều **trước** khi ghi, upsert điểm mới rồi xoá điểm cũ cùng `source` không còn trong bản mới (UI không bao giờ thấy file trống); `payload_to_chunk`/`metadata_to_chunk` đổi về `Chunk` (`metadata_to_chunk` đọc `table_id`/`table_part` bằng `.get` để payload cũ vẫn đọc được); `list_source_chunks(table, source)` trả toàn bộ chunk của một tài liệu theo thứ tự số sau `#` trong `chunk_id` (dùng khi vẽ biểu đồ cần đủ mọi phần bảng). Mọi lỗi Qdrant qua `qdrant_errors()` thành `QdrantError`. `source` do `source_name` chuẩn hoá: tương đối so với thư mục dự án (`data/x.pdf`), tuyệt đối nếu nằm ngoài. File lỗi parse hoặc ra 0 chunk: in `!!!`, giữ nguyên điểm cũ. Collection `<COLLECTION_PREFIX>files` (không có vector, `ingestion/file_status.py`): mỗi `source` một điểm (id `uuid5` của `source`) có payload `FileStatus` (`status` `ok`/`warning`/`parse_error`/`no_text`, `reason`, `warnings`, `chunk_count`, `in_store`, `content_hash`, `pipeline_key`, `indexed_at`, `kind`: Hợp đồng/Pháp lý/Bảng giá/Khác, `kind_chosen`: có do người dùng chọn không; đoán theo title/tên file lúc nạp và đoán lại khi chưa được người dùng chọn, ép bằng `--kind` hoặc ô chọn khi tải lên thì lưu `kind_chosen=true`, tải lên với "Tự nhận diện" (`auto_kind=true`) thì bỏ lựa chọn cũ và đoán lại; bản ghi cũ thiếu `kind` đọc thành rỗng → hiện Khác; cache so cả `kind`), ghi **sau** `replace_source` bằng `upsert` (một lần ghi). Bỏ qua file khi hàng có `status` `ok`/`warning`, trùng `content_hash` (sha256 nội dung, rỗng thì không bao giờ khớp) + `pipeline_key` (sha256 đường dẫn + mã nguồn `ingestion/documents/*.py`, `ingestion/chunking.py`, `ingestion/embedding.py`, `ingestion/models.py`, `ingestion/text_cleaning.py`, `ingestion/store.py` + phiên bản `docling`, `docling-core`, `docling-parse`, `docling-ibm-models`, `pypdfium2`, `langchain-ollama`, `ollama`, `fastembed` + digest model embed từ Ollama `/api/tags` + `EMBED_MODEL`/`EMBED_DIMENSIONS` + `SPARSE_MODEL`) **và** collection `chunks` còn điểm của file; lỗi không bao giờ được cache. Không nằm trong khoá: Tesseract, `vie.traineddata`, trọng số model trong cache Hugging Face (dùng `--force`). `ChunkRetriever` (`BaseRetriever`) tìm hai nhánh riêng qua hai `QdrantVectorStore` (`RetrievalMode.DENSE` và `SPARSE`, `validate_collection_config=False`), mỗi nhánh `top_k` ứng viên, rồi trộn phía client bằng `reciprocal_rank_fusion` (`RRF_K = 60`, như LanceDB cũ; hoà điểm giữ thứ tự nhánh dense). Không dùng RRF có sẵn của Qdrant 1.15 vì k = 2 cố định: 175/220 câu tìm ra so với 182/220; kho rỗng raise `EmptyIndexError` trước khi gọi embedder; lỗi Ollama → `OllamaError`, lỗi Qdrant → `QdrantError`. `ServiceError` (`OllamaError`, `QdrantError`) và `EmptyIndexError`: `str(error)` hiện cho người dùng, không chứa lệnh; lệnh sửa ở `error.hint`, chỉ CLI in (`Cách sửa: …`). `ChunkRetriever` trả `Document(page_content=chunk.text, metadata=<các trường khác của Chunk, giá trị thường> + `_id`, `_collection_name`)`; `chunk_to_document`/`document_to_chunk` đổi hai chiều; `EmptyIndexError` đi xuyên `retriever.invoke` giữ đúng kiểu. `answer_question` nhận retriever LangChain bất kỳ có document dạng trên, trả `Answer(text, citations, cited, not_found)`: gọi `is_small_talk(question, chat)` trên câu gốc trước khi đọc lịch sử; nếu là xã giao trả ngay `Answer(text=small_talk_reply(...), citations=(), cited=True, not_found=False, chunks=())` không gọi retriever, còn lại đi luồng viết lại → tìm → trả lời; `citations` là tuple `(n, Chunk)` giữ đúng số `[n]` của model, bỏ số ngoài khoảng; `cited` = có trích dẫn hợp lệ hoặc `not_found`; câu trả lời chứa câu `NOT_FOUND` (không phân biệt hoa/thường, dấu chấm cuối tuỳ ý: `says_not_found`) thì `text` chỉ còn đúng câu đó, `citations = ()`. Chat gửi `think: false`, `num_ctx: 8192`, `temperature: 0`, `keep_alive: "10m"`, timeout 300 s; `ChatOllama` gửi `stream: true` rồi tự ghép (câu trả lời như `stream: false`).

| File | Việc |
|---|---|
| `ingestion/chunking.py` | `ParsedDocument` → `list[Chunk]`, tách bảng dài, gán `table_id`/`table_part` cho bảng logic (kể cả bảng nối tiếp qua trang), text để embed |
| `ingestion/errors.py` | `ServiceError(message, hint)`: lớp cha của `OllamaError`, `QdrantError`; entry point bắt lớp này |
| `ingestion/qdrant.py` | `build_client(url, transport)` (`QdrantClient`), `QdrantError`, `qdrant_errors()` (`ResponseHandlingException` có `httpx.ConnectError` → "Không kết nối được Qdrant." + `hint` `docker compose up -d qdrant`; lỗi mạng khác, `UnexpectedResponse` → `QdrantError` không `hint`) |
| `ingestion/ollama.py` | Dùng chung cho embed và chat: `OllamaError(ServiceError)`, `ollama_client()`, `REQUEST_TIMEOUT`, `ollama_errors(model)` (lỗi kết nối / thiếu model / lỗi khác của thư viện `ollama` → `OllamaError`), `model_digest` (`/api/tags`, tên không tag = `:latest`) |
| `ingestion/embedding.py` | `build_embedder` (`OllamaEmbeddings`), `embed_in_batches` (lô 32, lỗi → `OllamaError`) |
| `ingestion/index.py` | CLI nạp: `find_documents`, `parse_arguments`, `main`; xuất lại tên công khai cho tương thích |
| `ingestion/indexing.py` | Thân nạp: `IndexJob` (gom tham số dùng chung), `source_name`, `index_file`, `index_and_record` (cache, ghi `files`), `record`/`FileRecord`, `status_of`, `run` (lỗi từng file đi tiếp, `OllamaError` dừng), `print_result`, `print_service_error` |
| `ingestion/store.py` | `Collection(client, name, sparse_embedder, dimensions)`, `open_chunks`, `point_id`, `replace_source` (dense + BM25), `chunk_payload`, `payload_to_chunk`, `metadata_to_chunk`, `count_rows`, `list_titles` ({source: title}), `list_sources`, `list_source_chunks` (toàn bộ chunk một tài liệu theo thứ tự đọc), `has_source`, `exists` |
| `ingestion/file_status.py` | Collection `files`: `FileStatus` (kèm `kind`, `kind_chosen`), `open_files`, `save_status`, `load_statuses`, `find_status`, `cached_status`, `files_to_check` |
| `ingestion/document_kind.py` | `KINDS`, `guess_kind(title, source)`: đoán loại tài liệu theo từ khoá trong title/tên file |
| `ingestion/fingerprint.py` | `content_hash`, `pipeline_files`, `pipeline_key` |
| `retrieval/retriever.py` | `ChunkRetriever` (`BaseRetriever`, hai nhánh `QdrantVectorStore` + `reciprocal_rank_fusion`; `filter_by_document=True` gộp thêm hai nhánh lọc theo file mà `quoted_source` chọn (lọc mềm), đọc title bằng `list_titles`), `RRF_K`, `EmptyIndexError`, `TOP_K`, `chunk_to_document`, `document_to_chunk` |
| `retrieval/document_filter.py` | `quoted_source(question, titles)`: chữ trong ngoặc (`'…'`, `‘…’`, `“…”`, `"…"`) khớp đúng title hoặc tên file (`clean_text`, không phân biệt hoa/thường) của đúng **một** file → file đó; không khớp, title trùng nhiều file, hoặc câu nêu nhiều file → `None` (tìm mọi file) |
| `retrieval/rerank.py` | `build_retriever(table, embedder)` (mọi entry point dùng; bật lọc theo tài liệu): `RERANK_MODEL` rỗng → `ChunkRetriever`; có model → `RerankRetriever` lấy `RERANK_CANDIDATES` ứng viên, cross-encoder `fastembed` chấm `embedding_text` (tên tài liệu + heading + chữ), giữ `TOP_K`. `load_reranker` (nạp một lần mỗi process), `RerankError` (`ServiceError`, `hint` tắt bằng `RERANK_MODEL=`) |
| `generation/prompt.py` | `SYSTEM_PROMPT`, `NOT_FOUND`, `build_messages` (system + chunk đánh số `[n] (nhãn)` + câu hỏi cuối) |
| `generation/citations.py` | `source_label` (file · trang · heading), `cited_numbers`, `cited_chunks`, `excerpt` (đầu chunk trên một dòng; CLI và UI dùng) |
| `generation/ollama_chat.py` | `build_chat` (`ChatOllama`: `reasoning=False`, `num_ctx`, `temperature`, `keep_alive`) |
| `generation/routing.py` | `ROUTE_SYSTEM_PROMPT`, `SMALL_TALK_SYSTEM_PROMPT`, `ATTITUDE_SYSTEM_PROMPT`, `NEGATIVE_LABEL`, `POSITIVE_LABEL`, `NEGATIVE_REPLY`, `UNCLEAR_REACTION_REPLY`, `SMALL_TALK_FALLBACK`, `SMALL_TALK_LABEL` (`CHAT`), `ACTION_LABELS` (`REACT`, `SOCIAL`, `ASK`), `SMALL_TALK_ACTIONS`, `PURE_REACTION_ACTIONS`, `ROUTING_HISTORY_CHARS` (600), `parse_actions`, `route_actions(question, chat, history=())`, `is_small_talk_actions`, `is_small_talk(question, chat, history=())`, `previous_turn`, `with_context` (nhãn lượt trước `Chatbot:`), `route_messages`, `small_talk_messages`, `attitude_messages`, `normalize_label`, `small_talk_reply(question, chat, history=(), actions=None)`; cả ba prompt gọi bot là "chatbot", không còn "trợ lý"; SOCIAL chỉ khi hỏi trực tiếp về chatbot, người/chức danh/phòng ban/phần mềm/sản phẩm khác trong tài liệu là ASK, đối tượng do câu mới nhất quyết định; `ATTITUDE_SYSTEM_PROMPT` là baseline `bc81312` đổi tên bot thành chatbot và thêm một dòng QUESTION từ vòng 3; model trả MỌI hành động cách nhau dấu phẩy; chỉ tập khác rỗng toàn REACT/SOCIAL mới là xã giao (có ASK, rỗng, lạ hoặc chữ thừa → tìm tài liệu); `small_talk_reply` gọi thêm attitude call cùng lượt trước, `normalize_label` bỏ khoảng trắng/dấu câu/markdown hai đầu và đổi chữ hoa rồi so sánh bằng `NEGATIVE_LABEL` (không substring) mới trả hằng số `NEGATIVE_REPLY` không gọi thêm; phản ứng thuần REACT có attitude khác POSITIVE/NEGATIVE trả `UNCLEAR_REACTION_REPLY` không gọi reply model; còn lại gọi reply prompt xã giao và trả `SMALL_TALK_FALLBACK` nếu reply rỗng; classifier/attitude/reply thấy lượt cuối đã cắt 600 ký tự; gọi `complete`, lỗi Ollama raise `OllamaError` |
| `generation/answer.py` | `Answer` (kèm `chunks`: mọi chunk đã tìm; `is_small_talk`: không có chunk và không phải `not_found`), `answer_question`: lấy `selected_history = select_history(history)` rồi gọi `is_small_talk(question, chat, selected_history)` trên câu gốc trước rewrite; nếu là xã giao trả ngay `Answer(text=small_talk_reply(...), citations=(), cited=True, not_found=False, chunks=())` không gọi retriever; còn lại giữ luồng retriever → prompt → chat → trích dẫn |
| `generation/ask.py` | CLI hỏi một câu: câu trả lời, nguồn, cảnh báo thiếu trích dẫn, lỗi kèm `Cách sửa`; ghi log hỏi đáp (`channel` `cli`) |
| `generation/qa_log.py` | Log hỏi đáp JSONL (chỉ ghi thêm): `answer_record` (câu hỏi, trả lời/lỗi, trích dẫn không kèm `text`, `id`), `rating_record` (`up`/`down`/`None`, cùng `id`), `append_record` (ghi lỗi thì log, không raise). UI và CLI dùng |
| `ingestion/settings.py` | Cấu hình chung: `OLLAMA_URL` (biến môi trường), `EMBED_MODEL`, `CHAT_MODEL` (biến môi trường, mặc định `qwen3.5:9b-mlx`), `PROJECT_ROOT`, `UPLOAD_FOLDER`, `QDRANT_URL`, `COLLECTION_PREFIX` (biến môi trường), `SPARSE_MODEL`, `SPARSE_CACHE`, `EMBED_DIMENSIONS`, `QA_LOG_PATH` (biến môi trường, mặc định `<dự án>/logs/qa.jsonl`, gitignore) |

Test: `tests/test_chunking.py`, `tests/test_embedding.py` (Ollama giả bằng `httpx.MockTransport`), `tests/test_store.py` (Qdrant trong RAM), `tests/test_index.py` (converter, embedder giả; Qdrant trong RAM; cache, collection `files`), `tests/test_file_status.py`, `tests/test_document_kind.py`, `tests/test_fingerprint.py`, `tests/test_ollama.py` (`httpx.MockTransport`), `tests/test_qdrant.py` (`QdrantClient` thật qua `httpx.MockTransport`), `tests/test_qdrant_live.py` (server Qdrant thật + BM25 thật, collection prefix ngẫu nhiên; chỉ chạy khi `RUN_QDRANT=1`), `tests/test_settings.py`, `tests/test_retriever.py` (Qdrant trong RAM, embedder giả), `tests/test_document_filter.py` (chọn file theo tên trong ngoặc; tìm có lọc trên Qdrant trong RAM), `tests/test_rerank.py` (cross-encoder giả ghi lại đoạn được chấm; lỗi tải model qua `fastembed` thật với cache trống, không mạng; model thật chỉ khi `RUN_RERANK=1`), `tests/test_citations.py`, `tests/test_prompt.py`, `tests/test_ollama_chat.py` (`httpx.MockTransport`), `tests/test_routing.py` (chat giả; parse nhãn `REACT`/`SOCIAL`/`ASK`, prompt dùng "chatbot" và không còn "trợ lý", nhãn lượt trước `Chatbot:`, lượt trước, attitude/`normalize_label`/NEGATIVE/`SMALL_TALK_FALLBACK`), `tests/test_answer.py` và `tests/test_ask.py` (chat giả, Qdrant trong RAM); `tests/store_fakes.py` là helper dùng chung (`QdrantClient(":memory:")`, `WordSparse` giả BM25, `QuestionEmbedder`, `unreachable_store`), không cần Docker, Ollama hay tải model, `tests/chat_fakes.py` là helper dùng chung (`route_reply(messages)`: `AIMessage("ASK")` khi system là `ROUTE_SYSTEM_PROMPT`, không ghi vào `sent`/không tiêu thụ kịch bản), `tests/test_qa_log.py` (file log tạm). Chat memory thêm `tests/test_generation_history.py`, `tests/test_generation_rewrite.py`, `tests/test_answer_memory.py`.

## Lưu lịch sử hội thoại

Lưu hội thoại theo tài khoản demo được chọn thủ công, trên một instance Streamlit và SQLite local; cùng tài khoản đọc lại được trên thiết bị khác sau refresh/thao tác, không realtime và không phải authentication bảo mật. Tài liệu vẫn dùng chung. Trạng thái: hệ thống và UI đã tích hợp. Plan: `specs/2026-12-25-conversation-history.md`. Handoff: `docs/handoff/2026-12-25-conversation-history.md`.

- Điểm vào: `ConversationService(ConversationStore(path), users)`, bọc bởi `ConversationClient` và truyền vào `ApiClient(conversations=...)`; nếu DB không mở được, `conversations_or_none()` trả `None` (log ERROR, app vẫn chạy không lịch sử). UI gọi `demo_users`, `list_conversations`, `load_conversation`, `search_conversations`, `rename_conversation`, `delete_conversation`, `ask(..., unsaved=())`, `summarize`, `rate`, `save_chart`, `exchange_charts`.
- Hợp đồng: `CONVERSATION_DB_PATH` (mặc định `logs/conversations.sqlite3`, gitignore), `CONVERSATION_DEMO_USERS` (JSON list `{user_id, display_name}`; mặc định `demo-an`, `demo-binh`). Schema `user_version=2`: `users`, `conversations`, `exchanges`, `exchange_chunks` (thêm `role` `retrieved`/`chart_table`), `exchange_charts`; migration v1→v2 giữ nguyên chunk cũ với `role='retrieved'`; foreign key, WAL, busy timeout 5 giây, connection riêng mỗi operation và transaction `BEGIN IMMEDIATE`. Mọi thao tác scope theo `user_id`; xoá mềm bằng `deleted_at`, không có khôi phục/xoá thật trong MVP.
- Hội thoại chỉ được tạo ở exchange đầu tiên, tự đặt tên từ câu hỏi; đổi tên dùng validation backend; tìm không phân biệt hoa/thường và chuẩn hoá NFC (`clean_text`) trong title/question/answer của hội thoại chưa xoá. `Exchange` được round-trip cùng `Answer`, toàn bộ retrieved `Chunk`, citation, rating, chart snapshot và `table_chunks` (snapshot riêng các chunk bảng dùng cho biểu đồ); mở lại không cần Qdrant. Exchange cũ không có `table_chunks` dùng `answer.chunks` làm fallback. Không snapshot file gốc và không persist report draft/pinned report charts.
- Chọn chunk bảng lúc hỏi bằng `chart_sources.chart_table_chunks(question, answer, load_chunks)`: hỏi biểu đồ lấy mọi bảng của source đã retrieval; không hỏi biểu đồ chỉ lấy mọi phần của bảng được trích; không có bảng thì không gọi đọc chunk. Chunk bảng lưu riêng `role='chart_table'`, không vào prompt/history/QA log. Chart card luôn vẽ từ snapshot/`answer.chunks`, không đọc lại Qdrant.
- Session UI giữ lựa chọn tài khoản/hội thoại, transient chưa lưu, `answered_box` (`AnsweredExchange` có `from_library`) và `waiting_questions`; `begin_waiting` trả `WaitingHandle` capture sẵn list/dict để `end_waiting` dọn bằng thao tác Python thuần, không đọc `st.session_state` trong `finally` (fast rerun không làm kẹt token); `settle_answered` nhận kết quả kể cả khi rerun bị ngắt. Đổi tài khoản xoá cả report state tạm. F8c hiển thị lại câu trả lời trễ bằng fragment kiểm tra mỗi giây dùng chung ở Trợ lý và Tài liệu (`ui/components/answer_watcher.py`); `render_library` settle item chờ ở đầu trang nhưng chỉ `open_chat()` khi item có `from_library` và `generation` còn khớp; answer về lúc đang mở dialog "Thêm tài liệu" không kéo rerun làm đóng dialog (`upload_dialog_open`, reset ở đầu full-script run của view). Đổi hội thoại/hội thoại bị xoá giữ câu đang gõ ở hero hoặc queue lại câu từ nút; `lookup` lỗi đưa transient về hội thoại mới.
- Chat memory chọn tối đa 5 lượt có answer và 4.000 ký tự; ghép lịch sử đã lưu với `unsaved` theo `created_at`, bỏ exchange lỗi/notice khỏi history. Rewrite câu follow-up thành câu độc lập trước retrieval, giữ lại mọi cụm trong ngoặc kép (`keep_quoted_phrases`) để bộ lọc tài liệu vẫn tác dụng. Prompt trả lời có history giới hạn nhưng chỉ chunk hiện tại là bằng chứng/citation. Rewrite lỗi hoặc không đọc được history thì không retrieval/answer, hiện `SAFE_REWRITE_ERROR` và log; không fallback câu gốc. Không có history giữ nguyên CLI/eval.
- `qa.jsonl` vẫn append-only, không migrate/thay thế. Rating `up`/`down`/`None` persisted trả `Exchange`; rating bị từ chối (sai tài khoản/giá trị/exchange không cho phép) raise `RatingRejectedError` và không ghi QA; lỗi SQLite/transient vẫn ghi QA và UI giữ trạng thái tạm. Nếu LLM đã trả lời nhưng SQLite lưu lỗi, answer được giữ tạm trong session, lỗi chỉ ghi log, không cảnh báo UI; dữ liệu tạm có thể mất sau refresh/restart.

| File | Việc |
|---|---|
| `conversations/models.py` | `Conversation`, `StoredExchange`, `ExchangeDraft`, `ChunkSnapshot`, chart models; chuyển Answer ↔ snapshot |
| `conversations/errors.py` | Lỗi cấu hình, ownership, validation, rating/chart và schema version |
| `conversations/settings.py` | DB path và danh sách tài khoản demo từ môi trường |
| `conversations/store.py` | SQLite schema/migration, connection, WAL và transaction |
| `conversations/repository.py` | Truy vấn hội thoại/exchange scope theo user, search và rating |
| `conversations/snapshots.py` | Đọc/ghi snapshot chunk và biểu đồ |
| `conversations/validation.py` | Auto title, validate title/rating/chart |
| `conversations/service.py` | Use case tạo/list/load/rename/soft-delete/append (`_stored_exchange`, `_insert_snapshots`)/rate/chart |
| `generation/history.py` | `HistoryTurn`, chọn history tối đa 5 lượt/4.000 ký tự (`history_chars` đã bỏ; test tự tính); `turns_from_exchanges` bỏ lượt có `answer.is_small_talk` (câu trả lời dạng chuỗi vẫn giữ) |
| `generation/rewrite.py` | `rewrite_question`, `RewriteError`; viết câu hỏi độc lập trước retrieval |
| `ui/services/conversation_service.py` | `ConversationClient`: đổi stored models ↔ UI `Exchange`, history và chart/rating |
| `ui/services/exchange_flow.py` | Luồng ask/summarize: QA log, memory, lỗi an toàn và lưu SQLite best-effort |
| `ui/services/chart_sources.py` | Chọn chunk bảng lúc hỏi (`asks_for_chart`, `TABLE_KIND`, `chart_table_chunks`) |
| `ui/components/account.py` | Menu tài khoản: chọn tài khoản demo, hướng dẫn |
| `ui/components/conversations.py` | Sidebar list/new/rename/delete/search |
| `ui/components/answer_watcher.py` | Fragment `watch_for_answer`/`watch_pending_answers` dùng chung: rerun khi `answered_box` có kết quả (trừ khi dialog upload đang mở), caption `Đang trả lời…` khi có token chờ |
| `ui/records.py` | `merge_records` dùng chung cho `ui/views/chat.py` và `ui/services/exchange_flow.py`: ghép exchange đã lưu với exchange tạm, bỏ trùng `record_id`, sắp theo `created_at` |
| `ui/components/charts/storage.py` | Đổi `TableData` ↔ chart snapshot; lưu/cập nhật không tạo row trùng |

Test: `tests/conversation_fixtures.py` (DB tạm và client dùng chung), `tests/test_connection.py` (DB lịch sử lỗi không kéo sập app), `tests/test_chart_sources.py` (chọn bảng lúc hỏi và lưu `table_chunks`), `tests/test_generation_rewrite.py` (rewrite giữ cụm ngoặc kép), `tests/test_conversation_settings.py`, `tests/test_conversation_store.py` (migration v1→v2), `tests/test_conversation_service.py` (tìm NFC/NFD), `tests/test_conversation_concurrency.py`, `tests/test_conversation_rating.py`, `tests/test_conversation_charts.py`, `tests/test_conversation_api.py` (history lỗi/dừng, unsaved, xoá khi đang trả lời), `tests/test_conversation_api_features.py` (rating reject/save fail/chart/table_chunks). E2E: `tests/test_e2e_conversations.py` (hai browser context, spinner/sidebar, search rerun tự hiện câu trả lời, câu trả lời về lúc mở dialog Thêm tài liệu không đóng dialog, xoá từ xa lúc đang gõ, restart app, snapshot nguồn/rating/chart, soft delete; chỉ chạy khi `RUN_E2E=1`, dùng DB/log/upload tạm và Qdrant prefix ngẫu nhiên).

## Giao diện chat (Streamlit)

Ba trang "Trợ lý", "Tài liệu", "Báo cáo" gọi thẳng pipeline (không qua API): màn hình bắt đầu có một ô hỏi và câu hỏi mẫu, hỏi đáp có card nguồn (xem đoạn gốc, tải file gốc), Sao chép cạnh Hữu ích/Chưa đúng, vẽ biểu đồ từ bảng trong nguồn (tải hình PNG, đưa vào báo cáo), thư viện chọn tài liệu, tóm tắt một tài liệu, báo cáo so sánh nhiều tài liệu xuất Word. Giao diện dùng font Be Vietnam Pro local (`ui/static/fonts/`, khai báo `[[theme.fontFaces]]`), layout rộng với nội dung ~920px, sidebar có tên app + ghi chú + hướng dẫn ở cả ba trang. Người dùng không thấy từ kỹ thuật. Trạng thái: xong theo thiết kế v2 và đã sửa review PR #1. Handoff: `docs/handoff/2026-12-22-friendly-ui.md`.

- Điểm vào: `streamlit run ui/app.py` (cổng mặc định 8501); `render_chat(api, open_library)`, `render_library(api, open_chat, on_report)`, `render_report(api, open_library)` cho test; callback chuyển trang là bắt buộc (không có mặc định `None`), test truyền hàm giả; `api` là `ApiClient`.
- Cấu trúc `ui/`: `views/` (mỗi file một màn hình) → `components/` (mảnh giao diện) → `state/` (session); lớp dưới không import lớp trên. Chỉ `services/` gọi backend; chỗ khác chỉ được import hằng số và `generation.citations`, `generation.report.table` (định dạng chữ, không gọi backend). `tests/test_ui_layers.py` kiểm hai luật này. `api/` còn trống nên `ApiClient` gọi thẳng pipeline trong cùng tiến trình; khi có API thì đổi ruột `ui/services/` và thêm `API_URL`, timeout vào `ui/config.py`. Màn hình mới: thêm `views/<tên>.py` có `render_<tên>(api, ...)`, khai báo trong `ui/app.py`; `PAGES` trong app giữ `st.Page` để gọi `st.switch_page` qua các callback `open_chat`, `open_library`, `open_report`.
- Hợp đồng chung: `ui/app.py` chỉ nối; tài nguyên dùng chung nằm ở `ui/services/connection.py`. SQLite là kho hội thoại; session chỉ giữ tài khoản/hội thoại đang chọn, câu hỏi chờ, widget state và exchange chưa lưu được. `Exchange` có thêm `conversation_id`, `exchange_id`, rating, chart snapshots và rewritten query nội bộ. "Cuộc trò chuyện mới" bỏ chọn hội thoại hiện tại nhưng giữ dữ liệu cũ, không tạo hội thoại rỗng. Câu trả lời mới được thêm vào lịch sử ngay sau `ApiClient.ask`, trước mọi lệnh `st` khác, để bấm nút lúc đang trả lời không làm mất. `chat_input(submit_mode="disable")`. Câu hỏi từ nút bấm đi qua `queue_question` → `take_question` ở lần chạy sau, chỉ hỏi một lần.
- Lỗi: mọi lỗi dịch vụ hoặc lỗi bất ngờ hiện `SERVICE_ERROR`; lỗi rewrite hiện `SAFE_REWRITE_ERROR` ("Đã có lỗi xảy ra, vui lòng thử lại sau."); lý do kỹ thuật chỉ vào terminal và trường `error` của log hỏi đáp. `EmptyIndexError` hoặc kho rỗng → `st.info(EMPTY_INDEX_MESSAGE)`, ô hỏi khoá. Câu xã giao (`Answer.is_small_talk`) hiện câu trả lời không cảnh báo thiếu nguồn, không thẻ nguồn, không biểu đồ nhưng vẫn có nút đánh giá và "Làm tiếp"; CLI in đúng câu trả lời, không `Nguồn:` và không cảnh báo.
- Tên tài liệu: UI dùng `display_names` (title nếu riêng cho một file và khác tên file, không thì tên file bỏ `_`); prompt vẫn dùng `source_label`. Tên file thật có trong dialog "Xem đoạn gốc".
- Biểu đồ: số chỉ lấy từ bảng markdown của chunk (`read_table_parts`), không từ model. Bảng lấy từ snapshot `Exchange.table_chunks` (chụp lúc hỏi: mọi bảng của source nếu câu hỏi có "biểu đồ", hoặc mọi phần của bảng được trích); exchange cũ không có `table_chunks` fallback `answer.chunks`; vẽ lại không đọc Qdrant. Gom các phần theo `table_id` (`table_part`) thành một bảng logic đủ mọi trang/dòng; bỏ header lặp và dòng tổng; bảng cũ không có `table_id` coi mỗi chunk là một bảng. Chọn bảng theo `table_key` (không theo số thứ tự) để hai bảng trùng nhãn vẫn chọn đúng. Không giới hạn số dòng; cột không chắc là số bị bỏ; nhãn trùng/khác cột → không vẽ; khác đơn vị hoặc lệch > 20 lần → biểu đồ riêng, không dùng hai trục.
- Màn bắt đầu chỉ có ô hỏi hero (`st.form`); `st.bottom.chat_input` chỉ dựng khi đã có lịch sử (hoặc kho rỗng) để không có hai ô hỏi; `bottom_question` thay `read_question`.
- Log: mỗi câu hỏi (kể cả lỗi, kể cả tóm tắt) ghi một dòng `answer` vào `log_path`; hai nút "Hữu ích"/"Chưa đúng" (key `rate-up-<id>`, `rate-down-<id>`) ghi dòng `rating` cùng `id`.
- Nguồn: mỗi trích dẫn một card (`st-key-source-<id>-<n>`): nhãn, đoạn trích (bảng lấy vài dòng đầu đọc được, bỏ dòng `|---|`), nút Xem đoạn gốc (dialog), Tải file gốc: `st.download_button` nhận callable nên đọc file đúng lúc bấm, không cache trong session (file thay thế được đọc lại; file biến mất giữa chừng thì callable raise `FileNotFoundError` thay vì tải file rỗng); thiếu file thì kiểm tra bằng `source_exists` mỗi lần vẽ, nút khoá + chú thích. Sao chép nằm cạnh Hữu ích/Chưa đúng, copy nội dung câu trả lời, có fallback `execCommand('copy')` khi `navigator.clipboard` không khả dụng. Mục "Làm tiếp" có nút mở trang Tài liệu.
- Biểu đồ: card thay cho expander; `st.pills` chọn cột số liệu (tối đa 3 cột, có chú thích khi chọn quá), `st.segmented_control` chọn kiểu; cột ngang cao theo số dòng (`chart_height`); nút "Tải hình" (PNG qua `vl-convert-python`, cache theo spec) và "Đưa vào báo cáo" (lưu entry kèm `source` vào `ui.state.report.pinned_charts()`). `ReplyContext` gom tham số vẽ/persist; mọi thay đổi bảng/cột/kiểu cập nhật đúng một snapshot, không tạo row trùng. Không hỏi biểu đồ thì chỉ vẽ bảng logic của chunk bảng được trích; hỏi biểu đồ thì lấy mọi bảng của nguồn trong snapshot lúc hỏi.
- Sidebar chỉ giữ thứ để di chuyển: tên app, menu trang (có chấm ở "Tài liệu" khi có file cần kiểm tra, `render_documents_alert`), chat mới, danh sách hội thoại (ô tìm mở bằng icon), menu tài khoản ở đáy cả ba trang (`render_account_menu`: tài khoản demo và hướng dẫn). Danh sách tài liệu và cảnh báo nằm ở trang Tài liệu. Menu tài khoản hiện cuối nhưng phải chạy trước ô tìm kiếm (đổi tài khoản xoá chữ đang tìm). Đổi tên/xoá nằm trong menu ⋯ của hội thoại đang mở. Hội thoại mới hiện ngay bằng dòng tạm (`render_starting_conversations`, chỉ ở session) và chỉ lưu vào SQLite khi có câu trả lời.
- CSS: `ui/style.css` gom một nhóm cho `st-key-home-card-` (nền viền thẻ, thẻ giãn hết chiều cao cột, nút hành động dồn đáy và căn trái, chuyển 3 thẻ thành 1 cột bằng container query khi hàng hẹp hơn 680px) và nhóm `hero-question-input` (nút gửi tối thiểu 8rem, xếp dòng khi form hẹp hơn 480px), giới hạn bong bóng user `max-width: 85%`, `stMainBlockContainer` tối đa 1000px, nhóm sidebar (tên app nằm trên menu trang, hàng hội thoại phẳng một dòng qua key `sidebar-chats`/`sidebar-active-chat`/`sidebar-chat-actions-<n>`, menu tài khoản dồn đáy, danh sách dài tự cuộn); font local khai báo trong `.streamlit/config.toml` với `server.enableStaticServing` (thư mục `ui/static/fonts/be-vietnam-pro`, kèm `ui/static/fonts/be-vietnam-pro/OFL.txt`).

| File | Việc |
|---|---|
| `ui/app.py` | Entry point: cấu hình trang (`layout="wide"`), nạp `ui/style.css`, vẽ phần sidebar chung ở cả ba view, `st.navigation` ba màn hình (`/tai-lieu`, `/bao-cao`), `PAGES` và callback chuyển trang |
| `ui/config.py` | Tên app, giới hạn tải lên, `SERVICE_ERROR` |
| `ui/views/chat.py` | `render_chat`: màn hình hỏi đáp; màn bắt đầu chỉ có ô hero, sau câu đầu mới render `st.bottom.chat_input` (`bottom_question`); xử lý LookupError giữ câu đang gõ/pending vào hero hoặc queue lại; gọi watcher dùng chung `watch_pending_answers` |
| `ui/services/api_client.py` | `ApiClient` (`ask`, `summarize`, `rate`, `document_titles`, `documents`, `documents_to_check`, `document_chunks`, `source_file`, `report_versions`, `save_files`, `index_files`, `build_report`, `shorten_report`, `add_penalty_points`, `report_word`…); bắt lỗi, ghi log hỏi đáp |
| `ui/services/api_types.py` | Kiểu dữ liệu của lớp dịch vụ: `Exchange`, `DocumentRow` (kèm `content_hash`), `UploadBusyError` |
| `ui/services/connection.py` | `connect`: dựng `ApiClient` và conversation store (best-effort, DB lỗi thì trả `None` không cache); client, model, bảng, khoá dùng chung bằng `st.cache_resource` |
| `ui/services/conversation_service.py` | `ConversationClient`: adapter giữa `ConversationService` và kiểu UI |
| `ui/services/exchange_flow.py` | Ask/summarize, history, QA log và lưu exchange best-effort |
| `ui/state/session.py` | Tài khoản/hội thoại đang chọn, câu hỏi chờ, exchange tạm, `AnsweredExchange` (`from_library`)/`answered_box`/`settle_answered`, `waiting_questions`/`WaitingHandle`/`begin_waiting`/`end_waiting`, `upload_dialog_open`/`mark_upload_dialog_open`; SQLite là kho chính |
| `ui/state/report.py` | Lựa chọn tài liệu (`selected_sources`, `toggle_source`), biểu đồ đã ghim (`pinned_charts`, `pin_chart`, `unpin_chart`), bản nháp báo cáo và phiên bản nguồn (`report_draft`, `draft_versions`, `set_report_draft`) trong `st.session_state` |
| `ui/components/start_screen.py` | Màn hình bắt đầu: ô hỏi đầu trang, 3 thẻ hành động (mẫu / chọn tài liệu / lập báo cáo), câu hỏi mẫu; màn hình khi kho rỗng |
| `ui/components/account.py` | Menu tài khoản ở đáy sidebar cả ba trang: tài khoản demo, dialog hướng dẫn |
| `ui/components/sidebar.py` | Tên app, chấm cảnh báo trên menu, `render_page_sidebar` (Tài liệu, Báo cáo) và `render_sidebar` (Trợ lý) |
| `ui/components/conversations.py` | Danh sách/new/rename/soft-delete/search hội thoại |
| `ui/components/conversation_dialogs.py` | Dialog đổi tên/xoá mềm hội thoại và hiển thị lỗi an toàn |
| `ui/components/exchange.py` | Một lượt hỏi đáp, cũ hoặc mới; snapshot source names, lỗi an toàn, rating persisted, Sao chép và mục "Làm tiếp" |
| `ui/components/reply_context.py` | `ReplyContext` gom api/user/exchange/saved_charts/chart_key cho chuỗi vẽ biểu đồ và `persist_charts` |
| `ui/components/answer.py` | Câu trả lời, card nguồn, biểu đồ đi kèm (chỉ bảng được trích, hoặc mọi bảng của nguồn khi hỏi "biểu đồ"), gợi ý khi không tìm thấy |
| `ui/components/sources.py` | Card nguồn (nhãn, đoạn trích; bảng lấy vài dòng đầu), dialog đoạn gốc, tải file gốc bằng deferred callable (`load_file_data` raise khi file biến mất) |
| `ui/views/library.py` | `render_library`: thư viện tài liệu (bảng, tìm theo tên, lọc loại, chọn nhiều), thanh tổng kết, nút Tóm tắt tài liệu này / Lập báo cáo so sánh; settle `answered_box` + `open_chat()` chỉ khi item `from_library` còn đúng `generation`; nhánh không có users capture `current_history()` trước khi tóm tắt; gắn watcher dùng chung |
| `ui/components/upload.py` | Dialog "Thêm tài liệu" (`on_dismiss=close_upload_dialog` → rerun): chọn file, chọn loại, nạp và báo kết quả; đánh dấu `upload_dialog_open` để watcher không đóng dialog khi câu trả lời về |
| `ui/views/report.py` | `render_report`: bản nháp so sánh (dựng lại khi danh sách nguồn hoặc phiên bản tài liệu đổi), banner cảnh báo, điểm cần chú ý, bảng so sánh, biểu đồ, nút chỉnh báo cáo, tải file Word; "Thêm điều khoản phạt" báo khi không tìm thấy |
| `ui/components/report/table.py` | `report_names`, `table_markdown`: tên hiển thị và bảng markdown của báo cáo, dùng chung hàng với Word qua `generation.report.table` |
| `ui/components/report/charts.py` | `auto_choices`/`auto_entries` từ bảng trong tài liệu đã chọn; `report_charts` lọc biểu đồ đã ghim theo đúng tài liệu trong báo cáo, bỏ trùng biểu đồ tự động; `chart_images` PNG, `render_report_charts` có nút "Bỏ khỏi báo cáo" |
| `ui/components/suggested_question.py` | Nút hỏi nhanh |
| `ui/components/scroll.py` | Cuộn tới câu hỏi mới một lần |
| `ui/components/document_names.py` | `display_names`, `readable_titles` |
| `ui/components/file_warnings.py` | U11: tài liệu cần kiểm tra và việc nên làm, hiện trên trang Tài liệu |
| `ui/components/charts/maker.py` | `render_chart_maker`: card biểu đồ dùng `ReplyContext`; gom các chunk cùng `table_id` thành một lựa chọn bảng, chọn bảng theo `table_key` (kèm khoảng trang), số liệu (`st.pills`, tối đa 3 cột), kiểu; Tải hình, Đưa vào báo cáo (entry kèm `source`) |
| `ui/components/charts/drawing.py` | `build_chart`, `chart_kinds`, `chart_height`, `chart_png`: vẽ cột ngang (cao theo số dòng), đường, tròn bằng Altair và xuất PNG bằng `vl-convert-python` (cache theo spec); không có widget, để báo cáo dùng lại |
| `ui/components/charts/table_data.py` | `TABLE_KIND` lấy từ `ui.services.chart_sources`; `read_table`/`read_table_parts`: bảng markdown (một chunk hoặc gom nhiều phần theo `table_part`) → nhãn + cột số; bỏ header lặp/dòng tổng; không giới hạn số dòng; đọc số kiểu Việt Nam, đơn vị |
| `ui/components/charts/storage.py` | Chuyển đổi và persist chart snapshot qua `ReplyContext` (không tạo row trùng); khôi phục dữ liệu không đọc Qdrant |
| `.streamlit/config.toml` | Màu, font Be Vietnam Pro local (`font`, `[[theme.fontFaces]]`, `server.enableStaticServing`), ẩn menu nhà phát triển và traceback, tắt gửi thống kê, chạy headless |

Test: `tests/test_app.py` (dựng `library_view`, `chat_view`, `report_view` của `ui/app.py` bằng `AppTest`, bắt lỗi tên như `on_report`), `tests/test_chat_view.py` (`AppTest`, chat/embedder giả, Qdrant trong RAM), `tests/test_charts.py`, `tests/test_table_data.py`, `tests/test_document_names.py`, `tests/test_file_warnings.py`, `tests/test_source_files.py`, `tests/test_library_view.py`, `tests/test_documents_view.py` (dialog thêm tài liệu), `tests/test_ui_layers.py` (ranh giới giữa các lớp, cấm UI import trực tiếp backend), `tests/conversation_ui_helpers.py` (helper AppTest dùng chung), `tests/test_conversation_sidebar_ui.py` (tài khoản, CRUD/search), `tests/test_conversation_restore_ui.py` (snapshot/rating/restore), `tests/test_conversation_chart_ui.py` (biểu đồ đã lưu), `tests/test_conversation_memory_ui.py` (memory, lỗi lưu, câu hỏi bị gián đoạn/xoá hội thoại/tóm tắt).

E2E: `tests/test_e2e.py` (Playwright + Chromium, app thật trên cổng trống, Qdrant (kho thật đã nạp) và Ollama thật; chỉ chạy khi `RUN_E2E=1`, gói `playwright` khai báo ở extra `e2e` của `pyproject.toml`, có sẵn trong `requirements.lock`; tải trình duyệt bằng `python -m playwright install chromium`). Kiểm happy case: câu hỏi có nguồn đúng file, câu thứ hai giữ câu trước và ra "không tìm thấy", bấm nút Hữu ích ghi dòng `rating`, "Xem đoạn gốc" mở dialog có tên file nguồn (app chạy với `QA_LOG_PATH` tạm, không ghi vào `logs/`). `tests/test_e2e_conversations.py` chứng minh đồng bộ hai browser context sau refresh/thao tác và restart app khôi phục hội thoại/snapshot/rating/chart sau khi xoá file gốc và collection tạm. Bố cục màn bắt đầu: `tests/test_start_screen_layout.py` (`RUN_E2E=1`, chỉ cần Chromium, không cần Ollama/Qdrant): ba thẻ cùng hàng bằng chiều cao, nút cùng hàng và căn trái, xếp 1 cột khi sidebar mở làm hẹp nội dung, mobile không tràn ngang.

## Tải tài liệu lên (U7)

Nút "Thêm tài liệu" ở trang Tài liệu mở dialog: chọn file, chọn loại tài liệu, bấm "Thêm vào thư viện"; file được lưu vào `data/uploads/` rồi nạp như CLI (cùng cache hash, cùng bảng `files`, lưu `kind`). Trạng thái: xong. Handoff: `docs/handoff/2026-12-17-upload.md`.

- Điểm vào: dialog `open_upload_dialog(api)` (nút `add-documents` ở trang Tài liệu, `/tai-lieu`); `index_uploads(paths, converter, embedder, table, files_table, key, root, kind=None, auto_kind=False)` cho code.
- Hợp đồng: `safe_file_name` chỉ giữ phần tên cuối (bỏ thư mục, cả `\`), chuẩn hoá NFC, chỉ nhận đuôi trong `SUPPORTED_SUFFIXES`, cần có phần tên; sai → `UploadError`. File trùng tên bị ghi đè; cache hash quyết định có nạp lại không. `UploadResult(source, status, chunk_count, detail)`: `status` là trạng thái của bảng `files` hoặc `skipped`. Một khoá (`threading.Lock`, `cache_resource`) cho cả app: chỉ một lượt nạp chạy một lúc, lượt khác nhận `BUSY_MESSAGE` ngay. Hỏi đáp không bị khoá. `ServiceError` hoặc thiếu Tesseract → `st.error(SERVICE_ERROR)`, chi tiết ra terminal. Lỗi và cảnh báo của parser cũng chỉ ra terminal; người dùng thấy `advice_for(status)`. Converter Docling dựng ở lần mở trang tải lên đầu tiên. `COLLECTION_PREFIX` và `UPLOAD_FOLDER` đổi được bằng biến môi trường (E2E dùng prefix ngẫu nhiên, xoá collection khi xong).

| File | Việc |
|---|---|
| `ingestion/upload.py` | `safe_file_name`, `save_upload`, `index_uploads` (nhận `kind`, `auto_kind`), `UploadResult`, `UploadError` |
| `ui/components/upload.py` | `open_upload_dialog`, `add_files`, `index_with_progress`, `render_result`; ô chọn Loại tài liệu mặc định `KEEP_KIND` ("Giữ loại hiện tại", giữ kind đã chọn); `AUTO_KIND` ("Tự nhận diện") chỉ khi người dùng chủ động chọn mới truyền `auto_kind=True` để bỏ lựa chọn cũ và đoán lại |

Test: `tests/test_upload.py` (tên an toàn, ghi đè, nạp/bỏ qua/lỗi đọc, lưu `kind`), `tests/test_documents_view.py` (AppTest: dialog, nút khoá khi chưa chọn file, nạp thành công, lỗi đọc, Ollama tắt, lỗi embed, đang có lượt khác).

## Tóm tắt một tài liệu

Nút "Tóm tắt tài liệu này" ở thư viện (chọn đúng 1 tài liệu) tóm tắt toàn bộ chunk của tài liệu rồi thêm một lượt hỏi đáp vào lịch sử chat và chuyển sang trang Trợ lý. Trạng thái: xong.

- Hợp đồng: `summarize_document(chunks, chat, max_chars=6000)`: chia lô theo `summary_batches`, mỗi lô hỏi các ý chính kèm số nguồn `[n]` theo thứ tự chunk toàn tài liệu, gộp bằng một lượt nữa khi có nhiều lô; trả `Answer` với `citations` hợp lệ, câu "không tìm thấy" chuẩn hoá như `answer_question`. `ApiClient.summarize(source)` ghi log `answer` như câu hỏi thường và trả `Exchange` (câu hỏi `Tóm tắt tài liệu “<title>”`); lỗi dịch vụ thành `Exchange.error`; tài liệu không có chunk thành `Exchange.notice` (`EMPTY_DOCUMENT_NOTICE`). `ui/views/library.py` thêm exchange vào `ui.state.session.current_history()` rồi gọi `open_chat`.

| File | Việc |
|---|---|
| `generation/model_call.py` | `complete(chat, messages)`: một lượt gọi chat, lỗi Ollama thành `OllamaError` (dùng chung cho tóm tắt và báo cáo) |
| `generation/summary.py` | `summary_batches`, `numbered_batches`, `split_note`, `note_batches`, `reduce_notes`, `summarize_document` (reduce nhiều tầng, giới hạn ký tự mỗi prompt) |
| `ui/services/api_client.py` | `summarize` |

Test: `tests/test_document_summary.py` (lô, trích dẫn, câu "không tìm thấy", Ollama lỗi, `ApiClient.summarize` ghi log).

## Báo cáo so sánh nhiều tài liệu

Chọn từ hai tài liệu ở thư viện, bấm "Lập báo cáo so sánh" → trang Báo cáo: bản nháp gồm điểm cần chú ý, bảng so sánh và biểu đồ, tải file Word; chỉnh "Ngắn hơn", "Thêm điều khoản phạt", "Thêm tài liệu", "Đổi tài liệu". Trạng thái: xong.

- Hợp đồng: `ReportField`/`FIELDS` (4 mục mặc định: Tiền thuê/tháng, Đặt cọc, Hết hạn, Phí quản lý — đổi danh sách trường không phải sửa view), `ReportDocument(source, title, chunks)`, `ReportRow(number, source, title, cells)`, `ReportCell(value, pages, found)`, `ReportHighlight(text, sources)`, `Report(fields, rows, highlights, documents)`. Mỗi tài liệu một lượt trích (chỉ các chunk chứa từ khoá gợi ý của trường, tối đa 10.000 ký tự; không có chunk thì bỏ qua không gọi model); giá trị không có trích dẫn hợp lệ hoặc câu "không thấy" → `NOT_IN_DOCUMENT`, `found=False`. Điểm cần chú ý: 2–4 gạch đầu dòng từ bảng đã trích, mỗi dòng có nguồn phải trích `[n]` trong khoảng số tài liệu, dòng sai bị bỏ; dòng thiếu dữ liệu không có nguồn (`Không tài liệu nào ghi …`) được giữ nguyên khi rút gọn. "Ngắn hơn": viết lại highlights có nguồn, giữ nguyên highlights không nguồn và rows. "Thêm điều khoản phạt": chỉ đọc các chunk có từ khoá phạt/bồi thường/chậm thanh toán, thêm highlight mới (không trùng chữ). `build_report_docx(report, names, chart_images)`: python-docx, gồm tiêu đề, danh sách tài liệu, cảnh báo bản nháp, điểm cần chú ý, bảng có cột Nguồn, ảnh biểu đồ PNG (rộng 6 inch). `ApiClient.build_report(sources)`, `shorten_report(report)`, `add_penalty_points(report)`, `report_word(report, names, chart_images)`. Màn Báo cáo lưu bản nháp theo `selected_sources` (`ui.state.report`), chỉ dựng lại khi danh sách tài liệu đổi; biểu đồ gồm biểu đồ đã ghim từ chat + tối đa 3 bảng số liệu trong tài liệu được chọn; lỗi dịch vụ hiện `SERVICE_ERROR`.

| File | Việc |
|---|---|
| `generation/report/models.py` | `FIELDS`, `Report*`, `row_pages`, `row_source_text`, hằng chữ dùng chung cho trang và Word (`DRAFT_NOTE`, `HIGHLIGHTS_HEADING`, `TABLE_HEADING`, `NO_HIGHLIGHTS`) |
| `generation/report/table.py` | `table_headers`, `table_rows`, `row_name`: hàng bảng báo cáo dùng chung cho trang (markdown) và Word |
| `generation/report/extract.py` | `context_chunks` (ngân sách theo từng trường), `extract_messages` (câu hỏi riêng mỗi trường), `field_line`/`parse_cell` (nhận `[1, 2]`, nhãn markdown/đánh số, chỉ coi cả giá trị phủ định là "không thấy"), `extract_cells` |
| `generation/report/facts.py` | `fact_highlights`: điểm cần chú ý tính thẳng từ bảng đã trích (trường còn thiếu, giá trị cao nhất/sớm nhất), không gọi model; xuất lại `Amount`, `parse_amount`, `parse_amount_detail`, `parse_date` từ `generation/report/amounts.py` và `generation/report/dates.py` |
| `generation/report/periods.py` | Hằng số/regex kỳ hạn dùng chung (số bằng chữ `NUMBER_WORDS`, `mỗi/hàng/theo …`, `/quý`, `(3 tháng)`, `(ba tháng)`, `(tính theo quý)`, kỳ hạn đầu/cuối ô, số kỳ sau khoản tiền), `normalized_period`, `has_bracketed_period`, `unparsed_period`: bỏ so khi khoản tiền chưa có kỳ hạn riêng mà trước số/trong ngoặc/sau số có kỳ hạn chưa khớp, bỏ qua cụm thời lượng dạng `2 tháng tiền thuê`; khoản tiền đã có kỳ hạn riêng thì bỏ qua lịch thanh toán phía sau |
| `generation/report/amounts.py` | `Amount`, `parse_amount_detail`/`parse_amount`: nhận loại tiền trước hoặc sau số (`$`, `USD`, `đồng`…), `triệu`/`nghìn` không ghi loại tiền coi là VND, mã tiền 3 chữ lạ sát khoản tiền thì bỏ so, thiếu kỳ hạn thì dùng kỳ hạn của tên trường, `1 tháng`/`01 tháng` chuẩn hoá thành `tháng`, chỉ gọi `unparsed_period` khi khoản tiền chưa có kỳ hạn gắn riêng (`/tháng`, `mỗi tháng`) |
| `generation/report/dates.py` | `parse_date`: ngày nhiều mốc thì lấy ngày kết thúc (muộn nhất); ngày duy nhất thì giữ nếu đứng sau `đến`/`đến hết`/`hết hạn`/`kết thúc`/`chấm dứt` (kể cả `:`, `vào`, `ngày`, có thời lượng), bỏ nếu đứng sau `từ`/`kể từ`/`bắt đầu`/`hiệu lực`/`ngày ký`/`ký ngày` (kể cả `:`) hoặc có thời hạn bằng số/chữ ngoài phạm vi ngày (`24 tháng`, `một năm`, `mười hai tháng`, trừ cụm `báo trước 30 ngày`) |
| `generation/report/highlights.py` | `parse_highlights`, `shorten_highlights` (giữ đủ số dòng hiện có và giữ nguyên highlight không có nguồn), `add_penalty_points` (ngân sách ký tự riêng từng tài liệu) |
| `generation/report/build.py` | `build_report` |
| `generation/report/word.py` | `build_report_docx` |
| `generation/report/__init__.py` | Xuất các tên công khai của báo cáo |
| `ui/components/report/table.py` | `table_markdown`, `report_names` |
| `ui/components/report/charts.py` | Biểu đồ báo cáo và ảnh PNG |
| `ui/views/report.py` | Màn hình báo cáo |

Test: `tests/test_report.py` (trích có trích dẫn, thiếu/k sai trích dẫn, chọn chunk theo gợi ý, highlights, chỉnh báo cáo, Ollama lỗi), `tests/test_word_export.py` (đọc lại DOCX), `tests/test_report_view.py` (AppTest: dàn trang, nút, chỉnh, biểu đồ ghim, thiếu tài liệu, lỗi dịch vụ).

E2E: `tests/test_e2e_upload.py` (`RUN_E2E=1`): app thật trên kho tạm rỗng, tải một DOCX, hỏi về nó ở trang chat, nguồn đúng file.

## Dùng chung

| File | Việc |
|---|---|
| `ingestion/text_cleaning.py` | Làm sạch text, phát hiện chữ rác; dùng bởi ingestion và eval |
| `tests/tiny_pdf.py` | Tạo PDF nhỏ cho test |
| `tests/tiny_docx.py` | Tạo DOCX nhỏ cho test |
| `ingestion/source_files.py` | `read_source(source, root)` (đọc file gốc cho nút tải, chặn đường dẫn tương đối ra ngoài dự án), `source_exists(source, root)` (kiểm tra file còn trên máy mà không đọc nội dung) |
| `tests/test_text_cleaning.py` | Test `ingestion/text_cleaning.py` |
| `tests/test_dependencies.py` | Cấm PyMuPDF (AGPL): không import, không khai báo, không lock; Python khớp lock |
| `tests/test_licenses.py` | Kiểm license dependency (không GPL mạnh) |
| `tests/test_feature_map.py` | Kiểm map này khớp code |
| `pyproject.toml` | Package và dependency (pin chính xác) |
| `requirements.lock` | Lock toàn bộ dependency |

## Lint, kiểm tra kiểu và CI

Bắt lỗi tên chưa định nghĩa, import thừa và lỗi kiểu cơ bản trước khi merge. Trạng thái: cấu hình, sửa lỗi cũ và CI xong; hai job `lint` và `test` cần repo admin bật required trong branch protection. Handoff: `docs/handoff/2026-12-24-static-analysis.md`. Cùng đợt dọn developer experience: callback chuyển trang bắt buộc, hằng chữ/hàng bảng báo cáo dùng chung (`generation/report/table.py`), bỏ code thừa, gom tham số nạp (`IndexJob`/`FileRecord`), tách `ingestion/indexing.py` và `ui/services/api_types.py`, gom quy ước về `CLAUDE.md`, cập nhật README và lọc cảnh báo `ScriptRunContext` trong `tests/__init__.py`.

- Điểm vào: `ruff check .`, `ty check ingestion retrieval generation ui conversations`, `python -m unittest discover -s tests`; CI ở `.github/workflows/ci.yml` chạy `lint` (chỉ cài Ruff) và `test` (cài `requirements.lock`, chạy unittest rồi ty) trên mọi pull request và push vào `main`.
- Hợp đồng: cấu hình Ruff nằm trong `[tool.ruff]` của `pyproject.toml` (`target-version = "py313"`, `line-length = 120`, `select = ["F", "E", "W", "I", "B", "UP", "C90", "PLE"]`); `ruff==0.17.8` và `ty==1.5.0` khai báo ở extra `dev` và pin trong `requirements.lock`. `docling-core` và `pydantic` được import trực tiếp nên khai báo trong `[project] dependencies`. `ty` kiểm bốn gói `ingestion`, `retrieval`, `generation`, `ui`; `eval/` chưa nằm trong phạm vi vì phụ thuộc tuỳ chọn.

| File | Việc |
|---|---|
| `pyproject.toml` | Dependency trực tiếp, extra `dev`, cấu hình Ruff |
| `requirements.lock` | Pin ruff và ty cùng toàn bộ dependency |
| `.github/workflows/ci.yml` | CI: job `lint` (Ruff) và `test` (unittest + ty) |
| `README.md`, `CLAUDE.md` | Lệnh lint và kiểm tra kiểu |

Test: `tests/test_app.py` kiểm ba view của app dựng không lỗi; `tests/test_dependencies.py` kiểm lock pin đúng dependency khai báo.

## Chưa có code

Thư mục mới chỉ có file init rỗng; vai trò theo `README.md`.

- `api/`: FastAPI expose pipeline (ngoài MVP; UI gọi thẳng pipeline).
