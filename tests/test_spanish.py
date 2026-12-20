"""The analyzer in Spanish at /es/app/: same analyses, Spanish words, Spanish numbers."""
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from csv_analyzer.web.app import create_app
from csv_analyzer.web.store import AnalysisStore
sys.path.insert(0, str(Path(__file__).parent))  # the helpers of test_web.py
from test_web import BCN, CSV, specs, wait_done  # noqa: E402


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(AnalysisStore(tmp_path / "analyses")), follow_redirects=False) as c:
        yield c


def open_in(client, base, content=CSV, name="prices.csv"):
    location = client.post(f"{base}/analyses", files={"file": (name, content, "text/csv")}).headers["location"]
    wait_done(client, location)
    return location


def test_the_upload_page_in_spanish_links_to_english(client):
    page = client.get("/es/app/").text
    assert '<html lang="es"' in page
    assert "Analiza un archivo CSV" in page and 'action="/es/app/analyses"' in page
    assert 'href="/app/" hreflang="en"' in page
    assert 'data-msg-empty="El archivo está vacío."' in page          # the drop zone's messages
    english = client.get("/app/").text
    assert '<html lang="en"' in english and 'href="/es/app/" hreflang="es"' in english


def test_an_analysis_opened_in_spanish_stays_in_spanish(client):
    location = open_in(client, "/es/app")
    assert location.startswith("/es/app/a/")
    page = client.get(location + "?focus=price").text
    assert "Columnas" in page and "Filas duplicadas" in page
    assert 'id="vega-locale"' in page and '"decimal": ","' in page   # Vega draws Spanish numbers
    # The same analysis in English, with the same choices.
    analysis_id = location.rsplit("/", 1)[1]
    assert f'href="/app/a/{analysis_id}?focus=price" hreflang="en"' in page
    english = client.get(f"/app/a/{analysis_id}?focus=price").text
    assert "Duplicated rows" in english and 'id="vega-locale"' not in english


def test_spanish_numbers_and_chart_words(client):
    big = ("price,city\n" + "".join(f"{i * 1.5},{'ab'[i % 2]}\n" for i in range(1200))).encode()
    location = open_in(client, "/es/app", big, "big.csv")
    page = client.get(location).text
    assert re.search(r"\d\.\d{3} filas", page)                          # 1.234 filas, not 1,234
    titles = " ".join(spec.get("title", {}).get("text", "") if isinstance(spec.get("title"), dict) else ""
                      for spec in specs(page).values())
    assert "Distribución de" in titles or "Valores más frecuentes de" in titles or "Correlación" in titles


def test_the_report_follows_the_page_s_language(client):
    location = open_in(client, "/es/app")
    report = client.get(location + "/report").text
    assert '<html lang="es">' in report and "Calidad de los datos" in report
    assert '"decimal": ","' in report                                  # the charts' locale
    english = client.get(location.replace("/es/app", "/app") + "/report").text
    assert '<html lang="en">' in english and "Data quality" in english


def test_a_file_that_cant_be_read_says_why_in_spanish(client):
    location = client.post("/es/app/analyses", files={"file": ("x.csv", b"a,b\n", "text/csv")}).headers["location"]
    part = wait_done(client, location)
    assert part.headers["X-Analysis-Status"] == "error"
    assert "cabecera" in part.text                                     # "tiene cabecera, pero ninguna fila"


def test_errors_before_the_upload_are_in_spanish(client):
    missing = client.post("/es/app/analyses", headers={"X-Upload": "fetch"})
    assert missing.json()["message"].startswith("No ha llegado ningún archivo")
    wrong = client.post("/es/app/analyses", files={"file": ("x.pdf", b"%PDF", "application/pdf")},
                        headers={"X-Upload": "fetch"})
    assert "Solo se pueden analizar" in wrong.json()["message"]


def test_cards_are_kept_apart_per_language(client):
    location = open_in(client, "/es/app", BCN, "bcn.csv")
    analysis_id = location.rsplit("/", 1)[1]
    spanish = client.get(f"/es/app/a/{analysis_id}").text
    english = client.get(f"/app/a/{analysis_id}").text
    assert "Detalle de la columna" in spanish and "Column details" in english
    assert "Detalle de la columna" not in english


def test_sharing_in_spanish(tmp_path):
    from csv_analyzer.utils.shares import ShareStore
    shares = ShareStore(tmp_path / "shares")
    with TestClient(create_app(AnalysisStore(tmp_path / "a"), shares=shares), follow_redirects=False) as client:
        location = open_in(client, "/es/app")
        form = client.get(location + "/share").text
        assert "Compartir este informe" in form and re.search(r"hasta el \d+ de [a-z]+ de \d{4}", form)
        done = client.post(location + "/share", data={"agree": "yes"}).text
        assert "Tu enlace está listo" in done and "/es/app/?delete=" in done
        published = next((tmp_path / "shares" / "public").glob("*.html")).read_text(encoding="utf-8")
        assert '<html lang="es">' in published and "Compartido con" in published and "/es/app" in published
        refused = client.post(location + "/share", data={}).text
        assert "Marca primero la casilla" in refused


def test_the_delete_page_in_spanish(client):
    page = client.get("/es/app/?delete=abc&key=k").text
    assert "Borrar un informe compartido" in page and 'action="/es/app/delete"' in page


def test_every_text_the_templates_use_exists_in_spanish():
    from pathlib import Path
    from csv_analyzer.i18n import TEXTS
    templates = Path(__file__).resolve().parents[1] / "csv_analyzer" / "web" / "templates"
    keys = {m.group(1) for f in templates.glob("*.html")
            for m in re.finditer(r"""\bt\(["']([a-z_.%0-9]+)["']""", f.read_text(encoding="utf-8"))}
    keys = {k for k in keys if not k.endswith(".")}  # t("stats." ~ h): built from a name
    assert keys and keys <= set(TEXTS["es"]), keys - set(TEXTS["es"])


def test_the_spanish_tool_links_the_spanish_site(client):
    page = client.get("/es/app/").text
    assert '<a class="brand" href="/es/"' in page and 'href="/es/privacy"' in page
    english = client.get("/app/").text
    assert '<a class="brand" href="/"' in english and 'href="/privacy"' in english


def test_run_locally_the_logo_stays_in_the_tool(tmp_path):
    app = create_app(AnalysisStore(tmp_path / "analyses"), local=True)
    with TestClient(app, follow_redirects=False) as c:
        assert '<a class="brand" href="/es/app/"' in c.get("/es/app/").text
        assert '<a class="brand" href="/app/"' in c.get("/app/").text
