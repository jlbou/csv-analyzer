"""Words used by the product site, in each language, kept apart from the templates so the
page, the structured data (JSON-LD) and llms.txt always say the same thing.

`for_language("es")` gives the Spanish words; every language has the same names (a test
checks it). The analyzer's own texts are in csv_analyzer/i18n.py.
"""
from types import SimpleNamespace

NAME = "CSV Checkup"
AUTHOR = "Joel León"
AUTHOR_URL = "https://github.com/jlbou"
SOURCE_URL = "https://github.com/jlbou/csv-checkup"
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
    DESCRIPTION=("Find what is wrong in a CSV or Excel file and download it clean: amounts, dates, totals, "
                 "duplicates. With charts, free and without sign-up; files are deleted after 30 minutes."),
    TITLE="CSV Checkup: analyze and clean CSV and Excel files online",
    OG_ALT="CSV Checkup: drop a CSV and see its column types, missing values and charts",
    OG_IMAGE="og.png",
    SKIP="Skip to content",
    NAV_LABEL="Main",
    NAV_HOW="How it works",
    NAV_FAQ="Questions",
    OPEN="Open the analyzer",
    HERO_LINES=["Drop a CSV", "See what’s in it"],
    HERO_LEAD=("reads CSV and Excel files as they come, tells you what is wrong with them, draws the charts "
               "worth looking at and gives you the data back clean. In seconds, in your browser."),
    DROP="Drop your CSV or Excel file here",
    DROP_HINT=f".csv, .xlsx, .xls, .ods, .tsv, .txt or .csv.gz, up to {MAX_UPLOAD_MB} MB",
    CHOOSE="Choose a file",
    ANALYZE="Analyze",
    NO_FILE="No file to hand?",
    TRY_SAMPLE="Open an example",
    FREE=("Free, no sign-up. Your file is analyzed in memory and deleted 30 minutes after your last click."),
    # The file drawn beside the title and what the tool makes of it (a test runs it for real).
    ART_FILE="sales_november.csv",
    ART_RAW=["Store;Sol 3", "Period;November 2026", "", "date;city;phone;amount",
             "03/11/2026;Barcelona;+34 612 345 678;1.234,50 €", "04/11/2026;barcelona;699 112 233;(80,00)",
             "16/11/2026;Barcelona;655 443 322;12,90 EUR", "TOTAL;;;1.167,40"],
    ART_HEAD=["date", "city", "phone", "amount"],
    ART_TYPES=["date", "category", "category", "number"],
    ART_NOTE="Total row out, one spelling for Barcelona, phone numbers untouched.",
    PROBLEMS_TITLE="Is your file doing this?",
    PROBLEMS_LEAD=("Files exported from banks, shops and accounting programs break in the same few ways. "
                   "This is what happens to each one here."),
    PROBLEMS=[
        ("The bank statement won’t open properly",
         "The lines about the account above the table are skipped, and the columns are read from their real header."),
        ("The amounts are text and won’t add up",
         "`1.234,50 €`, `49,90 EUR` and `(80,00)` become numbers, with the decimals they had."),
        ("The dates don’t sort",
         "A column written like `25/12/2026`, like `3 ene 2026` or like `Dec 28, 2026` is read as dates and written "
         "as `2026-12-25`."),
        ("The sum comes out double",
         "A TOTAL row left among the data counts as one more. You are told, and you can take it out."),
        ("The same city counts as two",
         "`Barcelona` and `barcelona` are pointed out, and you can have them written the same way."),
        ("Merged cells leave gaps",
         "A `North` merged beside four rows is given to all four, and columns with the same name below a merged `2025` and `2026` take the year."),
    ],
    HOW_TITLE="It reads the file the way you would",
    HOW_LEAD=("Separator, encoding and column types are worked out for you. If it gets a column "
              "wrong, change the type and everything updates."),
    TABLE_HEAD=["Column type", "Recognized from", "Example"],
    COLUMN_TYPES=[
        ("Number", "Decimal dots or commas, thousands separators, currencies, percentages, negatives in brackets", "1.234,50 €"),
        ("Date", "ISO dates, the common day-first and month-first formats, and months in words", "08/09/2023"),
        ("Category", "Short text that repeats: cities, products, statuses", "Valencia"),
        ("Identifier", "Codes and ids, even when they look like numbers, so they are never averaged", "CLI0001"),
        ("Coordinates", "Latitude and longitude pairs, drawn on a map", "41.3874, 2.1686"),
    ],
    FEATURES=[
        ("The data back, clean",
         "Download it as Excel or CSV with the corrections you tick. Anything it doesn’t understand is left as "
         "it was, and your own file is never changed."),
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
         f"Windows-1252 or Latin-1, and spreadsheets: Excel (.xlsx, .xls) and OpenDocument (.ods). The "
         f"table is found even below a title or a few notes, and you can switch between sheets. Up to "
         f"{MAX_UPLOAD_MB} MB; larger CSV files can be compressed with gzip (.csv.gz)."),
        ("What else does it check?",
         "Missing values, empty and constant columns, duplicated rows, and values far outside the rest, such as "
         "a price a hundred times higher than the others."),
        ("What if it reads something wrong?",
         "You can change a column’s type, and read the file again with another separator, encoding, header row or "
         "decimal mark. When a number could be read two ways, such as `1,250`, it says so."),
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
                   "Reads Excel and OpenDocument spreadsheets, sheet by sheet, with their merged cells",
                   "Finds missing values, duplicated rows, total rows and values written in several ways",
                   "Downloads the clean data as Excel or CSV"],
    OS="Any (runs in the browser)",
)

_ES = dict(
    LANG="es",
    LOCALE="es_ES",
    TAGLINE="Sube un CSV. Mira lo que contiene.",
    DESCRIPTION=("Encuentra qué falla en un CSV o Excel y descárgalo limpio: importes, fechas, totales, "
                 "duplicados. Con gráficos, gratis y sin registro; los archivos se borran a los 30 minutos."),
    TITLE="CSV Checkup: analiza y limpia CSV y Excel online, gratis",
    OG_ALT="CSV Checkup: sube un CSV y mira sus tipos de columna, los valores que faltan y sus gráficos",
    OG_IMAGE="og-es.png",
    SKIP="Ir al contenido",
    NAV_LABEL="Principal",
    NAV_HOW="Cómo funciona",
    NAV_FAQ="Preguntas",
    OPEN="Abrir el analizador",
    HERO_LINES=["Sube un CSV", "Mira lo que contiene"],
    HERO_LEAD=("lee los archivos CSV y Excel tal como vienen, te dice qué falla, dibuja los gráficos que vale "
               "la pena mirar y te devuelve los datos limpios. En segundos, en tu navegador."),
    DROP="Sube tu CSV o Excel",
    DROP_HINT=f".csv, .xlsx, .xls, .ods, .tsv, .txt o .csv.gz, hasta {MAX_UPLOAD_MB} MB",
    CHOOSE="Elige un archivo",
    ANALYZE="Analizar",
    NO_FILE="¿No tienes ningún archivo a mano?",
    TRY_SAMPLE="Abre un ejemplo",
    FREE=("Gratis y sin registro. Tu archivo se analiza en memoria y se borra 30 minutos después de tu último clic."),
    ART_FILE="ventas_noviembre.csv",
    ART_RAW=["Tienda;Sol 3", "Periodo;noviembre 2026", "", "fecha;ciudad;teléfono;importe",
             "03/11/2026;Barcelona;+34 612 345 678;1.234,50 €", "04/11/2026;barcelona;699 112 233;(80,00)",
             "16/11/2026;Barcelona;655 443 322;12,90 EUR", "TOTAL;;;1.167,40"],
    ART_HEAD=["fecha", "ciudad", "teléfono", "importe"],
    ART_TYPES=["fecha", "categoría", "categoría", "número"],
    ART_NOTE="Sin la fila de total, Barcelona escrita de una sola forma y los teléfonos intactos.",
    PROBLEMS_TITLE="¿A tu archivo le pasa esto?",
    PROBLEMS_LEAD=("Los archivos que exportan los bancos, las tiendas y los programas de contabilidad fallan casi "
                   "siempre en lo mismo. Esto es lo que se hace aquí en cada caso."),
    PROBLEMS=[
        ("El extracto del banco no se abre bien",
         "Se saltan las líneas de la cuenta que hay encima de la tabla, y las columnas se leen desde su cabecera."),
        ("Los importes son texto y no se pueden sumar",
         "`1.234,50 €`, `49,90 EUR` y `(80,00)` pasan a ser números, con los decimales que tenían."),
        ("Las fechas no se ordenan",
         "Una columna escrita como `25/12/2026`, como `3 ene 2026` o como `Dec 28, 2026` se lee como fechas y se "
         "escribe como `2026-12-25`."),
        ("La suma sale el doble",
         "Una fila TOTAL entre los datos cuenta como una más. Se te avisa y puedes quitarla."),
        ("La misma ciudad cuenta como dos",
         "`Barcelona` y `barcelona` se señalan, y puedes hacer que se escriban igual."),
        ("Las celdas combinadas dejan huecos",
         "Un `Norte` combinado junto a cuatro filas pasa a las cuatro, y las columnas con el mismo nombre bajo un `2025` y un `2026` combinados llevan el año."),
    ],
    HOW_TITLE="Lee el archivo como lo harías tú",
    HOW_LEAD=("El separador, la codificación y los tipos de columna se deducen solos. Si se equivoca "
              "con una columna, cambia el tipo y todo se actualiza."),
    TABLE_HEAD=["Tipo de columna", "Se reconoce por", "Ejemplo"],
    COLUMN_TYPES=[
        ("Número", "Decimales con punto o coma, separadores de miles, monedas, porcentajes, negativos entre paréntesis", "1.234,50 €"),
        ("Fecha", "Fechas ISO, los formatos habituales con el día o el mes primero, y los meses en letras", "08/09/2023"),
        ("Categoría", "Texto corto que se repite: ciudades, productos, estados", "Valencia"),
        ("Identificador", "Códigos e ids, aunque parezcan números, para que nunca se promedien", "CLI0001"),
        ("Coordenadas", "Pares de latitud y longitud, dibujados en un mapa", "41.3874, 2.1686"),
    ],
    FEATURES=[
        ("Los datos de vuelta, limpios",
         "Descárgalos en Excel o CSV con las correcciones que marques. Lo que no se entiende se deja como estaba, "
         "y tu archivo no se modifica nunca."),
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
         f"(.ods). La tabla se encuentra aunque tenga encima un título o unas notas, y puedes cambiar "
         f"de hoja. Hasta {MAX_UPLOAD_MB} MB; los CSV más grandes se pueden comprimir con gzip (.csv.gz)."),
        ("¿Qué más revisa?",
         "Valores que faltan, columnas vacías o constantes, filas duplicadas y valores muy alejados del resto, como "
         "un precio cien veces más alto que los demás."),
        ("¿Y si lee algo mal?",
         "Puedes cambiar el tipo de una columna y volver a leer el archivo con otro separador, codificación, fila de "
         "cabecera o signo decimal. Cuando un número se puede leer de dos formas, como `1,250`, te avisa."),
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
                   "Lee hojas de cálculo de Excel y OpenDocument, hoja por hoja, con sus celdas combinadas",
                   "Encuentra valores que faltan, filas duplicadas, filas de total y valores escritos de varias formas",
                   "Descarga los datos limpios en Excel o CSV"],
    OS="Cualquiera (funciona en el navegador)",
)

LANGUAGES = {"en": _EN, "es": _ES}


# What the tool makes of ART_RAW, in every language.
ART_ROWS = [("2026-11-03", "Barcelona", "+34 612 345 678", "1234.50"),
            ("2026-11-04", "Barcelona", "699 112 233", "-80.00"),
            ("2026-11-16", "Barcelona", "655 443 322", "12.90")]


def for_language(lang: str) -> SimpleNamespace:
    """The site's words in one language, plus the names shared by all (NAME, SOURCE_URL...)."""
    words = LANGUAGES[lang]
    prefix = PREFIX[lang]
    return SimpleNamespace(**words, NAME=NAME, AUTHOR=AUTHOR, AUTHOR_URL=AUTHOR_URL, SOURCE_URL=SOURCE_URL,
                           MAX_UPLOAD_MB=MAX_UPLOAD_MB, ART_ROWS=ART_ROWS, PREFIX=prefix, HOME=f"{prefix}/",
                           APP=f"{prefix}/app/", PRIVACY_URL=f"{prefix}/privacy")


# English, as module names: what older code and the tests read (content.TITLE, content.FAQ...).
globals().update({k: v for k, v in _EN.items() if k.isupper()})
