"""Turn an analysis into what the page shows: plain values, already formatted.

Templates only lay these out; the numbers and sentences are decided here, where tests
can check them without parsing HTML.
"""
from dataclasses import dataclass

import pandas as pd

from csv_analyzer.i18n import integer, percent, using_language
from csv_analyzer.utils.analysis import get_summary, guess_focus
from csv_analyzer.utils.excel_out import MAX_SERVER_CELLS, fits
from csv_analyzer.utils.loader import ENCODING_CHOICES, ReadOptions
from csv_analyzer.utils.quality import (
    MAX_VARIANT_GROUPS, find_total_row, format_number, issue_sentences, quality_report, quoted, spelling_groups,
)
from csv_analyzer.utils.types import ColumnType
from csv_analyzer.utils.chart_helpers import palette, DEFAULT_PALETTE, NEUTRAL, PALETTES, using_palette
from csv_analyzer.web import charts
from csv_analyzer.web.facts import facts_for
from csv_analyzer.web.store import STEPS, Analysis, Progress, TypeChange

STAT_ROWS = ["mean", "std", "min", "25%", "50%", "75%", "max"]
COLUMNS_SHOWN = 12   # the rest of the column list folds away under "Show all"
ISSUES_SHOWN = 3     # the same for the things to check
SEARCH_FROM = 20     # with more columns than this, the list gets a search box


@dataclass
class Issue:
    column: str | None  # None for issues of the whole table (duplicated rows)
    text: str


def separator_label(separator: str, t) -> str:
    return t("analysis.tab") if separator == "\t" else f"“{separator}”"


SEPARATOR_FIELD = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}
ENCODING_NAMES = {"utf-8-sig": "UTF-8", "cp1252": "Windows-1252", "latin-1": "Latin-1 (ISO-8859-1)", "utf-16": "UTF-16"}


def read_options_from(form) -> ReadOptions | None:
    """The "Read the file again" form as ReadOptions; an empty field means "guess". None if a
    value isn't one the form offers (the page only sends those)."""
    def field(name):
        return str(form.get(name, "")).strip()[:20] or None
    separator, header = field("separator"), field("header_row")
    try:
        return ReadOptions(separator=SEPARATOR_FIELD[separator] if separator else None,
                           encoding=field("encoding"),
                           header_row=int(header) if header else None,
                           decimal=field("decimal"))
    except (KeyError, ValueError):
        return None


def read_form(analysis: Analysis, t) -> dict | None:
    """The "Doesn't look right?" form, with what was used this time already chosen. None when
    the file wasn't kept (it can't be read again)."""
    if not analysis.can_reread:
        return None
    key_of = {value: key for key, value in SEPARATOR_FIELD.items()}
    return {
        "spreadsheet": bool(analysis.sheet),
        "separators": [(key, t(f"read.sep.{key}"), SEPARATOR_FIELD[key] == analysis.separator)
                       for key in SEPARATOR_FIELD] if analysis.separator in key_of else [],
        "encodings": [(e, ENCODING_NAMES[e], e == analysis.encoding) for e in ENCODING_CHOICES],
        "header_row": analysis.header_row or 1,
        "decimals": [("", t("read.decimal.auto"), not analysis.options.get("decimal")),
                     (",", t("read.decimal.comma"), analysis.options.get("decimal") == ","),
                     (".", t("read.decimal.point"), analysis.options.get("decimal") == ".")],
        "open": bool(analysis.ambiguous),  # the checks just asked about the commas or dots: show where to answer
    }


def type_options(t) -> list[tuple[str, str]]:
    return [(ct.value, t(f"type.{ct.value}")) for ct in ColumnType]


def change_message(change: TypeChange, analysis: Analysis, t) -> dict:
    """What to tell the visitor after a type change: done, done with losses, or refused."""
    before, after = t(f"type.{change.before.value}"), t(f"type.{change.after.value}")
    examples = ", ".join(f"“{e}”" for e in change.examples)
    if not change.applied:
        return {"kind": "refused", "column": change.column,
                "text": t("change.refused", name=change.column, type=after, examples=examples, before=before)}
    if change.failed:
        share = change.failed / change.filled if change.filled else 0
        return {"kind": "lossy", "column": change.column,
                "index": list(analysis.df.columns).index(change.column), "undo_type": change.before.value,
                "text": t("change.lossy", name=change.column, type=after, failed=integer(change.failed),
                          filled=integer(change.filled), share=percent(share), examples=examples),
                "undo": t("change.undo", type=before)}
    return {"kind": "ok", "column": change.column, "text": t("columns.changed", name=change.column, type=after)}


def page_context(analysis: Analysis, t, changed: dict | None = None, view: charts.View | None = None) -> dict:
    view = view or charts.View()
    # every chart and sentence below in the visitor's colours and language
    with using_palette(view.palette), using_language(getattr(t, "lang", None)):
        return _page_context(analysis, t, changed, view)


def palette_choices(view: charts.View) -> list[dict]:
    chosen = view.palette if view.palette in PALETTES else DEFAULT_PALETTE
    # The swatch reads like the palette: its hue dark -> light, the grey middle, the second hue light -> dark.
    return [{"key": p.key, "name": p.name, "checked": p.key == chosen,
             "strip": [p.sequential[-1], p.sequential[2], p.sequential[0], NEUTRAL,
                       p.positive_light, p.positive, p.positive_dark]} for p in PALETTES.values()]


def _page_context(analysis: Analysis, t, changed: dict | None, view: charts.View) -> dict:
    df = analysis.df
    facts = facts_for(analysis)
    summary, quality = facts.summary, facts.quality
    duplicates = summary["Number of duplicated"]

    issues = [Issue(column, text) for column, text in issue_sentences(quality, duplicates)]

    # A column just changed is explained by the change message, not repeated here.
    just_changed = changed["column"] if changed else None
    failed = [
        t("failed.one" if count == 1 else "failed.many", count=integer(count), column=column,
          type=t(f"type.{analysis.types[column].value}"))
        for column, count in analysis.failed.items() if count and column != just_changed
    ]

    columns = [{"index": i, "name": c, "type": analysis.types[c].value,
                "type_label": t(f"type.{analysis.types[c].value}"),
                "lossy": bool(analysis.failed.get(c))} for i, c in enumerate(df.columns)]
    chosen = charts.resolve(df, analysis.types, view)
    stats = _stats_table(summary["Statistics"])
    stats_rows = ({row["column"]: [(h, v) for h, v in zip(stats["headers"], row["values"])] for row in stats["rows"]}
                  if stats else {})
    return {
        "status": "done",
        "analysis": analysis,
        "view": view,
        "chosen": chosen,
        "palettes": palette_choices(view),
        "focus_options": chosen["focusable"],
        **_cards(analysis, facts, chosen, t, stats_rows),
        "type_options": type_options(t),
        "changed": changed,
        "id": analysis.id,
        "name": analysis.name,
        "rows": integer(df.shape[0]),
        "columns_count": df.shape[1],
        **_column_lists(columns),
        "issues_shown": issues[:ISSUES_SHOWN],
        "issues_more": issues[ISSUES_SHOWN:],
        "metrics": [(t("metrics.rows"), integer(df.shape[0])), (t("metrics.columns"), integer(df.shape[1])),
                    (t("metrics.duplicates"), integer(duplicates)), (t("metrics.to_review"), integer(len(quality)))],
        "issues": issues,
        "failed": failed,
        "stats": stats,
        "separator": separator_label(analysis.separator, t) if analysis.separator else None,
        "read_form": read_form(analysis, t),
        "clean_form": {"duplicates": duplicates, "empty_columns": int(quality["empty"].sum()) if len(quality) else 0,
                       "excel": fits(*df.shape, MAX_SERVER_CELLS),
                       **_judgement_calls(df, analysis.types, t)},
    }


def _judgement_calls(df, types, t) -> dict:
    """The corrections of the clean download that only the person can decide, in words."""
    total = find_total_row(df, types)
    groups = [names for c in df.columns if types.get(c) is ColumnType.CATEGORICAL for names in spelling_groups(df[c])]
    changes = [f"{quoted(other)} → {quoted(names[0])}" for names in groups for other in names[1:]]
    more = len(changes) - MAX_VARIANT_GROUPS
    return {"total_row": total and (t("clean.total_row", label=total[2]) if total[2] else t("clean.total_last")),
            "spelling": changes and t("clean.spelling", changes=", ".join(changes[:MAX_VARIANT_GROUPS]),
                                      more=t("issue.and_more", count=integer(more)) if more > 0 else "")}


def _card_keys(chosen: dict, t) -> dict:
    """What each card is drawn from, besides the data: when these match, the kept card is reused."""
    common = (palette().key, getattr(t, "lang", "en"))
    return {
        "focus_card": (chosen["focus"],),
        "column_card": (chosen["column"],),
        "compare_card": (chosen["value"], chosen["group"], chosen["agg"]),
        "correlation_card": (chosen["focus"], tuple(chosen["numeric"]), tuple(chosen["coordinates"] or ())),
        "map_card": (chosen["focus"], tuple(chosen["coordinates"] or ())),
    }, common


def _cards(analysis: Analysis, facts, chosen: dict, t, stats_rows: dict, only: tuple = ()) -> dict:
    df, types = analysis.df, analysis.types
    builders = {
        "focus_card": lambda: charts.focus_card(df, types, chosen, t, facts),
        "column_card": lambda: charts.column_card(df, types, chosen, t, stats_rows),
        "compare_card": lambda: charts.compare_card(df, types, chosen, t),
        "correlation_card": lambda: charts.correlation_card(df, types, chosen, t, facts),
        "map_card": lambda: charts.map_card(df, types, chosen, t),
    }
    keys, common = _card_keys(chosen, t)
    return {name: facts.card((name, *keys[name], *common), build)
            for name, build in builders.items() if not only or name in only}


def _stats_table(stats: pd.DataFrame | None) -> dict | None:
    """Columns as rows (easier to read with many columns), statistics across.

    The page shows one column at a time, chosen in a list; "selected" is the one it starts
    on: the column people most likely want to explain (price, total...), else the first.
    """
    if stats is None:
        return None
    rows = []
    for column in stats.columns:
        values = []
        for stat in STAT_ROWS:
            value = stats.at[stat, column] if stat in stats.index else None
            values.append("" if value is None or pd.isna(value) else format_number(float(value)))
        rows.append({"column": column, "values": values})
    columns = [str(c) for c in stats.columns]
    return {"headers": STAT_ROWS, "rows": rows, "selected": guess_focus(columns) or columns[0]}


def progress_context(progress: Progress, t) -> dict:
    """The page while the file is still being read: what is known so far, and the steps."""
    columns = None
    if progress.columns:
        columns = [{"index": i, "name": c,
                    "type": progress.types[c].value if progress.types else "pending",
                    "type_label": t(f"type.{progress.types[c].value}") if progress.types else "…"}
                   for i, c in enumerate(progress.columns)]
    reached = STEPS.index(progress.status) if progress.status in STEPS else 0
    steps = [{"label": t(f"progress.{step}"), "state": "done" if i < reached else "now" if i == reached else "later"}
             for i, step in enumerate(STEPS[1:-1], start=1)]
    return {
        "status": progress.status,
        "id": progress.id,
        "name": progress.name,
        "rows": integer(progress.rows) if progress.rows is not None else None,
        "columns_count": len(progress.columns) if progress.columns else None,
        "steps": steps,
        "error": progress.error,
        "previous": progress.previous,
        **_column_lists(columns or []),
    }


def _column_lists(columns: list[dict]) -> dict:
    return {"columns": columns, "columns_shown": columns[:COLUMNS_SHOWN], "columns_more": columns[COLUMNS_SHOWN:],
            "column_search": len(columns) > SEARCH_FROM}


def section_context(analysis: Analysis, t, view: charts.View, section: str) -> dict:
    """Only what one card needs, when the visitor changes a choice inside it."""
    with using_palette(view.palette), using_language(getattr(t, "lang", None)):
        return _section_context(analysis, t, view, section)


def _section_context(analysis: Analysis, t, view: charts.View, section: str) -> dict:
    df = analysis.df
    chosen = charts.resolve(df, analysis.types, view)
    context = {"status": "done", "analysis": analysis, "id": analysis.id, "view": view, "chosen": chosen}
    facts = facts_for(analysis)
    if section == "column":
        stats = _stats_table(facts.summary["Statistics"])
        stats_rows = ({row["column"]: [(h, v) for h, v in zip(stats["headers"], row["values"])]
                       for row in stats["rows"]} if stats else {})
        context.update(_cards(analysis, facts, chosen, t, stats_rows, only=("column_card",)))
    elif section == "compare":
        context.update(_cards(analysis, facts, chosen, t, {}, only=("compare_card",)))
    return context
