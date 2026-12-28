"""Find problems in a dataset before analysing it.

Works on already-typed data (see utils.types).
"""
import re
import unicodedata

import pandas as pd

from csv_analyzer.i18n import decimal, integer, number, percent, text
from csv_analyzer.utils.types import TOTAL_LABEL, ColumnType

MOSTLY_EMPTY_RATIO = 0.5
# A value is "extreme" when it breaks the column's scale: more than this many
# times the 99th percentile. The usual IQR rule was tried first and rejected:
# on real skewed data (prices, review counts) it flags hundreds of legitimate
# values per column, which buries the few that are really suspicious.
EXTREME_FACTOR = 3.0
MIN_ROWS_FOR_EXTREMES = 100  # percentiles of a handful of values mean nothing
MIN_VALUES_FOR_SUM = 4       # with fewer, a last value that is the sum of the rest can be chance
FEW_CATEGORIES = 50          # a column with more different values than this...
MAX_CATEGORY_RATIO = 0.1     # ...is made of categories if they are at most a tenth of its rows
MAX_VARIANT_GROUPS = 3       # how many values written in several ways are named


def quality_report(df: pd.DataFrame, types: dict[str, ColumnType],
                   ambiguous: dict[str, str] | None = None) -> pd.DataFrame:
    """One row per column worth reviewing (missing values, empty, constant, outliers,
    a total among the data, one value written in several ways): a total first, then most missing first.

    ambiguous: numeric columns whose commas or dots could be decimals or thousands, with an example
    value as written in the file (utils.types.ambiguous_thousands).

    Columns: column, type, missing (%), issues (human-readable, in the current language),
    empty (no value at all: said once for all such columns by issue_sentences).
    """
    rows = []
    total = total_row(df, types)
    for col in df.columns:
        series = df[col]
        missing = series.isna().mean()
        issues = []
        if total and total[0] == col:
            issues.append(total[1])

        if missing == 1:
            issues.append(text("issue.empty"))
        else:
            if missing > MOSTLY_EMPTY_RATIO:
                issues.append(text("issue.mostly_empty", share=percent(missing, 0)))
            elif missing > 0:
                issues.append(text("issue.missing", share=percent(missing)) if missing >= 0.001
                              else text("issue.missing_tiny"))
            if series.nunique() == 1:
                issues.append(text("issue.constant", value=series.dropna().iloc[0]))
            if types.get(col) is ColumnType.NUMERIC:
                if mixed := df.attrs.get("mixed_numbers", {}).get(col):
                    issues.append(text("issue.mixed_either" if mixed[2] else "issue.mixed", one=mixed[0], other=mixed[1],
                                       either=mixed[2]))
                if ambiguous and col in ambiguous:
                    issues.append(comma_or_dot(ambiguous[col]))
                issues.extend(extreme_values(series))
            elif types.get(col) is ColumnType.CATEGORICAL:
                if mixed := df.attrs.get("mixed_numbers", {}).get(col):
                    issues.append(text("issue.mixed_unread", one=mixed[0], other=mixed[1], either=mixed[2]))
                issues.extend(written_in_several_ways(series))

        if issues:
            rows.append({"column": col, "type": types[col].value,
                         "missing": round(missing * 100, 1), "issues": "; ".join(issues), "empty": missing == 1,
                         "total": bool(total) and total[0] == col})

    report = pd.DataFrame(rows, columns=["column", "type", "missing", "issues", "empty", "total"])
    report = report.sort_values(["total", "missing"], ascending=False, ignore_index=True, kind="stable")  # ties keep file order
    return report.drop(columns="total")


def total_row(df: pd.DataFrame, types: dict[str, ColumnType]) -> tuple[str, str] | None:
    """(column, what to say) when a row is the total of the others."""
    found = find_total_row(df, types)
    if found is None:
        return None
    column, _, label = found
    return column, text("issue.total_row", label=label) if label else text("issue.total_last")


def find_total_row(df: pd.DataFrame, types: dict[str, ColumnType]) -> tuple[str, int, str | None] | None:
    """(column, position, label) of a row that is the total of the others, as accounting
    exports end: left in, every sum counts everything twice.

    Known by its label ("TOTAL", in the last row or beside a value that is the sum of the rest)
    or, when the label was in a column of numbers and got lost, by a last row with gaps whose
    value is that sum.
    """
    numeric = [c for c in df.columns if types.get(c) is ColumnType.NUMERIC]
    if len(df) < 3 or not numeric:
        return None
    last = len(df) - 1

    def adds_up(position: int) -> bool:
        with_value = [c for c in numeric if pd.notna(df[c].iloc[position])]
        return bool(with_value) and (position == last or any(_is_sum_of_the_rest(df[c], position) for c in with_value))

    for col, (position, label) in df.attrs.get("total_labels", {}).items():  # lost among dates or numbers
        if col in df.columns and position <= last and adds_up(position):
            return col, position, label
    for col in df.columns:
        if types.get(col) in (ColumnType.NUMERIC, ColumnType.DATETIME):
            continue
        labels = df[col].astype("string")
        found = labels.str.contains("total", case=False, regex=False).fillna(False).to_numpy().nonzero()[0]
        found = [i for i in found[:100] if TOTAL_LABEL.fullmatch(labels.iloc[i].strip())]
        if len(found) != 1:  # none, or an ordinary category that many rows have
            continue
        if adds_up(found[0]):
            return col, int(found[0]), labels.iloc[found[0]].strip()
    if df.iloc[last].isna().any():
        for col in numeric:
            if _is_sum_of_the_rest(df[col], last):
                return col, last, None
    return None


def _is_sum_of_the_rest(series: pd.Series, position: int) -> bool:
    values = series.astype("Float64")
    value = values.iloc[position]
    if pd.isna(value) or value == 0 or values.notna().sum() <= MIN_VALUES_FOR_SUM:
        return False
    rest = float(values.sum()) - float(value)
    return abs(rest - float(value)) <= max(0.011, 1e-9 * abs(rest))  # a cent of rounding


def written_in_several_ways(series: pd.Series) -> list[str]:
    several = spelling_groups(series)
    if not several:
        return []
    shown = ", ".join(" / ".join(quoted(name) for name in names[:3]) for names in several[:MAX_VARIANT_GROUPS])
    more = len(several) - MAX_VARIANT_GROUPS
    return [text("issue.variants", names=shown, more=text("issue.and_more", count=integer(more)) if more > 0 else "")]


def spelling_groups(series: pd.Series) -> list[list[str]]:
    """The values written in more than one way, each as its spellings, the most frequent first.

    "Barcelona", "barcelona" and "BARCELONA": one value to a person, three to every count.

    Only where values are shared by many rows, as categories are. In a list of people, "José"
    and "Jose" are two of them, and dozens of such pairs would bury what matters.
    """
    counts = series.dropna().astype(str).value_counts()
    if len(counts) > max(FEW_CATEGORIES, MAX_CATEGORY_RATIO * counts.sum()):
        return []
    groups: dict[str, list[str]] = {}
    for value in counts.index:  # most frequent first
        groups.setdefault(_same_value(value), []).append(value)
    return [names for names in groups.values() if len(names) > 1]


def quoted(name: str) -> str:
    # A web page shows two spaces as one, and then both ways would look the same.
    return text("issue.quoted", name=name.replace("  ", " \u00a0"))


def _same_value(value: str) -> str:
    """Without capitals, accents or repeated spaces. The ñ stays: "año" and "ano" are two words."""
    value = " ".join(value.casefold().split())
    if value.isascii():
        return value
    letters = unicodedata.normalize("NFD", unicodedata.normalize("NFC", value).replace("ñ", "\0"))
    return "".join(c for c in letters if not unicodedata.combining(c)).replace("\0", "ñ")


def comma_or_dot(example: str) -> str:
    """'1,234' or '1.234' read as 1.234: say so, and what it would mean if the mark separates thousands."""
    mark = "," if "," in example else "."
    read = float(example.replace(",", "."))
    return text("issue.ambiguous_comma" if mark == "," else "issue.ambiguous_dot", example=example,
                read=decimal(read, len(example.split(mark)[1])), thousands=example.replace(mark, ""))


def extreme_values(series: pd.Series) -> list[str]:
    """Values that don't fit the rest of the column (e.g. an 11,245 $ night, a 0 € price)."""
    values = series.dropna().astype(float)
    if len(values) < MIN_ROWS_FOR_EXTREMES:
        return []
    issues = []
    p1, p99 = values.quantile([0.01, 0.99])

    if p99 > 0:
        too_high = values[values > EXTREME_FACTOR * p99]
        if not too_high.empty:
            issues.append(text("issue.too_high", count=integer(len(too_high)), factor=number(EXTREME_FACTOR),
                               max=number(too_high.max()), p99=number(p99)))
    if p1 > 0 and (values == 0).any():
        issues.append(text("issue.zeros", count=integer((values == 0).sum())))
    if p1 >= 0 and (values < 0).any():
        issues.append(text("issue.negatives", count=integer((values < 0).sum())))
    return issues


format_number = number  # 11245.03 -> '11,245'; 8.88 -> '8.88' (csv_analyzer.i18n.number)


MAX_NAMES_IN_SENTENCE = 8


def issue_sentences(quality: pd.DataFrame, duplicates: int) -> list[tuple[str | None, str]]:
    """What to check, as (column or None, text), for people rather than as a table.

    Empty columns are said once, together ("12 empty columns: a, b, c, …"): exports often
    carry dozens of them and one line each buried the problems that matter. Duplicated
    rows come first, then empty columns, then the rest, most missing first.
    """
    sentences: list[tuple[str | None, str]] = []
    if duplicates:
        sentences.append((None, text("issue.duplicates_one") if duplicates == 1
                          else text("issue.duplicates", count=integer(duplicates))))
    empty = [row.column for row in quality.itertuples() if row.empty]
    if len(empty) == 1:
        sentences.append((empty[0], text("issue.empty")))
    elif empty:
        names = ", ".join(str(c) for c in empty[:MAX_NAMES_IN_SENTENCE])
        more = len(empty) - MAX_NAMES_IN_SENTENCE
        tail = text("issue.and_more", count=integer(more)) if more > 0 else ""
        sentences.append((None, text("issue.empty_columns", count=integer(len(empty)), names=names, more=tail)))
    sentences += [(row.column, row.issues) for row in quality.itertuples() if not row.empty]
    return sentences
