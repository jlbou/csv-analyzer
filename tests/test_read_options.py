"""When a guess is wrong: reading the same file again with the separator, encoding, header row
or decimal separator the person chooses (the page's "Doesn't look right?", the command line's
--sep, --encoding, --header-row and --decimal)."""
import io
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from csv_analyzer.cli import main
from csv_analyzer.utils.loader import CSVLoadError, ReadOptions, load_csv
from csv_analyzer.utils.types import ColumnType, apply_types, infer_column_types, to_number
from csv_analyzer.web.app import create_app
from csv_analyzer.web.store import AnalysisStore
from csv_analyzer.web.views import read_options_from

sys.path.insert(0, str(Path(__file__).parent))
from test_web import wait_done  # noqa: E402

DATA = Path(__file__).parent / "data"
BUDGET = DATA / "budget.xlsx"

# Two lines of notes above the header, a comma inside every value and semicolons between them:
# the sniffer, shown the notes, takes the comma.
NOTES_CSV = ("Export from the shop, 21/12/2026\nAmounts in euros, VAT included\n"
             "product;price;units\n" + "".join(f"p{i};{i},{i % 10}00;{i}\n" for i in range(1, 30)))


# --------------------------------------------------------------------------- reading

def test_the_header_row_skips_the_lines_above_it():
    loaded = load_csv(NOTES_CSV.encode(), options=ReadOptions(header_row=3))
    assert list(loaded.df.columns) == ["product", "price", "units"]
    assert loaded.separator == ";" and loaded.header_row == 3 and len(loaded.df) == 29


def test_a_chosen_separator_is_used_as_it_is():
    data = "a|b\n1,5|2\n3,5|4\n".encode()
    assert list(load_csv(data, options=ReadOptions(separator="|")).df.columns) == ["a", "b"]
    assert list(load_csv(data, options=ReadOptions(separator=",")).df.columns) == ["a|b"]


def test_a_chosen_encoding_reads_what_detection_would_get_wrong():
    data = "nombre;año\nPeña;2026\n".encode("utf-16")
    assert list(load_csv(data, options=ReadOptions(encoding="utf-16")).df.columns) == ["nombre", "año"]


def test_an_encoding_that_cant_read_the_file_says_so():
    data = "nombre\n\x81\x8d\n".encode("latin-1")   # bytes Windows-1252 leaves undefined
    with pytest.raises(CSVLoadError, match="can't be read as cp1252"):
        load_csv(data, options=ReadOptions(encoding="cp1252"))


def test_a_spreadsheet_header_row_is_the_row_number_it_shows():
    loaded = load_csv(BUDGET, options=ReadOptions(header_row=3))
    assert loaded.header_row == 3 and loaded.sheet == "Ventas 2026"
    assert load_csv(BUDGET).df.equals(loaded.df)                 # the same as found on its own
    lower = load_csv(BUDGET, options=ReadOptions(header_row=4))  # the first data row as header
    assert lower.header_row == 4 and len(lower.df) == len(loaded.df) - 1


def test_a_header_row_with_nothing_below_it_says_so():
    with pytest.raises(CSVLoadError, match="no data rows below row 500"):
        load_csv(BUDGET, options=ReadOptions(header_row=500))


@pytest.mark.parametrize("bad", [dict(separator=":"), dict(encoding="utf-32"), dict(header_row=0),
                                 dict(header_row=5000), dict(decimal="'")])
def test_only_the_values_offered_are_accepted(bad):
    with pytest.raises(ValueError):
        ReadOptions(**bad)


def test_the_form_reads_into_options_and_rejects_what_it_never_sends():
    assert read_options_from({"separator": "tab", "encoding": "", "header_row": "2", "decimal": ","}) == \
        ReadOptions(separator="\t", header_row=2, decimal=",")
    assert read_options_from({}) == ReadOptions()
    assert read_options_from({"separator": "colon"}) is None
    assert read_options_from({"header_row": "two"}) is None


# --------------------------------------------------------------------------- decimal separator

def test_the_decimal_separator_decides_how_every_number_is_read():
    values = pd.Series(["1,234", "999", "1.234,5", "2.5"], dtype="string")
    assert list(to_number(values, ",").astype(object)) == [1.234, 999.0, 1234.5, pd.NA]
    assert list(to_number(values, ".").astype(object)) == [1234.0, 999.0, pd.NA, 2.5]


def test_types_follow_the_decimal_separator():
    raw = pd.DataFrame({"price": pd.array(["1,234", "999", "2,500"] * 10, dtype="string")})
    types = infer_column_types(raw, ".")
    assert types["price"] is ColumnType.NUMERIC
    df, failed = apply_types(raw, types, ".")
    assert df["price"].iloc[0] == 1234 and failed == {}


# --------------------------------------------------------------------------- the analyzer

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("USAGE_LOG", str(tmp_path / "usage.jsonl"))
    with TestClient(create_app(AnalysisStore(tmp_path / "analyses")), follow_redirects=False) as c:
        yield c


def upload(client, name, content):
    response = client.post("/app/analyses", files={"file": (name, content, "application/octet-stream")})
    location = response.headers["location"]
    assert wait_done(client, location).headers["X-Analysis-Status"] == "done"
    return location


def read_again(client, location, **fields):
    response = client.post(f"{location}/read", data=fields)
    assert response.status_code == 303, response.text
    new = response.headers["location"]
    wait_done(client, new)
    return new


def test_the_page_offers_to_read_the_file_again_with_what_was_used_chosen(client):
    page = client.get(upload(client, "notes.csv", NOTES_CSV.encode())).text
    assert "look right? Read the file again" in page
    assert '<option value="comma" selected>' in page                  # the wrong guess, shown
    assert '<option value="utf-8-sig" selected>UTF-8</option>' in page
    assert 'name="header_row" min="1" max="1000" step="1" value="1"' in page


def test_reading_again_is_a_new_analysis_and_the_old_page_stays(client):
    location = upload(client, "notes.csv", NOTES_CSV.encode())
    new = read_again(client, location, separator="semicolon", header_row="3", encoding="utf-8-sig", decimal="")
    assert new != location
    page = client.get(new).text
    assert "Separator “;”, encoding utf-8-sig. Header on row 3." in page
    assert 'id="col-name-1">price' in page and '<option value="semicolon" selected>' in page
    assert 'value="3"' in page
    assert "Export from the shop" in client.get(location).text           # still the first reading


def test_choosing_the_decimal_separator_answers_the_comma_check(client):
    location = upload(client, "notes.csv", NOTES_CSV.encode())
    fixed = read_again(client, location, separator="semicolon", header_row="3")
    page = client.get(fixed).text
    assert "if the comma separates thousands" in page and "<details class=\"read-again\" open>" in page
    thousands = read_again(client, fixed, separator="semicolon", header_row="3", decimal=".")
    page = client.get(thousands).text
    assert "if the comma separates thousands" not in page
    assert '<option value="." selected>' in page
    assert "29,900" in page                                                # max price, read as 29900


def test_a_spreadsheet_offers_only_the_header_row_and_the_decimal_separator(client):
    location = upload(client, "budget.xlsx", BUDGET.read_bytes())
    page = client.get(location).text
    assert 'name="header_row"' in page and 'name="decimal"' in page
    assert 'name="separator"' not in page and 'name="encoding"' not in page
    new = read_again(client, location, header_row="4")
    assert "Sheet “Ventas 2026”, header on row 4." in client.get(new).text


def test_a_choice_that_fails_explains_and_leads_back(client):
    location = upload(client, "notes.csv", NOTES_CSV.encode())
    new = client.post(f"{location}/read", data={"header_row": "900"}).headers["location"]
    part = wait_done(client, new)
    assert part.headers["X-Analysis-Status"] == "error"
    assert f'href="{location}"' in part.text and "Back to the file as it was" in part.text


def test_reading_again_is_not_counted_as_an_upload(client, tmp_path):
    location = upload(client, "notes.csv", NOTES_CSV.encode())
    read_again(client, location, separator="semicolon", header_row="3")
    events = [json.loads(line)["event"] for line in (tmp_path / "usage.jsonl").read_text().splitlines()]
    assert events.count("upload") == 1


def test_values_the_form_never_sends_or_an_unknown_analysis_change_nothing(client):
    location = upload(client, "notes.csv", NOTES_CSV.encode())
    assert client.post(f"{location}/read", data={"separator": "colon"}).status_code == 400
    assert client.post("/app/a/" + "x" * 22 + "/read", data={}).status_code == 404


def test_an_analysis_without_its_file_has_no_form(tmp_path):
    store = AnalysisStore(tmp_path)
    raw = pd.read_csv(io.StringIO("a,b\n1,2\n"), dtype="string")
    analysis = store.create(raw, "old.csv", "utf-8", ",")    # as analyses made before files were kept
    assert not analysis.can_reread
    assert store.reread(analysis.id, ReadOptions(separator=";")) is None


# --------------------------------------------------------------------------- command line

def test_the_command_line_takes_the_same_choices(tmp_path, monkeypatch):
    source = tmp_path / "notes.csv"
    source.write_text(NOTES_CSV, encoding="utf-8")
    err = io.StringIO()
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", err)
    out = tmp_path / "r.html"
    assert main(["report", str(source), "--sep", ";", "--header-row", "3", "--decimal", ".", "-o", str(out)]) == 0
    assert "separator ';', encoding utf-8-sig, header on row 3" in err.getvalue()
    html = out.read_text(encoding="utf-8")
    assert "if the comma separates thousands" not in html and "units" in html


def test_the_command_line_refuses_a_header_row_out_of_range(tmp_path, monkeypatch):
    source = tmp_path / "notes.csv"
    source.write_text(NOTES_CSV, encoding="utf-8")
    err = io.StringIO()
    monkeypatch.setattr(sys, "stderr", err)
    assert main(["report", str(source), "--header-row", "0"]) == 2
    assert "header row must be between 1 and 1000" in err.getvalue()
