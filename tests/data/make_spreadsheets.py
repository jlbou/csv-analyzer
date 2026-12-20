"""Write the spreadsheets the loader tests read. Run by hand when they need to change:
    python tests/data/make_spreadsheets.py
Needs openpyxl, xlwt and odfpy, which the project itself does not use (it reads
spreadsheets with python-calamine): `pip install openpyxl xlwt odfpy`.
"""
import datetime as dt
from pathlib import Path

import openpyxl
import pandas as pd
import xlwt

HERE = Path(__file__).resolve().parent

ROWS = [
    ["CLI0001", dt.datetime(2023, 9, 8), 1234.5, "08001", True],
    ["CLI0002", dt.datetime(2023, 9, 9, 14, 30), 0.1 + 0.2, "08002", False],
    ["CLI0003", dt.datetime(2023, 9, 10), 3, None, None],
]


def budget_xlsx():
    """A title and a blank row above the table, an empty column inside it, an empty
    sheet, and a second table in another sheet."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ventas 2026"
    ws.append(["Informe de ventas 2026"])
    ws.append([])
    ws.append(["client_id", "fecha", "importe", "codigo_postal", None, "activo"])
    for client, date, amount, postal, active in ROWS:
        ws.append([client, date, amount, postal, None, active])
    wb.create_sheet("Notas")                       # empty: not offered
    other = wb.create_sheet("Gastos")
    other.append(["concepto", "euros"])
    other.append(["Servidor", 4.5])
    other.append(["Dominio", 12])
    wb.save(HERE / "budget.xlsx")


def small_xls():
    book = xlwt.Workbook()
    sheet = book.add_sheet("Hoja1")
    dates = xlwt.easyxf(num_format_str="YYYY-MM-DD")
    for j, name in enumerate(["client_id", "fecha", "importe"]):
        sheet.write(0, j, name)
    for i, (client, date, amount, *_rest) in enumerate(ROWS, start=1):
        sheet.write(i, 0, client)
        sheet.write(i, 1, date, dates)
        sheet.write(i, 2, amount)
    book.save(str(HERE / "small.xls"))


def small_ods():
    pd.DataFrame({"client_id": ["CLI0001", "CLI0002"], "importe": [1234.5, 3]}).to_excel(
        HERE / "small.ods", index=False, engine="odf", sheet_name="Hoja1")


if __name__ == "__main__":
    budget_xlsx()
    small_xls()
    small_ods()
    print("written to", HERE)
