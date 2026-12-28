"""Files as Spanish banks, shops and accounting programs export them."""
import pandas as pd
import pytest

from csv_analyzer.utils.clean import CleanOptions, clean_data
from csv_analyzer.utils.loader import CSVLoadError, ReadOptions, load_csv
from csv_analyzer.utils.quality import find_total_row, quality_report
from csv_analyzer.utils.types import ColumnType as T
from csv_analyzer.utils.types import apply_types, infer_column_type, infer_column_types, to_datetime, to_number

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


@pytest.mark.parametrize("rows", [
    "3 ene 2026;Luz;(45,30)\n4 de febrero de 2026;Venta;1.850,00 EUR\n5 mar 2026;Cuota;3,00-\n",
    "02/11/2026;Luz;-45,30\n",
    "02/11/2026;Luz, gas;-45,30\n03/11/2026;Venta;1.850,00\n",
])
def test_decimal_commas_are_not_the_separator_of_a_short_statement(rows):
    loaded = load_csv(("Cuenta;ES00\nTitular;Botiga\n\nFecha;Concepto;Importe\n" + rows).encode())
    assert loaded.separator == ";" and list(loaded.df.columns) == ["Fecha", "Concepto", "Importe"]


def test_repeated_headers_are_left_out_and_counted():
    loaded = load_csv(b"id,name,total,total\n1,Ana,10.5,1\nid,name,total,total\n2,Pau,3,2\n id,name,total,total\n3,Eva,4,3\n")
    assert loaded.repeated_headers == 2 and loaded.df["id"].tolist() == ["1", "2", "3"]
    assert infer_column_types(loaded.df)["total"] is T.NUMERIC


@pytest.mark.parametrize("csv, rows", [
    ("name\nAna\nname\nPau\n", 3),                  # one column: it could be a value
    ("id,name\n1,name\nid,Ana\n2,Pau\n", 3),         # only part of the header
    ("a,b\n1,2\n,\n3,4\n", 3),                       # an empty line of separators
])
def test_what_does_not_repeat_the_header_stays(csv, rows):
    loaded = load_csv(csv.encode())
    assert loaded.repeated_headers == 0 and len(loaded.df) == rows


def test_a_file_that_only_repeats_its_header_has_no_rows():
    with pytest.raises(CSVLoadError):
        load_csv(b"a,b\na,b\na,b\n")


def test_the_page_says_how_many_headers_were_left_out(tmp_path):
    from csv_analyzer.web.app import create_app
    from csv_analyzer.web.store import AnalysisStore
    from fastapi.testclient import TestClient
    store = AnalysisStore(tmp_path)
    analysis = store.add_upload(b"id,n\n1,2\nid,n\n2,3\nid,n\n3,4\n", "x.csv")
    store.process(analysis)
    with TestClient(create_app(store)) as client:
        assert "Se han quitado 2 líneas que repetían la cabecera." in client.get(f"/es/app/a/{analysis}").text
        assert "2 lines that repeated the header were left out." in client.get(f"/app/a/{analysis}").text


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


def issues(csv):
    raw = load_csv(csv.encode()).df
    types = infer_column_types(raw)
    report = quality_report(apply_types(raw, types)[0], types)
    return dict(zip(report["column"], report["issues"]))


INVOICES = "invoice;client;total\nF1;Ana;10,50\nF2;Pau;20,00\nF3;Eva;5,25\nF4;Jon;4,25\n"


def test_a_total_row_is_pointed_out():
    assert "“TOTAL” looks like the total" in issues(INVOICES + "TOTAL;;40,00\n")["invoice"]
    assert "“Total general:”" in issues(INVOICES + ";Total general:;39,00\n")["client"]  # even if it doesn't add up
    first = "zone,people\nTotal,100\nA,10\nB,20\nC,30\nD,40\n"
    assert "“Total”" in issues(first)["zone"]


def test_a_total_whose_label_was_lost_is_pointed_out():
    rows = "".join(f"{i},{i * 1.5},x{i % 3}\n" for i in range(1, 41))
    assert "sum of all the others" in issues("n,amount,kind\n" + rows + "SUMA,1230,\n")["amount"]


@pytest.mark.parametrize("csv", [
    INVOICES,
    "station,litres\nRepsol,10\nTotal,25\nCepsa,30\nShell,41\nBP,7\n",       # a brand
    "kind,n\ntotal,1\npartial,2\ntotal,3\npartial,4\ntotal,10\n",            # a category
    "a,b\n1,2\n2,\n3,5\n",                                                     # too few to tell
])
def test_what_is_not_a_total(csv):
    assert not any("total of" in i or "sum of" in i for i in issues(csv).values())


def test_a_value_written_in_several_ways_is_pointed_out():
    found = issues("city,n\n" + "Barcelona,1\nBarcelona,2\nbarcelona,3\nMADRID,4\nMadrid,5\nMadrid,6\nLeón,7\nLeon,8\nVigo,9\n")
    assert "different ways: “Barcelona” / “barcelona”, “Madrid” / “MADRID”, “León” / “Leon”" in found["city"]
    assert "city" not in issues("city,n\nCataño,1\nCatano,2\nVigo,3\n")


def test_people_with_similar_names_are_not_one_value():
    names = [f"Name{i}" for i in range(60)] + ["José", "Jose"]
    assert "name" not in issues("name,n\n" + "".join(f"{name},{i % 7}\n" for i, name in enumerate(names * 2)))


# ---- corrections that are only made if asked for

def cleaned(csv, **options):
    raw = load_csv(csv.encode()).df
    types = infer_column_types(raw)
    out, summary = clean_data(raw, apply_types(raw, types)[0], types, CleanOptions(**options))
    return out, summary


def test_the_total_row_is_removed_only_if_asked():
    csv = INVOICES + "TOTAL;;40,00\n"
    assert len(cleaned(csv)[0]) == 5
    out, summary = cleaned(csv, total_row=True)
    assert out["invoice"].tolist() == ["F1", "F2", "F3", "F4"] and summary.total_rows == 1
    out, summary = cleaned(INVOICES, total_row=True)
    assert len(out) == 4 and summary.total_rows == 0


def test_each_value_is_written_one_way_only_if_asked():
    csv = "city,n\nBarcelona,1\nBarcelona,2\nbarcelona ,3\nVigo,5\n"
    assert "barcelona" in cleaned(csv)[0]["city"].tolist()
    out, summary = cleaned(csv, spelling=True)
    assert out["city"].tolist() == ["Barcelona"] * 3 + ["Vigo"] and summary.respelled == 1
    # rows that were only different in that are duplicates now
    assert len(cleaned("city,n\nVigo,1\nVigo,2\nvigo,1\n", spelling=True)[0]) == 2


def test_the_page_offers_them_unticked_and_the_download_obeys(tmp_path):
    from csv_analyzer.web.app import create_app
    from csv_analyzer.web.store import AnalysisStore
    from fastapi.testclient import TestClient
    store = AnalysisStore(tmp_path)
    analysis = store.add_upload(b"city,n\nVigo,1\nVigo,2\nvigo,3\nLugo,4\nTotal,10\n", "x.csv")
    store.process(analysis)
    with TestClient(create_app(store)) as client:
        page = client.get(f"/es/app/a/{analysis}").text
        assert '<input type="checkbox" name="total_row" value="1"> Quitar la fila «Total»' in page
        assert "«vigo» → «Vigo»" in page
        link = f"/app/a/{analysis}/clean?sent=1&types=1&blanks=1"
        assert "Total" in client.get(link).text and "vigo" in client.get(link).text
        both = client.get(link + "&total_row=1&spelling=1").text
        assert "Total" not in both and "vigo" not in both


# ---- files that were read wrongly

@pytest.mark.parametrize("name, values", [
    ("Teléfono", ("612 345 678", "699112233")), ("telefono", ("612345678", "655443322")),
    ("contacto", ("+34 612 345 678", "+34 699 112 233")), ("Código", ("1001", "1002"))])
def test_phones_and_codes_are_not_quantities(name, values):
    assert infer_column_type(text(*values), name) is T.CATEGORICAL


def test_a_signed_quantity_is_still_a_number():
    assert infer_column_type(text("+5", "-3", "+12.5"), "change") is T.NUMERIC


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-be"])
def test_excel_unicode_text_is_read(encoding):
    data = "Ciudad\tVentas\nMálaga\t1.200,50\nÁvila\t300,10\n".encode(encoding)
    loaded = load_csv(data if encoding == "utf-16" else b"\xfe\xff" + data)
    assert loaded.separator == "\t" and loaded.encoding == "utf-16"
    assert loaded.df["Ciudad"].tolist() == ["Málaga", "Ávila"]


def test_separators_left_below_the_table_are_not_rows():
    assert len(load_csv(b"id,name,\n1,Ana,\n2,,\n,,\n,,\n").df) == 2


def test_a_web_page_with_a_spreadsheet_s_name_is_explained():
    with pytest.raises(CSVLoadError, match="web page"):
        load_csv(b"\n<html><body><table><tr><td>1</td></tr></table></body></html>")


@pytest.mark.parametrize("dates", [("03/11/2026", "04/11/2026", "16/11/2026"), ("1", "2", "3")])
def test_a_total_below_dates_or_numbers_does_not_make_them_text(dates, tmp_path):
    from csv_analyzer.web.store import AnalysisStore
    csv = "day;amount\n" + "".join(f"{d};{n},50\n" for n, d in enumerate(dates)) + "TOTAL;4,50\n"
    assert "“TOTAL” looks like the total" in issues(csv)["day"]
    raw = load_csv(csv.encode()).df
    assert infer_column_types(raw)["day"] is (T.DATETIME if "/" in dates[0] else T.NUMERIC)
    out, summary = cleaned(csv, total_row=True)
    assert len(out) == 3 and summary.total_rows == 1
    assert cleaned(csv)[0]["day"].iloc[-1] == "TOTAL"  # nothing is lost if it stays
    # and it is still known after the table has been to disk and back, as the page keeps it
    store = AnalysisStore(tmp_path)
    analysis = store.add_upload(csv.encode(), "x.csv")
    store.process(analysis)
    kept = store.get(analysis)
    assert find_total_row(kept.df, kept.types)[2] == "TOTAL"


# ---- two styles in one column

@pytest.mark.parametrize("values, numbers", [
    (("1.234,50", "45.5", "980,00", "12"), [1234.5, 45.5, 980, 12]),
    (("45.5", "7.25", "3.10", "1.234,50"), [45.5, 7.25, 3.1, 1234.5]),
    (("1,234.50", "2,500.75", "980,5"), [1234.5, 2500.75, 980.5]),
])
def test_decimals_with_comma_and_with_point_are_both_read(values, numbers):
    assert to_number(text(*values)).tolist() == numbers
    csv = "n;x\n" + "".join(f"{v};a\n" for v in values)
    assert infer_column_types(load_csv(csv.encode()).df)["n"] is T.NUMERIC
    assert "each was read its own way" in issues(csv)["n"]


def test_a_value_that_could_be_either_leaves_the_column_as_text_and_it_is_said():
    csv = "n;x\n" + "".join(f"{v};a\n" for v in ("1.234,50", "45.5", "1.234", "980,00", "7.5"))
    assert infer_column_types(load_csv(csv.encode()).df)["n"] is T.CATEGORICAL
    assert "kept as text because “1.234” could be either" in issues(csv)["n"]
    assert cleaned(csv)[0]["n"].tolist() == ["1.234,50", "45.5", "1.234", "980,00", "7.5"]


@pytest.mark.parametrize("values", [("45.5", "7.25"), ("1.234,5", "2,5"), ("1.234", "2.500"), ("v1.2", "3,4"), ("1.2.3", "4,5")])
def test_a_column_with_one_style_or_none_is_not_called_mixed(values):
    csv = "n;x\n" + "".join(f"{v};a\n" for v in values * 3)
    assert "point" not in issues(csv).get("n", "")


def test_a_chosen_decimal_separator_is_kept_to():
    assert to_number(text("1.234,50", "45.5"), ",").isna().tolist() == [False, True]


def test_excel_dates_next_to_dates_typed_as_text():
    for values in (("25/12/2026", "2026-12-27", "26/12/2026"), ("2026-12-25", "2026-12-27", "26/12/2026")):
        assert to_datetime(text(*values)).notna().all()
    assert to_datetime(text("25/12/2026", "2026-12-27"))[1] == pd.Timestamp("2026-12-27")
    assert to_datetime(text("13/01/2026", "14/01/2026", "Vigo")).isna().tolist() == [False, False, True]


# ---- every line inside quotes

def test_a_file_with_every_line_quoted_is_unwrapped():
    loaded = load_csv(b'"id;""name"";amount"\n"1;""Ana"";3,5"\n"2;""Pau; Eva"";4,2"\n')
    assert list(loaded.df.columns) == ["id", "name", "amount"] and loaded.separator == ";"
    assert loaded.df["name"].tolist() == ["Ana", "Pau; Eva"]


@pytest.mark.parametrize("csv", ['"comment"\n"hello, world"\n"one, two, three"\n', '"city"\n"Vigo"\n"Lugo"\n'])
def test_a_quoted_column_of_text_is_left_alone(csv):
    assert load_csv(csv.encode()).df.shape == (2, 1)
