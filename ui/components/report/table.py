"""The comparison table of a report, shown as markdown and reused by the Word export."""
from generation.citations import source_ref
from ui.components.document_names import display_name, display_names


def report_names(report):
    titles = {row.source: row.title for row in report.rows if row.title}
    names = display_names(titles)
    return {row.source: display_name(row.source, names) for row in report.rows}


def escape_cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def source_cell(row):
    pages = sorted({page for cell in row.cells for page in cell.pages})
    return source_ref(row.number, pages)


def table_markdown(report, names):
    headers = ["Tài liệu", *[field.label for field in report.fields], "Nguồn"]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _header in headers) + " |"]
    for row in report.rows:
        cells = [names.get(row.source, row.title or row.source)]
        cells.extend(cell.value for cell in row.cells)
        cells.append(source_cell(row))
        lines.append("| " + " | ".join(escape_cell(cell) for cell in cells) + " |")
    return "\n".join(lines)
