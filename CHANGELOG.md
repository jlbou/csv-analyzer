# Changelog

All notable changes to this project. Versions follow [semantic versioning](https://semver.org).

## Unreleased

- Site: a guide to what to do when Excel opens a CSV in one column, in English and Spanish.
- Server: `visits` and `usage` leave out scanners that load pages like a browser but also try addresses that don't exist.

## 0.8.0 — 2026-12-28

Columns that several people have written in.

- Columns with decimals written both with a comma and with a point ("1.234,50" typed as text next to 45.5, in a sheet several people have touched) are read as numbers and pointed out. If some value could be either ("1.234"), the column stays as text and the checks say why.
- Dates that Excel holds as dates and others typed as text in the same column are read together.
- Files with every line inside quotes are read as the table they hold, not as a single column.

## 0.7.0 — 2026-12-28

CSV Analyzer is now CSV Checkup, the name it already had on PyPI and in the terminal.

- One name everywhere: the page, the reports and the repository (github.com/jlbou/csv-checkup; the old address redirects). The `csv-analyzer` command and csv.jlbou.dev stay as they were, and shared links keep working.
- The home page starts from the problems people come with (the bank statement, amounts as text, the double total...), with a real example of a file before and after.
- Fixed: in a short file, a "TOTAL" below the dates made the whole column text.

## 0.6.0 — 2026-12-28

Excel, in and out.

- Merged cells in Excel files are understood: a "North" beside four rows names the four, and columns below a merged "2025" are called "2025 Units", not "Units" and "Units.1". Merged amounts aren't repeated, as they would count twice.
- The clean data can be downloaded as an Excel file, with real numbers and dates: a CSV with commas and decimal points opens wrong in an Excel set up in Spanish. In a terminal, `csv-checkup clean sales.csv -o sales.xlsx`.

## 0.5.0 — 2026-12-28

The clean download fixes what the checks point out.

- The clean download can remove the total row and write each value one way (barcelona → Barcelona). Both are off until ticked (`--remove-total`, `--one-spelling`): only you know if they are right.
- Fixed: phone numbers were read as quantities in columns named in Spanish or Catalan, or with a country code, and the clean CSV dropped their "+" and spaces.
- Excel's "Unicode text" files (UTF-16) are read.
- Lines of bare separators below the table no longer count as rows with everything missing.
- A web page saved with a spreadsheet's name, as some banks export, gets an explanation of what to do.
- Lines that repeat the header among the data (exports pasted one below another) are left out, and the page and the commands say how many. One of them was enough to read a whole column of amounts as text.

## 0.4.0 — 2026-12-24

Files as banks, shops and accounting programs export them.

- The home page opens the example with one click; before, its link led to the upload page. Example openings are counted apart from people's own files.
- The home page says what the privacy page already did: files are kept in memory for 30 minutes after the last click, not "never stored".
- The clean CSV keeps the decimals each number had: "11,10" is written 11.10, not 11.1, and "980,00" is 980.00. Rows that differ only in that (11.1 and 11.10) still count as duplicates.
- CSV files with lines above the header (bank statements, accounting exports: account, period...) are read from the header on. They used to be refused.
- Numbers written "49,90 EUR", "(100,00)", "300,00-" or with a typographic minus are read as numbers. A column that mixes currencies stays as text: adding euros and dollars up means nothing.
- Dates with the month written out, in English, Spanish or Catalan ("3 ene 2026", "Dec 28, 2026"), are read as dates.
- The data checks point out a total row among the data ("TOTAL", or a last row that adds up the others): left in, every sum counts everything twice.
- The data checks point out one value written in several ways ("Barcelona", "barcelona", "MADRID"...), which every count and chart takes for different ones.
- A line with more values than the rest is reported with its number and the likely cause.
- Fixed: whole numbers of 17 digits or more lost their last digits in the clean CSV.

## 0.3.1 — 2026-12-23

Columns with "?" or "-" among their numbers, and a missing warning.

- The data checks also warn when every value of a numeric column is like "1.234" or "12": it was read with a decimal point (1.234), but in a Spanish or German file it is usually 1234. Until now only "1,234" was pointed out. Neither is when a value like "0.125" shows that the mark is a decimal one.
- Fixed: cells holding only "-", "?", "n/d" and the like no longer decide a column's type. A few of them among amounts made the whole column a category, so its numbers were neither charted nor cleaned, whatever `--decimal` said. They count as missing, not as values that couldn't be read.
- Fixed: `csv-checkup clean` counted every empty cell as a value with spaces trimmed. The clean file was right; the message wasn't.

## 0.3.0 — 2026-12-21

Excel files, a clean CSV to download, and a way to correct what was guessed wrong.

- Excel (.xlsx, .xls) and OpenDocument (.ods) spreadsheets, read with [python-calamine](https://github.com/dimastbk/python-calamine). The table is found below a title or notes; every sheet with data can be analyzed (a selector on the page, `--sheet` on the command line). Spreadsheets are read like CSVs, every value as text first, so types are detected the same way.
- "Download the data, cleaned", and `csv-checkup clean`: a CSV (UTF-8 with BOM, commas) with numbers, dates and yes/no written one way (1234.5, 2026-12-21, true), spaces around values and cells holding only "-" or "?" cleared, duplicated rows and empty columns removed. Each correction can be switched off; a value that doesn't fit its column's type is kept as written, so nothing is lost.
- "Doesn't look right? Read the file again": choose the separator, the encoding, the header row and the decimal separator when the guess was wrong. The file is read again as a new analysis, so the first one stays as it was. On the command line: `--sep`, `--encoding`, `--header-row`, `--decimal`.
- The data checks warn when every value of a numeric column is like "1,234" or "12": it was read with a decimal comma (1.234), and the file alone can't say whether the comma separates thousands. Choosing the decimal separator answers it.
- Time charts mark an incomplete first or last month or year (the data starts or ends partway through it) with a dashed line, a hollow point and a sentence under the title, so a half month doesn't look like a fall. Only totals (rows, sums, counts) are marked: a part of a month doesn't lower its mean.
- Months or years without rows show as 0 on totals over time, instead of the line jumping over them.
- Charts are green by default, in the site's own green (#0B6B52); blue, teal, violet and amber are still in the picker and `--palette`.
- Fixed: the first and last points of time charts were cut in half by the edge of the chart, and monthly axes could lose the year; the histogram overflowed the column details card, and the median's label sat on top of the tallest bar; "1 duplicated rows".
- A design pass after [unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky: headings at weight 600 instead of 800, spacing on a 4px grid, controls with 8px corners and cards with 12px, and the home page headline without full stops.
- The online version keeps the file as sent for as long as its analysis (30 minutes after the last click, in memory), so it can be read again; the privacy page says so. Clean downloads are counted in `stats` ("cleans").
- Development: the tests run in parallel (pytest-xdist), use httpx2 for FastAPI's TestClient, and treat any deprecation warning as a failure.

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
