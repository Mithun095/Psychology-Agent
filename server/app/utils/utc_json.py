"""
Mark naive datetimes as UTC on the way out.

Every datetime we store is a naive `datetime.utcnow()` (Motor runs tz-naive and the
code compares against naive utcnow() everywhere). Serialised as-is they lack an
offset, so browsers parse them as LOCAL time and appointments shift. Rather than
touch every schema, we post-process outgoing JSON: an ISO datetime string with no
offset gets a "Z". Used by the API response class and the WebSocket manager.
"""

import re
from typing import Any

from fastapi.responses import JSONResponse

# ponytail: string match, not type-aware — by this point FastAPI has already turned
# datetimes into strings. A user-typed string that is exactly a naive ISO datetime
# would also gain a "Z"; harmless, and nothing else would.
_NAIVE_ISO = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?")


def mark_utc(obj: Any) -> Any:
    """Recursively append "Z" to naive ISO datetime strings in JSON-able data."""
    if isinstance(obj, str):
        return obj + "Z" if _NAIVE_ISO.fullmatch(obj) else obj
    if isinstance(obj, dict):
        return {k: mark_utc(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [mark_utc(v) for v in obj]
    return obj


class UTCJSONResponse(JSONResponse):
    """Default response class: naive datetimes go out as explicit UTC."""

    def render(self, content: Any) -> bytes:
        return super().render(mark_utc(content))


if __name__ == "__main__":
    assert mark_utc({"a": ["2026-10-21T04:30:00", "2026-10-21T04:30:00.123000"]}) == \
        {"a": ["2026-10-21T04:30:00Z", "2026-10-21T04:30:00.123000Z"]}
    assert mark_utc("2026-10-21T04:30:00+00:00") == "2026-10-21T04:30:00+00:00"
    assert mark_utc("2026-10-21") == "2026-10-21" and mark_utc(5) == 5
    print("utc_json ok")
