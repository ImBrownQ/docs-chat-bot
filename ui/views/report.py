"""The report page: a draft comparison of the chosen documents, its charts, adjustments and Word file."""
import logging

import streamlit as st

from generation.report.models import DRAFT_NOTE, HIGHLIGHTS_HEADING, NO_HIGHLIGHTS, TABLE_HEADING
from ui.components.report.charts import chart_images, render_report_charts, report_charts
from ui.components.report.table import report_names, table_markdown
from ui.config import SERVICE_ERROR
from ui.services.api_client import ServiceError
from ui.state.report import draft_versions, pinned_charts, report_draft, set_report_draft
from ui.state.selection import selected_sources

TITLE = "Báo cáo"
TITLE_PATTERN = "So sánh {count} tài liệu"
NEED_SELECTION = "Chọn ít nhất hai tài liệu ở trang Tài liệu để lập báo cáo so sánh."
SELECT_BUTTON = "Chọn tài liệu"
SELECT_KEY = "report-select"
DOWNLOAD_BUTTON = "Tải file Word"
DOWNLOAD_KEY = "report-download"
CHANGE_BUTTON = "Đổi tài liệu"
CHANGE_KEY = "report-change"
ADJUST_HEADING = "Chỉnh báo cáo"
SHORTEN_BUTTON = "Ngắn hơn"
SHORTEN_KEY = "report-shorten"
PENALTY_BUTTON = "Thêm điều khoản phạt"
PENALTY_KEY = "report-penalty"
ADD_BUTTON = "Thêm tài liệu"
ADD_KEY = "report-add"
FILE_NAME = "bao-cao-so-sanh.docx"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
BUILD_SPINNER = "Đang đọc tài liệu và lập báo cáo…"
ADJUST_SPINNER = "Đang chỉnh báo cáo…"
NO_PENALTY_FOUND = "Không thấy điều khoản phạt trong các tài liệu đã chọn."

logger = logging.getLogger(__name__)


def joined_names(names):
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " và " + names[-1]


def same_sources(draft, sources):
    return draft is not None and tuple(row.source for row in draft.rows) == tuple(sources)


def current_draft(api, sources):
    versions = api.report_versions(sources)
    draft = report_draft()
    if same_sources(draft, sources) and draft_versions() == versions:
        return draft
    with st.spinner(BUILD_SPINNER):
        draft = api.build_report(sources)
    set_report_draft(draft, versions)
    return draft


def load_draft(api, sources):
    try:
        return current_draft(api, sources)
    except ServiceError as failure:
        logger.error("Building the report failed: %s %s", failure, failure.hint)
        st.error(SERVICE_ERROR)
    except Exception:
        logger.exception("Building the report failed")
        st.error(SERVICE_ERROR)
    return None


def apply_adjustment(api, draft, action, unchanged_notice=""):
    try:
        with st.spinner(ADJUST_SPINNER):
            updated = action(draft)
    except ServiceError as failure:
        logger.error("Adjusting the report failed: %s %s", failure, failure.hint)
        st.error(SERVICE_ERROR)
        return
    except Exception:
        logger.exception("Adjusting the report failed")
        st.error(SERVICE_ERROR)
        return
    if unchanged_notice and updated == draft:
        st.info(unchanged_notice)
        return
    set_report_draft(updated)
    st.rerun()


def render_empty(open_library):
    st.title(TITLE)
    st.info(NEED_SELECTION)
    if st.button(SELECT_BUTTON, key=SELECT_KEY, type="primary"):
        open_library()


def render_header(names, word_bytes, open_library):
    heading, actions = st.columns([4, 2], vertical_alignment="bottom")
    with heading:
        st.title(TITLE_PATTERN.format(count=len(names)))
        st.markdown(joined_names(names))
    download_column, change_column = actions.columns(2)
    with download_column:
        st.download_button(DOWNLOAD_BUTTON, data=word_bytes, file_name=FILE_NAME, mime=DOCX_MIME,
                           key=DOWNLOAD_KEY, icon=":material/download:", width="stretch")
    with change_column:
        if st.button(CHANGE_BUTTON, key=CHANGE_KEY, width="stretch"):
            open_library()


def render_highlights(draft):
    st.subheader(HIGHLIGHTS_HEADING)
    if draft.highlights:
        st.markdown("\n".join(f"- {highlight.text}" for highlight in draft.highlights))
    else:
        st.markdown(NO_HIGHLIGHTS)


def render_table(draft, names):
    st.subheader(TABLE_HEADING)
    st.markdown(table_markdown(draft, names))


def render_adjustments(api, draft, open_library):
    st.subheader(ADJUST_HEADING)
    shorten_column, penalty_column, add_column = st.columns(3)
    with shorten_column:
        shorten = st.button(SHORTEN_BUTTON, key=SHORTEN_KEY, width="stretch")
    with penalty_column:
        penalty = st.button(PENALTY_BUTTON, key=PENALTY_KEY, width="stretch")
    with add_column:
        add = st.button(ADD_BUTTON, key=ADD_KEY, width="stretch")
    if shorten:
        apply_adjustment(api, draft, api.shorten_report)
    elif penalty:
        apply_adjustment(api, draft, api.add_penalty_points, NO_PENALTY_FOUND)
    elif add:
        open_library()


def render_report(api, open_library):
    sources = selected_sources()
    if len(sources) < 2:
        render_empty(open_library)
        return
    draft = load_draft(api, sources)
    if draft is None:
        return
    names = report_names(draft)
    charts = report_charts(draft.documents, pinned_charts())
    word_bytes = api.report_word(draft, names, chart_images(charts))
    render_header([names[row.source] for row in draft.rows], word_bytes, open_library)
    st.warning(DRAFT_NOTE)
    render_highlights(draft)
    render_table(draft, names)
    render_report_charts(charts)
    render_adjustments(api, draft, open_library)
