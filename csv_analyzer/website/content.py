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
    FOOTER_GUIDE="CSV opens in one column",
    GUIDE_TEASER="Is Excel putting the whole file in one column?",
    GUIDE_TEASER_LINK="How to fix it in Excel itself",
    GUIDE=dict(
        SLUG="csv-one-column",
        TITLE="Excel opens a CSV in one column: how to fix it",
        DESCRIPTION=("Why Excel puts a whole CSV in column A and how to split it without it changing your amounts, "
                     "postcodes or accents. Step by step."),
        H1="Excel opens your CSV in one column",
        LEAD=("The file is almost certainly fine. Its columns are separated by one character and your Excel expects "
              "another. Import the file instead of opening it, and look at the amounts before you load it."),
        SKIP="Would you rather not touch Excel? Drop the file here.",
        ROWS=["date;city;postcode;amount", "2026-11-03;Dresden;01067;1234,50", "2026-11-04;Leipzig;04109;3,50"],
        SHEETS=[
            ("What you see", None),
            ("What you may get if you import it and press Load", [
                ["date", "city", "postcode", "amount"],
                ["03/11/2026", "Dresden", "!1067", "!123450"], ["04/11/2026", "Leipzig", "!4109", "!350"]]),
            ("What it should be", [
                ["date", "city", "postcode", "amount"],
                ["2026-11-03", "Dresden", "01067", "1234.5"], ["2026-11-04", "Leipzig", "04109", "3.5"]]),
        ],
        WARNING=("**Watch the amounts.** If the file says `1234,50` and your Excel uses a decimal point, importing it can "
                 "give you `123450`: a hundred times more, without a word. The same happens the other way round."),
        SECTIONS=[
            ("Why it happens",
             ["CSV stands for comma-separated values, but not every CSV has commas. Where the comma is the decimal "
              "mark, as in Spain, Germany or France, programs separate the columns with semicolons.",
              "When you double-click a CSV, Excel splits it by the list separator set in Windows for your region: a "
              "comma in the UK and the US, a semicolon in most of Europe. If the file has the other one, every line "
              "goes whole into column A."], []),
            ("Import it instead of opening it",
             ["This works whatever the file uses and changes nothing on your computer."],
             ["Open Excel with a blank workbook. Don’t double-click the CSV.",
              "At the top, on the **Data** tab, click **Get Data**, **From File**, **From Text/CSV**.",
              "Pick the file and click **Import**.",
              "In the preview, look at **Delimiter**. If the columns aren’t split, choose **Semicolon** or **Comma**.",
              "If accents look wrong, choose **65001: Unicode (UTF-8)** in **File Origin**.",
              "Compare the amounts and the codes with the file. If they are the same, click **Load** and you are done. "
              "If not, go on below."]),
            ("If the amounts or the codes have changed",
             ["In that same window you can undo what Excel guessed and tell it how the numbers are written."],
             ["Instead of **Load**, click **Transform Data**. Another window opens.",
              "On the right, in **Applied Steps**, click the X beside **Changed Type**. The values are again those in "
              "the file.",
              "Right-click the title of the column with the amounts, open **Change Type** and choose the last option, "
              "**Using Locale**.",
              "Choose **Decimal Number** and a locale that writes them like the file: **German (Germany)** for "
              "`1234,50`, **English (United States)** for `1234.50`. Click **OK**.",
              "Click **Close & Load**, at the top left. The rest, dates included, stays as text, just as "
              "it was in the file."]),
            ("If it is already open in one column",
             ["You can split the column where it is, as long as the columns to its right are empty: Excel writes over "
              "them. It doesn’t repair accents, and `01067` still becomes 1067. For that, import the file."],
             ["Click the letter **A** to select the whole column.",
              "At the top, on the **Data** tab, click **Text to Columns**.",
              "Choose **Delimited** and click **Next**.",
              "Tick **Semicolon** or **Comma**, whichever your file has, and click **Finish**."]),
            ("Changing the separator in Windows",
             ["There is another way: in the Windows region settings, **Additional settings**, change **List "
              "separator**. We wouldn’t start there. It affects every program on the computer, and the files that open "
              "well today will be the ones that break."], []),
        ],
        CHECK_TITLE="Before you save, check these",
        CHECK_LEAD=("If you save the CSV after Excel has changed something, the change stays in the file. Keep the "
                    "original and save your work as .xlsx."),
        CHECK_HEAD=["In the file", "In Excel", "What to do"],
        CHECKS=[
            ("01067", "1067", "Import it and remove the **Changed Type** step."),
            ("1-2", "a date", "The same. It happens with sizes, scores and references."),
            ("1234,50", "123450, or text that won’t add up",
             "Import it, remove **Changed Type** and set the column’s type **Using Locale**."),
            ("José", "JosÃ©", "Import it with **65001: Unicode (UTF-8)** in **File Origin**."),
            ("12345678901234567", "1.23457E+16, without its last digits",
             "Import it and remove **Changed Type**: Excel keeps only 15 digits of a number."),
        ],
        NOTE="Menu names from Excel for Windows in English. In other versions they may differ slightly.",
        DROP_TITLE="Or drop it here",
        DROP_TEXT=("CSV Checkup works out the separator, the decimal mark and the accents, keeps the zeros at the start of "
                   "codes, tells you what looks wrong and gives you back an Excel file with real columns. Free, no "
                   "sign-up."),
    ),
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
    FOOTER_GUIDE="El CSV se abre en una columna",
    GUIDE_TEASER="¿Excel mete todo el archivo en una sola columna?",
    GUIDE_TEASER_LINK="Cómo arreglarlo en el propio Excel",
    GUIDE=dict(
        SLUG="csv-una-columna",
        TITLE="Excel abre el CSV en una sola columna: cómo arreglarlo",
        DESCRIPTION=("Por qué Excel mete todo un CSV en la columna A y cómo separarlo sin que te cambie los importes, los "
                     "códigos postales ni los acentos. Paso a paso."),
        H1="Excel abre tu CSV en una sola columna",
        LEAD=("Lo más probable es que el archivo esté bien: sus columnas van separadas por comas y tu Excel espera "
              "puntos y comas. Impórtalo en lugar de abrirlo, y mira los importes antes de cargarlo."),
        SKIP="¿Prefieres no tocar Excel? Sube el archivo aquí.",
        ROWS=["fecha,ciudad,cp,importe", "2026-11-03,Barcelona,08001,1234.50", "2026-11-04,Badalona,08911,3.50"],
        SHEETS=[
            ("Lo que ves", None),
            ("Lo que puede salir si lo importas y pulsas Cargar", [
                ["fecha", "ciudad", "cp", "importe"],
                ["03/11/2026", "Barcelona", "!8001", "!123450"], ["04/11/2026", "Badalona", "!8911", "!350"]]),
            ("Lo que debería salir", [
                ["fecha", "ciudad", "cp", "importe"],
                ["2026-11-03", "Barcelona", "08001", "1234,5"], ["2026-11-04", "Badalona", "08911", "3,5"]]),
        ],
        WARNING=("**Cuidado con los importes.** Si el archivo trae `1234.50`, un Excel en español puede leer `123450` al "
                 "importarlo: cien veces más, y sin avisar. Toma el punto por separador de miles."),
        SECTIONS=[
            ("Por qué pasa",
             ["CSV significa «valores separados por comas». En España la coma ya es el signo decimal, así que Excel "
              "separa las columnas con punto y coma. Muchos programas y webs, sobre todo los que vienen del inglés, "
              "exportan con comas.",
              "Al hacer doble clic en un CSV, Excel usa el separador que Windows tiene para tu región. Si el archivo "
              "trae el otro, cada línea acaba entera en la columna A."], []),
            ("Impórtalo en lugar de abrirlo",
             ["Funciona con cualquier separador y no cambia nada en tu ordenador."],
             ["Abre Excel con un libro en blanco. No hagas doble clic en el CSV.",
              "Arriba, en la pestaña **Datos**, pulsa **Obtener datos**, **De un archivo**, **De texto/CSV**.",
              "Elige el archivo y pulsa **Importar**.",
              "En la vista previa, mira **Delimitador**. Si las columnas no salen separadas, elige **Coma** o **Punto "
              "y coma**.",
              "Si los acentos salen mal, elige **65001: Unicode (UTF-8)** en **Origen de archivo**.",
              "Compara los importes y los códigos con los del archivo. Si están igual, pulsa **Cargar** y ya está. Si "
              "han cambiado, sigue con el apartado siguiente."]),
            ("Si han cambiado los importes o los códigos",
             ["En esa misma ventana puedes deshacer lo que Excel ha adivinado y decirle cómo están escritos los "
              "números."],
             ["En lugar de **Cargar**, pulsa **Transformar datos**. Se abre otra ventana.",
              "A la derecha, en **Pasos aplicados**, pulsa la X de **Tipo cambiado**. Los valores vuelven a ser los del "
              "archivo.",
              "Haz clic derecho en el título de la columna de importes, entra en **Cambiar tipo** y elige la última "
              "opción, la de la configuración regional.",
              "Elige **Número decimal** y, como configuración regional, **Inglés (Estados Unidos)**, que escribe los "
              "decimales con punto. Pulsa **Aceptar**.",
              "Pulsa **Cerrar y cargar**, arriba a la izquierda. Lo demás, fechas incluidas, se queda como texto, "
              "tal como estaba en el archivo."]),
            ("Si ya lo tienes abierto en una columna",
             ["Puedes separar la columna ahí mismo, siempre que las de su derecha estén vacías: Excel escribe encima. "
              "No arregla los acentos, y `08001` pasa a ser 8001. Para eso, importa el archivo."],
             ["Haz clic en la letra **A** para seleccionar toda la columna.",
              "Arriba, en la pestaña **Datos**, pulsa **Texto en columnas**.",
              "Elige **Delimitados** y pulsa **Siguiente**.",
              "Marca **Coma** o **Punto y coma**, el que tenga tu archivo, y pulsa **Finalizar**."]),
            ("Cambiar el separador en Windows",
             ["Hay otra forma: en la configuración de región de Windows, **Configuración adicional**, cambiar el "
              "**Separador de listas**. No empezaríamos por ahí. Afecta a todos los programas del ordenador, y los "
              "archivos que hoy se abren bien serán los que se abran mal."], []),
        ],
        CHECK_TITLE="Antes de guardar, revisa esto",
        CHECK_LEAD=("Si guardas el CSV después de que Excel haya cambiado algo, el cambio se queda en el archivo. "
                    "Conserva el original y guarda tu trabajo como .xlsx."),
        CHECK_HEAD=["En el archivo", "En Excel", "Qué hacer"],
        CHECKS=[
            ("08001", "8001", "Impórtalo y quita el paso **Tipo cambiado**."),
            ("1-2", "01-feb", "Lo mismo. Pasa con tallas, resultados y referencias."),
            ("1234.50", "123450, o texto que no suma",
             "Impórtalo, quita **Tipo cambiado** y cambia el tipo de la columna con la configuración regional de "
             "inglés."),
            ("José", "JosÃ©", "Impórtalo con **65001: Unicode (UTF-8)** en **Origen de archivo**."),
            ("12345678901234567", "1,23457E+16, sin las últimas cifras",
             "Impórtalo y quita **Tipo cambiado**: Excel solo guarda 15 cifras de un número."),
        ],
        NOTE="Pasos comprobados en Excel para Windows en español, en diciembre de 2026. En otras versiones algún nombre puede variar.",
        DROP_TITLE="O súbelo aquí",
        DROP_TEXT=("CSV Checkup reconoce el separador, el signo decimal y los acentos, conserva los ceros iniciales de los "
                   "códigos, te dice qué parece estar mal y te devuelve un Excel con las columnas separadas. Gratis y "
                   "sin registro."),
    ),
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


def guide_path(lang: str) -> str:
    """/csv-one-column, /es/csv-una-columna: each language's address in its own words."""
    return f"{PREFIX[lang]}/{LANGUAGES[lang]['GUIDE']['SLUG']}"


def for_language(lang: str) -> SimpleNamespace:
    """The site's words in one language, plus the names shared by all (NAME, SOURCE_URL...)."""
    words = LANGUAGES[lang]
    prefix = PREFIX[lang]
    return SimpleNamespace(**words, NAME=NAME, AUTHOR=AUTHOR, AUTHOR_URL=AUTHOR_URL, SOURCE_URL=SOURCE_URL,
                           MAX_UPLOAD_MB=MAX_UPLOAD_MB, ART_ROWS=ART_ROWS, PREFIX=prefix, HOME=f"{prefix}/",
                           APP=f"{prefix}/app/", PRIVACY_URL=f"{prefix}/privacy",
                           GUIDE_URL=guide_path(lang))


# English, as module names: what older code and the tests read (content.TITLE, content.FAQ...).
globals().update({k: v for k, v in _EN.items() if k.isupper()})
