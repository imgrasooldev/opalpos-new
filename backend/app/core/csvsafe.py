"""CSV files people open in Excel: a cell that starts like a formula is shown as text, never run."""

import csv
import io
import re
from collections.abc import Iterable
from decimal import Decimal

# Excel, LibreOffice and Google Sheets treat these first characters as the start of a formula.
FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "\n")
PLAIN_NUMBER = re.compile(r"-?\d+(\.\d+)?")


def cell(value: object) -> str:
    """One CSV cell: None → "", and text that could run as a formula gets a leading '."""
    if value is None:
        return ""
    text = str(value)
    if isinstance(value, (int, float, Decimal)) or PLAIN_NUMBER.fullmatch(text):
        return text  # a negative number ("-12.50") is a number, not a formula
    return "'" + text if text.startswith(FORMULA_START) else text


class SafeWriter:
    """csv.writer that passes every value through `cell`."""

    def __init__(self, out: io.StringIO) -> None:
        self._writer = csv.writer(out)

    def writerow(self, row: Iterable[object]) -> None:
        self._writer.writerow([cell(value) for value in row])


def uncell(text: str) -> str:
    """Reading our own export back: drop the ' that `cell` added in front of a formula-like value."""
    if text.startswith("'") and text[1:2] and text[1:2] in "=+-@\t\r\n":
        return text[1:]
    return text
