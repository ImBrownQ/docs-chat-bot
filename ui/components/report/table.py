"""The comparison table of a report as markdown; rows are shared with the Word export."""
from generation.report.table import table_headers, table_rows
from ui.components.document_names import display_name, display_names


def report_names(report):
    titles = {row.source: row.title for row in report.rows if row.title}
    names = display_names(titles)
    return {row.source: display_name(row.source, names) for row in report.rows}


def escape_cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def table_markdown(report, names):
    headers = table_headers(report)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _header in headers) + " |"]
    for values in table_rows(report, names):
        lines.append("| " + " | ".join(escape_cell(value) for value in values) + " |")
    return "\n".join(lines)
