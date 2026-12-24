"""What the report page keeps in this session: pinned chart choices and the selected sources."""
import streamlit as st

CHARTS_KEY = "report_charts"
SELECTED_KEY = "report_sources"
DRAFT_KEY = "report_draft"


def pinned_charts():
    return st.session_state.setdefault(CHARTS_KEY, [])


def pin_chart(entry):
    """Replace an earlier pin of the same chart, so a chart is listed once."""
    charts = pinned_charts()
    charts[:] = [chart for chart in charts if chart["id"] != entry["id"]]
    charts.append(entry)


def selected_sources():
    return st.session_state.setdefault(SELECTED_KEY, [])


def set_selected_sources(sources):
    st.session_state[SELECTED_KEY] = list(sources)


def toggle_source(source, chosen):
    sources = selected_sources()
    if chosen and source not in sources:
        sources.append(source)
    elif not chosen and source in sources:
        sources.remove(source)


def report_draft():
    return st.session_state.get(DRAFT_KEY)


def set_report_draft(report):
    st.session_state[DRAFT_KEY] = report
