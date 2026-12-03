"""The shared format between parsers, extractors and the evidence check."""

from typing import Literal

from pydantic import BaseModel

Kind = Literal["pdf", "xlsx", "csv"]


class Cell(BaseModel):
    text: str
    # Spreadsheet reference such as "C7".
    ref: str | None = None
    column: int = 1
    # A real number cell: its text is canonical and needs no locale guessing.
    numeric: bool = False
    # Present in the file but practically invisible to a reader.
    hidden: bool = False


class Row(BaseModel):
    """A spreadsheet or CSV row, or one line of a PDF page."""

    number: int
    sheet: str | None = None
    page: int | None = None
    cells: list[Cell]

    @property
    def text(self) -> str:
        return " | ".join(cell.text for cell in self.cells)


class Flag(BaseModel):
    kind: Literal["instruction", "hidden_text"]
    row: int
    snippet: str


class ParsedDocument(BaseModel):
    kind: Kind
    rows: list[Row]


class Proposal(BaseModel):
    """What an extractor claims, always with the place it claims to have read it."""

    key: str
    position: int | None = None
    tier_no: int | None = None
    # None: the document talks about this value but does not state it.
    value: str | None
    quote: str
    # Index into ``ParsedDocument.rows``.
    row: int
    # Index into the row's cells; None means the whole row is the evidence.
    cell: int | None = None


class Locator(BaseModel):
    row_index: int
    cell_index: int | None
    sheet: str | None
    ref: str | None
    page: int | None
    row: int
    column: int | None
