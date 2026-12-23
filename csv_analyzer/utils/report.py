"""Build a self-contained HTML report of an analysis.

One .html file that opens offline and can be emailed: styles, chart libraries
(Vega, Vega-Lite, vega-embed) and map library (Leaflet) are embedded, never linked.
The charts are the same interactive ones as in the app (utils/vl_charts.py).


Privacy and safety:
  - Identifier columns (emails, phones, ids) never show values in the report.
  - Every string that comes from the user's file (column names, labels) is
    escaped before it goes into the HTML, so a file cannot inject markup or
    scripts into the report.
"""
import base64
import html
import io
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

from csv_analyzer.i18n import _localize, date, integer, language, text, vega_locale
from csv_analyzer.utils import chart_helpers as charts
from csv_analyzer.utils import vl_charts
from csv_analyzer.utils.analysis import get_summary
from csv_analyzer.utils.quality import format_number, issue_sentences, quality_report
from csv_analyzer.utils.types import ColumnType

MAX_COLUMN_CHARTS = 12
MAX_CATEGORIES_FOR_CHART = 50   # a "top 15 of 14,387 titles" chart says nothing
MIN_DATES_FOR_CHART = 10        # 3 scrape dates make a meaningless time line
NEAR_DUPLICATE_RHO = 0.95       # columns this correlated say the same thing: chart only one
FOLD_TABLES_OVER = 15           # longer tables start folded (click to open)
MAX_MAP_POINTS = 20_000         # more points make the file heavy and the map slow

# Leaflet 1.9.4 (BSD-2-Clause, see vendor/leaflet/LICENSE), embedded so the
# report loads no code from outside. Only the background map tiles need internet;
# offline, the points still show on a plain background.
_VENDOR = Path(__file__).parent / "vendor" / "leaflet"
# Vega 6.4.2, Vega-Lite 6.4.1 (the version Altair targets), vega-embed 7.5.0 and
# vega-interpreter 2.3.2, BSD-3-Clause (see vendor/vega/LICENSE-*): they draw the same
# charts as the app. The interpreter runs chart expressions without eval, so a shared
# report needs no 'unsafe-eval' in its Content-Security-Policy.
_VEGA = Path(__file__).parent / "vendor" / "vega"
# Esri World Light Gray Canvas: free, no API key, works from a file opened locally
# (CARTO now refuses requests without a key). Base = streets; reference = place
# and neighbourhood names, drawn above the points so they stay readable.
_ESRI = "https://{s}.arcgisonline.com/ArcGIS/rest/services/Canvas"
TILES_URL = _ESRI + "/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
LABELS_URL = _ESRI + "/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
TILES_MAX_ZOOM = 16  # deepest zoom Esri serves these layers at; Leaflet upscales beyond
TILES_ATTRIBUTION = ("Sources: Esri, HERE, Garmin, &copy; "
                     "<a href='https://www.openstreetmap.org/copyright'>OpenStreetMap</a> contributors, "
                     "and the GIS user community")


@dataclass
class ReportOptions:
    """What the user was looking at in the app, so the report matches it."""
    file_name: str = "data.csv"
    focus: str | None = None              # numeric column to explain
    group: str | None = None              # categorical/date column for the relationship chart
    agg: str = "mean"
    coordinates: tuple[str, str] | None = None
    palette: str | None = None            # chart colours (utils.chart_helpers.PALETTES); None = blue
    ambiguous: dict[str, str] = field(default_factory=dict)  # utils.types.ambiguous_thousands


def build_report(df: pd.DataFrame, types: dict[str, ColumnType], options: ReportOptions) -> str:
    """Return the full HTML document as a string, with charts in the chosen palette."""
    with charts.using_palette(options.palette):
        return _build_report(df, types, options)


def _build_report(df: pd.DataFrame, types: dict[str, ColumnType], options: ReportOptions) -> str:
    summary = get_summary(df)
    quality = quality_report(df, types, options.ambiguous)
    sections = [
        _header(df, summary, quality, options),
        _quality_section(quality, summary["Number of duplicated"]),
        _types_section(df, types),
        _statistics_section(summary["Statistics"]),
        _focus_section(df, types, options),
        _locations_section(df, options),
        _correlation_section(df, types, options),
        _column_charts_section(df, types, options.focus),
    ]
    body = "\n".join(s for s in sections[1:] if s)
    title = _e(text("report.title", name=options.file_name))
    rows, columns = summary["Number of rows"], summary["Number of columns"]
    meta = _e(text("report.rows_columns", rows=integer(rows), columns=integer(columns)))
    footer = _e(text("report.footer", date=date(datetime.now(), "%d %B %Y, %H:%M")))
    return f"""<!DOCTYPE html>
<html lang="{language()}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{_font_face()}{_CSS}</style></head>
<body>
<header class="bar"><div class="bar-row">
  <span class="brand">{_MARK}CSV Analyzer</span><span class="sep">/</span>
  <span class="file">{_e(options.file_name)}</span><span class="meta">{meta}</span>
</div></header>
<main>
{sections[0]}
{body}
<footer>{footer}</footer>
</main>{_chart_scripts() if "class='vl'" in body else ""}</body></html>"""


# ---------------------------------------------------------------- sections

def _header(df, summary, quality, options):
    metrics = "".join(
        f"<div class='metric'><span class='value'>{value}</span><span class='label'>{label}</span></div>"
        for label, value in [
            (text("metrics.rows"), integer(summary['Number of rows'])),
            (text("metrics.columns"), integer(summary['Number of columns'])),
            (text("metrics.duplicates"), integer(summary['Number of duplicated'])),
            (text("metrics.to_review"), integer(len(quality))),
        ]
    )
    focus = (f"<p class='lead'>{_e(text('report.explains'))} <b>{_e(options.focus)}</b></p>"
             if options.focus else "")
    return f"<h1>{_e(options.file_name)}</h1>{focus}<div class='metrics'>{metrics}</div>"


def _quality_section(quality, duplicates):
    sentences = issue_sentences(quality, duplicates)
    if not sentences:
        return (f"<section class='checks ok'><h2>{_e(text('report.quality'))}</h2>"
                f"<p>{_e(text('report.quality_none'))}</p></section>")
    heading = (text("report.check_one") if len(sentences) == 1
               else text("report.check_many", count=integer(len(sentences))))
    items = "".join(f"<li>{f'<b>{_e(column)}</b>: ' if column else ''}{_e(text)}</li>"
                    for column, text in sentences)
    return (f"<section class='checks'><h2>{_e(text('report.quality'))}</h2><p class='checks-lead'>{_e(heading)} "
            f"{_e(text('report.check_lead'))}</p><ul>{items}</ul></section>")


def _types_section(df, types):
    # No example values on purpose: they could be personal data (emails, names).
    # Exports often carry many columns with no value at all (Airbnb listings: a dozen): with
    # two or more, they are named once under the table instead of filling it with 100 % rows.
    empty = [c for c in df.columns if df[c].isna().all()]
    shown = [c for c in df.columns if c not in empty] if len(empty) >= 2 else list(df.columns)
    rows = pd.DataFrame({
        text("report.col.column"): shown,
        text("report.col.type"): [text(f"type.{types[c].value}") for c in shown],
        text("report.col.missing"): [round(df[c].isna().mean() * 100, 1) for c in shown],
        text("report.col.distinct"): [int(df[c].nunique()) for c in shown],
    })
    note = ""
    if len(shown) < len(df.columns):
        names = ", ".join(map(str, empty))
        note = f"<p class='table-note'>{_e(text('report.empty_left_out', count=integer(len(empty)), names=names))}</p>"
    return _card(_e(text("report.columns")), _fold(_table(rows), len(rows)) + note)


def _statistics_section(statistics):
    if statistics is None:
        return ""
    # One row per column: a wide table with dozens of columns doesn't fit a page.
    table = statistics.T.round(2).rename(columns=lambda name: text(f"stats.{name}"))  # Mean, Median... as in the analyzer
    return _card(_e(text("report.statistics")), _fold(_table(table, index=True), len(statistics.columns)),
                 hint=_e(text("report.statistics_hint")))


def _focus_section(df, types, options):
    focus = options.focus
    if not focus or focus not in df.columns:
        return ""
    parts = []
    if df.select_dtypes(include="number").shape[1] >= 2:
        parts.append(_vl(vl_charts.target_correlation(df, focus)))
    group = options.group
    if group in df.columns:
        if types[group] is ColumnType.DATETIME:
            parts.append(_vl(vl_charts.numeric_over_time(df, focus, group, options.agg)))
        elif types[group] is ColumnType.CATEGORICAL:
            parts.append(_vl(vl_charts.numeric_by_category(df, focus, group, options.agg)))
    return _card(_e(text("report.what_explains", name=focus)), "".join(parts)) if parts else ""


def _locations_section(df, options):
    if not options.coordinates:
        return ""
    lat, lon = options.coordinates
    return _card(_e(text("report.map")), interactive_map(df, lat, lon, options.focus))


def map_data(df, lat, lon, focus=None) -> dict:
    """The points of a map and their colours: shared by this report and the web analyzer.

    points: [lat, lon, palette index, focus value or None], lowest values first so the
    highest stay visible where points overlap; legend: (colour, low, high) per bin.
    """
    points = df[[lat, lon]].dropna().astype(float)
    total = len(points)
    if total > MAX_MAP_POINTS:
        points = points.sample(MAX_MAP_POINTS, random_state=0)

    if focus:
        values = df.loc[points.index, focus]
        colors, legend = charts.color_bins(values, list(charts.palette().sequential), charts.NO_VALUE)
        values = values.astype(float).round(2).tolist()
    else:
        colors, legend, values = pd.Series(charts.palette().series, index=points.index), [], [None] * len(points)

    palette = sorted(set(colors))
    data = [[round(la, 5), round(lo, 5), palette.index(c), None if pd.isna(v) else v]
            for la, lo, c, v in zip(points[lat], points[lon], colors, values)]
    # draw points without a value first and the highest values last, so grey dots
    # never hide coloured ones and the top 20% stays visible where points overlap
    data.sort(key=lambda p: -1 if p[3] is None else p[3])
    missing = int(pd.isna(pd.Series(values)).sum()) if focus else 0
    return {"points": data, "palette": palette, "legend": legend, "missing": missing,
            "shown": len(points), "total": total}


def interactive_map(df, lat, lon, focus=None) -> str:
    """A zoomable map of the points (Leaflet), coloured like the app's map, with a legend."""
    found = map_data(df, lat, lon, focus)
    note = ""
    if found["shown"] < found["total"]:
        sampled = text("report.map_sampled", shown=integer(found["shown"]), total=integer(found["total"]))
        note = f"<p class='note'>{_e(sampled)}</p>"
    # Leaflet renders tooltips as HTML: the column name must be escaped here too.
    payload = _json_for_script({"points": found["points"], "palette": found["palette"], "label": _e(focus or ""),
                                "tiles": TILES_URL, "labels": LABELS_URL, "nativeZoom": TILES_MAX_ZOOM,
                                "attribution": TILES_ATTRIBUTION})
    legend_html = _map_legend(focus, found["legend"], found["missing"])
    return f"""{note}<style>{(_VENDOR / "leaflet.css").read_text()}</style>
<div id="report-map" class="map"></div>{legend_html}
<script>{(_VENDOR / "leaflet.js").read_text()}</script>
<script>(function () {{
  var cfg = {payload};
  var map = L.map("report-map", {{preferCanvas: true, scrollWheelZoom: false, maxZoom: 18}});
  var tiles = {{maxNativeZoom: cfg.nativeZoom, maxZoom: 18, subdomains: ["server", "services"]}};
  L.tileLayer(cfg.tiles, Object.assign({{attribution: cfg.attribution}}, tiles)).addTo(map);
  map.createPane("labels");
  map.getPane("labels").style.zIndex = 450;            // above the points (overlay pane is 400)
  map.getPane("labels").style.pointerEvents = "none";  // hovering still reaches the points
  L.tileLayer(cfg.labels, Object.assign({{pane: "labels"}}, tiles)).addTo(map);
  var renderer = L.canvas({{padding: 0.5}}), bounds = [];
  cfg.points.forEach(function (p) {{
    var m = L.circleMarker([p[0], p[1]], {{renderer: renderer, radius: 3, stroke: false,
                                           fillColor: cfg.palette[p[2]], fillOpacity: 0.85}});
    if (cfg.label && p[3] !== null) {{ m.bindTooltip(cfg.label + ": " + p[3].toLocaleString()); }}
    m.addTo(map); bounds.push([p[0], p[1]]);
  }});
  if (bounds.length) {{ map.fitBounds(bounds, {{padding: [12, 12]}}); }}
}})();</script>"""


def _map_legend(focus, legend, missing):
    if not legend:
        return ""
    def item(color, label):
        return (f"<span class='key'><svg width='12' height='12' aria-hidden='true'><circle cx='6' cy='6' r='6' "
                f"fill='{color}'/></svg>{_e(label)}</span>")
    items = [item(c, f"{format_number(lo)} – {format_number(hi)}") for c, lo, hi in legend]
    if missing:
        items.append(item(charts.NO_VALUE, text("report.map_no_value", count=integer(missing))))
    return (f"<p class='legend'><b>{_e(focus)}</b>: {_e(text('report.map_legend'))}"
            f"<br>{''.join(items)}</p>")


def _json_for_script(obj) -> str:
    """JSON safe to put inside <script>: no '</script>' can close the tag early."""
    return json.dumps(obj).replace("</", "<\\/").replace("<!--", "<\\!--")


def _correlation_section(df, types, options):
    numeric = [c for c in df.columns if types[c] is ColumnType.NUMERIC and df[c].notna().any()
               and c not in (options.coordinates or ())]
    if len(numeric) < 2:
        return ""
    if len(numeric) > charts.MAX_HEATMAP_COLUMNS and options.focus in numeric:
        ranked = charts.spearman_with(df[numeric], options.focus).abs().sort_values(ascending=False)
        numeric = [options.focus, *ranked.index[: charts.MAX_HEATMAP_COLUMNS - 1]]
    return _card(_e(text("report.correlation")), f"<div class='scroll'>{_vl(vl_charts.correlation(df[numeric]))}</div>")


def _column_charts_section(df, types, focus=None):
    chartable = _chart_worthy_columns(df, types, focus)
    shown = chartable[:MAX_COLUMN_CHARTS]
    if not shown:
        return ""
    images = []
    for c in shown:
        if types[c] is ColumnType.NUMERIC:
            images.append(_vl(vl_charts.numeric_distribution(df[c])))
        elif types[c] is ColumnType.CATEGORICAL:
            images.append(_vl(vl_charts.top_categories(df[c])))
        else:
            images.append(_vl(vl_charts.counts_over_time(df[c])))
    what = text("report.related_first", name=focus) if focus else text("report.file_order")
    counted = text("report.charts_note", shown=integer(len(shown)), total=integer(len(chartable)), order=what)
    note = f"<p class='note'>{_e(counted)}</p>" if len(chartable) > len(shown) else ""
    return _card(_e(text("report.one_by_one")), note + "".join(f"<div class='scroll'>{i}</div>" for i in images))


def _chart_worthy_columns(df, types, focus):
    """Columns whose single chart says something, most relevant first.

    With a focus column: the focus itself, then numeric columns by strength of
    their relation to it, then categorical and date columns. Skipped: columns
    with one value, categoricals with too many labels, dates with few distinct days.
    """
    numeric, other = [], []
    for c in df.columns:
        distinct = df[c].nunique()
        if distinct <= 1 or c == focus:
            continue
        if types[c] is ColumnType.NUMERIC:
            numeric.append(c)
        elif types[c] is ColumnType.CATEGORICAL and distinct <= MAX_CATEGORIES_FOR_CHART:
            other.append(c)
        elif types[c] is ColumnType.DATETIME and distinct >= MIN_DATES_FOR_CHART:
            other.append(c)
    if focus and focus in df.columns and numeric:
        strength = charts.spearman_with(df[[focus, *numeric]], focus).abs()
        numeric = sorted(numeric, key=lambda c: -strength.get(c, 0))
    first = [focus] if focus in df.columns and df[focus].nunique() > 1 else []
    numeric = _drop_near_duplicates(df, numeric, already=first)
    # alternate numeric and other columns so neither kind fills all the slots
    mixed = [c for pair in zip(numeric, other) for c in pair]
    longer = numeric[len(other):] if len(numeric) > len(other) else other[len(numeric):]
    return first + mixed + longer


# ------------------------------------------------------------------ charts

def _drop_near_duplicates(df, columns, already=()):
    """Keep a column only if it isn't a near copy (|Spearman| > NEAR_DUPLICATE_RHO) of one kept before.

    Real exports repeat themselves (price and price_quote_price_per_night,
    minimum_nights and minimum_minimum_nights): one chart per idea is enough.
    """
    if not columns:
        return []
    ranks = df[[*already, *columns]].astype(float).rank()
    corr = ranks.corr().abs()
    kept = []
    for c in columns:
        if all(not (corr.at[c, k] > NEAR_DUPLICATE_RHO) for k in [*already, *kept]):
            kept.append(c)
    return kept


# ----------------------------------------------------------------- helpers

def _chart_scripts() -> str:
    """The Vega libraries (embedded once) and the code that draws every chart placeholder."""
    libraries = "".join(f"<script>{(_VEGA / name).read_text()}</script>"
                        for name in ("vega.min.js", "vega-interpreter.js", "vega-lite.min.js", "vega-embed.min.js"))
    failed = _json_for_script(text("report.chart_failed"))
    options = {"actions": False, "renderer": "svg"}
    locale = vega_locale()  # numbers and dates on axes and tooltips in the report's language
    if locale:
        options.update(formatLocale=locale["format"], timeFormatLocale=locale["time"])
    draw = """<script>
document.querySelectorAll("div.vl").forEach(function (el) {
  var spec = JSON.parse(el.getAttribute("data-spec"));
  var options = Object.assign({ast: true, expr: vegaInterpreter.expressionInterpreter}, %s);
  vegaEmbed(el, spec, options).catch(function (err) {
    el.textContent = %s + err.message;
  });
});
</script>""" % (_json_for_script(options), failed)
    return libraries + draw


def _vl(chart) -> str:
    """A placeholder for one interactive chart; the spec is drawn by vega-embed at the end."""
    spec = chart.to_dict(validate=False)  # our own specs, validated by the tests; validation was slow
    spec.pop("usermeta", None)  # app-only sizing hint
    return (f"<div class='vl' data-spec='{_e(json.dumps(spec))}'></div>")


def _table(df: pd.DataFrame, index: bool = False) -> str:
    # to_html escapes cell contents and headers by default; keep it explicit.
    # English keeps pandas' own number format; other languages get their separators (1.234,56).
    float_format = None if language() == "en" else (lambda v: _localize(f"{v:,.2f}"))
    return df.to_html(index=index, escape=True, border=0, classes="table", na_rep="", float_format=float_format)


def _fold(content: str, rows: int) -> str:
    """Long tables start folded so the report stays readable; one click opens them."""
    if rows <= FOLD_TABLES_OVER or not content:
        return content
    # Both folded tables have one row per column of the data, hence "columns".
    return f"<details><summary>{_e(text('columns.show_all', count=integer(rows)))}</summary>{content}</details>"


def _card(title: str, content: str, hint: str | None = None) -> str:
    """One section of the report, as a card like the analyzer's. title must already be escaped."""
    hint_html = f"<p class='hint'>{hint}</p>" if hint else ""
    return f"<section class='card'><h2>{title}</h2>{hint_html}{content}</section>"


_MARK = ("<svg width='22' height='22' viewBox='0 0 26 26' aria-hidden='true'><rect x='1' y='1' width='24' "
         "height='24' rx='4' fill='none' stroke='#14201A' stroke-width='2'/><path d='M1 9h24M9 1v24' "
         "stroke='#14201A' stroke-width='2'/><rect x='10' y='10' width='14' height='14' fill='#0B6B52'/></svg>")
_FONT = Path(__file__).resolve().parents[1] / "website" / "static" / "fonts" / "schibsted-grotesk-latin-wght-normal.woff2"


def _font_face() -> str:
    """The site's font, inside the file: the report opens offline and looks like the analyzer."""
    if not _FONT.exists():
        return ""
    data = base64.b64encode(_FONT.read_bytes()).decode("ascii")
    return ("@font-face{font-family:'Schibsted Grotesk';font-weight:400 900;font-display:swap;"
            f"src:url(data:font/woff2;base64,{data}) format('woff2')}}")


def _e(text) -> str:
    return html.escape(str(text))


# Only in reports opened from a share link (see add_share_header).
_SHARE_HEAD = '<meta name="robots" content="noindex"><meta name="referrer" content="no-referrer">'


def add_share_header(report_html: str, expires_at: datetime, app_url: str) -> str:
    """The report as served from a share link: a banner on top (who made it, when the link
    expires, a way to the app) and tags that keep it out of search engines and keep the
    link's address from being sent to the map tile server."""
    expires = f"{expires_at.day} {date(expires_at, '%B %Y')}"
    app = _e(app_url)
    shared = _e(text("report.shared", app="\0", date=expires)).replace("\0", f"<a href='{app}'>CSV Analyzer</a>")
    banner = (f"<div class='shared'><span>{shared}</span>"
              f"<a class='cta' href='{app}'>{_e(text('report.own_csv'))}</a></div>")
    report_html = report_html.replace("<head>", "<head>" + _SHARE_HEAD, 1)
    return report_html.replace("<body>", "<body>" + banner, 1)


_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#F1F4F1;color:#14201A;font:16px/1.55 'Schibsted Grotesk',system-ui,-apple-system,'Segoe UI',sans-serif}
.bar{background:#fff;border-bottom:1px solid #C9D6CF}
.bar-row{max-width:1100px;margin:0 auto;padding:12px 24px;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center}
.brand{display:inline-flex;align-items:center;gap:8px;font-weight:600;font-size:17px}
.sep{color:#55645C}.file{font-weight:600;overflow-wrap:anywhere}.meta{font-size:14px;color:#55645C}
main{max-width:1100px;margin:0 auto;padding:28px 24px 40px;display:flex;flex-direction:column;gap:20px}
h1{margin:0;font-size:34px;line-height:1.1;letter-spacing:-.02em;font-weight:600;overflow-wrap:anywhere}
.lead{margin:-8px 0 0;color:#3D4C44}
h2{margin:0 0 12px;font-size:19px;font-weight:600}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.metric{background:#fff;border:1px solid #C9D6CF;border-radius:10px;padding:14px 16px;display:flex;flex-direction:column}
.metric .value{font-size:26px;font-weight:600}.metric .label{font-size:14px;color:#55645C}
.checks{background:#FCEBD8;color:#4A2808;border-radius:10px;padding:18px 22px}
.checks h2{color:#5E330A;margin-bottom:4px}.checks-lead{margin:0 0 8px;font-weight:600}
.checks ul{margin:0;padding-left:20px;display:flex;flex-direction:column;gap:4px;font-size:15px}
.checks.ok{background:#E6F2EC;color:#14201A}.checks.ok h2{color:#084D3B}.checks.ok p{margin:0}
.card{background:#fff;border:1px solid #C9D6CF;border-radius:10px;padding:22px}
.hint,.note{margin:-6px 0 12px;font-size:14px;color:#55645C}
.table-note{margin:12px 0 0;font-size:14px;color:#55645C}
.scroll{overflow-x:auto}
table.table{border-collapse:collapse;width:100%;font-size:14px}
table.table th,table.table td{border-top:1px solid #E6ECE8;padding:7px 10px;text-align:left;white-space:nowrap}
table.table thead th{border-top:0;color:#55645C;font-weight:600}
.vl{width:100%;margin:8px 0 20px}.vl:last-child{margin-bottom:0}
details summary{cursor:pointer;color:#0B6B52;font-weight:600;padding:6px 0}
.map{height:500px;border-radius:8px;background:#EEF1EF}
.legend{font-size:14px;color:#3D4C44;margin:12px 0 0}.legend b{color:#14201A}
.key{display:inline-flex;align-items:center;gap:6px;margin:6px 16px 0 0}
footer{color:#55645C;font-size:13px;border-top:1px solid #C9D6CF;padding-top:14px}
#vg-tooltip-element{font-family:'Schibsted Grotesk',system-ui,sans-serif}
.shared{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap;
  padding:12px 24px;background:#E6F2EC;color:#14201A;font-size:14px;border-bottom:1px solid #C9D6CF}
.shared a{color:#084D3B}.shared .cta{background:#0B6B52;color:#fff;text-decoration:none;padding:8px 14px;border-radius:6px;white-space:nowrap;font-weight:600}
@media (max-width:640px){main{padding:20px 14px}.card{padding:16px}.map{height:340px}h1{font-size:28px}}
"""
