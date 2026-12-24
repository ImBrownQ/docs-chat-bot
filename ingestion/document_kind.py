"""Document kinds shown in the library, guessed from the title or file name when no one chose one."""
from pathlib import Path

CONTRACT = "Hợp đồng"
LEGAL = "Pháp lý"
PRICE_LIST = "Bảng giá"
OTHER = "Khác"
KINDS = (CONTRACT, LEGAL, PRICE_LIST, OTHER)
AUTO_KIND = "Tự nhận diện"

KEYWORDS = (
    (CONTRACT, ("hợp đồng", "hop dong")),
    (LEGAL, ("quy định", "nội quy", "quy chế", "chính sách", "pháp lý", "điều khoản")),
    (PRICE_LIST, ("bảng giá", "báo giá")),
)


def kind_text(title, source):
    stem = Path(source).stem.replace("_", " ").replace("-", " ")
    return f"{title} {stem}".casefold()


def guess_kind(title, source):
    text = kind_text(title, source)
    for kind, words in KEYWORDS:
        for word in words:
            if word in text:
                return kind
    return OTHER
