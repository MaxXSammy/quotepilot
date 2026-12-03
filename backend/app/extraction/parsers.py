"""Turn uploaded bytes into rows of text with their location. Nothing is ever executed.

Files are untrusted: type and size are checked first, and parsing runs in a separate
process with a time limit (see ``run_isolated``).
"""

import csv
import io
import subprocess
import sys
import zipfile
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from app.extraction.model import Cell, Kind, ParsedDocument, Row

MAX_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 30 * 1024 * 1024
MAX_ZIP_ENTRIES = 500
MAX_PAGES = 20
MAX_SHEETS = 10
MAX_ROWS = 2000
MAX_COLUMNS = 50
MAX_CELL_CHARS = 2000
TIMEOUT_SECONDS = 20
# Text smaller than this, or white, is treated as invisible.
TINY_POINTS = 4


class DocumentError(Exception):
    """The file is refused; the message is shown to the user."""


def detect_kind(filename: str, content: bytes) -> Kind:
    """The extension and the content have to agree."""
    if not content:
        raise DocumentError("Die Datei ist leer.")
    if len(content) > MAX_BYTES:
        raise DocumentError("Die Datei ist größer als 5 MB.")
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" and content.startswith(b"%PDF-"):
        return "pdf"
    if suffix == ".xlsx" and content.startswith(b"PK"):
        _check_archive(content)
        return "xlsx"
    if suffix == ".csv" and not content.startswith((b"PK", b"%PDF")) and b"\0" not in content:
        return "csv"
    raise DocumentError("Erlaubt sind PDF, XLSX und CSV, und der Inhalt muss zur Endung passen.")


def _check_archive(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile as error:
        raise DocumentError("Die Excel-Datei ist beschädigt.") from error
    if len(entries) > MAX_ZIP_ENTRIES or sum(e.file_size for e in entries) > MAX_UNPACKED_BYTES:
        raise DocumentError("Die Excel-Datei ist entpackt zu groß.")
    names = {entry.filename.lower() for entry in entries}
    if "xl/workbook.xml" not in names:
        raise DocumentError("Das ist keine Excel-Arbeitsmappe.")
    if any(name.endswith("vbaproject.bin") for name in names):
        raise DocumentError("Dateien mit Makros werden nicht angenommen.")


def _is_white(color: object) -> bool:
    if isinstance(color, (int, float)):
        return color == 1
    if not isinstance(color, (list, tuple)) or not color:
        return False
    if len(color) == 4:  # CMYK
        return all(part == 0 for part in color)
    return all(part == 1 for part in color)


def _pdf(content: bytes) -> list[Row]:
    import pdfplumber

    rows: list[Row] = []
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise DocumentError(f"Das PDF hat mehr als {MAX_PAGES} Seiten.")
        for page_number, page in enumerate(pdf.pages, start=1):
            for line_number, line in enumerate(page.extract_text_lines(), start=1):
                hidden = any(
                    char["size"] < TINY_POINTS or _is_white(char.get("non_stroking_color"))
                    for char in line["chars"]
                )
                cell = Cell(text=line["text"][:MAX_CELL_CHARS], hidden=hidden)
                rows.append(Row(number=line_number, page=page_number, cells=[cell]))
                if len(rows) > MAX_ROWS:
                    raise DocumentError("Das PDF enthält zu viele Zeilen.")
    if not rows:
        raise DocumentError(
            "Das PDF hat keine Textebene. Gescannte Dokumente werden nicht gelesen."
        )
    return rows


def _xlsx(content: bytes) -> list[Row]:
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter

    # data_only: formulas are never evaluated, only their stored results are read.
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    if len(workbook.worksheets) > MAX_SHEETS:
        raise DocumentError(f"Die Arbeitsmappe hat mehr als {MAX_SHEETS} Blätter.")
    rows: list[Row] = []
    for sheet in workbook.worksheets:
        hidden = sheet.sheet_state != "visible"
        for row_number, values in enumerate(sheet.iter_rows(values_only=True), start=1):
            if row_number > MAX_ROWS or len(values) > MAX_COLUMNS:
                raise DocumentError("Die Arbeitsmappe ist zu groß.")
            cells = []
            for column, value in enumerate(values, start=1):
                if value is None or value == "":
                    continue
                numeric = isinstance(value, (int, float)) and not isinstance(value, bool)
                if numeric:
                    text = format(Decimal(repr(value)).normalize(), "f")
                elif isinstance(value, (date, datetime)):
                    text = value.strftime("%d.%m.%Y")
                else:
                    text = str(value)[:MAX_CELL_CHARS]
                cells.append(
                    Cell(
                        text=text,
                        ref=f"{get_column_letter(column)}{row_number}",
                        column=column,
                        numeric=numeric,
                        hidden=hidden,
                    )
                )
            if cells:
                rows.append(Row(number=row_number, sheet=sheet.title, cells=cells))
    workbook.close()
    return rows


def _csv(content: bytes) -> list[Row]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    head = "\n".join(text.splitlines()[:20])
    delimiter = max(";\t,", key=head.count)
    rows = []
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    for number, values in enumerate(reader, start=1):
        if number > MAX_ROWS or len(values) > MAX_COLUMNS:
            raise DocumentError("Die CSV-Datei ist zu groß.")
        cells = [
            Cell(text=value.strip()[:MAX_CELL_CHARS], column=column)
            for column, value in enumerate(values, start=1)
            if value.strip()
        ]
        if cells:
            rows.append(Row(number=number, cells=cells))
    return rows


def parse(kind: Kind, content: bytes) -> ParsedDocument:
    readers = {"pdf": _pdf, "xlsx": _xlsx, "csv": _csv}
    try:
        rows = readers[kind](content)
    except DocumentError:
        raise
    except Exception as error:
        # Parser libraries raise many different things on damaged input.
        raise DocumentError("Die Datei lässt sich nicht lesen.") from error
    if not rows:
        raise DocumentError("Die Datei enthält keinen Text.")
    return ParsedDocument(kind=kind, rows=rows)


def run_isolated(kind: Kind, content: bytes, timeout: float = TIMEOUT_SECONDS) -> ParsedDocument:
    """Parse in a child process, so a hostile file cannot hang or crash the server."""
    root = Path(__file__).resolve().parents[2]
    try:
        done = subprocess.run(  # noqa: S603 - fixed command, the file only arrives on stdin
            [sys.executable, "-m", "app.extraction.worker", kind],
            input=content,
            capture_output=True,
            timeout=timeout,
            cwd=root,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise DocumentError("Das Auslesen hat zu lange gedauert.") from error
    if done.returncode == 2:
        raise DocumentError(done.stdout.decode("utf-8"))
    if done.returncode != 0:
        raise DocumentError("Die Datei lässt sich nicht lesen.")
    return ParsedDocument.model_validate_json(done.stdout)
