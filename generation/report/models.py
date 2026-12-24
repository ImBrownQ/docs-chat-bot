"""Data of a comparison report: its fields, one row per document, and the highlights."""
from dataclasses import dataclass

from generation.citations import source_ref

NOT_IN_DOCUMENT = "Không thấy trong tài liệu"


@dataclass(frozen=True)
class ReportField:
    key: str
    label: str
    hints: tuple        # words that tell a chunk may hold this field, used to pick context


FIELDS = (
    ReportField("rent", "Tiền thuê/tháng", ("tiền thuê", "giá thuê")),
    ReportField("deposit", "Đặt cọc", ("đặt cọc", "tiền cọc")),
    ReportField("expiry", "Hết hạn", ("hết hạn", "thời hạn", "ngày kết thúc")),
    ReportField("management_fee", "Phí quản lý", ("phí quản lý",)),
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
