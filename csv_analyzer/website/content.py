"""Words used by the product site, in each language, kept apart from the templates so the
page, the structured data (JSON-LD) and llms.txt always say the same thing.

`for_language("es")` gives the Spanish words; every language has the same names (a test
checks it). The analyzer's own texts are in csv_analyzer/i18n.py.
"""
from types import SimpleNamespace

NAME = "CSV Analyzer"
AUTHOR = "Joel León"
AUTHOR_URL = "https://github.com/jlbou"
SOURCE_URL = "https://github.com/jlbou/csv-analyzer"
PACKAGE = "csv-checkup"  # on PyPI: pipx install csv-checkup

# The limit the analyzer enforces (MAX_UPLOAD_MB in web/app.py).
MAX_UPLOAD_MB = 30

# Where each language's site lives (the analyzer follows the same prefix: /es/app/).
PREFIX = {"en": "", "es": "/es"}
LANGUAGE_NAMES = {"en": "English", "es": "Español"}

_EN = dict(
    LANG="en",
    LOCALE="en_GB",
    TAGLINE="Drop a CSV. See what's in it.",
    DESCRIPTION=("Free online CSV and Excel analyzer: column types, data quality checks, statistics and "
                 "interactive charts in seconds. No sign-up; files are deleted after 30 minutes."),
    TITLE="CSV Analyzer: free online CSV and Excel analysis",
    OG_ALT="CSV Analyzer: drop a CSV and see its column types, missing values and charts",
    OG_IMAGE="og.png",
    SKIP="Skip to content",
    NAV_LABEL="Main",
    NAV_HOW="How it works",
    NAV_FAQ="Questions",
    OPEN="Open the analyzer",
    HERO_LINES=["Drop a CSV", "See what’s in it"],
    HERO_LEAD=("reads any CSV or Excel file, works out what each column holds, checks it for problems and "
               "draws the charts worth looking at. In seconds, in your browser."),
    DROP="Drop your CSV or Excel file here",
    DROP_HINT=f".csv, .xlsx, .xls, .ods, .tsv, .txt or .csv.gz, up to {MAX_UPLOAD_MB} MB",
    CHOOSE="Choose a file",
    ANALYZE="Analyze",
    NO_FILE="No file to hand?",
    TRY_SAMPLE="Open an example",
    FREE=("Free, no sign-up. Your file is analyzed in memory and deleted 30 minutes after your last click."),
    ART_TYPES=["identifier", "number", "category", "date", "30% missing"],
    ART_EMPTY="empty",
    ART_DATES=["8 Sep 2023", "12 Aug 2023", "12 Oct 2023"],
    HOW_TITLE="It reads the file the way you would",
    HOW_LEAD=("Separator, encoding and column types are worked out for you. If it gets a column "
              "wrong, change the type and everything updates."),
    TABLE_HEAD=["Column type", "Recognized from", "Example"],
    COLUMN_TYPES=[
        ("Number", "Decimal dots or commas, thousands separators, currency symbols, percentages", "1.234,50 €"),
        ("Date", "ISO dates and the common day-first and month-first formats", "08/09/2023"),
        ("Category", "Short text that repeats: cities, products, statuses", "Valencia"),
        ("Identifier", "Codes and ids, even when they look like numbers, so they are never averaged", "CLI0001"),
        ("Coordinates", "Latitude and longitude pairs, drawn on a map", "41.3874, 2.1686"),
    ],
    FEATURES=[
        ("Problems, before they cost you",
         "Empty and constant columns, missing values, duplicated rows and values far outside the rest "
         "are listed first, column by column."),
        ("The charts worth looking at",
         "Distributions, top categories, trends over time and a correlation map. Pick a column such as "
         "price and see what moves with it."),
        ("A report you can send",
         "Download everything as one HTML file that opens anywhere, offline, or share a read-only link "
         "that expires after 30 days."),
    ],
    PRIVACY_TITLE="Your file stays yours",
    PRIVACY_TEXT=("The file is analyzed in memory, and the file and its analysis are deleted 30 minutes "
                  "after your last click. Nothing is stored unless you create a share link, and you can delete "
                  "that link at any time."),
    PRIVACY_LINK="Read the privacy page",
    FAQ_TITLE="Questions",
    FAQ=[
        ("Which files work?",
         f"CSV files with a header row, separated by commas, semicolons, tabs or pipes, in UTF-8, "
         f"Windows-1252 or Latin-1, and spreadsheets: Excel (.xlsx, .xls) and OpenDocument (.ods). In a "
         f"spreadsheet, the table is found even below a title, and you can switch between sheets. Up to "
         f"{MAX_UPLOAD_MB} MB; larger CSV files can be compressed with gzip (.csv.gz)."),
        ("Do I need an account?",
         "No. Drop a file on this page or open the analyzer. It is free."),
        ("Is my data stored?",
         "No. Your file is analyzed in memory, and the file and its analysis are deleted 30 minutes "
         "after your last click. Only if you create a share link is the report kept, for 30 days at most, and you can "
         "delete it sooner."),
        ("Can I run it on my own computer?",
         f"Yes: it is open source. With Python 3.12 or newer, `pipx install {PACKAGE}` and then "
         f"`{PACKAGE}` opens it in your browser, running on your computer, for files up to 500 MB "
         f"that never leave it."),
        ("What is in the report?",
         "A summary, the data quality checks, statistics, the charts and, if your data has coordinates, "
         "a map. It is one HTML file with interactive charts that opens offline."),
        ("Who made it?",
         f"{AUTHOR}, a data engineering student. The code is open source on GitHub."),
    ],
    FOOTER=f"{NAME}, an open-source project by {AUTHOR}",
    PRIVACY="Privacy",
    SOURCE="Source code",
    LANGUAGE_LABEL="Language",
    NOT_FOUND_TITLE="Page not found",
    NOT_FOUND_HEADING="This page doesn’t exist",
    NOT_FOUND_TEXT="The address may be mistyped, or the page has moved.",
    NOT_FOUND_HOME="Go to the home page",
    FEATURE_EXTRA=["Detects number, date, category, identifier and coordinate columns",
                   "Detects the separator and the encoding",
                   "Reads Excel and OpenDocument spreadsheets, sheet by sheet"],
    OS="Any (runs in the browser)",
)

_ES = dict(
    LANG="es",
    LOCALE="es_ES",
    TAGLINE="Sube un CSV. Mira lo que contiene.",
    DESCRIPTION=("Analizador de CSV y Excel online y gratuito: tipos de columna, revisión de calidad, "
                 "estadísticas y gráficos interactivos en segundos. Sin registro; los archivos se borran a los 30 minutos."),
    TITLE="CSV Analyzer: analiza archivos CSV y Excel online y gratis",
    OG_ALT="CSV Analyzer: sube un CSV y mira sus tipos de columna, los valores que faltan y sus gráficos",
    OG_IMAGE="og-es.png",
    SKIP="Ir al contenido",
    NAV_LABEL="Principal",
    NAV_HOW="Cómo funciona",
    NAV_FAQ="Preguntas",
    OPEN="Abrir el analizador",
    HERO_LINES=["Sube un CSV", "Mira lo que contiene"],
    HERO_LEAD=("lee cualquier archivo CSV o Excel, deduce qué contiene cada columna, busca problemas y dibuja "
               "los gráficos que vale la pena mirar. En segundos, en tu navegador."),
    DROP="Sube tu CSV o Excel",
    DROP_HINT=f".csv, .xlsx, .xls, .ods, .tsv, .txt o .csv.gz, hasta {MAX_UPLOAD_MB} MB",
    CHOOSE="Elige un archivo",
    ANALYZE="Analizar",
    NO_FILE="¿No tienes ningún archivo a mano?",
    TRY_SAMPLE="Abre un ejemplo",
    FREE=("Gratis y sin registro. Tu archivo se analiza en memoria y se borra 30 minutos después de tu último clic."),
    ART_TYPES=["identificador", "número", "categoría", "fecha", "falta el 30 %"],
    ART_EMPTY="vacío",
    ART_DATES=["8 sept 2023", "12 ago 2023", "12 oct 2023"],
    HOW_TITLE="Lee el archivo como lo harías tú",
    HOW_LEAD=("El separador, la codificación y los tipos de columna se deducen solos. Si se equivoca "
              "con una columna, cambia el tipo y todo se actualiza."),
    TABLE_HEAD=["Tipo de columna", "Se reconoce por", "Ejemplo"],
    COLUMN_TYPES=[
        ("Número", "Decimales con punto o coma, separadores de miles, símbolos de moneda, porcentajes", "1.234,50 €"),
        ("Fecha", "Fechas ISO y los formatos habituales con el día o el mes primero", "08/09/2023"),
        ("Categoría", "Texto corto que se repite: ciudades, productos, estados", "Valencia"),
        ("Identificador", "Códigos e ids, aunque parezcan números, para que nunca se promedien", "CLI0001"),
        ("Coordenadas", "Pares de latitud y longitud, dibujados en un mapa", "41.3874, 2.1686"),
    ],
    FEATURES=[
        ("Los problemas, antes de que te cuesten caros",
         "Columnas vacías o constantes, valores que faltan, filas duplicadas y valores muy alejados del "
         "resto aparecen primero, columna por columna."),
        ("Los gráficos que vale la pena mirar",
         "Distribuciones, categorías más frecuentes, evolución en el tiempo y un mapa de correlación. "
         "Elige una columna, como el precio, y mira qué varía con ella."),
        ("Un informe que puedes enviar",
         "Descárgalo todo en un solo archivo HTML que se abre en cualquier sitio, sin conexión, o comparte "
         "un enlace de solo lectura que caduca a los 30 días."),
    ],
    PRIVACY_TITLE="Tu archivo sigue siendo tuyo",
    PRIVACY_TEXT=("El archivo se analiza en memoria, y el archivo y su análisis se borran 30 minutos después de tu último "
                  "clic. No se guarda nada salvo que crees un enlace para compartir, y puedes borrarlo "
                  "cuando quieras."),
    PRIVACY_LINK="Leer la página de privacidad",
    FAQ_TITLE="Preguntas",
    FAQ=[
        ("¿Qué archivos funcionan?",
         f"Archivos CSV con una fila de cabecera, separados por comas, puntos y coma, tabuladores o barras "
         f"verticales, en UTF-8, Windows-1252 o Latin-1, y hojas de cálculo: Excel (.xlsx, .xls) y OpenDocument "
         f"(.ods). En una hoja de cálculo, la tabla se encuentra aunque tenga un título encima, y puedes cambiar "
         f"de hoja. Hasta {MAX_UPLOAD_MB} MB; los CSV más grandes se pueden comprimir con gzip (.csv.gz)."),
        ("¿Necesito una cuenta?",
         "No. Sube un archivo en esta página o abre el analizador. Es gratis."),
        ("¿Se guardan mis datos?",
         "No. Tu archivo se analiza en memoria, y el archivo y su análisis se borran 30 minutos después de tu último clic. "
         "Solo si creas un enlace para compartir se guarda el informe, 30 días como máximo, y puedes "
         "borrarlo antes."),
        ("¿Puedo usarlo en mi propio ordenador?",
         f"Sí: es de código abierto. Con Python 3.12 o posterior, `pipx install {PACKAGE}` y después "
         f"`{PACKAGE}` lo abre en tu navegador, ejecutándose en tu ordenador, con archivos de hasta 500 MB "
         f"que no salen de él."),
        ("¿Qué incluye el informe?",
         "Un resumen, la revisión de calidad, las estadísticas, los gráficos y, si tus datos tienen "
         "coordenadas, un mapa. Es un solo archivo HTML con gráficos interactivos que se abre sin conexión."),
        ("¿Quién lo ha hecho?",
         f"{AUTHOR}, estudiante de ingeniería de datos. El código es abierto y está en GitHub."),
    ],
    FOOTER=f"{NAME}, un proyecto de código abierto de {AUTHOR}",
    PRIVACY="Privacidad",
    SOURCE="Código fuente",
    LANGUAGE_LABEL="Idioma",
    NOT_FOUND_TITLE="Página no encontrada",
    NOT_FOUND_HEADING="Esta página no existe",
    NOT_FOUND_TEXT="Puede que la dirección esté mal escrita o que la página se haya movido.",
    NOT_FOUND_HOME="Ir a la página de inicio",
    FEATURE_EXTRA=["Detecta columnas de números, fechas, categorías, identificadores y coordenadas",
                   "Detecta el separador y la codificación",
                   "Lee hojas de cálculo de Excel y OpenDocument, hoja por hoja"],
    OS="Cualquiera (funciona en el navegador)",
)

LANGUAGES = {"en": _EN, "es": _ES}


def for_language(lang: str) -> SimpleNamespace:
    """The site's words in one language, plus the names shared by all (NAME, SOURCE_URL...)."""
    words = LANGUAGES[lang]
    prefix = PREFIX[lang]
    return SimpleNamespace(**words, NAME=NAME, AUTHOR=AUTHOR, AUTHOR_URL=AUTHOR_URL, SOURCE_URL=SOURCE_URL,
                           MAX_UPLOAD_MB=MAX_UPLOAD_MB, PREFIX=prefix, HOME=f"{prefix}/",
                           APP=f"{prefix}/app/", PRIVACY_URL=f"{prefix}/privacy")


# English, as module names: what older code and the tests read (content.TITLE, content.FAQ...).
globals().update({k: v for k, v in _EN.items() if k.isupper()})
