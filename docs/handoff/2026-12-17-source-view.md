# Handoff: Xem đoạn nguồn đầy đủ (U6) (17/12/2026)

Mỗi nguồn trích dẫn trong expander "Nguồn (n)" có thêm nút "Xem đầy đủ". Bấm vào thì mở một dialog hiện toàn bộ đoạn (chunk), thay vì chỉ 300 ký tự đầu như trước. Nhờ vậy người dùng kiểm lại được câu trả lời với cả bảng dài.

## Trạng thái

- Nút và dialog: xong.
- Đoạn bảng hiển thị dạng markdown, đoạn văn hiển thị dạng chữ thô: xong.
- Sửa lỗi mất câu trả lời khi bấm nút khác lúc đang trả lời (review chỉ ra): xong.
- Test AppTest và E2E: xong.

## Git

- Nhánh `feat/source-view`, tách từ `main` tại `750a22e`.
- Một commit `feat(ui): show the full source chunk in a dialog`. Đã rebase lên `main`, merge fast-forward và push (17/12/2026).
- Làm trong git worktree ở thư mục scratchpad; worktree đã gỡ sau khi commit.

## Cách chạy

```bash
streamlit run ui/app.py      # hỏi, mở "Nguồn (n)", bấm "Xem đầy đủ"
python -m unittest tests.test_chat_page
RUN_E2E=1 python -m unittest tests.test_e2e -v
```

## Kiến trúc và file chính

| File | Việc |
|---|---|
| `ui/chat_page.py` | `show_full_source` (`@st.dialog(..., width="large")`), `render_sources(citations, record_id)`, `render_answer(answer, record_id)`; `history.append` chuyển vào trong khối spinner, ngay sau `ask` |
| `tests/test_chat_page.py` | `FullSourceTest`: đoạn đầy đủ hiện ra; bảng hiện bằng markdown; dialog không tự mở lại ở lần chạy sau; mỗi nguồn của mỗi câu trả lời có key riêng |
| `tests/test_e2e.py` | `test_full_source_opens_in_a_dialog`: `stDialog` hiện và có tên file nguồn |

Hợp đồng:

- Key của nút là `full-<record_id>-<n>`. Số `[n]` không trùng trong một câu trả lời (`cited_numbers` đã bỏ trùng); `record_id` không trùng giữa các câu trả lời.
- Chunk có `"table"` trong `element_kinds` hiển thị bằng `st.markdown`; các chunk khác bằng `st.text`.
- Câu trả lời mới được thêm vào `history` trước mọi lệnh `st` khác, sau khi `ask` trả về.

## Kết quả test / đo

- `python -m unittest discover -s tests` (trong worktree): 254 test, 5 skip (E2E). Có 1 lỗi giả của `test_feature_map`: file plan bị gitignore nên không có trong worktree.
- `RUN_E2E=1 python -m unittest tests.test_e2e -v` trên bản sao `.lancedb/`: 5/5 OK (14,1 s).
- Chưa thử bằng tay: bấm "Xem đầy đủ" ở câu cũ trong lúc câu mới đang trả lời. Lỗi này review suy ra từ mã nguồn Streamlit; cách sửa cũng dựa trên phân tích đó, chưa tái hiện trên trình duyệt.

## Quyết định đã chốt

- **Dùng `st.dialog` theo đúng spec U6.** AppTest đọc được nội dung dialog (đã thử), nên test được không cần E2E. E2E kiểm thêm phần tử `stDialog` thật sự hiện ra.
- **Chỉ đoạn bảng mới dùng `st.markdown`** (theo review). Với văn bản thường, markdown đổi `$…$` thành LaTeX, `~` thành gạch ngang, `*`/`_` thành in nghiêng. Bảng luôn là chunk riêng (`ingestion/chunking.py`) nên phân biệt được qua `element_kinds`.
- **`history.append` ngay sau `ask`** (theo review). Bấm nút khác trong lúc đang trả lời làm Streamlit chạy lại script ở lệnh `st` kế tiếp. Nếu câu trả lời chưa vào lịch sử thì nó mất khỏi UI, dù đã ghi log. Lỗi này có từ trước với nút 👍; nút mới làm nó dễ gặp hơn.

## Giới hạn đã biết

- Đoạn trích 300 ký tự (`st.caption`) vẫn qua markdown, nên có cùng vấn đề với `$` và `~`. Lỗi có từ trước, chưa sửa.
- Bấm nút khác trong lúc đang trả lời vẫn làm script chạy lại. Câu trả lời không mất nữa, nhưng spinner biến mất sớm.

## Việc tiếp theo

1. Thử tay trường hợp bấm nút trong lúc đang trả lời.
2. Có thể hiển thị đoạn trích bằng `st.text` cho cùng một kiểu.

## File chỉ có trên máy

- `docs/superpowers/plans/2026-12-17-source-view-upload.md`: plan, phần A (gitignore).
