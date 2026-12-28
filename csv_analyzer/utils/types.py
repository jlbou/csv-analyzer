"""Decide what each column of a CSV is, and convert it accordingly.

The loader reads every column as text. This module then:
  1. infers a ColumnType per column (infer_column_types), and
  2. converts the raw text into real dtypes (apply_types).

Keeping both steps separate lets the user correct a wrong guess before the
conversion happens. No Streamlit here, so it can be reused behind another UI.
"""
import re
import unicodedata
from enum import Enum

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
from pandas.arrays import ArrowStringArray


class ColumnType(str, Enum):
    NUMERIC = "numeric"          # quantities you can sum or average
    CATEGORICAL = "categorical"  # a limited set of labels (region, category, postal code)
    DATETIME = "datetime"
    IDENTIFIER = "identifier"    # (almost) one distinct value per row: ids, emails, phones
    TEXT = "text"                # free text: comments, descriptions


# Share of non-empty values that must parse for a guess to be accepted.
NUMERIC_MIN_RATIO = 0.95
DATETIME_MIN_RATIO = 0.90
IDENTIFIER_MIN_UNIQUE_RATIO = 0.95
IDENTIFIER_MIN_ROWS = 20         # with fewer rows everything looks unique
# A repeated id (store_id, host_id) groups rows: with a few values that is a useful category,
# with more than this it only names things (thousands of hosts), so it is an identifier.
# Same limit as the report's category charts: above it, a "top 15" says nothing.
ID_MAX_GROUPS = 50
TEXT_MIN_MEAN_LENGTH = 40
# Guessing the format (number? date? which style?) is the slow part, and a
# random sample of this size gives the same answer as the whole column; the
# cheap checks (uniqueness, constant) still look at every value.
INFER_SAMPLE_SIZE = 5000
PROBE_SIZE = 200  # quick look before parsing the whole sample
DATE_PROBE_SIZE = 1000  # values used to pick which date formats to try on a whole column
PROBE_MIN_RATIO = 0.5  # far below the real thresholds: only rules out columns that clearly aren't

# Name tokens that mean "these digits are a code, not a quantity".
CODE_NAME_TOKENS = {"code", "codigo", "codi", "zip", "postal", "cp", "phone", "tel", "telf", "tlf", "telephone",
                    "telefono", "telefon", "telefonos", "movil", "fax", "ean"}
ID_NAME_TOKENS = {"id", "uuid", "key"}

# Tried in order; day-first formats go before month-first (European files).
DATE_FORMATS = (
    "ISO8601",
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
    "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S",
    "%d/%m/%y",
    "%m/%d/%Y",
)

LATITUDE_NAME_TOKENS = {"lat", "latitude"}
LONGITUDE_NAME_TOKENS = {"lon", "lng", "long", "longitude"}
URL_MIN_RATIO = 0.90

# Whole cells that only say "no value" (lower case). Kept short on purpose: "n/a" and the like
# are already missing when the file is read, and anything longer could be a real value.
NO_VALUE = {"-", "--", "–", "—", "?", "n.a.", "n/d", "s/d"}

_COMMA_DECIMAL = re.compile(r"^[+-]?\d{1,3}(\.\d{3})*(,\d+)?$|^[+-]?\d+(,\d+)?$")
_THOUSANDS_COMMA = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")  # 1,234.56 (English style)
_NOISE = r"[€$£¥\s\u00a0]"  # currency symbols and spaces, removed before parsing
# Every character Python's \s matches (str.isspace), written out for Arrow's regex
# engine (RE2), whose \s is ASCII-only: both patterns remove exactly the same.
_UNICODE_SPACES = (0x9, 0xA, 0xB, 0xC, 0xD, 0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x85, 0xA0, 0x1680,
                   *range(0x2000, 0x200B), 0x2028, 0x2029, 0x202F, 0x205F, 0x3000)
_NOISE_RE2 = "[€$£¥" + "".join(f"\\x{{{c:x}}}" for c in _UNICODE_SPACES) + "]"
# Written after or before the amount instead of a symbol: "49,90 EUR", "USD 20".
_CURRENCY_CODES = "EUR|USD|GBP|JPY|CHF|CAD|AUD|MXN|ARS|CLP|COP|PEN|BRL|EUROS?"
# One pattern per currency. "$" with a code beside it is that code's ("$100 MXN").
_CODE = "(?:^|[^A-Za-z])(?i:{})(?:[^A-Za-z]|$)"
_CURRENCIES = ["€|" + _CODE.format("EUR|EUROS?"), r"^[^A-Za-z]*\$[^A-Za-z]*$|" + _CODE.format("USD"),
               "£|" + _CODE.format("GBP"), "¥|" + _CODE.format("JPY"),
               *(_CODE.format(code) for code in ("CHF", "CAD", "AUD", "MXN", "ARS", "CLP", "COP", "PEN", "BRL"))]

_MONTH_NAMES = {name: month for month, names in enumerate((
    "ene enero jan january gen gener", "feb febrero february febrer", "mar marzo march març",
    "abr abril apr april", "may mayo maig", "jun junio june juny", "jul julio july juliol",
    "ago agosto aug august agost", "sep sept septiembre setiembre september set setembre",
    "oct octubre october", "nov noviembre november novembre",
    "dic diciembre dec december des desembre"), start=1) for name in names.split()}
_YEAR_AND_TIME = r"(\d{4}|\d{2})(?:,?\s+(\d{1,2}:\d{2}(?::\d{2})?))?"
_DAY_FIRST = re.compile(rf"(\d{{1,2}})(?:\s+de\s+|\s+d'|[\s/-]+)([^\W\d]+)\.?(?:\s+del?\s+|[\s/,-]+){_YEAR_AND_TIME}")
_MONTH_FIRST = re.compile(rf"([^\W\d]+)\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+{_YEAR_AND_TIME}")
# How the row that adds up the others is named, in English, Spanish and Catalan.
TOTAL_LABEL = re.compile(r"(sub|gran |grand )?total(es|s)?( general)?\s*:?", re.IGNORECASE)
_BOOLEAN_VALUES = {"true", "false", "yes", "no", "sí", "si", "y", "n", "t", "f"}


# ---------------------------------------------------------------- inference

def infer_column_types(raw: pd.DataFrame, decimal: str | None = None) -> dict[str, ColumnType]:
    """Guess a ColumnType for every column of a DataFrame of strings.

    decimal: "," or "." when the person said which one the file uses (see to_number)."""
    return {col: infer_column_type(raw[col], name=str(col), decimal=decimal) for col in raw.columns}


def infer_column_type(raw: pd.Series, name: str = "", decimal: str | None = None) -> ColumnType:
    values = with_value(raw)  # a "?" among amounts says nothing about the column's type
    if len(values) > 1 and (label := _total_label(values)):
        values = values.drop(label[0])  # "TOTAL" below the dates doesn't make them text
    if values.empty:
        return ColumnType.CATEGORICAL

    tokens = name_tokens(name)
    distinct = values.nunique()
    looks_unique = len(values) >= IDENTIFIER_MIN_ROWS and distinct / len(values) >= IDENTIFIER_MIN_UNIQUE_RATIO
    sample = values.sample(INFER_SAMPLE_SIZE, random_state=0) if len(values) > INFER_SAMPLE_SIZE else values

    # Free text (descriptions, names) can't be numbers or dates; a small random
    # probe rules that out before the slow parse of the whole sample.
    probe = sample.sample(PROBE_SIZE, random_state=0) if len(sample) > PROBE_SIZE else sample

    if (_parse_ratio(to_number(probe, decimal)) >= PROBE_MIN_RATIO
            and _parse_ratio(to_number(sample, decimal)) >= NUMERIC_MIN_RATIO):
        if tokens & ID_NAME_TOKENS:
            # A unique id names a row; a repeated one groups rows, usefully only when the
            # groups are few (store_id, not the thousands of a host_id).
            return ColumnType.IDENTIFIER if looks_unique or distinct > ID_MAX_GROUPS else ColumnType.CATEGORICAL
        if tokens & CODE_NAME_TOKENS or _has_leading_zeros(values) or _has_dialling_codes(values):
            return ColumnType.CATEGORICAL
        if _mixes_currencies(values):
            return ColumnType.CATEGORICAL  # euros and dollars can't be added up
        if distinct == 1:
            return ColumnType.CATEGORICAL  # a constant has no mean worth showing
        return ColumnType.NUMERIC

    if _parse_ratio(to_datetime(probe)) >= PROBE_MIN_RATIO and _parse_ratio(to_datetime(sample)) >= DATETIME_MIN_RATIO:
        return ColumnType.DATETIME

    if sample.str.match(r"^https?://").mean() >= URL_MIN_RATIO:
        return ColumnType.IDENTIFIER
    if set(values.str.lower().unique()) <= _BOOLEAN_VALUES:
        return ColumnType.CATEGORICAL
    if looks_unique:
        return ColumnType.IDENTIFIER
    if sample.str.len().mean() > TEXT_MIN_MEAN_LENGTH:
        return ColumnType.TEXT
    return ColumnType.CATEGORICAL


# --------------------------------------------------------------- conversion

def apply_types(raw: pd.DataFrame, types: dict[str, ColumnType],
                decimal: str | None = None) -> tuple[pd.DataFrame, dict[str, int]]:
    """Convert raw text columns to the chosen types (decimal: see to_number).

    Returns the converted DataFrame (a new one; raw is not modified) and, per
    column, how many values could not be converted and became empty. Cells that only say
    "no value" (NO_VALUE) are missing, not failed.

    A "TOTAL" lost that way, below a column of dates, still says what its row is: attrs
    keeps {column: [position, label]} for utils.quality.find_total_row. And, for the quality
    checks, the columns of numbers written in two styles ("mixed_numbers", see _read_numbers).
    """
    df = pd.DataFrame(index=raw.index)
    failed: dict[str, int] = {}
    total_labels, mixed_numbers = {}, {}
    for col in raw.columns:
        column_type = ColumnType(types.get(col, ColumnType.CATEGORICAL))
        text = _clean(raw[col])
        if column_type is ColumnType.NUMERIC:
            converted, mixed = _read_numbers(text, decimal)
            if mixed:
                mixed_numbers[str(col)] = mixed
        elif column_type is ColumnType.DATETIME:
            converted = _datetime_from_clean(text)
        else:
            converted = text
            if column_type is ColumnType.CATEGORICAL and decimal is None and (mixed := _unread_numbers(text)):
                mixed_numbers[str(col)] = mixed

        lost = len(with_value(text[converted.isna()])) if converted is not text else 0
        if lost:
            failed[col] = lost
            if label := _total_label(text[converted.isna()]):
                total_labels[str(col)] = [int(raw.index.get_loc(label[0])), label[1]]
        df[col] = converted
    df.attrs |= {"total_labels": total_labels, "mixed_numbers": mixed_numbers}
    return df, failed


def _unread_numbers(text: pd.Series) -> list | None:
    """For a column left as text: what _read_numbers says, when it is numbers in two styles
    with some value that could be either."""
    values = with_value(text)
    for sample in (values.head(PROBE_SIZE), values):  # a few values rule nearly every column out
        plain = plain_number_text(sample)
        if not len(plain) or plain.str.match(r"^[+-]?[\d.,]*\d%?$").mean() < NUMERIC_MIN_RATIO:
            return None
    mixed = _read_numbers(values)[1]
    return mixed if mixed and mixed[2] else None


def _total_label(values: pd.Series) -> tuple | None:
    """(index, "TOTAL") when exactly one value names a total: more are an ordinary category."""
    candidates = values[values.str.contains("total", case=False, regex=False).fillna(False).astype(bool)]
    found = [(i, v.strip()) for i, v in candidates.iloc[:100].items() if TOTAL_LABEL.fullmatch(v.strip())]
    return found[0] if len(found) == 1 else None


def to_number(series: pd.Series, decimal: str | None = None) -> pd.Series:
    """Parse numbers written in any of these styles:

        1234.5   1234,5   1.234,5   1,234.5   $274.00   12 €   12 EUR   95%

    Currencies, spaces and a trailing % are removed first ("95%" -> 95), and the ways
    accounting writes a negative become a minus sign: (100,00), 100,00-.
    The style is then decided for the whole column, not per value, so a
    column never mixes interpretations: every style is tried and the one that
    reads more values wins. On a tie the order is dot, then decimal comma
    (so an ambiguous "1,234" is read as 1.234).

    decimal: "," or "." when the person said which one the file uses: then only that
    style is read ("1,234" is 1.234 with ",", 1234 with ".").
    """
    return _number_from_clean(_clean(series), decimal)


def _number_from_clean(text: pd.Series, decimal: str | None = None) -> pd.Series:
    return _read_numbers(text, decimal)[0]


def _read_numbers(original: pd.Series, decimal: str | None = None) -> tuple[pd.Series, list | None]:
    """(the numbers, what to say of a column written in two styles, if it is).

    A sheet that several people have touched has "1.234,50" typed as text next to 45.5. Each
    can only be read one way, so both are. Unless some value could be read either way
    ("1.234"): then the column keeps to its main style, and the rest isn't read.

    The second part: [an example of each style, the value that could be either or None].
    """
    text = plain_number_text(original)

    dot_style = pd.to_numeric(text, errors="coerce")

    # Only values that really look like "1.234,5" are rewritten; anything else
    # (e.g. "2.5") stays unparsed in this interpretation instead of becoming 25.
    looks_comma = text.str.match(_COMMA_DECIMAL).fillna(False).astype(bool)
    comma = text.where(looks_comma).str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    comma_style = pd.to_numeric(comma, errors="coerce")

    if decimal == ",":
        return comma_style.astype("Float64"), None
    candidates = [dot_style] if decimal == "." else [dot_style, comma_style]
    if text.str.contains(",", regex=False).any():  # "1,234.5" needs a comma
        looks_thousands = text.str.match(_THOUSANDS_COMMA).fillna(False).astype(bool)
        thousands = text.where(~looks_thousands, text.str.replace(",", "", regex=False))
        candidates.append(pd.to_numeric(thousands, errors="coerce"))

    best = max(candidates, key=lambda parsed: parsed.notna().sum())  # max keeps the first on ties
    mixed = None
    unread = best.isna() & text.notna()
    if decimal is None and unread.any() and best.notna().any():
        others = pd.concat([c for c in candidates if c is not best], axis=1).bfill(axis=1).iloc[:, 0]
        second = unread & others.notna()
        if second.any():
            either = best.notna() & others.notna() & (best != others)
            marked = best.notna() & text.str.contains("[.,]", regex=True).fillna(False).astype(bool)
            first = original[marked] if marked.any() else original[best.notna()]
            mixed = [str(first.iloc[0]), str(original[second].iloc[0]), str(original[either].iloc[0]) if either.any() else None]
            if not either.any():
                best = best.where(~second, others)
    return best.astype("Float64"), mixed


# 1,234 or 12 (and 1.234 or 12): no way to tell the style. Not 0,125: thousands never start with 0.
_ONE_GROUP = {mark: re.compile(rf"^[+-]?(0|[1-9]\d{{0,2}}({re.escape(mark)}\d{{3}})?)$") for mark in ",."}
AMBIGUOUS_PROBE = 1000


def ambiguous_thousands(raw: pd.DataFrame, types: dict[str, ColumnType]) -> dict[str, str]:
    """Numeric columns whose commas or dots could be decimals or thousands, with an example value.

    When every value is like "1,234" or "12", both readings parse all of them and to_number
    picks the decimal comma (1.234): right for a Spanish export, 1,000 times off for an
    English one. "1.234" is the same the other way round. The file alone can't tell, so the
    quality checks say so. Coordinates often have three decimals and are never thousands.
    """
    found = {}
    for column, column_type in types.items():
        if column_type is not ColumnType.NUMERIC or column not in raw.columns:
            continue
        if name_tokens(str(column)) & (LATITUDE_NAME_TOKENS | LONGITUDE_NAME_TOKENS):
            continue
        values = with_value(raw[column])
        # A quick look first: most numeric columns are ruled out by their first values, and a
        # column of whole numbers with no mark among them (the commonest kind) isn't read whole.
        probe = plain_number_text(values.head(AMBIGUOUS_PROBE))
        for mark, one_group in _ONE_GROUP.items():
            marked = probe[probe.str.contains(mark, regex=False)]
            if marked.empty or not _all_match(probe, one_group):
                continue
            if len(values) > len(probe) and not _all_match(plain_number_text(values), one_group):
                continue
            found[column] = str(marked.iloc[0])
    return found


def plain_number_text(text: pd.Series) -> pd.Series:
    """Without currency, spaces or a final %, and with any minus sign in front."""
    text = _remove_noise(text)
    # Few columns need more than that: only the values with something else are looked at.
    unusual = text.str.contains(r"[A-Za-z()−–]|-$", regex=True).fillna(False).astype(bool)
    if unusual.any():
        odd = text[unusual]
        for pattern, replacement in _NUMBER_REWRITES:
            odd = odd.str.replace(pattern, replacement, regex=True)
        text = text.copy()
        text[unusual] = odd
    return text.str.replace(r"%$", "", regex=True)


_NUMBER_REWRITES = [(re.compile(pattern, re.IGNORECASE), replacement) for pattern, replacement in (
    (rf"^([-+(−–]?)(?:{_CURRENCY_CODES})(?=[-+(−–]?\d)", r"\1"),
    (rf"(?<=\d)([)-]?)(?:{_CURRENCY_CODES})(\)?)$", r"\1\2"),
    (r"^[−–](?=\d)", "-"),
    (r"^\((\d[\d.,]*%?)\)$", r"-\1"),
    (r"^(\d[\d.,]*)-$", r"-\1"),
)]


def _has_dialling_codes(values: pd.Series) -> bool:
    """+34 612 345 678 is a phone number: as a quantity it would lose its +."""
    return bool(values.str.match(r"^\+\d[\d\s().-]{7,}$").any())


def _mixes_currencies(values: pd.Series) -> bool:
    marked = values[values.str.contains("[€$£¥A-Za-z]", regex=True)]
    return len(marked) > 1 and sum(bool(marked.str.contains(p, regex=True).any()) for p in _CURRENCIES) > 1


def _all_match(text: pd.Series, pattern: re.Pattern) -> bool:
    return bool(text.str.match(pattern).fillna(False).all())


def to_datetime(series: pd.Series) -> pd.Series:
    """Parse dates with the single format (from DATE_FORMATS) that fits the most values.
    Months can be written out, in English, Spanish or Catalan: "3 ene 2026", "Dec 28, 2026"."""
    return _datetime_from_clean(_clean(series))


def _datetime_from_clean(text: pd.Series) -> pd.Series:
    text = _months_as_numbers(text)
    # Formats that read nothing in a random sample can't win on the whole column
    # (in practice): only the others are tried on every value.
    formats = DATE_FORMATS
    filled = text.dropna()
    if len(filled) > DATE_PROBE_SIZE:
        probe = filled.sample(DATE_PROBE_SIZE, random_state=0)
        hits = [f for f in DATE_FORMATS if pd.to_datetime(probe, format=f, errors="coerce").notna().any()]
        formats = hits or DATE_FORMATS
    best = pd.Series(pd.NaT, index=text.index, dtype="datetime64[ns]")
    best_format = None
    for fmt in formats:
        parsed = pd.to_datetime(text, format=fmt, errors="coerce")
        if parsed.notna().sum() > best.notna().sum():
            best, best_format = parsed, fmt
    # 2026-12-25 can only be read one way, so a column can mix it with one more format:
    # Excel's own dates come like that, next to others typed as text.
    unread = text[best.isna() & text.notna()]
    if len(unread) and best_format:
        rest = [f for f in formats if f != "ISO8601"] if best_format == "ISO8601" else ["ISO8601"]
        found = max((pd.to_datetime(unread, format=f, errors="coerce") for f in rest),
                    key=lambda parsed: parsed.notna().sum(), default=None)
        if found is not None and found.notna().any():
            best = best.fillna(found)
    return best


def _months_as_numbers(text: pd.Series) -> pd.Series:
    """"3 ene 2026" -> "2026-01-03"; anything else as it was."""
    named = text.str.contains("[A-Za-z]{3}", regex=True).fillna(False).astype(bool)
    if not named.any():
        return text
    text = text.copy()
    text[named] = text[named].map({value: month_as_number(value) for value in text[named].unique()}).astype("string")
    return text


def month_as_number(value: str) -> str:
    if match := _DAY_FIRST.fullmatch(value):
        day, name, year, time = match.groups()
    elif match := _MONTH_FIRST.fullmatch(value):
        name, day, year, time = match.groups()
    else:
        return value
    month = _MONTH_NAMES.get(name.lower())
    if month is None:
        return value
    if len(year) == 2:  # as %y does
        year = ("20" if int(year) < 69 else "19") + year
    return f"{year}-{month:02d}-{int(day):02d}" + (f" {time.zfill(8 if time.count(':') == 2 else 5)}" if time else "")


# -------------------------------------------------------------- coordinates

def find_coordinates(df: pd.DataFrame, types: dict[str, ColumnType]) -> tuple[str, str] | None:
    """Return the (latitude, longitude) column names if the data has a valid pair."""
    def candidates(tokens, limit):
        return [
            c for c in df.columns
            if types.get(c) is ColumnType.NUMERIC
            and name_tokens(str(c)) & tokens
            and df[c].notna().any()
            and df[c].dropna().astype(float).abs().le(limit).all()
        ]

    latitudes = candidates(LATITUDE_NAME_TOKENS, 90)
    longitudes = candidates(LONGITUDE_NAME_TOKENS, 180)
    return (latitudes[0], longitudes[0]) if latitudes and longitudes else None


# ------------------------------------------------------------------ helpers

def _clean(series: pd.Series) -> pd.Series:
    """Stripped text. Columns read by utils.loader are text already: no conversion then."""
    text = series if isinstance(series.dtype, pd.StringDtype) else series.astype("string")
    return text.str.strip()


def _remove_noise(text: pd.Series) -> pd.Series:
    """Drop currency symbols and spaces. pandas runs this pattern in Python, value by
    value; Arrow runs it natively and several times faster, with the same result."""
    if isinstance(text.array, ArrowStringArray):
        cleaned = pc.replace_substring_regex(pa.array(text.array), pattern=_NOISE_RE2, replacement="")
        return pd.Series(pd.array(cleaned, dtype=text.dtype), index=text.index, name=text.name)
    return text.str.replace(_NOISE, "", regex=True)


def _non_empty_mask(text: pd.Series) -> pd.Series:
    """text: already cleaned with _clean."""
    return text.notna() & (text != "")


def _non_empty(series: pd.Series) -> pd.Series:
    text = _clean(series)
    return text[_non_empty_mask(text)]


def with_value(series: pd.Series) -> pd.Series:
    """The cells that hold a value: neither empty nor a "-" or "?" (NO_VALUE)."""
    values = _non_empty(series)
    return values[~values.str.lower().isin(NO_VALUE)]


def _parse_ratio(parsed: pd.Series) -> float:
    return parsed.notna().mean() if len(parsed) else 0.0


def name_tokens(name: str) -> set[str]:
    """The words of a column's name, in lower case and without accents ("Código postal": codigo, postal)."""
    name = "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))
    return {t for t in re.split(r"[^a-z0-9]+", name.lower()) if t}


def _has_leading_zeros(values: pd.Series) -> bool:
    return values.str.match(r"^0\d").any()
