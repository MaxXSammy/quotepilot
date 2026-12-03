"""People correct or add values. The original is kept and a reason is required."""

from collections.abc import Callable

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.orm.exc import StaleDataError

from app.domain.tco import PRICE_UNITS, FreightTerm
from app.extraction import numbers
from app.repositories import audit
from app.repositories import tenders as repository
from app.repositories.models import FieldValue, Quote, Tender
from app.services import quote_values, tenders, texts


class InvalidCorrection(Exception):
    """The message is shown to the user."""


def _number(text: str) -> str:
    """Accept German input such as "1.234,50"."""
    if not numbers.NUMBER.fullmatch(text):
        raise ValueError("not a number")
    return str(numbers.parse(text, True))


def _amount(text: str) -> str:
    return str(quote_values.money(_number(text)))


def _percent(text: str) -> str:
    return str(quote_values.percent(_number(text)))


def _whole(text: str) -> str:
    return str(quote_values.whole(_number(text)))


def _positive(text: str) -> str:
    return str(quote_values.positive(_number(text)))


def _price_unit(text: str) -> str:
    value = _positive(text)
    if int(value) not in PRICE_UNITS:
        raise ValueError("unknown price unit")
    return value


def _currency(text: str) -> str:
    return quote_values.currency_code(text.upper())


def _freight_term(text: str) -> str:
    return FreightTerm(text).value


def _boolean(text: str) -> str:
    quote_values.boolean(text)
    return text


QUOTE_KEYS: dict[str, Callable[[str], str]] = {
    "currency": _currency,
    "freight_term": _freight_term,
    "freight_amount": _amount,
    "skonto_percent": _percent,
    "skonto_days": _whole,
    "payment_days": _whole,
    "lead_time_days": _whole,
    "iso9001": _boolean,
}
POSITION_KEYS: dict[str, Callable[[str], str]] = {
    "price": _amount,
    "price_unit": _price_unit,
    "moq": _whole,
}
# Tiers can be corrected, but only where the document produced them.
TIER_KEYS: dict[str, Callable[[str], str]] = {"tier_min_qty": _positive, "tier_price": _amount}


def find_quote(db: Session, tender_id: int, quote_id: int) -> tuple[Tender, Quote]:
    tender = tenders.get(db, tender_id)
    quote = next((q for q in tender.quotes if q.id == quote_id), None)
    if quote is None:
        raise tenders.NotFound
    return tender, quote


def _save(db: Session, tender: Tender, user_id: int) -> None:
    flag_modified(tender, "title")
    repository.add_contributor(db, tender.id, user_id)
    try:
        db.commit()
    except StaleDataError as error:
        db.rollback()
        raise tenders.VersionConflict from error


def correct(
    db: Session,
    tender_id: int,
    quote_id: int,
    *,
    user_id: int,
    version: int,
    key: str,
    position: int | None,
    tier_no: int | None,
    value: str | None,
    reason: str,
) -> None:
    tender, quote = find_quote(db, tender_id, quote_id)
    tenders.ensure_open(tender)
    if tender.version != version:
        raise tenders.VersionConflict
    reason = reason.strip()
    if len(reason) < 3:
        raise InvalidCorrection("Bitte gib einen Grund an.")

    keys = QUOTE_KEYS if position is None else POSITION_KEYS
    if tier_no is not None:
        keys = TIER_KEYS
    parse = keys.get(key)
    if parse is None or (tier_no is not None and position is None):
        raise InvalidCorrection("Dieses Feld gibt es hier nicht.")
    position_id = None
    if position is not None:
        position_id = next((p.id for p in tender.positions if p.number == position), None)
        if position_id is None:
            raise InvalidCorrection("Diese Position gibt es nicht.")
    text = (value or "").strip()
    try:
        normalized = parse(text) if text else None
    except ValueError:
        raise InvalidCorrection("Der Wert ist für dieses Feld nicht gültig.") from None

    matches = [
        row
        for row in quote.values
        if (row.position_id, row.tier_no, row.key) == (position_id, tier_no, key)
    ]
    before = None
    if matches:
        before = {"value": matches[0].value, "status": matches[0].status}
    if not matches:
        if tier_no is not None:
            raise InvalidCorrection("Diese Staffel gibt es nicht.")
        if normalized is None:
            raise InvalidCorrection("Bitte gib einen Wert an.")
        quote.values.append(
            FieldValue(
                key=key,
                position_id=position_id,
                value=normalized,
                origin="manual",
                status="manual",
                correction_reason=reason,
                corrected_by_id=user_id,
            )
        )
    else:
        row, *extra = matches
        if row.status not in ("corrected", "manual"):
            row.original_value = row.value
            row.status = "corrected"
        row.value = normalized
        row.review_reason = None
        row.correction_reason = reason
        row.corrected_by_id = user_id
        for duplicate in extra:
            quote.values.remove(duplicate)
    audit.add(
        db,
        user_id=user_id,
        tender_id=tender.id,
        action="value_corrected" if before else "value_added",
        entity="quote",
        entity_id=quote.id,
        subject=f"{quote.supplier.name}, {texts.field_label(key, position, tier_no)}",
        before=before,
        after={
            "value": normalized,
            "status": "corrected" if before else "manual",
            "reason": reason,
        },
    )
    _save(db, tender, user_id)


def rate_quality(
    db: Session,
    tender_id: int,
    quote_id: int,
    *,
    user_id: int,
    version: int,
    rating: int | None,
) -> None:
    tender, quote = find_quote(db, tender_id, quote_id)
    tenders.ensure_open(tender)
    if tender.version != version:
        raise tenders.VersionConflict
    if quote.quality_rating != rating:
        audit.add(
            db,
            user_id=user_id,
            tender_id=tender.id,
            action="quality_rated",
            entity="quote",
            entity_id=quote.id,
            subject=quote.supplier.name,
            before={"quality_rating": quote.quality_rating},
            after={"quality_rating": rating},
        )
    quote.quality_rating = rating
    _save(db, tender, user_id)
