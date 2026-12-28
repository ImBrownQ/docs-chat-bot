# Plan lưu lịch sử hội thoại

## 1. Yêu cầu đã chốt

- Lưu hội thoại trên **một server trung tâm, một instance Streamlit**, dùng **SQLite local**.
- Cùng tài khoản có thể xem lại trên nhiều thiết bị sau khi **refresh hoặc thao tác tải lại**, không realtime.
- Tách hội thoại theo tài khoản được **chọn thủ công từ danh sách cấu hình sẵn**.
  - Đây chỉ là cơ chế demo.
  - Không có mật khẩu, không xác thực danh tính, không đảm bảo bảo mật giữa các tài khoản.
- Mỗi tài khoản có thể:
  - Tạo và chuyển hội thoại.
  - Tự động đặt tên từ câu hỏi đầu, sau đó đổi tên.
  - Tìm theo tiêu đề, câu hỏi và câu trả lời.
  - Xoá mềm hội thoại: chỉ ẩn khỏi UI, chưa có khôi phục hay tự động xoá thật.
- Khôi phục:
  - Câu hỏi, câu trả lời, lỗi/thông báo.
  - Snapshot trích dẫn và nội dung chunk tại thời điểm hỏi.
  - Đánh giá Hữu ích/Chưa đúng.
  - Biểu đồ đã tạo và cấu hình biểu đồ.
- Không lưu snapshot file gốc. Nếu file gốc đã bị xoá, vẫn xem được đoạn trích cũ nhưng không tải file được.
- Chat memory:
  - Viết lại câu hỏi follow-up thành câu hỏi độc lập trước retrieval.
  - Đề xuất dùng tối đa **5 lượt gần nhất**, có thêm giới hạn ký tự.
  - Lỗi rewrite: không retrieval, không gọi trả lời; hiện “Đã có lỗi xảy ra, vui lòng thử lại sau.” và ghi log.
- Không migrate `logs/qa.jsonl`; giữ cơ chế QA log hiện tại.
- Nếu SQLite lưu lỗi sau khi LLM đã trả lời:
  - Vẫn hiện câu trả lời tạm thời.
  - Ghi lỗi ra log/terminal.
  - Không cảnh báo trên UI theo lựa chọn của bạn.
  - Chấp nhận câu trả lời có thể mất sau refresh/restart.

---

## 2. Kiến trúc đề xuất

Thêm package `conversations/` để tách khỏi generation và UI:

```text
conversations/
├── models.py       # Conversation, StoredExchange, citation/chart snapshots
├── store.py        # SQLite, transaction, migration
├── service.py      # Các use case hội thoại
└── settings.py     # DB path, danh sách tài khoản demo
```

Các thay đổi liên quan:

- `generation/`: rewrite câu hỏi và bổ sung history có giới hạn vào prompt.
- `ui/services/`: làm ranh giới duy nhất giữa UI và conversation service.
- `ui/state/session.py`: chỉ giữ tài khoản/hội thoại đang chọn, câu hỏi chờ và dữ liệu tạm; không còn là nơi lưu lịch sử duy nhất.
- `pyproject.toml`: khai báo package mới.
- `docs/feature-map.md`: cập nhật file, hợp đồng và test của feature.
- SQLite dùng `sqlite3` của Python, **không thêm dependency**.

Luồng hỏi có memory:

```text
Câu hỏi hiện tại + các lượt hợp lệ gần nhất
        ↓
Rewrite thành câu hỏi độc lập
        ↓
Retrieval bằng câu hỏi đã rewrite
        ↓
Prompt trả lời: history giới hạn + chunk mới + câu hỏi hiện tại
        ↓
Lưu Exchange + snapshot nguồn vào SQLite
        ↓
Vẫn ghi qa.jsonl như hiện tại
```

---

# A. Task hệ thống

## S1. Cấu hình và schema SQLite

### Việc cần làm

- Thêm cấu hình:
  - `CONVERSATION_DB_PATH`, mặc định trong thư mục runtime như `logs/conversations.sqlite3`.
  - Danh sách tài khoản demo gồm `user_id` ổn định và tên hiển thị.
- Tạo các bảng:
  - `users`.
  - `conversations`: `id`, `user_id`, `title`, `created_at`, `updated_at`, `deleted_at`.
  - `exchanges`: câu hỏi, câu trả lời, trạng thái, thứ tự, rating.
  - `exchange_chunks`: snapshot các chunk và số trích dẫn.
  - `exchange_charts`: dữ liệu và cấu hình biểu đồ đã lưu.
- Thêm foreign key, index theo tài khoản/hội thoại và version cho schema.
- Dùng timestamp có múi giờ và UUID ổn định.

### Không được làm

- Không thêm password, session đăng nhập hay xác thực.
- Không lưu hội thoại vào Qdrant.
- Không thay `qa.jsonl` bằng SQLite.
- Không thêm ORM hoặc database server.

### Kiểm thử

- Tạo DB mới, đóng và mở lại.
- Kiểm tra foreign key/index/schema version.
- Cấu hình tài khoản trùng ID hoặc thiếu ID phải báo lỗi rõ.

---

## S2. CRUD và tìm kiếm hội thoại

### Việc cần làm

Implement các use case:

- Tạo hội thoại khi có câu hỏi đầu tiên.
- Tự đặt tên từ câu hỏi đầu, cắt gọn theo giới hạn ký tự.
- Liệt kê hội thoại chưa xoá của đúng `user_id`, mới cập nhật trước.
- Đổi tên, kiểm tra tên rỗng và độ dài.
- Xoá mềm bằng `deleted_at`.
- Tìm kiếm trong:
  - Tiêu đề hội thoại.
  - Câu hỏi.
  - Câu trả lời.
- Mọi truy vấn đọc/sửa/xoá phải có điều kiện `user_id`.

### Không được làm

- Không tạo hàng loạt hội thoại rỗng khi bấm “Cuộc trò chuyện mới”.
- Không hard delete.
- Không làm thùng rác/khôi phục trong MVP.
- Không tìm semantic hoặc dùng embedding.
- Không cho phép thao tác bằng `conversation_id` mà bỏ qua chủ sở hữu.

### Kiểm thử

- Hai tài khoản có cùng nội dung nhưng kết quả không bị trộn.
- Hội thoại đã xoá không xuất hiện trong danh sách/tìm kiếm.
- Dữ liệu xoá mềm vẫn còn trong DB.
- Tìm được bằng tiêu đề, câu hỏi và câu trả lời tiếng Việt.

---

## S3. Lưu và khôi phục Exchange cùng snapshot nguồn

### Việc cần làm

- Mở rộng mô hình lưu trữ để round-trip được `Exchange`, `Answer` và `Chunk`.
- Lưu:
  - Câu hỏi gốc.
  - Câu hỏi đã rewrite nếu có.
  - `record_id` của QA log.
  - Answer text, `cited`, `not_found`.
  - Error/notice.
  - Rating và timestamp.
- Snapshot toàn bộ chunk được retrieval, gồm:
  - `chunk_id`, `source`, `title`.
  - `heading_path`, `text`, `pages`.
  - `element_kinds`, `table_id`, `table_part`.
  - Thứ tự retrieval và số citation nếu có.
- Lưu hội thoại đầu tiên, exchange và snapshot trong cùng transaction.

### Không được làm

- Không chỉ lưu `chunk_id` rồi đọc lại Qdrant khi mở hội thoại.
- Không lưu toàn bộ file gốc.
- Không lưu technical error lên UI.
- Không thay đổi nội dung snapshot khi tài liệu được nạp lại.

### Kiểm thử

- Round-trip câu trả lời thường, `not_found`, error và notice.
- Giữ đúng số `[n]`, thứ tự nguồn và nội dung bảng.
- Mở lại hội thoại khi Qdrant không có chunk vẫn hiển thị đúng snapshot.

---

## S4. Giao dịch, truy cập đồng thời và lỗi lưu

### Việc cần làm

- Bật foreign key, WAL và `busy_timeout` phù hợp.
- Không dùng chung một SQLite connection giữa các thread Streamlit.
- Dùng transaction khi thêm exchange để tránh mất dữ liệu một phần.
- Khi lưu thất bại:
  - Log exception đầy đủ.
  - Trả kết quả LLM về cho UI như dữ liệu tạm.
  - Không làm hỏng QA log hiện tại.

### Không được làm

- Không retry vô hạn khi DB bị khoá.
- Không hiện lỗi SQLite trên UI.
- Không nuốt lỗi mà không log.
- Không đảm bảo dữ liệu tạm vẫn tồn tại sau restart.

### Kiểm thử

- Hai lượt append vào cùng hội thoại không ghi đè nhau.
- Lỗi ghi DB vẫn trả về câu trả lời.
- Lỗi giữa transaction không để lại nửa exchange hoặc snapshot thiếu.

---

## S5. Tích hợp lưu cho hỏi đáp và tóm tắt tài liệu

### Việc cần làm

- Đưa conversation service vào luồng `ApiClient.ask` hoặc service điều phối tương đương.
- Câu hỏi đầu tiên tạo hội thoại rồi lưu exchange.
- Câu hỏi tiếp theo append vào hội thoại đang chọn.
- Luồng `ApiClient.summarize` cũng phải lưu exchange như câu hỏi thường.
- Giữ `record_id` thống nhất giữa SQLite và `qa.jsonl`.

### Không được làm

- Không lưu báo cáo so sánh trong task này.
- Không migrate dữ liệu cũ.
- Không đưa Streamlit session vào `generation/` hoặc `conversations/`.
- Không làm ApiClient phình thêm vô hạn; tách service nếu vượt quy ước kích thước file.

### Kiểm thử

- Hỏi, tóm tắt, thoát và mở lại đều thấy exchange.
- Tóm tắt khi chưa có hội thoại sẽ tạo hội thoại mới.
- QA log vẫn giữ đúng channel và rating liên kết.

---

## S6. Lưu đánh giá

### Việc cần làm

- Lưu trạng thái mới nhất `up`, `down` hoặc `None` theo exchange.
- Khi người dùng đánh giá:
  - Cập nhật SQLite để khôi phục UI.
  - Vẫn append rating record vào `qa.jsonl` như hiện tại.
- Kiểm tra exchange thuộc tài khoản đang chọn trước khi cập nhật.

### Không được làm

- Không viết lại lịch sử rating append-only trong JSONL.
- Không xoá QA rating khi hội thoại bị xoá mềm.
- Không cho đánh giá exchange chỉ có lỗi và không có answer.

### Kiểm thử

- Đổi từ Hữu ích sang Chưa đúng và mở lại vẫn đúng trạng thái.
- Rating không bị áp dụng cho exchange của tài khoản khác.

---

## S7. Snapshot biểu đồ

### Việc cần làm

- Lưu cấu hình và dữ liệu tối thiểu để dựng lại biểu đồ:
  - Nguồn/bảng được chọn.
  - Cột nhãn và cột số.
  - Các cột đang chọn.
  - Kiểu biểu đồ.
  - Thứ tự biểu đồ trong exchange.
- Snapshot dữ liệu bảng đã parse tại thời điểm tạo để không phụ thuộc tài liệu hiện tại.
- Cập nhật snapshot khi người dùng đổi bảng, cột hoặc kiểu biểu đồ.

### Không được làm

- Không lưu PNG làm nguồn dữ liệu chính.
- Không đọc lại toàn bộ tài liệu từ Qdrant để khôi phục biểu đồ.
- Không lưu trạng thái báo cáo hoặc danh sách biểu đồ đã ghim vào báo cáo.
- Không thay đổi thuật toán đọc bảng/vẽ biểu đồ ngoài phần cần cho persistence.

### Kiểm thử

- Biểu đồ mở lại giữ đúng bảng, cột, kiểu và số liệu.
- Tài liệu thay đổi sau đó không làm biểu đồ cũ thay đổi.
- Bảng nhiều phần và số kiểu Việt Nam vẫn khôi phục đúng.

---

## S8. Rewrite câu hỏi follow-up

### Việc cần làm

- Thêm module generation riêng cho rewrite.
- Chỉ dùng tối đa 5 exchange gần nhất có answer; bỏ error/notice.
- Áp dụng thêm giới hạn ký tự, loại bỏ lượt cũ trước.
- Prompt rewrite yêu cầu:
  - Tạo một câu hỏi độc lập.
  - Không trả lời câu hỏi.
  - Không bịa thêm tên tài liệu hoặc dữ kiện.
- Không có history thì dùng nguyên câu hỏi, không tốn lượt LLM rewrite.
- Rewrite rỗng hoặc lỗi LLM thì raise lỗi riêng.
- Khi rewrite lỗi:
  - Không retrieval.
  - Không gọi model trả lời.
  - Log lỗi kỹ thuật.
  - Lưu exchange lỗi nếu DB hoạt động.

### Không được làm

- Không fallback sang câu hỏi gốc khi rewrite lỗi.
- Không tóm tắt hội thoại dài trong MVP.
- Không dùng toàn bộ lịch sử.
- Không để câu trả lời cũ trong history trở thành nguồn tài liệu mới.

### Kiểm thử

- “Còn điều khoản phạt thì sao?” được rewrite có đúng tài liệu/chủ thể từ lượt trước.
- Câu hỏi đầu tiên chỉ gọi model trả lời.
- Lỗi rewrite không gọi retriever và model trả lời.
- History dài bị cắt đúng giới hạn.

---

## S9. Retrieval và prompt có memory

### Việc cần làm

- Retrieval nhận câu hỏi đã rewrite.
- Prompt trả lời gồm:
  - History giới hạn, đánh dấu rõ là ngữ cảnh hội thoại.
  - Các chunk vừa retrieval.
  - Câu hỏi gốc hiện tại.
- Quy định rõ:
  - Chỉ chunk hiện tại là bằng chứng trả lời.
  - Citation `[n]` chỉ tham chiếu chunk hiện tại.
  - Citation trong câu trả lời cũ không được tái sử dụng như nguồn mới.
- Giữ tham số history là tuỳ chọn để CLI/eval không đổi hành vi.

### Không được làm

- Không đưa snapshot chunk cũ vào retrieval hiện tại.
- Không thay đổi `generation.ask` thành chat memory.
- Không sửa RRF, reranker hoặc chiến lược retrieval ngoài việc đổi query.
- Không gửi technical error vào prompt.

### Kiểm thử

- Retriever nhận rewritten query, không nhận câu follow-up mơ hồ.
- Không history thì prompt giữ hành vi cũ.
- Citation của câu mới không bị lẫn với citation cũ.
- Toàn bộ test generation/eval hiện tại tiếp tục pass.

---

# B. Task UI

## U1. Chọn tài khoản demo

### Việc cần làm

- Thêm selector tài khoản từ danh sách cấu hình sẵn.
- Lưu tài khoản đang chọn trong session.
- Khi đổi tài khoản:
  - Xoá hội thoại đang chọn khỏi state tạm.
  - Xoá câu hỏi chờ và dữ liệu chưa lưu của tài khoản trước.
  - Tải danh sách hội thoại của tài khoản mới.
- Ghi nhãn rõ đây là tài khoản demo/chọn thủ công.

### Không được làm

- Không thêm form mật khẩu giả.
- Không cache danh sách hội thoại chỉ bằng key dùng chung giữa các user.
- Không tuyên bố đây là đăng nhập bảo mật.

### Kiểm thử

- Đổi từ A sang B không còn dữ liệu hội thoại A trên màn hình.
- Hai tài khoản chỉ thấy hội thoại của mình qua UI.

---

## U2. Danh sách, tạo và chuyển hội thoại

### Việc cần làm

- Hiển thị danh sách hội thoại trong sidebar trang Trợ lý.
- Đánh dấu hội thoại đang mở.
- “Cuộc trò chuyện mới”:
  - Bỏ chọn hội thoại hiện tại.
  - Hiện màn bắt đầu.
  - Không xoá hội thoại cũ.
  - Chưa tạo bản ghi DB cho đến câu hỏi đầu tiên.
- Chọn hội thoại sẽ tải lại exchange từ SQLite.

### Không được làm

- Không tiếp tục dùng `clear_history()` để xoá lịch sử đã lưu.
- Không realtime cập nhật giữa các thiết bị.
- Không giữ danh sách trong session mà không đọc lại DB khi thao tác.

### Kiểm thử

- Tạo hai hội thoại và chuyển qua lại không mất exchange.
- Hội thoại cũ vẫn tồn tại sau khi bấm hội thoại mới.

---

## U3. Đổi tên hội thoại

### Việc cần làm

- Thêm thao tác đổi tên cho hội thoại đang chọn.
- Validate tên rỗng và độ dài.
- Cập nhật lại tiêu đề sidebar sau khi lưu thành công.

### Không được làm

- Không gọi LLM để đặt lại tiêu đề.
- Không cho sửa hội thoại của tài khoản khác.
- Không đổi snapshot nội dung hội thoại khi rename.

---

## U4. Xoá mềm hội thoại

### Việc cần làm

- Có dialog xác nhận trước khi xoá.
- Sau xoá:
  - Ẩn khỏi sidebar và kết quả tìm kiếm.
  - Nếu đang mở thì quay về màn bắt đầu.
- Giữ bản ghi và `deleted_at` trong SQLite.

### Không được làm

- Không xoá QA log.
- Không xoá vật lý messages, snapshots hay charts.
- Không thêm thùng rác/khôi phục trong MVP.

---

## U5. Tìm kiếm hội thoại

### Việc cần làm

- Thêm ô tìm kiếm trong sidebar.
- Tìm theo tiêu đề, câu hỏi và câu trả lời.
- Chỉ trả kết quả thuộc tài khoản hiện tại và chưa xoá.
- Hiển thị trạng thái không có kết quả.

### Không được làm

- Không tìm semantic.
- Không tìm trong nội dung tài liệu nguồn.
- Không tìm trong hội thoại đã xoá mềm.

---

## U6. Hiển thị lại nguồn, lỗi và rating

### Việc cần làm

- Render exchange từ dữ liệu SQLite thay vì chỉ từ session list.
- Card nguồn dùng snapshot:
  - Tên tài liệu tại thời điểm hỏi.
  - Đoạn trích, trang, heading và số citation cũ.
- “Xem đoạn gốc” dùng snapshot.
- “Tải file gốc”:
  - Chỉ hoạt động nếu file hiện tại còn tồn tại.
  - Nếu không, disable và hiện chú thích phù hợp.
- Rating lấy trạng thái ban đầu từ SQLite.
- Error/notice được khôi phục nhưng technical error chỉ nằm trong log.

### Không được làm

- Không yêu cầu Qdrant phải chứa chunk cũ để mở hội thoại.
- Không thay snapshot bằng nội dung tài liệu mới.
- Không hiện traceback hoặc lỗi SQLite cho người dùng.

---

## U7. Hiển thị và cập nhật biểu đồ đã lưu

### Việc cần làm

- Dựng lại biểu đồ từ snapshot khi mở hội thoại.
- Lưu thay đổi bảng/cột/kiểu biểu đồ.
- Giữ các chức năng tải PNG và đưa vào báo cáo như hiện tại.

### Không được làm

- Không persist bản nháp báo cáo.
- Không persist pinned charts của trang Báo cáo.
- Không thiết kế lại chart maker ngoài phần cần thiết để lưu/khôi phục.

---

## U8. Luồng chat memory và thông báo lỗi

### Việc cần làm

- Gửi các exchange gần nhất của hội thoại hiện tại vào service hỏi đáp.
- Khi rewrite lỗi, hiện đúng thông báo thân thiện:
  - “Đã có lỗi xảy ra, vui lòng thử lại sau.”
- Giữ câu hỏi lỗi trong hội thoại nếu lưu được.
- Khi SQLite lưu lỗi sau khi có answer:
  - Vẫn giữ answer trong state tạm để hiển thị.
  - Không thêm cảnh báo UI theo yêu cầu đã chốt.

### Không được làm

- Không hiển thị rewritten query cho người dùng.
- Không fallback âm thầm khi rewrite lỗi.
- Không hiển thị lỗi kỹ thuật.
- Không dùng exchange của hội thoại khác làm context.

---

## U9. Test UI và kiểm thử đa thiết bị

### Việc cần làm

- Bổ sung AppTest cho account selector, sidebar, CRUD, search và khôi phục exchange.
- Dùng SQLite tạm cho test, không ghi DB thật.
- Thêm kịch bản hai browser context:
  - Chọn cùng tài khoản demo.
  - Thiết bị A thêm câu hỏi.
  - Thiết bị B refresh/chuyển hội thoại và thấy dữ liệu mới.
- Kiểm tra restart app với DB tạm vẫn giữ hội thoại.

### Không được làm

- Không yêu cầu test realtime.
- Không dùng `logs/conversations.sqlite3` thật cho test.
- Không làm E2E phụ thuộc tài khoản/mật khẩu thật.

---

# 3. Thứ tự triển khai đề xuất

1. **Nền tảng:** S1 → S2 → S3 → S4.
2. **Vertical slice đầu tiên:** U1 → U2 → S5 → U6.  
   Kết quả: tạo, lưu, mở lại hội thoại và nguồn snapshot.
3. **Quản lý hội thoại:** U3 → U4 → U5.
4. **Dữ liệu bổ sung:** S6 → S7 → U7.
5. **Chat memory:** S8 → S9 → U8.
6. **Hoàn thiện:** U9, cập nhật `README.md`, `docs/feature-map.md`, chạy đầy đủ kiểm tra và làm handoff theo quy ước repo.

Mỗi task áp dụng TDD: viết test fail trước, implement tối thiểu, rồi chạy test liên quan trước khi chuyển task.

---

# 4. Ngoài phạm vi toàn bộ task

- Authentication/authorization thật, mật khẩu, SSO, bảo mật chống chọn tài khoản của người khác.
- Phân quyền tài liệu theo người dùng.
- Nhiều instance app hoặc DB server.
- Realtime giữa các thiết bị.
- Migrate hoặc thay thế `qa.jsonl`.
- Khôi phục/xoá vĩnh viễn hội thoại đã xoá mềm.
- Xuất hội thoại.
- Tìm kiếm semantic.
- Lưu báo cáo so sánh và pinned charts của báo cáo.
- Snapshot file gốc.
- Tóm tắt hội thoại dài làm memory.
- Xây FastAPI hoặc chuyển UI sang HTTP API.
- Refactor ingestion, retrieval, charts ngoài phạm vi cần thiết.
- Commit/push khi chưa được yêu cầu.

---

# 5. Tiêu chí nghiệm thu chính

1. Restart app vẫn mở lại được hội thoại bằng cùng tài khoản demo.
2. Tài khoản B không thấy hội thoại của A qua UI.
3. New chat không xoá hội thoại cũ.
4. Rename, search và soft delete hoạt động đúng phạm vi tài khoản.
5. Nguồn cũ không thay đổi khi tài liệu được nạp lại hoặc xoá.
6. Rating và biểu đồ được khôi phục đúng.
7. Follow-up được rewrite trước retrieval; lỗi rewrite không gọi retrieval.
8. Lỗi lưu SQLite vẫn hiện answer tạm, có log và không có cảnh báo UI.
9. Thiết bị khác thấy dữ liệu sau refresh, không yêu cầu realtime.
10. Các lệnh sau đều pass:

```bash
python -m unittest discover -s tests
ruff check .
ty check ingestion retrieval generation ui conversations
```
