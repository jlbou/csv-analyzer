# Changelog

All notable changes to this project. Versions follow [semantic versioning](https://semver.org).

## Unreleased

- The histogram of a column no longer overflows the column details card (it was cut on the right, with a scroll bar): it takes the width there is. The median's label no longer sits on top of the tallest bar.
- Tests run in parallel (pytest-xdist, `-n auto`), use httpx2 for FastAPI's TestClient (no more Starlette deprecation warning) and treat any deprecation warning as a failure.

- "Download the data, cleaned": a CSV (UTF-8 with BOM, commas) with numbers, dates and yes/no written one way (1234.5, 2026-12-21, true), spaces around values and cells holding only "-" or "?" cleared, duplicated rows and empty columns removed. Each correction is a box ticked by default; a value that doesn't fit its column's type is kept as written, so nothing is lost. On the command line: `csv-checkup clean`. Downloads are counted in `stats` ("cleans").

- "Doesn't look right? Read the file again": choose the separator, the encoding, the header row and the decimal separator when the guess was wrong. The file is read again as a new analysis, so the first one stays as it was. On the command line: `--sep`, `--encoding`, `--header-row`, `--decimal`. To make this possible the online version now keeps the file as sent for as long as its analysis (30 minutes after the last click, in memory), instead of deleting it once read; the privacy page says so.

- Excel (.xlsx, .xls) and OpenDocument (.ods) spreadsheets, read with [python-calamine](https://github.com/dimastbk/python-calamine). The table is found below a title or notes; every sheet with data can be analyzed (a selector on the page, `--sheet` on the command line). Spreadsheets are read like CSVs, every value as text first, so types are detected the same way.
- Time charts mark an incomplete first or last month or year (the data starts or ends partway through it) with a dashed line, a hollow point and a sentence under the title, so a half month doesn't look like a fall. Only totals (rows, sums, counts) are marked: a part of a month doesn't lower its mean.
- Months or years without rows show as 0 on totals over time, instead of the line jumping over them. The first and last points are no longer cut in half by the edge of the chart, and monthly axes always show the year.
- The data checks warn when every value of a numeric column is like "1,234" or "12": it was read with a decimal comma (1.234), and the file can't say whether the comma separates thousands instead.
- Charts are green by default, in the site's own green (#0B6B52); blue, teal, violet and amber are still in the picker and `--palette`.
- A design pass after [unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky: headings at weight 600 instead of 800, spacing on a 4px grid, controls with 8px corners and cards with 12px, and the home page headline without full stops.

## 0.2.0 — 2026-12-17

The analyzer in Spanish, and a stricter security policy.

- Spanish: the analyzer at `/es/app/` and the site at `/es/`, with Spanish number format (1.234,5) in tables and charts.
- `csv-checkup report --lang es` writes the report in Spanish. The command's own messages stay in English.
- The report's statistics table has the same headers as the analyzer (Mean, Std. dev., Median…), and long tables open with "Show all N columns".
- The report names columns with no value at all once, under the Columns table, instead of a row for each (when there are two or more).
- Charts run without `eval`: Vega's expressions go through vega-interpreter, so the analyzer's and the shared reports' Content-Security-Policy no longer allow `'unsafe-eval'`.

## 0.1.0 — 2026-12-16

The first version that can be installed and run on your own computer.

- `csv-checkup` (also `csv-analyzer`): opens the analyzer in your browser, running on this computer only (files up to 500 MB, nothing sent anywhere, analyses deleted when it stops).
- `csv-checkup report FILE`: writes the self-contained HTML report without opening anything (`--focus`, `--group`, `--agg`, `--palette`, `-o`).
- The analyzer is a FastAPI app with server-rendered pages; it replaced the earlier Streamlit version ([ADR-0003](docs/adr/0003-replace-streamlit-with-server-rendered-pages.md)).
- Separator, encoding and column types detected for you, including European number formats, prices with currency symbols, day-first dates and codes with leading zeros.
- Data quality checks, a focus column with what moves with it, comparisons by group, correlation, maps for latitude/longitude, five colour-blind-checked palettes.
