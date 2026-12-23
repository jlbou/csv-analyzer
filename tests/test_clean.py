"""The clean download: what the analysis found, fixed, and no value the file had lost."""
import io
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from csv_analyzer.cli import main
from csv_analyzer.utils.clean import CleanOptions, clean_data, to_csv_bytes
from csv_analyzer.utils.loader import load_csv
from csv_analyzer.utils.types import ColumnType as T, apply_types
from csv_analyzer.web.app import create_app
from csv_analyzer.web.store import AnalysisStore

sys.path.insert(0, str(Path(__file__).parent))
from test_web import wait_done  # noqa: E402

MESSY = ("id;amount;when;active;city;empty;postal_code\n"
         "1; 1.234,50 € ;21/12/2026;Sí;  Barcelona ;;08001\n"
         "2;-;22/12/2026;No;Girona;;17001\n"
         "3;abc;23/12/2026;sí;Lleida;;25001\n"
         "1; 1.234,50 € ;21/12/2026;Sí;  Barcelona ;;08001\n"
         "4;12;?;no;Tarragona;;43001\n")
TYPES = {"id": T.IDENTIFIER, "amount": T.NUMERIC, "when": T.DATETIME, "active": T.CATEGORICAL,
         "city": T.CATEGORICAL, "empty": T.CATEGORICAL, "postal_code": T.CATEGORICAL}


def cleaned(options=CleanOptions(), types=TYPES, csv=MESSY):
    raw = load_csv(csv.encode()).df
    typed, _ = apply_types(raw, types)
    return clean_data(raw, typed, types, options)


def as_csv(df):
    return to_csv_bytes(df).decode("utf-8-sig")


def test_everything_ticked():
    out, summary = cleaned()
    assert as_csv(out) == ("id,amount,when,active,city,postal_code\n"
                           "1,1234.50,2026-12-21,true,Barcelona,08001\n"
                           "2,,2026-12-22,false,Girona,17001\n"
                           "3,abc,2026-12-23,true,Lleida,25001\n"
                           "4,12,,false,Tarragona,43001\n")
    assert summary.kept_as_text == {"amount": 1}           # "abc" isn't a number: kept, not lost
    assert summary.duplicate_rows == 1 and summary.empty_columns == ["empty"]
    assert summary.emptied == 2                            # "-" and "?"


def test_nothing_ticked_gives_the_file_back():
    out, summary = cleaned(CleanOptions(types=False, blanks=False, duplicates=False, empty_columns=False))
    raw = load_csv(MESSY.encode()).df
    assert (out.astype(object).fillna("") == raw.astype(object).fillna("")).all().all()
    assert summary.reformatted == summary.trimmed == summary.emptied == summary.duplicate_rows == 0


def test_each_correction_on_its_own():
    out, _ = cleaned(CleanOptions(types=False, blanks=True, duplicates=False, empty_columns=False))
    assert out["amount"].fillna("").tolist() == ["1.234,50 €", "", "abc", "1.234,50 €", "12"]
    assert list(out["city"])[0] == "Barcelona" and "empty" in out.columns and len(out) == 5
    out, _ = cleaned(CleanOptions(types=True, blanks=False, duplicates=False, empty_columns=False))
    assert out["amount"].tolist()[:3] == ["1234.50", "-", "abc"]   # "-" isn't a number: kept without "blanks"
    assert list(out["city"])[0] == "  Barcelona "


def test_codes_with_leading_zeros_and_identifiers_are_never_touched():
    out, _ = cleaned()
    assert list(out["postal_code"]) == ["08001", "17001", "25001", "43001"]


@pytest.mark.parametrize("value, written", [("1.000", "1.000"), ("0", "0"), ("007", "7"), ("-0,50", "-0.50"),
                                            ("11,10", "11.10"), ("980,00 €", "980.00"), ("95,0%", "95.0"), (".5", "0.5"),
                                            ("0.30000000000000004", "0.3"), ("-2,5", "-2.5"),
                                            ("1e-7", "0.0000001"), ("12345678901234567", "12345678901234567")])
def test_numbers_are_written_as_they_would_be_typed(value, written):
    out, _ = cleaned(types={"x": T.NUMERIC, "y": T.NUMERIC}, csv=f"x;y\n{value};1\n")
    assert out["x"].iloc[0] == written


def test_dates_keep_the_time_only_when_there_is_one():
    out, _ = cleaned(types={"d": T.DATETIME}, csv="d\n2026-12-21 10:30\n2026-12-22\n")
    assert list(out["d"]) == ["2026-12-21 10:30:00", "2026-12-22 00:00:00"]


def test_a_yes_no_column_needs_both_answers_to_become_true_false():
    out, _ = cleaned(CleanOptions(duplicates=False), types={"a": T.CATEGORICAL}, csv="a\nno\nN\nno\n")
    assert list(out["a"]) == ["no", "N", "no"]   # only "no": maybe a name, maybe Norway


def test_the_csv_opens_with_accents_in_excel():
    body = to_csv_bytes(pd.DataFrame({"ciudad": ["Lleida", "A Coruña"]}))
    assert body.startswith("\ufeff".encode()) and "Coruña".encode() in body


# --------------------------------------------------------------------------- the analyzer

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("USAGE_LOG", str(tmp_path / "usage.jsonl"))
    with TestClient(create_app(AnalysisStore(tmp_path / "analyses")), follow_redirects=False) as c:
        yield c


def upload(client, name="sales.csv", content=None):
    content = content or ("product;price;sold;empty\n" + "".join(
        f"p{i % 7}; {i}.5 ;2026-{i % 12 + 1:02d}-01;\n" for i in range(40)) + "p0; 0.5 ;2026-01-01;\n").encode()
    location = client.post("/app/analyses", files={"file": (name, content, "text/csv")}).headers["location"]
    assert wait_done(client, location).headers["X-Analysis-Status"] == "done"
    return location


def test_the_page_offers_the_clean_download_with_the_counts(client):
    page = client.get(upload(client)).text
    assert "Download the data, cleaned" in page
    assert "Remove the duplicated row, keeping the first" in page
    assert "Remove the empty column" in page
    assert page.count('type="checkbox"') == 4


def test_the_download_is_a_clean_csv_named_after_the_file(client, tmp_path):
    location = upload(client)
    response = client.get(f"{location}/clean")
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert 'filename="sales_clean.csv"' in response.headers["content-disposition"]
    text = response.content.decode("utf-8-sig")
    assert text.splitlines()[0] == "product,price,sold" and len(text.splitlines()) == 41
    assert "p0,0.5,2026-01-01" in text
    events = [json.loads(line)["event"] for line in (tmp_path / "usage.jsonl").read_text().splitlines()]
    assert events.count("clean") == 1


def test_unticked_boxes_are_left_alone(client):
    location = upload(client)
    text = client.get(f"{location}/clean", params={"sent": "1", "types": "1"}).content.decode("utf-8-sig")
    assert text.splitlines()[0] == "product,price,sold,empty" and len(text.splitlines()) == 42
    assert "p0, 0.5 ,2026-01-01," not in text   # types still written plainly...
    assert "p0,0.5,2026-01-01," in text          # ...but nothing removed


def test_the_download_follows_the_types_chosen_on_the_page(client):
    location = upload(client)
    client.post(f"{location}/types", data={"col_1": "categorical"})
    text = client.get(f"{location}/clean").content.decode("utf-8-sig")
    assert "p0,0.5,2026-01-01" in text            # the same, as text: only trimmed


def test_an_unknown_analysis_has_nothing_to_download(client):
    assert client.get("/app/a/" + "x" * 22 + "/clean").status_code == 404


def test_the_spanish_page_too(client):
    content = ("producto;precio\n" + "".join(f"p{i};{i},5\n" for i in range(30)) + "p1;1,5\n").encode()
    location = client.post("/es/app/analyses", files={"file": ("ventas.csv", content, "text/csv")}).headers["location"]
    wait_done(client, location)
    page = client.get(location).text
    assert "Descarga los datos limpios" in page and "Quitar la fila duplicada, dejando la primera" in page


# --------------------------------------------------------------------------- command line

def test_the_command_line_writes_the_clean_csv_and_says_what_changed(tmp_path, monkeypatch):
    source = tmp_path / "messy.csv"
    source.write_text(MESSY + "".join(f"{i};{i},5;2{i % 9 + 1}/12/2026;No;Vic;;08500\n" for i in range(5, 40)),
                      encoding="utf-8")
    err = io.StringIO()
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", err)
    monkeypatch.chdir(tmp_path)
    assert main(["clean", str(source)]) == 0
    out = (tmp_path / "messy_clean.csv").read_text(encoding="utf-8-sig")
    assert out.splitlines()[0] == "id,amount,when,active,city,postal_code"
    log = err.getvalue()
    assert "1 duplicated row removed" in log and "empty columns removed: empty" in log
    assert "amount: 1 value not read as numbers, kept as written" in log


def test_the_command_line_keeps_what_it_is_told_to(tmp_path, monkeypatch):
    source = tmp_path / "messy.csv"
    source.write_text(MESSY, encoding="utf-8")
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    out = tmp_path / "out.csv"
    assert main(["clean", str(source), "--keep-duplicates", "--keep-empty-columns", "-o", str(out)]) == 0
    text = out.read_text(encoding="utf-8-sig")
    assert text.splitlines()[0].endswith(",empty,postal_code") and len(text.splitlines()) == 6


def test_the_command_line_never_overwrites_the_original(tmp_path, monkeypatch):
    source = tmp_path / "messy.csv"
    source.write_text(MESSY, encoding="utf-8")
    err = io.StringIO()
    monkeypatch.setattr(sys, "stderr", err)
    assert main(["clean", str(source), "-o", str(source)]) == 2
    assert source.read_text(encoding="utf-8") == MESSY and "replace the original" in err.getvalue()


def test_an_amount_column_with_marks_is_cleaned_as_numbers():
    """A "?" in five rows made the whole column text, and its amounts were left as written."""
    from csv_analyzer.utils.types import infer_column_types
    raw = load_csv("city;amount\nVigo;1.234,5\nLugo;980,00\nVigo;2.150\nLeón;?\n".encode()).df
    types = infer_column_types(raw)
    out, summary = clean_data(raw, apply_types(raw, types)[0], types)
    assert as_csv(out) == "city,amount\nVigo,1234.5\nLugo,980.00\nVigo,2150\nLeón,\n"
    assert summary.emptied == 1 and summary.kept_as_text == {}


def test_empty_cells_are_not_counted_as_trimmed():
    """An empty cell is not equal to itself (NaN), so each one was reported as a trimmed value."""
    raw = load_csv(b"a,b\n1,x\n2,\n3, y\n").df
    _, summary = clean_data(raw, raw, {})
    assert summary.trimmed == 1


def test_thousands_marks_are_not_taken_for_decimals():
    raw = load_csv(b"a;b\n1.250;1,250\n2.150,50;3,400.10\n0,00;0\n").df
    types = {"a": T.NUMERIC, "b": T.NUMERIC}
    out, _ = clean_data(raw, apply_types(raw, types)[0], types)
    assert as_csv(out) == "a,b\n1250,1250\n2150.50,3400.10\n0.00,0\n"


def test_rows_that_differ_only_in_trailing_zeros_are_duplicates():
    raw = load_csv(b"city,price\nVigo,11.1\nVigo,11.10\nVigo,11.12\nLugo,10\nLugo,10.00\nLugo,100\n").df
    types = {"city": T.CATEGORICAL, "price": T.NUMERIC}
    out, summary = clean_data(raw, apply_types(raw, types)[0], types)
    assert out["price"].tolist() == ["11.1", "11.12", "10", "100"] and summary.duplicate_rows == 2
