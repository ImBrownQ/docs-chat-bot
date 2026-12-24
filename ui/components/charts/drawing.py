"""Draw the columns of a table with Altair. No widgets here, so a report can draw the same charts."""
import json
from functools import lru_cache

import altair as alt
import vl_convert as vlc

from ui.components.charts.table_data import has_time_labels

BAR = "Cột"
LINE = "Đường"
PIE = "Tròn"
MAX_SLICES = 6
CHART_HEIGHT = 320
CHART_PADDING = 80
BAR_SIZE = 24
PNG_SCALE = 2
# in fixed order, checked for colour blindness
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
# Vega writes 1,234.5: swap the two marks
AXIS_NUMBER = "replace(replace(replace(format(datum.value, ',~f'), /,/g, '_'), '.', ','), /_/g, '.')"


def vietnamese_number(value):
    """1234.5 → 1.234,5"""
    return f"{value:,}".translate(str.maketrans(",.", ".,"))


def chart_kinds(data, columns):
    """Only the kinds that show these columns truthfully."""
    kinds = [BAR]
    if has_time_labels(data.labels):
        kinds.append(LINE)
    if len(columns) == 1 and len(data.labels) <= MAX_SLICES:
        [column] = columns
        is_complete = None not in column.values
        if is_complete and column.unit != "%" and min(column.values) >= 0 and max(column.values) > 0:
            kinds.append(PIE)
    return kinds


def chart_rows(data, columns):
    rows = []
    for column in columns:
        for label, value in zip(data.labels, column.values, strict=True):
            if value is not None:
                rows.append({"label": label, "series": column.name, "value": value,
                             "shown": vietnamese_number(value)})
    return rows


def axis_title(columns):
    names = columns[0].name if len(columns) == 1 else ""
    unit = columns[0].unit
    return f"{names} ({unit})".strip() if unit else names


def column_colors(data):
    """{column name: colour}, so a column keeps its colour whichever others are shown."""
    colors = {}
    for index, column in enumerate(data.columns):
        colors[column.name] = COLORS[index % len(COLORS)]
    return colors


def pie_chart(base, labels):
    scale = alt.Scale(domain=labels, range=COLORS)
    return base.mark_arc(innerRadius=70, stroke="white", strokeWidth=2).encode(
        theta="value:Q",
        color=alt.Color("label:N", sort=labels, title=None, scale=scale),
        order=alt.Order("value:Q", sort="descending"),
    )


def with_axes(base, labels, columns, colors):
    """What lines and pie share: labels across, values up, one colour per column."""
    names = [column.name for column in columns]
    legend = alt.Legend(orient="top") if len(names) > 1 else None
    scale = alt.Scale(domain=names, range=[colors[name] for name in names])
    return base.encode(
        x=alt.X("label:N", sort=labels, title=None, axis=alt.Axis(labelAngle=-30, labelLimit=140)),
        y=alt.Y("value:Q", title=axis_title(columns) or None, axis=alt.Axis(labelExpr=AXIS_NUMBER, tickCount=5)),
        color=alt.Color("series:N", title=None, legend=legend, scale=scale),
    )


def with_bar_axes(base, labels, columns, colors):
    """Horizontal bars: labels down, values across, one colour per column."""
    names = [column.name for column in columns]
    legend = alt.Legend(orient="top") if len(names) > 1 else None
    scale = alt.Scale(domain=names, range=[colors[name] for name in names])
    return base.encode(
        y=alt.Y("label:N", sort=labels, title=None, axis=alt.Axis(labelLimit=140)),
        x=alt.X("value:Q", title=axis_title(columns) or None, axis=alt.Axis(labelExpr=AXIS_NUMBER, tickCount=5)),
        color=alt.Color("series:N", title=None, legend=legend, scale=scale),
    )


def line_chart(base):
    return base.mark_line(point=alt.OverlayMarkDef(size=70), strokeWidth=2)


def bar_chart(base, labels, columns, colors):
    names = [column.name for column in columns]
    chart = with_bar_axes(base, labels, columns, colors)
    if len(names) == 1:
        return chart.mark_bar(cornerRadiusEnd=4, size=BAR_SIZE)
    return chart.mark_bar(cornerRadiusEnd=4).encode(yOffset=alt.YOffset("series:N", sort=names))


@lru_cache(maxsize=32)
def chart_png_from_spec(spec_json):
    return vlc.vegalite_to_png(json.loads(spec_json), scale=PNG_SCALE)


def chart_png(chart):
    """PNG bytes of a built Altair chart, for the download button and the Word report."""
    return chart_png_from_spec(json.dumps(chart.to_dict(), sort_keys=True))


def chart_height(data, kind):
    """Horizontal bars need room per row; a fixed 320 px makes them overlap past about 14 rows."""
    if kind != BAR:
        return CHART_HEIGHT
    return max(CHART_HEIGHT, len(data.labels) * BAR_SIZE + CHART_PADDING)


def build_chart(data, columns, kind, colors):
    labels = list(data.labels)
    tooltip = [alt.Tooltip("label:N", title="Mục"), alt.Tooltip("series:N", title="Số liệu"),
               alt.Tooltip("shown:N", title="Giá trị")]
    base = alt.Chart(alt.Data(values=chart_rows(data, columns))).encode(tooltip=tooltip)
    if kind == PIE:
        chart = pie_chart(base, labels)
    elif kind == LINE:
        chart = line_chart(with_axes(base, labels, columns, colors))
    else:
        chart = bar_chart(base, labels, columns, colors)
    return chart.properties(height=chart_height(data, kind))
