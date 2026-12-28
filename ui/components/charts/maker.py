"""Chart card under an answer: the user picks a source table, its columns and a chart kind.

The figures come from the table itself, never from the model. Persisted cards save their snapshot."""
from functools import partial

import streamlit as st

from generation.citations import LABEL_SEPARATOR, page_text
from ui.components.charts.drawing import BAR, LINE, PIE, build_chart, chart_kinds, chart_png, column_colors
from ui.components.charts.storage import build_chart_draft, persist_card_chart, table_data_from_chart_table
from ui.components.charts.table_data import fits_one_axis, read_table_parts
from ui.components.reply_context import ReplyContext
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


def choices_with_snapshots(tables, saved_charts):
    """Chart choices from chunks, plus every saved snapshot's exact table data (even without Qdrant chunks)."""
    choices = chartable(tables)
    if not saved_charts:
        return choices
    merged = {choice[0]: choice for choice in choices}
    for snapshot in saved_charts:
        existing = merged.get(snapshot.table_key)
        number = existing[1] if existing is not None else snapshot.position + 1
        data = table_data_from_chart_table(snapshot.table)
        merged[snapshot.table_key] = (snapshot.table_key, number, data, snapshot.label)
    return list(merged.values())


def choice_label(labels, choice_key):
    return labels[choice_key]


def pick_table(choices, key, initial_choice_key=""):
    if len(choices) == 1:
        return choices[0]
    labels = {choice[0]: choice[3] for choice in choices}
    keys = list(labels)
    default_index = keys.index(initial_choice_key) if initial_choice_key in keys else 0
    chosen_key = st.selectbox(TABLE_LABEL, keys, index=default_index, key=f"chart-table-{key}",
                              format_func=partial(choice_label, labels))
    return next(choice for choice in choices if choice[0] == chosen_key)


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


def chosen_columns(data, names, question, key, choice_key, defaults=None):
    if defaults is None:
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


def _initial_selection(initial, choice_key, names):
    if initial is None or choice_key != initial.table_key:
        return None, None
    defaults = [name for name in initial.selected_columns if name in names]
    return (defaults or None), initial.kind


def _render_card(choices, key, question, context, slot_index, initial):
    card_key = key if slot_index == 0 else f"{key}-card-{slot_index}"
    card_container_key = f"chart-card-{key}" if slot_index == 0 else f"chart-card-{key}-{slot_index}"
    with st.container(border=True, key=card_container_key):
        initial_table_key = initial.table_key if initial is not None else ""
        choice_key, _number, data, name = pick_table(choices, card_key, initial_table_key)
        names = [column.name for column in data.columns]
        defaults, initial_kind = _initial_selection(initial, choice_key, names)
        columns = chosen_columns(data, names, question, card_key, choice_key, defaults)
        if not columns:
            return
        kinds = chart_kinds(data, columns)
        kind_key = f"chart-kind-{card_key}-{choice_key}"
        if kind_key not in st.session_state:
            st.session_state[kind_key] = initial_kind if initial_kind in kinds else first_kind(question, kinds)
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
        render_actions(built, card_key, choice_key, data, kind, name)
        if context.persist_charts:
            source = (initial.source if initial is not None and choice_key == initial.table_key
                      else choice_source(choice_key))
            shown_label = initial.label if initial is not None and choice_key == initial.table_key else name
            selected = tuple(column.name for column in columns)
            draft = build_chart_draft(source, choice_key, shown_label, kind, selected, data)
            persist_card_chart(context, slot_index, initial, draft)


def render_chart_maker(tables, key, question, context=None):
    """tables: (citation number, chunk, document name). Saved snapshots also draw without any chunks."""
    context = context or ReplyContext()
    choices = choices_with_snapshots(tables, context.saved_charts)
    if not choices:
        return
    if context.saved_charts:
        for slot_index, snapshot in enumerate(context.saved_charts):
            _render_card(choices, key, question, context, slot_index, snapshot)
        return
    _render_card(choices, key, question, context, 0, None)
