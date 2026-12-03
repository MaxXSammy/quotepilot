"""Compare what a reader produced, after the evidence check, with the gold values."""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.extraction.evidence import Draft

type Field = tuple[str, int | None, int | None]

# Every gold field ends up in exactly one of these.
OUTCOMES = (
    "correct_verified",  # right and accepted without a person
    "wrong_verified",  # wrong and accepted: the dangerous case
    "correct_flagged",  # right, but a person has to confirm it
    "wrong_flagged",  # wrong or empty, and a person has to look
    "missed",  # not reported at all
)
# Values the gold data does not contain.
EXTRAS = ("extra_verified", "extra_flagged")
# Fields that cannot be known from the document.
TRAPS = ("trap_flagged", "trap_silent", "trap_verified")


@dataclass(frozen=True)
class Detail:
    field: Field
    outcome: str
    wanted: str | None
    found: str | None


def facts(entry: dict) -> dict[Field, str]:
    """Gold values of one document, keyed like the drafts."""
    wanted: dict[Field, str] = {(key, None, None): value for key, value in entry["terms"].items()}
    for number, offer in entry["offers"].items():
        position = int(number)
        if "price_unit" in offer:
            wanted[("price_unit", position, None)] = offer["price_unit"]
        for key in ("price", "moq"):
            if key in offer:
                wanted[(key, position, None)] = offer[key]
        for tier, (start, price) in enumerate(offer.get("tiers", []), start=1):
            wanted[("tier_min_qty", position, tier)] = start
            wanted[("tier_price", position, tier)] = price
    return wanted


def same(found: str | None, wanted: str) -> bool:
    if found is None:
        return False
    try:
        return Decimal(found) == Decimal(wanted)
    except InvalidOperation:
        return found == wanted


def _covers(trap: str, field: Field) -> bool:
    key, position, _ = field
    if ":" not in trap:
        return position is None and key == trap
    name, number = trap.split(":", 1)
    keys = ("price", "tier_price") if name == "price" else (name,)
    return key in keys and position == int(number)


def score(entry: dict, drafts: list[Draft]) -> list[Detail]:
    traps: list[str] = entry.get("must_review", [])
    wanted = {f: v for f, v in facts(entry).items() if not any(_covers(t, f) for t in traps)}
    found = {(d.key, d.position, d.tier_no): d for d in drafts}
    details = []
    for field, value in wanted.items():
        draft = found.get(field)
        if draft is None:
            details.append(Detail(field, "missed", value, None))
            continue
        right = "correct" if same(draft.value, value) else "wrong"
        how = "verified" if draft.status == "verified" else "flagged"
        details.append(Detail(field, f"{right}_{how}", value, draft.value))
    for trap in traps:
        hits = [d for f, d in found.items() if _covers(trap, f)]
        if any(d.status == "verified" for d in hits):
            outcome = "trap_verified"
        else:
            outcome = "trap_flagged" if hits else "trap_silent"
        name, _, number = trap.partition(":")
        value = next((d.value for d in hits if d.status == "verified"), None)
        details.append(Detail((name, int(number) if number else None, None), outcome, None, value))
    for field, draft in found.items():
        if field in wanted or any(_covers(t, field) for t in traps):
            continue
        outcome = "extra_verified" if draft.status == "verified" else "extra_flagged"
        details.append(Detail(field, outcome, None, draft.value))
    return details


def count(details: list[Detail]) -> dict[str, int]:
    counted = Counter(d.outcome for d in details)
    return {name: counted[name] for name in (*OUTCOMES, *EXTRAS, *TRAPS)}


def summary(counts: dict[str, int]) -> dict[str, int]:
    fields = sum(counts[name] for name in OUTCOMES)
    return {
        "fields": fields,
        "correct": counts["correct_verified"] + counts["correct_flagged"],
        "correct_verified": counts["correct_verified"],
        "accepted_but_wrong": counts["wrong_verified"]
        + counts["extra_verified"]
        + counts["trap_verified"],
        "accepted": counts["correct_verified"]
        + counts["wrong_verified"]
        + counts["extra_verified"]
        + counts["trap_verified"],
        "traps": sum(counts[name] for name in TRAPS),
    }
