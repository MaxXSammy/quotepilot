"""Child process of ``parsers.run_isolated``: file bytes on stdin, parsed rows on stdout."""

import sys

from app.extraction import parsers


def main() -> int:
    kind = sys.argv[1]
    try:
        if kind not in ("pdf", "xlsx", "csv"):
            raise parsers.DocumentError("Unbekannter Dateityp.")
        document = parsers.parse(kind, sys.stdin.buffer.read())  # type: ignore[arg-type]
    except parsers.DocumentError as error:
        sys.stdout.buffer.write(str(error).encode("utf-8"))
        return 2
    sys.stdout.buffer.write(document.model_dump_json().encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
