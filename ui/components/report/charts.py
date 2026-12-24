"""Charts in a report: pinned from the chat chart cards, plus tables found in the chosen documents."""
from pathlib import Path

import streamlit as st

from ui.components.charts.drawing import BAR, LINE, build_chart, chart_kinds, chart_png, column_colors
from ui.components.charts.maker import chartable
from ui.components.charts.table_data import fits_one_axis

MAX_AUTO_CHARTS = 3
MAX_SERIES = 2
SOURCE_CAPTION = "Số liệu lấy nguyên từ bảng trong: {name}."


def auto_choices(documents):
    """(label, data, columns, kind) for each chartable table of the documents, at most MAX_AUTO_CHARTS."""
    tables = []
    for number, document in enumerate(documents, 1):
        name = document.title or Path(document.source).name
        for chunk in document.chunks:
            tables.append((number, chunk, name))
    choices = []
    for _choice_key, _number, data, label in chartable(tables):
        columns = data.columns[:MAX_SERIES] if fits_one_axis(data.columns[:MAX_SERIES]) else data.columns[:1]
        kinds = chart_kinds(data, columns)
        kind = LINE if LINE in kinds else BAR
        choices.append((label, data, columns, kind))
        if len(choices) >= MAX_AUTO_CHARTS:
            break
    return choices


def auto_charts(documents):
    charts = []
    for label, data, columns, kind in auto_choices(documents):
        chart = build_chart(data, columns, kind, column_colors(data))
        charts.append((SOURCE_CAPTION.format(name=label), chart))
    return charts


def pinned_chart(entry):
    data = entry["data"]
    columns = [column for column in data.columns if column.name in entry["columns"]]
    if not columns:
        return None
    return build_chart(data, columns, entry["kind"], column_colors(data))


def pinned_charts(entries):
    charts = []
    for entry in entries:
        chart = pinned_chart(entry)
        if chart is not None:
            caption = SOURCE_CAPTION.format(name=entry.get("label", ""))
            charts.append((caption, chart))
    return charts


def report_charts(documents, pinned=()):
    return pinned_charts(pinned) + auto_charts(documents)


def chart_images(charts):
    return [(caption, chart_png(chart)) for caption, chart in charts]


def render_report_charts(charts):
    if not charts:
        return
    st.subheader("Biểu đồ")
    columns = st.columns(2)
    for index, (caption, chart) in enumerate(charts):
        with columns[index % 2]:
            with st.container(border=True, key=f"report-chart-{index}"):
                st.altair_chart(chart, width="stretch")
                st.caption(caption)
