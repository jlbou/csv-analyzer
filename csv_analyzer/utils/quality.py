"""Find problems in a dataset before analysing it.

Works on already-typed data (see utils.types).
"""
import pandas as pd

from csv_analyzer.i18n import decimal, integer, number, percent, text
from csv_analyzer.utils.types import ColumnType

MOSTLY_EMPTY_RATIO = 0.5
# A value is "extreme" when it breaks the column's scale: more than this many
# times the 99th percentile. The usual IQR rule was tried first and rejected:
# on real skewed data (prices, review counts) it flags hundreds of legitimate
# values per column, which buries the few that are really suspicious.
EXTREME_FACTOR = 3.0
MIN_ROWS_FOR_EXTREMES = 100  # percentiles of a handful of values mean nothing


def quality_report(df: pd.DataFrame, types: dict[str, ColumnType],
                   ambiguous: dict[str, str] | None = None) -> pd.DataFrame:
    """One row per column worth reviewing (missing values, empty, constant, outliers), most missing first.

    ambiguous: numeric columns whose commas or dots could be decimals or thousands, with an example
    value as written in the file (utils.types.ambiguous_thousands).

    Columns: column, type, missing (%), issues (human-readable, in the current language),
    empty (no value at all: said once for all such columns by issue_sentences).
    """
    rows = []
    for col in df.columns:
        series = df[col]
        missing = series.isna().mean()
        issues = []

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
                if ambiguous and col in ambiguous:
                    issues.append(comma_or_dot(ambiguous[col]))
                issues.extend(extreme_values(series))

        if issues:
            rows.append({"column": col, "type": types[col].value,
                         "missing": round(missing * 100, 1), "issues": "; ".join(issues), "empty": missing == 1})

    report = pd.DataFrame(rows, columns=["column", "type", "missing", "issues", "empty"])
    return report.sort_values("missing", ascending=False, ignore_index=True, kind="stable")  # ties keep file order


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
