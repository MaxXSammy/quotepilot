"""German wording for results of the calculation, shared by the API and the export."""

from app.domain.scoring import Exclusion, Knockout, Status
from app.domain.tco import Issue, IssueCode

STATUS = {
    Status.RANKED: "bewertet",
    Status.NEEDS_REVIEW: "Prüfung nötig",
    Status.EXCLUDED: "ausgeschlossen (K.-o.)",
}

FIELDS = {
    "currency": "Währung",
    "freight_term": "Frachtbedingung",
    "freight_amount": "Fracht",
    "skonto_percent": "Skonto",
    "skonto_days": "Skontofrist",
    "payment_days": "Zahlungsziel",
    "lead_time_days": "Lieferzeit",
    "iso9001": "ISO 9001",
    "quality_rating": "Qualitätsnote",
    "price": "Preis",
    "price_unit": "Preiseinheit",
    "moq": "Mindestmenge",
    "tier_min_qty": "Staffelmenge",
    "tier_price": "Staffelpreis",
}

_ISSUES = {
    IssueCode.MISSING_PRICE: "Preis fehlt",
    IssueCode.UNCLEAR_PRICE_UNIT: "Preiseinheit unklar",
    IssueCode.BELOW_SMALLEST_TIER: "Bestellmenge liegt unter der kleinsten Staffel",
    IssueCode.MISSING_FREIGHT: "Fracht fehlt und ist nicht als „frei Haus“ angegeben",
    IssueCode.FREIGHT_CONFLICT: "„frei Haus“ und trotzdem ein Frachtbetrag",
    IssueCode.MISSING_CURRENCY: "Währung fehlt",
    IssueCode.MISSING_RATE: "Für die Währung ist kein Wechselkurs festgelegt",
    IssueCode.UNVERIFIED_VALUE: "{field}: Wert noch nicht geprüft",
    IssueCode.CONFLICTING_VALUES: "{field}: widersprüchliche Werte",
    IssueCode.INVALID_VALUE: "{field}: Wert nicht lesbar",
    IssueCode.MISSING_LEAD_TIME: "Lieferzeit fehlt",
    IssueCode.MISSING_PAYMENT_TERM: "Zahlungsziel fehlt",
    IssueCode.MISSING_QUALITY: "Qualitätsnote fehlt",
    IssueCode.MISSING_ISO9001: "Angabe zu ISO 9001 fehlt",
}


def issue(found: Issue) -> str:
    text = _ISSUES[found.code].format(field=FIELDS.get(found.field or "", "Angabe"))
    return text if found.position is None else f"Position {found.position}: {text}"


def exclusion(reason: Exclusion, knockout: Knockout) -> str:
    if reason is Exclusion.LEAD_TIME:
        return f"Lieferzeit länger als {knockout.max_lead_days} Tage"
    if reason is Exclusion.QUALITY:
        return f"Qualitätsnote unter {knockout.min_quality}"
    return "Kein ISO-9001-Nachweis"


_REVIEW = {
    "missing": "Im Dokument nicht beziffert",
    "conflict": "Widersprüchliche Angaben",
    "not_found_in_source": "Nicht an der Fundstelle belegt",
    "hidden_text": "Stammt aus unsichtbarem Text",
}


def field_label(key: str, position: int | None = None, tier_no: int | None = None) -> str:
    label = FIELDS.get(key, key)
    if tier_no is not None:
        label = f"{label} (Stufe {tier_no})"
    return label if position is None else f"Position {position}: {label}"


def review_note(reason: str | None, candidates: list[str]) -> str | None:
    if reason is None:
        return None
    note = _REVIEW.get(reason, "Bitte prüfen")
    return f"{note}: {' oder '.join(candidates)}" if candidates else note
