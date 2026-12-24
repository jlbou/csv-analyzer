"""Files as Spanish banks, shops and accounting programs export them."""
import pandas as pd
import pytest

from csv_analyzer.utils.loader import CSVLoadError, ReadOptions, load_csv
from csv_analyzer.utils.types import ColumnType as T
from csv_analyzer.utils.types import infer_column_type, to_datetime, to_number

BANK = """Cuenta;ES00 0000 0000
Titular;Botiga SL

Fecha;Concepto;Importe;Saldo
02/11/2026;Compra;-45,30;1.254,70
03/11/2026;Nómina;1.850,00;3.104,70
05/11/2026;Luz;-78,12;3.026,58
"""


def text(*values):
    return pd.Series(values, dtype="string")


def test_a_bank_statement_is_read_from_its_header():
    loaded = load_csv(BANK.encode("cp1252"))
    assert loaded.separator == ";" and loaded.header_row == 4
    assert list(loaded.df.columns) == ["Fecha", "Concepto", "Importe", "Saldo"] and len(loaded.df) == 3


def test_a_title_that_excel_pads_with_separators_is_not_the_header():
    loaded = load_csv(b"Ventas 2026;;;\n;;;\nid;ciudad;importe;2025\n1;Vigo;3,5;1\n2;Lugo;4;2\n")
    assert loaded.header_row == 3 and list(loaded.df.columns) == ["id", "ciudad", "importe", "2025"]


@pytest.mark.parametrize("csv", [
    "a,b,c\n1,2,3\n4,5,6\n",                       # an ordinary file
    ",x,y\n0,1,2\n1,3,4\n",                         # a data frame's index has no name
    "x\n1,5\n2,6\n",                               # names one column short, as R writes them
    "comment\nhello, world\nfoo, bar\n",           # commas in a single column of text
    "note\n1,2,3\n4,5,6\n",                         # nothing below looks like a header
    "\nname,city,age\nAna,Vigo,3\nPau,Lugo,4\n",   # an empty first line
])
def test_other_files_keep_their_first_line_as_header(csv):
    try:
        assert load_csv(csv.encode()).header_row == 1
    except CSVLoadError:
        pass  # as before: refused, not read from the wrong line


def test_the_person_s_header_row_wins():
    assert load_csv(BANK.encode(), options=ReadOptions(header_row=5, separator=";")).header_row == 5


def test_a_line_with_too_many_values_is_named():
    with pytest.raises(CSVLoadError, match="Line 3 has 4 values and the lines above it have 3"):
        load_csv(b"id,address,city\n1,Mayor 3,Madrid\n2,Diagonal 100, 2,Barcelona\n")


@pytest.mark.parametrize("written, value", [
    ("49,90 EUR", 49.9), ("EUR 49,90", 49.9), ("20 euros", 20), ("-3,50 eur", -3.5), ("$100 MXN", 100),
    ("(100,00)", -100), ("(1.234,50 €)", -1234.5), ("300,00-", -300), ("300,00- EUR", -300), ("(5%)", -5),
    ("\u22121.200,50", -1200.5), ("\u20135", -5)])
def test_ways_of_writing_an_amount(written, value):
    assert to_number(text(written, "1,5"))[0] == value


@pytest.mark.parametrize("written", ["A-100", "10-20", "12 EURO3", "(a)", "5 kg", "100-B"])
def test_what_is_not_an_amount(written):
    assert to_number(text(written)).isna().all()


def test_a_column_that_mixes_currencies_is_not_added_up():
    assert infer_column_type(text("10 EUR", "20 USD", "5 €")) is T.CATEGORICAL
    assert infer_column_type(text("10 €", "$20", "5 €")) is T.CATEGORICAL
    assert infer_column_type(text("10 EUR", "20 €", "5 euros", "7")) is T.NUMERIC
    assert infer_column_type(text("$10 MXN", "$20 MXN", "$5 MXN")) is T.NUMERIC


@pytest.mark.parametrize("written, day", [
    ("3 ene 2026", "2026-01-03"), ("19 sept. 2026", "2026-09-19"), ("4 de diciembre de 2026", "2026-12-04"),
    ("1 d'abril de 2026", "2026-04-01"), ("3 de març del 2026", "2026-03-03"), ("05-Aug-26", "2026-08-05"),
    ("Dec 28, 2026", "2026-12-28"), ("July 4th, 1999", "1999-07-04"), ("3 ene 2026 9:05", "2026-01-03 09:05"),
    ("3 ene 2026 9:05:07", "2026-01-03 09:05:07")])
def test_months_written_out(written, day):
    assert to_datetime(text(written))[0] == pd.Timestamp(day)


@pytest.mark.parametrize("written", ["31 feb 2026", "3 foo 2026", "enero 2026", "12 monos 2026"])
def test_what_is_not_a_date(written):
    assert to_datetime(text(written)).isna().all()
