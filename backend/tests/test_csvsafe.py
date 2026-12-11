from decimal import Decimal

import pytest

from app.core.csvsafe import cell


@pytest.mark.parametrize(
    ("value", "out"),
    [
        ('=HYPERLINK("https://evil","x")', '\'=HYPERLINK("https://evil","x")'),
        ("+1+cmd", "'+1+cmd"),
        ("-2+3", "'-2+3"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\t=1", "'\t=1"),
        ("Puff Palace", "Puff Palace"),
        ("-12.50", "-12.50"),
        (-3, "-3"),
        (Decimal("-1.5"), "-1.5"),
        (None, ""),
    ],
)
def test_cells_never_run_as_formulas(value: object, out: str) -> None:
    assert cell(value) == out


def test_import_reads_back_what_export_wrote() -> None:
    from app.core.csvsafe import uncell

    for text in ["=1+1", "-2+3", "@x", "Puff Palace", "'quoted already"]:
        assert uncell(cell(text)) == text
