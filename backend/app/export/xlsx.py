"""The comparison as an Excel file. Amounts stay numbers; text can never become a formula."""

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.services import texts
from app.services.tenders import Comparison, QuoteResult

FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n")
MONEY = "#,##0.00"
PRICE = "#,##0.00##"

type Value = str | int | Decimal | None


def safe_text(text: str) -> str:
    """Spreadsheet programs may run text starting with these characters as a formula."""
    text = ILLEGAL_CHARACTERS_RE.sub("", text)
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text


def _append(
    sheet: Worksheet, values: Sequence[Value], formats: dict[int, str] | None = None
) -> int:
    row = sheet.max_row + 1 if sheet.max_row > 1 or sheet["A1"].value is not None else 1
    for column, value in enumerate(values, start=1):
        cell = sheet.cell(row=row, column=column)
        if isinstance(value, str):
            cell.value = safe_text(value)
            cell.data_type = "s"
        else:
            cell.value = value
            if formats and column in formats:
                cell.number_format = formats[column]
    return row


def _header(sheet: Worksheet, titles: Sequence[str]) -> None:
    row = _append(sheet, titles)
    for cell in sheet[row]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="top")


def _widths(sheet: Worksheet, widths: Sequence[int]) -> None:
    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width


def _notes(comparison: Comparison, result: QuoteResult) -> str:
    notes = [texts.issue(issue) for issue in result.outcome.issues]
    notes += [texts.exclusion(r, comparison.knockout) for r in result.outcome.exclusions]
    return "; ".join(notes)


def _comparison_sheet(sheet: Worksheet, comparison: Comparison, created: datetime) -> None:
    tender = comparison.tender
    sheet.title = "Vergleich"
    _append(sheet, [tender.title])
    sheet["A1"].font = Font(bold=True, size=14)
    _append(sheet, [f"Erstellt am {created:%d.%m.%Y %H:%M} UTC"])
    if tender.sample_key:
        _append(sheet, ["Beispieldaten: alle Firmen und Zahlen sind frei erfunden."])
    skonto = "mit" if tender.skonto_enabled else "ohne"
    _append(sheet, [f"Rangfolge und Gesamtkosten {skonto} Skonto"])
    _append(sheet, [None])
    _header(
        sheet,
        [
            "Rang",
            "Lieferant",
            "Status",
            "Punktwert",
            "Gesamtkosten EUR",
            "mit Skonto EUR",
            "ohne Skonto EUR",
            "Abstand zum günstigsten bewerteten EUR",
            "Währung",
            "Warenwert",
            "Skonto",
            "Fracht",
            "Kurs je EUR",
            "Lieferzeit Tage",
            "Zahlungsziel Tage",
            "Qualitätsnote",
            "Gründe",
        ],
    )
    formats = {4: "0.00", 5: MONEY, 6: MONEY, 7: MONEY, 8: MONEY, 10: MONEY, 11: MONEY, 12: MONEY}
    formats[13] = "0.0000"
    for result in comparison.results:
        outcome, totals = result.outcome, result.cost.totals
        _append(
            sheet,
            [
                outcome.rank,
                result.quote.supplier.name,
                texts.STATUS[outcome.status],
                outcome.score,
                totals.total_eur if totals else None,
                totals.total_eur_with_skonto if totals else None,
                totals.total_eur_without_skonto if totals else None,
                outcome.above_cheapest_eur,
                result.values.quote.currency,
                totals.goods_value if totals else None,
                totals.skonto_amount if totals else None,
                totals.freight if totals else None,
                totals.rate if totals else None,
                result.values.lead_time_days,
                result.values.payment_days,
                result.quote.quality_rating,
                _notes(comparison, result),
            ],
            formats,
        )
    _widths(sheet, [7, 30, 22, 11, 17, 15, 16, 20, 9, 13, 11, 11, 12, 11, 12, 11, 60])


def _positions_sheet(sheet: Worksheet, comparison: Comparison) -> None:
    articles = {p.number: p.article for p in comparison.tender.positions}
    _header(
        sheet,
        [
            "Lieferant",
            "Position",
            "Artikel",
            "Bedarf",
            "Bestellmenge",
            "Übermenge",
            "Einzelpreis",
            "Preiseinheit",
            "Positionssumme",
            "Währung",
            "Hinweis",
        ],
    )
    for result in comparison.results:
        for line in result.cost.lines:
            hints = [
                f"Ab {hint.min_qty} Stück wäre die Position um {hint.saving} günstiger"
                for hint in line.hints
            ]
            _append(
                sheet,
                [
                    result.quote.supplier.name,
                    line.position,
                    articles[line.position],
                    line.needed,
                    line.ordered,
                    line.excess,
                    line.unit_price,
                    line.price_unit,
                    line.amount,
                    result.values.quote.currency,
                    "; ".join(hints),
                ],
                {7: PRICE, 9: MONEY},
            )
    _widths(sheet, [30, 9, 30, 10, 13, 11, 12, 12, 15, 9, 55])


def _assumptions_sheet(sheet: Worksheet, comparison: Comparison) -> None:
    weights, knockout = comparison.weights, comparison.knockout
    _header(sheet, ["Annahme", "Wert"])
    rows: list[tuple[str, Value]] = [
        ("Gewicht Gesamtkosten (%)", weights.price),
        ("Gewicht Lieferzeit (%)", weights.lead_time),
        ("Gewicht Zahlungsziel (%)", weights.payment),
        ("Gewicht Qualität (%)", weights.quality),
        ("K.-o.: maximale Lieferzeit (Tage)", knockout.max_lead_days or "keine Grenze"),
        ("K.-o.: Mindest-Qualitätsnote", knockout.min_quality or "keine Grenze"),
        ("K.-o.: ISO 9001 verlangt", "ja" if knockout.require_iso9001 else "nein"),
        ("Skonto abgezogen", "ja" if comparison.tender.skonto_enabled else "nein"),
        ("Preise", "netto ohne Umsatzsteuer, ohne Zölle"),
        ("Rundung", "kaufmännisch auf Cent: Positionssumme, Skonto, Endbetrag in EUR"),
    ]
    for rate in comparison.tender.fx_rates:
        rows.append((f"Kurs {rate.currency} je EUR, Stand {rate.rate_date:%d.%m.%Y}", rate.rate))
    for label, value in rows:
        _append(sheet, [label, value])
    _widths(sheet, [48, 62])


def comparison_workbook(comparison: Comparison, created: datetime) -> bytes:
    workbook = Workbook()
    first = workbook.active
    assert first is not None  # noqa: S101 - a new workbook always has one sheet
    _comparison_sheet(first, comparison, created)
    _positions_sheet(workbook.create_sheet("Positionen"), comparison)
    _assumptions_sheet(workbook.create_sheet("Annahmen"), comparison)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
