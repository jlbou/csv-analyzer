"""Load tables from CSV files (separator and encoding unknown in advance) and from
spreadsheets: Excel (.xlsx, .xls) and OpenDocument (.ods).

Every column is read as text: deciding what a column really is (number, date,
code...) is the job of utils.types, so that nothing is lost at read time
(e.g. the leading zero of postal code 08001). Spreadsheet cells, which arrive as
numbers, dates or booleans, are written as the text a person would see.

A file often has a title, notes or empty rows above the table: the header is the first
row that is as wide as the table (_header_index; _csv_layout for a CSV, such as a bank
statement). Every sheet that has
data is read, so the analyzer can switch sheets without keeping the file itself.

No user interface here: the same logic serves the analyzer and the tests.
"""
import csv
import datetime as dt
import gzip
import io
import math
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field, replace
from itertools import islice
from pathlib import Path

import pandas as pd

from csv_analyzer.i18n import text

# Tried in order. utf-8-sig also handles the BOM that Excel adds when it
# exports "CSV UTF-8". cp1252 covers files exported by Excel on Spanish /
# Western European Windows. latin-1 never fails to decode, so it is the last resort.
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
SEPARATORS = ",;\t|"
SNIFF_SAMPLE_CHARS = 64 * 1024
MAX_FILE_BYTES = 50 * 1024 * 1024  # 50 MB, once decompressed
GZIP_MAGIC = b"\x1f\x8b"
ZIP_MAGIC = b"PK\x03\x04"                          # .xlsx and .ods are zip files of XML
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"     # .xls (and password-protected .xlsx)
UTF16_MARKS = (b"\xff\xfe", b"\xfe\xff")
WEB_PAGE_STARTS = (b"<html", b"<!doctype html", b"<table", b"<head", b"<meta", b"<style", b"<?xml")
SPREADSHEET_SUFFIXES = (".xlsx", ".xls", ".ods")
TEXT_SUFFIXES = (".csv", ".tsv", ".txt")
# The XML inside a spreadsheet is several times larger than the same table as CSV; past
# this many bytes per byte allowed, the file is refused before anything is unpacked (a
# small .xlsx can hold gigabytes of XML, like a gzip bomb).
XML_PER_BYTE = 4
MAX_SHEETS = 20          # sheets kept for switching; a workbook rarely has more with data
HEADER_SEARCH_ROWS = 30  # how far down a title and notes above the table may go


# What a person can choose when the guess is wrong (the analyzer's "Doesn't look right?").
ENCODING_CHOICES = ("utf-8-sig", "cp1252", "latin-1", "utf-16")
DECIMAL_CHOICES = (",", ".")
MAX_HEADER_ROW = 1000


@dataclass(frozen=True)
class ReadOptions:
    """How to read a file instead of guessing; None = guess, as for any upload.

    header_row: the row number of the header (1 = the first line of a CSV, or the row number
    a spreadsheet shows). decimal: "," or "." for every number in the file (utils.types).
    """
    separator: str | None = None
    encoding: str | None = None
    header_row: int | None = None
    decimal: str | None = None

    def __post_init__(self):
        if self.separator is not None and self.separator not in SEPARATORS:
            raise ValueError(f"separator must be one of {SEPARATORS!r}")
        if self.encoding is not None and self.encoding not in ENCODING_CHOICES:
            raise ValueError(f"encoding must be one of {', '.join(ENCODING_CHOICES)}")
        if self.header_row is not None and not 1 <= self.header_row <= MAX_HEADER_ROW:
            raise ValueError(f"the header row must be between 1 and {MAX_HEADER_ROW}")
        if self.decimal is not None and self.decimal not in DECIMAL_CHOICES:
            raise ValueError('the decimal separator must be "," or "."')

    @classmethod
    def from_dict(cls, values: dict | None) -> "ReadOptions":
        values = values or {}
        return cls(**{k: values.get(k) for k in ("separator", "encoding", "header_row", "decimal")})

    def to_dict(self) -> dict:
        return {k: v for k, v in vars(self).items() if v is not None}


class CSVLoadError(Exception):
    """The file could not be turned into a table. The message is safe to show to users."""


@dataclass
class LoadedCSV:
    """A table read from a file. For a CSV, encoding and separator say how it was read; for
    a spreadsheet, sheet and header_row (the row number a spreadsheet shows, from 1) do, and
    sheets holds every sheet with data, by name, in the workbook's order."""
    df: pd.DataFrame
    encoding: str | None = None
    separator: str | None = None
    sheet: str | None = None
    header_row: int | None = None
    sheets: dict[str, "Sheet"] = field(default_factory=dict, repr=False)
    repeated_headers: int = 0  # lines left out because they only repeat the header
    merged_filled: int = 0     # spreadsheets: cells given the value of the merged cell they are part of

    @property
    def is_spreadsheet(self) -> bool:
        return self.sheet is not None


@dataclass
class Sheet:
    df: pd.DataFrame = field(repr=False)
    header_row: int
    repeated_headers: int = 0
    merged_filled: int = 0


def file_stem(name: str) -> str:
    """data.csv.gz -> data, Ventas.xlsx -> Ventas (for the report's file name)."""
    stem = Path(name).name
    for suffix in (".gz", *TEXT_SUFFIXES, *SPREADSHEET_SUFFIXES):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
    return stem


def load_csv(source, max_bytes: int = MAX_FILE_BYTES, sheet: str | None = None,
             options: ReadOptions | None = None) -> LoadedCSV:
    """Read a CSV or a spreadsheet from a path, raw bytes or a file-like object (an upload).

    What the file is comes from its first bytes, not its name. max_bytes: the largest file
    accepted once decompressed (the server keeps it small; a local run can afford more).
    sheet: the sheet to analyze; by default the first one with data. options: what to use
    instead of guessing (a spreadsheet takes only the header row).
    """
    options = options or ReadOptions()
    raw = _read_bytes(source)
    if raw[:4] == ZIP_MAGIC or raw[:8] == OLE_MAGIC:
        return load_spreadsheet(raw, max_bytes, sheet, options.header_row)
    if raw[:2] == GZIP_MAGIC:  # .csv.gz, as published by many open-data sites
        try:
            # Read at most one byte past the limit: a tiny file that expands to
            # gigabytes (a "gzip bomb") must not exhaust the server's memory.
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
                raw = f.read(max_bytes + 1)
        except (OSError, EOFError) as e:
            raise CSVLoadError(text("load.damaged")) from e
        if raw[:4] == ZIP_MAGIC or raw[:8] == OLE_MAGIC:  # the browser compressed a spreadsheet
            return load_spreadsheet(raw, max_bytes, sheet, options.header_row)
    if len(raw) > max_bytes:
        raise CSVLoadError(text("load.too_big", mb=max_bytes // (1024 * 1024)))
    if not raw.strip():
        raise CSVLoadError(text("load.empty"))

    if raw[:1024].removeprefix(b"\xef\xbb\xbf").lstrip().lower().startswith(WEB_PAGE_STARTS):
        raise CSVLoadError(text("load.web_page"))

    # Excel's "Unicode text" is UTF-16: read from here on as UTF-8, and named as what it was.
    original_encoding = None
    if raw[:2] in UTF16_MARKS and not options.encoding:
        try:
            raw, original_encoding = raw.decode("utf-16").encode("utf-8"), "utf-16"
        except UnicodeDecodeError:
            pass
    encoding = options.encoding or _detect_encoding(raw)
    skip = (options.header_row or 1) - 1
    if options.separator:
        separator = options.separator
    else:
        sample = raw[:SNIFF_SAMPLE_CHARS].decode(encoding, errors="ignore")
        separator = _detect_separator("\n".join(sample.splitlines()[skip:]))
    if options.header_row is None:
        sample = raw[:SNIFF_SAMPLE_CHARS].decode(encoding, errors="ignore")
        separator, skip = _csv_layout(sample, separator, fixed=bool(options.separator))

    try:
        # From the bytes, not from a decoded copy: pandas decodes while it parses,
        # which is faster and holds one copy of the file in memory instead of two.
        df = pd.read_csv(io.BytesIO(raw), sep=separator, dtype=str, encoding=encoding, skiprows=skip)
    except pd.errors.EmptyDataError as e:
        raise CSVLoadError(text("load.no_columns")) from e
    except pd.errors.ParserError as e:
        uneven = re.search(r"Expected (\d+) fields in line (\d+), saw (\d+)", str(e))
        if uneven:
            expected, line, found = uneven.groups()
            raise CSVLoadError(text("load.uneven", expected=expected, line=line, found=found)) from e
        raise CSVLoadError(text("load.invalid", reason=e)) from e
    except UnicodeError as e:  # only an encoding the person chose can fail like this
        raise CSVLoadError(text("load.wrong_encoding", encoding=encoding)) from e

    if df.shape[1] == 1 and options.separator is None and (inner := _unwrapped(df, raw)):
        loaded = load_csv(inner, len(inner), options=replace(options, encoding=None))
        loaded.encoding = original_encoding or encoding
        return loaded

    df, repeated = _without_repeated_headers(_without_empty_end(df))
    if df.empty:
        raise CSVLoadError(text("load.no_rows"))

    return LoadedCSV(df=df, encoding=original_encoding or encoding, separator=separator, header_row=skip + 1, repeated_headers=repeated)


# --------------------------------------------------------------------------- spreadsheets

def load_spreadsheet(raw: bytes, max_bytes: int = MAX_FILE_BYTES, sheet: str | None = None,
                     header_row: int | None = None) -> LoadedCSV:
    """header_row: the header's row number in the chosen sheet, instead of finding it."""
    from python_calamine import CalamineError, CalamineWorkbook  # only spreadsheets need it

    if len(raw) > max_bytes:
        raise CSVLoadError(text("load.too_big", mb=max_bytes // (1024 * 1024)))
    if raw[:4] == ZIP_MAGIC:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                unpacked = sum(info.file_size for info in z.infolist())
        except zipfile.BadZipFile as e:
            raise CSVLoadError(text("load.sheet_unreadable")) from e
        if unpacked > XML_PER_BYTE * max_bytes:
            raise CSVLoadError(text("load.too_big", mb=max_bytes // (1024 * 1024)))
    try:
        book = CalamineWorkbook.from_filelike(io.BytesIO(raw))
        sheets = {}
        for name in book.sheet_names:
            if len(sheets) == MAX_SHEETS:
                break
            calamine_sheet = book.get_sheet_by_name(name)
            table = _sheet_table(calamine_sheet.to_python(), calamine_sheet.start, merged=_merged(calamine_sheet))
            if table is not None:
                sheets[name] = table
    except CalamineError as e:
        raise CSVLoadError(text("load.sheet_unreadable")) from e
    except Exception as e:  # a damaged or unusual file can fail deep in the reader
        raise CSVLoadError(text("load.sheet_unreadable")) from e

    if not sheets:
        raise CSVLoadError(text("load.no_rows"))
    if sheet is None:
        sheet = next(iter(sheets))
    if sheet not in sheets:
        raise CSVLoadError(text("load.no_sheet", sheet=sheet, sheets=", ".join(sheets)))
    chosen = sheets[sheet]
    if header_row is not None:
        calamine_sheet = book.get_sheet_by_name(sheet)
        chosen = _sheet_table(calamine_sheet.to_python(), calamine_sheet.start, header_row, _merged(calamine_sheet))
        if chosen is None:
            raise CSVLoadError(text("load.no_rows_below", row=header_row))
        sheets[sheet] = chosen
    return LoadedCSV(df=chosen.df, sheet=sheet, header_row=chosen.header_row, sheets=sheets,
                     repeated_headers=chosen.repeated_headers, merged_filled=chosen.merged_filled)


def _merged(sheet) -> list:
    try:
        return list(sheet.merged_cell_ranges or [])
    except Exception:  # not every format says which cells are merged
        return []


def _sheet_table(rows: list[list], start: tuple[int, int] | None, header_row: int | None = None,
                 merged: list | None = None) -> Sheet | None:
    """The table in a sheet, every value as text; None if it has no data row.

    header_row: the header's row number as the spreadsheet shows it, instead of finding it.
    merged: ((first row, first column), (last row, last column)) of each merged cell. The file
    keeps its value in the first of them only, so a "North" beside four rows would name one.
    """
    cells = [[_cell_text(v) for v in row] for row in rows]
    if not any(any(row) for row in cells):
        return None
    first_row = (start[0] if start else 0) + 1   # calamine starts at the first used cell
    top, left = start or (0, 0)
    spans = [(r0 - top, c0 - left, r1 - top, c1 - left) for (r0, c0), (r1, c1) in merged or []]
    spans = [s for s in spans if s[0] >= 0 and s[1] >= 0 and s[0] < len(cells) and s[1] < len(cells[s[0]])]
    filled = _fill_down(cells, rows, spans)
    if header_row is None:
        header = _header_index(cells)
        # "2025" above "Units" and "Amount": the names are in the row below
        if any(r0 == header and c1 > c0 for r0, c0, _, c1 in spans) and header + 2 < len(cells) \
                and sum(map(bool, cells[header + 1])) > sum(map(bool, cells[header])):
            header += 1
    elif first_row <= header_row < first_row + len(cells):
        header = header_row - first_row
    else:
        return None
    body = [row for row in cells[header + 1:] if any(row)]
    if not body:
        return None
    width = max(len(row) for row in cells[header:])
    pad = lambda row: row + [""] * (width - len(row))
    names, body = pad(cells[header]), [pad(row) for row in body]
    names = _with_groups(names, cells, header, spans)
    # Columns with no name and no value are leftovers of the sheet's layout, not data.
    keep = [j for j in range(width) if names[j] or any(row[j] for row in body)]
    names = _column_names([names[j] for j in keep])
    # Text, with None for empty cells: the same as a CSV read with dtype=str.
    df = pd.DataFrame([[row[j] or None for j in keep] for row in body], columns=names, dtype=object)
    df, repeated = _without_repeated_headers(df)
    return None if df.empty else Sheet(df=df, header_row=first_row + header, repeated_headers=repeated,
                                            merged_filled=sum(1 for row in filled if row > header))


def _fill_down(cells: list[list[str]], rows: list[list], spans: list[tuple]) -> list[int]:
    """Give every row beside a merged cell its value. Returns the row of each cell filled.

    Not to numbers: an amount merged across two rows is one amount, and repeated it would
    count twice in every sum.
    """
    filled = []
    for r0, c0, r1, _ in spans:
        if r1 == r0 or not cells[r0][c0] or (isinstance(rows[r0][c0], (int, float)) and not isinstance(rows[r0][c0], bool)):
            continue
        for r in range(r0 + 1, min(r1 + 1, len(cells))):
            if c0 < len(cells[r]) and not cells[r][c0]:
                cells[r][c0] = cells[r0][c0]
                filled.append(r)
    return filled


def _with_groups(names: list[str], cells: list[list[str]], header: int, spans: list[tuple]) -> list[str]:
    """Two "Units" columns, one below "2025" and one below "2026": "2025 Units", "2026 Units".
    Only when names repeat; a title merged above the whole table names nothing."""
    if header == 0 or len(set(filter(None, names))) == len(list(filter(None, names))):
        return names
    groups = {}
    for r0, c0, r1, c1 in spans:
        if r0 <= header - 1 <= r1 and c1 > c0 and c1 - c0 + 1 < len(names) and cells[r0][c0]:
            groups |= {c: cells[r0][c0] for c in range(c0, c1 + 1)}
    return [f"{groups[c]} {name}" if name and c in groups else name for c, name in enumerate(names)]


def _header_index(cells: list[list[str]]) -> int:
    """The first row as wide as the table, within the first rows: a title or a note above
    it fills one or two cells, the header fills (nearly) every column."""
    filled = [sum(1 for v in row if v) for row in cells]
    width = max(filled[:HEADER_SEARCH_ROWS * 4])
    needed = 1 if width == 1 else max(2, math.ceil(0.6 * width))
    for i, count in enumerate(filled[:HEADER_SEARCH_ROWS]):
        if count >= needed:
            return i
    return next(i for i, count in enumerate(filled) if count)


def _column_names(names: list[str]) -> list[str]:
    """Empty names become "Unnamed: n" and repeated ones get .1, .2..., as pandas does for CSVs."""
    out, seen = [], {}
    for j, name in enumerate(names):
        name = name or f"Unnamed: {j}"
        if name in seen:
            seen[name] += 1
            name = f"{name}.{seen[name]}"
        else:
            seen[name] = 0
        out.append(name)
    return out


def _cell_text(value) -> str:
    """A cell as the text a person sees: 3.0 -> "3", dates as ISO, TRUE/FALSE."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return ""
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return format(value, ".15g")  # what Excel shows: no binary noise like 0.30000000000000004
    if isinstance(value, dt.datetime):
        return value.strftime("%Y-%m-%d") if value.time() == dt.time() else value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, (dt.date, dt.time)):
        return value.isoformat()
    return str(value).strip()


# --------------------------------------------------------------------------- helpers

def _without_empty_end(df: pd.DataFrame) -> pd.DataFrame:
    """Without the lines of bare separators (",,,") that Excel leaves below the table."""
    if df.shape[1] < 2 or df.empty or not df.iloc[-1].isna().all():
        return df
    filled = df.notna().any(axis=1).to_numpy().nonzero()[0]
    return df.iloc[:filled[-1] + 1 if len(filled) else 0]


def _without_repeated_headers(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """Exports pasted one below another (or printed by pages) repeat the header among the data,
    and one such line is enough to turn a column of amounts into text. Returns how many were left out.

    Only lines that repeat every name; with a single column, a value could be the same word.
    """
    if df.shape[1] < 2:
        return df, 0
    names = [str(c) for c in df.columns]
    repeated = pd.Series(True, index=df.index)
    for position, name in enumerate(names):
        base = re.sub(r"\.\d+$", "", name)  # pandas calls a second "total" column "total.1"
        values = df.iloc[:, position][repeated]
        if re.fullmatch(r"Unnamed: \d+", name):
            same = values.isna()
        else:
            values = values.astype("string").str.strip()
            same = (values == name.strip()) | ((values == base.strip()) & (base in names))
        repeated[repeated] = same.fillna(False).astype(bool).to_numpy()
        if not repeated.any():
            return df, 0
    if len(names) == sum(name.startswith("Unnamed: ") for name in names):
        return df, 0
    return df[~repeated].reset_index(drop=True), int(repeated.sum())


def _read_bytes(source) -> bytes:
    if isinstance(source, bytes):
        return source
    if isinstance(source, (str, Path)):
        try:
            return Path(source).read_bytes()
        except FileNotFoundError as e:
            raise CSVLoadError(text("load.not_found", path=source)) from e
    if hasattr(source, "getvalue"):  # io.BytesIO and other file-like objects
        return source.getvalue()
    return source.read()


def _detect_encoding(raw: bytes) -> str:
    for encoding in ENCODINGS:
        try:
            raw.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue
    raise CSVLoadError(text("load.encoding"))  # unreachable with latin-1, kept as a guard


def _unwrapped(df: pd.DataFrame, raw: bytes) -> bytes | None:
    """The table inside a file whose every line is one quoted value: "id;""name"";amount".
    Some programs export like that, and a CSV pasted into Excel's first column and saved ends so.

    None unless the lines are quoted and all of them split into the same number of values.
    """
    if not raw.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b'"'):
        return None
    lines = [str(df.columns[0]), *df.iloc[:, 0].dropna()]
    inner = "\n".join(lines) + "\n"
    for separator in SEPARATORS:
        rows = _sample_rows("\n".join(lines[:HEADER_SEARCH_ROWS * 4]), separator)
        if len(rows) > 1 and len(rows[0][1]) > 1 and len({len(row) for _, row in rows}) == 1:
            return inner.encode("utf-8")
    return None


def _csv_layout(sample: str, separator: str, fixed: bool) -> tuple[str, int]:
    """(separator, lines above the header). Bank statements and many exports start with a few
    lines about the file (account, period...), which also mislead the separator's detection.

    Nothing changes unless the first line is clearly not the header (much narrower than the
    table) and a later one clearly is: as wide as the table and without numbers or dates.
    """
    rows = _sample_rows(sample, separator)
    width, _ = _table_width(rows)
    if not rows or not _is_above_table(rows[0][1], max(width, 2)):
        return separator, 0
    if not fixed:
        # The right separator is the one that splits most lines into the same number of values.
        best = max(SEPARATORS, key=lambda s: _table_width(_sample_rows(sample, s))[::-1])
        rows = _sample_rows(sample, best)
        width, _ = _table_width(rows)
        if width < 3 or not _is_above_table(rows[0][1], width):
            return separator, 0
    elif width < 3:
        return separator, 0
    else:
        best = separator
    # "Account;ES00" above a table of three columns is nearly as wide as it: then only a line
    # with every name counts as the header.
    enough = math.ceil(0.6 * width)
    needed = enough if sum(1 for v in rows[0][1] if v) < enough else width
    for line, row in rows[:HEADER_SEARCH_ROWS]:
        if len(row) >= width and sum(1 for v in row if v) >= needed:
            return (separator, 0) if any(_LIKE_DATA.match(v) for v in row) else (best, line)
    return separator, 0


# A number, an amount, a date or a time; a year alone can name a column.
_LIKE_DATA = re.compile(r"^(?!(19|20)\d\d$)[-+(]?[€$£]?\s?\d[\d.,:/\s-]*[€$£%)]?$")


def _is_above_table(row: list[str], width: int) -> bool:
    """A title or note: fewer values than the table, or (Excel pads them) only the first one."""
    if len(row) < width:
        return True
    return bool(row[0]) and not any(row[1:])


def _sample_rows(sample: str, separator: str) -> list[tuple[int, list[str]]]:
    """The first lines that hold something: (lines before it in the file, its values)."""
    reader, rows, before = csv.reader(io.StringIO(sample, newline=""), delimiter=separator), [], 0
    try:
        for row in islice(reader, HEADER_SEARCH_ROWS * 4):
            row = [v.strip() for v in row]
            if any(row):
                rows.append((before, row))
            before = reader.line_num
    except csv.Error:
        pass  # what was read so far is enough
    return rows


def _table_width(rows: list[tuple[int, list[str]]]) -> tuple[int, int]:
    """The commonest number of values per line (at least 2), and how many lines have it."""
    widths = Counter(len(row) for _, row in rows if len(row) > 1)
    if not widths:
        return 1, 0
    return max(widths.items(), key=lambda item: (item[1], item[0]))


def _detect_separator(text: str) -> str:
    sample = text[:SNIFF_SAMPLE_CHARS]
    try:
        return csv.Sniffer().sniff(sample, delimiters=SEPARATORS).delimiter
    except csv.Error:
        # A single-column file has no separator to find; a comma is the safe default.
        return ","
