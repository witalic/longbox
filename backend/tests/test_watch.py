"""Watch (design/watch.md): the history the vault keeps of what was opened and
where it was left, and the entry cards the index keeps so a feed opens no
document."""
from __future__ import annotations

import json
import os
import sqlite3
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.library import vault as vault_module
from app.library import watch
from app.library.index import LibraryIndex
from app.library.migrations import CURRENT_SCHEMA, migrate
from app.library.models import ChapterRow, DraftIn, TitleDoc, TitleMeta, UserPatch
from app.library.service import Library
from app.main import create_app


class _Clock:
    """The vault's clock, a minute a stamp: two entries opened in one second
    would otherwise be ordered by their ids alone."""
    def __init__(self) -> None:
        self.at = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)

    def now(self, tz=None) -> datetime:
        self.at += timedelta(minutes=1)
        return self.at


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(vault_module, "datetime", _Clock())


def _zip(path, pages=2):
    with zipfile.ZipFile(path, "w") as z:
        for i in range(pages):
            z.writestr(f"{i + 1:03}.jpg", b"\xff\xd8\xff" + bytes([i]))
    return path


def _mp4(path):
    path.write_bytes(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + b"\x00" * 4096)
    return path


def _manga(lib: Library, tmp_path, name: str, downloaded: int, rows: int = 3, type_: str = "manga") -> str:
    tid = lib.create(DraftIn(meta=TitleMeta(title=name, type=type_),
                             chapters=[ChapterRow(id=f"c{i}", num=str(i)) for i in range(1, rows + 1)])).id
    for i in range(1, downloaded + 1):
        lib.attach_chapter_media(tid, num=str(i), lang="", group="", chapter_id=f"c{i}",
                                 src=_zip(tmp_path / f"{name}{i}.zip"), sidecar={})
    return tid


def _anime(lib: Library, tmp_path, name: str) -> str:
    tid = lib.create(DraftIn(meta=TitleMeta(title=name, type="anime"),
                             chapters=[ChapterRow(id="e1", num="1")])).id
    lib.attach_chapter_media(tid, num="1", lang="", group="", chapter_id="e1",
                             src=_mp4(tmp_path / f"{name}.mp4"), sidecar={"filename": f"{name}.mp4"})
    return tid


def _entries(feed: str) -> list[tuple[str, str]]:
    return [(e["titleId"], e["id"]) for e in json.loads(feed)["entries"]]


def test_what_was_opened_is_stamped_by_the_vault_and_listed_the_last_first(tmp_path, clock):
    lib = Library(tmp_path / "v")
    manga, anime = _manga(lib, tmp_path, "Almanac", 2), _anime(lib, tmp_path, "Harbour")
    lib.patch_user(manga, UserPatch(seen=["c1"]))
    lib.patch_user(anime, UserPatch(seen=["e1"], position={"e1": 432}))
    lib.patch_user(manga, UserPatch(seen=["c2"], position={"c2": 9}))

    whole = lib.get(manga).chapters
    assert whole[1].seen > whole[0].seen != "" and whole[1].position == 9 and whole[2].seen == ""

    with TestClient(create_app(lib)) as c:
        feed = c.get("/api/watch/history").json()
        assert [(e["titleId"], e["id"]) for e in feed["entries"]] == [(manga, "c2"), (anime, "e1"), (manga, "c1")]
        assert feed["next"] == ""
        assert {t["id"] for t in feed["titles"]} == {manga, anime}  # each title's card once
        episode = feed["entries"][1]
        assert (episode["kind"], episode["position"], episode["read"]) == ("video", 432, "unread")
        assert "subtitles" not in episode
        assert c.get("/api/watch/history", params={"cursor": "not one"}).status_code == 400
        assert c.get("/api/watch/history", params={"kind": "episodes"}).status_code == 422
    lib.close()


def test_the_history_comes_a_page_at_a_time_and_never_repeats_one(tmp_path, clock):
    lib = Library(tmp_path / "v")
    manga = _manga(lib, tmp_path, "Almanac", 3)
    for cid in ("c1", "c2", "c3"):
        lib.patch_user(manga, UserPatch(seen=[cid]))

    first = json.loads(watch.history(lib.index, limit=2))
    assert [e["id"] for e in first["entries"]] == ["c3", "c2"] and first["next"]
    lib.patch_user(manga, UserPatch(seen=["c1"]))  # opened again while the feed is scrolled
    rest = json.loads(watch.history(lib.index, first["next"], limit=2))
    assert [e["id"] for e in rest["entries"]] == [] and rest["next"] == ""  # c1 moved to the top
    assert _entries(watch.history(lib.index)) == [(manga, "c1"), (manga, "c3"), (manga, "c2")]
    lib.close()


def test_the_feed_is_narrowed_to_a_kind(tmp_path, clock):
    lib = Library(tmp_path / "v")
    manga, anime = _manga(lib, tmp_path, "Almanac", 1), _anime(lib, tmp_path, "Harbour")
    sketches = _manga(lib, tmp_path, "Sketches", 1, rows=1, type_="image set")
    for tid, cid in ((manga, "c1"), (anime, "e1"), (sketches, "c1")):
        lib.patch_user(tid, UserPatch(seen=[cid]))
    assert _entries(watch.history(lib.index, kind="video")) == [(anime, "e1")]
    assert _entries(watch.history(lib.index, kind="pages")) == [(manga, "c1")]
    assert _entries(watch.history(lib.index, kind="set")) == [(sketches, "c1")]
    assert len(_entries(watch.history(lib.index, kind=""))) == 3
    lib.close()


def test_only_what_can_be_watched_or_read_has_an_entry_card(tmp_path):
    lib = Library(tmp_path / "v")
    manga = _manga(lib, tmp_path, "Almanac", downloaded=1, rows=3)
    lib.patch_user(manga, UserPatch(seen=["c1", "c2"]))  # c2 has no media: nothing to show
    assert _entries(watch.history(lib.index)) == [(manga, "c1")]
    with sqlite3.connect(tmp_path / "v" / "index.db") as db:
        assert db.execute("SELECT entry, ord FROM entry_cards_v1").fetchall() == [("c1", 0)]
    lib.delete(manga)
    with sqlite3.connect(tmp_path / "v" / "index.db") as db:
        assert db.execute("SELECT COUNT(*) FROM entry_cards_v1").fetchone() == (0,)
    lib.close()


def test_where_a_reader_is_does_not_lift_the_title_in_the_updated_order(tmp_path):
    """Opening an entry, a video's second, a chapter's page: the title was not
    changed. A read mark is a change, as before."""
    lib = Library(tmp_path / "v")
    manga = _manga(lib, tmp_path, "Almanac", 1)
    doc = next((tmp_path / "v").rglob("title.json"))
    stamp = doc.stat().st_mtime_ns - 3600 * 10**9  # an hour ago: one tick would hide a move
    os.utime(doc, ns=(stamp, stamp))

    lib.patch_user(manga, UserPatch.model_validate({"seen": ["c1"], "position": {"c1": 4}, "fav": None}))
    moved = doc.stat().st_mtime_ns
    assert stamp < moved <= stamp + 2 * 10**9  # moved, so a backup sees it — but barely

    lib.patch_user(manga, UserPatch(read={"c1": "read"}, seen=["c1"]))
    assert doc.stat().st_mtime_ns > moved + 3000 * 10**9
    lib.close()


def test_an_older_document_opens_with_an_empty_history():
    raw = {"schema": 6, "meta": {"title": "Old"}, "chapters": [], "user": {"read": {"c1": "read"}}}
    doc, changed = migrate(dict(raw))
    assert changed and doc["schema"] == CURRENT_SCHEMA
    assert doc["user"] == {"read": {"c1": "read"}}  # the user layer is never touched
    assert TitleDoc.model_validate(doc).user.seen == {}


def test_an_index_kept_without_entry_cards_gives_every_title_its_cards(tmp_path):
    """An older build keeps no entry cards: the first read that needs them makes
    them for every row, from the documents the index holds."""
    db = tmp_path / "index.db"
    idx = LibraryIndex(db)
    doc = TitleDoc(meta=TitleMeta(title="Kept"), chapters=[ChapterRow(id="c1", num="1")])
    doc.user.seen["c1"] = "2026-12-14T12:00:00+00:00"
    idx.upsert("kept", doc, touched=1, media={"c1": {"pages": 3}})
    idx.close()
    with sqlite3.connect(db) as raw:
        raw.execute("DROP TABLE entry_cards_v1")

    idx = LibraryIndex(db)
    assert _entries(watch.history(idx)) == [("kept", "c1")]
    idx.close()


def test_entries_an_older_build_left_behind_are_made_again(tmp_path):
    """An older build writes a title's row and its card, never its entries: the
    rev they were made at says so, and the next read makes them again."""
    db = tmp_path / "index.db"
    idx = LibraryIndex(db)
    doc = TitleDoc(meta=TitleMeta(title="Kept"), chapters=[ChapterRow(id="c1", num="1"), ChapterRow(id="c2", num="2")])
    doc.user.seen.update({"c1": "2026-12-14T12:00:00.000+00:00", "c2": "2026-12-14T12:05:00.000+00:00"})
    idx.upsert("kept", doc, touched=1, media={"c1": {"pages": 3}}, media_at=1)
    assert _entries(watch.history(idx)) == [("kept", "c1")]
    idx.close()
    with sqlite3.connect(db) as raw:  # c1's pages went and c2's came, as that build writes it
        raw.execute("UPDATE titles SET media = ?, media_at = 2 WHERE id = 'kept'", (json.dumps({"c2": {"pages": 2}}),))
        raw.execute("UPDATE title_cards_v1 SET media_at = 2, rev = rev + 1 WHERE id = 'kept'")

    idx = LibraryIndex(db)
    assert _entries(watch.history(idx)) == [("kept", "c2")]
    idx.close()


def test_a_sidecar_that_says_anything_costs_its_entry_not_the_title(tmp_path):
    db = tmp_path / "index.db"
    idx = LibraryIndex(db)
    doc = TitleDoc(meta=TitleMeta(title="Odd"), chapters=[ChapterRow(id="c1", num="1"), ChapterRow(id="c2", num="2")])
    doc.user.seen.update({"c1": "2026-12-14T12:00:00.000+00:00", "c2": "2026-12-14T12:05:00.000+00:00"})
    idx.upsert("odd", doc, touched=1, media={"c1": {"pages": "x"}, "c2": {"pages": "4"}})
    assert _entries(watch.history(idx)) == [("odd", "c2")]
    idx.close()
