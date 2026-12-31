# Handoff: docs-chat-bot

Chatbot RAG hỏi đáp trên tài liệu tiếng Việt, app nội bộ. Hiện build demo trên macOS. Chi tiết từng tính năng ở `docs/handoff/`.

| Tính năng | Trạng thái | Chi tiết |
|---|---|---|
| Đọc tài liệu (PDF, DOCX, PPTX, XLSX) bằng Docling + Tesseract | Xong; đã merge vào `main`, đã push (gồm bản sửa ô bảng DOCX 07/12/2026) | [docs/handoff/2026-12-03-docling-tesseract-ingestion.md](docs/handoff/2026-12-03-docling-tesseract-ingestion.md) |
| Feature map (tính năng → file, test) cho agent, dùng cùng codegraph | Xong; đã merge vào `main` từ nhánh `chore/feature-map`, đã push | [docs/handoff/2026-12-04-feature-map.md](docs/handoff/2026-12-04-feature-map.md) |
| Chunking (`Element` → `Chunk` theo heading) | Xong; đã merge vào `main` từ nhánh `feat/chunking`, đã push | [docs/handoff/2026-12-05-chunking.md](docs/handoff/2026-12-05-chunking.md) |
| Embedding qua Ollama (`bge-m3`) | Xong; đã merge vào `main` từ nhánh `feat/embedding`, đã push | [docs/handoff/2026-12-07-embedding.md](docs/handoff/2026-12-07-embedding.md) |
| Lưu trữ vector LanceDB (chunk + vector + FTS) | Xong; đã merge vào `main` từ nhánh `feat/vector-store`, đã push | [docs/handoff/2026-12-07-vector-store.md](docs/handoff/2026-12-07-vector-store.md) |
| CLI nạp tài liệu (`python -m ingestion.index`) | Xong; đã merge vào `main` từ nhánh `feat/index-cli`, đã push | [docs/handoff/2026-12-09-index-cli.md](docs/handoff/2026-12-09-index-cli.md) |
| Retrieval (hybrid vector + FTS, RRF) | Xong; đã merge vào `main` từ nhánh `feat/retrieval`, đã push | [docs/handoff/2026-12-11-retrieval.md](docs/handoff/2026-12-11-retrieval.md) |
| Generation + CLI hỏi (`python -m generation.ask`), trích dẫn `[n]` | Xong; đã merge vào `main` từ nhánh `feat/generation`, đã push | [docs/handoff/2026-12-13-generation.md](docs/handoff/2026-12-13-generation.md) |
| Giao diện chat Streamlit + E2E Playwright; MVP chạy được đầu-cuối | Xong; đã merge vào `main` từ nhánh `feat/chat-ui`, đã push | [docs/handoff/2026-12-14-chat-ui.md](docs/handoff/2026-12-14-chat-ui.md) |
| Log hỏi đáp `logs/qa.jsonl` (UI + CLI) và 👍/👎 trên UI (U9) | Xong; đã merge vào `main` từ nhánh `feat/qa-log`, đã push | [docs/handoff/2026-12-17-qa-log.md](docs/handoff/2026-12-17-qa-log.md) |
| Eval chất lượng trả lời (`python -m eval.answers`) | Xong; đã merge vào `main` từ nhánh `feat/answer-eval`, đã push | [docs/handoff/2026-12-17-answer-eval.md](docs/handoff/2026-12-17-answer-eval.md) |
| Trạng thái nạp từng file (bảng `files`), cảnh báo trên UI (U11), bỏ qua file không đổi (`--force`) | Xong; đã merge vào `main` từ nhánh `feat/index-status`, đã push | [docs/handoff/2026-12-17-index-status.md](docs/handoff/2026-12-17-index-status.md) |
| Xem đoạn nguồn đầy đủ trong dialog (U6) | Xong; đã merge vào `main` từ nhánh `feat/source-view`, đã push | [docs/handoff/2026-12-17-source-view.md](docs/handoff/2026-12-17-source-view.md) |
| Tải tài liệu lên từ UI (U7) | Xong; đã merge vào `main` từ nhánh `feat/upload`, đã push | [docs/handoff/2026-12-17-upload.md](docs/handoff/2026-12-17-upload.md) |
| Chuyển sang LangChain, Phase 1 (`ChatOllama`, `OllamaEmbeddings`, `ChunkRetriever`), hành vi giữ nguyên | Xong; đã merge vào `main` từ nhánh `refactor/langchain-core`, đã push; bản trước LangChain giữ ở nhánh `v1` | [docs/handoff/2026-12-17-langchain-core.md](docs/handoff/2026-12-17-langchain-core.md) |
| Chuyển kho sang Qdrant (Docker), Phase 2: hybrid dense + BM25, RRF k = 60 phía client | Xong; đã merge vào `main` từ nhánh `refactor/qdrant-store`, đã push | [docs/handoff/2026-12-18-qdrant-store.md](docs/handoff/2026-12-18-qdrant-store.md) |
| Phase 3: sửa cách chấm eval, `eval.retrieval`, `eval.rescore --judge`, prompt "có liên quan thì trả lời" | Xong; đã merge vào `main` từ nhánh `fix/eval-scoring`, đã push | [docs/handoff/2026-12-21-eval-scoring.md](docs/handoff/2026-12-21-eval-scoring.md) |
| Phase 4: re-rank bằng cross-encoder | Xong; đã merge vào `main` từ nhánh `feat/rerank`, đã push | [docs/handoff/2026-12-21-rerank.md](docs/handoff/2026-12-21-rerank.md) |
| Sửa title tài liệu khi nạp (XLSX lấy tên file) | Xong; đã merge vào `main` từ nhánh `fix/document-titles`, đã push; cần nạp lại kho | [docs/handoff/2026-12-21-document-titles.md](docs/handoff/2026-12-21-document-titles.md) |
| Phase 5: lọc theo tài liệu (tên trong ngoặc, lọc mềm) | Xong; đã merge vào `main` từ nhánh `feat/document-filter`, đã push | [docs/handoff/2026-12-21-document-filter.md](docs/handoff/2026-12-21-document-filter.md) |
| Phase 6: multi-query (RAG-Fusion), tóm tắt mỗi tài liệu | Xong, dừng theo luật: đo trước cả hai không có lợi, không merge code; handoff đã merge vào `main` | [docs/handoff/2026-12-21-multi-query.md](docs/handoff/2026-12-21-multi-query.md) |
| Phase 7: CRAG bằng LangGraph | Xong cả 7 bước; phương án lùi (`ANSWER_MODE=graph`) không qua ngưỡng nên code chỉ ở nhánh `feat/langgraph-crag-graph` (đã push, không merge); handoff đã merge vào `main` | [docs/handoff/2026-12-21-langgraph-crag.md](docs/handoff/2026-12-21-langgraph-crag.md) |
| Giao diện thân thiện, giai đoạn 1 và 2 (thiết kế v2) + sửa review PR #1: màn hình bắt đầu, biểu đồ từ bảng nguồn, thư viện tài liệu (loại tài liệu lưu lúc nạp), tóm tắt một tài liệu, báo cáo so sánh có biểu đồ và tải file Word, font Be Vietnam Pro local, ẩn từ kỹ thuật; kèm 3 hợp đồng mẫu local + bộ eval `eval/contract_questions.json` | Xong trên working tree của nhánh `feat/friendly-ui` (chưa commit, chưa push, chưa merge); đã nạp lại kho (50 file, 287 chunk), eval 16/16 câu trong tài liệu (1 câu `out_of_scope` bị chấm ✗ do luật `NOT_FOUND`), 650 unit test xanh, E2E 10/10 xanh, ruff/ty sạch | [docs/handoff/2026-12-22-friendly-ui.md](docs/handoff/2026-12-22-friendly-ui.md) |
| Lint (Ruff), kiểm tra kiểu (ty), CI GitHub Actions và developer experience (callback bắt buộc, bảng báo cáo dùng chung, dọn code, quy ước một nơi) | Xong trên working tree nhánh `feat/friendly-ui` (chưa commit, chưa push); `ruff check`, `ty check` xanh, 650 test hiện tại xanh (lúc viết handoff riêng: 644), CI chưa chạy trên GitHub, branch protection chưa bật (cần repo admin) | [docs/handoff/2026-12-24-static-analysis.md](docs/handoff/2026-12-24-static-analysis.md) |
| Sửa issue #6 và góp ý review PR #7: facts báo cáo (ngày kết thúc/bỏ ngày bắt đầu kể cả thời hạn bằng số/chữ và biến thể `Ngày ký:`/`Ký ngày`/`hết hạn:`/`kết thúc vào`, tiền cùng loại/kỳ hạn, nhận kỳ hạn trước số/trong ngoặc kể cả bằng chữ và chữ đệm, giữ so sánh hợp lệ khi có lịch thanh toán sau kỳ hạn, chuẩn hoá 1/01 tháng), tách `periods.py`/`amounts.py`/`dates.py` trong `generation/report/`, đoán lại loại tài liệu khi chưa chọn hoặc chọn "Tự nhận diện", mặc định upload giữ loại hiện tại, giữ highlight không nguồn khi rút gọn, tải file gốc một cú bấm đọc file tươi | Xong trên nhánh `fix/issue-6-report-facts`, đã push và mở PR #7 (đợt sửa review ngày 25/12 đã commit `88cb964` và push); 693 test xanh, ruff/ty sạch | [docs/handoff/2026-12-24-issue-6-report-facts.md](docs/handoff/2026-12-24-issue-6-report-facts.md) |
| Đồng chiều cao và responsive 3 thẻ màn bắt đầu, sửa nút hero bị bóp tràn chữ | Xong trên nhánh `fix/start-screen-cards-responsive` (đã rebase lên `origin/main` sau khi PR #7 merge), đã push và mở PR #9 vào `main` (chưa merge); chỉ sửa `ui/style.css`, 696 test unit/UI xanh, test layout Playwright 3/3 xanh, ruff/ty sạch | [docs/handoff/2026-12-25-start-screen-responsive-cards.md](docs/handoff/2026-12-25-start-screen-responsive-cards.md) |
| Lưu lịch sử hội thoại SQLite theo tài khoản demo, CRUD/search/soft-delete, snapshot nguồn/rating/chart và chat memory rewrite trước retrieval; sửa lỗi review F1–F15/C1–C5 và review đợt 2 (flag `from_library`, upload dialog, merge helper) | Xong trên nhánh `feat/conversation-history`, đã rebase lên `origin/main`, đã push PR #10 tới `93f7b35`; đợt sửa review 2 đang ở working tree (chưa commit/push), 906 unit/UI test xanh (22 skip), E2E `test_e2e_conversations` 6/6, ruff/ty sạch | [docs/handoff/2026-12-25-conversation-history.md](docs/handoff/2026-12-25-conversation-history.md) |
| Phân loại câu hỏi trước khi tìm tài liệu (routing): trả lời ngay câu xã giao/phản ứng (khen/chê/chửi) hoặc hỏi về chatbot mà không tìm tài liệu/viết lại, bỏ lượt xã giao khỏi chat memory; phản ứng có REACT và thái độ không rõ POSITIVE/NEGATIVE trả câu cố định bằng code, trừ REACT+SOCIAL có attitude QUESTION hoặc lời nhờ giúp chung chung (`HELP_REPLY` qua `is_bare_help_request`); SOCIAL đơn thuần/NEGATIVE/POSITIVE không đổi, trừ SOCIAL đơn thuần có lượt trước được phân loại lại một lần không kèm lượt trước (nếu ra ASK/rỗng/lạ thì tìm tài liệu; thêm 1 lời gọi ngắn ~0,35 s cho chào hỏi/cảm ơn trong hội thoại); nếu attitude đầu trong hội thoại là QUESTION thì `small_talk_reply` hỏi lại attitude một lần không kèm lượt trước và dùng nhãn thứ hai (thêm ~0,35 s cho câu hỏi về chatbot trong hội thoại); `SOCIAL`+`NEGATIVE` cố ý vẫn trả `NEGATIVE_REPLY` (`parse_actions` chuẩn hoá nhãn bằng `normalize_label`). Sửa sau review 29/12 (vòng 1..8) nằm trong PR #13 (chưa merge). Kiểm chứng độc lập trên bản trước vòng 3: job titles 72/72, mixed 27/27, blind 60/60 SEARCH + 56/60 CHAT (đo lại sau vòng 2 và vòng 3 cùng số), ruff/ty sạch, E2E 15/15, hội thoại trình duyệt đúng; sau merge PR #14 + vòng 6 + vòng 7 + vòng 8: `eval.routing` 439/444 (SEARCH 342/342, CHAT 87/92 = 94,6%; 5 misses CHAT `ok`, `bạn đọc được file scan không?`, `phí công hỏi`, `10 điểm`, `sai bet`; không chạy lại ở vòng 8 vì route/eval không đổi), unit/UI 928 OK (23 skip), ruff/ty sạch. E2E và test độc lập bản cuối: xem mô tả PR #13. | [docs/handoff/2026-12-28-question-routing.md](docs/handoff/2026-12-28-question-routing.md) |
| Gỡ tính năng báo cáo so sánh (trang Báo cáo, ghim biểu đồ, xuất Word); app còn Trợ lý và Tài liệu | Xong trên nhánh `refactor/remove-report`, đã push và mở PR #14, đã merge vào `main`; 834 test unit/UI, 3 Qdrant, 18 E2E xanh. Các dòng báo cáo ở trên là lịch sử | [docs/handoff/2026-12-29-remove-report.md](docs/handoff/2026-12-29-remove-report.md) |
| Đổi model chat mặc định sang `gemma4:12b-mlx`; đưa đoạn tài liệu dạng kết quả tool dựng sẵn, bỏ đoạn yếu sau re-rank, chỉnh bộ phân loại câu chào cho gemma | Xong trên nhánh `feat/gemma-chat-model`, đã rebase lên `main` sau PR #13, PR #15 (chưa merge); eval 214/237 so với 183 của qwen, `note` 31/40 so với 27, `summary` 36/37 so với 32; `eval.routing` 342/342 và 87/92. Flow model tự gọi tool trượt ngưỡng, chỉ ở nhánh `feat/gemma-tool-calling` (không merge) | [docs/handoff/2026-12-29-gemma-chat-model.md](docs/handoff/2026-12-29-gemma-chat-model.md) |
| Tin nhắn nhiều tầng, người dùng vặn lại câu trả lời trước: nhận diện `ASK`+`REACT` khi có lịch sử, thêm luật viết lại và trả lời đối chiếu, sửa bẫy báo oan "không tìm thấy"; thêm bộ đo `eval.challenge` (30 ca) | Xong trên nhánh `feat/layered-messages`; PR đang được mở, chưa merge; acceptance 12 ca mới đạt ngưỡng (addressed 8/9 theo judge, dữ kiện 10/12, 0 nf oan, 0 gave_in; main 4/9, 10/12, 1, 0), còn lỗi LOT-2210; unit/UI 1008 OK (23 skip), ruff/ty sạch, E2E `test_e2e` 8, `test_e2e_conversations` 6, `test_qdrant_live` 3, `test_e2e_upload` trượt sẵn từ `main` | [docs/handoff/2026-12-30-layered-messages.md](docs/handoff/2026-12-30-layered-messages.md) |
| Sửa issue #16 và #17: khoá nút gợi ý câu hỏi khi đang hỏi/chờ và bật lại sau câu trả lời; thư viện chỉ chọn một tài liệu | Xong trên hai nhánh `fix/issue-16-suggested-questions` và `fix/issue-17-library-single-selection`, mỗi nhánh một PR vào `main` (chưa merge); 975 test unit/UI lỗi 0, 23 bỏ qua (trước là 967), ruff/ty sạch; E2E xanh, riêng bộ hội thoại cần nới giới hạn chờ 15 giây của test (có sẵn từ trước) | [docs/handoff/2026-12-30-issue-16-17.md](docs/handoff/2026-12-30-issue-16-17.md) |
| API (FastAPI) | Ngoài MVP, chưa bắt đầu (thư mục rỗng) | Không có |

## Trạng thái MVP (17/12/2026)

MVP xong, đã merge vào `main`: nạp tài liệu bằng CLI → hỏi trên Streamlit (hoặc `python -m generation.ask`) → trả lời tiếng Việt kèm trích dẫn file / trang / heading, chạy hoàn toàn local (Ollama `bge-m3` + `qwen3.5:9b-mlx`, LanceDB). Lệnh chạy và test: `README.md` mục "Chạy", "Test". File và hợp đồng từng phần: `docs/feature-map.md`. Kết quả cuối: 235 test xanh (3 E2E skip mặc định), E2E 3/3 xanh với `RUN_E2E=1`.

**Đọc file con thế nào:** mục "Trạng thái" và "Việc tiếp theo" trong mỗi file `docs/handoff/` là ảnh chụp lúc viết; nhiều việc ghi "chưa làm" ở đó đã làm ở task sau. Danh sách còn mở hiện tại là bảng dưới.

## Vấn đề còn tồn

| Mảng | Vấn đề | Nguồn chi tiết |
|---|---|---|
| Đọc tài liệu | Bỏ header/footer nên mất mã tài liệu chỉ nằm ở đó; OCR scan nằm ngang mất dấu, bảng scan vỡ; không OCR ảnh trong Office, không đọc biểu đồ ảnh | `2026-12-03-docling-tesseract-ingestion.md` |
| Đọc tài liệu | Bắt cảnh báo Docling qua root logger: nạp song song bằng thread sẽ lẫn cảnh báo | như trên |
| Chunking | Mảnh vụn biểu đồ OCR gộp vào chunk; câu dẫn tách khỏi bảng; đoạn dài hơn `max_chars` không bị cắt | `2026-12-05-chunking.md` |
| Ollama | `httpx.TimeoutException` (timeout 300 s) không đổi thành `OllamaError`: CLI ra traceback, UI ra "Có lỗi khi trả lời"; không thử lại lô embed lỗi | `ingestion/ollama.py`, `2026-12-07-embedding.md` |
| Kho Qdrant | Top-5 hybrid khác LanceDB cũ ở 141/220 câu do BM25 khác FTS ("đủ bằng chứng" 109 so với 112); hai bên cùng tạo collection lần đầu có thể lỗi; `langchain-qdrant` chặn `qdrant-client` ≥ 1.16; không lưu tên model embedding trong collection | `2026-12-18-qdrant-store.md` |
| Nạp (CLI) | File đã xoá khỏi đĩa vẫn còn chunk; file ra 0 chunk giữ hàng cũ (cố ý); hàng `files` của file đã xoá nằm lại mãi | `2026-12-09-index-cli.md`, `2026-12-17-index-status.md` |
| Tìm kiếm | BM25 khớp đúng dấu (câu không dấu chỉ còn vector); chỉ vector (184/220) cao hơn hybrid (182/220), có từ trước Phase 2 (LanceDB 184 so với 181), chưa rõ vì sao; câu cần OCR: hybrid đạt 7/23; không trả điểm số | `2026-12-11-retrieval.md` |
| Trả lời | Trích dẫn chỉ kiểm số `[n]` có tồn tại, không kiểm nội dung đúng; model đôi khi quên `[n]` (1/11); không kiểm tràn `num_ctx`; `answer_question("")` chưa kiểm lại trên Qdrant (CLI và UI đã chặn câu rỗng) | `2026-12-13-generation.md` |
| Giao diện | Một Ollama cho mọi người (hai người cùng hỏi chờ gấp đôi); log hỏi đáp không khoá file khi nhiều phiên cùng ghi, không xoay vòng; phải `streamlit run` từ thư mục dự án mới đọc `.streamlit/config.toml` (không gửi thống kê) | `2026-12-14-chat-ui.md`, `2026-12-17-qa-log.md` |
| Kiểm chứng | Chưa thử tay: gửi câu 2 khi câu 1 đang chạy; trạng thái kho rỗng trên app thật; nạp lại file khi app đang mở; đổi/bỏ 👍/👎, F5, hai tab ghi log | `2026-12-14-chat-ui.md` |
| Nền tảng | Chỉ chạy thử trên macOS; Windows chưa thử | `README.md` |

## Việc tiếp theo (ưu tiên)

1. Phase 4–7 theo `docs/handoff/2026-12-21-eval-scoring.md` (mục Việc tiếp theo). Phase 3 đã thêm `answer_evidence`, LLM chấm và sửa prompt "không tìm thấy dù đã tìm ra".
2. Dọn hàng của file đã xoá (`--prune` hoặc UI chỉ hiện file còn trên đĩa).
3. Khoá file giữa UI tải lên và CLI nạp; xoá tài liệu từ UI.
4. `api/` (FastAPI): ngoài MVP, chỉ làm khi cần client khác ngoài Streamlit.

## Tài liệu chỉ có trên máy (gitignore)

Clone mới không có các file này; quyết định chính đã chép vào handoff từng tính năng.

- `docs/plans/specs/2026-12-04-mvp-rag-local-design.md`: spec MVP.
- `docs/plans/specs/2026-12-04-ui-map.md`: UI U1–U11, luật hiển thị, backend cần cho từng lát.
- `docs/plans/2026-12-04-mvp-rag-local.md`: plan Task 0–8 (đã xong hết).
- `docs/plans/2026-12-17-qa-log.md`: plan log hỏi đáp + 👍/👎 (đã xong).
- `logs/qa.jsonl`: log hỏi đáp thật.
- `learn/01..08-*.md`, `learn/scripts/`: bài học kèm số đo thật (vì sao chọn từng tham số).
- `data/`, `.qdrant/` (kho vector), `.lancedb/` (kho cũ, để so), `.venvs/tessdata/`, `.venvs/fastembed/`: tài liệu mẫu, kho, dữ liệu OCR tiếng Việt, model BM25.
- `docs/plans/2026-12-17-langchain-phase1.md`, `docs/plans/2026-12-17-qdrant-store.md`: plan Phase 1, Phase 2.
