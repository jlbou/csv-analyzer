"""The new analyzer (ADR-0003 phase 2): FastAPI + Jinja2, pages rendered on the server.

It serves /app/ in English and /es/app/ in Spanish (it replaced the Streamlit version:
ADR-0003, docs/phase-2-parity.md). Both addresses open the same analyses. Run:

    ANALYSES_DIR=/analyses uvicorn --factory web.app:make_app --host 0.0.0.0 --port 8082

An upload is kept as it arrives and processed in a background thread (web/store.py), so
the visitor sees the page at once and it fills in as each step finishes (analysis.js).
Endpoints are plain `def`: FastAPI runs them in a thread pool, so slow pandas work never
blocks the server's event loop.
"""
import asyncio
import contextlib
import hashlib
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool

import re
import secrets
from datetime import datetime, timezone
from urllib.parse import quote

from csv_analyzer.i18n import LANGUAGES, long_date, text, using_language, vega_locale_json
from csv_analyzer.utils.clean import CleanOptions, clean_data, to_csv_bytes
from csv_analyzer.utils.excel_out import MAX_SERVER_CELLS, ExcelLimitError, fits, to_xlsx_bytes
from csv_analyzer.utils.loader import file_stem
from csv_analyzer.utils.report import ReportOptions, add_share_header, build_report
from csv_analyzer.utils.shares import APP_URL, SHARE_BASE_URL, TTL, RateLimiter, ShareError, ShareStore
from csv_analyzer.utils.shares import ENV_VAR as SHARES_ENV_VAR
from csv_analyzer.utils.types import ColumnType
from csv_analyzer.utils.usage import is_own, log_event
from csv_analyzer.web.store import AnalysisStore
from csv_analyzer.i18n import translator
from csv_analyzer.web.charts import View
from csv_analyzer.web.views import change_message, page_context, progress_context, read_options_from, section_context

log = logging.getLogger("uvicorn.error")  # shown by `docker logs`
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CLEAN_FIELDS = ("types", "blanks", "duplicates", "empty_columns", "total_row", "spelling")




@lru_cache(maxsize=None)
def asset_url(path: str) -> str:
    """/static/<path>?v=<content hash>: a new version is a new address, so browsers never
    keep an old script or stylesheet after a deploy (Caddy lets them cache /static a day)."""
    source = (ROOT / "utils" / path) if path.startswith("vendor/") else (ROOT / "website" / "static" / path)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:10]
    return f"/static/{path}?v={digest}"

ROOT = Path(__file__).resolve().parents[1]  # the csv_analyzer package
ANALYSES_ENV_VAR = "ANALYSES_DIR"
BASE = os.environ.get("ANALYZER_BASE", "/app")
MAX_UPLOAD_MB = 30
ALLOWED_SUFFIXES = (".csv", ".tsv", ".txt", ".gz", ".xlsx", ".xls", ".ods")
SAMPLE = ROOT / "data" / "clients_purchases.csv"
# Only this site's own files (Vega runs chart expressions with vega-interpreter, so no
# 'unsafe-eval'); map tiles from Esri. Set here (not only in Caddy) so local runs and tests see it.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
       "img-src 'self' data: https://*.arcgisonline.com; connect-src 'self'; form-action 'self'; "
       "frame-ancestors 'none'; base-uri 'none'")
MAX_CONCURRENT_READS = 2
MAX_WAITING = 4  # files that may wait for a free slot; more are turned away
UPLOADS_PER_HOUR = int(os.environ.get("UPLOADS_PER_HOUR", "30"))  # per visitor address
PURGE_EVERY = 60  # seconds
# Where each language's pages live: English at the base itself, the others under /<code>.
LANGUAGE_PREFIX = {lang: "" if lang == "en" else f"/{lang}" for lang in LANGUAGES}
SITE = APP_URL.rsplit("/app", 1)[0]  # https://csv.jlbou.dev


def language_base(lang: str, base: str = BASE) -> str:
    """/app for English, /es/app for Spanish."""
    return LANGUAGE_PREFIX[lang] + base


def create_app(store: AnalysisStore, base: str = BASE, max_reads: int = MAX_CONCURRENT_READS,
               max_waiting: int = MAX_WAITING, shares: ShareStore | None = None,
               limiter: RateLimiter | None = None, local: bool = False,
               max_upload_mb: int = MAX_UPLOAD_MB) -> FastAPI:
    """local: running on the visitor's own computer (`csv-analyzer`): no upload limit per hour,
    no privacy page or share links (those belong to the public server), and / opens the tool.

    base is the English address (/app); other languages get a prefix (/es/app).
    """
    root = base
    # Files are processed in the background, at most max_reads at once; a few more may wait.
    workers = ThreadPoolExecutor(max_workers=max(max_reads, 1), thread_name_prefix="analysis")
    slots = threading.BoundedSemaphore(max_reads + max_waiting) if max_reads else None
    # One visitor can't fill the public server's queue; on your own computer, no limit.
    limiter = limiter or RateLimiter(limit=10**9 if local else UPLOADS_PER_HOUR)
    templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
    # Language-independent values; t, base and lang come with each page (see `page` below).
    templates.env.globals.update(max_mb=max_upload_mb, asset=asset_url, local=local, sharing=shares is not None)

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async def purge_forever():
            while True:
                await asyncio.to_thread(store.purge)
                await asyncio.sleep(PURGE_EVERY)

        task = asyncio.create_task(purge_forever())
        yield
        task.cancel()
        workers.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    # In production Caddy serves /static from the built site; this is for running locally.
    app.mount("/static/vendor", StaticFiles(directory=ROOT / "utils" / "vendor"), name="vendor")
    app.mount("/static", StaticFiles(directory=ROOT / "website" / "static"), name="static")

    @app.middleware("http")
    async def timing(request: Request, call_next):
        """How long each request takes, in the Server-Timing header (browser dev tools) and,
        for uploads, in the log. No names or data are logged, only durations."""
        start = time.perf_counter()
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        total = time.perf_counter() - start
        response.headers["Server-Timing"] = f"total;dur={total * 1000:.0f}"
        kind = request_kind(request)
        if kind:
            log.info("timing %s total=%.2fs status=%d", kind, total, response.status_code)
        return response

    def request_kind(request):
        """What a request was, for the timing log: never its address (ids, column names)."""
        path, query = request.url.path, request.query_params
        if path.endswith(("/analyses", "/sample")):
            return "upload"
        if "/a/" not in path:
            return None
        if path.endswith("/types"):
            return "types"
        if path.endswith("/part"):
            return f"card_{query['section']}" if query.get("section") in ("column", "compare") else "content"
        if path.endswith(("/report", "/share")):
            return None  # the report is timed where it is built
        return "page"

    def routes(lang: str):
        """Every page of the analyzer, in one language, under that language's address."""
        base = language_base(lang, root)
        t = translator(lang)
        app_url = f"{SITE}{base}"

        def page(request, template, code=200, **context):
            context.update(t=t, base=base, lang=lang, languages=other_languages(request),
                           vega_locale=vega_locale_json(lang), home=home_url, privacy_url=privacy_url)
            return templates.TemplateResponse(request, template, context, status_code=code)

        # The logo leads to the site in this language (/ or /es/); run locally there is no
        # site, so it leads to the tool itself. The privacy page has one per language too.
        home_url = f"{base}/" if local else f"{LANGUAGE_PREFIX[lang]}/"
        privacy_url = f"{LANGUAGE_PREFIX[lang]}/privacy"

        def other_languages(request):
            """The same page in the other languages: same address and choices for a page that was
            opened (GET); the analyzer's home after a form was sent (that address only takes posts)."""
            links = []
            for other in LANGUAGES:
                if other == lang:
                    continue
                other_base = language_base(other, root)
                path = request.url.path
                if request.method == "GET" and path.startswith(base):
                    url = other_base + path[len(base):] + (f"?{request.url.query}" if request.url.query else "")
                else:
                    url = other_base + "/"
                links.append({"lang": other, "name": text("lang.name", other), "url": url})
            return links

        def client_of(request):
            # Behind Caddy the visitor's address is in X-Forwarded-For (Caddy replaces any value
            # the visitor sent); without Caddy, the socket's address.
            return (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
                    or (request.client.host if request.client else "unknown"))

        def wants_json(request):
            # The upload page's script compresses the file and sends it with fetch().
            return request.headers.get("x-upload") == "fetch"

        def upload_page(request, error=None, status=200):
            if error and wants_json(request):
                return JSONResponse({"message": error}, status_code=status)
            return page(request, "upload.html", code=status, error=error)

        def own(request):
            # Your own visits (deploy/visits.py --add-me): only a flag in the usage log, never the address.
            return is_own(client_of(request))

        def run(analysis_id, size, mine=False, step="process", new_upload=True, sample=False):
            """new_upload: False for another sheet or another reading of a file already counted."""
            try:
                timings = []
                try:
                    with using_language(lang):  # a file that can't be read says why in the page's language
                        # process: a file to read; finish: another sheet of one already read
                        getattr(store, step)(analysis_id, timings)
                except Exception:
                    log.exception("processing an upload failed")  # the traceback; never the file's name
                    if new_upload:
                        log_event("upload_error", session_of(analysis_id), size_bytes=size, lang=lang, own=mine)
                    return
                log.info("timing %s %s", step, " ".join(f"{name}={sec:.2f}s" for name, sec in timings))
                if not new_upload:
                    return
                done = store.progress(analysis_id)
                if done is not None and done.status == "done":
                    log_event("upload", session_of(analysis_id), rows=done.rows, columns=len(done.columns), size_bytes=size,
                              lang=lang, own=mine, sample=sample)
                elif done is not None:
                    log_event("upload_error", session_of(analysis_id), size_bytes=size, lang=lang, own=mine)
            finally:
                slots.release()

        def start(request, content, name, sample=False):
            """Keep the file, process it in the background and go to its page straight away."""
            if not limiter.allow(client_of(request)):
                return upload_page(request, t("error.rate"), status=429)
            if slots is None or not slots.acquire(blocking=False):
                return upload_page(request, t("error.busy"), status=503)
            try:
                analysis_id = store.add_upload(content, name)
            except BaseException:
                slots.release()
                raise
            workers.submit(run, analysis_id, len(content), own(request), sample=sample)
            location = f"{base}/a/{analysis_id}"
            if wants_json(request):
                return JSONResponse({"location": location})
            return RedirectResponse(location, status_code=303)

        def session_of(analysis_id):
            # Usage counts group events by visit; an analysis is one visit. Never the file's name.
            return analysis_id[:12]

        @app.get(f"{base}/", response_class=HTMLResponse)
        def home(request: Request):
            if "delete" in request.query_params:  # a share link's delete address
                return page(request, "delete.html", share_id=request.query_params.get("delete", ""),
                            key=request.query_params.get("key", ""), result=None)
            log_event("visit", secrets.token_hex(6), lang=lang, own=own(request))
            return upload_page(request)

        @app.post(f"{base}/delete", response_class=HTMLResponse)
        async def delete_share(request: Request):
            """Asked for on purpose (a button): chat apps open links by themselves to show a preview,
            and that must not delete anything."""
            form = await request.form(max_fields=5)
            share_id, key = str(form.get("delete", "")), str(form.get("key", ""))
            deleted = shares is not None and await run_in_threadpool(shares.delete, share_id, key)
            if deleted:
                log_event("share_deleted", secrets.token_hex(6), lang=lang, own=own(request))
            return page(request, "delete.html", code=200 if deleted else 404, share_id=share_id, key=key,
                        result="done" if deleted else "failed")

        def long_date_in(when):
            with using_language(lang):
                return long_date(when)

        def report_options(analysis, view):
            """The report matches the page: same focus, comparison and colours."""
            from csv_analyzer.web.charts import report_options as options_for
            # A report of one sheet of several says which: "Ventas.xlsx (2026)".
            name = f"{analysis.name} ({analysis.sheet})" if len(analysis.sheets) > 1 else analysis.name
            return options_for(analysis.df, analysis.types, name, view, analysis.ambiguous)

        @app.get(f"{base}/a/{{analysis_id}}/report")
        def report(request: Request, analysis_id: str):
            analysis = store.get(analysis_id)
            if analysis is None:
                return page(request, "expired.html", code=404)
            start = time.perf_counter()
            with using_language(lang):
                html_text = build_report(analysis.df, analysis.types,
                                         report_options(analysis, View.from_query(request.query_params)))
            log.info("timing report total=%.2fs", time.perf_counter() - start)
            log_event("report", session_of(analysis_id), rows=analysis.df.shape[0], columns=analysis.df.shape[1], lang=lang,
                      own=own(request))
            stem = file_stem(analysis.name)
            if analysis.sheet and len(analysis.sheets) > 1:
                stem = f"{stem}_{analysis.sheet}"       # one report per sheet
            filename = f"{stem or 'data'}_report.html"
            ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)
            return Response(html_text, media_type="text/html; charset=utf-8", headers={
                "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}",
                "Cache-Control": "no-store"})

        @app.get(f"{base}/a/{{analysis_id}}/clean")
        def clean(request: Request, analysis_id: str):
            """The data as a clean CSV or Excel file, with the corrections ticked on the page (utils.clean)."""
            analysis = store.get(analysis_id)
            raw = store.raw(analysis_id) if analysis else None
            if analysis is None or raw is None:
                return page(request, "expired.html", code=404)
            ticked = request.query_params
            # the form sends every ticked box as "1"; with none ticked it still sends "sent"
            options = CleanOptions(**{name: ticked.get(name) == "1" for name in CLEAN_FIELDS}) \
                if "sent" in ticked else CleanOptions()
            start = time.perf_counter()
            cleaned, _ = clean_data(raw, analysis.df, analysis.types, options)
            body, suffix, media_type = None, "csv", "text/csv; charset=utf-8"
            if ticked.get("format") == "xlsx" and fits(*cleaned.shape, MAX_SERVER_CELLS):
                try:
                    body, suffix, media_type = to_xlsx_bytes(cleaned, analysis.types), "xlsx", XLSX_TYPE
                except ExcelLimitError:
                    pass  # a cell longer than Excel admits: the CSV holds everything
            if body is None:
                body = to_csv_bytes(cleaned)
            log.info("timing clean format=%s total=%.2fs", suffix, time.perf_counter() - start)
            log_event("clean", session_of(analysis_id), rows=len(cleaned), columns=len(cleaned.columns), lang=lang,
                      own=own(request))
            stem = file_stem(analysis.name)
            if analysis.sheet and len(analysis.sheets) > 1:
                stem = f"{stem}_{analysis.sheet}"
            filename = f"{stem or 'data'}_clean.{suffix}"
            ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "_", filename)
            return Response(body, media_type=media_type, headers={
                "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}",
                "Cache-Control": "no-store"})

        def share_page(request, analysis, view, error=None, code=200):
            expires = datetime.now(timezone.utc) + TTL
            return page(request, "share.html", code=code, analysis=analysis, id=analysis.id, name=analysis.name,
                        query=view.query(), error=error, available=shares is not None,
                        date=long_date_in(expires))

        @app.get(f"{base}/a/{{analysis_id}}/share", response_class=HTMLResponse)
        def share_form(request: Request, analysis_id: str):
            analysis = store.get(analysis_id)
            if analysis is None:
                return page(request, "expired.html", code=404)
            return share_page(request, analysis, View.from_query(request.query_params))

        @app.post(f"{base}/a/{{analysis_id}}/share", response_class=HTMLResponse)
        async def share_create(request: Request, analysis_id: str):
            analysis = await run_in_threadpool(store.get, analysis_id)
            if analysis is None:
                return page(request, "expired.html", code=404)
            view = View.from_query(request.query_params)
            form = await request.form(max_fields=5)
            if shares is None:
                return share_page(request, analysis, view, code=503)
            if form.get("agree") != "yes":
                return share_page(request, analysis, view, error=t("share.must_agree"), code=422)
            expires = datetime.now(timezone.utc) + TTL
            client = client_of(request)

            def make():
                with using_language(lang):  # the shared report, its banner and any error in this language
                    report_html = build_report(analysis.df, analysis.types, report_options(analysis, view))
                    return shares.create(add_share_header(report_html, expires, app_url), client=client)

            try:
                share = await run_in_threadpool(make)
            except ShareError as e:
                return share_page(request, analysis, view, error=str(e), code=429)
            log_event("share_created", session_of(analysis_id), rows=analysis.df.shape[0], columns=analysis.df.shape[1], lang=lang,
                      own=own(request))
            return page(request, "share_done.html", analysis=analysis, id=analysis.id, name=analysis.name,
                        query=view.query(), share_url=f"{SHARE_BASE_URL}/{share.id}",
                        delete_url=f"{app_url}/?delete={share.id}&key={share.delete_key}",
                        date=long_date_in(share.expires_at))

        @app.post(f"{base}/analyses")
        def upload(request: Request, file: UploadFile | None = File(None)):
            if file is None or not file.filename:
                return upload_page(request, t("error.missing"), status=422)
            if not file.filename.lower().endswith(ALLOWED_SUFFIXES):
                return upload_page(request, t("error.type"), status=422)
            content = file.file.read(max_upload_mb * 1024 * 1024 + 1)
            if len(content) > max_upload_mb * 1024 * 1024:
                return upload_page(request, t("error.too_big", mb=max_upload_mb), status=413)
            if not content:
                return upload_page(request, t("error.unreadable", reason=t("load.empty")), status=422)
            name = file.filename.replace("\\", "/").rsplit("/", 1)[-1][:200]
            return start(request, content, name)

        @app.post(f"{base}/sample")
        def sample(request: Request):
            return start(request, SAMPLE.read_bytes(), SAMPLE.name, sample=True)

        def body(request, analysis_id):
            """What the analysis page shows now: finished, still working, or failed."""
            progress = store.progress(analysis_id)
            if progress is None:
                return None, None
            if progress.status == "done":
                analysis = store.get(analysis_id)
                if analysis is not None:
                    return "done", page_context(analysis, t, view=View.from_query(request.query_params))
            return progress.status, progress_context(progress, t)

        @app.get(f"{base}/a/{{analysis_id}}", response_class=HTMLResponse)
        def analysis_page(request: Request, analysis_id: str):
            status, context = body(request, analysis_id)
            if status is None:
                return page(request, "expired.html", code=404)
            return page(request, "analysis.html", code=422 if status == "error" else 200, **context)

        @app.get(f"{base}/a/{{analysis_id}}/part", response_class=HTMLResponse)
        def analysis_part(request: Request, analysis_id: str, section: str | None = None):
            """The page's content alone, for analysis.js: every second while it is being made, and
            after a choice. With ?section=column or compare, only that card (cheaper to compute)."""
            if section in ("column", "compare"):
                analysis = store.get(analysis_id)
                if analysis is not None:
                    context = section_context(analysis, t, View.from_query(request.query_params), section)
                    response = page(request, f"_card_{section}.html", **context)
                    response.headers["X-Analysis-Status"] = "done"
                    response.headers["Cache-Control"] = "no-store"
                    return response
            status, context = body(request, analysis_id)
            if status is None:
                response = page(request, "expired_part.html", code=404)
                status = "expired"
            else:
                response = page(request, "_analysis_body.html", **context)
            response.headers["X-Analysis-Status"] = status
            response.headers["Cache-Control"] = "no-store"
            return response

        @app.post(f"{base}/a/{{analysis_id}}/sheet")
        async def change_sheet(request: Request, analysis_id: str):
            """Analyze another sheet of the same spreadsheet: a new analysis, from the sheets
            kept when the file was read (the file itself is gone)."""
            form = await request.form(max_fields=5)
            sheet = str(form.get("sheet", ""))[:200]
            if slots is None or not slots.acquire(blocking=False):
                return upload_page(request, t("error.busy"), status=503)
            try:
                new_id = await run_in_threadpool(store.switch_sheet, analysis_id, sheet)
            except BaseException:
                slots.release()
                raise
            if new_id is None:
                slots.release()
                return page(request, "expired.html", code=404)
            workers.submit(run, new_id, 0, own(request), "finish", False)
            return RedirectResponse(f"{base}/a/{new_id}", status_code=303)

        @app.post(f"{base}/a/{{analysis_id}}/read")
        async def read_again(request: Request, analysis_id: str):
            """Read the same file again with the visitor's choices (separator, encoding, header
            row, decimal separator) instead of the guesses: a new analysis, like another sheet."""
            form = await request.form(max_fields=8)
            options = read_options_from(form)
            if options is None:
                return page(request, "expired.html", code=400)
            if slots is None or not slots.acquire(blocking=False):
                return upload_page(request, t("error.busy"), status=503)
            try:
                new_id = await run_in_threadpool(store.reread, analysis_id, options)
            except BaseException:
                slots.release()
                raise
            if new_id is None:
                slots.release()
                return page(request, "expired.html", code=404)
            workers.submit(run, new_id, 0, own(request), "process", False)
            return RedirectResponse(f"{base}/a/{new_id}", status_code=303)

        @app.post(f"{base}/a/{{analysis_id}}/types")
        async def change_types(request: Request, analysis_id: str):
            """Change column types. The page's script sends one change (col<index>=<type>) and gets
            the page's content back; without the script, the whole list is sent and the page reloads."""
            script = request.headers.get("x-requested-with") == "fetch"
            progress = await run_in_threadpool(store.progress, analysis_id)
            if progress is None:
                return page(request, "expired_part.html" if script else "expired.html", code=404)
            if progress.status != "done" or not progress.columns:
                return page(request, "expired_part.html" if script else "expired.html", code=409)
            form = await request.form(max_fields=len(progress.columns) + 5)
            wanted = {}
            for key, value in form.items():
                if not key.startswith("col") or not key[3:].isdigit():
                    continue
                index = int(key[3:])
                if index >= len(progress.columns) or value not in ColumnType._value2member_map_:
                    return JSONResponse({"message": t("error.bad_type")}, status_code=422)
                wanted[progress.columns[index]] = ColumnType(value)
            result = await run_in_threadpool(store.set_types, analysis_id, wanted)
            if result is None:
                return page(request, "expired_part.html" if script else "expired.html", code=404)
            analysis, report = result
            if not script:
                query = f"?{request.url.query}" if request.url.query else ""
                return RedirectResponse(f"{base}/a/{analysis_id}{query}", status_code=303)
            message = change_message(report[0], analysis, t) if len(report) == 1 else None
            context = await run_in_threadpool(page_context, analysis, t, message, View.from_query(request.query_params))
            response = page(request, "_analysis_body.html", **context)
            response.headers["X-Analysis-Status"] = "done"
            response.headers["Cache-Control"] = "no-store"
            return response

        @app.get(f"{base}/healthz")
        def health():
            return {"ok": True}

    for lang in LANGUAGES:
        routes(lang)

    if local and base:
        @app.get("/", include_in_schema=False)
        def home():
            return RedirectResponse(f"{base}/", status_code=307)

    return app


def make_app() -> FastAPI:
    """Entry point for uvicorn --factory: the analyses folder comes from the environment."""
    root = os.environ.get(ANALYSES_ENV_VAR)
    if not root:
        raise RuntimeError(f"Set {ANALYSES_ENV_VAR} to the analyses folder (a tmpfs mount).")
    shares_root = os.environ.get(SHARES_ENV_VAR)
    return create_app(AnalysisStore(root), shares=ShareStore(shares_root) if shares_root else None)
