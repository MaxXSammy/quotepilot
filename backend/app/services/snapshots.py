"""The state of a comparison at one moment, with what a reader of a decision must know.

A submitted decision stores such a snapshot. Approval and exports refer to exactly it,
even if rules, rates or wording change later.
"""

from datetime import datetime
from decimal import Decimal

from app.domain.scoring import Status
from app.repositories.models import Quote, Tender
from app.services import tenders
from app.services.formats import amount
from app.services.results import (
    ComparisonOut,
    FxRateOut,
    Knockout,
    PositionOut,
    ResultOut,
)


class Snapshot(ComparisonOut):
    taken_at: datetime
    knockout: Knockout
    positions: list[PositionOut]
    fx_rates: list[FxRateOut]
    chosen_quote_id: int | None
    # Facts the calculation brings up on its own, next to what the buyer writes.
    findings: list[str]

    def result(self, quote_id: int) -> ResultOut | None:
        return next((r for r in self.results if r.quote_id == quote_id), None)

    @property
    def chosen(self) -> ResultOut | None:
        return None if self.chosen_quote_id is None else self.result(self.chosen_quote_id)


def _total(result: ResultOut) -> Decimal:
    assert result.totals is not None  # noqa: S101 - callers pass ranked quotes
    return result.totals.total_eur


def _choice_findings(results: list[ResultOut], chosen: ResultOut) -> list[str]:
    if chosen.status is not Status.RANKED:
        return [f"Das gewählte Angebot von {chosen.supplier} ist derzeit nicht bewertet."]
    ranked = [r for r in results if r.status is Status.RANKED]
    best, cheapest = ranked[0], min(ranked, key=_total)
    found = []
    if best.quote_id != chosen.quote_id:
        found.append(
            f"Gewählt ist Rang {chosen.rank}. Rang 1 ist {best.supplier} "
            f"mit {amount(best.score)} Punkten, gewählt wurden {amount(chosen.score)} Punkte."
        )
    if _total(chosen) > _total(cheapest):
        found.append(
            f"Die Gesamtkosten liegen {amount(_total(chosen) - _total(cheapest))} EUR über "
            f"dem günstigsten bewerteten Angebot ({cheapest.supplier})."
        )
    for result in results:
        if (
            result.status is Status.EXCLUDED
            and result.totals is not None
            and _total(result) < _total(chosen)
        ):
            found.append(
                f"{result.supplier} wäre günstiger ({amount(_total(result))} EUR), ist aber "
                f"ausgeschlossen: {'; '.join(result.reasons)}."
            )
    for line in chosen.lines:
        if line.excess:
            found.append(
                f"{line.article}: Wegen der Mindestmenge werden {line.ordered} statt "
                f"{line.needed} {line.unit} bestellt. Die Übermenge ist in den Kosten enthalten."
            )
    return found


def _quote_findings(quotes: list[Quote], chosen_quote_id: int | None) -> list[str]:
    found = []
    for quote in quotes:
        if any(document.flags for document in quote.documents):
            found.append(
                f"Das Dokument von {quote.supplier.name} enthält verdächtigen Inhalt "
                "(Text für eine KI oder unsichtbarer Text)."
            )
        if quote.id != chosen_quote_id:
            continue
        changed = sum(row.status in ("corrected", "manual") for row in quote.values)
        if changed:
            found.append(
                f"Beim gewählten Angebot wurden Werte von Hand korrigiert oder ergänzt: {changed}. "
                "Einzelheiten stehen im Protokoll."
            )
    return found


def take(tender: Tender, chosen_quote_id: int | None, now: datetime) -> Snapshot:
    live = ComparisonOut.build(tenders.compare(tender))
    findings = [
        f"{result.supplier} ist nicht bewertet, Prüfung offen: {'; '.join(result.reasons)}."
        for result in live.results
        if result.status is Status.NEEDS_REVIEW
    ]
    chosen = next((r for r in live.results if r.quote_id == chosen_quote_id), None)
    if chosen is not None:
        findings = _choice_findings(live.results, chosen) + findings
    findings += _quote_findings(list(tender.quotes), chosen_quote_id)
    return Snapshot(
        **dict(live),
        taken_at=now,
        knockout=Knockout(
            max_lead_days=tender.ko_max_lead_days,
            min_quality=tender.ko_min_quality,
            require_iso9001=tender.ko_require_iso9001,
        ),
        positions=[
            PositionOut(number=p.number, article=p.article, quantity=p.quantity, unit=p.unit)
            for p in tender.positions
        ],
        fx_rates=[
            FxRateOut(currency=r.currency, rate=r.rate, rate_date=r.rate_date)
            for r in tender.fx_rates
        ],
        chosen_quote_id=chosen_quote_id,
        findings=findings,
    )
