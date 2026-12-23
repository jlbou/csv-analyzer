import pandas as pd
import pytest

from csv_analyzer.utils.types import ColumnType, apply_types, infer_column_type, to_datetime, to_number


def s(*values):
    """A raw column, as the loader returns it: strings, None for empty cells."""
    return pd.Series(values, dtype="string")


# ------------------------------------------------------------------ numbers

@pytest.mark.parametrize("values, expected", [
    (("1.5", "2", "-3.25"), [1.5, 2.0, -3.25]),            # dot decimal
    (("1,5", "2", "-3,25"), [1.5, 2.0, -3.25]),            # comma decimal (Spanish Excel)
    (("1.234,5", "12,0", "999"), [1234.5, 12.0, 999.0]),   # thousands dot + comma decimal
    (("1.234", "2.5"), [1.234, 2.5]),                      # no comma anywhere: dots are decimals
])
def test_to_number(values, expected):
    assert to_number(s(*values)).tolist() == expected


def test_one_bad_value_does_not_break_decimal_commas():
    assert to_number(s("1,5", "oops", "2,25")).tolist()[::2] == [1.5, 2.25]


def test_dot_decimals_are_never_read_as_thousands():
    # "1,234" (English thousands) next to "2.5" must not turn 2.5 into 25
    assert 25 not in to_number(s("2.5", "3.75", "1,234")).dropna().tolist()


def test_numeric_column():
    assert infer_column_type(s("10", "20,5", "7", None)) is ColumnType.NUMERIC


def test_mostly_text_is_not_numeric():
    assert infer_column_type(s("10", "20", "n/a", "unknown")) is not ColumnType.NUMERIC


# ---------------------------------------------------------- numbers as codes

def test_postal_code_by_name_is_categorical():
    assert infer_column_type(s("25001", "17002", "43201"), name="postal_code") is ColumnType.CATEGORICAL


def test_leading_zeros_mean_code():
    assert infer_column_type(s("08001", "08002", "17003")) is ColumnType.CATEGORICAL


def test_leading_zero_survives_conversion():
    raw = pd.DataFrame({"cp": s("08001", "17002")})
    df, _ = apply_types(raw, {"cp": ColumnType.CATEGORICAL})
    assert df["cp"].tolist() == ["08001", "17002"]


def test_unique_numeric_id_is_identifier():
    ids = s(*[str(i) for i in range(1, 31)])
    assert infer_column_type(ids, name="client_id") is ColumnType.IDENTIFIER


def test_id_token_does_not_match_inside_words():
    # "paid" contains "id" but is a quantity, not an identifier
    amounts = s(*[str(i) for i in range(1, 31)])
    assert infer_column_type(amounts, name="amount_paid") is ColumnType.NUMERIC


# -------------------------------------------------------------------- dates

def test_iso_dates():
    assert infer_column_type(s("2023-01-05", "2023-02-10", "2024-12-31")) is ColumnType.DATETIME


def test_european_dates_are_day_first():
    parsed = to_datetime(s("05/01/2023", "25/12/2023"))
    assert parsed.dt.month.tolist() == [1, 12]
    assert parsed.dt.day.tolist() == [5, 25]


# --------------------------------------------------------------------- text

def test_low_cardinality_labels_are_categorical():
    regions = s(*(["Catalunya", "Aragó", "València"] * 10))
    assert infer_column_type(regions) is ColumnType.CATEGORICAL


def test_unique_strings_are_identifiers():
    emails = s(*[f"user{i}@example.com" for i in range(30)])
    assert infer_column_type(emails) is ColumnType.IDENTIFIER


def test_long_free_text():
    comments = s(*(["The delivery was late but the product works perfectly fine."] * 4 + ["Short."]))
    assert infer_column_type(comments) is ColumnType.TEXT


def test_booleans_are_categorical():
    assert infer_column_type(s("yes", "no", "yes", "no")) is ColumnType.CATEGORICAL


def test_empty_column():
    assert infer_column_type(s(None, None, "")) is ColumnType.CATEGORICAL


# ---------------------------------------------------------------- apply_types

def test_apply_types_converts_and_reports_failures():
    raw = pd.DataFrame({"price": s("1,5", "oops", None), "day": s("2023-01-01", "2023-01-02", "2023-01-03")})
    df, failed = apply_types(raw, {"price": ColumnType.NUMERIC, "day": ColumnType.DATETIME})

    assert df["price"].iloc[0] == 1.5
    assert pd.api.types.is_datetime64_any_dtype(df["day"])
    # "oops" could not be converted; the empty cell does not count as a failure
    assert failed == {"price": 1}


def test_apply_types_does_not_modify_raw():
    raw = pd.DataFrame({"x": s("1", "2")})
    original = raw.copy()
    apply_types(raw, {"x": ColumnType.NUMERIC})
    pd.testing.assert_frame_equal(raw, original)


# ------------------------------------------------- real-world formats (Airbnb)

@pytest.mark.parametrize("values, expected", [
    (("$274.00", "$1,234.50", "$12.81"), [274.0, 1234.5, 12.81]),   # Inside Airbnb prices
    (("12 €", "1.234,50 €", "0,99 €"), [12.0, 1234.5, 0.99]),       # Spanish style with symbol
    (("95%", "100%", "0%"), [95.0, 100.0, 0.0]),                    # rates
])
def test_currency_and_percentages(values, expected):
    assert to_number(s(*values)).tolist() == expected


def test_price_column_is_numeric():
    assert infer_column_type(s("$274.00", "$45.10", None, "$1,020.00")) is ColumnType.NUMERIC


def test_repeated_id_with_few_values_is_categorical():
    # store_id: ten stores, each with many rows; a useful group
    store_ids = s(*[str(i % 10) for i in range(40)])
    assert infer_column_type(store_ids, name="store_id") is ColumnType.CATEGORICAL


def test_repeated_id_with_many_values_is_an_identifier():
    # host_id: thousands of hosts, some with several flats; it names hosts, it doesn't group
    host_ids = s(*[str(1000 + i // 3) for i in range(600)])  # 200 hosts, 3 flats each
    assert infer_column_type(host_ids, name="host_id") is ColumnType.IDENTIFIER


def test_repeated_id_at_the_limit():
    from csv_analyzer.utils.types import ID_MAX_GROUPS
    at_limit = s(*[str(i % ID_MAX_GROUPS) for i in range(ID_MAX_GROUPS * 4)])
    above = s(*[str(i % (ID_MAX_GROUPS + 1)) for i in range((ID_MAX_GROUPS + 1) * 4)])
    assert infer_column_type(at_limit, name="host_id") is ColumnType.CATEGORICAL
    assert infer_column_type(above, name="host_id") is ColumnType.IDENTIFIER


def test_constant_number_is_not_numeric():
    assert infer_column_type(s(*["20260917041147"] * 30), name="scrape_id") is not ColumnType.NUMERIC
    assert infer_column_type(s(*["7"] * 30), name="version") is ColumnType.CATEGORICAL


def test_urls_are_identifiers():
    urls = s(*[f"https://www.airbnb.com/users/show/{i}" for i in range(5)])
    assert infer_column_type(urls) is ColumnType.IDENTIFIER


def test_t_f_flags_are_categorical():
    assert infer_column_type(s("t", "f", "f", "t")) is ColumnType.CATEGORICAL


def test_find_coordinates():
    from csv_analyzer.utils.types import find_coordinates
    df = pd.DataFrame({"latitude": [41.4, 41.38], "longitude": [2.17, 2.15], "price": [100.0, 80.0]})
    types = {c: ColumnType.NUMERIC for c in df.columns}
    assert find_coordinates(df, types) == ("latitude", "longitude")


def test_no_coordinates_when_values_out_of_range():
    from csv_analyzer.utils.types import find_coordinates
    df = pd.DataFrame({"lat": [400.0], "lon": [2.1]})
    assert find_coordinates(df, {c: ColumnType.NUMERIC for c in df.columns}) is None


# ------------------------------------------------------------- big columns

def test_big_columns_are_sampled_but_uniqueness_uses_every_value():
    # 12,000 rows: formats are guessed on a sample, uniqueness on the whole column
    ids = s(*[f"LST{i:06d}" for i in range(12_000)])
    assert infer_column_type(ids) is ColumnType.IDENTIFIER
    prices = s(*[f"${i % 500 + 10}.00" for i in range(12_000)])
    assert infer_column_type(prices, name="price") is ColumnType.NUMERIC


def test_arrow_noise_pattern_covers_every_python_space():
    import sys
    from csv_analyzer.utils.types import _UNICODE_SPACES
    assert set(_UNICODE_SPACES) == {c for c in range(sys.maxunicode + 1) if chr(c).isspace()}


def test_arrow_and_python_noise_removal_agree():
    import pandas as pd
    from csv_analyzer.utils.types import _NOISE, _remove_noise
    values = ["1 234", "12 €", "　$5", "x 9", None, "€ 1.234,5", "£7", "¥ 8\t"]
    arrow = pd.Series(values, dtype="str")
    assert _remove_noise(arrow).tolist() == arrow.str.replace(_NOISE, "", regex=True).tolist()


# ------------------------------------------------- cells that say "no value"

@pytest.mark.parametrize("mark", ["?", "-", "--", "–", "—", "n/d", "N/D", "s/d", "n.a.", " ? "])
def test_no_value_marks_do_not_change_the_type(mark):
    assert infer_column_type(s("1.234,5", "980,00", "2.150", mark, mark)) is ColumnType.NUMERIC
    assert infer_column_type(s("25/12/2026", "26/12/2026", mark, mark)) is ColumnType.DATETIME


def test_no_value_marks_are_missing_not_failed():
    df, failed = apply_types(pd.DataFrame({"amount": s("1.234,5", "?", "-", "abc")}), {"amount": ColumnType.NUMERIC})
    assert df["amount"].isna().tolist() == [False, True, True, True]
    assert failed == {"amount": 1}  # only "abc"


def test_real_text_still_decides_the_type():
    assert infer_column_type(s("12", "15", "pending", "unknown")) is ColumnType.CATEGORICAL
    assert infer_column_type(s("?", "-", "?")) is ColumnType.CATEGORICAL  # nothing to go by


def test_ambiguous_thousands_are_seen_among_no_value_marks():
    from csv_analyzer.utils.types import ambiguous_thousands
    raw = pd.DataFrame({"price": s("1,250", "?", "999")})
    assert ambiguous_thousands(raw, {"price": ColumnType.NUMERIC}) == {"price": "1,250"}
