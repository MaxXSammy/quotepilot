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

from app.domain.tco import ZERO
from app.domain.workflow import State
from app.services import texts
from app.services.decisions import Overview
from app.services.formats import day
from app.services.snapshots import Snapshot

MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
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


def _comparison_sheet(sheet: Worksheet, snapshot: Snapshot, created: datetime) -> None:
    sheet.title = "Vergleich"
    _append(sheet, [snapshot.title])
    sheet["A1"].font = Font(bold=True, size=14)
    _append(sheet, [f"Erstellt am {created:%d.%m.%Y %H:%M} UTC"])
    _append(sheet, [f"Rechenstand vom {snapshot.taken_at:%d.%m.%Y %H:%M} UTC"])
    if snapshot.sample:
        _append(sheet, ["Beispieldaten: alle Firmen und Zahlen sind frei erfunden."])
    skonto = "mit" if snapshot.skonto_enabled else "ohne"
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
    for result in snapshot.results:
        totals = result.totals
        # With skonto switched off nothing was deducted.
        skonto_amount = None
        if totals:
            skonto_amount = totals.skonto_amount if snapshot.skonto_enabled else ZERO
        _append(
            sheet,
            [
                result.rank,
                result.supplier,
                texts.STATUS[result.status],
                result.score,
                totals.total_eur if totals else None,
                totals.total_eur_with_skonto if totals else None,
                totals.total_eur_without_skonto if totals else None,
                result.above_cheapest_eur,
                result.currency,
                totals.goods_value if totals else None,
                skonto_amount,
                totals.freight if totals else None,
                totals.rate if totals else None,
                result.lead_time_days,
                result.payment_days,
                result.quality_rating,
                "; ".join(result.reasons),
            ],
            formats,
        )
    _widths(sheet, [7, 30, 22, 11, 17, 15, 16, 20, 9, 13, 11, 11, 12, 11, 12, 11, 60])


def _positions_sheet(sheet: Worksheet, snapshot: Snapshot) -> None:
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
    for result in snapshot.results:
        for line in result.lines:
            hints = [
                f"Ab {hint.min_qty} Stück wäre die Position um {hint.saving} günstiger"
                for hint in line.hints
            ]
            _append(
                sheet,
                [
                    result.supplier,
                    line.position,
                    line.article,
                    line.needed,
                    line.ordered,
                    line.excess,
                    line.unit_price,
                    line.price_unit,
                    line.amount,
                    result.currency,
                    "; ".join(hints),
                ],
                {7: PRICE, 9: MONEY},
            )
    _widths(sheet, [30, 9, 30, 10, 13, 11, 12, 12, 15, 9, 55])


def assumptions(snapshot: Snapshot) -> list[tuple[str, str | int | Decimal]]:
    weights, knockout = snapshot.weights, snapshot.knockout
    rows: list[tuple[str, str | int | Decimal]] = [
        ("Gewicht Gesamtkosten (%)", weights.price),
        ("Gewicht Lieferzeit (%)", weights.lead_time),
        ("Gewicht Zahlungsziel (%)", weights.payment),
        ("Gewicht Qualität (%)", weights.quality),
        ("K.-o.: maximale Lieferzeit (Tage)", knockout.max_lead_days or "keine Grenze"),
        ("K.-o.: Mindest-Qualitätsnote", knockout.min_quality or "keine Grenze"),
        ("K.-o.: ISO 9001 verlangt", "ja" if knockout.require_iso9001 else "nein"),
        ("Skonto abgezogen", "ja" if snapshot.skonto_enabled else "nein"),
        ("Preise", "netto ohne Umsatzsteuer, ohne Zölle"),
        ("Rundung", "kaufmännisch auf Cent: Positionssumme, Skonto, Endbetrag in EUR"),
    ]
    rows += [
        (f"Kurs {rate.currency} je EUR, Stand {day(rate.rate_date)}", rate.rate)
        for rate in snapshot.fx_rates
    ]
    return rows


def _assumptions_sheet(sheet: Worksheet, snapshot: Snapshot) -> None:
    _header(sheet, ["Annahme", "Wert"])
    for label, value in assumptions(snapshot):
        _append(sheet, [label, value])
    _widths(sheet, [48, 62])


def _decision_sheet(sheet: Worksheet, paper: Overview, created: datetime) -> None:
    snapshot, decision = paper.snapshot, paper.decision
    assert decision is not None  # noqa: S101 - the caller checks this
    chosen = snapshot.chosen
    assert chosen is not None  # noqa: S101 - a decision always names a quote
    sheet.title = "Entscheidung"
    _append(sheet, [f"Entscheidungsvorlage: {snapshot.title}"])
    sheet["A1"].font = Font(bold=True, size=14)
    rows: list[tuple[str, Value]] = [
        ("Stand", texts.STATE[State(decision.status)]),
        ("Erstellt am (UTC)", f"{created:%d.%m.%Y %H:%M}"),
        ("Gewählter Lieferant", chosen.supplier),
        ("Gesamtkosten EUR", chosen.totals.total_eur if chosen.totals else None),
        ("Punktwert", chosen.score),
        ("Rang", chosen.rank),
        ("Begründung", decision.justification),
        ("Risiken", decision.risks or "keine angegeben"),
        ("Annahmen", decision.assumptions or "keine zusätzlichen angegeben"),
    ]
    rows += [("Automatisch festgestellt", finding) for finding in snapshot.findings]
    for label, value in rows:
        row = _append(sheet, [label, value], {2: MONEY if label != "Rang" else "0"})
        sheet.cell(row, 1).font = Font(bold=True)
        sheet.cell(row, 2).alignment = Alignment(wrap_text=True, vertical="top", horizontal="left")
    _append(sheet, [None])
    _header(sheet, ["Zeit (UTC)", "Schritt", "Person", "Kommentar"])
    for event in paper.history:
        _append(
            sheet,
            [
                f"{event.entry.at:%d.%m.%Y %H:%M}",
                texts.ACTIONS.get(event.entry.action, event.entry.action),
                event.user,
                (event.entry.after or {}).get("comment", ""),
            ],
        )
    _widths(sheet, [28, 90, 24, 50])


def _bytes(workbook: Workbook) -> bytes:
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def comparison_workbook(snapshot: Snapshot, created: datetime) -> bytes:
    workbook = Workbook()
    first = workbook.active
    assert first is not None  # noqa: S101 - a new workbook always has one sheet
    _comparison_sheet(first, snapshot, created)
    _positions_sheet(workbook.create_sheet("Positionen"), snapshot)
    _assumptions_sheet(workbook.create_sheet("Annahmen"), snapshot)
    return _bytes(workbook)


def decision_workbook(paper: Overview, created: datetime) -> bytes:
    workbook = Workbook()
    first = workbook.active
    assert first is not None  # noqa: S101 - a new workbook always has one sheet
    _decision_sheet(first, paper, created)
    _comparison_sheet(workbook.create_sheet(), paper.snapshot, created)
    _positions_sheet(workbook.create_sheet("Positionen"), paper.snapshot)
    _assumptions_sheet(workbook.create_sheet("Annahmen"), paper.snapshot)
    return _bytes(workbook)
