"""The two ways of reading a quote behind one signature. Exactly one of them is used."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Literal

from app.extraction import offline, ollama
from app.extraction.model import ParsedDocument, Proposal
from app.extraction.offline import Article

Mode = Literal["offline", "ollama"]


@dataclass(frozen=True)
class Reading:
    mode: Mode
    model: str | None
    proposals: list[Proposal]


type Reader = Callable[[ParsedDocument, Sequence[Article]], Reading]


def rules(document: ParsedDocument, articles: Sequence[Article]) -> Reading:
    return Reading("offline", None, offline.extract(document, articles))


def _model(
    document: ParsedDocument,
    articles: Sequence[Article],
    *,
    url: str,
    model: str,
    timeout: float,
) -> Reading:
    reply = ollama.ask(document, articles, url=url, model=model, timeout=timeout)
    return Reading("ollama", model, ollama.proposals(document, reply, articles))


def local_model(*, url: str, model: str, timeout: float) -> Reader:
    return partial(_model, url=url, model=model, timeout=timeout)
