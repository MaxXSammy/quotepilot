"""Read numbers written the German, English or Swiss way."""

import re
from decimal import Decimal

from app.extraction.model import Cell, ParsedDocument

NUMBER = re.compile(r"\d{1,3}(?:[.,'’]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")


def parse(token: str, decimal_comma: bool) -> Decimal:
    token = token.replace("'", "").replace("’", "")
    separators = [char for char in token if char in ".,"]
    if not separators:
        return Decimal(token)
    last = separators[-1]
    if len(set(separators)) == 2:
        decimal = last
    else:
        thousands = "." if decimal_comma else ","
        tail = len(token) - token.rindex(last) - 1
        grouped = len(separators) > 1 or (last == thousands and tail == 3 and token[0] != "0")
        decimal = "" if grouped else last
    if not decimal:
        return Decimal(re.sub(r"[.,]", "", token))
    whole, fraction = token.rsplit(decimal, 1)
    return Decimal(f"{re.sub(r'[.,]', '', whole)}.{fraction}")


def find(text: str, decimal_comma: bool) -> list[Decimal]:
    return [parse(match.group(), decimal_comma) for match in NUMBER.finditer(text)]


def in_cell(cell: Cell, decimal_comma: bool) -> list[Decimal]:
    return [Decimal(cell.text)] if cell.numeric else find(cell.text, decimal_comma)


def uses_decimal_comma(document: ParsedDocument) -> bool:
    """German notation unless the text only ever uses a decimal point."""
    text = " ".join(c.text for row in document.rows for c in row.cells if not c.numeric)
    comma = re.search(r"\d,\d{1,2}(?!\d)", text)
    point = re.search(r"(?<![\d.])\d+\.\d{2}(?![\d.])", text)
    return bool(comma) or not point
