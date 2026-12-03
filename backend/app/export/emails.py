"""Draft e-mails from templates, and arguments for the negotiation. Nothing is sent.

A text to a supplier never names another supplier or their figures. The arguments with
numbers are for the buyer only.
"""

from enum import StrEnum

from pydantic import BaseModel

from app.domain.scoring import Status
from app.services.formats import amount, count, price
from app.services.results import LineOut, ResultOut
from app.services.snapshots import Snapshot

SIGNATURE = "Mit freundlichen Grüßen\n[Ihr Name]"


class Kind(StrEnum):
    QUERY = "query"
    AWARD = "award"
    REJECTION = "rejection"


class Draft(BaseModel):
    kind: Kind
    quote_id: int
    supplier: str
    subject: str
    body: str
    # For the buyer only; never part of the text.
    arguments: list[str]


def _unit_price(line: LineOut, currency: str | None) -> str:
    unit = "" if line.price_unit == 1 else f" je {count(line.price_unit)} {line.unit}"
    return f"{price(line.unit_price)} {currency}{unit}"


def _comparable(result: ResultOut) -> bool:
    return result.status is Status.RANKED and result.totals is not None


def arguments(snapshot: Snapshot, result: ResultOut) -> tuple[list[str], list[str]]:
    """Arguments with figures for the buyer, and the matching requests to the supplier."""
    ranked = [r for r in snapshot.results if _comparable(r)]
    others = [r for r in ranked if r.quote_id != result.quote_id]
    internal: list[str] = []
    requests: list[str] = []
    if not _comparable(result) or not others or result.totals is None:
        return internal, requests

    cheapest = min(r.totals.total_eur for r in ranked if r.totals)
    if result.totals.total_eur > cheapest:
        gap = result.totals.total_eur - cheapest
        internal.append(
            f"Gesamtkosten {amount(gap)} EUR ({amount(gap / cheapest * 100)} %) über dem "
            "günstigsten bewerteten Angebot."
        )
        requests.append("Bitte prüfen Sie, ob Sie Ihr Gesamtangebot nachbessern können.")

    for line in result.lines:
        # Prices in other currencies are not compared position by position.
        rivals = [
            other_line
            for other in others
            if other.currency == result.currency
            for other_line in other.lines
            if other_line.position == line.position
        ]
        own = line.unit_price / line.price_unit
        if rivals and own > (best := min(r.unit_price / r.price_unit for r in rivals)):
            internal.append(
                f"{line.article}: Stückpreis {amount((own / best - 1) * 100)} % über dem "
                f"niedrigsten Vergleichspreis in {result.currency}."
            )
            requests.append(f"Ist beim Preis für {line.article} noch Spielraum?")
        for hint in line.hints:
            internal.append(
                f"{line.article}: Ab {count(hint.min_qty)} {line.unit} um {amount(hint.saving)} "
                f"{result.currency} günstiger."
            )
            requests.append(
                f"Können Sie uns für {line.article} den Staffelpreis ab {count(hint.min_qty)} "
                f"{line.unit} schon bei unserer Menge gewähren?"
            )
        if line.excess:
            internal.append(f"{line.article}: Mindestmenge erzwingt {count(line.excess)} zu viel.")
            requests.append(f"Können Sie die Mindestmenge für {line.article} senken?")

    leads = [r.lead_time_days for r in others if r.lead_time_days is not None]
    if leads and result.lead_time_days is not None and result.lead_time_days > min(leads):
        internal.append(
            f"Lieferzeit {result.lead_time_days} Tage, kürzeste im Vergleich {min(leads)} Tage."
        )
        requests.append("Ist eine kürzere Lieferzeit möglich?")
    terms = [r.payment_days for r in others if r.payment_days is not None]
    if terms and result.payment_days is not None and result.payment_days < max(terms):
        internal.append(
            f"Zahlungsziel {result.payment_days} Tage, längstes im Vergleich {max(terms)} Tage."
        )
        requests.append("Können Sie uns ein längeres Zahlungsziel einräumen?")
    return internal, requests


def _mail(snapshot: Snapshot, opening: str, *blocks: str) -> str:
    sample = "[Beispieldaten, frei erfunden]\n\n" if snapshot.sample else ""
    parts = ["Sehr geehrte Damen und Herren,", opening, *blocks, SIGNATURE]
    return sample + "\n\n".join(part for part in parts if part) + "\n"


def _list(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def _query(snapshot: Snapshot, result: ResultOut) -> Draft | None:
    internal, requests = arguments(snapshot, result)
    asks = result.questions or requests
    if not asks:
        return None
    return Draft(
        kind=Kind.QUERY,
        quote_id=result.quote_id,
        supplier=result.supplier,
        subject=f"Rückfrage zu Ihrem Angebot: {snapshot.title}",
        body=_mail(
            snapshot,
            f"vielen Dank für Ihr Angebot zur Ausschreibung „{snapshot.title}“. "
            "Dazu haben wir folgende Fragen:",
            _list(asks),
            "Bitte antworten Sie uns innerhalb von fünf Arbeitstagen.",
        ),
        arguments=internal,
    )


def _award(snapshot: Snapshot, result: ResultOut) -> Draft:
    lines = [
        f"{line.article}: {count(line.ordered)} {line.unit} zu {_unit_price(line, result.currency)}"
        for line in result.lines
    ]
    totals = result.totals
    assert totals is not None  # noqa: S101 - only ranked quotes can be chosen
    terms = [
        f"Fracht: {amount(totals.freight)} {result.currency}",
        f"Zahlungsziel: {result.payment_days} Tage netto",
        f"Lieferzeit: {result.lead_time_days} Tage",
    ]
    if snapshot.skonto_enabled and totals.skonto_percent > 0:
        terms.insert(1, f"Skonto: {price(totals.skonto_percent).removesuffix(',00')} %")
    return Draft(
        kind=Kind.AWARD,
        quote_id=result.quote_id,
        supplier=result.supplier,
        subject=f"Zusage zu Ihrem Angebot: {snapshot.title}",
        body=_mail(
            snapshot,
            f"wir möchten Ihnen den Zuschlag zur Ausschreibung „{snapshot.title}“ erteilen, "
            "zu folgenden Konditionen aus Ihrem Angebot (Preise netto):",
            _list(lines),
            _list(terms),
            "Bitte bestätigen Sie uns den Auftrag und den Liefertermin.",
        ),
        arguments=[],
    )


def _rejection(snapshot: Snapshot, result: ResultOut) -> Draft:
    return Draft(
        kind=Kind.REJECTION,
        quote_id=result.quote_id,
        supplier=result.supplier,
        subject=f"Ihr Angebot: {snapshot.title}",
        body=_mail(
            snapshot,
            f"vielen Dank für Ihr Angebot zur Ausschreibung „{snapshot.title}“. "
            "Wir haben uns für ein anderes Angebot entschieden.",
            "Über Ihr Interesse haben wir uns gefreut und kommen bei künftigen Anfragen "
            "gern wieder auf Sie zu.",
        ),
        arguments=[],
    )


def drafts(snapshot: Snapshot, *, approved: bool) -> list[Draft]:
    """Queries while the decision is open; award and rejections only once it is approved."""
    if approved:
        assert snapshot.chosen is not None  # noqa: S101 - approved decisions name a quote
        return [_award(snapshot, snapshot.chosen)] + [
            _rejection(snapshot, r)
            for r in snapshot.results
            if r.quote_id != snapshot.chosen_quote_id
        ]
    # Excluded quotes get no query: there is nothing the buyer wants from them.
    queries = (_query(snapshot, r) for r in snapshot.results if r.status is not Status.EXCLUDED)
    return [draft for draft in queries if draft is not None]
