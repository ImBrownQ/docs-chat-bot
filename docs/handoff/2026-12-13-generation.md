# Handoff: Generation, trích dẫn và CLI hỏi (13/12/2026)

Trả lời một câu hỏi từ tài liệu đã nạp: `search` (Task 5) → prompt đánh số `[n]` → Ollama `qwen3.5:9b-mlx` → đối chiếu `[n]` về chunk → `Answer`; CLI `python -m generation.ask "câu hỏi"`. Task 6 của `docs/superpowers/plans/2026-12-04-mvp-rag-local.md`, kèm luật "message lỗi không chứa lệnh" cho `OllamaError` (sửa code của Task 2, Task 4, Task 5).

## Trạng thái

- `generation/` (prompt, citations, ollama_chat, answer, ask): xong.
- `ingestion/ollama.py` (mới, dùng chung cho embed và chat): xong; `OllamaError` có `hint`.
- `ingestion/index.py` in `Cách sửa: <hint>`; `EmptyIndexError` có `hint`: xong.
- Test: 219 test xanh. Chạy thật trên kho 208 chunk: xong.
- Chưa có UI (Task 7).

## Git

- Nhánh `feat/generation`, tách từ `main` tại `f1a4311 feat(retrieval): add hybrid search`.
- Commit `feat(generation): add answers with citations and ask CLI` trên nhánh; đã push nhánh, đã merge (fast-forward) vào `main`, đã push. Commit gồm: mới `generation/{prompt,citations,ollama_chat,answer,ask}.py`, `ingestion/ollama.py`, `tests/test_{prompt,citations,ollama_chat,answer,ask}.py`; sửa `ingestion/{embedding,index,settings}.py`, `retrieval/search.py`, `tests/test_{embedding,index,search}.py`, `docs/feature-map.md`, `handoff.md`, `docs/handoff/2026-12-11-retrieval.md`, file này.

## Cách chạy

```bash
source .venv/bin/activate
python -m unittest discover -s tests                        # 219 test, không cần Ollama
python -m generation.ask "Chính sách làm việc linh hoạt có hiệu lực từ ngày nào?"
CHAT_MODEL=qwen3.8:27b-mlx python -m generation.ask "..."   # đổi model (chưa chạy thử với 27b)
```

Cần Ollama chạy (`ollama serve`), đã `ollama pull bge-m3` và `qwen3.5:9b-mlx`, kho đã nạp (`python -m ingestion.index`). Mã thoát: 0 có câu trả lời (kể cả "không tìm thấy"), 1 kho rỗng hoặc Ollama lỗi, 2 thiếu câu hỏi.

## Kiến trúc và file chính

```
ask.main → run(question, table, embedder, chat)
  answer_question:
    search(question, table, embedder)            5 Chunk, EmptyIndexError nếu kho rỗng
    build_messages(question, chunks)             system (luật, cố định) + user ([n] (nhãn)\ntext ... Câu hỏi: ...)
    chat.complete(messages)                      POST /api/chat
    NOT_FOUND trong câu trả lời → Answer(NOT_FOUND, (), cited=True, not_found=True)
    ngược lại citations = cited_chunks(text, chunks), cited = bool(citations)
  in câu trả lời, "Nguồn:" + [n] nhãn + 120 ký tự đầu của chunk, ⚠ nếu không cited
  EmptyIndexError / OllamaError → in str(error), "Cách sửa: <hint>", mã 1
```

| File | Việc |
|---|---|
| `generation/prompt.py` | `SYSTEM_PROMPT`, `NOT_FOUND`, `build_messages` |
| `generation/citations.py` | `source_label` (`a.pdf · trang 3–4 · A > B`; trang rời `3, 5`; DOCX không trang), `cited_numbers` (`[n]`, `[1, 3]`, bỏ lặp), `cited_chunks` |
| `generation/ollama_chat.py` | `OllamaChat(client, model=CHAT_MODEL).complete(messages) -> str` |
| `generation/answer.py` | `Answer(text, citations, cited, not_found)`, `answer_question` |
| `generation/ask.py` | CLI hỏi một câu |
| `ingestion/ollama.py` | `OllamaError(message, hint)`, `ollama_client`, `post_json` |
| `ingestion/settings.py` | thêm `CHAT_MODEL` (biến môi trường, mặc định `qwen3.5:9b-mlx`) |

Hợp đồng cho Task 7 (UI):
- `answer_question(question, table, embedder, chat) -> Answer`. `citations` là tuple `(n, Chunk)`, `n` đúng số model viết. `cited is False` → cảnh báo thiếu trích dẫn. `not_found` → `text` đã là đúng câu `NOT_FOUND`, `citations == ()`: UI không phải tự cắt.
- UI hiện `str(error)` của `EmptyIndexError`/`OllamaError`, **không** hiện `error.hint` (lệnh terminal).
- `source_label(chunk)` dùng cho cả prompt và hiển thị nguồn.
- `OllamaChat` và `OllamaEmbedder` dùng chung một `ollama_client()`.

## Kết quả test / đo

- `python -m unittest discover -s tests`: `Ran 219 tests ... OK`.
- RED đã thấy: `OllamaError` chưa có `hint` (4 test), dòng `Cách sửa:` trống khi không có hint, `EmptyIndexError` chưa có `hint`, 5 module `generation.*` chưa có. Một test fail vì lỗi của chính test: bảng LanceDB rỗng có `len() == 0` nên `table or stored_table()` thay mất bảng rỗng; đã sửa thành `if table is None`.
- Chạy thật (kho 208 chunk, `qwen3.5:9b-mlx`, 13/12/2026):

| Câu hỏi | Kết quả |
|---|---|
| Chính sách làm việc linh hoạt có hiệu lực từ ngày nào? | "… 01 tháng 01 năm 2027 [3]." + nguồn `[3] chinh_sach_lam_viec_linh_hoat_2026.pdf · trang 1 · Thông tin chính sách`, mã 0 |
| Vì sao chi phí giao hàng cao hơn kế hoạch? | nội dung đúng, không `[n]` → `⚠ Câu trả lời không có trích dẫn.`, mã 0 |
| Theo biểu đồ, kênh nào có doanh thu cao nhất trong tháng 9…? | chỉ "Không tìm thấy thông tin này trong tài liệu." (phần ghi chú model thêm đã bị bỏ), mã 0 |
| Giá vé máy bay đi Đà Nẵng là bao nhiêu? | `NOT_FOUND`, mã 0 |
| `OLLAMA_URL=http://localhost:1` | "Không kết nối được Ollama." / "Cách sửa: ollama serve", mã 1 (cả `generation.ask` và `ingestion.index`) |
| `CHAT_MODEL=khong-co-model` | "Chưa có model khong-co-model." / "Cách sửa: ollama pull khong-co-model", mã 1 |
| không có câu hỏi | `Cách dùng: …`, mã 2 |

- Đo của bài học (`learn/06-generation.md`): 5 chunk ≈ 818–880 token; model đã nạp 3–7 s/câu, nạp lần đầu ~6 s; 11 câu mẫu + 3 câu ngoài tài liệu: không bịa, 1 câu quên trích dẫn, 3/3 câu ngoài tài liệu ra đúng `NOT_FOUND`. Mẫu nhỏ, không đo độ chính xác.
- Chưa chạy thật: kho rỗng qua CLI (không đổi được `DB_PATH` bằng biến môi trường; test có).

## Quyết định đã chốt

- **Message lỗi không chứa lệnh** (người dùng chốt 11/12): `str(error)` tiếng Việt cho UI; lệnh sửa ở `hint`, chỉ CLI in `Cách sửa: …`. Áp cho `OllamaError` (kết nối, thiếu model; lỗi khác không có hint) và `EmptyIndexError` (`hint = "python -m ingestion.index"`).
- **Gọi Ollama gom vào `ingestion/ollama.py`**: embed và chat cùng cách đổi lỗi HTTP thành `OllamaError`; logic dùng hai nơi thì một module (CLAUDE.md). `ingestion.embedding` vẫn import lại `OllamaError`, `ollama_client` nên chỗ cũ không phải sửa import.
- **`NOT_FOUND` thắng**: câu trả lời chứa `NOT_FOUND` → `text` chỉ còn đúng câu đó, bỏ `[n]` và ghi chú model viết thêm (đo: câu biểu đồ trả "Không tìm thấy… *Lưu ý: đoạn [1]…*"). Làm ở backend để UI và CLI giống nhau (UI map U3 sửa 13/12).
- **`cited_chunks` giữ đúng số của model** (`[(3, chunk3)]`), để `[3]` trong câu khớp `[3]` trong danh sách nguồn; số ngoài 1..len bị bỏ.
- **Tham số chat**: `think: false` (bật: cùng câu trả lời, 42 s thay vì 1.4 s); `temperature: 0` (để lặp lại được); `keep_alive: "10m"` (nạp model ~6 s); `num_ctx: 8192` vẫn gửi dù model MLX không bị Ollama cắt prompt (đúng khi đổi sang GGUF).
- **Câu hỏi đặt cuối, luật đặt đầu**: đo cùng 5 chunk, câu hỏi cuối 0.2 s đọc prompt, câu hỏi đầu 3.2 s (KV cache dùng lại phần đầu giống nhau).
- `generation.ask` không có câu hỏi → mã 2 (lỗi cách dùng), tách khỏi mã 1 (lỗi chạy).

## Giới hạn đã biết

- Trích dẫn chỉ kiểm **hình thức** (số có tồn tại): trích sai đoạn hoặc ý bịa gắn số thật không phát hiện được.
- Model đôi khi quên `[n]` (1/11 câu mẫu): chỉ cảnh báo, không gọi lại.
- Đoạn trích 120 ký tự của chunk bảng hiện nguyên markdown (`| Thuộc tính | Nội dung |…`), khó đọc.
- Không kiểm tràn `num_ctx` (`prompt_eval_count + eval_count`): chưa cần với MLX + 5 chunk.
- Câu hỏi rỗng chỉ chặn ở CLI; `answer_question("")` sẽ lỗi `ValueError` của LanceDB (UI bỏ qua câu rỗng, UI map U1).
- Prompt injection trong tài liệu: một lần thử model không bị lừa; không chứng minh an toàn.

## Việc tiếp theo

- Task 7: Streamlit UI theo `docs/superpowers/specs/2026-12-04-ui-map.md` (U1–U5).
- Sau MVP: kiểm số liệu trong câu với chunk được trích; cảnh báo tràn `num_ctx`; đoạn trích bảng dễ đọc hơn.

## File chỉ có trên máy

- `.lancedb/`: kho đã nạp, cần để chạy thật.
- `learn/06-generation.md`, `learn/scripts/generation_basics.py`: bài học và số đo (gitignore).
- `docs/superpowers/specs/2026-12-04-ui-map.md`: UI map, đã sửa U3 (bỏ phần model viết thêm khi `not_found`) và U4 (`hint`) ngày 13/12 (gitignore).
- `docs/superpowers/plans/2026-12-04-mvp-rag-local.md`: plan (gitignore).
