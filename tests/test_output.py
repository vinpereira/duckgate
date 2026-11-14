import datetime
import json
import math
import uuid
from decimal import Decimal

import duckdb
import pytest

from duckgate.output import fetch_result, render_csv, render_json, render_table

# --- table ---


def test_table_aligns_numbers_right_and_text_left():
    out = render_table(["id", "name"], [(1, "a"), (100, "bob")])
    assert out.splitlines() == [
        " id  name",
        "  1  a",
        "100  bob",
    ]


def test_table_header_wider_than_values():
    assert render_table(["identifier"], [(7,)]).splitlines() == ["identifier", "         7"]


def test_table_shows_null_as_null_and_keeps_ints_as_ints():
    out = render_table(["n"], [(1,), (None,)])
    assert out.splitlines() == ["   n", "   1", "NULL"]


def test_table_renders_dates_structs_and_lists():
    row = (datetime.date(2026, 11, 12), {"k": 1}, [1, 2])
    line = render_table(["d", "st", "l"], [row]).splitlines()[1]
    assert "2026-11-12" in line and "{'k': 1}" in line and "[1, 2]" in line


def test_table_escapes_newlines_so_rows_stay_on_one_line():
    out = render_table(["s"], [("a\nb",)])
    assert out.splitlines() == ["s", "a\\nb"]


def test_table_with_no_rows_prints_the_header():
    assert render_table(["a", "b"], []) == "a  b"


# --- csv ---


def test_csv_header_rows_and_null_as_empty():
    assert render_csv(["a", "b"], [(1, None), (2, "x")]) == "a,b\n1,\n2,x\n"


def test_csv_quotes_commas_quotes_and_newlines():
    out = render_csv(["s"], [("a,b",), ('say "hi"',), ("two\nlines",)])
    assert out == 's\n"a,b"\n"say ""hi"""\n"two\nlines"\n'


def test_csv_timestamps_like_duckdb():
    out = render_csv(["ts"], [(datetime.datetime(2026, 11, 12, 10, 0),)])
    assert out == "ts\n2026-11-12 10:00:00\n"


# --- json ---


def test_json_records_with_native_types():
    out = render_json(["n", "s", "z"], [(1, "a", None)])
    assert json.loads(out) == [{"n": 1, "s": "a", "z": None}]


def test_json_dates_and_timestamps_are_iso_strings():
    row = (datetime.date(2026, 11, 12), datetime.datetime(2026, 11, 12, 10, 0))
    assert json.loads(render_json(["d", "ts"], [row])) == [
        {"d": "2026-11-12", "ts": "2026-11-12T10:00:00"}
    ]


def test_json_decimal_uuid_and_nested_values():
    u = uuid.UUID("12345678-1234-5678-1234-567812345678")
    row = (Decimal("1.50"), u, {"k": [datetime.date(2026, 1, 1)]})
    assert json.loads(render_json(["dec", "id", "st"], [row])) == [
        {"dec": 1.5, "id": str(u), "st": {"k": ["2026-01-01"]}}
    ]


def test_json_nan_and_infinity_become_null():
    out = render_json(["f", "g"], [(math.nan, math.inf)])
    assert json.loads(out) == [{"f": None, "g": None}]  # strict JSON, no NaN tokens


def test_json_rejects_duplicate_column_names():
    with pytest.raises(ValueError, match="duplicate column"):
        render_json(["a", "a"], [(1, 2)])


def test_json_empty_result():
    assert json.loads(render_json(["a"], [])) == []


# --- fetch_result ---


def test_fetch_result_returns_columns_and_rows():
    cursor = duckdb.connect().execute("SELECT 1 AS a, 'x' AS b")
    assert fetch_result(cursor) == (["a", "b"], [(1, "x")])
