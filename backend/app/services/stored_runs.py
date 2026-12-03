"""Results of real Ollama runs on the sample documents, recorded once and shipped as a file.

They let a visitor without a model see what it reads. They are only shown next to the
current values and never change them.
"""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import cache
from pathlib import Path

from pydantic import BaseModel

from app.extraction import evidence
from app.extraction.model import ParsedDocument, Proposal
from app.extraction.offline import Article

FILE = "ollama_runs.json"


class Recorded(BaseModel):
    file: str
    sha256: str
    duration_ms: int
    proposals: list[Proposal]


class Recording(BaseModel):
    model: str
    model_digest: str
    ollama_version: str
    hardware: str
    recorded_on: date
    documents: list[Recorded]


@cache
def load(directory: Path) -> Recording | None:
    path = directory / FILE
    if not path.is_file():
        return None
    return Recording.model_validate_json(path.read_text(encoding="utf-8"))


def same(first: str | None, second: str | None) -> bool:
    if first is None or second is None:
        return first is second
    try:
        return Decimal(first) == Decimal(second)
    except InvalidOperation:
        return first == second


def drafts(
    recorded: Recorded, document: ParsedDocument, articles: Sequence[Article]
) -> list[evidence.Draft]:
    """The recorded proposals go through today's evidence check, like a fresh run."""
    usable = [p for p in recorded.proposals if 0 <= p.row < len(document.rows)]
    return evidence.check(document, usable, articles)
