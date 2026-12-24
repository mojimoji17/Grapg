"""Safe graph snapshot loading."""

import json
from pathlib import Path
from typing import Any


def load_graph(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("graph root must be a JSON object")
    return value
