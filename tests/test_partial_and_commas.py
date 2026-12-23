"""Two ways a chart or a number can mislead without anything looking wrong:

- a time chart whose last (or first) period holds only part of its time, so a half month
  reads as a fall;
- a column of "1,234" values, read as 1.234 when the file may mean 1234.
"""
import io
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from csv_analyzer.cli import main
from csv_analyzer.i18n import using_language
from csv_analyzer.utils import vl_charts
from csv_analyzer.utils.chart_helpers import partial_periods
from csv_analyzer.utils.quality import issue_sentences, quality_report
from csv_analyzer.utils.types import ColumnType, ambiguous_thousands, apply_types, infer_column_types
from csv_analyzer.web.app import create_app
from csv_analyzer.web.store import AnalysisStore

sys.path.insert(0, str(Path(__file__).parent))
from test_web import wait_done  # noqa: E402


def days(start, end, freq="D"):
    return pd.Series(pd.date_range(start, end, freq=freq))


# --------------------------------------------------------------------------- incomplete periods

@pytest.mark.parametrize("dates, freq, expected", [
    (days("2025-01-12", "2025-06-14"), "M", (True, True)),        # starts and ends mid-month
    (days("2025-01-01", "2025-06-30"), "M", (False, False)),      # whole months
    (days("2025-01-02", "2025-06-29"), "M", (False, False)),      # a day short: too little to matter
    (days("2023-01-01", "2025-06-01", "MS"), "M", (False, False)),  # one date per month, on the 1st
    (days("2023-01-31", "2025-06-30", "ME"), "M", (False, False)),  # ... or on the last day
    (days("2025-01-06", "2025-06-30", "W-MON"), "M", (False, False)),  # weekly rows to the last week
    (days("2010-01-01", "2025-01-01", "YS"), "Y", (False, False)),
    (days("2015-03-01", "2025-06-14"), "Y", (True, True)),
    (days("2025-01-12", "2025-03-14"), "D", (False, False)),      # days aren't judged
    (days("2025-01-12", "2025-02-14"), "M", (False, False)),      # two points: nothing to compare
])
def test_a_period_is_partial_when_the_data_covers_only_part_of_it(dates, freq, expected):
    assert partial_periods(dates, freq) == expected


def test_timestamps_with_a_time_of_day_and_a_time_zone_work():
    stamps = pd.Series(pd.date_range("2024-01-01 10:18", "2024-05-14 23:42", freq="37min", tz="Europe/Madrid"))
    assert partial_periods(stamps, "M") == (False, True)


def chart_layers(chart):
    spec = chart.to_dict()
    return spec, [layer["mark"] for layer in spec["layer"]]


def test_rows_over_time_dash_the_incomplete_months_and_say_why():
    spec, marks = chart_layers(vl_charts.counts_over_time(days("2025-01-12", "2025-06-14")))
    assert spec["title"]["subtitle"][1:] == ["The first month is incomplete: the data starts on 12 Jan 2025.",
                                             "The last month is incomplete: the data ends on 14 Jun 2025."]
    assert any(m["type"] == "line" and m.get("strokeDash") for m in marks)
    notes = [row for rows in spec["datasets"].values() for row in rows if row.get("note")]
    assert {row["when"][:7] for row in notes} == {"2025-01", "2025-06"}
    assert {row["note"] for row in notes} == {"Incomplete period"}


def test_complete_periods_draw_the_line_as_before():
    spec, marks = chart_layers(vl_charts.counts_over_time(days("2025-01-01", "2025-06-30")))
    assert spec["title"]["subtitle"] == ["181 dates from 01 Jan 2025 to 30 Jun 2025"]
    assert not any(m.get("strokeDash") for m in marks)


def test_only_totals_are_marked_a_mean_is_not_lowered_by_a_part_month():
    df = pd.DataFrame({"when": days("2025-01-12", "2025-06-14")})
    df["sales"] = 10.0
    for agg, marked in (("sum", True), ("count", True), ("mean", False), ("median", False)):
        _, marks = chart_layers(vl_charts.numeric_over_time(df, "sales", "when", agg))
        assert any(m.get("strokeDash") for m in marks) is marked, agg


def test_a_month_without_rows_counts_zero_instead_of_being_skipped():
    dates = pd.concat([days("2025-01-01", "2025-02-28"), days("2025-05-01", "2025-06-30")])
    spec, _ = chart_layers(vl_charts.counts_over_time(dates))
    points = {row["when"][:7]: row["value"] for rows in spec["datasets"].values() for row in rows
              if "partial" in row and "segment" not in row and "note" not in row and "text" not in row}
    assert points["2025-03"] == 0 and points["2025-04"] == 0 and points["2025-05"] == 31


def test_the_note_is_in_spanish_too():
    with using_language("es"):
        spec, _ = chart_layers(vl_charts.counts_over_time(days("2025-01-12", "2025-06-14")))
    assert spec["title"]["subtitle"][2] == "El último mes está incompleto: los datos acaban el 14 jun 2025."


# --------------------------------------------------------------------------- ambiguous commas

def frame(**columns):
    return pd.DataFrame({k: pd.array(v, dtype="string") for k, v in columns.items()})


def test_commas_that_could_be_thousands_are_found_with_an_example():
    raw = frame(price=["1,234", "999", "", "2,500"], money=["$1,250", "$30", "$7", "$8"],
                decimal=["1,5", "2", "3", "4"], thousands=["1,234,567", "2", "3", "4"],
                whole=["12", "13", "14", "15"], english=["1,234.50", "2.25", "3", "4"])
    types = infer_column_types(raw)
    assert ambiguous_thousands(raw, types) == {"price": "1,234", "money": "1,250"}


def test_dots_that_could_be_thousands_are_found_too():
    raw = frame(price=["1.250", "999", "?", "2.400"], euros=["1.250 €", "30 €", "7 €", "8 €"],
                decimal=["1.5", "2", "3", "4"], weight=["0.125", "1.250", "2.000", "3"],
                small_comma=["0,125", "1,250", "2,000", "3"], thousands=["1.234.567", "2.000", "3", "4"],
                both=["1.234,5", "2.000", "3", "4"], lat=["41.385", "2.173", "40.416", "39.470"])
    types = {c: ColumnType.NUMERIC for c in raw.columns}
    assert ambiguous_thousands(raw, types) == {"price": "1.250", "euros": "1.250"}


def test_the_dot_warning_and_that_choosing_the_comma_answers_it(tmp_path):
    raw = frame(price=["1.250", "999", "2.400"])
    types = {"price": ColumnType.NUMERIC}
    df, _ = apply_types(raw, types)
    issue = quality_report(df, types, ambiguous_thousands(raw, types)).loc[0, "issues"]
    assert issue == ("“1.250” was read with a decimal point (1.250); if the point separates thousands (1250), "
                     "these values are 1,000 times larger")
    with using_language("es"):
        issue = quality_report(df, types, {"price": "1.250"}).loc[0, "issues"]
    assert issue.startswith("«1.250» se ha leído con punto decimal (1,250); si el punto separa miles (1250)")
    source = tmp_path / "p.csv"
    source.write_text("p;price\na;1.250\nb;999\n", encoding="utf-8")
    for options, warns in (([], True), (["--decimal", ","], False)):
        assert main(["report", str(source), "-o", str(tmp_path / "r.html"), *options]) == 0
        assert ("if the point separates thousands" in (tmp_path / "r.html").read_text(encoding="utf-8")) is warns


def test_a_column_that_isnt_numeric_is_not_checked():
    raw = frame(postal_code=["08,001", "08,002"])
    assert ambiguous_thousands(raw, {"postal_code": ColumnType.CATEGORICAL}) == {}


def test_the_check_says_how_it_was_read_and_what_else_it_could_mean():
    raw = frame(price=["1,234", "999", "2,500", "3"])
    types = {"price": ColumnType.NUMERIC}
    df, _ = apply_types(raw, types)
    quality = quality_report(df, types, ambiguous_thousands(raw, types))
    sentences = dict(issue_sentences(quality, 0))
    assert sentences["price"] == ("“1,234” was read with a decimal comma (1.234); if the comma separates "
                                  "thousands (1234), these values are 1,000 times larger")
    with using_language("es"):
        quality = quality_report(df, types, {"price": "1,234"})
    assert quality.loc[0, "issues"].startswith("«1,234» se ha leído con coma decimal (1,234); si la coma separa miles (1234)")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("USAGE_LOG", str(tmp_path / "usage.jsonl"))
    with TestClient(create_app(AnalysisStore(tmp_path / "analyses")), follow_redirects=False) as c:
        yield c


AMBIGUOUS_CSV = "product;price\n" + "".join(f"p{i};{i},{i % 10}00\n" for i in range(1, 40))


def test_the_page_and_its_report_warn_about_the_commas(client):
    response = client.post("/app/analyses", files={"file": ("prices.csv", AMBIGUOUS_CSV.encode(), "text/csv")})
    location = response.headers["location"]
    assert wait_done(client, location).headers["X-Analysis-Status"] == "done"
    page = client.get(location).text
    assert "if the comma separates thousands (1100)" in page
    assert "if the comma separates thousands (1100)" in client.get(f"{location}/report").text


def test_changing_the_type_away_and_back_keeps_the_warning_right(tmp_path):
    store = AnalysisStore(tmp_path)
    raw = pd.read_csv(io.StringIO(AMBIGUOUS_CSV), sep=";", dtype="string")
    analysis = store.create(raw, "prices.csv", "utf-8", ";")
    assert analysis.ambiguous == {"price": "1,100"}
    analysis, _ = store.set_types(analysis.id, {"price": ColumnType.CATEGORICAL})
    assert analysis.ambiguous == {}
    analysis, _ = store.set_types(analysis.id, {"price": ColumnType.NUMERIC})
    assert analysis.ambiguous == {"price": "1,100"}
    assert store.get(analysis.id).ambiguous == {"price": "1,100"}


def test_the_command_line_report_warns_too(tmp_path, monkeypatch):
    source = tmp_path / "prices.csv"
    source.write_text(AMBIGUOUS_CSV, encoding="utf-8")
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    assert main(["report", str(source), "-o", str(tmp_path / "r.html")]) == 0
    assert "if the comma separates thousands (1100)" in (tmp_path / "r.html").read_text(encoding="utf-8")


def test_changing_a_type_does_not_count_no_value_marks_as_lost(tmp_path):
    raw = pd.DataFrame({"mixed": ["12", "?", "abc", "-"], "marks": ["?", "-", "?", "-"]}, dtype="string")
    store = AnalysisStore(tmp_path)
    created = store.create(raw, "f.csv", "utf-8", ",")
    _, report = store.set_types(created.id, {"mixed": ColumnType.NUMERIC, "marks": ColumnType.NUMERIC})
    mixed, marks = report
    assert mixed.applied and (mixed.failed, mixed.filled, mixed.examples) == (1, 2, ["abc"])
    assert not marks.applied  # it would only empty the column
