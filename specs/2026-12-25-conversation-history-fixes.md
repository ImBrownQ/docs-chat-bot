# Plan sửa lỗi sau review: lịch sử hội thoại

Plan gốc: `specs/2026-12-25-conversation-history.md`. File này chỉ sửa lỗi tìm thấy khi review nhánh `feat/conversation-history`, không thêm tính năng.

## 1. Cách dùng plan

- Mỗi task là một đơn vị review riêng. Làm theo thứ tự trong mỗi đợt; cột "Cần trước" ghi phụ thuộc.
- Mỗi task theo TDD: viết test → chạy thấy fail đúng lý do → sửa → chạy lại → `ruff check .` và `ty check ingestion retrieval generation ui conversations`.
- Không commit/push khi chưa được yêu cầu. Nếu được yêu cầu: mỗi task một commit, dùng message gợi ý trong bảng.
- Code trong plan là khung hướng dẫn, chưa chạy thử. Các điểm đánh dấu **(đã thử)** là đã kiểm tra với Streamlit 1.68.0 đang cài.

### Danh sách task

| Task | Việc | Lỗi review | Cần trước | Commit gợi ý |
|---|---|---|---|---|
| **Đợt 1: trước khi merge** | | | | |
| F1 | DB lịch sử hỏng không kéo sập app | 2 | – | `fix(ui): keep app usable when history db fails` |
| F2 | Schema v2: lưu chunk bảng dùng cho biểu đồ | 1 | – | `fix(conversations): store chart source tables` |
| F3 | Thu thập chunk bảng lúc hỏi | 1 | F2 | `fix(ui): capture chart tables when asking` |
| F4 | Vẽ biểu đồ từ snapshot, chọn bảng theo key | 1 | F3 | `fix(ui): keep chart table choices stable` |
| F5 | Phân biệt nguồn trùng tiêu đề | 7 | – | `fix(ui): disambiguate duplicate source titles` |
| F6 | Đổi tài khoản thì xoá dữ liệu báo cáo tạm | 8 | – | `fix(ui): clear report state on account switch` |
| **Đợt 2: không mất câu hỏi, câu trả lời, ngữ cảnh** | | | | |
| F7 | Giữ và xếp đúng thứ tự lượt chưa lưu | 3, 6 | – | `fix(ui): keep unsaved exchanges in order` |
| F8a | Nhận câu trả lời an toàn khi lượt chạy bị ngắt | 13 | F7 | `fix(ui): keep answers across interrupted reruns` |
| F8b | Trang Tài liệu dùng chung cơ chế F8a | 13, cấu trúc | F8a | `refactor(ui): share answer handling with library` |
| F8c | Tự hiện câu trả lời khi xong | 13 | F8a | `fix(ui): show late answers without a click` |
| F9 | Hội thoại bị xoá khi đang trả lời | 12 | F8b | `fix(ui): save answer when conversation was deleted` |
| F10 | Giữ câu đang gõ khi hội thoại đã bị xoá | 4 | F9 | `fix(ui): keep typed question after remote delete` |
| F11 | Lịch sử đọc lỗi thì dừng; ghép lượt chưa lưu | 5, 6 | F7 | `fix(ui): never answer follow-ups without history` |
| F12 | Rewrite giữ tên tài liệu trong ngoặc kép | rủi ro | – | `fix(generation): keep quoted names when rewriting` |
| **Đợt 3: trải nghiệm** | | | | |
| F13 | Đánh giá lưu lỗi vẫn đổi trạng thái nút | 10 | – | `fix(ui): keep rating when saving fails` |
| F14 | Tìm được chữ Việt dạng NFD | 11 | – | `fix(conversations): normalize search text` |
| F15 | Sidebar không trống khi đang trả lời | 9 | – | `fix(ui): keep conversation list while answering` |
| **Đợt 4: dọn cấu trúc, không đổi hành vi** | | | | |
| C1 | Một nơi kiểm tra tiêu đề | cấu trúc | – | `refactor(ui): reuse title validation` |
| C2 | Tách dialog khỏi `conversations.py` | cấu trúc | C1, F15 | `refactor(ui): split conversation dialogs` |
| C3 | Gom tham số vẽ câu trả lời | cấu trúc | F4, F5 | `refactor(ui): group reply render context` |
| C4 | Xoá code thừa, sửa chuỗi `\u…`, logger | cấu trúc | C1 | `chore(ui): remove unused conversation code` |
| C5 | Tách file test UI | cấu trúc | tất cả F, C1–C4 | `test(ui): split conversation ui tests` |
| V1 | Kiểm tra tổng và cập nhật tài liệu | – | tất cả | `docs: update conversation history handoff` |

### Quyết định cần bạn duyệt

Plan đang chọn phương án ghi dưới đây. Muốn đổi thì chỉ task tương ứng bị ảnh hưởng.

1. **F1:** DB lịch sử không mở được thì app chạy không có lịch sử, chỉ ghi log, không cảnh báo UI (cùng tinh thần với lựa chọn đã chốt cho lỗi lưu).
2. **F6:** đổi tài khoản xoá cả biểu đồ đã ghim, bản nháp báo cáo và danh sách tài liệu đang chọn.
3. **F9:** hội thoại bị xoá trong lúc đang trả lời thì lưu lượt đó vào một hội thoại **mới**; không khôi phục hội thoại đã xoá.
4. **F10:** câu đang gõ được đưa về ô hỏi ở màn bắt đầu để người dùng tự gửi lại. Không tự hỏi, vì câu follow-up đã mất ngữ cảnh.
5. **F8c:** người dùng bấm chỗ khác khi đang trả lời thì trang tự hiện câu trả lời lúc xong, bằng cách kiểm tra mỗi giây. Bỏ F8c thì câu trả lời vẫn không mất, nhưng chỉ hiện ở lần bấm kế tiếp.
6. **F11:** không đọc được lịch sử thì không trả lời câu follow-up. DB lỗi kéo dài thì hội thoại đang mở không hỏi tiếp được; người dùng vẫn hỏi được ở cuộc trò chuyện mới. Plan gốc chưa nói về trường hợp này.

---

# Đợt 1: trước khi merge

## F1. DB lịch sử hỏng không kéo sập app

**Hiện tại:** `connect()` gọi `shared_conversations()` không bắt lỗi. DB hỏng, bị khoá hoặc có schema mới hơn thì cả ba trang đều không mở được.

**File:** `ui/services/connection.py`, test mới `tests/test_connection.py`.

**Cách sửa**

```python
logger = logging.getLogger(__name__)


def conversations_or_none():
    """History is optional: the app still answers, lists files and builds reports without it."""
    try:
        return shared_conversations()
    except Exception:
        logger.exception("Opening the conversation database failed; running without history")
        return None
```

- Trong `connect()`: `conversations=conversations_or_none()`.
- Để `try` **ngoài** hàm có `@st.cache_resource`. Nếu bắt bên trong, `None` sẽ bị cache và app không tự phục hồi khi DB hết lỗi.
- Không cần sửa UI: `ApiClient.demo_users()` đã trả `()` khi `conversations is None`, và sidebar đã có nhánh không có tài khoản.

**Test viết trước**

- `test_unreadable_database_returns_none_and_logs`: file DB là text rác → trả `None`, có log ERROR.
- `test_newer_schema_returns_none_and_logs`: DB có `user_version=99`.
- `test_recovers_after_database_is_fixed`: lần đầu lỗi, đổi sang đường dẫn tốt → lần hai trả `ConversationClient`.
- Test phải patch `CONVERSATION_DB_PATH` sang thư mục tạm và gọi `shared_conversations.clear()` trước/sau.

**Không làm:** không tự xoá hay tạo lại DB hỏng; không retry; không đổi lỗi cấu hình `CONVERSATION_DEMO_USERS` (S1 yêu cầu báo rõ).

**Review cần xem:** log có đủ exception; `None` không bị cache.

---

## F2. Schema v2: lưu chunk bảng dùng cho biểu đồ

**Hiện tại:** lần vẽ đầu đọc đủ bảng từ Qdrant, các lần sau chỉ còn chunk đã retrieval. Vì vậy ô chọn bảng đổi nội dung, bảng nhiều phần bị thiếu dòng và **bản thiếu ghi đè snapshot trong SQLite**.

F2–F4 sửa tận gốc: chụp các chunk bảng một lần lúc hỏi, rồi mọi lần vẽ dùng đúng bản chụp đó. Cách này giữ yêu cầu S7: khôi phục không đọc lại Qdrant.

**File:** `conversations/store.py`, `conversations/snapshots.py`, `conversations/models.py`, `conversations/service.py`, `conversations/repository.py`.

**Cách sửa**

1. `store.py`: thêm migration, giữ nguyên `SCHEMA_V1` vì đã có DB v1 trên máy dev.

   ```python
   SCHEMA_VERSION = 2
   SCHEMA_V2 = ("ALTER TABLE exchange_chunks ADD COLUMN role TEXT NOT NULL DEFAULT 'retrieved'",)
   MIGRATIONS = {1: SCHEMA_V1, 2: SCHEMA_V2}
   ```

2. `models.py`: thêm hằng `ROLE_RETRIEVED = "retrieved"`, `ROLE_CHART_TABLE = "chart_table"`; thêm trường cuối `table_chunks: tuple = ()` (tuple các `Chunk`) vào `ExchangeDraft` và `StoredExchange`.
3. `snapshots.py`:
   - `insert_chunk_snapshots(connection, exchange_id, snapshots, role=ROLE_RETRIEVED)` ghi thêm cột `role`.
   - `load_chunk_snapshots(connection, exchange_id, role=ROLE_RETRIEVED)` lọc theo `role`.
4. `service.append_exchange`: sau khi ghi chunk retrieval, ghi `draft.table_chunks` với `ROLE_CHART_TABLE`. Khoá chính là `(exchange_id, position)`, nên `position` của nhóm này bắt đầu từ `len(stored_chunks)`. Vẫn trong cùng transaction.
5. `repository.stored_exchange_from_row`: đọc nhóm `chart_table` vào `table_chunks`. `answer.chunks` chỉ lấy nhóm `retrieved`.

**Test viết trước**

- `test_conversation_store.py`: tạo DB bằng `MIGRATIONS[1]` có sẵn một chunk → `initialize()` → version 2, chunk cũ còn nguyên và có role `retrieved`.
- `test_conversation_service.py`: round-trip exchange có `table_chunks`; `answer` đọc lại **bằng đúng** bản gốc, không lẫn chunk bảng.
- `test_conversation_concurrency.py`: lỗi khi ghi chunk bảng → rollback cả exchange.

**Không làm:** không sửa `SCHEMA_V1`; không bù dữ liệu cho exchange cũ (`table_chunks` rỗng, F4 có nhánh dự phòng); không cứu snapshot biểu đồ đã bị ghi thiếu trước đó.

**Review cần xem:** migration chạy trên bản sao DB v1 thật; `answer.chunks` và citation không đổi.

---

## F3. Thu thập chunk bảng lúc hỏi

**File:** module mới `ui/services/chart_sources.py`; `ui/services/exchange_flow.py`, `ui/services/api_types.py`, `ui/services/conversation_service.py`, `ui/components/answer.py`; test mới `tests/test_chart_sources.py`.

**Vì sao cần module mới:** việc chọn chunk đang nằm ở `ui/components/answer.py`, mà `services/` không được import `components/` (`tests/test_ui_layers.py`).

**Cách sửa**

1. Chuyển `CHART_WORDS` và `asks_for_chart` từ `answer.py` sang `chart_sources.py`; `answer.py` import lại từ đó.
2. Chuyển `TABLE_KIND` từ `ui/components/charts/table_data.py` sang `chart_sources.py`; `table_data.py`, `answer.py`, `sources.py` import lại từ đó. Giữ một định nghĩa, không chép chuỗi `"table"`.
3. Thêm hàm chọn chunk:

   ```python
   def chart_table_chunks(question, answer, load_chunks):
       """Every part of the tables a chart may use, in reading order: all tables of the retrieved sources when
       the question asks for a chart, else only the cited tables."""
   ```

   - Hỏi biểu đồ: mọi chunk bảng của các source trong `answer.chunks`.
   - Không hỏi biểu đồ: mọi phần của bảng được trích, so theo `(source, table_id)`; chunk không có `table_id` thì lấy chính nó.
   - Không có bảng liên quan thì trả `()` và **không gọi** `load_chunks`.
   - `load_chunks(source)` rỗng (Qdrant lỗi) thì dùng chunk bảng có sẵn trong `answer.chunks`.
4. `Exchange` thêm `table_chunks: tuple = ()`; `draft_from_exchange` và `exchange_from_stored` chuyển tiếp trường này.
5. Trong `ask()` và `summarize()`: khi có answer thì điền `table_chunks=chart_table_chunks(question, answer, api.document_chunks)` trước `save_exchange`. Hàm này lỗi bất ngờ thì log và dùng `()`; không được làm mất câu trả lời.

**Test viết trước**

- Tài liệu 2 bảng, retrieval ra 1: hỏi biểu đồ → đủ 2 bảng.
- Bảng 2 phần, trích phần 1, không hỏi biểu đồ → đủ 2 phần, không có bảng khác.
- Trả lời chỉ trích văn xuôi → `()` và `load_chunks` không được gọi.
- `load_chunks` trả rỗng → dùng chunk đã retrieval.
- `test_ui_layers` vẫn pass.

**Không làm:** không đổi thuật toán đọc bảng trong `table_data.py`; không đưa `table_chunks` vào prompt, history hoặc QA log.

---

## F4. Vẽ biểu đồ từ snapshot, chọn bảng theo key

**File:** `ui/components/answer.py`, `ui/components/exchange.py`, `ui/views/chat.py`, `ui/components/charts/maker.py`, `tests/test_conversation_ui.py`.

**Cách sửa**

1. `render_charts` nhận `table_chunks`. `cited_table_chunks` và `document_table_chunks` lấy chunk từ tuple này; rỗng thì dùng `answer.chunks` (exchange tạo trước F2).
2. Xoá tham số `load_chunks` khỏi `render_answer`/`render_charts`, và xoá `restored` khỏi `render_reply`, `render_exchange`, `render_new_exchange`, `render_chat`. Lượt mới và lượt khôi phục đi chung một đường.
3. `pick_table`: option là `table_key`, không phải số thứ tự.

   ```python
   labels = {choice[0]: choice[3] for choice in choices}
   keys = list(labels)
   default_index = keys.index(initial_choice_key) if initial_choice_key in keys else 0
   chosen_key = st.selectbox(TABLE_LABEL, keys, index=default_index, key=f"chart-table-{key}",
                             format_func=labels.get)
   ```

   Hai bảng có nhãn giống nhau vẫn chọn đúng **(đã thử bằng AppTest)**.
4. Sửa test cũ `test_default_saved_updates_in_place…`: `set_value(1)` đổi thành `set_value("data/bang.pdf|data/bang.pdf#table-2")`.

**Test viết trước** (retriever giả chỉ trả chunk đầu)

- Hỏi "Vẽ biểu đồ", chọn bảng 2 → ô chọn còn đủ 2 bảng, biểu đồ là bảng 2, chạy lại vẫn là bảng 2.
- Bảng 2 phần 4 dòng: sang bảng khác rồi quay lại → vẫn đủ 4 dòng, snapshot trong SQLite cũng đủ 4 dòng.
- Mở lại bằng session mới với Qdrant rỗng → vẫn đủ danh sách bảng.
- Exchange không có `table_chunks` → vẫn vẽ được từ `answer.chunks`.

**Không làm:** không thiết kế lại thẻ biểu đồ; không bỏ `document_chunks` khỏi `ApiClient` (F3 đang dùng).

**Review cần xem:** không còn `restored` hay `load_chunks` trong `ui/components` và `ui/views`.

---

## F5. Phân biệt nguồn trùng tiêu đề

**Hiện tại:** `snapshot_display_names` chỉ xét trùng tiêu đề trong một exchange. Hai hợp đồng cùng tiêu đề nhưng chỉ một file được trích thì card nguồn ghi tiêu đề chung.

**File:** `ui/components/exchange.py`, `ui/views/chat.py`, `tests/test_conversation_ui.py`.

**Cách sửa:** gộp tiêu đề thư viện với tiêu đề snapshot rồi mới gọi `display_names`, để việc xét trùng tính trên toàn bộ tài liệu.

```python
def snapshot_display_names(exchange, titles):
    """Titles captured with the exchange win over the library's, and duplicates are checked across both."""
    merged = dict(titles)
    if exchange.answer is not None:
        for chunk in exchange.answer.chunks:
            if chunk.title:
                merged[chunk.source] = chunk.title
    return display_names(merged)
```

- Truyền `titles` (đã có trong `render_chat`) xuống `render_exchange`/`render_new_exchange` thay cho `names`. `names` của thư viện chỉ còn dùng cho sidebar.
- Citation luôn lấy từ `answer.chunks` (`cited_chunks`), nên bỏ được vòng lặp thứ hai qua `citations`.

**Test viết trước**

- Hai file cùng tiêu đề, chỉ trích một → nhãn nguồn là tên file dễ đọc, không phải tiêu đề chung.
- Giữ pass `test_snapshot_sources_ignore_reindexed_document_and_missing_qdrant`: đổi tiêu đề sau khi hỏi thì vẫn hiện tiêu đề lúc hỏi.

**Không làm:** không sửa `display_names`; không đổi `source_label` trong prompt.

---

## F6. Đổi tài khoản thì xoá dữ liệu báo cáo tạm

**Hiện tại:** biểu đồ A đã ghim vẫn còn khi chuyển sang B và có thể vào file Word của B.

**File:** `ui/state/report.py`, `ui/state/session.py`, `tests/test_conversation_ui.py`.

**Cách sửa**

```python
def clear_report_state():
    for key in (CHARTS_KEY, SELECTED_KEY, DRAFT_KEY, VERSIONS_KEY):
        st.session_state.pop(key, None)
```

Gọi hàm này trong `switch_account()`. Cả hai file cùng lớp `state/` nên không phá luật phân lớp.

**Test viết trước:** user-a ghim biểu đồ, có bản nháp và tài liệu đang chọn → chuyển user-b → cả bốn key không còn. Chuyển hội thoại trong cùng tài khoản → biểu đồ đã ghim **vẫn còn**.

**Không làm:** không lưu bản nháp hoặc biểu đồ ghim theo tài khoản (ngoài phạm vi plan gốc).

---

# Đợt 2: không mất câu hỏi, câu trả lời, ngữ cảnh

## F7. Giữ và xếp đúng thứ tự lượt chưa lưu

**Hiện tại:**
- Câu đầu lưu lỗi có `conversation_id=""`. Câu sau lưu được thì hội thoại mới có id, câu đầu không còn khớp nên biến mất.
- Lượt lưu lỗi ở giữa luôn bị nối xuống cuối: 1, 3, 2.

**File:** `ui/services/exchange_flow.py`, `ui/state/session.py`, `tests/test_conversation_ui.py`.

**Cách sửa**

1. Trong `ask()`/`summarize()`: gán `created_at=now_text()` khi tạo `Exchange` (dùng lại hàm trong `conversations/models.py`). Chuỗi UTC cùng định dạng nên so sánh trực tiếp được với exchange đọc từ DB.
2. `merge_exchanges`: sau khi bỏ trùng theo `record_id`, trả `sorted(merged, key=attrgetter("created_at"))`.
3. Thêm vào `state/session.py`:

   ```python
   def move_transients(old_id, new_id):
       """Unsaved exchanges follow their conversation when it gets an id, or lose it when it is deleted."""
       items = st.session_state.get(TRANSIENT_KEY, [])
       moved = [replace(item, conversation_id=new_id) if item.conversation_id == old_id else item
                for item in items]
       st.session_state[TRANSIENT_KEY] = moved
   ```

4. `record_asked_exchange`: hỏi từ màn mới (`target_conversation_id == ""`) mà exchange có id → gọi `move_transients("", exchange.conversation_id)`.

**Test viết trước**

- Câu 1 lưu lỗi, câu 2 lưu được → sau `app.run()` thấy `["Câu 1", "Câu 2"]`.
- Câu 2 trong ba câu lưu lỗi → thứ tự 1, 2, 3.
- Bấm "Cuộc trò chuyện mới" → lượt chưa lưu của màn trước không sang hội thoại mới (hành vi hiện tại).

**Không làm:** không tự lưu lại lượt lỗi vào SQLite; không cảnh báo UI; vẫn chấp nhận mất sau refresh/restart.

---

## F8a. Nhận câu trả lời an toàn khi lượt chạy bị ngắt

**Hiện tại (đã đọc mã Streamlit 1.68.0, chưa tái hiện trên trình duyệt):**

- `runner.fastReruns` mặc định bật và dự án không đổi. Người dùng bấm widget khác thì lượt mới chạy ngay ở **thread khác**, trong khi lượt cũ vẫn chờ `api.ask`.
- Lượt cũ bị dừng ở lệnh Streamlit kế tiếp. Ghi `st.session_state` cũng tính, vì `SafeSessionState.__setitem__` gọi `_yield_callback()` trước khi ghi. `record_asked_exchange` vì thế có thể bị dừng trước khi nhớ hội thoại mới.

**File:** `ui/state/session.py`, `ui/components/exchange.py`, `ui/views/chat.py`, `tests/test_conversation_ui.py`.

**Cách sửa:** lấy sẵn một list trong session **trước** khi hỏi, sau đó chỉ `append` vào list đó. `append` là thao tác Python thường nên không bị ngắt.

```python
@dataclass(frozen=True)
class AnsweredExchange:
    exchange: Any
    asked_in: str       # conversation id when the question was sent, empty for a new one
    generation: int     # changes when the user opens another conversation or starts a new one


def answered_box():
    return st.session_state.setdefault(ANSWERED_KEY, [])
```

Tại `render_new_exchange`, **bên trong** `with st.spinner(...)` vì thoát spinner cũng là một lệnh Streamlit:

```python
box = answered_box()
generation = load_generation()
exchange = api.ask(...)
box.append(AnsweredExchange(exchange, conversation_id, generation))   # no st call before this line
history.append(exchange)
settle_answered()
```

`settle_answered()` thay `record_asked_exchange`, gọi ở hai chỗ: ngay sau `append`, và đầu `render_chat` để nhặt câu trả lời của lượt bị ngắt. Với mỗi mục trong bản sao của list:

1. `target = exchange.conversation_id or asked_in`.
2. `generation` còn khớp và có `target`: chọn hội thoại `target`; nếu `target != asked_in` thì gọi `move_transients(asked_in, target)`.
3. Chưa có `exchange_id` (chưa lưu): gọi `add_transient`. Ngoại lệ: `target` rỗng và `generation` đã đổi thì bỏ, vì người dùng đã rời màn đó.
4. Gỡ **đúng mục vừa xử lý** khỏi list. Không `clear()` cả list, vì thread cũ có thể vừa thêm mục mới.

Xử lý lại cùng một mục phải ra cùng kết quả, vì chính hàm này cũng có thể bị ngắt.

`switch_account()` phải `pop(ANSWERED_KEY)`, **không** `.clear()` list: thread cũ còn giữ list đó, nếu dùng lại thì câu trả lời của A lọt sang B.

**Test viết trước**

- Box có sẵn một mục đã lưu → `render_chat` hiện câu trả lời, chọn đúng hội thoại, box rỗng.
- Như trên nhưng exchange chưa lưu → câu trả lời vẫn hiện.
- Mục có `generation` cũ → không kéo người dùng về hội thoại cũ.
- Lấy tham chiếu box, đổi tài khoản, rồi `append` vào tham chiếu cũ → tài khoản mới không thấy gì.
- Mục mới được thêm trong lúc `settle_answered` chạy → không bị mất.
- Giữ pass `ImmediateHistoryAppendTest`.

**Review cần xem:** giữa `api.ask` và `box.append` không có lệnh `st.*` nào, kể cả thoát spinner.

---

## F8b. Trang Tài liệu dùng chung cơ chế F8a

**File:** `ui/views/library.py`, `tests/test_conversation_ui.py`.

**Cách sửa**

- `summarize_into_history` dùng `answered_box()` và `settle_answered()` thay cho đoạn tự ghi `CONVERSATION_KEY` và gọi `add_transient`.
- Hiện hàm này xử lý kết quả **sau** khi thoát spinner. Chuyển `box.append(...)` vào bên trong.
- Chọn tài khoản mặc định bằng `ensure_active_user(users)`; không tự ghi `USER_KEY`/`ACTIVE_USER_KEY`.

**Test viết trước:** mở thẳng trang Tài liệu rồi tóm tắt → lưu vào tài khoản đầu tiên và mở đúng hội thoại. Giữ pass `SummarizeNavigationTest`.

**Review cần xem:** `library.py` không còn ghi trực tiếp key của session hội thoại.

---

## F8c. Tự hiện câu trả lời khi xong

**Vì sao cần:** sau F8a câu trả lời không mất. Nhưng nếu người dùng bấm chỗ khác, lượt mới vẽ xong **trước** khi câu trả lời về, và không có gì làm trang vẽ lại.

**File:** `ui/state/session.py`, `ui/components/exchange.py`, `ui/views/chat.py`, `ui/views/library.py`.

**Cách sửa**

1. Lấy sẵn list `waiting` trong session như `answered_box()`. Thêm một mục trước `api.ask`/`api.summarize`, gỡ trong `finally`, sau khi đã `box.append`.
2. Cuối `render_chat`, nếu lượt này không hỏi gì mà `waiting` hoặc box còn mục, vẽ một fragment nhỏ:

   ```python
   @st.fragment(run_every=1)
   def watch_for_answer():
       if answered_box():
           st.rerun()
       if waiting_questions():
           st.caption(STILL_ANSWERING)
   ```

3. `switch_account()` cũng `pop` list này.

**Test viết trước:** `waiting` có mục → có dòng "Đang trả lời…"; không có mục nào → không vẽ fragment; `api.ask` ném lỗi → `waiting` vẫn được dọn.

**Kiểm tra tay (bắt buộc, AppTest không mô phỏng được hai thread):** gửi câu đầu, gõ vào ô tìm hội thoại khi đang trả lời. Câu trả lời phải tự hiện trong khoảng một giây sau khi xong.

**Không làm:** không realtime giữa thiết bị; không tắt `fastReruns`, vì khi đó mọi thao tác phải chờ model trả lời xong.

---

## F9. Hội thoại bị xoá khi đang trả lời

**Hiện tại:** lưu gặp `ConversationNotFound`, exchange thành tạm gắn với id đã xoá, lượt chạy sau không tìm thấy nên câu trả lời biến mất.

**File:** `ui/services/exchange_flow.py`, `ui/views/chat.py`, `tests/test_conversation_api.py`, `tests/test_conversation_ui.py`.

**Cách sửa**

1. `save_exchange` bắt riêng `ConversationNotFound` trước `except Exception`: ghi log INFO rồi thử `append_exchange` **một lần** với `conversation_id=""`. Lần hai lỗi thì đi theo nhánh lỗi lưu hiện có và trả exchange với `conversation_id=""`.
2. `settle_answered` (F8a) tự chọn hội thoại mới vì `target != asked_in`.
3. Nhánh `LookupError` trong `load_history_for_view`: gọi `move_transients(conversation_id, "")` trước khi bỏ chọn, để lượt chưa lưu trước đó vẫn hiện.

**Test viết trước**

- Chat giả xoá hội thoại ngay trong `invoke` → câu trả lời nằm ở hội thoại mới, hội thoại cũ vẫn có `deleted_at`.
- Tóm tắt từ trang Tài liệu khi hội thoại đã bị xoá → mở Trợ lý thấy bản tóm tắt.
- `summarize` của user-a với `conversation_id` thuộc user-b → lưu vào hội thoại mới của user-a, dữ liệu user-b không đổi. (Không dùng `ask` cho test này: sau F11, `ask` dừng ngay khi không đọc được history.)

**Không làm:** không khôi phục hội thoại đã xoá; không retry với lỗi khác.

---

## F10. Giữ câu đang gõ khi hội thoại đã bị xoá

**Hiện tại:** app phát hiện hội thoại không còn, vẽ màn bắt đầu và không đọc `chat_input`, nên câu vừa gửi mất im lặng.

**File:** `ui/views/chat.py`, `tests/test_conversation_ui.py`.

**Cách sửa**

1. Đặt key cho ô chat: `st.bottom.chat_input(..., key=CHAT_INPUT_KEY)`.
2. Trong nhánh `LookupError`, **trước** `select_conversation("")` (hàm này xoá câu chờ), đọc `st.session_state.get(CHAT_INPUT_KEY) or take_question()`. Giá trị đọc được trước khi widget được vẽ **(đã thử)**.
3. Có câu hỏi thì gán vào `st.session_state[HERO_INPUT_KEY]` trước khi vẽ màn bắt đầu **(đã thử)**, và hiện `st.info("Hội thoại này không còn nữa. Câu hỏi của bạn vẫn được giữ ở ô bên dưới.")`.
4. Nếu sau F9 vẫn còn lượt tạm để hiện (không vào màn bắt đầu), câu đi theo luồng hỏi bình thường. Câu gõ vẫn do `chat_input` trả về. Câu từ nút đã bị `take_question()` lấy ra, nên phải `queue_question` lại **sau** `select_conversation("")`; không xếp lại câu gõ, tránh hỏi hai lần.

**Test viết trước**

- A mở hội thoại, B xoá, A gửi câu → ô hero chứa đúng câu, có thông báo, model **không** được gọi.
- Bấm gửi ở ô hero → tạo hội thoại mới, hỏi đúng một lần.
- Câu đến từ nút gợi ý (`queue_question`) cũng được giữ, cả khi vào màn bắt đầu lẫn khi còn lượt tạm; mỗi câu chỉ hỏi một lần.

**Không làm:** không tự gửi lại; không hiện hai ô hỏi cùng lúc.

---

## F11. Lịch sử đọc lỗi thì dừng; ghép lượt chưa lưu

**Hiện tại:**
- `load_history` gặp lỗi trả `()`, nên câu "Còn phạt thì sao?" đi thẳng vào retrieval.
- Lượt đang hiện nhưng chưa lưu không có trong ngữ cảnh.

**File:** `ui/services/exchange_flow.py`, `ui/services/conversation_service.py`, `ui/services/api_client.py`, `ui/components/exchange.py`, `tests/test_conversation_api.py`.

**Cách sửa**

1. `ApiClient.ask(question, user_id="", conversation_id="", unsaved=())`; `unsaved` là các `Exchange` tạm của hội thoại hiện tại.
2. `ConversationClient.history_turns` đổi thành `history_exchanges`, trả exchange thay vì turn, để ghép được với `unsaved`.
3. `load_history`:
   - Không có `conversation_id` → chỉ dùng `unsaved`.
   - Có → ghép đã lưu với `unsaved`, xếp theo `created_at`, rồi `turns_from_exchanges`. Giới hạn 5 lượt/4.000 ký tự vẫn do `select_history` lo.
   - Lỗi đọc → log rồi raise `HistoryError` (khai báo trong `exchange_flow.py`).
4. `ask()` bắt `HistoryError` → `error=SAFE_REWRITE_ERROR`; không rewrite, không retrieval, không gọi model. Vẫn ghi QA log và vẫn thử lưu exchange.
5. `render_new_exchange` truyền `unsaved=transient_for(conversation_id)`. Lấy giá trị này trước khi gọi `api.ask`. Nhánh không có tài khoản giữ nguyên `api.ask(question)`.

**Test viết trước**

- `history_exchanges` ném lỗi → `retriever.queries` và `chat.sent` không tăng, `exchange.error == SAFE_REWRITE_ERROR`, QA log có dòng lỗi.
- Câu 1 lưu lỗi, hỏi câu 2 → prompt rewrite chứa câu 1 và câu trả lời của nó.
- 1 lưu, 2 lưu lỗi, 3 lưu → câu 4 thấy history đúng thứ tự 1, 2, 3.
- Exchange tạm có lỗi/notice không vào history.
- Hội thoại khác không lọt vào history (test hiện có vẫn pass).

**Không làm:** không fallback sang câu gốc; không để `services/` import `ui.state`.

---

## F12. Rewrite giữ tên tài liệu trong ngoặc kép

**Hiện tại (rủi ro, chưa thấy với model thật):** `quoted_source` lọc theo tên trong ngoặc kép, nhưng từ lượt hai nó chỉ nhận câu do model viết lại. Model bỏ ngoặc kép thì bộ lọc mất tác dụng.

**File:** `generation/rewrite.py`, `tests/test_generation_rewrite.py`.

**Cách sửa**

1. Thêm vào `REWRITE_SYSTEM_PROMPT`: "Giữ nguyên văn mọi cụm trong ngoặc kép của câu hỏi, kể cả dấu ngoặc."
2. Không tin hoàn toàn vào prompt; kiểm tra lại bằng code, dùng `quoted_phrases` có sẵn trong `retrieval/document_filter.py`:

   ```python
   def keep_quoted_phrases(question, rewritten):
       """Retrieval filters by the quoted document name, so a phrase the model dropped is put back."""
       kept = quoted_phrases(rewritten)
       missing = [phrase for phrase in quoted_phrases(question) if phrase not in kept]
       for phrase in missing:
           rewritten = f"{rewritten} “{phrase}”"
       return rewritten
   ```

**Test viết trước**

- Model giả bỏ ngoặc kép → kết quả vẫn có cụm đó, `quoted_source` trả đúng file.
- Model giữ đúng cụm → câu không bị thêm gì.
- Đổi kiểu ngoặc (`"…"` thành `“…”`) → coi là đã giữ.
- Câu không có ngoặc kép → không đổi.

**Kiểm tra với model thật:** hỏi một câu, sau đó bấm gợi ý "Nội dung chính của “…” là gì?" và xem nguồn có đúng file không. Ghi kết quả vào handoff.

---

# Đợt 3: trải nghiệm

## F13. Đánh giá lưu lỗi vẫn đổi trạng thái nút

**Hiện tại:** SQLite lỗi thì `apply_rating` đọc lại DB và ghi đè bằng trạng thái cũ, dù `qa.jsonl` đã có dòng mới.

**File:** `ui/components/exchange.py`, `ui/services/exchange_flow.py`, `ui/services/api_types.py`, `tests/test_conversation_ui.py`, `tests/test_conversation_api_features.py`.

**Cách sửa:** key `rating-value-<record_id>` chỉ giữ đánh giá **chưa lưu được** (hoặc chế độ không có tài khoản), và được ưu tiên hơn giá trị DB.

```python
def apply_rating(exchange, rating, api, user_id=""):
    if not user_id or not exchange.exchange_id:
        recording_rating(exchange.record_id, rating, api)
        return
    updated = api.rate(exchange.record_id, rating, user_id=user_id, exchange_id=exchange.exchange_id)
    if updated is None:                  # not saved: show the click until this session ends
        _remember_rating(exchange, rating)
        return
    _remember_rating(exchange, None)     # saved: SQLite is the truth again
    replace_history_exchange(updated)
```

- `api.rate` hiện trả `None` cho cả "lưu lỗi" và "bị từ chối" (exchange của người khác, hội thoại đã xoá). Đổi nhánh bị từ chối trong `exchange_flow.rate` thành raise `RatingRejectedError` (khai báo ở `api_types.py`); UI bắt lỗi này và **không** sáng nút. Cập nhật các test đang chờ `None` ở nhánh từ chối.
- `render_rating`: đọc session trước, không có mới dùng `exchange.rating`.
- Bỏ lần `load_conversation` sau khi đánh giá, vì `api.rate` đã trả exchange mới.

**Test viết trước**

- DB đang `up`, bấm `down` nhưng lưu lỗi → nút `down` sáng, `qa.jsonl` thêm đúng một dòng.
- Đánh giá bị từ chối → nút không sáng, `qa.jsonl` không thêm dòng.
- Lưu được lần sau → key session bị xoá, nút theo DB.
- Giữ pass `test_rating_click_passes_ids_persists_and_rerenders_persisted_state` (gồm phần thiết bị khác đổi đánh giá).

**Không làm:** không tự lưu lại đánh giá lỗi; không cảnh báo UI.

---

## F14. Tìm được chữ Việt dạng NFD

**File:** `conversations/store.py`, `conversations/repository.py`, `tests/test_conversation_service.py`.

**Cách sửa:** dùng lại `clean_text` của `ingestion/text_cleaning.py` (đã chuẩn hoá NFC) ở **một** hàm cho cả hai phía so sánh:

```python
def search_text(value):
    return clean_text(value or "").casefold()
```

- `store.connect()`: `create_function("search_text", 1, search_text)`; đổi tên hàm trong câu SQL.
- `search_conversations`: `folded = search_text(query)`.

**Test viết trước:** lưu NFC tìm NFD, và ngược lại, trên cả tiêu đề, câu hỏi, câu trả lời; từ khoá chỉ có khoảng trắng → trả danh sách đầy đủ.

**Không làm:** không tìm không dấu; không thêm FTS; không sửa dữ liệu đã lưu.

---

## F15. Sidebar không trống khi đang trả lời

**Hiện tại:** `list_slot = st.empty()` xoá danh sách ở đầu lượt chạy, còn danh sách chỉ được vẽ sau `api.ask`.

**File:** `ui/components/conversations.py`, có thể thêm `ui/views/chat.py`.

**Cách sửa:** đổi `st.empty()` thành `st.container()`; `render_conversation_list` dùng `with list_slot:`. Dự kiến trình duyệt giữ các nút cũ trong container tới khi có nội dung mới. **Điểm này chưa thử, phải xác nhận trên trình duyệt trước khi nhận task.**

**Phương án dự phòng** nếu nút cũ vẫn biến mất: vẽ danh sách trước `api.ask`, và gọi `st.rerun()` sau khi trả lời xong để cập nhật tên/thứ tự. Phải kiểm tra lại phần tự cuộn tới câu hỏi.

**Không dùng cách vẽ danh sách hai lần trong một lượt chạy:** Streamlit báo `StreamlitDuplicateElementKey` kể cả khi vẽ lại vào cùng `st.empty()` **(đã thử)**.

**Kiểm tra**

- Trình duyệt: gửi câu hỏi dài, danh sách vẫn thấy trong lúc chờ; bấm hội thoại khác vẫn chuyển được và câu trả lời không mất (nhờ F8a, F8c).
- Thêm assertion vào `tests/test_e2e_conversations.py`: nút hội thoại vẫn hiện khi spinner đang chạy.
- AppTest hiện có: danh sách có hội thoại mới ngay sau câu đầu.

---

# Đợt 4: dọn cấu trúc, không đổi hành vi

## C1. Một nơi kiểm tra tiêu đề

**File:** `ui/components/conversations.py`, `ui/services/api_types.py`, `ui/config.py`, `tests/test_conversation_ui.py`.

- Xoá `validate_conversation_title`, `TITLE_EMPTY_MESSAGE`, `TITLE_TOO_LONG_MESSAGE`, `SAFE_TITLE_ERROR_MESSAGES`, `_title_value_error_message`, `CONVERSATION_TITLE_MAX_CHARS`.
- Xuất lại `InvalidTitleError` qua `ui/services/api_types.py` (UI không import thẳng `conversations`).
- `_save_rename`: `except InvalidTitleError` → hiện `str(failure)`; `except Exception` → log và hiện `SERVICE_ERROR`.
- Sửa test cũ: trường hợp `ValueError` thường mang thông báo tiêu đề nay hiện `SERVICE_ERROR`; chỉ `InvalidTitleError` được hiện nguyên văn.

**Review cần xem:** giới hạn 60 ký tự chỉ còn ở `conversations/models.py`.

## C2. Tách dialog khỏi `conversations.py`

- Chuyển dialog đổi tên/xoá, các hằng `RENAME_*`/`DELETE_*` và `_render_open_dialogs` sang `ui/components/conversation_dialogs.py`.
- Chỉ di chuyển, không đổi logic hay key widget. Cả hai file dưới khoảng 200 dòng.
- Thêm file mới vào `docs/feature-map.md` (`tests/test_feature_map.py` kiểm tra).

## C3. Gom tham số vẽ câu trả lời

- Tạo dataclass `ReplyContext(api, user_id, exchange_id, saved_charts, chart_key)` trong `ui/components/`; truyền một object qua `render_answer` → `render_charts` → `render_chart_maker` → `_render_card` → `persist_card_chart`.
- `persist_charts` thành property: có `api`, `user_id` và `exchange_id`.
- Mục tiêu: không hàm nào trong chuỗi này quá 7 tham số. Không thêm lớp trừu tượng khác.

## C4. Xoá code thừa, sửa chuỗi, logger

- `ui/state/session.py`: xoá `SELECTED_USER_KEY`, `SELECTED_CONVERSATION_KEY`, `ACTIVE_CONVERSATION_KEY`, `clear_history`.
- `InvalidExchangeError`: cho `status_of` raise lỗi này thay cho `ValueError` trần. Nó kế thừa `ValueError` nên test cũ vẫn đúng.
- `ui/components/sidebar.py`, `ui/components/exchange.py`, `tests/test_conversation_ui.py`: đổi `\u…`/`\x…` về chữ Việt có dấu bình thường.
- `ui/services/exchange_flow.py`: dùng `logging.getLogger(__name__)`; đổi `assertLogs("ui.services.api_client")` ở các test liên quan. Riêng test đọc chunk lỗi trong `ApiClient` giữ tên cũ.
- Grep từng tên trước khi xoá để chắc không còn nơi dùng.

## C5. Tách file test UI

- Tách `tests/test_conversation_ui.py` (866 dòng, sẽ dài thêm) theo nhóm: `test_conversation_sidebar_ui.py`, `test_conversation_restore_ui.py`, `test_conversation_chart_ui.py`, `test_conversation_memory_ui.py`.
- Hàm dùng chung (`build_env`, `ask`, `user_questions`…) chuyển vào `tests/conversation_ui_helpers.py`.
- Chỉ di chuyển. Số test trước và sau phải bằng nhau. Cập nhật feature map.

---

## V1. Kiểm tra tổng và cập nhật tài liệu

```bash
python -m unittest discover -s tests
ruff check .
ty check ingestion retrieval generation ui conversations
RUN_QDRANT=1 python -m unittest tests.test_qdrant_live -v
RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload tests.test_e2e_conversations -v
```

Kiểm tra tay trên trình duyệt:

- [ ] Hỏi "Vẽ biểu đồ" với tài liệu nhiều bảng, đổi qua lại, refresh.
- [ ] `CONVERSATION_DB_PATH` trỏ vào file hỏng: cả ba trang vẫn mở.
- [ ] Hai trình duyệt cùng tài khoản: xoá hội thoại ở một bên khi bên kia đang gõ và khi đang trả lời.
- [ ] Gõ vào ô tìm hội thoại khi câu đầu đang được trả lời: câu trả lời tự hiện khi xong.
- [ ] Danh sách hội thoại vẫn hiện khi đang trả lời.
- [ ] Follow-up có tên file trong ngoặc kép với model thật.

Tài liệu:

- [ ] `docs/feature-map.md`: file mới, schema v2, hợp đồng `ask(..., unsaved)`, `Exchange.table_chunks`; sửa câu mô tả biểu đồ còn ghi đọc Qdrant khi vẽ.
- [ ] Chạy skill `feature-handoff` để cập nhật handoff và `handoff.md`.

## Ngoài phạm vi

- Tự lưu lại exchange/đánh giá đã lưu lỗi.
- Khôi phục hội thoại đã xoá, realtime, authentication.
- Sửa snapshot biểu đồ đã bị ghi thiếu dòng trước F2.
- Tối ưu số truy vấn khi mở hội thoại dài.
