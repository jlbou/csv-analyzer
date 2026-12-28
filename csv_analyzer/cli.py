"""The `csv-checkup` command (also installed as `csv-analyzer`, the product's name).

    csv-checkup                         open the analyzer in your browser (runs on this computer)
    csv-checkup report data.csv         write data_report.html without opening anything
                                        (also .xlsx, .xls, .ods: --sheet NAME picks a sheet)
                                        (--lang es: the report in Spanish)
    csv-checkup usage | purge-shares    maintenance of the public server (see docs/deploy-vps.md)

The package is "csv-checkup" on PyPI because "csv-analyzer" was already taken there.

Nothing here sends data anywhere: the analyzer listens only on this computer (127.0.0.1)
unless --host says otherwise, and keeps analyses in a temporary folder deleted when it stops.
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import webbrowser
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

DEFAULT_PORT = 8765
LOCAL_MAX_MB = 500  # largest file, sent or decompressed, when running on your own computer


from csv_analyzer.i18n import LANGUAGES

def _version() -> str:
    try:
        return version("csv-checkup")
    except PackageNotFoundError:  # running from a checkout that isn't installed
        return "dev"


def _report_name(source: Path, sheet: str | None = None, suffix: str = "_report.html") -> str:
    from csv_analyzer.utils.loader import file_stem
    stem = file_stem(source.name)
    if sheet:
        stem = f"{stem}_{sheet}"
    return f"{stem or 'data'}{suffix}"


def _read(args):
    """The file read and typed as the analyzer does (report and clean): (loaded, types, df,
    failed), or the exit code after saying what's wrong."""
    from csv_analyzer.utils.loader import CSVLoadError, ReadOptions, load_csv
    from csv_analyzer.utils.types import apply_types, infer_column_types

    source = Path(args.file)
    if not source.is_file():
        print(f"error: {source} is not a file", file=sys.stderr)
        return 2
    try:
        options = ReadOptions(separator="\t" if args.sep == "tab" else args.sep, encoding=args.encoding,
                              header_row=args.header_row, decimal=args.decimal)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    try:
        loaded = load_csv(source, max_bytes=args.max_mb * 1024 * 1024, sheet=args.sheet, options=options)
    except CSVLoadError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    types = infer_column_types(loaded.df, args.decimal)
    df, failed = apply_types(loaded.df, types, args.decimal)
    return loaded, types, df, failed


def _describe(source: Path, loaded, df) -> None:
    how = (f"sheet {loaded.sheet!r}, header on row {loaded.header_row}" if loaded.is_spreadsheet
           else f"separator {loaded.separator!r}, encoding {loaded.encoding}"
                + (f", header on row {loaded.header_row}" if loaded.header_row > 1 else ""))
    print(f"{source.name}: {df.shape[0]:,} rows, {df.shape[1]} columns ({how})", file=sys.stderr)
    if loaded.merged_filled:
        print(f"  empty cells filled in from merged cells: {loaded.merged_filled:,}", file=sys.stderr)
    if loaded.repeated_headers:
        print(f"  {loaded.repeated_headers:,} line{'s' if loaded.repeated_headers > 1 else ''} that repeated the header left out",
              file=sys.stderr)
    if loaded.is_spreadsheet and len(loaded.sheets) > 1:
        others = ", ".join(name for name in loaded.sheets if name != loaded.sheet)
        print(f"  other sheets with data: {others} (choose one with --sheet)", file=sys.stderr)


# --------------------------------------------------------------------------- report

def report(args) -> int:
    """Load a file, detect its types and write the same HTML report the analyzer downloads."""
    from csv_analyzer.i18n import using_language
    from csv_analyzer.utils.chart_helpers import PALETTES
    from csv_analyzer.utils.report import build_report
    from csv_analyzer.utils.types import ambiguous_thousands
    from csv_analyzer.web.charts import View, report_options

    source = Path(args.file)
    if args.palette and args.palette not in PALETTES:
        print(f"error: unknown palette {args.palette!r}; choose one of: {', '.join(PALETTES)}", file=sys.stderr)
        return 2
    read = _read(args)
    if isinstance(read, int):
        return read
    loaded, types, df, failed = read
    raw = loaded.df
    for column in (args.focus, args.group):
        if column and column not in raw.columns:
            print(f"error: no column named {column!r}. Columns: {', '.join(map(str, raw.columns))}", file=sys.stderr)
            return 2

    view = View(focus=args.focus, group=args.group, agg=args.agg, palette=args.palette)
    several = loaded.is_spreadsheet and len(loaded.sheets) > 1
    name = f"{source.name} ({loaded.sheet})" if several else source.name   # as the analyzer names it
    # The report's own words and number format follow --lang; these messages stay in English.
    with using_language(args.lang):
        html = build_report(df, types, report_options(df, types, name, view,
                                                       {} if args.decimal else ambiguous_thousands(raw, types)))

    out = Path(args.output) if args.output else Path.cwd() / _report_name(source, loaded.sheet if several else None)
    out.write_text(html, encoding="utf-8")
    _describe(source, loaded, df)
    for column, count in failed.items():
        if count:
            print(f"  {column}: {count:,} values could not be read as {types[column].value} and were left empty",
                  file=sys.stderr)
    print(out)  # on stdout alone, so a script can use it
    return 0


# --------------------------------------------------------------------------- clean

def clean(args) -> int:
    """Write the data as a clean CSV, as the analyzer's "Download clean CSV" does."""
    from csv_analyzer.utils.clean import CleanOptions, clean_data, to_csv_bytes

    source = Path(args.file)
    read = _read(args)
    if isinstance(read, int):
        return read
    loaded, types, df, _ = read
    options = CleanOptions(types=not args.no_types, blanks=not args.no_blanks,
                           duplicates=not args.keep_duplicates, empty_columns=not args.keep_empty_columns,
                           total_row=args.remove_total, spelling=args.one_spelling)
    cleaned, summary = clean_data(loaded.df, df, types, options)
    several = loaded.is_spreadsheet and len(loaded.sheets) > 1
    out = Path(args.output) if args.output else \
        Path.cwd() / _report_name(source, loaded.sheet if several else None, "_clean.csv")
    if out.resolve() == source.resolve():
        print("error: the clean file would replace the original; choose another name with -o", file=sys.stderr)
        return 2
    if out.suffix.lower() == ".xlsx":
        from csv_analyzer.utils.excel_out import ExcelLimitError, to_xlsx_bytes
        try:
            out.write_bytes(to_xlsx_bytes(cleaned, types))
        except ExcelLimitError:
            print("error: the data doesn't fit in an Excel sheet; write a .csv instead", file=sys.stderr)
            return 1
    else:
        out.write_bytes(to_csv_bytes(cleaned))

    _describe(source, loaded, df)
    log = sys.stderr
    if summary.reformatted:
        print(f"  {summary.reformatted:,} numbers, dates or yes/no values written the same way", file=log)
    if summary.trimmed:
        print(f"  {summary.trimmed:,} values with spaces around them trimmed", file=log)
    if summary.emptied:
        print(f"  {summary.emptied:,} cells holding only \"-\" or \"?\" left empty", file=log)
    for column, count in summary.kept_as_text.items():
        kind = {"numeric": "numbers", "datetime": "dates"}.get(types[column].value, types[column].value)
        print(f"  {column}: {count:,} value{'s' if count > 1 else ''} not read as {kind}, kept as written", file=log)
    if summary.duplicate_rows:
        print(f"  {summary.duplicate_rows:,} duplicated row{'s' if summary.duplicate_rows > 1 else ''} removed", file=log)
    if summary.total_rows:
        print("  the total row removed", file=log)
    if summary.respelled:
        print(f"  {summary.respelled:,} values changed to their most frequent spelling", file=log)
    if summary.empty_columns:
        print(f"  empty columns removed: {', '.join(summary.empty_columns)}", file=log)
    print(out)  # on stdout alone, so a script can use it
    return 0


# --------------------------------------------------------------------------- serve

def _free_port(host: str, wanted: int) -> int:
    """The wanted port, or the next free one (another analyzer may already be running)."""
    for port in range(wanted, wanted + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    raise SystemExit(f"error: no free port between {wanted} and {wanted + 19}")


def _open_when_ready(host: str, port: int, url: str) -> None:
    def wait_and_open():
        for _ in range(100):  # up to 10 s
            try:
                with socket.create_connection((host, port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        webbrowser.open(url)
    threading.Thread(target=wait_and_open, daemon=True).start()


def serve(args) -> int:
    """Run the analyzer for this computer only, and open it in the browser."""
    import uvicorn

    from csv_analyzer.web.app import create_app
    from csv_analyzer.web.store import AnalysisStore

    folder = Path(tempfile.mkdtemp(prefix="csv-analyzer-"))
    try:
        store = AnalysisStore(folder, max_file_bytes=args.max_mb * 1024 * 1024)
        app = create_app(store, local=True, max_upload_mb=args.max_mb)
        port = _free_port(args.host, args.port)
        url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '') else args.host}:{port}/app/"
        print(f"CSV Analyzer {_version()} is running at {url}  (Ctrl+C to stop)")
        if args.host not in ("127.0.0.1", "localhost"):
            print(f"warning: listening on {args.host}: other computers on your network can open it.")
        if not args.no_browser:
            _open_when_ready("127.0.0.1" if args.host in ("0.0.0.0", "") else args.host, port, url)
        uvicorn.run(app, host=args.host, port=port, log_level="warning")
    finally:
        shutil.rmtree(folder, ignore_errors=True)  # the analyses go with the analyzer
    return 0


# --------------------------------------------------------------------------- server maintenance

def usage(args) -> int:
    from csv_analyzer.utils import usage as usage_log
    usage_log.main(["usage", *([args.file] if args.file else [])])
    return 0


def purge_shares(args) -> int:
    from csv_analyzer.utils import shares
    if shares.store_from_env() is None:
        print(f"error: set {shares.ENV_VAR} to the share links folder", file=sys.stderr)
        return 2
    shares.main(["shares", "purge"])
    return 0


# --------------------------------------------------------------------------- entry point

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=Path(sys.argv[0]).stem if Path(sys.argv[0]).stem in ("csv-checkup", "csv-analyzer") else "csv-checkup",
        description="Analyze CSV and Excel files on your own computer: summary, data quality checks and "
                    "interactive charts. With no command, opens the analyzer in your browser.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {_version()}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    def serve_options(p):
        p.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port to listen on (default {DEFAULT_PORT}, or the next free one)")
        p.add_argument("--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1: this computer only)")
        p.add_argument("--no-browser", action="store_true", help="don't open the browser")
        p.add_argument("--max-mb", type=int, default=LOCAL_MAX_MB, help=f"largest file, in MB (default {LOCAL_MAX_MB})")
        p.set_defaults(handler=serve)

    serve_options(parser)
    serve_options(commands.add_parser("serve", help="open the analyzer in your browser (the default)"))

    def read_options(p):
        p.add_argument("file", help="a .csv, .xlsx, .xls, .ods, .tsv, .txt or .csv.gz file")
        p.add_argument("--sheet", help="spreadsheets: the sheet to analyze (default: the first one with data)")
        p.add_argument("--sep", choices=(",", ";", "tab", "|"), help="CSV: the separator, instead of detecting it")
        p.add_argument("--encoding", choices=("utf-8-sig", "cp1252", "latin-1", "utf-16"),
                       help="CSV: the encoding, instead of detecting it")
        p.add_argument("--header-row", type=int, metavar="N",
                       help="the header's row number (CSV: line N; spreadsheets: the row number shown), "
                            "instead of finding it")
        p.add_argument("--decimal", choices=(",", "."),
                       help="the decimal separator of every number, instead of deciding it column by column")
        p.add_argument("--max-mb", type=int, default=LOCAL_MAX_MB, help=f"largest file, in MB (default {LOCAL_MAX_MB})")

    p = commands.add_parser("report", help="write the HTML report of a CSV or Excel file",
                            description="Write a self-contained HTML report (the one the analyzer downloads).")
    read_options(p)
    p.add_argument("-o", "--output", help="where to write it (default: <file name>_report.html here)")
    p.add_argument("--focus", help="the numeric column to explain (default: guessed from the names)")
    p.add_argument("--group", help="the column to group by in the relationship chart")
    p.add_argument("--agg", choices=("mean", "sum", "median", "count"), help="how to combine values per group")
    p.add_argument("--palette", help="chart colours: green (default), blue, teal, violet or amber")
    p.add_argument("--lang", choices=LANGUAGES, default="en",
                   help="language of the report: en (default) or es (Spanish, with 1.234,5 numbers)")
    p.set_defaults(handler=report)

    p = commands.add_parser("clean", help="write the data as a clean CSV (UTF-8, commas)",
                            description="Write the data as a clean CSV: numbers, dates and yes/no written one way, "
                                        "spaces and \"-\" cells cleared, duplicated rows and empty columns removed. "
                                        "A value that doesn't fit its column's type is kept as written.")
    read_options(p)
    p.add_argument("-o", "--output", help="where to write it (default: <file name>_clean.csv here); "
                   "a name ending in .xlsx writes an Excel file")
    p.add_argument("--no-types", action="store_true", help="keep numbers, dates and yes/no as written")
    p.add_argument("--no-blanks", action="store_true", help="keep spaces around values and \"-\" or \"?\" cells")
    p.add_argument("--keep-duplicates", action="store_true", help="keep duplicated rows")
    p.add_argument("--keep-empty-columns", action="store_true", help="keep columns without any value")
    p.add_argument("--remove-total", action="store_true", help="remove the row that adds up the others (\"TOTAL\")")
    p.add_argument("--one-spelling", action="store_true",
                   help="write each value one way, the most frequent (barcelona, BARCELONA: Barcelona)")
    p.set_defaults(handler=clean)

    p = commands.add_parser("usage", help="(server) daily usage counts from USAGE_LOG")
    p.add_argument("file", nargs="?", help="the usage log (default: $USAGE_LOG)")
    p.set_defaults(handler=usage)

    p = commands.add_parser("purge-shares", help="(server) delete expired share links in SHARES_DIR")
    p.set_defaults(handler=purge_shares)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
