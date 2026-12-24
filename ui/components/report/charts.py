"""Charts in a report: tables found in the chosen documents, plus charts pinned from chat for those documents."""
from pathlib import Path

import streamlit as st

from ui.components.charts.drawing import BAR, LINE, build_chart, chart_kinds, chart_png, column_colors
from ui.components.charts.maker import chartable, choice_source
from ui.components.charts.table_data import fits_one_axis
from ui.state.report import unpin_chart

MAX_AUTO_CHARTS = 3
MAX_SERIES = 2
SOURCE_CAPTION = "Số liệu lấy nguyên từ bảng trong: {name}."
UNPIN_BUTTON = "Bỏ khỏi báo cáo"


def auto_choices(documents):
    """(source, label, data, columns, kind) for each chartable table of the documents, at most MAX_AUTO_CHARTS."""
    tables = []
    for number, document in enumerate(documents, 1):
        name = document.title or Path(document.source).name
        for chunk in document.chunks:
            tables.append((number, chunk, name))
    choices = []
    for choice_key, _number, data, label in chartable(tables):
        columns = data.columns[:MAX_SERIES] if fits_one_axis(data.columns[:MAX_SERIES]) else data.columns[:1]
        kinds = chart_kinds(data, columns)
        kind = LINE if LINE in kinds else BAR
        choices.append((choice_source(choice_key), label, data, columns, kind))
        if len(choices) >= MAX_AUTO_CHARTS:
            break
    return choices


def auto_entries(documents):
    entries = []
    for source, label, data, columns, kind in auto_choices(documents):
        chart = build_chart(data, columns, kind, column_colors(data))
        entries.append({"caption": SOURCE_CAPTION.format(name=label), "chart": chart, "source": source,
                        "columns": tuple(column.name for column in columns), "kind": kind, "pinned_id": None})
    return entries


def entry_source(entry):
    return entry.get("source") or entry.get("id", "").split("|", 1)[0]


def entry_signature(source, columns, kind):
    return source, tuple(columns), kind


def pinned_chart(entry):
    data = entry["data"]
    columns = [column for column in data.columns if column.name in entry["columns"]]
    if not columns:
        return None
    return build_chart(data, columns, entry["kind"], column_colors(data))


def report_charts(documents, pinned=()):
    """Auto charts for the documents, plus pinned charts whose source belongs to the report, without duplicates."""
    entries = auto_entries(documents)
    seen = {entry_signature(entry["source"], entry["columns"], entry["kind"]) for entry in entries}
    sources = {document.source for document in documents}
    for entry in pinned:
        source = entry_source(entry)
        if source not in sources:
            continue
        chart = pinned_chart(entry)
        if chart is None:
            continue
        signature = entry_signature(source, entry["columns"], entry["kind"])
        if signature in seen:
            continue
        seen.add(signature)
        entries.append({"caption": SOURCE_CAPTION.format(name=entry.get("label", "")), "chart": chart,
                        "source": source, "columns": tuple(entry["columns"]), "kind": entry["kind"],
                        "pinned_id": entry["id"]})
    return entries


def chart_images(charts):
    return [(entry["caption"], chart_png(entry["chart"])) for entry in charts]


def render_report_charts(charts):
    if not charts:
        return
    st.subheader("Biểu đồ")
    columns = st.columns(2)
    for index, entry in enumerate(charts):
        with columns[index % 2]:
            with st.container(border=True, key=f"report-chart-{index}"):
                st.altair_chart(entry["chart"], width="stretch")
                st.caption(entry["caption"])
                pinned_id = entry.get("pinned_id")
                if pinned_id is not None and st.button(UNPIN_BUTTON, key=f"report-unpin-{index}"):
                    unpin_chart(pinned_id)
                    st.rerun()
