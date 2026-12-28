"""Build the static product site served by Caddy at csv.jlbou.dev.

    python -m csv_analyzer.website.build --out /path/to/folder

Writes the landing page and a 404 page in every language (English at /, Spanish at /es/),
sitemap.xml, robots.txt, llms.txt and the static assets. Everything is plain files: crawlers and AI assistants get the full text without
running JavaScript.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

from csv_analyzer.i18n import text
from csv_analyzer.website import content

HERE = Path(__file__).resolve().parent
SITE_URL = os.environ.get("SITE_URL", "https://csv.jlbou.dev").rstrip("/")
# Pages listed in the sitemap, per language (privacy is served by Caddy).
PAGES = ["/", "/privacy"]


def plain(text_with_code: str) -> str:
    """`pipx install x` -> pipx install x: for JSON-LD, where markup means nothing."""
    return text_with_code.replace("`", "")


def with_code(text_with_code: str) -> Markup:
    """`pipx install x` -> <code>pipx install x</code>, the rest escaped (a Jinja filter)."""
    parts = re.split(r"`([^`]*)`", text_with_code)
    return Markup("".join(f"<code>{escape(p)}</code>" if i % 2 else str(escape(p)) for i, p in enumerate(parts)))


def structured_data(site_url: str, lang: str = "en") -> str:
    """JSON-LD: what the tool is and the FAQ, for search engines and AI assistants."""
    c = content.for_language(lang)
    data = [
        {
            "@context": "https://schema.org",
            "@type": "WebApplication",
            "name": c.NAME,
            "alternateName": "CSV Analyzer",  # its name until December 2026
            "url": f"{site_url}{c.HOME}",
            "inLanguage": lang,
            "description": c.DESCRIPTION,
            "applicationCategory": "BusinessApplication",
            "operatingSystem": c.OS,
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
            "featureList": [title for title, _ in c.FEATURES] + c.FEATURE_EXTRA,
            "author": {"@type": "Person", "name": c.AUTHOR, "url": c.AUTHOR_URL},
            "sameAs": [c.SOURCE_URL],
        },
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "inLanguage": lang,
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}}
                for q, a in c.FAQ
            ],
        },
    ]
    # "</" can't appear inside a <script> element; JSON allows escaping the slash.
    return json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")


def llms_txt(site_url: str) -> str:
    """A plain summary for AI assistants (see llmstxt.org)."""
    lines = [f"# {content.NAME}", "", f"> {content.DESCRIPTION}", "",
             f"Open the tool: {site_url}/app/", "", "## What it does", ""]
    lines += [f"- {title}: {text}" for title, text in content.FEATURES]
    lines += ["", "## Problems it deals with", ""]
    lines += [f"- {title}: {text}" for title, text in content.PROBLEMS]
    lines += ["", "## Column types it recognizes", ""]
    lines += [f"- {name}: {how} (for example `{example}`)" for name, how, example in content.COLUMN_TYPES]
    lines += ["", "## Questions", ""]
    for q, a in content.FAQ:
        lines += [f"### {q}", "", a, ""]
    lines += ["## Links", "",
              f"- [Privacy]({site_url}/privacy): what is kept and for how long",
              f"- [Source code]({content.SOURCE_URL})",
              f"- [En español]({site_url}/es/): the same site and tool in Spanish ({site_url}/es/app/)", ""]
    return "\n".join(lines)


def sitemap(site_url: str) -> str:
    """Every page in every language, each with its translations (hreflang), as Google asks.
    No <lastmod>: the build only knows the day it runs, not when a page last changed, and
    Google ignores a lastmod that changes with every deploy (and trusts the site less)."""
    entries = []
    for path in PAGES:
        alternates = "".join(
            f'    <xhtml:link rel="alternate" hreflang="{lang}" href="{site_url}{prefix}{path}"/>\n'
            for lang, prefix in content.PREFIX.items())
        for prefix in content.PREFIX.values():
            entries.append(f"  <url><loc>{site_url}{prefix}{path}</loc>\n"
                           f"{alternates}  </url>\n")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "".join(entries) + "</urlset>\n")


def robots(site_url: str) -> str:
    # Nothing is disallowed on purpose. The tool's pages (/app/, /es/app/) carry
    # <meta name="robots" content="noindex">, and a crawler can only obey that if it may fetch
    # the page: blocked here, Google would keep the linked URL in its index with no text.
    # Analyses (/app/a/...) are at random addresses linked from nowhere, noindex too.
    return f"User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n"


def asset_url(path: str) -> str:
    """/static/<path>?v=<content hash>: a new version is a new address, so browsers never keep
    an old script or stylesheet after a deploy (Caddy lets them cache /static for a day)."""
    digest = hashlib.sha256((HERE / "static" / path).read_bytes()).hexdigest()[:10]
    return f"/static/{path}?v={digest}"


def build(out: Path, site_url: str = SITE_URL, today: date | None = None) -> list[Path]:
    today = today or date.today()
    env = Environment(loader=FileSystemLoader(HERE / "templates"),
                      autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)
    env.globals["asset"] = asset_url
    env.filters["code"] = with_code

    out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(HERE / "static", out / "static", dirs_exist_ok=True)
    # Chart and map libraries for the analyzer's pages (also embedded in downloaded reports).
    shutil.copytree(HERE.parent / "utils" / "vendor", out / "static" / "vendor", dirs_exist_ok=True)
    files = {"sitemap.xml": sitemap(site_url), "robots.txt": robots(site_url), "llms.txt": llms_txt(site_url)}
    for lang, prefix in content.PREFIX.items():
        c = content.for_language(lang)
        context = {
            "c": c, "site_url": site_url, "year": today.year,
            "structured_data": structured_data(site_url, lang),
            "alternates": [{"lang": other, "url": f"{site_url}{p}/"} for other, p in content.PREFIX.items()],
            "others": [{"lang": other, "name": content.LANGUAGE_NAMES[other], "path": f"{p}/"}
                       for other, p in content.PREFIX.items() if other != lang],
            # The drop zone's messages, in this language (landing.js reads them).
            "drop_messages": {
                "msg-size": text("upload.msg_size", lang, mb=c.MAX_UPLOAD_MB),
                "msg-type": text("error.type", lang), "msg-empty": text("upload.msg_empty", lang),
                "msg-missing": text("error.missing", lang), "msg-network": text("upload.msg_network", lang),
                "opening": text("upload.opening", lang, name="{name}"),
            },
        }
        folder = prefix.lstrip("/")
        files[f"{folder}/index.html" if folder else "index.html"] = env.get_template("index.html").render(
            **context, canonical=f"{site_url}{prefix}/")
        files[f"{folder}/404.html" if folder else "404.html"] = env.get_template("404.html").render(
            **context, canonical=None)
    written = []
    for name, page in files.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page, encoding="utf-8")
        written.append(path)
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path, help="folder to write the site into")
    args = parser.parse_args()
    for path in build(args.out):
        print(path)


if __name__ == "__main__":
    main()
