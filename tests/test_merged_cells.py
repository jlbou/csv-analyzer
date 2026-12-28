"""Merged cells in spreadsheets."""
import io

import xlsxwriter
from xlsxwriter.utility import xl_cell_to_rowcol

from csv_analyzer.utils.loader import ReadOptions, load_csv


def book(rows, *merged, at=(0, 0)):
    """An .xlsx with these rows, from the cell at (row, column), and these areas merged."""
    out = io.BytesIO()
    b = xlsxwriter.Workbook(out, {"in_memory": True})
    sheet = b.add_worksheet()
    for r, row in enumerate(rows, start=at[0]):
        for c, value in enumerate(row, start=at[1]):
            if value is not None:
                sheet.write(r, c, value)
    for area in merged:
        first, last = area.split(":")
        r, c = xl_cell_to_rowcol(first)
        sheet.merge_range(area, rows[r - at[0]][c - at[1]])
    b.close()
    return out.getvalue()


def test_a_merged_label_names_all_its_rows():
    loaded = load_csv(book([["zone", "month", "n"], ["North", "Jan", 1], [None, "Feb", 2], [None, "Mar", 3], ["South", "Jan", 4]],
                           "A2:A4"))
    assert loaded.df["zone"].tolist() == ["North", "North", "North", "South"] and loaded.merged_filled == 2


def test_a_merged_amount_is_not_counted_twice():
    loaded = load_csv(book([["item", "total"], ["a", 100], ["b", None], ["c", 5]], "B2:B3"))
    assert loaded.df["total"].tolist() == ["100", None, "5"] and loaded.merged_filled == 0


def test_empty_cells_that_are_not_merged_stay_empty():
    loaded = load_csv(book([["zone", "n"], ["North", 1], [None, 2], ["South", 3]]))
    assert loaded.df["zone"].isna().sum() == 1 and loaded.merged_filled == 0


def test_groups_above_repeated_names():
    rows = [[None, 2025, None, 2026, None], ["product", "units", "amount", "units", "amount"], ["shirt", 3, 30.5, 4, 41], ["cap", 7, 70, 9, 92]]
    loaded = load_csv(book(rows, "B1:C1", "D1:E1"))
    assert list(loaded.df.columns) == ["product", "2025 units", "2025 amount", "2026 units", "2026 amount"]
    assert loaded.header_row == 2 and len(loaded.df) == 2


def test_a_header_of_two_rows_with_the_first_name_merged_down():
    rows = [["product", 2025, None, 2026, None], [None, "units", "amount", "units", "amount"], ["shirt", 3, 30.5, 4, 41], ["cap", 7, 70, 9, 92]]
    loaded = load_csv(book(rows, "A1:A2", "B1:C1", "D1:E1"))
    assert list(loaded.df.columns) == ["product", "2025 units", "2025 amount", "2026 units", "2026 amount"]
    assert loaded.df["product"].tolist() == ["shirt", "cap"] and loaded.merged_filled == 0


def test_a_title_above_the_table_names_nothing():
    rows = [["Sales 2026", None, None], ["id", "n", "n"], [1, 2, 3], [2, 3, 4]]
    assert list(load_csv(book(rows, "A1:C1")).df.columns) == ["id", "n", "n.1"]


def test_a_table_that_starts_further_in():
    loaded = load_csv(book([["zone", "n"], ["North", 1], [None, 2]], "C5:C6", at=(3, 2)))
    assert loaded.df["zone"].tolist() == ["North", "North"]


def test_the_header_row_the_person_chose():
    rows = [["notes", None], ["zone", "n"], ["North", 1], [None, 2]]
    loaded = load_csv(book(rows, "A3:A4"), options=ReadOptions(header_row=2))
    assert loaded.df["zone"].tolist() == ["North", "North"]
