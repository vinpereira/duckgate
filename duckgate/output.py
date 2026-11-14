"""Render fetched query results as text — table, CSV, or JSON — with the standard library.

Results come from `cursor.fetchall()` (native Python values) plus the column names from
`cursor.description`, so printing never needs pandas.
"""

import csv
import datetime
import io
import json
import math
from decimal import Decimal

_SEPARATOR = "  "


def fetch_result(cursor) -> tuple[list[str], list[tuple]]:
    """Column names and all rows of an executed statement."""
    columns = [d[0] for d in cursor.description or []]
    return columns, cursor.fetchall()


def render_table(columns: list[str], rows: list[tuple]) -> str:
    cells = [[_cell(value) for value in row] for row in rows]
    lines = [list(columns), *cells]
    widths = [max(len(line[i]) for line in lines) for i in range(len(columns))]
    numeric = [_is_numeric_column(rows, i) for i in range(len(columns))]

    def fmt(line):
        parts = [
            text.rjust(width) if right else text.ljust(width)
            for text, width, right in zip(line, widths, numeric)
        ]
        return _SEPARATOR.join(parts).rstrip()

    return "\n".join(fmt(line) for line in lines)


def render_csv(columns: list[str], rows: list[tuple]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow("" if value is None else str(value) for value in row)
    return buffer.getvalue()


def render_json(columns: list[str], rows: list[tuple]) -> str:
    duplicates = sorted({c for c in columns if columns.count(c) > 1})
    if duplicates:
        raise ValueError(
            f"duplicate column names can't be written as JSON objects: {', '.join(duplicates)}"
            " — give them distinct aliases"
        )
    records = [{c: _jsonable(v) for c, v in zip(columns, row)} for row in rows]
    return json.dumps(records, indent=2, ensure_ascii=False, allow_nan=False)


def _cell(value) -> str:
    text = "NULL" if value is None else str(value)
    # keep each row on one line
    return text.replace("\r", "\\r").replace("\n", "\\n")


def _is_numeric(value) -> bool:
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def _is_numeric_column(rows: list[tuple], index: int) -> bool:
    values = [row[index] for row in rows if row[index] is not None]
    return bool(values) and all(_is_numeric(v) for v in values)


def _jsonable(value):
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else value
    if isinstance(value, Decimal):
        return _jsonable(float(value))
    if isinstance(value, (datetime.date, datetime.time)):  # datetime is a date subclass
        return value.isoformat()
    if isinstance(value, bytes):
        return value.hex()
    if value is None or isinstance(value, (bool, int, str)):
        return value
    return str(value)  # UUID, timedelta, ...
