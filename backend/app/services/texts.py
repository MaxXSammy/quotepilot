"""German wording for results of the calculation, shared by the API and the export."""

import re
from collections.abc import Iterable, Mapping

from app.domain.scoring import Exclusion, Knockout, Status
from app.domain.tco import Issue, IssueCode
from app.domain.workflow import State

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
    "wrong_article": "Die Fundstelle gehört nicht zu diesem Artikel",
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


STATE = {
    State.DRAFT: "Entwurf",
    State.SUBMITTED: "zur Freigabe",
    State.APPROVED: "freigegeben",
    State.REJECTED: "zurückgewiesen",
}

ACTIONS = {
    "tender_created": "Ausschreibung angelegt",
    "settings_changed": "Bewertung geändert",
    "quote_added": "Angebot hinzugefügt",
    "value_corrected": "Wert korrigiert",
    "value_added": "Wert ergänzt",
    "quality_rated": "Qualitätsnote vergeben",
    "decision_created": "Entscheidung angelegt",
    "decision_edited": "Entscheidung bearbeitet",
    "decision_submit": "Zur Freigabe eingereicht",
    "decision_withdraw": "Zurückgezogen",
    "decision_approve": "Freigegeben",
    "decision_reject": "Zurückgewiesen",
    "decision_revise": "Zur Überarbeitung geöffnet",
}

LOG_FIELDS = {
    "title": "Titel",
    "positions": "Positionen",
    "fx_rates": "Wechselkurse",
    "value": "Wert",
    "status": "Status",
    "reason": "Grund",
    "quality_rating": "Qualitätsnote",
    "filename": "Datei",
    "sha256": "Prüfsumme (SHA-256)",
    "skonto_enabled": "Skonto abziehen",
    "weight_price": "Gewicht Gesamtkosten",
    "weight_lead_time": "Gewicht Lieferzeit",
    "weight_payment": "Gewicht Zahlungsziel",
    "weight_quality": "Gewicht Qualität",
    "ko_max_lead_days": "K.-o. maximale Lieferzeit",
    "ko_min_quality": "K.-o. Mindest-Qualitätsnote",
    "ko_require_iso9001": "K.-o. ISO 9001",
    "supplier": "Lieferant",
    "total_eur": "Gesamtkosten EUR",
    "score": "Punktwert",
    "justification": "Begründung",
    "risks": "Risiken",
    "assumptions": "Annahmen",
    "comment": "Kommentar",
    "ranking": "Rangfolge",
}

_NUMBERS = {"value", "total_eur", "score"}

_VALUE_STATUS = {
    "verified": "belegt",
    "needs_review": "Prüfung nötig",
    "corrected": "korrigiert",
    "manual": "von Hand",
}


def log_value(key: str, value: object) -> str:
    if value is None or value == "":
        return "–"
    if isinstance(value, bool):
        return "ja" if value else "nein"
    if isinstance(value, list):
        return "; ".join(str(item) for item in value)
    text = str(value)
    # Stored numbers use a point; people here read a comma.
    if re.fullmatch(r"-?[0-9]+[.][0-9]+", text) and key in _NUMBERS:
        return text.replace(".", ",")
    if key == "status":
        return {**_VALUE_STATUS, **{s.value: label for s, label in STATE.items()}}.get(text, text)
    return text


def supplier_questions(issues: Iterable[Issue], articles: Mapping[int, str]) -> list[str]:
    """Open points a supplier can answer. Internal matters, such as ratings, stay out."""
    questions = []
    for found in issues:
        where = "" if found.position is None else f" für {articles[found.position]}"
        field = FIELDS.get(found.field or "", "")
        match found.code:
            case IssueCode.MISSING_PRICE:
                text = f"Bitte nennen Sie uns den Preis{where}."
            case IssueCode.UNCLEAR_PRICE_UNIT:
                text = f"Auf welche Menge bezieht sich Ihr Preis{where}?"
            case IssueCode.BELOW_SMALLEST_TIER:
                text = f"Welcher Preis gilt{where} unterhalb Ihrer kleinsten Staffel?"
            case IssueCode.MISSING_FREIGHT | IssueCode.FREIGHT_CONFLICT:
                text = "Bitte nennen Sie uns die Frachtkosten oder bestätigen Sie „frei Haus“."
            case IssueCode.MISSING_CURRENCY:
                text = "In welcher Währung gelten Ihre Preise?"
            case (
                IssueCode.UNVERIFIED_VALUE | IssueCode.CONFLICTING_VALUES | IssueCode.INVALID_VALUE
            ):
                if found.field == "quality_rating":
                    continue
                text = f"Bitte bestätigen Sie uns eindeutig: {field or 'Angabe'}{where}."
            case IssueCode.MISSING_LEAD_TIME:
                text = "Welche Lieferzeit sagen Sie zu?"
            case IssueCode.MISSING_PAYMENT_TERM:
                text = "Welches Zahlungsziel bieten Sie an?"
            case IssueCode.MISSING_ISO9001:
                text = "Sind Sie nach ISO 9001 zertifiziert?"
            case _:
                continue
        questions.append(text)
    return list(dict.fromkeys(questions))
