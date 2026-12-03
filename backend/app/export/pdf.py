"""The decision paper as PDF.

ReportLab reads paragraphs as markup, so every text from users and documents is escaped.
The built-in fonts cover Western European characters only.
"""

from collections.abc import Sequence
from datetime import datetime
from io import BytesIO
from typing import cast
from xml.sax.saxutils import escape

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.domain.scoring import Status
from app.domain.workflow import State
from app.export.xlsx import assumptions
from app.services import texts
from app.services.decisions import Overview
from app.services.formats import amount, count, price

_STYLES = getSampleStyleSheet()
TITLE = cast(ParagraphStyle, _STYLES["Title"])
HEADING = cast(ParagraphStyle, _STYLES["Heading2"])
BODY = ParagraphStyle(
    "body", parent=cast(ParagraphStyle, _STYLES["BodyText"]), fontSize=9.5, leading=13
)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10)
BOLD = ParagraphStyle("bold", parent=SMALL, fontName="Helvetica-Bold")
WIDTH = A4[0] - 36 * mm


def _text(value: str, style: ParagraphStyle = BODY) -> Paragraph:
    value = ILLEGAL_CHARACTERS_RE.sub("", value)
    return Paragraph(escape(value).replace("\n", "<br/>"), style)


def _bullets(items: Sequence[str]) -> list[Flowable]:
    return [_text(f"• {item}") for item in items]


def _table(rows: Sequence[Sequence[str]], widths: Sequence[float]) -> Table:
    """The first row is the header."""
    cells = [
        [_text(value, BOLD if index == 0 else SMALL) for value in row]
        for index, row in enumerate(rows)
    ]
    table = Table(cells, colWidths=[WIDTH * w / sum(widths) for w in widths], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def decision_paper(paper: Overview, created: datetime) -> bytes:
    snapshot, decision = paper.snapshot, paper.decision
    assert decision is not None  # noqa: S101 - the caller checks this
    chosen = snapshot.chosen
    assert chosen is not None  # noqa: S101 - a decision always names a quote
    state = State(decision.status)

    story: list[Flowable] = [_text("Entscheidungsvorlage", TITLE), _text(snapshot.title, HEADING)]
    if state is not State.APPROVED:
        story.append(_text(f"NICHT FREIGEGEBEN: Stand „{texts.STATE[state]}“.", HEADING))
    story.append(
        _text(
            f"Stand: {texts.STATE[state]} · Rechenstand vom "
            f"{snapshot.taken_at:%d.%m.%Y %H:%M} UTC · erstellt am {created:%d.%m.%Y %H:%M} UTC"
        )
    )
    if snapshot.sample:
        story.append(_text("Beispieldaten: alle Firmen und Zahlen sind frei erfunden."))

    story.append(_text("Empfehlung", HEADING))
    if chosen.totals is None:
        story.append(_text(f"{chosen.supplier}: derzeit ohne Gesamtkosten."))
    else:
        skonto = "mit" if snapshot.skonto_enabled else "ohne"
        story.append(
            _text(
                f"{chosen.supplier}, Gesamtkosten {amount(chosen.totals.total_eur)} EUR "
                f"({skonto} Skonto), Rang {chosen.rank or '–'}, {amount(chosen.score)} Punkte."
            )
        )
    for heading, text in (
        ("Begründung", decision.justification),
        ("Risiken", decision.risks or "Keine angegeben."),
        ("Annahmen des Einkaufs", decision.assumptions or "Keine zusätzlichen angegeben."),
    ):
        story += [_text(heading, HEADING), _text(text)]
    story.append(_text("Automatisch festgestellt", HEADING))
    story += _bullets(snapshot.findings or ["Keine Auffälligkeiten."])

    ranked = [r for r in snapshot.results if r.status is Status.RANKED]
    story.append(_text("Rangfolge", HEADING))
    story.append(
        _table(
            [["Rang", "Lieferant", "Punkte", "Gesamtkosten EUR", "Lieferzeit", "Zahlungsziel"]]
            + [
                [
                    str(r.rank),
                    r.supplier,
                    amount(r.score),
                    amount(r.totals.total_eur if r.totals else None),
                    f"{r.lead_time_days} Tage",
                    f"{r.payment_days} Tage",
                ]
                for r in ranked
            ],
            [6, 30, 10, 18, 13, 13],
        )
    )
    unranked = [r for r in snapshot.results if r.status is not Status.RANKED]
    if unranked:
        story.append(_text("Nicht in der Rangfolge", HEADING))
        story.append(
            _table(
                [["Lieferant", "Stand", "Gründe"]]
                + [[r.supplier, texts.STATUS[r.status], "; ".join(r.reasons)] for r in unranked],
                [30, 20, 50],
            )
        )
    story.append(_text(f"Positionen: {chosen.supplier}", HEADING))
    story.append(
        _table(
            [["Artikel", "Bestellmenge", "Einzelpreis", f"Summe {chosen.currency}"]]
            + [
                [
                    line.article,
                    f"{count(line.ordered)} {line.unit}",
                    price(line.unit_price)
                    + ("" if line.price_unit == 1 else f" je {count(line.price_unit)}"),
                    amount(line.amount),
                ]
                for line in chosen.lines
            ],
            [40, 20, 20, 20],
        )
    )
    story.append(_text("Rechenannahmen", HEADING))
    story.append(
        _table(
            [["Annahme", "Wert"]] + [[label, str(value)] for label, value in assumptions(snapshot)],
            [50, 50],
        )
    )
    story.append(_text("Verlauf", HEADING))
    story.append(
        _table(
            [["Zeit (UTC)", "Schritt", "Person", "Kommentar"]]
            + [
                [
                    f"{event.entry.at:%d.%m.%Y %H:%M}",
                    texts.ACTIONS.get(event.entry.action, event.entry.action),
                    event.user,
                    str((event.entry.after or {}).get("comment", "")),
                ]
                for event in paper.history
            ],
            [18, 28, 22, 32],
        )
    )
    story.append(Spacer(1, 6 * mm))

    buffer = BytesIO()
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Entscheidungsvorlage: {snapshot.title}",
        author="QuotePilot",
    ).build(story)
    return buffer.getvalue()
