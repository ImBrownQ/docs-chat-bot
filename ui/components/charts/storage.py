"""Convert chart table data to/from persisted models and save chart edits without duplicate rows."""
import logging
from dataclasses import replace

import streamlit as st

from ui.components.charts.table_data import Column, TableData
from ui.components.reply_context import ReplyContext
from ui.services.api_types import ChartColumn, ChartDraft, ChartTable
from ui.state.session import CHART_SAVE_PREFIX, update_exchange_charts

logger = logging.getLogger(__name__)


def chart_table_from_data(data):
    """TableData -> immutable ChartTable model with every numeric column kept."""
    columns = tuple(
        ChartColumn(name=column.name, unit=column.unit, values=tuple(column.values))
        for column in data.columns
    )
    return ChartTable(labels=tuple(data.labels), columns=columns, has_total=bool(data.has_total))


def table_data_from_chart_table(table):
    """ChartTable snapshot -> TableData used by the chart drawing code, without re-reading documents."""
    columns = tuple(
        Column(name=column.name, unit=column.unit, values=tuple(column.values))
        for column in table.columns
    )
    return TableData(labels=tuple(table.labels), columns=columns, has_total=bool(table.has_total))


def content_of_draft(draft):
    return (
        draft.source, draft.table_key, draft.label, draft.kind,
        tuple(draft.selected_columns), draft.table,
    )


def content_of_snapshot(snapshot):
    return (
        snapshot.source, snapshot.table_key, snapshot.label, snapshot.kind,
        tuple(snapshot.selected_columns), snapshot.table,
    )


def build_chart_draft(source, table_key, label, kind, selected_columns, data, draft_id=""):
    return ChartDraft(
        source=source,
        table_key=table_key,
        label=label,
        kind=kind,
        selected_columns=tuple(selected_columns),
        table=chart_table_from_data(data),
        id=draft_id,
        position=None,
    )


def save_chart_snapshot(api, user_id, exchange_id, draft):
    try:
        return api.save_chart(user_id, exchange_id, draft)
    except Exception:
        logger.exception("Saving chart snapshot for exchange %s failed", exchange_id)
        return None


def _sync_session_charts(api, user_id, exchange_id):
    try:
        charts = api.exchange_charts(user_id, exchange_id)
    except Exception:
        logger.exception("Reading chart snapshots for exchange %s failed", exchange_id)
        return
    update_exchange_charts(exchange_id, charts)


def persist_card_chart(context: ReplyContext, slot_index, initial, draft):
    """Create the card's snapshot once, then update that row whenever table, columns or kind change."""
    if not draft.selected_columns:
        return None
    state_key = f"{CHART_SAVE_PREFIX}{context.user_id}-{context.exchange_id}-{slot_index}"
    saved_state = st.session_state.get(state_key)
    if saved_state is not None:
        draft_id, baseline = saved_state
    elif initial is not None:
        draft_id, baseline = initial.id, content_of_snapshot(initial)
    else:
        draft_id, baseline = "", None

    draft = replace(draft, id=draft_id)
    content = content_of_draft(draft)
    if draft_id and content == baseline:
        return None

    saved = save_chart_snapshot(context.api, context.user_id, context.exchange_id, draft)
    if saved is None:
        return None
    st.session_state[state_key] = (saved.id, content)
    _sync_session_charts(context.api, context.user_id, context.exchange_id)
    return saved
