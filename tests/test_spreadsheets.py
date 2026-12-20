"""Excel (.xlsx, .xls) and OpenDocument (.ods) spreadsheets: reading, finding the table
below a title, switching sheets in the analyzer, and the command line.

The files in tests/data are written by tests/data/make_spreadsheets.py.
"""
import gzip
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from csv_analyzer.cli import main
from csv_analyzer.i18n import using_language
from csv_analyzer.utils.loader import CSVLoadError, _sheet_table, file_stem, load_csv
from csv_analyzer.utils.types import ColumnType, infer_column_types
from csv_analyzer.web.app import create_app
from csv_analyzer.web.store import AnalysisStore

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_web import wait_done  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"
BUDGET = DATA / "budget.xlsx"


# --------------------------------------------------------------------------- reading

def test_the_table_is_found_below_the_title():
    loaded = load_csv(BUDGET)
    assert loaded.is_spreadsheet and loaded.sheet == "Ventas 2026" and loaded.header_row == 3
    assert list(loaded.df.columns) == ["client_id", "fecha", "importe", "codigo_postal", "activo"]  # empty column gone
    first = loaded.df.iloc[0].tolist()
    assert first == ["CLI0001", "2023-09-08", "1234.5", "08001", "TRUE"]       # as text, leading zero kept
    assert loaded.df.iloc[1].tolist()[1:3] == ["2023-09-09 14:30:00", "0.3"]    # no binary noise
    assert loaded.df.iloc[2, 2] == "3" and loaded.df.iloc[2, 3] is None          # 3.0 shows as 3; empty is None
    assert loaded.encoding is None and loaded.separator is None


def test_only_sheets_with_data_are_offered_and_any_can_be_read():
    loaded = load_csv(BUDGET)
    assert list(loaded.sheets) == ["Ventas 2026", "Gastos"]                    # "Notas" is empty
    gastos = load_csv(BUDGET, sheet="Gastos")
    assert gastos.sheet == "Gastos" and gastos.header_row == 1
    assert gastos.df.to_dict("list") == {"concepto": ["Servidor", "Dominio"], "euros": ["4.5", "12"]}


def test_an_unknown_sheet_names_the_ones_there_are():
    with pytest.raises(CSVLoadError, match="Gastos"):
        load_csv(BUDGET, sheet="Resumen")


@pytest.mark.parametrize("name", ["small.xls", "small.ods"])
def test_old_excel_and_opendocument_files_are_read(name):
    loaded = load_csv(DATA / name)
    assert loaded.sheet == "Hoja1" and loaded.header_row == 1
    assert loaded.df.iloc[0]["client_id"] == "CLI0001" and loaded.df.iloc[0]["importe"] == "1234.5"


def test_types_come_out_as_for_the_same_table_as_csv():
    sheet = load_csv(BUDGET).df
    as_csv = load_csv(sheet.to_csv(index=False).encode()).df
    assert infer_column_types(sheet) == infer_column_types(as_csv)
    assert infer_column_types(sheet)["fecha"] is ColumnType.DATETIME
    assert infer_column_types(sheet)["importe"] is ColumnType.NUMERIC


def test_a_spreadsheet_the_browser_compressed_is_read():
    assert load_csv(gzip.compress(BUDGET.read_bytes())).sheet == "Ventas 2026"


def test_what_the_file_is_comes_from_its_bytes_not_its_name(tmp_path):
    renamed = tmp_path / "budget.csv"
    renamed.write_bytes(BUDGET.read_bytes())
    assert load_csv(renamed).is_spreadsheet


def test_a_damaged_spreadsheet_says_so():
    with pytest.raises(CSVLoadError, match="password"):
        load_csv(b"PK\x03\x04" + b"not really a zip" * 10)
    with using_language("es"), pytest.raises(CSVLoadError, match="contraseña"):
        load_csv(b"PK\x03\x04" + b"not really a zip" * 10)


def test_a_small_file_that_unpacks_to_too_much_is_refused_before_reading():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * 200_000)   # compresses to a few hundred bytes
    raw = buffer.getvalue()
    assert len(raw) < 5_000
    with pytest.raises(CSVLoadError, match="larger|MB"):
        load_csv(raw, max_bytes=10_000)


@pytest.mark.parametrize("rows, header", [
    ([["Informe"], [], ["a", "b", "c"], ["1", "2", "3"]], 2),                        # title, blank row
    ([["Fecha:", "2026-01-01"], ["a", "b", "c", "d", "e"], ["1", "2", "3", "4", "5"]], 1),  # a note in two cells
    ([["a", "b", "", "d"], ["1", "2", "3", "4"]], 0),                                # a header with a gap
    ([["Nombres"], ["Ana"], ["Joan"]], 0),                                           # one column
])
def test_the_header_is_the_first_row_as_wide_as_the_table(rows, header):
    table = _sheet_table(rows, (0, 0))
    assert table.header_row == header + 1


def test_names_missing_or_repeated_are_made_unique():
    table = _sheet_table([["id", "", "id"], ["1", "2", "3"]], (0, 0))
    assert list(table.df.columns) == ["id", "Unnamed: 1", "id.1"]


def test_a_sheet_with_only_a_header_has_no_table():
    assert _sheet_table([["a", "b"]], (0, 0)) is None


def test_the_row_number_counts_from_where_the_sheet_starts():
    # calamine starts at the first used cell: a table at row 5 is row 5, not row 1.
    assert _sheet_table([["a", "b"], ["1", "2"]], (4, 2)).header_row == 5


def test_file_stems_lose_every_known_extension():
    assert [file_stem(n) for n in ("Ventas.xlsx", "old.XLS", "x.ods", "data.csv.gz", "a.b.csv")] == \
        ["Ventas", "old", "x", "data", "a.b"]


# --------------------------------------------------------------------------- analyzer

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("USAGE_LOG", str(tmp_path / "usage.jsonl"))
    with TestClient(create_app(AnalysisStore(tmp_path / "analyses")), follow_redirects=False) as c:
        yield c


def upload(client, path=BUDGET, prefix="/app"):
    response = client.post(f"{prefix}/analyses", files={"file": (path.name, path.read_bytes(), "application/octet-stream")})
    assert response.status_code == 303, response.text
    location = response.headers["location"]
    assert wait_done(client, location).headers["X-Analysis-Status"] == "done"
    return location


def test_an_uploaded_workbook_says_which_sheet_and_offers_the_others(client):
    page = client.get(upload(client)).text
    assert "Sheet “Ventas 2026”, header on row 3." in page
    assert '<select id="sheet" name="sheet">' in page and "<option>Gastos</option>" in page
    assert "<option selected>Ventas 2026</option>" in page
    assert "Notas" not in page and "Separator" not in page


def test_another_sheet_is_a_new_analysis_of_the_same_file(client):
    location = upload(client)
    switched = client.post(f"{location}/sheet", data={"sheet": "Gastos"})
    assert switched.status_code == 303
    new_location = switched.headers["location"]
    assert new_location != location
    assert wait_done(client, new_location).headers["X-Analysis-Status"] == "done"
    page = client.get(new_location).text
    assert "Sheet “Gastos”, header on row 1." in page and "concepto" in page
    # Both pages keep working, and the new one can switch back.
    assert "Ventas 2026" in client.get(location).text
    back = client.post(f"{new_location}/sheet", data={"sheet": "Ventas 2026"})
    assert wait_done(client, back.headers["location"]).headers["X-Analysis-Status"] == "done"


def test_the_file_is_kept_with_its_sheets_and_travels_to_another_sheet(client, tmp_path):
    location = upload(client)
    folder = tmp_path / "analyses" / location.rsplit("/", 1)[1]
    assert (folder / "upload.bin").read_bytes() == BUDGET.read_bytes()  # to read it again with other choices
    assert sorted(p.name for p in (folder / "sheets").iterdir()) == ["0.parquet", "1.parquet"]
    switched = client.post(f"{location}/sheet", data={"sheet": "Gastos"}).headers["location"]
    wait_done(client, switched)
    assert (tmp_path / "analyses" / switched.rsplit("/", 1)[1] / "upload.bin").exists()


def test_an_unknown_sheet_or_analysis_finds_nothing(client):
    location = upload(client)
    assert client.post(f"{location}/sheet", data={"sheet": "Resumen"}).status_code == 404
    assert client.post("/app/a/" + "x" * 22 + "/sheet", data={"sheet": "Gastos"}).status_code == 404


def test_switching_sheets_is_not_counted_as_an_upload(client, tmp_path):
    location = upload(client)
    switched = client.post(f"{location}/sheet", data={"sheet": "Gastos"}).headers["location"]
    wait_done(client, switched)
    events = [json.loads(line)["event"] for line in (tmp_path / "usage.jsonl").read_text().splitlines()]
    assert events.count("upload") == 1


def test_the_report_of_one_sheet_says_which(client):
    location = upload(client)
    response = client.get(f"{location}/report")
    assert "budget_Ventas%202026_report.html" in response.headers["content-disposition"]
    assert "budget.xlsx (Ventas 2026)" in response.text


def test_a_single_sheet_file_keeps_plain_names(client):
    location = upload(client, DATA / "small.xls")
    page = client.get(location).text
    assert "Sheet “Hoja1”, header on row 1." in page and 'name="sheet"' not in page    # nothing to switch to
    assert "small_report.html" in client.get(f"{location}/report").headers["content-disposition"]


def test_the_sheet_line_is_in_spanish_on_the_spanish_tool(client):
    page = client.get(upload(client, prefix="/es/app")).text
    assert "Hoja “Ventas 2026”, cabecera en la fila 3." in page and "Analizar esta hoja" in page


def test_the_file_pickers_accept_spreadsheets(client):
    assert ".xlsx,.xls,.ods" in client.get("/app/").text


# --------------------------------------------------------------------------- command line

def test_report_of_a_workbook_picks_the_first_sheet_and_names_the_others(tmp_path, capsys):
    out = tmp_path / "r.html"
    assert main(["report", str(BUDGET), "-o", str(out)]) == 0
    err = capsys.readouterr().err
    assert "sheet 'Ventas 2026', header on row 3" in err and "other sheets with data: Gastos" in err
    assert "budget.xlsx (Ventas 2026)" in out.read_text(encoding="utf-8")


def test_report_of_another_sheet(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["report", str(BUDGET), "--sheet", "Gastos"]) == 0
    assert (tmp_path / "budget_Gastos_report.html").exists()
    assert main(["report", str(BUDGET), "--sheet", "Resumen"]) == 1
    assert "Gastos" in capsys.readouterr().err
