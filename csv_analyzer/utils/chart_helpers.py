"""Palette, number formatting and small calculations shared by the charts.

Used by utils/vl_charts.py (the interactive Vega-Lite charts shown in the app
and embedded in the HTML report) and by the map in the app and the report.
Colours are validated with the dataviz skill's scripts/validate_palette.js:
the sequential ramp is one hue, light to dark, and its lightest step still
clears 2:1 against the white surface.
"""
import contextlib
from contextvars import ContextVar
from dataclasses import dataclass

import pandas as pd

from csv_analyzer.i18n import compact, text  # noqa: F401  (compact: charts import it from here)

TOP_N = 15                 # more bars than this are unreadable
MAX_HEATMAP_COLUMNS = 15
TAIL_FACTOR = 2.0          # max above this × p99: draw the histogram up to p99 only

# "mean" first: it is the default, and unlike "sum" it makes sense for any measure
# (summing temperatures or ages means nothing).
AGGREGATIONS = {"mean": "mean", "sum": "sum", "median": "median", "count": "count"}

# ------------------------------------------------------------------ palette

SURFACE = "#ffffff"
INK = "#191919"            # titles, values
INK_SECONDARY = "#666666"  # subtitles, axis ticks and labels
GRID = "#e7e7e7"           # hairline gridlines
BASELINE = "#c2c2c2"       # axis line, zero line
SERIES = "#257de0"         # the one series colour (categorical slot 1)
POSITIVE = "#ec4647"       # diverging poles: warm = goes up together...
NEGATIVE = "#257de0"       # ...cool = opposite
NEUTRAL = "#efefef"        # diverging midpoint: reads as "nothing"
# Sequential / ordinal ramp, low -> high (blue 250..650). Validated with --ordinal.
SEQUENTIAL = ["#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96"]
NO_VALUE = "#bdbdbd"


# ------------------------------------------------------------ chart palettes
# The visitor picks the colours of the charts, the map and the report. Each palette has two
# hues: its own (bars, lines, and a 5-step ramp light -> dark for the map and bins) and a
# contrasting one, which with the first makes the diverging pair of the correlation charts
# (positive / negative around a grey midpoint). Ramps share the blue one's OKLCH lightness
# and chroma; every ramp (--ordinal) and every diverging pair was checked with the dataviz
# skill's validate_palette.js: monotone light -> dark, visible steps, the light end clears
# 2:1 on white, and the two poles stay apart under colour-vision deficiency (CVD dE >= 8).
# Magnitude stays one hue on purpose: a ramp that changes hue reads as categories.

@dataclass(frozen=True)
class Palette:
    key: str
    name: str            # for screen readers; the picker shows colours only
    series: str
    sequential: tuple[str, ...]
    tint: str            # light fill behind the series colour (the box of a box plot)
    negative: str        # diverging pole: one rises as the other falls
    positive: str        # diverging pole: rise together
    positive_light: str  # the picker's swatch: tones of the second hue
    positive_dark: str


PALETTES = {p.key: p for p in (
    # The default, in the site's own green: bars and lines are #0B6B52 exactly. Its ramp is at
    # that hue (169°) on the shared lightness steps; the diverging pole is the ramp's fourth
    # step, since #0B6B52 itself is below the validator's chroma floor (C 0.091 < 0.10) and
    # could read as the grey midpoint. All checked with validate_palette.js, like the others.
    Palette("green", "Green and pink", series="#0B6B52", sequential=("#68c6a5", "#02b38a", "#079472", "#04785c", "#005b45"), tint="#ceebdf",
            negative="#04785c", positive="#de479b", positive_light="#de94b7", positive_dark="#8a2b60"),
    Palette("blue", "Blue and red", series="#257de0", sequential=("#84b9f3", "#519ced", "#257de0", "#1b64be", "#0f4a96"), tint="#d4e5fa",
            negative="#257de0", positive="#ec4647", positive_light="#e7958e", positive_dark="#932b2a"),
    Palette("teal", "Teal and orange", series="#009090", sequential=("#53c2c2", "#04aeaf", "#009090", "#077575", "#065959"), tint="#caebea",
            negative="#009090", positive="#d76503", positive_light="#e19b74", positive_dark="#873d02"),
    Palette("violet", "Violet and gold", series="#7f66db", sequential=("#ada4ea", "#9887e9", "#7f66db", "#6850b9", "#4f3a91"), tint="#e2e0f9",
            negative="#7f66db", positive="#be7902", positive_light="#d7a365", positive_dark="#774a03"),
    Palette("amber", "Amber and blue", series="#c45c04", sequential=("#e29c74", "#dd7b3f", "#c45c04", "#a04a03", "#7a3702"), tint="#f7ddcf",
            negative="#c45c04", positive="#5e7dff", positive_light="#95abee", positive_dark="#384ca2"),
)}
DEFAULT_PALETTE = "green"
_active = ContextVar("palette", default=PALETTES[DEFAULT_PALETTE])


def palette() -> Palette:
    """The palette charts are drawn with right now (green unless using_palette says otherwise)."""
    return _active.get()


@contextlib.contextmanager
def using_palette(key: str | None):
    """Draw the charts made (and turned into specs) inside this block with another palette.

    Altair applies the theme when a chart is turned into a spec (to_dict): do that inside too.
    An unknown key means the default palette.
    """
    token = _active.set(PALETTES.get(key or DEFAULT_PALETTE, PALETTES[DEFAULT_PALETTE]))
    try:
        yield
    finally:
        _active.reset(token)


def freq_name(freq: str) -> str:
    """'D' -> 'day', 'M' -> 'month', 'Y' -> 'year', in the current language."""
    return text(f"freq.{freq}")


# ---------------------------------------------------------------- helpers

def spearman_with(numeric: pd.DataFrame, target: str) -> pd.Series:
    """Spearman correlation of every column with `target`, without scipy.

    Spearman is Pearson computed on ranks, so rank first and correlate after.
    """
    ranks = numeric.astype(float).rank()
    return ranks.drop(columns=[target]).corrwith(ranks[target]).dropna()


def color_bins(values: pd.Series, colors: list[str], missing_color: str):
    """Split values into len(colors) equal-sized groups (quantiles), low to high.

    Returns the colour of every row (missing_color where the value is missing)
    and the legend: one (colour, lowest value, highest value) per group.
    Ranking first keeps the groups equal-sized even with many repeated values
    (prices like 100 or 150); neighbouring groups may then share an edge value.
    """
    valid = values.dropna().astype(float)
    row_colors = pd.Series(missing_color, index=values.index, dtype="object")
    if valid.empty:
        return row_colors, []
    groups = pd.qcut(valid.rank(method="first"), q=min(len(colors), len(valid)), labels=False)
    row_colors[valid.index] = groups.map(dict(enumerate(colors)))
    legend = [(colors[g], float(valid[groups == g].min()), float(valid[groups == g].max()))
              for g in sorted(groups.unique())]
    return row_colors, legend


def choose_frequency(dates: pd.Series) -> str:
    """Pick a period that gives a readable number of points."""
    dates = dates.dropna()
    if dates.empty:
        return "M"
    span_days = (dates.max() - dates.min()).days
    if span_days <= 90:
        return "D"
    if span_days <= 5 * 365:
        return "M"
    return "Y"


PARTIAL_TOLERANCE = 0.1  # share of a period that may be missing before it counts as incomplete


def partial_periods(dates: pd.Series, freq: str) -> tuple[bool, bool]:
    """Whether the first and the last period of a time chart hold only part of their time.

    Data that ends on 14 June makes June's total look like a fall. A period is partial when
    another value, one usual gap away, would still have fallen inside it: so dates that are
    the periods themselves (every 1st of the month) or weekly rows ending in the last week
    count as complete. Days aren't judged, and a chart of fewer than three points neither.
    """
    if freq == "D":
        return False, False
    distinct = dates.dropna().drop_duplicates().sort_values()
    if getattr(distinct.dt, "tz", None) is not None:
        distinct = distinct.dt.tz_localize(None)
    periods = distinct.dt.to_period(freq)
    if periods.nunique() < 3:
        return False, False
    first_period, last_period = periods.iloc[0], periods.iloc[-1]
    # Missing less than a tenth of a period (data from 10:18 on 1 January, to 29 June) is
    # too little to change the picture, and flagging it would cry wolf on most charts.
    length = last_period.end_time - last_period.start_time
    gap = max(distinct.diff().median(), PARTIAL_TOLERANCE * length)  # usual gap between dated values
    first, last = distinct.iloc[0], distinct.iloc[-1]
    return (bool(first - gap >= first_period.start_time),
            bool(last + gap <= last_period.end_time))
