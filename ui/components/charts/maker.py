"""Chart card under an answer: the user picks a source table, its columns and a chart kind.

The figures come from the table itself, never from the model."""
import streamlit as st

from generation.citations import LABEL_SEPARATOR, page_text
from ui.components.charts.drawing import BAR, LINE, PIE, build_chart, chart_kinds, chart_png, column_colors
from ui.components.charts.table_data import fits_one_axis, read_table_parts
from ui.state.report import pin_chart

COLUMNS_LABEL = "Số liệu"
TABLE_LABEL = "Bảng số liệu"
KIND_LABEL = "Kiểu biểu đồ"
KIND_WORDS = {LINE: "biểu đồ đường", PIE: "biểu đồ tròn"}
MAX_COLUMNS = 3
MAX_COLUMNS_NOTE = "Chỉ vẽ tối đa 3 cột số liệu."
SOURCE_NOTE = "Số liệu lấy nguyên từ bảng trong: {name}."
TOTAL_NOTE = " Không vẽ dòng tổng."
DOWNLOAD_BUTTON = "Tải hình"
PIN_BUTTON = "Đưa vào báo cáo"
PINNED_NOTE = "Đã đưa vào báo cáo."
CHART_FILE_NAME = "bieu-do.png"


def table_key(chunk):
    """Chunks of one logical table share this key; chunks without table metadata stay separate."""
    return (chunk.source, chunk.table_id or chunk.chunk_id)


def table_pages(chunks):
    pages = set()
    for chunk in chunks:
        pages.update(chunk.pages)
    return sorted(pages)


def table_label(number, name, chunks):
    pages = table_pages(chunks)
    if not pages:
        return f"[{number}] {name}"
    return f"[{number}] {name}{LABEL_SEPARATOR}{page_text(pages)}"


def chartable(tables):
    """One choice per logical table, merging its parts from every page."""
    grouped = {}
    for number, chunk, name in tables:
        grouped.setdefault(table_key(chunk), []).append((number, chunk, name))
    found = []
    for key, items in grouped.items():
        chunks = [chunk for _number, chunk, _name in items]
        data = read_table_parts(chunks)
        if data is None:
            continue
        number, _chunk, name = items[0]
        key_text = f"{key[0]}|{key[1]}"
        found.append((key_text, number, data, table_label(number, name, chunks)))
    return found


def pick_table(choices, key):
    if len(choices) == 1:
        return choices[0]
    index = st.selectbox(TABLE_LABEL, range(len(choices)), key=f"chart-table-{key}",
                         format_func=lambda position: choices[position][3])
    return choices[index]


def build_charts(data, columns, kind):
    """(columns of the chart, chart) pairs: one chart, or one per scale when the columns differ too much."""
    colors = column_colors(data)
    groups = [columns] if fits_one_axis(columns) else [[column] for column in columns]
    built = []
    for group in groups:
        built.append((group, build_chart(data, group, kind, colors)))
    return built


def named_columns(names, question):
    """The columns the question names, else the first one."""
    folded = question.casefold()
    return [name for name in names if name.casefold() in folded][:MAX_COLUMNS] or names[:1]


def first_kind(question, kinds):
    for kind, words in KIND_WORDS.items():
        if kind in kinds and words in question.casefold():
            return kind
    return BAR


def choice_source(choice_key):
    return choice_key.split("|", 1)[0]


def report_entry(key, choice_key, data, columns, kind, index, label):
    names = tuple(column.name for column in columns)
    chart_id = f"{choice_key}|{'/'.join(names)}|{kind}|{index}"
    return {"id": chart_id, "data": data, "columns": names, "kind": kind, "key": key, "label": label,
            "source": choice_source(choice_key)}


def chosen_columns(data, names, question, key, choice_key):
    defaults = named_columns(names, question)
    chosen = st.pills(COLUMNS_LABEL, names, selection_mode="multi", default=defaults,
                      key=f"chart-columns-{key}-{choice_key}")
    if not chosen:
        return []
    if len(chosen) > MAX_COLUMNS:
        st.caption(MAX_COLUMNS_NOTE)
        chosen = chosen[:MAX_COLUMNS]
    return [column for column in data.columns if column.name in chosen]


def render_actions(built, key, choice_key, data, kind, label):
    count = len(built)
    for index, (group, chart) in enumerate(built):
        suffix = "" if count == 1 else f"-{index + 1}"
        download_key = f"chart-download-{key}-{choice_key}{suffix}"
        pin_key = f"chart-pin-{key}-{choice_key}{suffix}"
        left, right = st.columns(2)
        with left:
            st.download_button(DOWNLOAD_BUTTON, data=chart_png(chart), file_name=CHART_FILE_NAME, mime="image/png",
                               key=download_key, width="stretch")
        with right:
            if st.button(PIN_BUTTON, key=pin_key, width="stretch"):
                pin_chart(report_entry(key, choice_key, data, group, kind, index, label))
                st.caption(PINNED_NOTE)


def render_chart_maker(tables, key, question):
    """tables: (citation number, chunk, document name). Draws nothing when no table can make a chart."""
    choices = chartable(tables)
    if not choices:
        return
    with st.container(border=True, key=f"chart-card-{key}"):
        choice_key, number, data, name = pick_table(choices, key)
        names = [column.name for column in data.columns]
        columns = chosen_columns(data, names, question, key, choice_key)
        if not columns:
            return
        kinds = chart_kinds(data, columns)
        kind_key = f"chart-kind-{key}-{choice_key}"
        if kind_key not in st.session_state:
            st.session_state[kind_key] = first_kind(question, kinds)
        elif st.session_state[kind_key] not in kinds:
            st.session_state[kind_key] = BAR
        kind = st.segmented_control(KIND_LABEL, kinds, key=kind_key, required=True)
        if kind is None:
            return
        built = build_charts(data, columns, kind)
        for _group, chart in built:
            st.altair_chart(chart, width="stretch")
        note = SOURCE_NOTE.format(name=name)
        st.caption(note + TOTAL_NOTE if data.has_total else note)
        render_actions(built, key, choice_key, data, kind, name)
