"""The static product site: what crawlers and AI assistants get without running JavaScript."""
import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest

from csv_analyzer.website import content
from csv_analyzer.website.build import build

SITE = "https://csv.jlbou.dev"


class Page(HTMLParser):
    """Collects what the tests look at: tags with attributes, headings and JSON-LD."""

    def __init__(self, html):
        super().__init__()
        self.html = html
        self.tags, self.h1, self.json_ld = [], [], []
        self._in, self._text = None, []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag == "h1" or (tag == "script" and attrs.get("type") == "application/ld+json"):
            self._in, self._text = tag, []

    def handle_data(self, data):
        if self._in:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == self._in:
            text = "".join(self._text).strip()
            (self.h1 if tag == "h1" else self.json_ld).append(text)
            self._in = None

    def find(self, tag, **attrs):
        return [a for t, a in self.tags if t == tag and all(a.get(k) == v for k, v in attrs.items())]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    build(out, site_url=SITE, today=date(2026, 12, 14))
    return out


@pytest.fixture(scope="module")
def home(site):
    return Page((site / "index.html").read_text(encoding="utf-8"))


def test_home_page_has_what_search_engines_read(home):
    assert len(home.h1) == 1
    assert home.find("link", rel="canonical")[0]["href"] == f"{SITE}/"
    description = home.find("meta", name="description")[0]["content"]
    assert 70 <= len(description) <= 200
    for prop in ("og:title", "og:description", "og:url"):
        assert home.find("meta", property=prop), prop
    assert not home.find("meta", name="robots")  # indexable


def test_the_example_opens_from_the_home_page_in_one_click(site):
    for path, address in (("index.html", "/app/sample"), ("es/index.html", "/es/app/sample")):
        page = Page((site / path).read_text(encoding="utf-8"))
        assert page.find("form", action=address, method="post"), path


def test_structured_data_describes_the_tool_and_the_faq(home):
    data = json.loads(home.json_ld[0])
    kinds = {item["@type"]: item for item in data}
    assert kinds["WebApplication"]["isAccessibleForFree"] is True
    questions = [q["name"] for q in kinds["FAQPage"]["mainEntity"]]
    assert questions == [q for q, _ in content.FAQ]


def test_the_faq_text_is_in_the_page_itself(site):
    html = (site / "index.html").read_text(encoding="utf-8")
    for question, _ in content.FAQ:
        assert question in html


def test_drop_zone_posts_the_file_to_the_analyzer(home):
    form = home.find("form", id="drop")[0]
    assert form["action"] == "/app/analyses" and form["method"] == "post"
    assert form["enctype"] == "multipart/form-data"
    assert home.find("input", type="file", name="file")


def test_no_resource_is_loaded_from_another_site(site, home):
    """Fonts and scripts are served from this site: no visitor's address goes to a third party."""
    for tag, attr in (("link", "href"), ("script", "src"), ("img", "src")):
        for attrs in home.find(tag):
            url = attrs.get(attr)
            if url and attrs.get("rel") not in ("canonical", "alternate"):
                assert url.startswith("/"), url
                assert (site / url.split("?")[0].lstrip("/")).exists(), url
    css = (site / "static" / "style.css").read_text(encoding="utf-8")
    for url in re.findall(r'url\("?([^")]+)"?\)', css):
        assert url.startswith("/static/") and (site / url.lstrip("/")).exists(), url


def test_no_inline_scripts_or_styles(site):
    """The site's Content-Security-Policy allows only files from the site itself."""
    for name in ("index.html", "404.html", "csv-one-column.html", "es/csv-una-columna.html"):
        page = Page((site / name).read_text(encoding="utf-8"))
        assert not [a for t, a in page.tags if "style" in a], name
        for attrs in page.find("script"):
            assert attrs.get("src") or attrs.get("type") == "application/ld+json", name
        assert not [a for t, a in page.tags for k in a if k.startswith("on")], name


def test_sitemap_robots_and_llms_txt(site):
    urls = [loc.text for loc in ET.parse(site / "sitemap.xml").getroot().iter()
            if loc.tag.endswith("loc")]
    assert urls == [f"{SITE}/", f"{SITE}/es/", f"{SITE}/csv-one-column", f"{SITE}/es/csv-una-columna", f"{SITE}/privacy", f"{SITE}/es/privacy"]
    assert 'hreflang="es" href="https://csv.jlbou.dev/es/"' in (site / "sitemap.xml").read_text(encoding="utf-8")
    assert "<lastmod>" not in (site / "sitemap.xml").read_text(encoding="utf-8")   # no date it can't know
    robots = (site / "robots.txt").read_text(encoding="utf-8")
    assert f"Sitemap: {SITE}/sitemap.xml" in robots and "Disallow" not in robots   # the tool says noindex itself
    llms = (site / "llms.txt").read_text(encoding="utf-8")
    assert llms.startswith("# CSV Checkup\n\n> ") and f"{SITE}/app/" in llms


def test_the_404_page_is_not_indexed(site):
    page = Page((site / "404.html").read_text(encoding="utf-8"))
    assert page.find("meta", name="robots")[0]["content"] == "noindex"
    assert not page.find("link", rel="canonical")


def test_the_font_licence_ships_with_the_font():
    fonts = Path(__file__).resolve().parents[1] / "csv_analyzer" / "website" / "static" / "fonts"
    assert "SIL Open Font License" in (fonts / "LICENSE-schibsted-grotesk").read_text(encoding="utf-8")


def test_the_product_name_is_spelled_one_way(site):
    for path in site.rglob("*"):
        if path.suffix in {".html", ".txt", ".xml", ".js", ".css"}:
            text = path.read_text(encoding="utf-8")
            assert "CSV Analyser" not in text and "analyser" not in text.replace("csv-analyser", ""), path
            # the old name, only where search engines are told it is the same thing
            assert "CSV Analyzer" not in text.replace('"alternateName": "CSV Analyzer"', ""), path
            assert "Check-up" not in text and "CheckUp" not in text and "CSV Check-" not in text, path


def test_the_analyzer_and_the_reports_use_the_same_name():
    from csv_analyzer.i18n import LANGUAGES, using_language, text
    for lang in LANGUAGES:
        with using_language(lang):
            assert text("app.title") == content.NAME
            assert content.NAME in text("report.title", name="x") and content.NAME in text("report.footer", date="x")


def test_the_title_starts_with_the_name_and_fits_in_search_results(site):
    title = re.search(r"<title>(.*?)</title>", (site / "index.html").read_text(encoding="utf-8")).group(1)
    assert title.startswith("CSV Checkup") and len(title) <= 60


def test_shared_links_show_a_picture(site, home):
    image = home.find("meta", property="og:image")[0]["content"]
    assert image == f"{SITE}/static/og.png"  # absolute: apps that show previews need the full address
    png = (site / "static" / "og.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
    assert (width, height) == (1200, 630)
    assert home.find("meta", name="twitter:card")[0]["content"] == "summary_large_image"


def test_scripts_and_styles_change_address_when_they_change(home):
    """Browsers may keep /static for a day: a new version must be a new address."""
    for tag, attr in (("link", "href"), ("script", "src")):
        for attrs in home.find(tag):
            url = attrs.get(attr, "")
            if url.endswith((".css", ".js")) or "?v=" in url:
                assert re.search(r"\.(css|js)\?v=[0-9a-f]{10}$", url), url


# ------------------------------------------------------------------- Spanish

@pytest.fixture
def spanish(site):
    return Page((site / "es" / "index.html").read_text(encoding="utf-8"))


def test_the_spanish_home_page(spanish):
    html = spanish.html
    assert '<html lang="es">' in html and "Sube un CSV<br>Mira lo que contiene<" in html and "Suelta" not in html
    assert spanish.find("form", id="drop")[0]["action"] == "/es/app/analyses"
    assert spanish.find("form", id="drop")[0]["data-msg-empty"] == "El archivo está vacío."
    assert spanish.find("link", rel="canonical")[0]["href"] == f"{SITE}/es/"
    assert 'href="/es/privacy"' in html and 'href="/es/app/"' in html and 'href="/" hreflang="en"' in html


def test_both_languages_point_at_each_other(site, home, spanish):
    for page in (home, spanish):
        alternates = {a["hreflang"]: a["href"] for a in page.find("link", rel="alternate")}
        assert alternates == {"en": f"{SITE}/", "es": f"{SITE}/es/", "x-default": f"{SITE}/"}


def test_every_language_has_every_word():
    from csv_analyzer.website.content import LANGUAGES
    english = LANGUAGES["en"]
    for lang, words in LANGUAGES.items():
        assert set(words) == set(english), lang
        for key, value in english.items():
            if isinstance(value, list):
                assert len(words[key]) == len(value), (lang, key)


def test_install_commands_are_shown_as_code(site):
    html = (site / "es" / "index.html").read_text(encoding="utf-8")
    assert "<code>pipx install csv-checkup</code>" in html and "`" not in html.split("<main")[1]


def test_the_spanish_404_page(site):
    page = Page((site / "es" / "404.html").read_text(encoding="utf-8"))
    assert "Esta página no existe" in page.html and page.find("meta", name="robots")[0]["content"] == "noindex"


def test_each_language_shares_its_own_picture(site):
    spanish = Page((site / "es" / "index.html").read_text(encoding="utf-8"))
    assert spanish.find("meta", property="og:image")[0]["content"] == f"{SITE}/static/og-es.png"
    png = (site / "static" / "og-es.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and png[16:24] == (1200).to_bytes(4, "big") + (630).to_bytes(4, "big")


@pytest.mark.parametrize("lang", ["en", "es"])
def test_the_example_beside_the_title_is_what_the_tool_does(lang):
    from csv_analyzer.utils.clean import CleanOptions, clean_data
    from csv_analyzer.utils.loader import load_csv
    from csv_analyzer.utils.types import apply_types, infer_column_types
    c = content.for_language(lang)
    raw = load_csv("\n".join(c.ART_RAW).encode()).df
    types = infer_column_types(raw)
    cleaned, _ = clean_data(raw, apply_types(raw, types)[0], types, CleanOptions(total_row=True, spelling=True))
    assert list(cleaned.columns) == c.ART_HEAD
    assert [tuple(row) for row in cleaned.itertuples(index=False)] == c.ART_ROWS
    assert [types[name].value for name in c.ART_HEAD] == ["datetime", "categorical", "categorical", "numeric"]


def test_the_problems_are_on_the_page_and_in_llms_txt(site, home, spanish):
    llms = (site / "llms.txt").read_text(encoding="utf-8")
    for title, _ in content.PROBLEMS:
        assert title in home.html and title in llms
    assert "La suma sale el doble" in spanish.html


# ------------------------------------------------------------------- the guide

GUIDES = {"en": "csv-one-column.html", "es": "es/csv-una-columna.html"}


@pytest.mark.parametrize("lang", ["en", "es"])
def test_the_guide_is_a_page_of_its_own(site, lang):
    page = Page((site / GUIDES[lang]).read_text(encoding="utf-8"))
    guide, address = content.for_language(lang).GUIDE, SITE + "/" + GUIDES[lang].removesuffix(".html")
    assert page.h1 == [guide["H1"]] and f"<title>{guide['TITLE']}</title>" in page.html and len(guide["TITLE"]) <= 60
    assert 70 <= len(page.find("meta", name="description")[0]["content"]) <= 160
    assert page.find("link", rel="canonical")[0]["href"] == address == page.find("meta", property="og:url")[0]["content"]
    assert {a["hreflang"]: a["href"] for a in page.find("link", rel="alternate")} == {
        "en": f"{SITE}/csv-one-column", "es": f"{SITE}/es/csv-una-columna", "x-default": f"{SITE}/csv-one-column"}
    assert not page.find("meta", name="robots") and json.loads(page.json_ld[0])["url"] == address
    assert page.find("form", id="drop")[0]["action"] == content.for_language(lang).APP + "analyses"
    assert "**" not in page.html and "`" not in page.html.split("<main")[1]
    home = Page((site / ("index.html" if lang == "en" else "es/index.html")).read_text(encoding="utf-8"))
    assert len(home.find("a", href=address.removeprefix(SITE))) == 2                      # the problems and the footer


def test_the_guide_has_the_same_parts_in_both_languages():
    english, spanish = (content.for_language(lang).GUIDE for lang in ("en", "es"))
    assert set(english) == set(spanish)
    assert [len(steps) for _, _, steps in english["SECTIONS"]] == [len(steps) for _, _, steps in spanish["SECTIONS"]]


@pytest.mark.parametrize("lang", ["en", "es"])
def test_the_tool_does_what_the_guide_says(lang):
    """Columns split, amounts and accents right and the zeros of the codes kept."""
    from csv_analyzer.utils.clean import CleanOptions, clean_data
    from csv_analyzer.utils.loader import load_csv
    from csv_analyzer.utils.types import apply_types, infer_column_types
    header, first, second = content.for_language(lang).GUIDE["ROWS"]
    separator = ";" if ";" in header else ","
    raw = load_csv("\n".join([header, first, second, separator.join(["2026-11-05", "Málaga", "01002", "9,99" if separator == ";" else "9.99"])]).encode()).df
    types = infer_column_types(raw)
    typed = apply_types(raw, types)[0]
    cleaned, _ = clean_data(raw, typed, types, CleanOptions())
    assert typed.iloc[:, 3].tolist() == [1234.5, 3.5, 9.99]             # where Excel may read 123450
    assert cleaned.iloc[:, 2].tolist() == [first.split(separator)[2], second.split(separator)[2], "01002"]
    assert cleaned.iloc[2, 1] == "Málaga" and types[cleaned.columns[3]].value == "numeric"


def test_the_guide_counts_as_a_page_in_the_visits():
    source = (Path(__file__).resolve().parents[1] / "deploy" / "visits.py").read_text(encoding="utf-8")
    for lang in ("en", "es"):
        assert f"^{content.guide_path(lang)}$" in source
