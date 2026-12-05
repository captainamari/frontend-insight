from __future__ import annotations

from typing import Any

import orjson
from fastapi.responses import JSONResponse


class FastOrjsonResponse(JSONResponse):
    """High-throughput JSONResponse subclass powered directly by orjson."""

    def render(self, content: Any) -> bytes:
        return orjson.dumps(content)
