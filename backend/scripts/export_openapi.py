"""Write the OpenAPI schema, from which the frontend types are generated."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

target = Path(__file__).resolve().parents[2] / "frontend" / "openapi.json"
target.parent.mkdir(exist_ok=True)
schema = create_app(Settings(database_url="sqlite:///:memory:")).openapi()
target.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8", newline="\n")
print(f"written: {target.name}")
