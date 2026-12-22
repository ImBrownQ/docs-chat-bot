"""Chart maker under an answer: the user picks a source table, its columns and a chart kind.

The figures come from the table itself, never from the model."""
import streamlit as st

from ui.components.charts.drawing import BAR, LINE, PIE, build_chart, chart_kinds, column_colors
from ui.components.charts.table_data import fits_one_axis, read_table

TITLE = "Vẽ biểu đồ"
TABLE_LABEL = "Bảng số liệu"
COLUMNS_LABEL = "Cột số liệu"
KIND_LABEL = "Kiểu biểu đồ"
KIND_WORDS = {LINE: "biểu đồ đường", PIE: "biểu đồ tròn"}
MAX_COLUMNS = 3
SOURCE_NOTE = "Số liệu lấy nguyên từ bảng trong: {name}."
TOTAL_NOTE = " Không vẽ dòng tổng."


def chartable(tables):
    found = []
    for number, chunk, name in tables:
        data = read_table(chunk)
        if data is not None:
            found.append((number, data, name))
    return found


def pick_table(choices, key):
    if len(choices) == 1:
        return choices[0]
    index = st.selectbox(TABLE_LABEL, range(len(choices)), key=f"chart-table-{key}",
                         format_func=lambda position: f"[{choices[position][0]}] {choices[position][2]}")
    return choices[index]


def draw(data, columns, kind):
    colors = column_colors(data)
    groups = [columns] if fits_one_axis(columns) else [[column] for column in columns]
    for group in groups:
        st.altair_chart(build_chart(data, group, kind, colors), width="stretch")


def named_columns(names, question):
    """The columns the question names, else the first one."""
    folded = question.casefold()
    return [name for name in names if name.casefold() in folded][:MAX_COLUMNS] or names[:1]


def first_kind(question, kinds):
    for kind, words in KIND_WORDS.items():
        if kind in kinds and words in question.casefold():
            return kind
    return BAR


def render_chart_maker(tables, key, question, opened=False):
    """tables: (citation number, chunk, document name). Draws nothing when no table can make a chart."""
    choices = chartable(tables)
    if not choices:
        return
    with st.expander(TITLE, expanded=opened):
        number, data, name = pick_table(choices, key)
        names = [column.name for column in data.columns]
        # the keys hold the table number: another table starts from its own first column
        chosen = st.multiselect(COLUMNS_LABEL, names, default=named_columns(names, question),
                                max_selections=MAX_COLUMNS, key=f"chart-columns-{key}-{number}")
        if not chosen:
            return
        columns = [column for column in data.columns if column.name in chosen]
        kinds = chart_kinds(data, columns)
        kind_key = f"chart-kind-{key}-{number}"
        if kind_key not in st.session_state:
            st.session_state[kind_key] = first_kind(question, kinds)
        elif st.session_state[kind_key] not in kinds:
            st.session_state[kind_key] = BAR
        kind = st.segmented_control(KIND_LABEL, kinds, key=kind_key, required=True)
        draw(data, columns, kind)
        note = SOURCE_NOTE.format(name=name)
        st.caption(note + TOTAL_NOTE if data.has_total else note)
