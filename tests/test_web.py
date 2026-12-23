"""The new analyzer (web/): storage between clicks and the first pages."""
import gzip
import json
import os
import re

import pytest
from fastapi.testclient import TestClient

from csv_analyzer.utils.loader import load_csv
from csv_analyzer.utils.types import ColumnType
from csv_analyzer.web.app import SAMPLE, create_app
from csv_analyzer.web.store import AnalysisStore
from csv_analyzer.web.strings import STRINGS, translator
from csv_analyzer.web.views import STAT_ROWS, page_context

# 21 rows: one price that isn't a number still leaves the column numeric (95% rule).
ROWS = [("Vigo" if i % 2 else "Lugo", f"{10 + i},5", f"2024-01-{i + 1:02d}") for i in range(20)]
CSV = ("city;price;when\n" + "".join(";".join(row) + "\n" for row in ROWS)
       + "Vigo;x;2024-01-21\n").encode()


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def store(tmp_path):
    return AnalysisStore(tmp_path)


@pytest.fixture
def client(store):
    with TestClient(create_app(store), follow_redirects=False) as c:
        yield c


def wait_done(client, location, timeout=90):
    """Ask for the page's content as analysis.js does, until the file is processed.

    The generous timeout is for slow machines: the whole suite takes minutes on some laptops,
    and a slow run must not look like a bug (a real failure ends with status "error" at once).
    """
    import time
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        part = client.get(location + "/part")
        if part.headers["X-Analysis-Status"] in ("done", "error", "expired"):
            return part
        time.sleep(0.05)
    progress = client.get(location + "/part")
    raise AssertionError(f"not processed in time: status {progress.headers.get('X-Analysis-Status')}")


def create(store, content=CSV, name="prices.csv"):
    loaded = load_csv(content)
    return store.create(loaded.df, name, loaded.encoding, loaded.separator)


# ---------------------------------------------------------------- store

def test_an_analysis_survives_between_requests(store):
    created = create(store)
    again = store.get(created.id)
    assert again.name == "prices.csv" and again.separator == ";"
    assert again.types["price"] is ColumnType.NUMERIC
    assert list(again.df.columns) == ["city", "price", "when"]
    assert again.df["price"].tolist()[:2] == [10.5, 11.5]  # decimal comma understood


def test_changing_a_type_converts_the_original_text_again(store):
    created = create(store)
    changed, _ = store.set_types(created.id, {"price": ColumnType.CATEGORICAL})
    assert changed.df["price"].tolist()[:2] == ["10,5", "11,5"]
    back, _ = store.set_types(created.id, {"price": ColumnType.NUMERIC})
    assert back.df["price"].tolist()[:2] == [10.5, 11.5]
    assert store.get(created.id).types["price"] is ColumnType.NUMERIC


def test_an_analysis_expires_after_being_idle(tmp_path):
    clock = Clock()
    store = AnalysisStore(tmp_path, ttl=1800, clock=clock)
    created = create(store)
    meta = tmp_path / created.id / "meta.json"
    clock.now = meta.stat().st_mtime + 1700
    assert store.get(created.id) is not None  # a click: the idle time starts again
    clock.now = meta.stat().st_mtime + 1801
    assert store.get(created.id) is None
    assert not (tmp_path / created.id).exists()


def test_purge_removes_idle_analyses_only(tmp_path):
    clock = Clock()
    store = AnalysisStore(tmp_path, ttl=1800, clock=clock)
    old, new = create(store), create(store)
    os.utime(tmp_path / old.id / "meta.json", (clock.now - 2000, clock.now - 2000))
    os.utime(tmp_path / new.id / "meta.json", (clock.now, clock.now))
    assert store.purge() == 1
    assert store.get(old.id) is None and store.get(new.id) is not None


@pytest.mark.parametrize("bad", ["", "nope", "../../etc", "A" * 21 + ".", None])
def test_malformed_ids_find_nothing(store, bad):
    assert store.get(bad) is None and store.set_types(bad, {}) is None


def test_nothing_is_written_outside_the_store(store, tmp_path):
    create(store)
    assert {p.name for p in tmp_path.iterdir() for p in p.iterdir()} == {"raw.parquet", "typed.parquet", "meta.json"}
    assert json.loads(next(tmp_path.glob("*/meta.json")).read_text(encoding="utf-8"))["name"] == "prices.csv"


# ---------------------------------------------------------------- what the page shows

def test_page_context_reports_failures_quality_and_statistics(store):
    context = page_context(create(store), translator())
    assert context["failed"] == ["1 value in price could not be read as a number and was left empty."]
    assert context["separator"] == "“;”"
    assert ("Rows", "21") in context["metrics"]
    assert [row["column"] for row in context["stats"]["rows"]] == ["price"]
    assert any(issue.column == "price" and "missing" in issue.text for issue in context["issues"])


def test_every_template_key_exists():
    keys = set()
    for path in (SAMPLE.parents[1] / "web" / "templates").glob("*.html"):
        keys |= set(re.findall(r"""\bt\(["']([a-z0-9_.%-]+)["']""", path.read_text(encoding="utf-8")))
    keys = {k for k in keys if not k.endswith(".")}  # prefixes completed in the template
    keys |= {f"stats.{s}" for s in STAT_ROWS} | {f"type.{t.value}" for t in ColumnType}
    keys |= {f"progress.{s}" for s in ("queued", "reading", "types", "converting")}
    keys |= {f"agg.{a}" for a in ("mean", "sum", "median", "count")}
    assert keys and keys <= set(STRINGS["en"])


# ---------------------------------------------------------------- pages

def test_upload_page_is_not_indexed(client):
    html = client.get("/app/").text
    assert '<meta name="robots" content="noindex">' in html
    assert 'action="/app/analyses"' in html and 'enctype="multipart/form-data"' in html


def test_uploading_a_file_opens_its_analysis(client):
    response = client.post("/app/analyses", files={"file": ("prices.csv", CSV, "text/csv")})
    assert response.status_code == 303
    wait_done(client, response.headers["location"])
    page = client.get(response.headers["location"])
    assert page.status_code == 200
    assert "prices.csv" in page.text and "21 rows, 3 columns" in page.text
    assert "could not be read as a number" in page.text


def test_a_compressed_file_works(client):
    response = client.post("/app/analyses", files={"file": ("p.csv.gz", gzip.compress(CSV), "application/gzip")})
    assert response.status_code == 303


def test_the_sample_opens_without_uploading(client):
    response = client.post("/app/sample")
    wait_done(client, response.headers["location"])
    page = client.get(response.headers["location"])
    assert "clients_purchases.csv" in page.text and "500 rows, 19 columns" in page.text
    assert "<b>rating</b>: 30.0% missing" in page.text


@pytest.mark.parametrize("files,status,message", [
    ({"file": ("photo.png", b"\x89PNG", "image/png")}, 422, "Only .csv"),
    ({"file": ("empty.csv", b"", "text/csv")}, 422, "This file can"),
    ({}, 422, "No file arrived"),
])
def test_bad_files_get_a_clear_message(client, files, status, message):
    response = client.post("/app/analyses", files=files or {"other": ("a", b"", "text/plain")})
    assert response.status_code == status and message in response.text


def test_a_file_that_cant_be_read_says_why_on_its_page(client):
    response = client.post("/app/analyses", files={"file": ("bin.csv", b"a,b\n", "text/csv")})
    part = wait_done(client, response.headers["location"])
    assert part.headers["X-Analysis-Status"] == "error"
    page = client.get(response.headers["location"])
    assert page.status_code == 422 and "header but no data rows" in page.text


def test_a_file_over_the_limit_is_refused(client):
    big = b"a\n" + b"1\n" * (15 * 1024 * 1024 + 1)  # just over 30 MB
    response = client.post("/app/analyses", files={"file": ("big.csv", big, "text/csv")})
    assert response.status_code == 413 and "larger than 30 MB" in response.text


def test_an_unknown_or_expired_analysis_says_so(client):
    response = client.get("/app/a/" + "A" * 22)
    assert response.status_code == 404 and "no longer here" in response.text


def test_too_many_files_at_once_are_turned_away(store):
    with TestClient(create_app(store, max_reads=0, max_waiting=0), follow_redirects=False) as client:
        response = client.post("/app/sample")
    assert response.status_code == 503 and "Try again in a minute" in response.text


def test_the_page_escapes_names_from_the_file(client):
    evil = b'<script>alert(1)</script>;b\n1;2\n'
    response = client.post("/app/analyses", files={"file": ("<img src=x>.csv", evil, "text/csv")})
    wait_done(client, response.headers["location"])
    page = client.get(response.headers["location"]).text
    assert "<script>alert(1)</script>" not in page and "<img src=x>" not in page


def test_each_step_is_timed_without_logging_names(client, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    response = client.post("/app/analyses", files={"file": ("secret-name.csv", CSV, "text/csv")})
    assert "total;dur=" in response.headers["Server-Timing"]
    wait_done(client, response.headers["location"])
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("timing")]
    assert any(line.startswith("timing upload total=") for line in lines)
    client.get(response.headers["location"])
    client.get(response.headers["location"] + "/part?section=column")
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("timing")]
    assert any(line.startswith("timing page total=") for line in lines)
    assert any(line.startswith("timing card_column total=") for line in lines)
    assert any(line.startswith("timing process read_csv=") and "infer_types=" in line for line in lines)
    assert not any("secret-name" in line or "Vigo" in line for line in lines)


# ---------------------------------------------------------------- filling in step by step

def test_the_page_answers_at_once_and_fills_in(store):
    file_id = store.add_upload(CSV, "prices.csv")
    first = page_context_of(store, file_id)
    assert first["status"] == "queued" and first["columns"] == []
    store.process(file_id)
    done = store.progress(file_id)
    assert done.status == "done" and done.rows == 21 and done.columns == ["city", "price", "when"]
    assert (store.root / file_id / "upload.bin").exists()  # kept as long as the analysis, to read it again


def test_known_columns_show_before_the_types(store):
    from csv_analyzer.web.views import progress_context
    from csv_analyzer.web.store import Progress
    context = progress_context(Progress("x" * 22, "types", "p.csv", rows=1000, columns=["a", "b"]), translator())
    assert [c["name"] for c in context["columns"]] == ["a", "b"] and context["rows"] == "1,000"
    assert [s["state"] for s in context["steps"]] == ["done", "now", "later"]


def test_the_part_endpoint_reports_status_and_is_not_cached(client):
    response = client.post("/app/sample")
    part = wait_done(client, response.headers["location"])
    assert part.headers["X-Analysis-Status"] == "done" and part.headers["Cache-Control"] == "no-store"
    assert "<html" not in part.text and "Statistics" in part.text
    gone = client.get("/app/a/" + "A" * 22 + "/part")
    assert gone.status_code == 404 and gone.headers["X-Analysis-Status"] == "expired"


# ---------------------------------------------------------------- long lists fold away

def test_long_lists_fold_away(client):
    wide = ",".join(f"c{i}" for i in range(30)) + "\n" + ",".join("" if i % 2 else "1" for i in range(30)) * 1 + "\n"
    response = client.post("/app/analyses", files={"file": ("wide.csv", wide.encode(), "text/csv")})
    wait_done(client, response.headers["location"])
    html = client.get(response.headers["location"]).text
    assert "Show all 30 columns" in html and 'id="column-search"' in html
    assert re.search(r"Show \d+ more", html)  # 15 empty columns: 3 shown, the rest folded


def page_context_of(store, file_id):
    from csv_analyzer.web.views import progress_context
    return progress_context(store.progress(file_id), translator())


def test_the_column_card_starts_on_the_column_people_want_to_explain(client):
    response = client.post("/app/sample")
    wait_done(client, response.headers["location"])
    html = client.get(response.headers["location"]).text
    card = html[html.index('id="card-column"'):]
    assert '<option value="total_purchase" selected>' in card  # "total" is the strongest hint
    assert "Statistics of every numeric column" in html and html.count('<tr><th scope="row">') == 5


def test_guess_focus_prefers_exact_names_then_words():
    from csv_analyzer.utils.analysis import guess_focus
    assert guess_focus(["age", "price", "total_purchase"]) == "price"  # an exact name wins
    assert guess_focus(["age", "unit_price", "total_purchase"]) == "total_purchase"
    assert guess_focus(["age", "price"]) == "price"
    assert guess_focus(["age", "rooms"]) is None


# ---------------------------------------------------------------- changing column types

def done_analysis(client):
    response = client.post("/app/analyses", files={"file": ("prices.csv", CSV, "text/csv")})
    location = response.headers["location"]
    wait_done(client, location)
    return location


def test_each_column_has_a_type_list_once_done(client):
    html = client.get(done_analysis(client)).text
    assert html.count('class="type-select') == 3
    assert '<option value="numeric" selected>number</option>' in html
    assert 'form="types-form"' in html and 'id="types-form"' in html


def test_changing_a_type_sends_back_the_new_content(client):
    location = done_analysis(client)
    response = client.post(location + "/types", data={"col1": "categorical"}, headers={"X-Requested-With": "fetch"})
    assert response.status_code == 200 and response.headers["X-Analysis-Status"] == "done"
    assert "<html" not in response.text and "price is now read as a category." in response.text
    assert "could not be read as a number" not in response.text  # as text, nothing fails
    back = client.post(location + "/types", data={"col1": "numeric"}, headers={"X-Requested-With": "fetch"})
    assert "price is now read as a number, but 1 of its 21 values (4.8%) aren" in back.text
    assert "for example “x”" in back.text and 'name="col1" value="categorical"' in back.text  # the undo


def test_without_the_script_the_whole_list_is_sent_and_the_page_reloads(client):
    location = done_analysis(client)
    response = client.post(location + "/types", data={"col0": "text", "col1": "numeric", "col2": "datetime"})
    assert response.status_code == 303 and response.headers["location"] == location
    assert '<option value="text" selected>' in client.get(location).text


@pytest.mark.parametrize("data", [{"col1": "banana"}, {"col99": "numeric"}])
def test_impossible_changes_are_refused(client, data):
    location = done_analysis(client)
    response = client.post(location + "/types", data=data, headers={"X-Requested-With": "fetch"})
    assert response.status_code == 422 and "couldn" in response.json()["message"]


def test_changing_types_of_an_unknown_analysis(client):
    response = client.post("/app/a/" + "A" * 22 + "/types", data={"col0": "text"})
    assert response.status_code == 404


def test_only_the_changed_column_is_converted_again(store, monkeypatch):
    created = create(store)
    import csv_analyzer.web.store as module
    seen = []
    real = module.apply_types
    monkeypatch.setattr(module, "apply_types", lambda raw, types, decimal=None: (seen.append(list(raw.columns)), real(raw, types, decimal))[1])
    changed, report = store.set_types(created.id, {"city": ColumnType.TEXT, "price": ColumnType.NUMERIC})
    assert seen == [["city"]]  # price already was a number
    assert [c.column for c in report] == ["city"] and report[0].applied
    assert changed.types["city"] is ColumnType.TEXT and changed.df["price"].tolist()[:2] == [10.5, 11.5]



def test_a_change_that_would_empty_a_column_is_refused(client, store):
    location = done_analysis(client)
    response = client.post(location + "/types", data={"col0": "numeric"}, headers={"X-Requested-With": "fetch"})
    assert "city can’t be read as a number" in response.text.replace("&#39;", "’").replace("'", "’")
    assert "for example “Lugo”, “Vigo”" in response.text or "for example “Vigo”, “Lugo”" in response.text
    assert '<option value="categorical" selected>' in response.text  # still a category
    analysis_id = location.rsplit("/", 1)[1]
    assert store.get(analysis_id).types["city"] is ColumnType.CATEGORICAL


def test_a_lossy_column_is_marked_in_the_list(client):
    location = done_analysis(client)
    html = client.get(location).text
    assert html.count('class="col-warn"') == 1  # price: one value is not a number



# ---------------------------------------------------------------- charts

BCN = ("neighbourhood,latitude,longitude,price,reviews,when\n"
       + "".join(f"{'Gràcia' if i % 3 else 'Sants'},{41.38 + i / 1000:.4f},{2.15 + i / 1000:.4f},{50 + i * 3},{i % 7},"
                 f"2024-01-{i % 28 + 1:02d}\n" for i in range(60))).encode()


def open_bcn(client, query=""):
    response = client.post("/app/analyses", files={"file": ("bcn.csv", BCN, "text/csv")})
    location = response.headers["location"]
    wait_done(client, location)
    return location, client.get(location + query)


def specs(html):
    """Every chart spec in a page, parsed: proof they are valid JSON."""
    return {m.group(1): json.loads(m.group(2)) for m in
            re.finditer(r'<script type="application/json" id="spec-([a-z]+)">(.*?)</script>', html, re.S)}


def test_every_chart_is_on_the_page_as_data(client):
    _, page = open_bcn(client)
    found = specs(page.text)
    assert set(found) == {"moves", "compare", "column", "corr"}
    assert all("$schema" in spec and "usermeta" not in spec for spec in found.values())
    assert 'id="map-data"' in page.text and "price: light is the lowest 20%" in page.text


def test_choices_come_from_the_address_and_bad_ones_fall_back(client):
    location, page = open_bcn(client, "?focus=-&column=when&group=when&agg=sum&value=nope")
    assert "What moves with" not in page.text  # no focus chosen
    assert '<option value="when" selected>' in page.text[page.text.index('id="card-column"'):]
    compare = page.text[page.text.index('id="card-compare"'):page.text.index('id="card-column"')]
    assert '<option value="sum" selected>' in compare and '<option value="when" selected>' in compare
    assert '<option value="price" selected>' in compare  # "nope" isn't a column: the default instead


def test_a_card_can_be_asked_for_alone(client):
    location, _ = open_bcn(client)
    part = client.get(location + "/part?section=column&column=neighbourhood")
    assert part.text.lstrip().startswith('<section class="card" id="card-column"')
    assert set(specs(part.text)) == {"column"} and "Most frequent values" in part.text
    compare = client.get(location + "/part?section=compare&agg=count")
    assert set(specs(compare.text)) == {"compare"} and '<option value="count" selected>' in compare.text


def test_type_changes_keep_the_choices_in_the_address(client):
    location, _ = open_bcn(client)
    response = client.post(location + "/types?column=when", data={"col4": "categorical"})
    assert response.headers["location"] == location + "?column=when"


def test_a_file_without_coordinates_or_groups(client):
    response = client.post("/app/analyses", files={"file": ("n.csv", b"a,b\n" + b"".join(
        f"{i},{i * 2 % 7}\n".encode() for i in range(30)), "text/csv")})
    wait_done(client, response.headers["location"])
    html = client.get(response.headers["location"]).text
    assert 'id="map"' not in html and "Comparing needs at least one numeric column" in html


def test_the_analyzer_sends_its_content_security_policy(client):
    csp = client.get("/app/").headers["Content-Security-Policy"]
    assert "script-src 'self';" in csp and "'unsafe-inline'" not in csp and "unsafe-eval" not in csp
    assert "https://*.arcgisonline.com" in csp and "frame-ancestors 'none'" in csp


def test_no_inline_styles_or_scripts_in_the_analysis_page(client):
    _, page = open_bcn(client)
    assert " style=" not in page.text
    for tag in re.findall(r"<script[^>]*>", page.text):
        assert 'src="' in tag or 'type="application/json"' in tag, tag


def test_static_assets_resolve_with_versions(client):
    _, page = open_bcn(client)
    for url in re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text):
        assert client.get(url).status_code == 200, url
        if not url.startswith("/static/fonts/"):  # fonts never change; style.css names them as they are
            assert "?v=" in url, url


def test_the_chosen_palette_colours_every_chart(client):
    from csv_analyzer.utils.chart_helpers import PALETTES
    location, page = open_bcn(client, "?palette=violet")
    assert 'value="violet" checked' in page.text
    found = specs(page.text)
    for name in ("compare", "column"):
        assert PALETTES["violet"].series in json.dumps(found[name]), name
        assert PALETTES["green"].series not in json.dumps(found[name]), name
    card = client.get(location + "/part?section=compare&palette=amber")
    assert PALETTES["amber"].series in card.text
    _, fallback = open_bcn(client, "?palette=rainbow")
    assert 'value="green" checked' in fallback.text


# ---------------------------------------------------------------- report, sharing, deleting

@pytest.fixture
def full_client(tmp_path, monkeypatch):
    from csv_analyzer.utils.shares import ShareStore
    usage = tmp_path / "usage.jsonl"
    monkeypatch.setenv("USAGE_LOG", str(usage))
    store = AnalysisStore(tmp_path / "analyses")
    shares = ShareStore(tmp_path / "shares")
    with TestClient(create_app(store, shares=shares), follow_redirects=False) as c:
        c.usage, c.shares_dir = usage, tmp_path / "shares"
        yield c


def test_the_report_matches_the_page(full_client):
    from csv_analyzer.utils.chart_helpers import PALETTES
    location, page = open_bcn(full_client, "?palette=violet&focus=reviews")
    assert 'id="download-report"' in page.text and "report?" in page.text
    report = full_client.get(location + "/report?palette=violet&focus=reviews")
    assert report.status_code == 200
    assert report.headers["Content-Disposition"].startswith('attachment; filename="bcn_report.html"')
    assert PALETTES["violet"].series in report.text and "reviews" in report.text
    assert '"event": "report"' in full_client.usage.read_text()


def test_sharing_needs_consent_then_gives_both_links(full_client):
    location, _ = open_bcn(full_client)
    form = full_client.get(location + "/share")
    assert "Anyone with the link can see this report" in form.text and 'name="agree"' in form.text
    refused = full_client.post(location + "/share", data={})
    assert refused.status_code == 422 and not list((full_client.shares_dir / "public").glob("*.html"))
    done = full_client.post(location + "/share?palette=teal", data={"agree": "yes"})
    assert done.status_code == 200
    published = list((full_client.shares_dir / "public").glob("*.html"))
    assert len(published) == 1 and "noindex" in published[0].read_text(encoding="utf-8")
    share_id = published[0].stem
    assert f"https://s.jlbou.dev/{share_id}" in done.text
    key = re.search(rf"\?delete={share_id}&amp;key=([A-Za-z0-9_-]+)", done.text).group(1)

    confirm = full_client.get(f"/app/?delete={share_id}&key={key}")
    assert "Delete this link" in confirm.text and published[0].exists()  # opening deletes nothing
    wrong = full_client.post("/app/delete", data={"delete": share_id, "key": "nope"})
    assert wrong.status_code == 404 and published[0].exists()
    gone = full_client.post("/app/delete", data={"delete": share_id, "key": key})
    assert "The link was deleted" in gone.text and not published[0].exists()
    events = full_client.usage.read_text()
    assert '"event": "share_created"' in events and '"event": "share_deleted"' in events


def test_both_links_have_the_same_box_and_a_copy_button(full_client):
    location, _ = open_bcn(full_client)
    done = full_client.post(location + "/share", data={"agree": "yes"}).text
    assert done.count('class="link-row"') == 2
    assert 'class="link-value" id="share-url"' in done and 'class="link-value" id="delete-url"' in done
    assert 'data-copy="share-url"' in done and 'data-copy="delete-url"' in done
    assert "/static/copy.js?v=" in done          # versioned, from this site: allowed by the policy
    assert 'data-copied="Copied"' in done
    assert full_client.get("/static/copy.js").status_code == 200


def test_without_a_shares_folder_sharing_says_so(client):
    location = done_analysis(client)
    assert "Share links are not available" in client.get(location + "/share").text


def test_uploads_and_visits_are_counted_without_names(full_client):
    full_client.get("/app/")
    response = full_client.post("/app/analyses", files={"file": ("secret-name.csv", CSV, "text/csv")})
    wait_done(full_client, response.headers["location"])
    import time
    for _ in range(100):  # the count is written just after the page says "done"
        if '"event": "upload"' in full_client.usage.read_text():
            break
        time.sleep(0.02)
    events = [json.loads(line) for line in full_client.usage.read_text().splitlines()]
    kinds = [e["event"] for e in events]
    assert "visit" in kinds and "upload" in kinds
    upload = next(e for e in events if e["event"] == "upload")
    assert upload["rows"] == 21 and upload["columns"] == 3
    assert "secret-name" not in full_client.usage.read_text()



def test_the_example_is_flagged_in_the_counts(full_client):
    import time
    wait_done(full_client, full_client.post("/app/sample").headers["location"])
    for _ in range(100):
        if '"event": "upload"' in full_client.usage.read_text():
            break
        time.sleep(0.02)
    upload = next(e for e in map(json.loads, full_client.usage.read_text().splitlines()) if e["event"] == "upload")
    assert upload["sample"] is True and upload["rows"] == 500


def test_a_bug_while_processing_ends_the_wait_with_an_error(client, monkeypatch, caplog):
    import logging
    import csv_analyzer.web.store as module
    caplog.set_level(logging.ERROR, logger="uvicorn.error")
    monkeypatch.setattr(module, "infer_column_types", lambda raw, decimal=None: 1 / 0)
    response = client.post("/app/analyses", files={"file": ("prices.csv", CSV, "text/csv")})
    part = wait_done(client, response.headers["location"], timeout=10)
    assert part.headers["X-Analysis-Status"] == "error" and "went wrong on our side" in part.text
    assert any("ZeroDivisionError" in (r.exc_text or "") or r.exc_info for r in caplog.records)


def test_a_moment_of_access_denied_is_retried(store, monkeypatch):
    """Windows refuses to replace a file another thread is reading; it must not fail the analysis."""
    import pathlib
    real = pathlib.Path.replace
    refusals = {"left": 3}

    def flaky(self, target):
        if str(target).endswith("meta.json") and refusals["left"]:
            refusals["left"] -= 1
            raise PermissionError(5, "Access denied")
        return real(self, target)

    monkeypatch.setattr(pathlib.Path, "replace", flaky)
    file_id = store.add_upload(CSV, "prices.csv")
    store.process(file_id)
    assert store.progress(file_id).status == "done" and refusals["left"] == 0


def test_one_visitor_can_send_only_so_many_files_an_hour(store):
    from csv_analyzer.utils.shares import RateLimiter
    with TestClient(create_app(store, limiter=RateLimiter(limit=2)), follow_redirects=False) as client:
        me = {"X-Forwarded-For": "203.0.113.7"}
        for _ in range(2):
            assert client.post("/app/sample", headers=me).status_code == 303
        blocked = client.post("/app/analyses", headers={**me, "X-Upload": "fetch"},
                              files={"file": ("prices.csv", CSV, "text/csv")})
        assert blocked.status_code == 429 and "Too many files" in blocked.json()["message"]
        # someone else is not affected
        assert client.post("/app/sample", headers={"X-Forwarded-For": "198.51.100.1"}).status_code == 303


def test_every_page_links_the_privacy_page(client):
    assert 'href="/privacy"' in client.get("/app/").text
    location = client.post("/app/sample").headers["location"]
    assert 'href="/privacy"' in client.get(location).text


def test_no_cookies(client):
    location = client.post("/app/sample").headers["location"]
    for response in (client.get("/app/"), client.get(location)):
        assert "set-cookie" not in response.headers


def test_visits_from_your_networks_are_flagged_in_the_usage_log(tmp_path, monkeypatch):
    own_file = tmp_path / "own-networks.txt"
    own_file.write_text("85.87.13.0  # added 2026-12-17\n", encoding="utf-8")
    log = tmp_path / "usage.jsonl"
    monkeypatch.setenv("OWN_NETWORKS", str(own_file))
    monkeypatch.setenv("USAGE_LOG", str(log))
    with TestClient(create_app(AnalysisStore(tmp_path / "analyses"))) as c:
        c.get("/app/", headers={"x-forwarded-for": "85.87.13.200"})
        c.get("/es/app/", headers={"x-forwarded-for": "31.4.200.7"})
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [e.get("own", False) for e in events] == [True, False]
    assert "85.87" not in log.read_text(encoding="utf-8") and "31.4" not in log.read_text(encoding="utf-8")


def test_every_tool_page_says_noindex(tmp_path):
    """robots.txt lets crawlers in, so the tool's own pages must keep themselves out of the index."""
    with TestClient(create_app(AnalysisStore(tmp_path / "analyses"))) as c:
        for path in ("/app/", "/es/app/"):
            assert '<meta name="robots" content="noindex">' in c.get(path).text, path
