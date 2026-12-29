import json
from datetime import datetime, timezone

from csv_analyzer.utils.usage import log_event, summarize


def test_nothing_is_written_without_a_path(tmp_path, monkeypatch):
    monkeypatch.delenv("USAGE_LOG", raising=False)
    log_event("upload", "s1", rows=10, columns=3, size_bytes=1000)
    assert list(tmp_path.iterdir()) == []


def test_events_hold_only_counts(tmp_path):
    path = tmp_path / "usage.jsonl"
    log_event("upload", "s1", rows=15236, columns=90, size_bytes=8_388_608, path=str(path))
    event = json.loads(path.read_text(encoding="utf-8"))
    assert set(event) == {"ts", "event", "session", "lang", "rows", "columns", "mb"}
    assert event["mb"] == 8.0 and event["rows"] == 15236


def test_unknown_events_and_unwritable_paths_are_ignored(tmp_path):
    log_event("anything", "s1", path=str(tmp_path / "u.jsonl"))
    assert not (tmp_path / "u.jsonl").exists()
    log_event("visit", "s1", path=str(tmp_path / "missing-dir" / "u.jsonl"))  # must not raise


def test_summary_per_day():
    lines = [
        '{"ts": "2026-12-14T10:00:00+00:00", "event": "visit", "session": "a"}',
        '{"ts": "2026-12-14T10:01:00+00:00", "event": "upload", "session": "a", "rows": 100, "columns": 5, "mb": 1.0}',
        '{"ts": "2026-12-14T11:00:00+00:00", "event": "visit", "session": "b"}',
        '{"ts": "2026-12-14T11:02:00+00:00", "event": "upload", "session": "b", "rows": 300, "columns": 5, "mb": 3.0}',
        '{"ts": "2026-12-14T11:03:00+00:00", "event": "report", "session": "b", "rows": 300, "columns": 5}',
        'not json',
        '{"ts": "2026-12-15T09:00:00+00:00", "event": "upload_error", "session": "c", "mb": 0.1}',
    ]
    days = summarize(lines)
    assert days[0] == {"day": "2026-12-14", "sessions": 2, "uploads": 2, "uploads_es": 0, "samples": 0, "failed": 0, "reports": 1, "cleans": 0,
                       "shares": 0, "median_rows": 200, "median_mb": 2.0, "bots": 0, "own": 0}
    assert days[1]["failed"] == 1 and days[1]["uploads"] == 0


def test_events_say_their_language_and_old_ones_count_as_english(tmp_path):
    log = tmp_path / "usage.jsonl"
    log_event("upload", "s1", rows=10, columns=2, size_bytes=1000, path=str(log), lang="es")
    log_event("upload", "s2", rows=10, columns=2, size_bytes=1000, path=str(log))
    lines = log.read_text(encoding="utf-8").splitlines()
    assert '"lang": "es"' in lines[0] and '"lang": "en"' in lines[1]
    old = '{"ts": "%s", "event": "upload", "session": "s3", "rows": 1, "columns": 1, "mb": 0}' % lines[0][8:33]
    assert summarize(lines + [old])[0]["uploads"] == 3 and summarize(lines + [old])[0]["uploads_es"] == 1


def test_your_own_events_are_flagged_without_the_address(tmp_path):
    from csv_analyzer.utils.usage import is_own
    own_file = tmp_path / "own-networks.txt"
    own_file.write_text("85.87.13.0  # added 2026-12-17\n2a01:4f8:1::  # added 2026-12-17\n", encoding="utf-8")
    assert is_own("85.87.13.200", str(own_file)) and is_own("2a01:4f8:1:2::5", str(own_file))
    assert not is_own("31.4.200.7", str(own_file)) and not is_own("unknown", str(own_file))
    assert not is_own("85.87.13.200", str(tmp_path / "missing.txt")) and not is_own(None, str(own_file))
    log = tmp_path / "usage.jsonl"
    log_event("upload", "s1", rows=10, columns=2, size_bytes=1000, path=str(log), own=True)
    log_event("upload", "s2", rows=10, columns=2, size_bytes=1000, path=str(log))
    text = log.read_text(encoding="utf-8")
    assert '"own": true' in text and "85.87" not in text
    day = summarize(text.splitlines())[0]
    assert day["uploads"] == 1 and day["sessions"] == 1 and day["own"] == 1


def test_the_example_is_not_counted_as_an_upload(tmp_path):
    log = tmp_path / "usage.jsonl"
    log_event("upload", "s1", rows=500, columns=19, size_bytes=1000, path=str(log), sample=True)
    log_event("upload", "s2", rows=10, columns=2, size_bytes=1000, path=str(log))
    day = summarize(log.read_text(encoding="utf-8").splitlines())[0]
    assert (day["samples"], day["uploads"], day["median_rows"], day["sessions"]) == (1, 1, 10, 2)


def test_bots_are_left_out_of_every_count():
    def event(clock, kind, session, **more):
        return json.dumps({"ts": f"2026-12-14T{clock}+00:00", "event": kind, "session": session, "lang": "en", **more})

    def mark(clock, kind, lang="en"):
        end = datetime.fromisoformat(f"2026-12-14T{clock}+00:00").timestamp()
        return {"from": end - 0.2, "to": end, "kind": kind, "lang": lang}

    lines = [event("10:00:00", "visit", "bot1"), event("10:00:03", "upload", "bot2", sample=True, rows=500, columns=19),
             event("10:00:05", "report", "bot2", rows=500, columns=19),
             event("10:00:04", "upload", "person", rows=8, columns=3), event("12:00:00", "visit", "person2"),
             event("10:00:00", "visit", "mine", own=True)]
    marks = [mark("10:00:00.4", "visit"), mark("10:00:01", "sample"), mark("12:00:00", "visit", "es"), mark("15:00:00", "visit")]
    day = summarize(lines, marks)[0]
    assert (day["sessions"], day["uploads"], day["samples"], day["reports"]) == (2, 1, 0, 0)
    assert day["bots"] == 2 and day["own"] == 1
    assert summarize(lines)[0]["samples"] == 1 and summarize(lines)[0]["bots"] == 0


def test_the_table_reads_the_bots_file(tmp_path, monkeypatch, capsys):
    from csv_analyzer.utils.usage import main
    log = tmp_path / "usage.jsonl"
    log.write_text('{"ts": "2026-12-14T10:00:00+00:00", "event": "visit", "session": "a"}\n', encoding="utf-8")
    bots = tmp_path / "bots.jsonl"
    monkeypatch.setenv("BOT_REQUESTS", str(bots))
    main(["usage", str(log)])                                   # no file yet: everything counts
    assert capsys.readouterr().out.split()[-12:][0] == "1"
    start = datetime(2026, 12, 14, 10, tzinfo=timezone.utc).timestamp()
    bots.write_text(json.dumps({"from": start, "to": start, "kind": "visit", "lang": "en"}) + "\n", encoding="utf-8")
    main(["usage", str(log)])
    assert capsys.readouterr().out.split()[-12:] == ["0"] * 10 + ["1", "0"]
