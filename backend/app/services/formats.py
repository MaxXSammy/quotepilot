"""German number and date notation for texts and exports."""

from datetime import date
from decimal import Decimal


def _german(text: str) -> str:
    return text.translate(str.maketrans(",.", ".,"))


def amount(value: Decimal | None) -> str:
    """Two decimals, such as 8.347,34."""
    return "–" if value is None else _german(f"{value:,.2f}")


def price(value: Decimal) -> str:
    """At least two decimals, at most four."""
    text = f"{value:,.4f}"
    while text[-1] == "0" and len(text.split(".")[1]) > 2:
        text = text[:-1]
    return _german(text)


def count(value: int) -> str:
    return _german(f"{value:,}")


def day(value: date) -> str:
    return f"{value:%d.%m.%Y}"
