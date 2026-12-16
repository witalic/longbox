"""Watch (design/watch.md): the history the vault keeps of what was opened and
where it was left, and the entry cards the index keeps so a feed opens no
document."""
from __future__ import annotations

import json
import os
import sqlite3
import zipfile
from collections import Counter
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


def _entries(feed: str | dict) -> list[tuple[str, str]]:
    body = json.loads(feed) if isinstance(feed, str) else feed
    return [(i["entry"]["titleId"], i["entry"]["id"]) for i in body["items"]]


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
        assert _entries(feed) == [(manga, "c2"), (anime, "e1"), (manga, "c1")]
        assert feed["next"] == ""
        assert {t["id"] for t in feed["titles"]} == {manga, anime}  # each title's card once
        episode = feed["items"][1]["entry"]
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
    assert [e for _, e in _entries(first)] == ["c3", "c2"] and first["next"]
    lib.patch_user(manga, UserPatch(seen=["c1"]))  # opened again while the feed is scrolled
    rest = json.loads(watch.history(lib.index, first["next"], limit=2))
    assert _entries(rest) == [] and rest["next"] == ""  # c1 moved to the top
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
        assert db.execute("SELECT entry, ord FROM entry_cards_v2").fetchall() == [("c1", 0)]
    lib.delete(manga)
    with sqlite3.connect(tmp_path / "v" / "index.db") as db:
        assert db.execute("SELECT COUNT(*) FROM entry_cards_v2").fetchone() == (0,)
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
        raw.execute("DROP TABLE entry_cards_v2")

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


# ---- the feeds over the vault ----

NOW = datetime.now(timezone.utc)


def _at(days: float) -> str:
    return (NOW - timedelta(days=days)).isoformat(timespec="seconds")


def _work(lib: Library, tmp_path, name: str, *, type_: str = "manga", authors=(), studio=(), tags=(), rows: int = 1,
          added: float = 40) -> str:
    """A work with `rows` entries that can be read, the last one `added` days ago."""
    tid = lib.create(DraftIn(meta=TitleMeta(title=name, type=type_, authors=list(authors), studio=list(studio),
                                            tags=list(tags)),
                             chapters=[ChapterRow(id=f"c{i}", num=str(i)) for i in range(1, rows + 1)])).id
    for i in range(1, rows + 1):
        lib.attach_chapter_media(tid, num=str(i), lang="", group="", chapter_id=f"c{i}",
                                 src=_zip(tmp_path / f"{tid}{i}.zip"),
                                 sidecar={"downloadedAt": _at(added + rows - i)})
    return tid


@pytest.fixture
def shelf(tmp_path):
    """A read and rated work by Noor Vance; two more by her or like it; one far from it."""
    lib = Library(tmp_path / "v")
    w = {
        "almanac": _work(lib, tmp_path, "Moss Street Almanac", authors=["Noor Vance"], tags=["slow life"], rows=3),
        "roof": _work(lib, tmp_path, "Tin Roof Astronomers", authors=["Noor Vance"], tags=["slow life", "night"],
                      rows=3),
        "otter": _work(lib, tmp_path, "Otter Weather", type_="anime", authors=["Suki Arden"], tags=["slow life"]),
        "war": _work(lib, tmp_path, "Iron Harbor", authors=["Halden Frye"], tags=["war"], added=2),
    }
    lib.patch_user(w["almanac"], UserPatch(rating=5, read={"c1": "read"}, seen=["c1"]))
    yield lib, w
    lib.close()


def _home(lib, chip="", followed=frozenset()) -> list[tuple[str, str]]:
    return _entries(watch.home(lib.index, set(followed), chip, drawn=False))


def test_home_offers_episodes_and_chapters_not_seen_the_closest_to_what_you_like_first(shelf):
    """Watch's unit is the entry: Home lists episodes and chapters, a work's in
    its order — not one card a work."""
    lib, w = shelf
    feed = json.loads(watch.home(lib.index, set(), drawn=False))
    got = _entries(feed)
    assert set(got) == {(w["almanac"], "c2"), (w["almanac"], "c3"), (w["roof"], "c1"), (w["roof"], "c2"),
                        (w["roof"], "c3"), (w["otter"], "c1"), (w["war"], "c1")}  # the almanac's first is read
    for work in ("almanac", "roof"):
        mine = [e for t, e in got if t == w[work]]
        assert mine == sorted(mine)
    why = {k: i["why"] for k, i in zip(got, feed["items"])}
    assert why[(w["roof"], "c1")] == "By Noor Vance, whose work you like"
    assert why[(w["war"], "c1")] == "New in the vault"  # nothing it holds is liked: offered as what is new
    assert got[-1] == (w["war"], "c1") and "series" not in feed["items"][0]
    followed = json.loads(watch.home(lib.index, {"noor-vance"}, drawn=False))["items"][0]["why"]
    assert followed == "By Noor Vance, whom you follow"


def test_home_chips_narrow_it_to_a_kind_or_a_value(shelf):
    lib, w = shelf
    assert _home(lib, "t:anime") == [(w["otter"], "c1")]
    assert set(_home(lib, "v:tags:slow life")) == {(w["roof"], f"c{i}") for i in (1, 2, 3)} | {
        (w["almanac"], "c2"), (w["almanac"], "c3"), (w["otter"], "c1")}
    chips = watch.chips(lib.index, set())
    assert {c["v"] for c in chips["types"]} == {"manga", "anime"}
    assert {"field": "authors", "value": "Noor Vance"} in chips["values"]
    assert {"field": "tags", "value": "war"} not in chips["values"]


def test_continue_is_what_was_begun_by_its_next_entry_and_new_is_what_just_came(shelf):
    lib, w = shelf
    assert _home(lib, "continue") == [(w["almanac"], "c2")]
    assert _home(lib, "new") == [(w["war"], "c1")]


def test_with_nothing_to_go_on_home_is_the_newest_of_each_kind_in_turns(tmp_path):
    lib = Library(tmp_path / "v")
    newer = _work(lib, tmp_path, "Newer Manga", added=20)
    newest = _work(lib, tmp_path, "Newest Manga", added=16)
    show = _work(lib, tmp_path, "A Show", type_="anime", added=30)
    assert _home(lib) == [(newest, "c1"), (show, "c1"), (newer, "c1")]  # not newest-first: in turns
    lib.close()


def test_following_is_what_came_from_people_followed_and_favourite_works_the_newest_first(shelf):
    lib, w = shelf
    lib.patch_user(w["war"], UserPatch(fav=True))
    got = _entries(watch.following(lib.index, {"noor-vance"}))
    assert got[0] == (w["war"], "c1")  # the newest
    assert set(got) == {(w["war"], "c1")} | {(w[k], f"c{i}") for k in ("almanac", "roof") for i in (1, 2, 3)}
    page = json.loads(watch.following(lib.index, {"noor-vance"}, limit=4))
    rest = _entries(watch.following(lib.index, {"noor-vance"}, cursor=page["next"], limit=4))
    assert _entries(page) + rest == got


def test_favourites_are_the_works_marked_each_by_its_next_entry(shelf):
    lib, w = shelf
    lib.patch_user(w["almanac"], UserPatch(fav=True))
    feed = json.loads(watch.favourites(lib.index))
    assert _entries(feed) == [(w["almanac"], "c2")] and feed["items"][0]["series"] is True


def test_later_keeps_its_order_and_lets_go_of_what_is_gone(shelf):
    lib, w = shelf
    with TestClient(create_app(lib)) as c:
        c.post("/api/watch/later", json={"title": w["roof"], "entry": "c1"})
        c.post("/api/watch/later", json={"title": w["otter"], "entry": "c1"})
        assert _entries(c.get("/api/watch/later").json()) == [(w["roof"], "c1"), (w["otter"], "c1")]
        moved = c.put("/api/watch/later", json={"order": [[w["otter"], "c1"]]}).json()
        assert _entries(moved) == [(w["otter"], "c1"), (w["roof"], "c1")]
        lib.delete(w["otter"])
        assert _entries(c.get("/api/watch/later").json()) == [(w["roof"], "c1")]
        out = c.post("/api/watch/later", json={"title": w["roof"], "entry": "c1", "put": False}).json()
        assert out["items"] == []


def test_the_search_finds_works_by_name_and_people_and_leads_with_the_value(shelf):
    lib, w = shelf
    feed = json.loads(watch.search(lib.index, "noor"))
    assert feed["value"] == {"field": "authors", "value": "Noor Vance", "n": 2}
    assert set(_entries(feed)) == {(w["almanac"], "c2"), (w["roof"], "c1")}
    named = json.loads(watch.search(lib.index, "tin roof"))
    assert _entries(named) == [(w["roof"], "c1")]
    assert _entries(watch.search(lib.index, "noor", kind="video")) == []
    assert json.loads(watch.search(lib.index, "  "))["items"] == []


def test_the_search_keeps_to_what_the_filters_hold(shelf):
    lib, w = shelf
    with TestClient(create_app(lib)) as c:
        ask = lambda **kw: c.get("/api/watch/search", params={"q": "o", **kw}).json()  # noqa: E731
        assert {t for t, _ in _entries(ask())} == set(w.values())
        kept = ask(f="tags:slow life", nf="authors:Suki Arden")
        assert {t for t, _ in _entries(kept)} == {w["almanac"], w["roof"]}
        assert "value" not in kept  # a value found everywhere would lead out of it


def test_suggestions_offer_values_and_works_and_the_last_searches(shelf):
    lib, w = shelf
    got = watch.suggest(lib.index, "slow")
    assert got["values"] == [{"field": "tags", "value": "slow life", "n": 3}]
    assert watch.suggest(lib.index, "otter")["series"][0]["id"] == w["otter"]
    with TestClient(create_app(lib)) as c:
        c.post("/api/watch/searches", json={"q": "noor"})
        c.post("/api/watch/searches", json={"q": "otter"})
        c.post("/api/watch/searches", json={"q": "Noor"})
        assert c.get("/api/watch/suggest").json()["recent"] == ["Noor", "otter"]


def test_what_comes_next_is_the_closest_work_and_the_chips_narrow_it(shelf):
    lib, w = shelf
    got = json.loads(watch.related(lib.index, set(), w["roof"], drawn=False))
    assert _entries(got)[:3] == [(w["almanac"], "c2"), (w["almanac"], "c3"), (w["otter"], "c1")]
    assert got["items"][0]["why"] == "Also by Noor Vance"
    order = _entries(got)
    assert order.index((w["almanac"], "c1")) > order.index((w["otter"], "c1"))  # what was seen sinks
    assert _entries(watch.related(lib.index, set(), w["roof"], "v:authors:Noor Vance", drawn=False)) == [
        (w["almanac"], "c2"), (w["almanac"], "c3"), (w["almanac"], "c1")]
    assert (w["almanac"], "c1") not in _entries(watch.related(lib.index, set(), w["roof"], "unseen"))
    with TestClient(create_app(lib)) as c:
        assert c.get("/api/watch/related", params={"title": w["roof"], "cursor": "x"}).status_code == 400
        assert c.get("/api/watch/related", params={"title": "gone"}).status_code == 404


def test_what_comes_next_keeps_to_the_type_of_the_work_open_when_asked(tmp_path):
    lib = Library(tmp_path / "v")
    manga = _work(lib, tmp_path, "The Manga", authors=["Amy"])
    other = _work(lib, tmp_path, "Another Manga")
    manhwa = _work(lib, tmp_path, "The Manhwa", type_="manhwa", authors=["Amy"])  # closer, of another type
    assert _entries(watch.related(lib.index, set(), manga, drawn=False)) == [(manhwa, "c1"), (other, "c1")]
    assert _entries(watch.related(lib.index, set(), manga, same_type=True)) == [(other, "c1")]
    assert _entries(watch.related(lib.index, set(), manga, "v:authors:Amy", same_type=True)) == []
    with TestClient(create_app(lib)) as c:
        near = c.get("/api/watch/related", params={"title": manhwa, "same_type": "true"}).json()
        assert near["items"] == []
    lib.close()


def test_the_list_of_what_its_maker_made_holds_every_work_of_theirs(tmp_path, monkeypatch):
    lib = Library(tmp_path / "v")
    reel = _work(lib, tmp_path, "The Reel", authors=["Solo", "Amy"], studio=["Kite"], added=20)
    newer = _work(lib, tmp_path, "Newer", authors=["Amy"], added=10)
    series = _work(lib, tmp_path, "A Series", authors=["Amy"], added=30, rows=2)
    pictures = _work(lib, tmp_path, "A Set", type_="image set", authors=["Amy"], added=5)
    alone = _work(lib, tmp_path, "Alone", authors=["Nobody"], studio=["Kite"])
    got = json.loads(watch.by_maker(lib.index, reel))
    # its first author made nothing else; the second did, and the work itself stands in its place
    assert got["of"] == {"field": "authors", "value": "Amy"} and got["entries"] == 5
    assert _entries(got) == [(pictures, "c1"), (newer, "c1"), (reel, "c1"), (series, "c1"), (series, "c2")]  # a series from its start
    monkeypatch.setattr(watch, "BY_MAKER", 2)
    for entry in ("c1", "c2"):  # longer than the list gets: the stretch the entry open is in
        cut = json.loads(watch.by_maker(lib.index, series, entry))
        assert cut["entries"] == 5 and len(cut["items"]) == 2 and (series, entry) in _entries(cut)
    studio = json.loads(watch.by_maker(lib.index, alone))
    assert studio["of"] == {"field": "studio", "value": "Kite"} and set(_entries(studio)) == {(reel, "c1"), (alone, "c1")}
    lonely = _work(lib, tmp_path, "Lonely")
    with TestClient(create_app(lib)) as c:
        assert c.get("/api/watch/maker", params={"title": lonely}).json() == {
            "items": [], "titles": [], "next": "", "of": None, "entries": 0}
        assert c.get("/api/watch/maker", params={"title": "gone"}).status_code == 404
    lib.close()


def test_the_list_beside_is_the_first_named_author_s(tmp_path):
    lib = Library(tmp_path / "v")
    names = ["Rin", "Noor", "Ilse", "Amy", "Zoe"]
    film = _work(lib, tmp_path, "The Film", authors=names)
    for who in names:
        _work(lib, tmp_path, f"By {who}", authors=[who])
    # as the record names them, not as the index happens to hold the values
    assert json.loads(watch.by_maker(lib.index, film))["of"] == {"field": "authors", "value": "Rin"}
    lib.close()


def test_what_comes_next_is_another_list_each_time_and_what_was_passed_by_sinks(tmp_path):
    lib = Library(tmp_path / "v")
    here = _work(lib, tmp_path, "Here", tags=["sea"])
    near = [_work(lib, tmp_path, f"Near {i}", authors=[f"N{i}"], tags=["sea"], added=40 + i) for i in range(12)]
    ask = lambda **kw: _entries(watch.related(lib.index, set(), here, limit=6, **kw))  # noqa: E731
    assert len({tuple(ask(seed=n, remember=False)) for n in range(8)}) > 1  # drawn, not sorted
    assert ask(drawn=False, remember=False) == ask(drawn=False, remember=False)
    first = {t for t, _ in ask(seed=1)}
    met = lambda: sum(len(first & {t for t, _ in ask(seed=n, remember=False)}) for n in range(20))  # noqa: E731
    before = met()
    for _ in range(9):  # the same few offered again and again, and never opened
        lib.index.note_offered(sorted(first), _at(0), lambda _id, times, _last: times + 1, _at(30))
    assert met() < before / 3
    lib.close()


def test_a_page_of_home_is_a_slice_of_one_ranking_however_much_is_opened_meanwhile(tmp_path):
    lib = Library(tmp_path / "v")
    works = [_work(lib, tmp_path, f"Work {i}", authors=[f"P{i}"], added=20 + i) for i in range(5)]
    first = json.loads(watch.home(lib.index, set(), limit=2))
    lib.patch_user(_entries(first)[0][0], UserPatch(seen=["c1"]))  # the first card opened, then back to Home
    rest = []
    page = first
    while page["next"]:
        page = json.loads(watch.home(lib.index, set(), cursor=page["next"], limit=2))
        rest += _entries(page)
    assert {t for t, _ in _entries(first) + rest} == set(works)  # none skipped, none twice
    assert len(rest) == 3
    lib.close()


def test_no_more_than_two_of_eight_cards_are_one_persons_and_one_in_eight_is_from_outside(tmp_path):
    lib = Library(tmp_path / "v")
    liked = _work(lib, tmp_path, "Liked", authors=["Amy"], tags=["calm"])
    lib.patch_user(liked, UserPatch(rating=5, read={"c1": "read"}, seen=["c1"]))
    amy = [_work(lib, tmp_path, f"Amy {i}", authors=["Amy"], tags=["calm"]) for i in range(5)]
    duo = _work(lib, tmp_path, "Duet", authors=["Zed", "Amy"], tags=["calm"])
    others = [_work(lib, tmp_path, f"Other {i}", authors=[f"O{i}"], tags=["calm"]) for i in range(5)]
    far = _work(lib, tmp_path, "Far", authors=["Nobody"], tags=["war"], added=60)
    got = [t for t, _ in _home(lib)]
    assert set(got) == set(amy) | {duo} | set(others) | {far}
    by_amy = set(amy) | {duo}
    for i in range(len(got)):
        window = got[max(0, i - 7):i + 1]
        assert sum(t in by_amy for t in window) <= 2 or not set(others) - set(got[:i + 1]), got
    assert got[7] == far  # the eighth card is from outside what you like
    lib.close()


def test_a_work_rated_low_counts_against_its_people(tmp_path):
    lib = Library(tmp_path / "v")
    bad = _work(lib, tmp_path, "Disliked", authors=["Grim"], rows=2)
    lib.patch_user(bad, UserPatch(rating=1, read={"c1": "read", "c2": "read"}, seen=["c1"]))
    more = _work(lib, tmp_path, "More Grim", authors=["Grim"], added=60)
    fresh = _work(lib, tmp_path, "Plain", authors=["Someone"], added=60)
    feed = json.loads(watch.home(lib.index, set(), drawn=False))
    assert _entries(feed) == [(fresh, "c1"), (more, "c1")]  # what counts against you comes last
    assert all("Grim" not in i["why"] for i in feed["items"])
    lib.close()


def test_continue_leaves_out_a_work_read_through_as_far_as_it_is_here(tmp_path):
    lib = Library(tmp_path / "v")
    half = _work(lib, tmp_path, "Half Kept", rows=2)
    lib.commit(half, DraftIn(meta=TitleMeta(title="Half Kept", type="manga"),
                             chapters=[ChapterRow(id=f"c{i}", num=str(i)) for i in range(1, 5)]))
    lib.patch_user(half, UserPatch(read={"c1": "read", "c2": "read"}, seen=["c2"]))
    assert _home(lib, "continue") == []
    lib.close()


def test_the_search_keeps_to_what_was_asked_and_escapes_what_is_typed(shelf):
    lib, w = shelf
    lib.patch_user(w["roof"], UserPatch(seen=["c1"]))
    unseen = json.loads(watch.search(lib.index, "tin roof", unseen=True))
    assert _entries(unseen) == [(w["roof"], "c2")]
    assert _entries(watch.search(lib.index, "_")) == [] and watch.suggest(lib.index, "%")["series"] == []
    newest = _entries(watch.search(lib.index, "o", recent=True))
    assert newest[0] == (w["war"], "c1")
    page = json.loads(watch.search(lib.index, "o", limit=2))
    assert page["next"] and _entries(page)[0] not in _entries(watch.search(lib.index, "o", cursor=page["next"], limit=2))


def test_following_keeps_to_a_kind(shelf):
    lib, w = shelf
    lib.patch_user(w["otter"], UserPatch(fav=True))
    assert _entries(watch.following(lib.index, {"noor-vance"}, kind="video")) == []
    assert _entries(watch.following(lib.index, set(), kind="")) == [(w["otter"], "c1")]


def test_watch_json_from_a_newer_build_is_neither_read_nor_written(shelf, tmp_path):
    lib, w = shelf
    doc = tmp_path / "v" / "watch.json"
    body = json.dumps({"schema": watch.WATCH_SCHEMA + 1, "later": [{"title": w["roof"], "entry": "c1"}]})
    doc.write_text(body, encoding="utf-8")
    with TestClient(create_app(lib)) as c:
        assert c.get("/api/watch/later").status_code == 409
        assert c.post("/api/watch/later", json={"title": w["otter"], "entry": "c1"}).status_code == 409
    assert doc.read_text(encoding="utf-8") == body


def test_the_last_searches_are_kept_to_a_few(shelf):
    lib, _ = shelf
    state = watch.WatchState(lib.vault)
    for i in range(12):
        state.searched(f"q{i}")
    assert state.searches() == [f"q{i}" for i in range(11, 11 - watch.RECENT_SEARCHES, -1)]



def _translated(lib: Library, tmp_path, name: str, nums=("1", "2"), langs=("en", "uk"), type_="manga",
                added: float = 40) -> str:
    """A work whose every chapter came in each language."""
    rows = [ChapterRow(id=f"c{n}{lang}", num=n, lang=lang) for n in nums for lang in langs]
    tid = lib.create(DraftIn(meta=TitleMeta(title=name, type=type_), chapters=rows)).id
    for r in rows:
        lib.attach_chapter_media(tid, num=r.num, lang=r.lang, group="", chapter_id=r.id,
                                 src=_zip(tmp_path / f"{tid}{r.id}.zip"), sidecar={"downloadedAt": _at(added)})
    return tid


def test_the_translations_of_a_chapter_are_one_card_in_the_language_last_read(tmp_path, clock):
    lib = Library(tmp_path / "v")
    tid = _translated(lib, tmp_path, "Polyglot")
    assert _home(lib) == [(tid, "c1en"), (tid, "c2en")]  # one card a chapter, not one a translation
    lib.patch_user(tid, UserPatch(seen=["c1uk"], read={"c1uk": "read"}))
    assert _home(lib) == [(tid, "c2uk")]  # read in Ukrainian: chapter 1 is read, and 2 comes in Ukrainian
    assert _home(lib, "continue") == [(tid, "c2uk")]
    assert _entries(watch.following(lib.index, set())) == []
    lib.patch_user(tid, UserPatch(fav=True))
    assert [e for _, e in _entries(watch.following(lib.index, set()))] == ["c2en", "c1en"]
    lib.close()


def test_beside_an_episode_come_episodes_first(tmp_path):
    lib = Library(tmp_path / "v")
    show = lib.create(DraftIn(meta=TitleMeta(title="Show", type="anime", tags=["sea"]),
                              chapters=[ChapterRow(id="e1", num="1")])).id
    lib.attach_chapter_media(show, num="1", lang="", group="", chapter_id="e1", src=_mp4(tmp_path / "s.mp4"),
                             sidecar={"filename": "s.mp4"})
    other = lib.create(DraftIn(meta=TitleMeta(title="Other Show", type="anime"),
                               chapters=[ChapterRow(id="e1", num="1")])).id
    lib.attach_chapter_media(other, num="1", lang="", group="", chapter_id="e1", src=_mp4(tmp_path / "o.mp4"),
                             sidecar={"filename": "o.mp4"})
    manga = _work(lib, tmp_path, "Sea Manga", tags=["sea"])
    assert _entries(watch.related(lib.index, set(), show, entry_id="e1", drawn=False)) == [(other, "e1"), (manga, "c1")]
    lib.close()


def test_the_feeds_keep_to_the_librarys_filters(shelf):
    lib, w = shelf
    with TestClient(create_app(lib)) as c:
        got = c.get("/api/watch/home", params={"f": "tags:night"}).json()
        assert {i["entry"]["titleId"] for i in got["items"]} == {w["roof"]}
        near = c.get("/api/watch/related", params={"title": w["roof"], "nf": "authors:Noor Vance"}).json()
        assert w["almanac"] not in {i["entry"]["titleId"] for i in near["items"]}


def test_a_values_page_lists_the_entries_of_the_works_that_hold_it(shelf):
    lib, w = shelf
    feed = json.loads(watch.value(lib.index, "tags", "slow life"))
    assert (feed["works"], feed["entries"]) == (3, 7)
    assert {t for t, _ in _entries(feed)} == {w["almanac"], w["roof"], w["otter"]}
    assert _entries(watch.value(lib.index, "authors", "Noor Vance", kind="video")) == []


def test_the_search_finds_works_by_a_tag_they_hold(shelf):
    lib, w = shelf
    feed = json.loads(watch.search(lib.index, "night"))
    assert {t for t, _ in _entries(feed)} == {w["roof"]}
    assert feed["value"]["value"] == "night"


def test_each_home_is_drawn_anew_and_what_is_closest_is_likelier_to_come_early_never_sure_to(tmp_path):
    lib = Library(tmp_path / "v")
    loved = _work(lib, tmp_path, "Loved", authors=["Amy"], tags=["calm"])
    lib.patch_user(loved, UserPatch(rating=5, read={"c1": "read"}, seen=["c1"]))
    best = _work(lib, tmp_path, "More Amy", authors=["Amy"], tags=["calm"])
    alike = [_work(lib, tmp_path, f"Calm {i}", authors=[f"P{i}"], tags=["calm"]) for i in range(8)]
    plain = [_work(lib, tmp_path, f"Plain {i}", authors=[f"Q{i}"], tags=[f"t{i}"], added=40 + i) for i in range(6)]
    orders = [[t for t, _ in _entries(watch.home(lib.index, set(), seed=s, limit=40, remember=False))] for s in range(40)]
    assert all(set(o) == {best, *alike, *plain} for o in orders)  # the same entries, every time
    firsts = Counter(o[0] for o in orders)
    assert len(firsts) > 3  # no one work holds the top
    assert firsts[best] == max(firsts.values())  # the closest comes first the most often
    lib.close()


def test_what_home_offered_and_you_passed_by_sinks_until_you_open_it(tmp_path):
    lib = Library(tmp_path / "v")
    loved = _work(lib, tmp_path, "Loved", authors=["Amy"], tags=["calm"])
    lib.patch_user(loved, UserPatch(rating=5, read={"c1": "read"}, seen=["c1"]))
    for i in range(12):
        _work(lib, tmp_path, f"Calm {i}", authors=[f"P{i}"], tags=["calm"], rows=2)
    titles = lambda feed: [t for t, _ in _entries(feed)]  # noqa: E731
    first = set(titles(watch.home(lib.index, set(), seed=1, limit=4)))  # noted as offered
    assert {r["id"] for r in lib.index.offered()} == first
    for _ in range(2):  # offered three times over, and passed by
        watch._note_offered(lib.index, set(), sorted(first))
    # where a work stands, on average over Homes drawn: 0 — first, 1 — last
    at = lambda w: sum(h.index(w) / len(h) for h in homes) / len(homes)  # noqa: E731
    draw = lambda: [titles(watch.home(lib.index, set(), seed=s, limit=60, remember=False)) for s in range(20)]  # noqa: E731
    homes = draw()
    assert all(at(w) > 0.7 for w in first)  # what was passed by comes late, as a rule
    opened = sorted(first)[0]
    lib.patch_user(opened, UserPatch(seen=["c1"]))  # opened since: forgiven
    homes = draw()
    assert all(at(opened) < at(w) - 0.2 for w in first - {opened})
    watch._note_offered(lib.index, set(), [opened])  # offered again: it starts over at one
    assert {r["id"]: r["n"] for r in lib.index.offered()}[opened] == 1.0
    homes = draw()
    assert all(at(opened) < at(w) - 0.2 for w in first - {opened})
    lib.close()


def test_home_is_drawn_without_what_it_offered_when_that_cannot_be_read(shelf, monkeypatch):
    lib, w = shelf

    def broken(*_a, **_k):
        raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(lib.index, "offered", broken)
    monkeypatch.setattr(lib.index, "note_offered", broken)
    with TestClient(create_app(lib)) as c:
        got = c.get("/api/watch/home")
        assert got.status_code == 200 and got.json()["items"]


def test_with_nothing_to_go_on_home_does_not_list_one_series_through(tmp_path):
    lib = Library(tmp_path / "v")
    for i in range(4):
        _work(lib, tmp_path, f"Work {i}", authors=[f"P{i}"], rows=5, added=10 + i)
    for drawn in (False, True):
        got = [t for t, _ in _entries(watch.home(lib.index, set(), limit=6, drawn=drawn, seed=3, remember=False))]
        assert len(set(got)) > 2, got
    lib.close()


def test_new_lists_a_label_until_any_translation_is_seen_and_keeps_to_the_filters(tmp_path):
    lib = Library(tmp_path / "v")
    tr = _translated(lib, tmp_path, "Translated", added=2)
    lib.patch_user(tr, UserPatch(seen=["c1uk"]))
    other = _work(lib, tmp_path, "Other", tags=["night"], added=3)
    new = lambda only=None: _entries(watch.home(lib.index, set(), "new", only=lambda: only))  # noqa: E731
    assert [e for t, e in new() if t == tr] == ["c2en"]  # chapter 1 is seen, in Ukrainian
    assert {t for t, _ in new({other})} == {other}
    lib.close()


def test_the_search_finds_works_by_what_they_are_about_not_by_their_kind(shelf):
    lib, _ = shelf
    assert _entries(watch.search(lib.index, "manga")) == []


def test_a_values_page_comes_in_pages_and_says_its_counts_once(shelf):
    lib, _ = shelf
    ask = {"field": "tags", "value": "slow life"}
    with TestClient(create_app(lib)) as c:
        page = c.get("/api/watch/value", params=ask).json()
        assert page["works"] == 3
        seen = [(i["entry"]["titleId"], i["entry"]["id"]) for i in page["items"]]
        while page["next"]:
            page = c.get("/api/watch/value", params={**ask, "cursor": page["next"]}).json()
            assert "works" not in page
            seen += [(i["entry"]["titleId"], i["entry"]["id"]) for i in page["items"]]
        assert len(seen) == len(set(seen)) == 7
        assert c.get("/api/watch/value", params={**ask, "kind": "pages"}).json()["works"] == 3
        assert c.get("/api/watch/value", params={**ask, "kind": "video"}).json()["works"] == 0


def test_a_feed_brings_the_tiny_pictures_the_index_holds(shelf):
    lib, w = shelf
    with TestClient(create_app(lib)) as c:
        assert not any("tiny" in i for i in c.get("/api/watch/home").json()["items"])
        v = {ch.id: ch.v for ch in lib.get(w["roof"]).chapters}
        lib.index.note_looks([(w["roof"], "c1", v["c1"], b"RIFF"), (w["roof"], "c2", v["c2"], b"")])
        tiny = {(i["entry"]["titleId"], i["entry"]["id"]): i.get("tiny") for i in c.get("/api/watch/home").json()["items"]}
    assert tiny[(w["roof"], "c1")] == "UklGRg=="
    assert tiny[(w["roof"], "c2")] is None  # one that could not be made says nothing
