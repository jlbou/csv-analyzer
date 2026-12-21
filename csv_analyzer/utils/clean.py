"""The data as a clean CSV: what the analysis found, fixed, and nothing else changed.

Every correction can be switched off, and none of them loses a value the file had:

- types: numbers written plainly (1234.5, no thousands separator, no currency), dates as
  ISO 8601 (2026-12-21, with the time only when there is one), yes/no columns as true/false.
  A value that couldn't be converted to its column's type is kept as written, so that
  nothing disappears: the analysis counts them ("could not be read as a number").
- blanks: spaces around values removed; a cell holding only a dash or a question mark
  (the usual ways of saying "no value") left empty. Values pandas already reads as missing
  (NA, N/A, null, NaN...) are empty either way.
- duplicates: rows identical to an earlier one removed, the first kept.
- empty_columns: columns without a single value removed.

The output is text, written as UTF-8 with a byte order mark (so Excel shows accents),
comma-separated, with a header row.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import pandas as pd

from csv_analyzer.utils.types import ColumnType

# Whole cells that only say "no value". Kept short on purpose: "n/a" and the like are
# already missing when the file is read, and anything longer could be a real value.
NO_VALUE = {"-", "--", "–", "—", "?", "n.a.", "n/d", "s/d"}
BOOLEAN_TRUE = {"true", "yes", "sí", "si", "y", "t"}
BOOLEAN_FALSE = {"false", "no", "n", "f"}


@dataclass(frozen=True)
class CleanOptions:
    types: bool = True
    blanks: bool = True
    duplicates: bool = True
    empty_columns: bool = True


@dataclass
class CleanSummary:
    """What changed, to tell the person (the command line prints it)."""
    reformatted: int = 0            # values written differently (numbers, dates, true/false)
    trimmed: int = 0                # values with spaces removed around them
    emptied: int = 0                # "-", "?"... left empty
    kept_as_text: dict[str, int] = field(default_factory=dict)  # per column: values not of its type, kept
    duplicate_rows: int = 0
    empty_columns: list[str] = field(default_factory=list)


def clean_data(raw: pd.DataFrame, typed: pd.DataFrame, types: dict[str, ColumnType],
               options: CleanOptions = CleanOptions()) -> tuple[pd.DataFrame, CleanSummary]:
    """The cleaned table (all text, missing values as <NA>) and what changed.

    raw: the file as read (utils.loader); typed: the same after utils.types.apply_types with
    the analysis's types (the page's, if the person changed some).
    """
    summary = CleanSummary()
    out = pd.DataFrame(index=raw.index)
    for column in raw.columns:
        text = raw[column] if isinstance(raw[column].dtype, pd.StringDtype) else raw[column].astype("string")
        if options.blanks:
            stripped = text.str.strip()
            summary.trimmed += int((stripped != text).fillna(False).sum())
            no_value = stripped.str.lower().isin(NO_VALUE).fillna(False)
            summary.emptied += int(no_value.sum())
            text = stripped.mask(no_value | (stripped == ""))
        if options.types and column in typed.columns:
            text = _with_types(text, typed[column], ColumnType(types.get(column, ColumnType.CATEGORICAL)),
                               str(column), summary)
        out[column] = text

    if options.empty_columns:
        empty = [c for c in out.columns if out[c].isna().all() or (out[c].fillna("").str.strip() == "").all()]
        summary.empty_columns = [str(c) for c in empty]
        out = out.drop(columns=empty)
    if options.duplicates and len(out.columns):
        repeated = out.duplicated()
        summary.duplicate_rows = int(repeated.sum())
        out = out[~repeated]
    return out.reset_index(drop=True), summary


def _with_types(text: pd.Series, typed: pd.Series, column_type: ColumnType, name: str,
                summary: CleanSummary) -> pd.Series:
    """Converted values written in one plain format; the others kept as they were."""
    if column_type is ColumnType.NUMERIC:
        written = typed.map(_number, na_action="ignore").astype("string")
    elif column_type is ColumnType.DATETIME:
        written = _dates(typed)
    elif column_type is ColumnType.CATEGORICAL and _is_boolean(text):
        lower = text.str.lower()
        written = lower.map(lambda v: "true" if v in BOOLEAN_TRUE else "false", na_action="ignore").astype("string")
    else:
        return text
    present = text.notna() & (text.str.strip() != "")
    converted = written.notna()
    unconverted = int((present & ~converted).sum())
    if unconverted:
        summary.kept_as_text[name] = unconverted
    result = written.where(converted, text)
    summary.reformatted += int((converted & (written != text.str.strip())).fillna(False).sum())
    return result


def _number(value) -> str:
    """1234.0 -> "1234", 0.1 + 0.2 -> "0.3": as it would be typed, no scientific notation
    for ordinary amounts."""
    value = float(value)
    if value.is_integer() and abs(value) < 1e16:
        return str(int(value))
    text = f"{value:.15g}"
    if "e" in text:
        text = f"{value:.15f}".rstrip("0").rstrip(".")
    return text


def _dates(typed: pd.Series) -> pd.Series:
    """ISO 8601: the date alone when no value has a time of day."""
    values = typed
    if getattr(values.dt, "tz", None) is not None:
        values = values.dt.tz_localize(None)
    present = values.dropna()
    with_time = bool(len(present)) and bool((present != present.dt.normalize()).any())
    fmt = "%Y-%m-%d %H:%M:%S" if with_time else "%Y-%m-%d"
    return values.dt.strftime(fmt).astype("string")


def _is_boolean(text: pd.Series) -> bool:
    values = set(text.dropna().str.lower().unique())
    return bool(values) and values <= BOOLEAN_TRUE | BOOLEAN_FALSE and bool(values & BOOLEAN_TRUE) \
        and bool(values & BOOLEAN_FALSE)


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    """UTF-8 with a byte order mark (Excel reads accents right), commas, a header row."""
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, lineterminator="\n")
    return buffer.getvalue().encode("utf-8-sig")
