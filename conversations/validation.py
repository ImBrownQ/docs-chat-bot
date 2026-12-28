"""Validation and small rules for conversation titles, ratings and chart snapshots."""
from conversations.errors import InvalidChartError, InvalidRatingError, InvalidTitleError
from conversations.models import DEFAULT_TITLE, ELLIPSIS, TITLE_MAX_CHARS

RATINGS = ("up", "down", None)


def auto_title(question, max_chars=TITLE_MAX_CHARS):
    text = " ".join((question or "").split()) or DEFAULT_TITLE
    if len(text) <= max_chars:
        return text
    clipped = text[:max_chars - len(ELLIPSIS)].rstrip()
    return clipped + ELLIPSIS


def validate_title(title, max_chars=TITLE_MAX_CHARS):
    cleaned = (title or "").strip()
    if not cleaned:
        raise InvalidTitleError("Tiêu đề hội thoại không được để trống.")
    if len(cleaned) > max_chars:
        raise InvalidTitleError(f"Tiêu đề hội thoại tối đa {max_chars} ký tự.")
    return cleaned


def validate_rating(rating):
    if rating not in RATINGS:
        raise InvalidRatingError("Đánh giá phải là 'up', 'down' hoặc None.")
    return rating


def _require_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise InvalidChartError(f"{label} không được để trống.")


def _valid_number(value):
    if value is None:
        return True
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float))


def _validate_table(table):
    if not table.labels:
        raise InvalidChartError("Bảng số liệu phải có nhãn.")
    if not table.columns:
        raise InvalidChartError("Bảng số liệu phải có cột số.")
    names = [column.name for column in table.columns]
    if any(not isinstance(name, str) or not name for name in names):
        raise InvalidChartError("Tên cột số liệu không được để trống.")
    if len(set(names)) != len(names):
        raise InvalidChartError("Tên cột số liệu không được trùng.")
    for column in table.columns:
        if len(column.values) != len(table.labels):
            raise InvalidChartError("Mỗi cột số liệu phải có đủ giá trị cho các nhãn.")
        if not all(_valid_number(value) for value in column.values):
            raise InvalidChartError("Giá trị cột số liệu phải là số hoặc rỗng.")
    return names


def validate_chart_draft(draft):
    _require_text(draft.source, "Nguồn bảng")
    _require_text(draft.table_key, "Khoá bảng")
    _require_text(draft.kind, "Kiểu biểu đồ")
    names = _validate_table(draft.table)
    selected = tuple(draft.selected_columns)
    if not selected:
        raise InvalidChartError("Phải chọn ít nhất một cột số liệu.")
    if len(set(selected)) != len(selected):
        raise InvalidChartError("Cột số liệu không được trùng.")
    unknown = [name for name in selected if name not in names]
    if unknown:
        raise InvalidChartError(f"Không có cột số liệu: {', '.join(unknown)}")
    if draft.position is not None:
        if isinstance(draft.position, bool) or not isinstance(draft.position, int) or draft.position < 0:
            raise InvalidChartError("Thứ tự biểu đồ phải là số không âm.")
    return draft
