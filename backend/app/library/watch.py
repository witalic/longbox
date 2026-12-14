"""Watch (design/watch.md): feeds over the entries the index keeps a card of,
a page at a time. A feed answers with the entries, the cards of the titles they
belong to, and where the next page starts — "" when there is none."""
from __future__ import annotations

import base64
import binascii
import json

from .index import LibraryIndex

PAGE = 24


class BadCursor(ValueError):
    """A cursor this build did not hand out."""


def _cursor(at: tuple[str, str, str]) -> str:
    return base64.urlsafe_b64encode(json.dumps(at).encode()).decode()


def _after(cursor: str) -> tuple[str, str, str] | None:
    if not cursor:
        return None
    try:
        at = json.loads(base64.urlsafe_b64decode(cursor.encode()))
    except (binascii.Error, UnicodeDecodeError, ValueError) as e:
        raise BadCursor(cursor) from e
    if not (isinstance(at, list) and len(at) == 3 and all(isinstance(x, str) for x in at)):
        raise BadCursor(cursor)
    return at[0], at[1], at[2]


def _feed(rows: list[tuple[str, str, str, str]], titles: list[str], limit: int) -> str:
    more = len(rows) > limit  # the one past the page says there is another
    rows = rows[:limit]
    nxt = _cursor(rows[-1][:3]) if more else ""
    return (f'{{"entries":[{",".join(r[3] for r in rows)}],"titles":[{",".join(titles)}],'
            f'"next":{json.dumps(nxt)}}}')


def history(index: LibraryIndex, cursor: str = "", kind: str = "", limit: int = PAGE) -> str:
    """What was opened, the last first."""
    return _feed(*index.seen_entries(limit + 1, _after(cursor), kind), limit)
