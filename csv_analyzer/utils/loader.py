"""Load tables from CSV files (separator and encoding unknown in advance) and from
spreadsheets: Excel (.xlsx, .xls) and OpenDocument (.ods).

Every column is read as text: deciding what a column really is (number, date,
code...) is the job of utils.types, so that nothing is lost at read time
(e.g. the leading zero of postal code 08001). Spreadsheet cells, which arrive as
numbers, dates or booleans, are written as the text a person would see.

A spreadsheet often has a title, notes or empty rows above the table: the header is
the first row that is as wide as the table (see _header_index). Every sheet that has
data is read, so the analyzer can switch sheets without keeping the file itself.

No user interface here: the same logic serves the analyzer and the tests.
"""
import csv
import datetime as dt
import gzip
import io
import math
import zipfile
from dataclasses import dataclass, field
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
SPREADSHEET_SUFFIXES = (".xlsx", ".xls", ".ods")
TEXT_SUFFIXES = (".csv", ".tsv", ".txt")
# The XML inside a spreadsheet is several times larger than the same table as CSV; past
# this many bytes per byte allowed, the file is refused before anything is unpacked (a
# small .xlsx can hold gigabytes of XML, like a gzip bomb).
XML_PER_BYTE = 4
MAX_SHEETS = 20          # sheets kept for switching; a workbook rarely has more with data
HEADER_SEARCH_ROWS = 30  # how far down a title and notes above the table may go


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

    @property
    def is_spreadsheet(self) -> bool:
        return self.sheet is not None


@dataclass
class Sheet:
    df: pd.DataFrame = field(repr=False)
    header_row: int


def file_stem(name: str) -> str:
    """data.csv.gz -> data, Ventas.xlsx -> Ventas (for the report's file name)."""
    stem = Path(name).name
    for suffix in (".gz", *TEXT_SUFFIXES, *SPREADSHEET_SUFFIXES):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
    return stem


def load_csv(source, max_bytes: int = MAX_FILE_BYTES, sheet: str | None = None) -> LoadedCSV:
    """Read a CSV or a spreadsheet from a path, raw bytes or a file-like object (an upload).

    What the file is comes from its first bytes, not its name. max_bytes: the largest file
    accepted once decompressed (the server keeps it small; a local run can afford more).
    sheet: the sheet to analyze; by default the first one with data.
    """
    raw = _read_bytes(source)
    if raw[:4] == ZIP_MAGIC or raw[:8] == OLE_MAGIC:
        return load_spreadsheet(raw, max_bytes, sheet)
    if raw[:2] == GZIP_MAGIC:  # .csv.gz, as published by many open-data sites
        try:
            # Read at most one byte past the limit: a tiny file that expands to
            # gigabytes (a "gzip bomb") must not exhaust the server's memory.
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
                raw = f.read(max_bytes + 1)
        except (OSError, EOFError) as e:
            raise CSVLoadError(text("load.damaged")) from e
        if raw[:4] == ZIP_MAGIC or raw[:8] == OLE_MAGIC:  # the browser compressed a spreadsheet
            return load_spreadsheet(raw, max_bytes, sheet)
    if len(raw) > max_bytes:
        raise CSVLoadError(text("load.too_big", mb=max_bytes // (1024 * 1024)))
    if not raw.strip():
        raise CSVLoadError(text("load.empty"))

    encoding = _detect_encoding(raw)
    separator = _detect_separator(raw[:SNIFF_SAMPLE_CHARS].decode(encoding, errors="ignore"))

    try:
        # From the bytes, not from a decoded copy: pandas decodes while it parses,
        # which is faster and holds one copy of the file in memory instead of two.
        df = pd.read_csv(io.BytesIO(raw), sep=separator, dtype=str, encoding=encoding)
    except pd.errors.EmptyDataError as e:
        raise CSVLoadError(text("load.no_columns")) from e
    except pd.errors.ParserError as e:
        raise CSVLoadError(text("load.invalid", reason=e)) from e

    if df.empty:
        raise CSVLoadError(text("load.no_rows"))

    return LoadedCSV(df=df, encoding=encoding, separator=separator)


# --------------------------------------------------------------------------- spreadsheets

def load_spreadsheet(raw: bytes, max_bytes: int = MAX_FILE_BYTES, sheet: str | None = None) -> LoadedCSV:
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
            table = _sheet_table(calamine_sheet.to_python(), calamine_sheet.start)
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
    return LoadedCSV(df=chosen.df, sheet=sheet, header_row=chosen.header_row, sheets=sheets)


def _sheet_table(rows: list[list], start: tuple[int, int] | None) -> Sheet | None:
    """The table in a sheet, every value as text; None if it has no data row."""
    cells = [[_cell_text(v) for v in row] for row in rows]
    if not any(any(row) for row in cells):
        return None
    header = _header_index(cells)
    body = [row for row in cells[header + 1:] if any(row)]
    if not body:
        return None
    width = max(len(row) for row in cells[header:])
    pad = lambda row: row + [""] * (width - len(row))
    names, body = pad(cells[header]), [pad(row) for row in body]
    # Columns with no name and no value are leftovers of the sheet's layout, not data.
    keep = [j for j in range(width) if names[j] or any(row[j] for row in body)]
    names = _column_names([names[j] for j in keep])
    # Text, with None for empty cells: the same as a CSV read with dtype=str.
    df = pd.DataFrame([[row[j] or None for j in keep] for row in body], columns=names, dtype=object)
    first_row = (start[0] if start else 0) + 1   # calamine starts at the first used cell
    return Sheet(df=df, header_row=first_row + header)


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


def _detect_separator(text: str) -> str:
    sample = text[:SNIFF_SAMPLE_CHARS]
    try:
        return csv.Sniffer().sniff(sample, delimiters=SEPARATORS).delimiter
    except csv.Error:
        # A single-column file has no separator to find; a comma is the safe default.
        return ","
