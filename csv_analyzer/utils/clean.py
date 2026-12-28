"""The data as a clean CSV: what the analysis found, fixed, and nothing else changed.

Every correction can be switched off, and none of them loses a value the file had:

- types: numbers written plainly (1234.50, no thousands separator, no currency) with the
  decimals they had ("11,10" is 11.10, not 11.1), dates as
  ISO 8601 (2026-12-21, with the time only when there is one), yes/no columns as true/false.
  A value that couldn't be converted to its column's type is kept as written, so that
  nothing disappears: the analysis counts them ("could not be read as a number").
- blanks: spaces around values removed; a cell holding only a dash or a question mark
  (the usual ways of saying "no value") left empty. Values pandas already reads as missing
  (NA, N/A, null, NaN...) are empty either way.
- duplicates: rows identical to an earlier one removed, the first kept.
- empty_columns: columns without a single value removed.

Two more are off unless asked for, because only the person knows if they are right:

- total_row: the row that adds up the others ("TOTAL") removed.
- spelling: a value written in several ways ("Barcelona", "barcelona") written always as the
  most frequent one.

The output is text, written as UTF-8 with a byte order mark (so Excel shows accents),
comma-separated, with a header row.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import pandas as pd

from csv_analyzer.utils.quality import find_total_row, spelling_groups
from csv_analyzer.utils.types import NO_VALUE, ColumnType, plain_number_text

BOOLEAN_TRUE = {"true", "yes", "sí", "si", "y", "t"}
BOOLEAN_FALSE = {"false", "no", "n", "f"}


@dataclass(frozen=True)
class CleanOptions:
    types: bool = True
    blanks: bool = True
    duplicates: bool = True
    empty_columns: bool = True
    total_row: bool = False
    spelling: bool = False


@dataclass
class CleanSummary:
    """What changed, to tell the person (the command line prints it)."""
    reformatted: int = 0            # values written differently (numbers, dates, true/false)
    trimmed: int = 0                # values with spaces removed around them
    emptied: int = 0                # "-", "?"... left empty
    kept_as_text: dict[str, int] = field(default_factory=dict)  # per column: values not of its type, kept
    duplicate_rows: int = 0
    empty_columns: list[str] = field(default_factory=list)
    total_rows: int = 0
    respelled: int = 0              # values changed to the most frequent spelling


def clean_data(raw: pd.DataFrame, typed: pd.DataFrame, types: dict[str, ColumnType],
               options: CleanOptions = CleanOptions()) -> tuple[pd.DataFrame, CleanSummary]:
    """The cleaned table (all text, missing values as <NA>) and what changed.

    raw: the file as read (utils.loader); typed: the same after utils.types.apply_types with
    the analysis's types (the page's, if the person changed some).
    """
    summary = CleanSummary()
    if options.total_row and (total := find_total_row(typed, types)):
        others = [i for i in range(len(raw)) if i != total[1]]
        raw, typed = (table.iloc[others].reset_index(drop=True) for table in (raw, typed))
        summary.total_rows = 1
    out = pd.DataFrame(index=raw.index)
    same_number = {}  # numeric columns with 11.10 and 11.1 alike, to compare rows
    for column in raw.columns:
        text = raw[column] if isinstance(raw[column].dtype, pd.StringDtype) else raw[column].astype("string")
        if options.blanks:
            stripped = text.str.strip()
            summary.trimmed += int((text.notna() & (stripped != text)).fillna(False).sum())
            no_value = stripped.str.lower().isin(NO_VALUE).fillna(False)
            summary.emptied += int(no_value.sum())
            text = stripped.mask(no_value | (stripped == ""))
        if options.spelling and column in typed.columns and types.get(column) == ColumnType.CATEGORICAL:
            text = _one_spelling(text, typed[column], summary)
        if options.types and column in typed.columns:
            text = _with_types(text, typed[column], ColumnType(types.get(column, ColumnType.CATEGORICAL)),
                               str(column), summary)
            if options.duplicates and types.get(column) == ColumnType.NUMERIC:
                same_number[column] = _without_trailing_zeros(text, typed[column])
        out[column] = text

    if options.empty_columns:
        empty = [c for c in out.columns if out[c].isna().all() or (out[c].fillna("").str.strip() == "").all()]
        summary.empty_columns = [str(c) for c in empty]
        out = out.drop(columns=empty)
    if options.duplicates and len(out.columns):
        repeated = out.assign(**{c: v for c, v in same_number.items() if c in out.columns}).duplicated()
        summary.duplicate_rows = int(repeated.sum())
        out = out[~repeated]
    return out.reset_index(drop=True), summary


def _one_spelling(text: pd.Series, typed: pd.Series, summary: CleanSummary) -> pd.Series:
    usual = {other: names[0] for names in spelling_groups(typed) for other in names[1:]}
    if not usual:
        return text
    changed = text.str.strip().map(usual).astype("string")  # <NA> where nothing changes
    summary.respelled += int(changed.notna().sum())
    return changed.fillna(text)


def _with_types(text: pd.Series, typed: pd.Series, column_type: ColumnType, name: str,
                summary: CleanSummary) -> pd.Series:
    """Converted values written in one plain format; the others kept as they were."""
    if column_type is ColumnType.NUMERIC:
        written = _numbers(text, typed)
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


def _numbers(text: pd.Series, typed: pd.Series) -> pd.Series:
    written = [None if pd.isna(value) else _as_written(original, value)
               for original, value in zip(plain_number_text(text), typed)]
    return pd.Series(written, index=typed.index, dtype="string")


def _as_written(original, value) -> str:
    """The number with the digits it had in the file: "1.234,50" -> "1234.50", "980,00" -> "980.00".

    value (how the column was read) says whether the last mark is a decimal one or a
    thousands one. Anything unusual (1e-7, more digits than a number holds) is written by _number.
    """
    if not isinstance(original, str):
        return _number(value)
    unsigned = original.lstrip("+-")
    whole, mark, decimals = unsigned.replace(",", ".").rpartition(".")
    whole, digits = whole.replace(".", ""), unsigned.replace(",", "").replace(".", "")
    if not (digits.isascii() and digits.isdigit()):
        return _number(value)
    sign = "-" if value < 0 else ""
    if mark and decimals and len(digits.lstrip("0")) <= 15:
        number = f"{sign}{whole.lstrip('0') or '0'}.{decimals}"
        if float(number) == value:
            return number
    number = sign + (digits.lstrip("0") or "0")
    return number if float(number) == value else _number(value)


def _without_trailing_zeros(text: pd.Series, typed: pd.Series) -> pd.Series:
    short = text.str.replace(r"(\.\d*?)0+$", r"\1", regex=True).str.replace(r"\.$", "", regex=True)
    return short.where(typed.notna().to_numpy(), text)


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
