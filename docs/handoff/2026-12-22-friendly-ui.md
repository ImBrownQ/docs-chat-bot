# Handoff: Giao diện thân thiện cho người dùng doanh nghiệp, giai đoạn 1 (22/12/2026)

Đổi trang chat từ ô nhập trống thành trợ lý có màn hình bắt đầu, câu hỏi mẫu, vẽ biểu đồ nhanh từ bảng trong nguồn, gợi ý khi không tìm thấy; bỏ mọi từ kỹ thuật khỏi giao diện; màu gradient nhẹ. Nhóm dùng thử đầu tiên: sale bất động sản.

## Trạng thái

- Giai đoạn 1 (giao diện, biểu đồ nhanh trong chat): xong.
- Giai đoạn 2 (thư viện chọn tài liệu, tóm tắt, báo cáo nhiều tài liệu có biểu đồ, xuất Word): chưa bắt đầu, mới có bản mẫu hình.
- Giai đoạn 3 (đăng nhập và phân quyền, hỏi nối tiếp, lưu lịch sử): chưa bắt đầu.

## Git

Nhánh `feat/friendly-ui`, tách từ `main` tại `47226ad`. Đã commit; chưa push, chưa merge.

## Cách chạy

```bash
source .venv/bin/activate
export TESSDATA_PREFIX=$PWD/.venvs/tessdata
streamlit run ui/app.py                           # khởi động lại app cũ để nhận .streamlit/config.toml
python -m unittest discover -s tests
RUN_E2E=1 python -m unittest tests.test_e2e tests.test_e2e_upload
```

## Kiến trúc và file chính

`ui/` chia theo lớp (người dùng chốt): `views/` (màn hình) → `components/` (mảnh giao diện) → `state/`; `services/api_client.py` là nơi duy nhất gọi backend, hiện gọi thẳng pipeline vì `api/` còn trống. `render_chat` → `render_start_screen` (chưa có câu hỏi) hoặc `render_new_exchange` → `ApiClient.ask` → `render_answer` (nguồn, `render_charts`, `render_not_found`). Bảng file và hợp đồng: `docs/feature-map.md`, mục "Giao diện chat (Streamlit)".

## Kết quả test / đo

- `python -m unittest discover -s tests`: xanh, 518 test, 13 skip (E2E, live).
- E2E: 9/9 xanh (8 trang chat, 1 tải file; Ollama, Qdrant, Chromium thật), gồm biểu đồ, ẩn màn hình bắt đầu khi đang trả lời, mở nguồn không làm trang nhảy. Test tải file cần `TESSDATA_PREFIX`.
- `read_table` trên kho mẫu: đọc được 41 trong 98 đoạn bảng. Đã xem bằng mắt, chưa có bộ kiểm tra tự động trên file thật.
- Không chứng minh: chất lượng trên tài liệu bất động sản (kho mẫu chỉ có tài liệu kho vận, văn phòng); trải nghiệm của người dùng thật.

## Quyết định đã chốt

- Giữ Streamlit. Đổi sang FastAPI + giao diện web riêng khi cần nhiều người dùng cùng lúc.
- Số trên biểu đồ chỉ lấy từ bảng nguồn, không từ model: khi thử báo cáo, model ghi "340 đơn đặt hàng" trong khi 340 là tổng số lượng đặt. Không chắc là số thì bỏ cột.
- Dấu chấm trong `.xlsx` là thập phân (ô thô), ở định dạng khác là phân cách nghìn; `1,234` bị bỏ vì đọc được hai cách.
- Không dùng hai trục: cột khác đơn vị hoặc lệch hơn 20 lần được vẽ riêng.
- Lỗi kỹ thuật chỉ vào terminal và log. Không tải font ngoài, để không có dữ liệu rời máy.
- Gradient nằm trong `ui/style.css` vì theme của Streamlit không hỗ trợ; selector dựa vào test id của Streamlit, hỏng thì chỉ mất gradient.
- Phân quyền làm sau (người dùng chốt); báo cáo đầu tiên là so sánh hợp đồng thuê.

## Giới hạn đã biết

- Chưa có đăng nhập, phân quyền: ai mở được app cũng hỏi được mọi tài liệu và tải file lên. Chỉ nên thử với tài liệu không nhạy cảm.
- Câu mẫu "Nội dung chính của …" chỉ đọc 5 đoạn, chưa phải tóm tắt trọn tài liệu.
- Ô chọn file còn chữ tiếng Anh ("Upload", "50MB per file"), không thấy tuỳ chọn dịch trong tài liệu Streamlit.
- Bảng dài bị chia nhiều đoạn: biểu đồ chỉ có các dòng trong đoạn đó.
- Mỗi câu hỏi độc lập; F5 mất lịch sử.

## Việc tiếp theo

1. Nhóm sale dùng thử, đọc 👍/👎 và câu "không tìm thấy" trong `logs/qa.jsonl`.
2. Giai đoạn 2, cần vài hợp đồng thuê mẫu đã ẩn thông tin.
3. Phân quyền trước khi đưa hợp đồng hoặc dữ liệu khách hàng thật vào kho.

## File chỉ có trên máy

Không có thêm so với các tính năng trước.
