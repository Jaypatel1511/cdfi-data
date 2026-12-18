import pytest
import pandas as pd
from cdfidata.pipeline.cleaner import (
    normalize_columns, cast_types, clean_strings,
    drop_empty_rows, standardize
)


def test_normalize_columns():
    df = pd.DataFrame({"AMOUNT": [1, 2], "STATE": ["IL", "NY"]})
    col_map = {"AMOUNT": "amount", "STATE": "state"}
    result = normalize_columns(df, col_map)
    assert "amount" in result.columns
    assert "state" in result.columns


def test_cast_types_float():
    df = pd.DataFrame({"amount": ["1000.50", "2000.00", "abc"]})
    result = cast_types(df, {"amount": "float"})
    assert result["amount"].dtype == float
    assert pd.isna(result["amount"].iloc[2])


def test_cast_types_bool():
    df = pd.DataFrame({"flag": ["Y", "N", "YES", "NO", "1", "0"]})
    result = cast_types(df, {"flag": "bool"})
    assert result["flag"].iloc[0] == True
    assert result["flag"].iloc[1] == False


def test_clean_strings():
    df = pd.DataFrame({"name": ["  IL  ", "  NY  "]})
    result = clean_strings(df)
    assert result["name"].iloc[0] == "IL"


def test_drop_empty_rows():
    df = pd.DataFrame({"amount": [100, None, 200], "state": ["IL", "NY", None]})
    result = drop_empty_rows(df, required_cols=["amount"])
    assert len(result) == 2


def test_standardize_pipeline():
    df = pd.DataFrame({
        "AMOUNT": ["1000", "2000", None],
        "STATE": [" IL ", " NY ", " CA "],
    })
    result = standardize(
        df,
        column_map={"AMOUNT": "amount", "STATE": "state"},
        dtype_map={"amount": "float"},
        required_cols=["amount"],
    )
    assert "amount" in result.columns
    assert "state" in result.columns
    assert len(result) == 2


# ── pandas string dtype (pandas 3 default; 2.x under future.infer_string) ────
#
# read_csv(dtype=str) yields the `str` StringDtype on pandas 3. 0.4.0 chose the
# columns to strip with select_dtypes(include="object"): pandas 3 still includes
# `str` there, but only under a Pandas4Warning, and pandas 4 drops it, so the
# strip would silently stop.

def _pandas_before(major, minor):
    return tuple(int(x) for x in pd.__version__.split(".")[:2]) < (major, minor)


def _future_string_frame():
    """A frame read the way load() reads, with pandas' string dtype in force."""
    import io
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # the option itself is deprecated on pandas 3
        try:
            with pd.option_context("future.infer_string", True):
                df = pd.read_csv(io.StringIO("STATE,FLAG,AMOUNT\n  IL  ,Y,1\n NY ,,2\n"), dtype=str)
        except ImportError as e:  # pandas < 2.3 backs `str` with pyarrow only
            pytest.skip(f"pandas {pd.__version__}: future.infer_string needs pyarrow ({e}); "
                        f"the pandas 2.3 and 3.x legs run this")
    if not isinstance(df["STATE"].dtype, pd.StringDtype) and _pandas_before(2, 3):
        # pandas 2.2 with pyarrow accepts the option but read_csv(dtype=str), the
        # way load() reads, still gives object there; the object path is covered
        # by the tests above. From 2.3 on this frame must be StringDtype.
        pytest.skip(f"pandas {pd.__version__}: read_csv(dtype=str) gives "
                    f"{df['STATE'].dtype} even under future.infer_string; "
                    f"the pandas 2.3 and 3.x legs run this")
    assert isinstance(df["STATE"].dtype, pd.StringDtype), (
        f"test precondition: expected a string dtype, got {df['STATE'].dtype}"
    )
    return df


def _pandas4_warning():
    return getattr(pd.errors, "Pandas4Warning", None)


def test_clean_strings_strips_string_dtype_columns_without_deprecated_paths():
    import warnings
    df = _future_string_frame()
    with warnings.catch_warnings():
        if _pandas4_warning() is not None:
            warnings.simplefilter("error", _pandas4_warning())
        out = clean_strings(df)
    assert out["STATE"].tolist() == ["IL", "NY"]


def test_standardize_under_future_string_strips_and_keeps_bools():
    import warnings
    df = _future_string_frame()
    with warnings.catch_warnings():
        if _pandas4_warning() is not None:
            warnings.simplefilter("error", _pandas4_warning())
        out = standardize(
            df,
            column_map={"STATE": "state", "FLAG": "flag", "AMOUNT": "amount"},
            dtype_map={"flag": "bool", "amount": "float"},
            required_cols=["amount"],
        )
    assert out["state"].tolist() == ["IL", "NY"]
    assert out["flag"].iloc[0] == True and pd.isna(out["flag"].iloc[1])


def test_clean_strings_selects_every_text_dtype():
    df = pd.DataFrame({
        "obj": pd.Series([" a "], dtype=object),
        "string": pd.Series([" b "], dtype="string"),
        "num": [1.5],
    })
    out = clean_strings(df)
    assert out["obj"].iloc[0] == "a"
    assert out["string"].iloc[0] == "b"
    assert out["num"].iloc[0] == 1.5


def test_bool_column_with_a_blank_does_not_crash_standardize():
    # CLR_DTYPES casts low_income_area / minority_area / rural_area to bool.
    # A blank cell leaves the column object dtype (True/False/None); 0.4.0 then
    # called .str.strip() on it and raised AttributeError, on every pandas.
    df = pd.DataFrame({"FLAG": ["Y", None, "N"], "AMOUNT": ["1", "2", "3"]}, dtype=object)
    out = standardize(df, {"FLAG": "flag", "AMOUNT": "amount"},
                      {"flag": "bool", "amount": "float"}, required_cols=["amount"])
    assert out["flag"].iloc[0] == True
    assert pd.isna(out["flag"].iloc[1])
    assert out["flag"].iloc[2] == False


# ── a blank is not a "no" ────────────────────────────────────────────────────

def test_bool_value_sets_hold_no_blank():
    from cdfidata.utils.schema import BOOL_FALSE_VALUES, BOOL_TRUE_VALUES
    blanks = sorted(repr(v) for v in BOOL_FALSE_VALUES | BOOL_TRUE_VALUES if not v.strip())
    assert not blanks, f"a blank in a bool value set fabricates an answer: {blanks}"


def test_whitespace_only_bool_cell_is_none_not_false():
    # read_csv already makes an empty cell NaN; a whitespace-only cell survives
    # as "  " and, stripped, used to match "" in BOOL_FALSE_VALUES -> False.
    import io
    df = pd.read_csv(io.StringIO("FLAG,AMOUNT\nY,1\n   ,2\nN,3\n,4\n"), dtype=str)
    assert df["FLAG"].iloc[1] == "   "  # precondition: the blank reaches the parser
    out = standardize(df, {"FLAG": "flag", "AMOUNT": "amount"},
                      {"flag": "bool", "amount": "float"}, required_cols=["amount"])
    flags = out["flag"].tolist()
    assert flags[0] is True and flags[2] is False
    assert flags[1] is None, f"whitespace-only cell became {flags[1]!r}, not None"
    assert pd.isna(flags[3])
