"""Data of a comparison report: its fields, one row per document, and the highlights."""
from dataclasses import dataclass

from generation.citations import source_ref

NOT_IN_DOCUMENT = "Không thấy trong tài liệu"
MAX_HIGHLIGHTS = 4
DRAFT_NOTE = "Bản nháp do máy lập. Hãy đối chiếu số tiền và ngày với trang gốc trước khi gửi đi."
HIGHLIGHTS_HEADING = "Điểm cần chú ý"
TABLE_HEADING = "Bảng so sánh"
NO_HIGHLIGHTS = "Chưa đủ thông tin để nêu điểm cần chú ý."


@dataclass(frozen=True)
class ReportField:
    key: str
    label: str
    hints: tuple        # words that tell a chunk may hold this field, used to pick context
    ask: str = ""       # what the model should extract for this field; defaults to the label


FIELDS = (
    ReportField("rent", "Tiền thuê/tháng", ("tiền thuê", "giá thuê"),
                "Số tiền thuê mỗi tháng (ghi số tiền)"),
    ReportField("deposit", "Đặt cọc", ("đặt cọc", "tiền cọc"),
                "Số tiền đặt cọc"),
    ReportField("expiry", "Hết hạn", ("hết hạn", "thời hạn", "ngày kết thúc"),
                "Ngày hết hạn hợp đồng"),
    ReportField("management_fee", "Phí quản lý", ("phí quản lý",),
                "Bên nào trả phí quản lý (chỉ ghi tên bên, ví dụ: Bên thuê; không ghi số tiền hay mô tả thêm)"),
)


@dataclass(frozen=True)
class ReportCell:
    value: str
    pages: tuple = ()
    found: bool = False


@dataclass(frozen=True)
class ReportDocument:
    source: str
    title: str
    chunks: tuple


@dataclass(frozen=True)
class ReportRow:
    number: int                 # 1-based, the [n] used to cite this document in the report
    source: str
    title: str
    cells: tuple                # ReportCell, one per ReportField in order


@dataclass(frozen=True)
class ReportHighlight:
    text: str
    sources: tuple              # document numbers cited, in order of appearance


@dataclass(frozen=True)
class Report:
    fields: tuple
    rows: tuple
    highlights: tuple
    documents: tuple = ()       # ReportDocument per row, so charts and adjustments can read them


def row_pages(row):
    pages = set()
    for cell in row.cells:
        pages.update(cell.pages)
    return tuple(sorted(pages))


def row_source_text(row):
    return source_ref(row.number, row_pages(row))
