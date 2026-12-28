"""Every text the user sees, in every language, and how numbers and dates are written.

The language is chosen once per request (`using_language`), like the chart palette, and
read wherever a text is made: templates through `translator`, charts, quality checks and
the report through `text`. Adding a language means adding a dictionary here; a test checks
that every language has every text. Column names and values from the file are never
translated, only the words around them.
"""
import contextlib
from contextvars import ContextVar

DEFAULT = "en"

TEXTS = {
    "en": {
        "app.title": "CSV Checkup",
        "app.privacy": "Privacy",
        "app.skip": "Skip to content",
        "app.source": "Source code",
        "upload.heading": "Analyze a CSV file",
        "upload.lead": "CSV or Excel: separator, encoding, sheets and column types are detected for you.",
        "upload.drop": "Drop your CSV or Excel file here",
        "upload.hint": ".csv, .xlsx, .xls, .ods, .tsv, .txt or .csv.gz, up to {mb} MB",
        "upload.choose": "Choose a file",
        "upload.submit": "Analyze",
        "upload.no_file": "No file to hand?",
        "upload.sample": "Open an example",
        "upload.privacy_local": "Running on this computer: your file never leaves it. The analysis is "
                                "deleted 30 minutes after your last click, or when you stop the analyzer.",
        "upload.privacy": "Your file is analyzed in memory and never written to disk. The file and its "
                          "analysis are deleted 30 minutes after your last click.",
        "upload.reading": "Reading {name}…",
        "error.too_big": "That file is larger than {mb} MB. Compress it with gzip (.csv.gz) and try again.",
        "error.type": "Only .csv, .xlsx, .xls, .ods, .tsv, .txt and .csv.gz files can be analyzed.",
        "error.missing": "No file arrived. Choose a file and try again.",
        "error.rate": "Too many files from your connection. Try again in an hour.",
        "error.busy": "The server is analyzing other files right now. Try again in a minute.",
        "error.unreadable": "This file can't be read: {reason}",
        "expired.heading": "This analysis is no longer here",
        "expired.text": "Analyses are deleted 30 minutes after the last click, and when the server restarts.",
        "expired.again": "Analyze a file",
        "analysis.rows_columns": "{rows} rows, {columns} columns",
        "analysis.new_file": "New file",
        "analysis.detected": "Separator {separator}, encoding {encoding}.",
        "analysis.detected_sheet": "Sheet “{sheet}”, header on row {row}.",
        "analysis.sheet": "Sheet",
        "analysis.sheet_open": "Analyze this sheet",
        "analysis.detected_header": "Header on row {row}.",
        "analysis.merged": "Empty cells filled in from merged cells: {count}.",
        "analysis.repeated_one": "1 line that repeated the header was left out.",
        "analysis.repeated": "{count} lines that repeated the header were left out.",
        "read.summary": "Doesn't look right? Read the file again",
        "read.hint": "Choose what was guessed wrong. The file is read again as a new analysis; this page stays as it is.",
        "read.separator": "Separator",
        "read.sep.comma": "Comma ,",
        "read.sep.semicolon": "Semicolon ;",
        "read.sep.tab": "Tab",
        "read.sep.pipe": "Vertical bar |",
        "read.encoding": "Encoding",
        "read.header_row": "Header on row",
        "read.decimal": "Decimal separator",
        "read.decimal.auto": "Detect in each column",
        "read.decimal.comma": "Comma: 1.234,5",
        "read.decimal.point": "Point: 1,234.5",
        "read.submit": "Read again",
        "read.back": "Back to the file as it was",
        "clean.heading": "Download the data, cleaned",
        "clean.lead": "An Excel or CSV file (UTF-8, commas) with the corrections you tick. A value that doesn't fit its column's type is kept as written, so nothing is lost.",
        "clean.types": "Write numbers, dates and yes/no the same way: 1234.5, 2026-12-21, true",
        "clean.blanks": "Remove spaces around values, and leave empty the cells that only hold “-” or “?”",
        "clean.duplicates": "Remove the {count} duplicated rows, keeping the first of each",
        "clean.duplicates_one": "Remove the duplicated row, keeping the first",
        "clean.empty_columns": "Remove the {count} empty columns",
        "clean.empty_columns_one": "Remove the empty column",
        "clean.total_row": "Remove the row “{label}”, the total of the others",
        "clean.total_last": "Remove the last row, the total of the others",
        "clean.spelling": "Write each value one way, the most frequent: {changes}{more}",
        "clean.submit": "Download CSV",
        "clean.submit_excel": "Download Excel",
        "analysis.tab": "tab",
        "columns.heading": "Columns",
        "columns.hint": "The type decides how a column is analyzed. Change it if a guess is wrong.",
        "type.numeric": "number",
        "type.categorical": "category",
        "type.datetime": "date",
        "type.identifier": "identifier",
        "type.text": "text",
        "failed.one": "{count} value in {column} could not be read as a {type} and was left empty.",
        "failed.many": "{count} values in {column} could not be read as a {type} and were left empty.",
        "metrics.summary": "Summary",
        "metrics.rows": "Rows",
        "metrics.columns": "Columns",
        "metrics.duplicates": "Duplicated rows",
        "metrics.to_review": "Columns to review",
        "quality.heading_none": "No problems found",
        "quality.none": "No missing values, empty or constant columns, extreme values, duplicated rows, totals among the data or values written in several ways.",
        "quality.heading": "{count} things to check before you trust the numbers",
        "quality.heading_one": "1 thing to check before you trust the numbers",
        "columns.type_of": "Type of {name}",
        "columns.apply": "Apply the types",
        "columns.changed": "{name} is now read as a {type}.",
        "columns.lossy": "Some values could not be read as this type",
        "change.refused": "{name} can't be read as a {type}: none of its values is one, for example {examples}. "
                          "It stays a {before}.",
        "change.lossy": "{name} is now read as a {type}, but {failed} of its {filled} values ({share}) aren't, "
                        "and were left empty, for example {examples}.",
        "change.undo": "Undo: read it as a {type} again",
        "error.bad_type": "That type change couldn't be applied. Reload the page and try again.",
        "columns.show_all": "Show all {count} columns",
        "columns.search": "Find a column",
        "columns.none_found": "No column matches.",
        "quality.show_more": "Show {count} more",
        "progress.heading": "Opening {name}",
        "progress.queued": "Waiting for a free slot",
        "progress.reading": "Reading the file",
        "progress.types": "Detecting column types",
        "progress.converting": "Converting values and checking quality",
        "progress.note": "This page fills in by itself. Large files take a few seconds on this small server.",
        "progress.reload": "Reload to see the result",
        "error.heading": "This file can't be analyzed",
        "error.again": "Try another file",
        "actions.report": "Download report",
        "actions.preparing": "Preparing the report…",
        "actions.share": "Share link",
        "share.heading": "Share this report",
        "share.notice": "Anyone with the link can see this report. It includes column names, the most frequent "
                        "values and, if present, the location of every row. It will be stored on the server until "
                        "{date}, unless you delete it sooner.",
        "share.same_view": "It shows what you see now: the same column to explain, comparison and colours.",
        "share.agree": "I understand that anyone with the link can see this report",
        "share.create": "Create link",
        "share.back": "Back to the analysis",
        "share.unavailable": "Share links are not available on this server.",
        "share.done": "Your link is ready",
        "share.link": "Link to share (expires on {date})",
        "share.copy": "Copy",
        "share.copied": "Copied",
        "share.copy_failed": "Couldn't copy it: the link is selected, press Ctrl+C (or ⌘C).",
        "share.delete_link": "Link to delete it. Save it now: it is stored nowhere and can't be shown again.",
        "share.must_agree": "Tick the box first: the link is public.",
        "delete.heading": "Delete a shared report",
        "delete.text": "This deletes the shared report for everyone who has the link. It can't be undone.",
        "delete.button": "Delete this link",
        "delete.done": "The link was deleted. Anyone who opens it now will see that it no longer exists.",
        "delete.failed": "Nothing was deleted: this link doesn't exist, has expired, or the key is not right.",
        "delete.go": "Go to CSV Checkup",
        "palette.legend": "Chart colours",
        "palette.hint": "Also used in the downloaded report.",
        "focus.label": "What do you want to explain?",
        "focus.none": "Nothing in particular",
        "focus.apply": "Show",
        "focus.heading": "Explain a column",
        "focus.hint": "Charts below rank everything against this column (a price, a total, a score).",
        "charts.moves_with": "What moves with {name}",
        "column.heading": "Column details",
        "column.choose": "Column",
        "column.type": "Type",
        "column.missing": "Missing values",
        "column.unique": "Different values",
        "column.first": "First date",
        "column.last": "Last date",
        "column.frequent": "Most frequent values",
        "column.empty": "This column is empty.",
        "column.no_chart": "No chart for {type} columns: almost every value is different.",
        "compare.heading": "Compare",
        "compare.value": "Value",
        "compare.group": "Grouped by",
        "compare.agg": "Calculation",
        "compare.needs": "Comparing needs at least one numeric column and one category or date column.",
        "agg.mean": "Average",
        "agg.sum": "Sum",
        "agg.median": "Median",
        "agg.count": "Count",
        "correlation.heading": "Correlation",
        "correlation.capped": "Showing {shown} of {total} numeric columns. Choose a column to explain to pick the most related ones.",
        "correlation.capped_focus": "Showing {shown} of {total} numeric columns: the ones most related to {name}.",
        "map.heading": "Map",
        "map.colored_by": "{name}: light is the lowest 20%, dark the highest 20%.",
        "map.no_value": "no value ({count})",
        "map.sampled": "Showing a random sample of {shown} of {total} points.",
        "stats.all_heading": "Statistics of every numeric column",
        "stats.heading": "Statistics",
        "stats.none": "No numeric columns to describe.",
        "stats.column": "Column",
        "stats.choose": "Show the statistics of",
        "stats.all": "All numeric columns",
        "stats.mean": "Mean",
        "stats.std": "Std. dev.",
        "stats.min": "Min",
        "stats.25%": "25%",
        "stats.50%": "Median",
        "stats.75%": "75%",
        "stats.max": "Max",

        # ---- number words and dates (utils, report)
        "month.short": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
        "month.long": "January February March April May June July August September October November December",
        "freq.D": "day",
        "freq.M": "month",
        "freq.Y": "year",
        # ---- quality checks (utils/quality.py)
        "issue.empty": "empty",
        "issue.mostly_empty": "mostly empty ({share} missing)",
        "issue.missing": "{share} missing",
        "issue.missing_tiny": "<0.1% missing",
        "issue.constant": "constant ({value})",
        "issue.too_high": "{count} value(s) above {factor}× the 99th percentile (max {max}, p99 {p99})",
        "issue.zeros": "{count} zero(s) in an otherwise positive column",
        "issue.negatives": "{count} negative value(s) in an otherwise non-negative column",
        "issue.ambiguous_comma": "“{example}” was read with a decimal comma ({read}); if the comma separates thousands ({thousands}), these values are 1,000 times larger",
        "issue.ambiguous_dot": "“{example}” was read with a decimal point ({read}); if the point separates thousands ({thousands}), these values are 1,000 times larger",
        "issue.total_row": "“{label}” looks like the total of the other rows: while it is in the file, sums and averages count it as one more row",
        "issue.mixed": "decimals written both with a comma and with a point, such as “{one}” and “{other}”: each was read its own way",
        "issue.mixed_either": "decimals written both with a comma and with a point, such as “{one}” and “{other}”; those like “{other}” were not read, because “{either}” could be either",
        "issue.mixed_unread": "numbers written both with a decimal comma and with a decimal point, such as “{one}” and “{other}”, kept as text because “{either}” could be either",
        "issue.total_last": "the last value is the sum of all the others, so it looks like a total: sums and averages count it as one more row",
        "issue.quoted": "“{name}”",
        "issue.variants": "what looks like the same value is written in different ways: {names}{more}",
        "issue.duplicates": "{count} duplicated rows.",
        "issue.duplicates_one": "1 duplicated row.",
        "issue.empty_columns": "{count} empty columns, with no value at all: {names}{more}.",
        "issue.and_more": " and {count} more",
        # ---- reading files (utils/loader.py)
        "load.damaged": "The compressed file is damaged.",
        "load.sheet_unreadable": "This spreadsheet could not be read. If it has a password, save a copy without one and try again.",
        "load.no_sheet": "There is no sheet called “{sheet}”. Sheets with data: {sheets}.",
        "load.too_big": "The file is larger than {mb} MB.",
        "load.empty": "The file is empty.",
        "load.no_columns": "The file has no columns.",
        "load.web_page": "This is a web page with a spreadsheet's name, as some banks and programs export. Open it in Excel or LibreOffice, save it as .xlsx or CSV, and choose that file.",
        "load.uneven": "Line {line} has {found} values and the lines above it have {expected}. A value with the separator inside needs quotes around it.",
        "load.invalid": "The file is not a valid CSV: {reason}",
        "load.no_rows": "The file has a header but no data rows.",
        "load.not_found": "File {path} not found.",
        "load.encoding": "Could not detect the file encoding.",
        "load.wrong_encoding": "The file can't be read as {encoding}. Choose another encoding, or leave it to be detected.",
        "load.no_rows_below": "There are no data rows below row {row}.",
        # ---- charts (utils/vl_charts.py)
        "chart.rows": "Rows",
        "chart.share": "Share",
        "chart.median_label": "median {value}",
        "chart.distribution.title": "Distribution of {name}",
        "chart.distribution.reading": "{count} values · median {median} · box: middle 50%, dots: unusual values",
        "chart.distribution.tail": " · {count} values above {p99} not drawn (max {max})",
        "chart.top.title": "Most frequent values of {name}",
        "chart.top.subtitle": "Rows per value, out of {total} with a value",
        "chart.over_time.title": "Rows per {period} · {name}",
        "chart.over_time.subtitle": "{count} dates from {first} to {last}",
        "chart.by_category.title": "{Agg} of {value} by {category}",
        "chart.by_category.subtitle": "Largest first · each bar is the {agg} of {value} for that {category}",
        "chart.agg_of": "{agg} of {value}",
        "chart.value_over_time.title": "{Agg} of {value} per {period}",
        "chart.value_over_time.subtitle": "Grouped by {date}",
        "chart.partial.first": "The first {period} is incomplete: the data starts on {date}.",
        "chart.partial.last": "The last {period} is incomplete: the data ends on {date}.",
        "chart.partial.tooltip": "Incomplete period",
        "chart.correlation.legend": "correlation",
        "chart.correlation.column": "Column",
        "chart.correlation.with": "With",
        "chart.correlation.title": "Correlation between numeric columns",
        "chart.correlation.subtitle": "Spearman · from -1 (one rises as the other falls) through 0 (unrelated) to +1 (rise together)",
        "chart.moves.title": "What moves with {target}",
        "chart.moves.subtitle": "Spearman correlation · right: higher {target} comes with higher values · left: with lower",
        "chart.box.low": "Lowest (no outliers)",
        "chart.box.median": "Median",
        "chart.box.high": "Highest (no outliers)",
        "chart.top_of": "{title} (top {top} of {total})",
        "aggname.mean": "mean",
        "aggname.sum": "sum",
        "aggname.median": "median",
        "aggname.count": "count",
        # ---- the HTML report (utils/report.py)
        "report.title": "CSV Checkup report: {name}",
        "report.rows_columns": "{rows} rows, {columns} columns",
        "report.footer": "Generated with CSV Checkup on {date}. Values are computed automatically; check them before taking decisions.",
        "report.explains": "What this report explains:",
        "report.quality": "Data quality",
        "report.quality_none": "No missing values, empty or constant columns, extreme values, duplicated rows, totals among the data or values written in several ways.",
        "report.check_one": "1 thing to check",
        "report.check_many": "{count} things to check",
        "report.check_lead": "before you trust the numbers",
        "report.columns": "Columns",
        "report.col.column": "column",
        "report.col.type": "type",
        "report.col.missing": "missing (%)",
        "report.col.distinct": "distinct values",
        "report.empty_left_out": "{count} empty columns are left out of the table: {names}.",
        "report.statistics": "Statistics",
        "report.statistics_hint": "Numeric columns, one per row.",
        "report.what_explains": "What explains {name}",
        "report.map": "Map",
        "report.map_sampled": "Showing a random sample of {shown} of {total} points.",
        "report.map_legend": "light is the lowest 20%, dark the highest 20%.",
        "report.map_no_value": "no value ({count})",
        "report.correlation": "Correlation",
        "report.one_by_one": "Columns one by one",
        "report.related_first": "most related to {name} first",
        "report.file_order": "in file order",
        "report.charts_note": "{shown} of {total} columns with a readable chart, {order}.",
        "report.chart_failed": "This chart could not be drawn: ",
        "report.shared": "Shared with {app} · this link expires on {date} · content provided by the person who shared it",
        "report.own_csv": "Analyze your own CSV",
        "date.long": "{day} {month} {year}",
        "number.percent": "{value}%",
        "lang.name": "English",
        "lang.switch": "Language",
        "upload.opening": "Opening {name}…",
        "upload.msg_size": "That file is too large: up to {mb} MB can be sent (50 MB once decompressed). Compress it with gzip (.csv.gz) and try again.",
        "upload.msg_empty": "That file is empty.",
        "upload.msg_network": "The file couldn't be sent. Check your connection and try again.",
        "share_error.too_large": "This report is too large to share ({size} MB; the limit is {limit} MB). You can still download it.",
        "share_error.too_many": "You have created {count} links in the last hour. Please try again later.",
        "share_error.full": "Sharing is temporarily unavailable: the storage for links is full.",
        "share_error.not_saved": "The link could not be saved. Please try again later.",
    },
    # Spanish (Spain). Typography: a space before % (12,3 %), «de» in long dates.
    "es": {
        "app.title": "CSV Checkup",
        "app.privacy": "Privacidad",
        "app.skip": "Ir al contenido",
        "app.source": "Código fuente",
        "upload.heading": "Analiza un archivo CSV",
        "upload.lead": "CSV o Excel: el separador, la codificación, las hojas y los tipos de columna se detectan solos.",
        "upload.drop": "Sube tu CSV o Excel",
        "upload.hint": ".csv, .xlsx, .xls, .ods, .tsv, .txt o .csv.gz, hasta {mb} MB",
        "upload.choose": "Elige un archivo",
        "upload.submit": "Analizar",
        "upload.no_file": "¿No tienes ningún archivo a mano?",
        "upload.sample": "Abre un ejemplo",
        "upload.privacy_local": "Se ejecuta en este ordenador: tu archivo no sale de él. El análisis se borra 30 minutos después de tu último clic o cuando cierras el analizador.",
        "upload.privacy": "Tu archivo se analiza en memoria y nunca se guarda en disco. El archivo y su análisis se borran 30 minutos después de tu último clic.",
        "upload.reading": "Leyendo {name}…",
        "error.too_big": "El archivo ocupa más de {mb} MB. Comprímelo con gzip (.csv.gz) y vuelve a intentarlo.",
        "error.type": "Solo se pueden analizar archivos .csv, .xlsx, .xls, .ods, .tsv, .txt y .csv.gz.",
        "error.missing": "No ha llegado ningún archivo. Elige uno y vuelve a intentarlo.",
        "error.rate": "Demasiados archivos desde tu conexión. Vuelve a intentarlo dentro de una hora.",
        "error.busy": "El servidor está analizando otros archivos ahora mismo. Vuelve a intentarlo en un minuto.",
        "error.unreadable": "No se puede leer este archivo: {reason}",
        "expired.heading": "Este análisis ya no está disponible",
        "expired.text": "Los análisis se borran 30 minutos después del último clic y cuando el servidor se reinicia.",
        "expired.again": "Analizar un archivo",
        "analysis.rows_columns": "{rows} filas, {columns} columnas",
        "analysis.new_file": "Otro archivo",
        "analysis.detected": "Separador {separator}, codificación {encoding}.",
        "analysis.detected_sheet": "Hoja “{sheet}”, cabecera en la fila {row}.",
        "analysis.sheet": "Hoja",
        "analysis.sheet_open": "Analizar esta hoja",
        "analysis.detected_header": "Cabecera en la fila {row}.",
        "analysis.merged": "Celdas vacías rellenadas desde celdas combinadas: {count}.",
        "analysis.repeated_one": "Se ha quitado 1 línea que repetía la cabecera.",
        "analysis.repeated": "Se han quitado {count} líneas que repetían la cabecera.",
        "read.summary": "¿No se ve bien? Vuelve a leer el archivo",
        "read.hint": "Elige lo que se ha detectado mal. El archivo se lee de nuevo como un análisis nuevo; esta página se queda como está.",
        "read.separator": "Separador",
        "read.sep.comma": "Coma ,",
        "read.sep.semicolon": "Punto y coma ;",
        "read.sep.tab": "Tabulador",
        "read.sep.pipe": "Barra vertical |",
        "read.encoding": "Codificación",
        "read.header_row": "Cabecera en la fila",
        "read.decimal": "Separador decimal",
        "read.decimal.auto": "Detectar en cada columna",
        "read.decimal.comma": "Coma: 1.234,5",
        "read.decimal.point": "Punto: 1,234.5",
        "read.submit": "Volver a leer",
        "read.back": "Volver al archivo como estaba",
        "clean.heading": "Descarga los datos limpios",
        "clean.lead": "Un archivo de Excel o CSV (UTF-8, comas) con las correcciones que marques. Un valor que no encaja con el tipo de su columna se deja como estaba, así no se pierde nada.",
        "clean.types": "Escribir números, fechas y sí/no de una sola forma: 1234.5, 2026-12-21, true",
        "clean.blanks": "Quitar los espacios alrededor de los valores y dejar vacías las celdas que solo tienen «-» o «?»",
        "clean.duplicates": "Quitar las {count} filas duplicadas, dejando la primera de cada una",
        "clean.duplicates_one": "Quitar la fila duplicada, dejando la primera",
        "clean.empty_columns": "Quitar las {count} columnas vacías",
        "clean.empty_columns_one": "Quitar la columna vacía",
        "clean.total_row": "Quitar la fila «{label}», el total de las demás",
        "clean.total_last": "Quitar la última fila, el total de las demás",
        "clean.spelling": "Escribir cada valor de una sola forma, la más frecuente: {changes}{more}",
        "clean.submit": "Descargar CSV",
        "clean.submit_excel": "Descargar Excel",
        "analysis.tab": "tabulador",
        "columns.heading": "Columnas",
        "columns.hint": "El tipo decide cómo se analiza cada columna. Cámbialo si no es el correcto.",
        "type.numeric": "número",
        "type.categorical": "categoría",
        "type.datetime": "fecha",
        "type.identifier": "identificador",
        "type.text": "texto",
        "failed.one": "{count} valor de {column} no se ha podido leer como {type} y se ha dejado vacío.",
        "failed.many": "{count} valores de {column} no se han podido leer como {type} y se han dejado vacíos.",
        "metrics.summary": "Resumen",
        "metrics.rows": "Filas",
        "metrics.columns": "Columnas",
        "metrics.duplicates": "Filas duplicadas",
        "metrics.to_review": "Columnas que revisar",
        "quality.heading_none": "No se ha encontrado ningún problema",
        "quality.none": "No hay valores que falten, columnas vacías o constantes, valores extremos, filas duplicadas, totales entre los datos ni valores escritos de varias formas.",
        "quality.heading": "{count} cosas que revisar antes de fiarte de los números",
        "quality.heading_one": "1 cosa que revisar antes de fiarte de los números",
        "columns.type_of": "Tipo de {name}",
        "columns.apply": "Aplicar los tipos",
        "columns.changed": "{name} ahora se lee como {type}.",
        "columns.lossy": "Algunos valores no se han podido leer con este tipo",
        "change.refused": "{name} no se puede leer como {type}: ninguno de sus valores lo es, por ejemplo {examples}. Se queda como {before}.",
        "change.lossy": "{name} ahora se lee como {type}, pero {failed} de sus {filled} valores ({share}) no lo son y se han dejado vacíos, por ejemplo {examples}.",
        "change.undo": "Deshacer: volver a leerla como {type}",
        "error.bad_type": "No se ha podido aplicar el cambio de tipo. Recarga la página y vuelve a intentarlo.",
        "columns.show_all": "Ver las {count} columnas",
        "columns.search": "Buscar una columna",
        "columns.none_found": "Ninguna columna coincide.",
        "quality.show_more": "Ver {count} más",
        "progress.heading": "Abriendo {name}",
        "progress.queued": "Esperando un hueco libre",
        "progress.reading": "Leyendo el archivo",
        "progress.types": "Detectando los tipos de columna",
        "progress.converting": "Convirtiendo valores y revisando la calidad",
        "progress.note": "Esta página se completa sola. Los archivos grandes tardan unos segundos en este servidor pequeño.",
        "progress.reload": "Recarga para ver el resultado",
        "error.heading": "Este archivo no se puede analizar",
        "error.again": "Probar con otro archivo",
        "actions.report": "Descargar informe",
        "actions.preparing": "Preparando el informe…",
        "actions.share": "Compartir enlace",
        "share.heading": "Compartir este informe",
        "share.notice": "Cualquiera que tenga el enlace podrá ver este informe. Incluye los nombres de las columnas, los valores más frecuentes y, si los hay, la ubicación de cada fila. Se guardará en el servidor hasta el {date}, salvo que lo borres antes.",
        "share.same_view": "Muestra lo que ves ahora: la misma columna que explicar, la misma comparación y los mismos colores.",
        "share.agree": "Entiendo que cualquiera que tenga el enlace podrá ver este informe",
        "share.create": "Crear enlace",
        "share.back": "Volver al análisis",
        "share.unavailable": "Los enlaces para compartir no están disponibles en este servidor.",
        "share.done": "Tu enlace está listo",
        "share.link": "Enlace para compartir (caduca el {date})",
        "share.copy": "Copiar",
        "share.copied": "Copiado",
        "share.copy_failed": "No se ha podido copiar: el enlace está seleccionado, pulsa Ctrl+C (o ⌘C).",
        "share.delete_link": "Enlace para borrarlo. Guárdalo ahora: no se guarda en ningún sitio y no se puede volver a mostrar.",
        "share.must_agree": "Marca primero la casilla: el enlace es público.",
        "delete.heading": "Borrar un informe compartido",
        "delete.text": "Esto borra el informe compartido para todas las personas que tengan el enlace. No se puede deshacer.",
        "delete.button": "Borrar este enlace",
        "delete.done": "Se ha borrado el enlace. Quien lo abra ahora verá que ya no existe.",
        "delete.failed": "No se ha borrado nada: este enlace no existe, ha caducado o la clave no es correcta.",
        "delete.go": "Ir a CSV Checkup",
        "palette.legend": "Colores de los gráficos",
        "palette.hint": "También se usan en el informe descargado.",
        "focus.label": "¿Qué quieres explicar?",
        "focus.none": "Nada en concreto",
        "focus.apply": "Mostrar",
        "focus.heading": "Explicar una columna",
        "focus.hint": "Los gráficos de abajo lo ordenan todo según esta columna (un precio, un total, una puntuación).",
        "charts.moves_with": "Qué varía con {name}",
        "column.heading": "Detalle de la columna",
        "column.choose": "Columna",
        "column.type": "Tipo",
        "column.missing": "Valores que faltan",
        "column.unique": "Valores distintos",
        "column.first": "Primera fecha",
        "column.last": "Última fecha",
        "column.frequent": "Valores más frecuentes",
        "column.empty": "Esta columna está vacía.",
        "column.no_chart": "No hay gráfico para las columnas de tipo {type}: casi todos los valores son distintos.",
        "compare.heading": "Comparar",
        "compare.value": "Valor",
        "compare.group": "Agrupado por",
        "compare.agg": "Cálculo",
        "compare.needs": "Para comparar hace falta al menos una columna numérica y una de categoría o de fecha.",
        "agg.mean": "Media",
        "agg.sum": "Suma",
        "agg.median": "Mediana",
        "agg.count": "Recuento",
        "correlation.heading": "Correlación",
        "correlation.capped": "Se muestran {shown} de {total} columnas numéricas. Elige una columna que explicar para ver las más relacionadas.",
        "correlation.capped_focus": "Se muestran {shown} de {total} columnas numéricas: las más relacionadas con {name}.",
        "map.heading": "Mapa",
        "map.colored_by": "{name}: claro es el 20 % más bajo; oscuro, el 20 % más alto.",
        "map.no_value": "sin valor ({count})",
        "map.sampled": "Se muestra una muestra aleatoria de {shown} de {total} puntos.",
        "stats.all_heading": "Estadísticas de todas las columnas numéricas",
        "stats.heading": "Estadísticas",
        "stats.none": "No hay columnas numéricas que describir.",
        "stats.column": "Columna",
        "stats.choose": "Ver las estadísticas de",
        "stats.all": "Todas las columnas numéricas",
        "stats.mean": "Media",
        "stats.std": "Desv. típica",
        "stats.min": "Mín.",
        "stats.25%": "25 %",
        "stats.50%": "Mediana",
        "stats.75%": "75 %",
        "stats.max": "Máx.",
        "month.short": "ene feb mar abr may jun jul ago sept oct nov dic",
        "month.long": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
        "freq.D": "día",
        "freq.M": "mes",
        "freq.Y": "año",
        "issue.empty": "vacía",
        "issue.mostly_empty": "casi vacía (falta el {share})",
        "issue.missing": "falta el {share}",
        "issue.missing_tiny": "falta menos del 0,1 %",
        "issue.constant": "constante ({value})",
        "issue.too_high": "{count} valor(es) por encima de {factor} veces el percentil 99 (máx. {max}, p99 {p99})",
        "issue.zeros": "{count} cero(s) en una columna que por lo demás es positiva",
        "issue.negatives": "{count} valor(es) negativo(s) en una columna que por lo demás no es negativa",
        "issue.ambiguous_comma": "«{example}» se ha leído con coma decimal ({read}); si la coma separa miles ({thousands}), estos valores son 1000 veces mayores",
        "issue.ambiguous_dot": "«{example}» se ha leído con punto decimal ({read}); si el punto separa miles ({thousands}), estos valores son 1000 veces mayores",
        "issue.total_row": "«{label}» parece el total de las demás filas: mientras esté en el archivo, las sumas y las medias lo cuentan como una fila más",
        "issue.mixed": "hay decimales con coma y con punto, como «{one}» y «{other}»: cada uno se ha leído a su manera",
        "issue.mixed_either": "hay decimales con coma y con punto, como «{one}» y «{other}»; los que son como «{other}» no se han leído, porque «{either}» podría ser de los dos tipos",
        "issue.mixed_unread": "hay números con coma decimal y con punto decimal, como «{one}» y «{other}»; se dejan como texto porque «{either}» podría ser de los dos tipos",
        "issue.total_last": "el último valor es la suma de todos los demás, así que parece un total: las sumas y las medias lo cuentan como una fila más",
        "issue.quoted": "«{name}»",
        "issue.variants": "lo que parece un mismo valor está escrito de formas distintas: {names}{more}",
        "issue.duplicates": "{count} filas duplicadas.",
        "issue.duplicates_one": "1 fila duplicada.",
        "issue.empty_columns": "{count} columnas vacías, sin ningún valor: {names}{more}.",
        "issue.and_more": " y {count} más",
        "load.damaged": "El archivo comprimido está dañado.",
        "load.sheet_unreadable": "No se ha podido leer la hoja de cálculo. Si tiene contraseña, guarda una copia sin ella y vuelve a intentarlo.",
        "load.no_sheet": "No hay ninguna hoja llamada “{sheet}”. Hojas con datos: {sheets}.",
        "load.too_big": "El archivo ocupa más de {mb} MB.",
        "load.empty": "El archivo está vacío.",
        "load.no_columns": "El archivo no tiene columnas.",
        "load.web_page": "Es una página web con nombre de hoja de cálculo, como las que exportan algunos bancos y programas. Ábrela con Excel o LibreOffice, guárdala como .xlsx o CSV y elige ese archivo.",
        "load.uneven": "La línea {line} tiene {found} valores y las anteriores tienen {expected}. Un valor que contiene el separador tiene que ir entre comillas.",
        "load.invalid": "El archivo no es un CSV válido: {reason}",
        "load.no_rows": "El archivo tiene cabecera, pero ninguna fila de datos.",
        "load.not_found": "No se encuentra el archivo {path}.",
        "load.encoding": "No se ha podido detectar la codificación del archivo.",
        "load.wrong_encoding": "El archivo no se puede leer como {encoding}. Elige otra codificación o deja que se detecte.",
        "load.no_rows_below": "No hay filas de datos debajo de la fila {row}.",
        "chart.rows": "Filas",
        "chart.share": "Porcentaje",
        "chart.median_label": "mediana {value}",
        "chart.distribution.title": "Distribución de {name}",
        "chart.distribution.reading": "{count} valores · mediana {median} · caja: el 50 % central; puntos: valores poco habituales",
        "chart.distribution.tail": " · {count} valores por encima de {p99} sin dibujar (máx. {max})",
        "chart.top.title": "Valores más frecuentes de {name}",
        "chart.top.subtitle": "Filas por valor, de {total} con valor",
        "chart.over_time.title": "Filas por {period} · {name}",
        "chart.over_time.subtitle": "{count} fechas del {first} al {last}",
        "chart.by_category.title": "{Agg} de {value} por {category}",
        "chart.by_category.subtitle": "De mayor a menor · cada barra: {agg} de {value} en ese grupo de {category}",
        "chart.agg_of": "{agg} de {value}",
        "chart.value_over_time.title": "{Agg} de {value} por {period}",
        "chart.value_over_time.subtitle": "Agrupado por {date}",
        "chart.partial.first": "El primer {period} está incompleto: los datos empiezan el {date}.",
        "chart.partial.last": "El último {period} está incompleto: los datos acaban el {date}.",
        "chart.partial.tooltip": "Periodo incompleto",
        "chart.correlation.legend": "correlación",
        "chart.correlation.column": "Columna",
        "chart.correlation.with": "Con",
        "chart.correlation.title": "Correlación entre columnas numéricas",
        "chart.correlation.subtitle": "Spearman · de -1 (una sube cuando la otra baja), pasando por 0 (sin relación), a +1 (suben juntas)",
        "chart.moves.title": "Qué varía con {target}",
        "chart.moves.subtitle": "Correlación de Spearman · derecha: más {target} va con valores más altos · izquierda: con más bajos",
        "chart.box.low": "Mínimo (sin atípicos)",
        "chart.box.median": "Mediana",
        "chart.box.high": "Máximo (sin atípicos)",
        "chart.top_of": "{title} (los {top} primeros de {total})",
        "aggname.mean": "media",
        "aggname.sum": "suma",
        "aggname.median": "mediana",
        "aggname.count": "recuento",
        "report.title": "Informe de CSV Checkup: {name}",
        "report.rows_columns": "{rows} filas, {columns} columnas",
        "report.footer": "Generado con CSV Checkup el {date}. Los valores se calculan automáticamente; revísalos antes de tomar decisiones.",
        "report.explains": "Lo que explica este informe:",
        "report.quality": "Calidad de los datos",
        "report.quality_none": "No hay valores que falten, columnas vacías o constantes, valores extremos, filas duplicadas, totales entre los datos ni valores escritos de varias formas.",
        "report.check_one": "1 cosa que revisar",
        "report.check_many": "{count} cosas que revisar",
        "report.check_lead": "antes de fiarte de los números",
        "report.columns": "Columnas",
        "report.col.column": "columna",
        "report.col.type": "tipo",
        "report.col.missing": "faltan (%)",
        "report.col.distinct": "valores distintos",
        "report.empty_left_out": "{count} columnas vacías no aparecen en la tabla: {names}.",
        "report.statistics": "Estadísticas",
        "report.statistics_hint": "Columnas numéricas, una por fila.",
        "report.what_explains": "Qué explica {name}",
        "report.map": "Mapa",
        "report.map_sampled": "Se muestra una muestra aleatoria de {shown} de {total} puntos.",
        "report.map_legend": "claro es el 20 % más bajo; oscuro, el 20 % más alto.",
        "report.map_no_value": "sin valor ({count})",
        "report.correlation": "Correlación",
        "report.one_by_one": "Columnas una a una",
        "report.related_first": "primero las más relacionadas con {name}",
        "report.file_order": "en el orden del archivo",
        "report.charts_note": "{shown} de {total} columnas con un gráfico legible, {order}.",
        "report.chart_failed": "No se ha podido dibujar este gráfico: ",
        "report.shared": "Compartido con {app} · este enlace caduca el {date} · contenido aportado por quien lo ha compartido",
        "report.own_csv": "Analiza tu propio CSV",
        "date.long": "{day} de {month} de {year}",
        "number.percent": "{value} %",
        "lang.name": "Español",
        "lang.switch": "Idioma",
        "upload.opening": "Abriendo {name}…",
        "upload.msg_size": "El archivo es demasiado grande: se pueden enviar hasta {mb} MB (50 MB descomprimido). Comprímelo con gzip (.csv.gz) y vuelve a intentarlo.",
        "upload.msg_empty": "El archivo está vacío.",
        "upload.msg_network": "No se ha podido enviar el archivo. Comprueba tu conexión y vuelve a intentarlo.",
        "share_error.too_large": "Este informe es demasiado grande para compartirlo ({size} MB; el límite es {limit} MB). Puedes descargarlo igualmente.",
        "share_error.too_many": "Has creado {count} enlaces en la última hora. Vuelve a intentarlo más tarde.",
        "share_error.full": "Compartir no está disponible en este momento: el espacio para enlaces está lleno.",
        "share_error.not_saved": "No se ha podido guardar el enlace. Vuelve a intentarlo más tarde.",
    },
}
LANGUAGES = tuple(TEXTS)
_active = ContextVar("language", default=DEFAULT)


def language() -> str:
    """The language texts are made in right now (English unless using_language says otherwise)."""
    return _active.get()


@contextlib.contextmanager
def using_language(lang: str | None):
    """Make the texts and numbers inside this block in another language (unknown: English).

    Charts take their words when they are built: build them (and turn them into specs) inside.
    """
    token = _active.set(lang if lang in TEXTS else DEFAULT)
    try:
        yield
    finally:
        _active.reset(token)


def text(key: str, lang: str | None = None, **values) -> str:
    """The text for `key` in the current language, with {values} filled in."""
    template = TEXTS[lang or language()][key]
    return template.format(**values) if values else template


def translator(lang: str = DEFAULT):
    """t(key, **values) for templates, bound to one language."""
    def t(key: str, **values) -> str:
        return text(key, lang, **values)

    t.lang = lang  # kept cards are kept per language
    return t


# ------------------------------------------------------------------ numbers
# Python writes 1,234.5; other languages swap the separators (Spanish: 1.234,5).

_SEPARATORS = {"en": (",", "."), "es": (".", ",")}  # (thousands, decimal) per language


def _localize(formatted: str, lang: str | None = None) -> str:
    thousands, decimal = _SEPARATORS.get(lang or language(), (",", "."))
    if (thousands, decimal) == (",", "."):
        return formatted
    return formatted.replace(",", "\0").replace(".", decimal).replace("\0", thousands)


def integer(value) -> str:
    """1234 -> '1,234' (English)."""
    return _localize(f"{int(value):,}")


def decimal(value: float, decimals: int) -> str:
    """Fixed decimals with thousands separators: 1234.5, 1 -> '1,234.5'."""
    return _localize(f"{float(value):,.{decimals}f}")


def percent(share: float, decimals: int = 1) -> str:
    """0.123 -> '12.3%' (Spanish: '12,3 %')."""
    return text("number.percent", value=_localize(f"{float(share) * 100:.{decimals}f}"))


def number(value: float) -> str:
    """For sentences and tables: 11245.03 -> '11,245'; 8.88 -> '8.88' (no scientific notation)."""
    value = float(value)
    return _localize(f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.3g}")


def compact(value: float, decimals: int | None = None) -> str:
    """Readable number for labels and ticks: 950 · 12.4K · 3.1M · 4.73.

    Pass `decimals` to print every label of one chart with the same precision.
    """
    value = float(value)
    magnitude = abs(value)
    if magnitude >= 1_000_000:
        return _localize(f"{value / 1_000_000:.1f}M".replace(".0M", "M"))
    if magnitude >= 10_000:
        return _localize(f"{value / 1_000:.1f}K".replace(".0K", "K"))
    if decimals is not None:
        return _localize(f"{value:,.{decimals}f}")
    if magnitude >= 100 or value == int(value):
        return _localize(f"{value:,.0f}")
    return _localize(f"{value:.2f}".rstrip("0").rstrip("."))


# -------------------------------------------------------------------- dates

def long_date(when) -> str:
    """15 January 2027 / 15 de enero de 2027."""
    months = text("month.long").split()
    return text("date.long", day=when.day, month=months[when.month - 1], year=when.year)


def date(when, fmt: str = "%d %b %Y") -> str:
    """strftime with the month names of the current language (%b short, %B long)."""
    months_short = text("month.short").split()
    months_long = text("month.long").split()
    fmt = fmt.replace("%b", months_short[when.month - 1]).replace("%B", months_long[when.month - 1])
    return when.strftime(fmt)


# -------------------------------------------------------------- chart locale
# Vega formats the numbers and dates it draws itself (axes, tooltips) with d3: these are the
# d3-format and d3-time-format locales for languages other than English (vega-embed options).

_VEGA_LOCALES = {
    "es": {
        "format": {"decimal": ",", "thousands": ".", "grouping": [3], "currency": ["", "\u00a0€"],
                   "percent": "\u00a0%"},
        "time": {
            "dateTime": "%A, %e de %B de %Y, %X", "date": "%d/%m/%Y", "time": "%H:%M:%S",
            "periods": ["AM", "PM"],
            "days": ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"],
            "shortDays": ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"],
            "months": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                       "septiembre", "octubre", "noviembre", "diciembre"],
            "shortMonths": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic"],
        },
    },
}


def vega_locale(lang: str | None = None) -> dict | None:
    """{"format": ..., "time": ...} for vega-embed, or None for English (Vega's own)."""
    return _VEGA_LOCALES.get(lang or language())


def vega_locale_json(lang: str | None = None) -> str:
    """The same, as JSON safe inside a <script> element ("" for English)."""
    import json
    locale = vega_locale(lang)
    return json.dumps(locale, ensure_ascii=False).replace("</", "<\\/") if locale else ""
