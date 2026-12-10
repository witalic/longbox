"""What the app has done in this vault: the downloads that ended, and the jobs
that ran over the library — what Activity lists (design/activity.md).

Kept in the vault (`.longbox/history.json`) until the owner clears it, newest
first, so it outlives a restart and moves with the library. It tells of the
files and never holds one: a row taken off leaves what it tells of where it is.
The imports' own reports are the app's state (routers/imports.py)."""
from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Literal, TypeVar

from pydantic import BaseModel

from .app_docs import Records
from .vault import APP_DIR, UnreadableDocument, Vault

log = logging.getLogger("longbox.library")

DOC = f"{APP_DIR}/history.json"
SCHEMA = 1
KEEP_DOWNLOADS = 2000
KEEP_JOBS = 500
# what "older" means to a clearing that keeps the recent
OLD = timedelta(days=30)

Outcome = Literal["done", "failed", "stopped"]
# what a clearing takes: everything, what is older than a month, or only what
# never came to anything
What = Literal["all", "old", "failed"]


class Download(BaseModel):
    id: str
    at: str                 # when it ended
    state: Outcome
    titleId: str = ""       # '' — nobody armed it: it went to the downloads folder
    title: str = ""         # the title's name then, for one that is gone since
    num: str = ""
    lang: str = ""
    file: str = ""
    pageUrl: str = ""       # the page it came from
    site: str = ""
    size: int = 0           # of a stopped one, what had come
    seconds: float = 0      # while it was moving: a pause is not counted
    pages: int = 0          # captured off a reader page one by one; 0 — a file
    why: str = ""           # what went wrong


class Job(BaseModel):
    id: str
    at: str
    state: Outcome
    key: str                # which kind it is (passes.py; 'copy', 'media')
    op: str
    outcome: str = ""
    seconds: float = 0


_Row = TypeVar("_Row", Download, Job)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def is_old(at: str) -> bool:
    try:
        when = datetime.fromisoformat(at)
    except ValueError:
        return True
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - when > OLD


class History:
    def __init__(self, vault: Vault) -> None:
        self._records = Records(vault, DOC, SCHEMA)

    def downloads(self) -> list[Download]:
        return self._read("downloads", Download)

    def jobs(self) -> list[Job]:
        return self._read("jobs", Job)

    def add_download(self, row: Download) -> None:
        """A download ends once: stopped as it was being stored, its last word counts."""
        self._add("downloads", row, KEEP_DOWNLOADS)

    def add_job(self, key: str, op: str, outcome: str, seconds: float, state: Outcome = "done") -> None:
        self._add("jobs", Job(id=uuid.uuid4().hex[:12], at=now(), state=state, key=key, op=op,
                              outcome=outcome, seconds=round(seconds, 1)), KEEP_JOBS)

    def forget_download(self, row_id: str) -> None:
        self._keep("downloads", lambda r: r.get("id") != row_id)

    def clear(self, key: Literal["downloads", "jobs"], what: What) -> None:
        if what == "all":
            self._keep(key, lambda r: False)
        elif what == "old":
            self._keep(key, lambda r: not is_old(str(r.get("at", ""))))
        else:
            self._keep(key, lambda r: r.get("state") == "done")

    def _read(self, key: str, model: type[_Row]) -> list[_Row]:
        out = []
        for raw in self._records.rows(key):
            try:
                out.append(model.model_validate(raw))
            except ValueError:
                continue  # a row from another shape is not worth a failed page
        return out

    def _add(self, key: str, row: Download | Job, keep: int) -> None:
        """Never the thing that fails: what the row tells of is done already."""
        try:
            with self._records.edit(key) as rows:
                rest = [r for r in rows if not (isinstance(r, dict) and r.get("id") == row.id)]
                rows[:] = [row.model_dump(), *rest][:keep]
        except (OSError, UnreadableDocument) as e:
            log.warning("the history of %s could not be written: %s", key, e)

    def _keep(self, key: str, stays: Callable[[dict], bool]) -> None:
        with self._records.edit(key) as rows:
            rows[:] = [r for r in rows if isinstance(r, dict) and stays(r)]
