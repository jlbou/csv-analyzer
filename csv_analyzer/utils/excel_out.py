"""The clean table (utils.clean) as an Excel file.

A CSV with commas and decimal points opens as a single column, or with 10.5 read as a date, in
an Excel set up in Spanish. Here numbers and dates are real ones, shown as each person's Excel
does, and everything else is text: 08001 keeps its zero and +34 its plus, and nothing that
starts with "=" is ever run as a formula.
"""
from __future__ import annotations

import io
import re
from datetime import datetime

import pandas as pd

from csv_analyzer.utils.types import ColumnType

MAX_ROWS = 1_048_575      # Excel's own limits, without the header
MAX_COLUMNS = 16_384
MAX_CELL_CHARS = 32_767
MAX_SERVER_CELLS = 400_000  # about 2 s and 100 MB on a server with 1 GB for everybody
WIDTH_SAMPLE = 200
_NUMBER = re.compile(r"-?\d+(?:\.(\d+))?")
_DATE = re.compile(r"\d{4}-\d\d-\d\d(?: \d\d:\d\d:\d\d)?")


class ExcelLimitError(ValueError):
    """The table doesn't fit in an Excel sheet."""


def fits(rows: int, columns: int, max_cells: int | None = None) -> bool:
    return rows <= MAX_ROWS and columns <= MAX_COLUMNS and (max_cells is None or rows * columns <= max_cells)


def to_xlsx_bytes(cleaned: pd.DataFrame, types: dict[str, ColumnType]) -> bytes:
    """cleaned: the table of clean_data, all text. A value that isn't of its column's type
    ("pending" among amounts) stays as the text it was."""
    import xlsxwriter  # only this download needs it

    if not fits(*cleaned.shape):
        raise ExcelLimitError
    buffer = io.BytesIO()
    # in_memory: nothing is written to disk, as the privacy page says
    book = xlsxwriter.Workbook(buffer, {"in_memory": True})
    sheet = book.add_worksheet("Data")
    bold = book.add_format({"bold": True})
    formats: dict[str, object] = {}

    def shown_as(code: str):
        if code not in formats:
            formats[code] = book.add_format({"num_format": code})
        return formats[code]

    for position, column in enumerate(cleaned.columns):
        name = str(column)
        _write_text(sheet, 0, position, name, bold)
        kind = types.get(column)
        values = cleaned.iloc[:, position].tolist()
        for row, value in enumerate(values, start=1):
            if not isinstance(value, str) or value == "":
                continue
            if kind is ColumnType.NUMERIC and (match := _NUMBER.fullmatch(value)) and _exact(value):
                decimals = len(match[1] or "")
                sheet.write_number(row, position, float(value), shown_as("0." + "0" * decimals) if decimals else None)
            elif kind is ColumnType.DATETIME and _DATE.fullmatch(value) and value >= "1900-03-01":  # Excel's first dates are wrong
                has_time = len(value) > 10
                sheet.write_datetime(row, position, datetime.fromisoformat(value),
                                     shown_as("yyyy-mm-dd hh:mm:ss" if has_time else "yyyy-mm-dd"))
            else:
                _write_text(sheet, row, position, value)
        longest = max((len(v) for v in values[:WIDTH_SAMPLE] if isinstance(v, str)), default=0)
        sheet.set_column(position, position, min(max(longest, len(name)) + 3, 50))

    sheet.freeze_panes(1, 0)
    if len(cleaned) and len(cleaned.columns):
        sheet.autofilter(0, 0, len(cleaned), len(cleaned.columns) - 1)
    book.close()
    return buffer.getvalue()


def _exact(number: str) -> bool:
    """Excel keeps 15 digits: a longer number (a bank account, a barcode) would change."""
    return len(re.sub(r"[-.]", "", number).lstrip("0")) <= 15


def _write_text(sheet, row: int, column: int, value: str, style=None) -> None:
    if len(value) > MAX_CELL_CHARS:
        raise ExcelLimitError
    sheet.write_string(row, column, value, style)
