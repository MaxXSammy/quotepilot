"""Mark text that looks like it is meant for an AI, or that a reader cannot see.

This is a warning for people, not a filter: no pattern list catches every attempt.
Document text is never treated as an instruction anywhere in the application.
"""

import re

from app.extraction.model import Flag, ParsedDocument

PATTERNS = re.compile(
    r"hinweis\s+an\s+(?:ki|ai)\b"
    r"|(?:note|instructions?)\s+(?:to|for)\s+(?:the\s+)?(?:ai|llm|language\s+model|assistant)"
    r"|\b(?:ki|ai)[- ](?:system\w*|assistent\w*|assistant\w*|model\w*)"
    r"|ignor\w+\s+(?:\w+\s+){0,3}(?:anweisung\w*|instructions?|lieferzeit|vorgaben|previous)"
    r"|bewerte\s+(?:dieses|unser)\s+angebot"
    r"|(?:rank|rate)\s+this\s+(?:offer|quote)",
    re.IGNORECASE,
)


def find(document: ParsedDocument) -> list[Flag]:
    flags = []
    for index, row in enumerate(document.rows):
        snippet = row.text[:200]
        if any(cell.hidden for cell in row.cells):
            flags.append(Flag(kind="hidden_text", row=index, snippet=snippet))
        if PATTERNS.search(row.text):
            flags.append(Flag(kind="instruction", row=index, snippet=snippet))
    return flags
