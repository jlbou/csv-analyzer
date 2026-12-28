# CSV Checkup

[![tests](https://github.com/jlbou/csv-checkup/actions/workflows/tests.yml/badge.svg)](https://github.com/jlbou/csv-checkup/actions/workflows/tests.yml) [![PyPI](https://img.shields.io/pypi/v/csv-checkup.svg)](https://pypi.org/project/csv-checkup/) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Open a CSV file or a spreadsheet (Excel .xlsx and .xls, OpenDocument .ods) and see, in seconds and without writing code, what each column is, what is wrong with the data, and interactive charts of what matters. Then download the data clean, as Excel or CSV, or a single-file HTML report to send to anyone. It runs on your own computer, so the data never leaves it, in English or Spanish.

![The analysis of the sample file: columns and their types, summary, data quality checks and the clean download](docs/screenshots/overview.png)

Try it online first at **[csv.jlbou.dev](https://csv.jlbou.dev)**, or [in Spanish](https://csv.jlbou.dev/es/) (files up to 30 MB, deleted 30 minutes after your last click). Until December 2026 it was called CSV Analyzer.

## Why another one

There are good open-source profiling libraries for people who write Python in notebooks. This is for the moment before that, or instead of it: someone has a file and wants to know what is in it.

- **Messy files work as they are.** An export from a Spanish bank or a German Excel needs no settings: see [what it copes with](#files-it-copes-with). When a guess is still wrong, choose the separator, encoding, header row or decimal separator and the file is read again.
- **Problems are written as sentences**, such as "rating: 30.0% missing", "“TOTAL” looks like the total of the other rows: while it is in the file, sums and averages count it as one more row" or "“1,250” was read with a decimal comma (1.250); if the comma separates thousands (1250), these values are 1,000 times larger". Not a wall of statistics to interpret.
- **Charts that don't mislead.** A month the data covers only partly is marked as incomplete instead of looking like a fall, months without rows count as zero, and a long tail is cut and said so.
- **No code, no notebook.** One command opens it in the browser; choices are dropdowns.
- **The data, cleaned.** Download it as Excel, with real numbers and dates, or as CSV. You choose the corrections, and a value that doesn't fit its column's type is kept as written. Your file is never changed.
- **A report anyone can open.** One HTML file with everything embedded (charts, map, fonts). It works offline, except for the map's background, and identifier columns (emails, phones, ids) never show their values.

## Install

Python 3.12 or newer. With [pipx](https://pipx.pypa.io), which keeps it apart from your other Python packages:

```bash
pipx install csv-checkup
```

Or with pip, in a virtual environment: `pip install csv-checkup`. The latest unreleased changes: `pipx install git+https://github.com/jlbou/csv-checkup.git`.

## Use

```bash
csv-checkup                        # opens the analyzer in your browser
csv-checkup report sales.csv       # writes sales_report.html here, without opening anything
csv-checkup clean sales.csv        # writes sales_clean.csv: the data, cleaned
csv-checkup clean sales.csv -o sales.xlsx       # the same, as an Excel file
csv-checkup report budget.xlsx --sheet Gastos   # a spreadsheet: the first sheet with data, or the one you name
```

The analyzer listens only on your computer (`127.0.0.1`, port 8765 or the next free one). It accepts files up to 500 MB (`--max-mb` to change it) and deletes its analyses when you stop it with Ctrl+C. Only the map's background tiles come from the internet.

`report` chooses the same charts as the analyzer. Steer it with options; `--lang es` writes it in Spanish, with Spanish number format (1.234,5):

```bash
csv-checkup report sales.csv --focus total --group region --agg sum --palette teal -o reports/sales.html
```

`clean` applies every correction the analyzer's download offers; `--no-types`, `--no-blanks`, `--keep-duplicates` and `--keep-empty-columns` switch them off. Two more corrections are only made if you ask: `--remove-total` (the row that adds up the others) and `--one-spelling` (Barcelona, barcelona: the most frequent one). Both commands take the same read options when a guess is wrong: `--sheet`, `--sep`, `--encoding`, `--header-row` and `--decimal`:

```bash
csv-checkup clean export.csv --header-row 3 --decimal . --keep-duplicates
```

Both print the file they wrote on its own line on stdout (handy in scripts), and what they found or changed on stderr. `csv-checkup --help`, `csv-checkup report --help` and `csv-checkup clean --help` list everything.

## Files it copes with

| In the file | What happens |
|---|---|
| Lines about the account or the period above the table, or a title | The header is found below them |
| Separator `,` `;` tab or `\|`; UTF-8, UTF-16, Windows-1252 or Latin-1 | Detected |
| `1.234,50`, `$1,234.00`, `49,90 EUR`, `(100,00)`, `300,00-`, `95%` | Numbers, with the decimals they had |
| `1.234,50` and `45.5` in the same column | Each read its own way, and pointed out |
| Every line inside quotes, `"id;""name"";amount"` | Unwrapped into its columns |
| `25/12/2026`, `3 ene 2026`, `Dec 28, 2026` | Dates (months in English, Spanish or Catalan) |
| `08001`, `+34 612 345 678`, ids | Left as they are, never averaged |
| A TOTAL row among the data | Pointed out; the clean download can remove it |
| `Barcelona` and `barcelona` | Pointed out; the clean download can write them one way |
| The header repeated halfway, from exports pasted together | Left out, and counted |
| Merged cells in Excel | A label merged beside four rows is given to the four; two `Units` columns, below a merged `2025` and `2026`, become `2025 Units` and `2026 Units` |
| Euros and dollars in one column | Kept as text: adding them up means nothing |

## What you get

- **Columns and their types**: numeric, category, date, identifier or text, with an example value. A wrong guess can be changed, and the page says how many values could not be converted.
- **Summary and data quality**: rows, columns, duplicated rows. Empty, constant and mostly empty columns. Total rows and values written in several ways. Values that break a column's scale (an 11,245 $ night, a flat with 127 beds, a 0 in a 1–5 rating).
- **What moves with a number**: pick what you want to explain (often guessed from the names: price, total, sales…) and see the columns that rise and fall with it.
- **Compare**: a value by group (city, month…) as a mean, sum, median or count.
- **Column details**: statistics and a chart chosen by the column's type (distribution with outliers, most frequent values, rows over time).
- **Correlation** between numeric columns. With many, the 15 most related to your focus.
- **Map** when there are latitude and longitude columns, coloured by your focus.
- **Five colour palettes**, checked for colour-blind readers, for the charts, the map and the report.

| | |
|---|---|
| ![Column details: statistics and the distribution of a numeric column](docs/screenshots/column-details.png) | ![Compare: the mean of a value by city](docs/screenshots/compare.png) |

## Privacy

Running on your computer, nothing is sent anywhere. There is no telemetry and no account. The online version keeps the file and its analysis in memory for 30 minutes after your last click, so it can be read again with other settings. It never writes files to disk ([privacy page](https://csv.jlbou.dev/privacy)).

## Known limitations

- Type detection is heuristic: value patterns plus a few column-name hints (`id`, `code`, `postal`, `phone`…). It can be wrong, which is why types are editable.
- `1,234` and `1.234` are both read as 1.234, not 1234, unless you choose the decimal separator: the data checks say so when a column could be either. A column with both styles is read value by value, unless one of them could be either: then it is left as text, and said so. A column of dates is read with a single format, the one that fits the most values, besides `2026-12-25`.
- Separator, encoding, header row and decimal separator are guessed. When a guess is wrong, choose them under "Doesn't look right?" on the page, or with `--sep`, `--encoding`, `--header-row` and `--decimal`.
- Spreadsheets: formulas are read as the values last saved, a merged amount stays in its first cell only (repeated, it would count twice), and password-protected files can't be read. Web pages saved as .xls, as some banks do, have to be saved again as .xlsx or CSV.
- Column types are guessed from a 5,000-row sample. Big files take time: on a laptop, a 40 MB, 90-column file takes a few seconds.
- Identifier and free-text columns get no chart.
- "Extreme values" (more than 3× the 99th percentile, zeros or negatives where the rest has none) point at values worth checking, not confirmed errors.

## Development

```bash
git clone https://github.com/jlbou/csv-checkup.git
cd csv-checkup
pip install -e ".[test]"
pytest                             # in parallel, one process per core; -p no:xdist for one process
```

Every push runs the tests on Linux and Windows with Python 3.12 and 3.13, and builds and installs the package in a clean environment ([tests.yml](.github/workflows/tests.yml)). The same runs on macOS once a week ([macos.yml](.github/workflows/macos.yml)).

```
csv_analyzer/
├── cli.py          # the csv-checkup command
├── utils/          # loading, type detection, quality checks, statistics, charts (Vega-Lite via Altair), the report
├── web/            # the analyzer: FastAPI routes, background processing, pages (Jinja2), interface texts
├── website/        # the product site at csv.jlbou.dev, built as static files
└── data/           # the sample file
tests/              # pytest suite
docs/               # architecture decisions (docs/adr) and how the public server is run
deploy/             # the public server's configuration (Caddy, systemd, update script)
```

The pages are rendered on the server and charts are drawn in the browser by Vega. Why it is built this way, and why it is no longer Streamlit, is in the [architecture decision records](docs/adr/README.md). To run your own public instance as [csv.jlbou.dev](https://csv.jlbou.dev) does (Docker behind Caddy on a small VPS), see [docs/deploy-vps.md](docs/deploy-vps.md).

## Contributing

Issues are welcome, especially a CSV or a spreadsheet that is read wrongly. Attach a few rows, with anything private removed. For a pull request, keep it small and add a test that fails without the change. Changes are listed in [CHANGELOG.md](CHANGELOG.md); how a version is published, in [docs/releasing.md](docs/releasing.md).

## License

[MIT](LICENSE). The package includes, unchanged, [Vega, Vega-Lite, vega-embed and vega-interpreter](https://vega.github.io) (BSD-3-Clause), [Leaflet](https://leafletjs.com) (BSD-2-Clause) and the [Schibsted Grotesk](https://github.com/schibsted/schibsted-grotesk) font (SIL Open Font License); their licences are next to them in the package.
