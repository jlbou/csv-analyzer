"""The charts of the analysis page, and the choices that steer them.

What the visitor chose (focus column, the column to inspect, what to compare) travels in
the page's address, so a link or a reload shows the same view. Anything missing or no
longer valid (a column whose type changed) falls back to the defaults (utils/choices.py).
Charts are the Vega-Lite specs of utils/vl_charts.py; the browser draws them (vega-embed).
"""
import json
from dataclasses import dataclass, field
from urllib.parse import urlencode

import pandas as pd
from pandas.api.types import is_datetime64_any_dtype, is_numeric_dtype

from csv_analyzer.utils import vl_charts
from csv_analyzer.utils.analysis import get_column_info, guess_focus
from csv_analyzer.utils.chart_helpers import AGGREGATIONS, MAX_HEATMAP_COLUMNS, NO_VALUE
from csv_analyzer.utils.choices import (columns_of, default_group, default_value, first_chartable, group_columns,
                           heatmap_columns)
from csv_analyzer.i18n import integer, number as format_number, percent
from csv_analyzer.utils.report import LABELS_URL, TILES_ATTRIBUTION, TILES_MAX_ZOOM, TILES_URL, map_data
from csv_analyzer.utils.types import ColumnType, find_coordinates

NO_FOCUS = "-"  # in the address: the visitor chose no focus column


@dataclass
class View:
    """The visitor's choices, checked against the data. None means "not chosen"."""
    focus: str | None = None
    column: str | None = None
    value: str | None = None
    group: str | None = None
    agg: str | None = None
    palette: str | None = None
    chosen: dict = field(default_factory=dict)  # only what was in the address, to keep it there

    @classmethod
    def from_query(cls, query) -> "View":
        keys = ("focus", "column", "value", "group", "agg", "palette")
        chosen = {k: query.get(k) for k in keys if query.get(k)}
        return cls(**{k: chosen.get(k) for k in keys}, chosen=chosen)

    def query(self, **changes) -> str:
        """The address query for this view with some choices changed (None removes one)."""
        merged = {**self.chosen, **changes}
        return urlencode({k: v for k, v in merged.items() if v})


def spec_json(chart) -> str:
    """A chart as JSON safe to put inside <script type="application/json">."""
    # No schema validation here: it took a third of the time of a page on the server, and the
    # specs come from our own functions, validated by the tests (tests/test_vl_charts.py).
    spec = chart.to_dict(validate=False)
    spec.pop("usermeta", None)  # a sizing hint the pages don't use
    return json.dumps(spec).replace("</", "<\\/").replace("<!--", "<\\!--")


def resolve(df: pd.DataFrame, types: dict, view: View) -> dict:
    """Every choice with its default filled in and its options listed."""
    numeric = columns_of(df, types, ColumnType.NUMERIC)
    coordinates = find_coordinates(df, types)
    focusable = numeric if len(numeric) >= 2 else []

    if view.focus == NO_FOCUS or not focusable:
        focus = None
    elif view.focus in focusable:
        focus = view.focus
    else:
        focus = guess_focus(focusable)

    column = view.column if view.column in df.columns else (focus or first_chartable(df, types))

    values = [c for c in numeric if not coordinates or c not in coordinates]
    groups = group_columns(df, types)
    value = group = agg = None
    if values and groups:
        value = view.value if view.value in values else (focus if focus in values else default_value(df, values))
        group = view.group if view.group in groups else default_group(df, types, groups)
        agg = view.agg if view.agg in AGGREGATIONS else next(iter(AGGREGATIONS))

    return {"numeric": numeric, "focusable": focusable, "focus": focus, "column": column,
            "values": values, "groups": groups, "value": value, "group": group, "agg": agg,
            "coordinates": coordinates}


# ------------------------------------------------------------------ cards

def focus_card(df, types, chosen, t, facts=None) -> dict | None:
    focus = chosen["focus"]
    if not focus:
        return None
    correlations = facts.spearman_with(focus) if facts else None
    chart = vl_charts.target_correlation(df, focus, correlations=correlations)
    return {"title": t("charts.moves_with", name=focus), "spec": spec_json(chart)}


def column_card(df, types, chosen, t, stats_rows: dict) -> dict:
    """Facts about one column and the chart that fits its type."""
    column = chosen["column"]
    series = df[column]
    column_type = types[column]
    info = get_column_info(df, column)
    facts = [(t("column.type"), t(f"type.{column_type.value}")),
             (t("column.missing"), f"{integer(series.isna().sum())} ({percent(series.isna().mean())})"),
             (t("column.unique"), integer(info['Unique values']))]
    if is_numeric_dtype(series) and series.notna().any():
        facts += [(t(f"stats.{name}"), value) for name, value in stats_rows.get(column, [])]
    elif is_datetime64_any_dtype(series) and series.notna().any():
        facts += [(t("column.first"), info["First"]), (t("column.last"), info["Last"])]
    frequent = [(value, integer(count)) for value, count in info["Most frequent values"].items()]

    spec, message = None, None
    if series.dropna().empty:
        message = t("column.empty")
    elif column_type is ColumnType.NUMERIC:
        spec = spec_json(vl_charts.numeric_distribution(series))
    elif column_type is ColumnType.CATEGORICAL:
        spec = spec_json(vl_charts.top_categories(series))
    elif column_type is ColumnType.DATETIME:
        spec = spec_json(vl_charts.counts_over_time(series))
    else:
        message = t("column.no_chart", type=t(f"type.{column_type.value}"))
    return {"name": column, "facts": facts, "frequent": frequent if column_type is not ColumnType.NUMERIC else [],
            "spec": spec, "message": message, "options": list(df.columns)}


def compare_card(df, types, chosen, t) -> dict:
    if not chosen["value"]:
        return {"message": t("compare.needs")}
    value, group, agg = chosen["value"], chosen["group"], chosen["agg"]
    if types[group] is ColumnType.DATETIME:
        chart = vl_charts.numeric_over_time(df, value, group, agg)
    else:
        chart = vl_charts.numeric_by_category(df, value, group, agg)
    return {"value": value, "group": group, "agg": agg, "values": chosen["values"], "groups": chosen["groups"],
            "aggs": [(key, t(f"agg.{key}")) for key in AGGREGATIONS], "spec": spec_json(chart), "message": None}


def correlation_card(df, types, chosen, t, facts=None) -> dict | None:
    numeric = [c for c in chosen["numeric"] if not chosen["coordinates"] or c not in chosen["coordinates"]]
    if len(numeric) < 2:
        return None
    focus = chosen["focus"]
    correlations = facts.spearman_with(focus) if facts and focus and len(numeric) > MAX_HEATMAP_COLUMNS else None
    shown = heatmap_columns(df, numeric, focus, correlations)
    note = None
    if len(shown) < len(numeric):
        note = t("correlation.capped_focus" if chosen["focus"] else "correlation.capped",
                 shown=len(shown), total=len(numeric), name=chosen["focus"] or "")
    matrix = facts.spearman_matrix(shown) if facts else None
    return {"spec": spec_json(vl_charts.correlation(df[shown], matrix)), "note": note, "max": MAX_HEATMAP_COLUMNS}


def map_card(df, types, chosen, t) -> dict | None:
    if not chosen["coordinates"]:
        return None
    lat, lon = chosen["coordinates"]
    focus = chosen["focus"]
    found = map_data(df, lat, lon, focus)
    legend = [(color, f"{format_number(low)} – {format_number(high)}") for color, low, high in found["legend"]]
    if focus and found["missing"]:
        legend.append((NO_VALUE, t("map.no_value", count=integer(found['missing']))))
    payload = {"points": found["points"], "palette": found["palette"], "label": focus or "",
               "tiles": TILES_URL, "labels": LABELS_URL, "nativeZoom": TILES_MAX_ZOOM,
               "attribution": TILES_ATTRIBUTION}
    note = (t("map.sampled", shown=integer(found['shown']), total=integer(found['total']))
            if found["shown"] < found["total"] else None)
    return {"payload": json.dumps(payload).replace("</", "<\\/").replace("<!--", "<\\!--"),
            "legend": legend, "focus": focus, "note": note}


def report_options(df, types, name: str, view: View, ambiguous: dict | None = None):
    """What the report shows for these choices: the same defaults as the page (and the
    command line's `csv-analyzer report`), so both always match."""
    from csv_analyzer.utils.report import ReportOptions
    chosen = resolve(df, types, view)
    return ReportOptions(file_name=name, focus=chosen["focus"], group=chosen["group"],
                         agg=chosen["agg"] or "mean", coordinates=chosen["coordinates"], palette=view.palette,
                         ambiguous=ambiguous or {})
