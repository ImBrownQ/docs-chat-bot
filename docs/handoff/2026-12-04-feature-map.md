# Handoff: Feature map (04/12/2026)

Mục lục tính năng → file, test, hợp đồng (`docs/feature-map.md`) để agent tìm code nhanh, dùng cùng codegraph. Có test chống lệch giữa map và code.

## Trạng thái

- `docs/feature-map.md`: xong, phủ 3 tính năng (Đọc tài liệu, Eval câu hỏi vàng, Eval so sánh parser) + Dùng chung + Chưa có code.
- `tests/test_feature_map.py`: xong, 5 test.
- `CLAUDE.md`: thêm 1 dòng trỏ tới map (mục Architecture).
- Skill `feature-handoff` (`.claude/skills/feature-handoff/SKILL.md`): thêm bước cập nhật map.

## Git

Nhánh `chore/feature-map` (tách từ `main` tại `a0a1869`), một commit: "chore(docs): add feature map and drift test for agents". Đã merge fast-forward vào `main`, đã push lên `origin/main`.
Commit gồm `docs/feature-map.md`, `tests/test_feature_map.py`, `CLAUDE.md` (dòng feature map + dòng skill `feature-handoff` có từ trước), `.claude/skills/feature-handoff/SKILL.md` (lần đầu commit), handoff này và `handoff.md`.

## Cách chạy

```bash
source .venv/bin/activate
python -m unittest tests.test_feature_map     # chỉ kiểm map
python -m unittest discover -s tests          # cả bộ
```

Dùng map: đọc `docs/feature-map.md` khi việc chạm nhiều file hoặc chưa rõ code thuộc tính năng nào, rồi gọi `codegraph_explore` với path/symbol trong map.

## Kiến trúc và file chính

| File | Việc |
|---|---|
| `docs/feature-map.md` | Mỗi tính năng: mô tả, trạng thái, handoff, điểm vào, bảng `File \| Việc`, test, hợp đồng |
| `tests/test_feature_map.py` | `mapped_paths()` lấy token trong backtick có dạng path (`.py .md .json .toml .lock .txt`); `code_files()` liệt kê `.py` đệ quy dưới các package cấp cao trong `pyproject.toml` + `tests/*.py`, bỏ mọi `__init__.py` |

Hợp đồng cho người sửa map:
- Mọi path trong backtick phải tồn tại. Path có hậu tố dòng (`x.py:12`) hay tên module (`eval.run`) không được coi là path.
- Mọi file `.py` (trừ `__init__.py`) phải xuất hiện ít nhất một lần. File dùng chung có thể ghi ở nhiều mục.
- Chỉ ghi file có trong git.

## Kết quả test / đo

- `python -m unittest discover -s tests`: 126 test, OK (121 cũ + 5 mới).
- Map: 852 từ trước khi sửa theo review, dưới mức ~1200 từ đặt ra.
- Test chỉ chứng minh danh sách file khớp code. Không chứng minh mô tả từng file còn đúng.

## Quyết định đã chốt

- **Viết tay + test chống lệch (hướng A)**. Bỏ:
  - Sinh từ tag trong module (B): phải sửa ~50 file, thêm script, và thông tin theo tính năng vẫn cần một nguồn thứ hai.
  - Thêm cột vào `handoff.md` (C): rối, không chống lệch.
- **Không dùng graphify**:
  - Trùng chức năng với codegraph, lại thêm một hook nữa.
  - Gom community theo liên kết import, không theo tính năng; `eval/` dễ bị gộp chung với `ingestion/`.
  - Bản 0.9.x, ra bản rất dày.
- **Map bổ sung cho codegraph, không thay thế.** Map cho biết file nào thuộc tính năng nào; codegraph trả source. CLAUDE.md chỉ có 1 dòng trỏ tới map, không nạp map tự động.
- **Bỏ qua mọi `__init__.py`**, không chỉ file rỗng. Đã được duyệt lúc review plan. `ingestion/documents/__init__.py` chỉ có docstring.
- **Quét đệ quy từ package cấp cao**, để bắt cả thư mục con quên khai báo trong `pyproject.toml`.
- **Sau review đã sửa:**
  - Path `.txt` trước đó không được kiểm.
  - Phạm vi `ParseError` ghi thiếu.
  - Danh sách file mục Eval so sánh parser dùng lại ghi thiếu.
  - Vai trò `markdown_units` ghi thiếu.

Spec và plan nằm ở `docs/superpowers/`, thư mục này bị git ignore; quyết định đã chép vào đây.

## Giới hạn đã biết

- Mô tả viết tay có thể cũ đi khi một file đổi vai trò; test không bắt được trường hợp này.
- Path có hậu tố dòng (`x.py:12`) không được kiểm.
- Path tới file bị git ignore vẫn pass trên máy, nhưng fail trên bản clone mới.
- macOS không phân biệt hoa thường, nên path không phải `.py` viết sai hoa thường vẫn pass.
- `tests/` chỉ quét một cấp.
- Thư mục cấp cao chưa khai báo trong `pyproject.toml` thì test không thấy.

## Việc tiếp theo

- Không có việc git còn lại.
- Mỗi tính năng mới (chunking, retrieval...) thêm một mục vào map, qua skill `feature-handoff`.

## File chỉ có trên máy

- `docs/superpowers/specs/2026-12-04-feature-map-design.md`, `docs/superpowers/plans/2026-12-04-feature-map.md` (git ignore).
- `.superpowers/sdd/2026-12-04-feature-map/progress.md`: ledger.
