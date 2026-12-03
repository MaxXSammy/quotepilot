"""The counting behind the published numbers. Uses invented entries, never the held-out set."""

import json
import sys
from pathlib import Path

import pytest

from app.extraction.evidence import Draft
from app.extraction.model import Locator

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "eval"))

import run_eval  # noqa: E402
import scoring  # noqa: E402

PLACE = Locator(row_index=0, cell_index=None, sheet=None, ref=None, page=1, row=1, column=None)

ENTRY = {
    "terms": {"currency": "EUR", "payment_days": "30"},
    "offers": {"1": {"price_unit": "1", "price": "4.10"}},
    "must_review": ["freight_amount", "price:2"],
}


def draft(key: str, value: str | None, status: str, position: int | None = None) -> Draft:
    return Draft(
        key=key,
        position=position,
        tier_no=None,
        value=value,
        status=status,
        review_reason=None if status == "verified" else "missing",
        raw_text="",
        locator=PLACE,
        candidates=[],
    )


def outcomes(drafts: list[Draft]) -> dict[tuple[str, int | None], str]:
    return {(d.field[0], d.field[1]): d.outcome for d in scoring.score(ENTRY, drafts)}


@pytest.mark.parametrize("number", [1, "1"])
def test_position_numbers_are_integers_however_the_gold_file_writes_them(
    number: int | str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gold = {"tender": {"positions": [{"number": number, "article": "Karton"}]}, "documents": []}
    gold["documents"] = [{"file": "documents/a.csv"}]
    (tmp_path / "gold.json").write_text(json.dumps(gold), encoding="utf-8")
    monkeypatch.setattr(run_eval, "HOLDOUT", tmp_path)

    [(_, [article], _)] = run_eval.holdout_set()

    assert article.number == 1


def test_each_field_gets_exactly_one_outcome() -> None:
    found = outcomes(
        [
            draft("currency", "EUR", "verified"),
            draft("payment_days", "60", "verified"),
            draft("price", "4.1", "needs_review", 1),
            draft("freight_amount", None, "needs_review"),
            draft("moq", "500", "verified", 1),
        ]
    )

    assert found == {
        ("currency", None): "correct_verified",
        ("payment_days", None): "wrong_verified",
        ("price", 1): "correct_flagged",
        ("price_unit", 1): "missed",
        ("freight_amount", None): "trap_flagged",
        ("price", 2): "trap_silent",
        ("moq", 1): "extra_verified",
    }


@pytest.mark.parametrize("key", ["price", "tier_price"])
def test_accepting_what_cannot_be_known_counts_as_wrong(key: str) -> None:
    details = scoring.score(ENTRY, [draft(key, "1.00", "verified", 2)])

    counts = scoring.count(details)

    assert counts["trap_verified"] == 1
    assert scoring.summary(counts)["accepted_but_wrong"] == 1
    assert scoring.summary(counts)["fields"] == 4
