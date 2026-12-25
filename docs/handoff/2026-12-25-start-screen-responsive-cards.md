# Handoff: Đồng chiều cao và responsive 3 thẻ màn bắt đầu (25/12/2026)

Sửa 3 thẻ hành động ("Tìm thông tin", "Tóm tắt", "Lập báo cáo") ở màn hình bắt đầu bị lệch chiều cao, lệch vị trí nút và bị bóp hẹp khi mở sidebar, kèm sửa ô hỏi hero bị bóp nút "Gửi câu hỏi" tràn chữ. Chỉ đổi CSS và test trình duyệt, không sửa Python của `ui/`.

## Trạng thái
Xong cả sửa lẫn kiểm tra (test layout trình duyệt, unit/UI test, ruff, ty, kiểm tra trực quan bằng ảnh chụp ở 1440/1240/1024/390px).

## Git
- Nhánh: `fix/start-screen-cards-responsive`, ban đầu từ `origin/main` (`0491d6b`); sau khi PR #7 merge vào `main` (`a91cac4`) đã `git rebase origin/main` (giải quyết conflict `handoff.md` giữ cả hai dòng tính năng) và push `--force-with-lease`.
- Commit sửa UI và test: `eba6b96 fix(ui): equalize start card heights and make layout responsive` (gồm 5 file: `ui/style.css`, `tests/test_start_screen_layout.py`, `docs/feature-map.md`, `handoff.md`, file handoff này), cộng thêm commit cập nhật trạng thái PR. PR #9 vào `main`: https://github.com/ImBrownQ/docs-chat-bot/pull/9 (đã push, chưa merge; `origin/main` đã chứa PR #7 nên diff PR #9 chỉ còn phần sửa UI này).
- Lúc đầu làm trên nhánh `fix/issue-6-report-facts` rồi tách sang nhánh mới theo yêu cầu của user; nhánh `fix/issue-6-report-facts` vẫn nguyên trạng tại `0430474` (không dính thay đổi này).

## Cách chạy
- App: `streamlit run ui/app.py` (từ thư mục gốc repo).
- Test layout màn bắt đầu (chỉ cần Chromium, không cần Ollama/Qdrant):
  `RUN_E2E=1 python -m unittest tests.test_start_screen_layout -v`
- Unit/UI test mặc định (test layout tự skip khi không có `RUN_E2E=1`):
  `python -m unittest discover -s tests`
- Lint và kiểu: `ruff check .` và `ty check ingestion retrieval generation ui`

## Kiến trúc và file chính
Màn bắt đầu vẫn render bởi `render_start_screen` trong `ui/components/start_screen.py` (không đổi): `st.form` hero có `st.columns([5, 1])` (ô nhập có `key="hero-question-input"` → class `st-key-hero-question-input`), rồi `st.columns(3)` chứa các `st.container(border=True, key=f"home-card-{index}")` và nút `key=f"home-action-{index}"`. Toàn bộ sửa nằm trong `ui/style.css` (nạp qua `st.html(STYLE_FILE)` ở `ui/app.py`).

| File | Việc |
|---|---|
| `ui/style.css` | Cho `stLayoutWrapper` bọc `home-card-` `flex: 1 1 auto` để thẻ giãn hết chiều cao `stColumn`; `margin-top: auto` trên `home-action-` để nút dồn đáy; `justify-content: flex-start` + `text-align: left` trên button và lớp trong; container query `@container (max-width: 680px)` đổi cột thẻ sang `flex: 1 1 100%`; container query trên `stForm` giữ cột nút hero `8rem` và xếp dòng khi form `< 480px` |
| `tests/test_start_screen_layout.py` | Test Playwright chạy Streamlit script tối thiểu trong thư mục tạm (symlink `static` → `ui/static` để font Be Vietnam Pro thật nạp đúng), opt-in bằng `RUN_E2E=1` |
| `docs/feature-map.md` | Cập nhật mô tả CSS màn bắt đầu và khai báo file test mới |

Hợp đồng bước sau phải giữ:
- Giữ các `key` `home-card-<i>`, `home-action-<i>`, `hero-question-input`: CSS và E2E (`tests/test_e2e.py` đếm `[class*=st-key-home-card-]`) phụ thuộc vào chúng.
- Selector phải giữ độ ưu tiên cao hơn class `st-emotion-cache-*` của Streamlit mà không cần `!important` (hiện đạt qua attribute selector + `:has()`).
- `container-type: inline-size` chỉ đặt trên hàng `stHorizontalBlock` chứa thẻ và trên `stForm` hero, KHÔNG đặt lên `stMainBlockContainer` (vì `contain: layout` sẽ phá phần tử `position: fixed` như `st.bottom.chat_input`).

## Kết quả test / đo
Các lệnh dưới đã chạy thật trên máy này:
- Trước khi sửa CSS: `RUN_E2E=1 python -m unittest tests.test_start_screen_layout -v` → FAIL 5 lần assert (lệch chiều cao `25.59px` ở 1240px, lề chữ nút `60.89px` so với tiêu đề `16px`, 3 thẻ không xếp cột ở 1024/900px). Test mobile đã pass sẵn (Streamlit tự xếp ở ≤640px).
- Sau khi sửa CSS: `RUN_E2E=1 python -m unittest tests.test_start_screen_layout -v` → pass (cả 3 viewport desktop/tablet cùng hàng bằng chiều cao ±1px, nút cùng hàng, lề trái chữ nút trùng lề tiêu đề ±1px; 1024/900px xếp 1 cột và chữ nút hero không tràn khung; 390px không tràn ngang). Chạy lại sau khi tách sang nhánh từ `origin/main`: `Ran 3 tests in 10.757s`, `OK`.
- `python -m unittest discover -s tests` (chạy lại sau khi rebase lên `origin/main` `a91cac4` đã merge PR #7): `Ran 696 tests in 19.289s`, `OK (skipped=17)` (3 test layout skip vì không bật `RUN_E2E`, 14 skip cũ của repo).
- `ruff check .` và `ty check ingestion retrieval generation ui` → `All checks passed!`

Giới hạn của số liệu: test mới kiểm hình học (vị trí/kích thước DOM) trên Chromium với dữ liệu tiêu đề mẫu, không kiểm luồng hỏi-đáp thật (đã có `test_e2e.py` lo phần đó, chưa chạy lại vì cần Ollama + Qdrant).

## Quyết định đã chốt
- Chỉ sửa `ui/style.css`, không đổi `start_screen.py` (thêm wrapper container Python không cần thiết; `:has()` đã dùng sẵn trong `style.css`).
- Dùng CSS container query thay media query theo viewport: Streamlit chỉ xếp cột ở viewport ≤640px và tự thu sidebar ở ≤768px, nên vùng 769–1140px mở sidebar (rộng 300px) bị bóp cột; container query đo bề rộng hàng thật nên tự thích ứng cả khi ngưới dùng mở/đóng sidebar. Ngưỡng `680px` chốt với user (mỗi thẻ ≥ khoảng 215px mới giữ 3 cột).
- Sửa luôn hero bị bóp nút "Gửi câu hỏi" (ở viewport 900px mở sidebar nút chỉ rộng 60px trong khi chữ rộng 76px, chữ tràn ra ngoài nút): cột nút giữ `8rem` (128px), form `< 480px` thì xếp dòng.
- Giữ nguyên 3 nút câu hỏi mẫu "Thử một câu hỏi" theo lựa chọn của user (đã hỏi, user chọn "Giữ nguyên").

## Giới hạn đã biết
- Selector phụ thuộc cấu trúc lồng DOM của Streamlit 1.68.0 (`stLayoutWrapper`, `stVerticalBlock`, `stHorizontalBlock`, `stColumn`); khi nâng Streamlit cần chạy lại `RUN_E2E=1 python -m unittest tests.test_start_screen_layout -v` để kiểm (nếu selector trượt thì giao diện lùi về kiểu mặc định của Streamlit, không vỡ chức năng).
- Các nút `example-` vẫn giữ độ rộng theo nội dung như thiết kế cũ.

## Việc tiếp theo
- Review và merge PR #9 vào `main` (base `main` nên không bị dính diff của PR #7).
- Nếu sau này muốn đồng bộ responsive cho các trang Tài liệu / Báo cáo (`st.columns` ở `ui/views/library.py`, `ui/views/report.py`) thì làm như một task riêng, ngoài phạm vi đợt này.

## File chỉ có trên máy
Không có (script chạy test được sinh trong thư mục tạm lúc chạy và tự xoá).
