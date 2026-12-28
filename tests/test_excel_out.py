"""The clean download as an Excel file."""
from datetime import datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from python_calamine import CalamineWorkbook

from csv_analyzer import cli
from csv_analyzer.utils import excel_out
from csv_analyzer.utils.excel_out import ExcelLimitError, fits, to_xlsx_bytes
from csv_analyzer.utils.types import ColumnType as T
from csv_analyzer.web.app import create_app
from csv_analyzer.web.store import AnalysisStore

CSV = "cp;ciudad;importe;fecha\n08001;Málaga;1.234,50;25/12/2026\n28013;=1+1;pendiente;26/12/2026\n" + \
    "".join(f"4300{i};Vigo;{i},25;{i}/11/2026\n" for i in range(1, 9)) * 3


def cells(content):
    import io
    return CalamineWorkbook.from_filelike(io.BytesIO(content)).get_sheet_by_index(0).to_python()


def frame(**columns):
    return pd.DataFrame({name: pd.Series(values, dtype="string") for name, values in columns.items()})


def test_numbers_and_dates_are_real_and_the_rest_is_text():
    out = cells(to_xlsx_bytes(
        frame(code=["08001", "=1+1"], n=["1234.50", "pending"], day=["2026-12-25", None], at=["2026-12-25 10:30:00", "x"]),
        {"code": T.CATEGORICAL, "n": T.NUMERIC, "day": T.DATETIME, "at": T.DATETIME}))
    assert out[0] == ["code", "n", "day", "at"]
    assert out[1][:2] == ["08001", 1234.5] and str(out[1][2]) == "2026-12-25" and out[1][3] == datetime(2026, 12, 25, 10, 30)
    assert out[2] == ["=1+1", "pending", "", "x"]


def test_what_excel_would_change_stays_as_text():
    out = cells(to_xlsx_bytes(frame(n=["12345678901234567", "5"], day=["1850-01-01", "2026-01-01"]),
                              {"n": T.NUMERIC, "day": T.DATETIME}))
    assert out[1] == ["12345678901234567", "1850-01-01"] and out[2][0] == 5


def test_excel_s_limits():
    assert fits(1_048_575, 3) and not fits(1_048_576, 3) and not fits(10, 16_385) and not fits(100, 100, 9_999)
    with pytest.raises(ExcelLimitError):
        to_xlsx_bytes(frame(a=["x" * 32_768]), {"a": T.TEXT})


def test_the_page_downloads_it(tmp_path, monkeypatch):
    store = AnalysisStore(tmp_path)
    analysis = store.add_upload(CSV.encode(), "ventas.csv")
    store.process(analysis)
    with TestClient(create_app(store)) as client:
        assert 'name="format" value="xlsx">Descargar Excel' in client.get(f"/es/app/a/{analysis}").text
        link = f"/app/a/{analysis}/clean?sent=1&types=1&blanks=1"
        response = client.get(link + "&format=xlsx")
        assert "ventas_clean.xlsx" in response.headers["content-disposition"]
        rows = cells(response.content)
        assert rows[1][:3] == ["08001", "Málaga", 1234.5] and rows[2][1:3] == ["=1+1", "pendiente"]
        assert client.get(link).content.startswith(b"\xef\xbb\xbfcp,ciudad")  # without it, the CSV as always
        # when Excel can't hold it, the CSV does
        monkeypatch.setattr(excel_out, "MAX_CELL_CHARS", 3)
        response = client.get(link + "&format=xlsx")
        assert "ventas_clean.csv" in response.headers["content-disposition"]


def test_the_command_writes_it(tmp_path, capsys):
    source, out = tmp_path / "ventas.csv", tmp_path / "net.xlsx"
    source.write_text(CSV, encoding="utf-8")
    assert cli.main(["clean", str(source), "-o", str(out)]) == 0
    assert cells(out.read_bytes())[1][2] == 1234.5
