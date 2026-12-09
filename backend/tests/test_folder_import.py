"""Importing a folder the owner already has (design/folder-import.md): what each
level of a tree means, what the plan shows, and what a run stores — offline,
with trees built in tmp_path."""
from __future__ import annotations

import os
import stat
import threading
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.library import folder_import as fi
from app.library.models import ChapterRow, DraftIn, FieldProvenance, TitleMeta
from app.library.rules import Rule
from app.library.service import Library
from app.main import create_app
from app.settings import get_settings

from .conftest import listed
from .test_video import _mkv

JPEG =b"\xff\xd8\xff\xe0" + b"\x00" * 64


@pytest.fixture(autouse=True)
def _clean_settings(tmp_path, monkeypatch):
    from app import config_store
    monkeypatch.setattr(config_store, "config_dir", lambda: tmp_path / "cfg")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def lib(tmp_path):
    lib = Library(tmp_path / "lib")
    yield lib
    lib.close()


def mp4(path: Path, payload: bytes = b"\x00" * 4096) -> Path:
    """A file whose header says mp4 the way a real one does: `ftyp` at byte 4."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + payload)
    return path


def image(path: Path, data: bytes = JPEG) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def archive(path: Path, pages: int = 2) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        for i in range(pages):
            z.writestr(f"{i + 1:02d}.jpg", JPEG)
    return path


def creator_tree(src: Path) -> Path:
    """A creator's folder, batches inside."""
    who = src / "vidhub @kumo Kumo Works"
    mp4(who / "2025.1" / "桜の舞(春).mp4", b"\x01" * 100)
    mp4(who / "2025.1" / "月光 - Moonlight.mp4", b"\x02" * 200)
    mp4(who / "2025.2" / "step ロングver.mp4", b"\x03" * 300)
    mp4(who / "2025.2" / "step.mp4", b"\x04" * 400)
    image(who / "2025.2" / "thumb.jpg")
    return src


def by_creator() -> fi.Profile:
    return fi.Profile(
        name="Creator video folders",
        levels=[fi.Level(role="collection"),
                fi.Level(role="creator", pattern="{site} @{handle} {creator}"),
                fi.Level(role="work")],
        workTitle="{creator} {folder}", creatorTo=["authors"],
        meta={"type": "mmd", "tags": ["{site}", "mmd"]})


def go(lib, src, profile, overrides=None, **kw):
    s = fi.scan(src)
    return fi.run(lib, s, profile, overrides, **kw)


def titles(lib) -> dict:
    return {t.title: t for t in listed(lib)}


# ---- reading a tree ----------------------------------------------------------

def test_a_creator_folder_of_batches_becomes_one_work_per_batch(lib, tmp_path):
    src = creator_tree(tmp_path / "src")
    pl = fi.plan(lib, fi.scan(src), by_creator())

    assert [w.title for w in pl.works] == ["Kumo Works 2025.1", "Kumo Works 2025.2"]
    first = pl.works[0]
    assert first.meta == {"type": "mmd", "tags": ["vidhub", "mmd"], "authors": ["Kumo Works"]}
    # natural order: `step` before `step ロングver`
    assert [(e.num, e.title) for e in pl.works[1].entries] == [
        ("1", "step"), ("2", "step ロングver")]
    # a thumbnail beside the episodes is not an entry of its own
    assert any(i.path.endswith("thumb.jpg") for i in pl.ignored)
    assert pl.entries == 4


def test_the_run_stores_what_the_plan_showed_and_leaves_the_originals(lib, tmp_path):
    src = creator_tree(tmp_path / "src")
    report = go(lib, src, by_creator())

    assert (report.imported, report.failed) == (4, [])
    t = titles(lib)["Kumo Works 2025.2"]
    assert (t.type, t.authors, t.tags) == ("mmd", ["Kumo Works"], ["vidhub", "mmd"])
    assert t.provenance["authors"].origin == "auto"  # a capture may still refine it
    assert [(c.num, c.title, c.kind, c.dl, c.origName) for c in t.chapters] == [
        ("1", "step", "video", True, "step.mp4"),
        ("2", "step ロングver", "video", True, "step ロングver.mp4")]
    assert (src / "vidhub @kumo Kumo Works" / "2025.2" / "step.mp4").is_file()  # a copy


def test_the_same_tree_read_as_one_work_with_parts(lib, tmp_path):
    """Nested folders are not special: they are what the roles make them."""
    src = creator_tree(tmp_path / "src")
    p = by_creator().model_copy(update={
        "levels": [fi.Level(role="collection"), fi.Level(role="work", pattern="{site} @{handle} {creator}")],
        "workTitle": "{creator}", "creatorTo": []})
    go(lib, src, p)

    t = titles(lib)["Kumo Works"]
    assert [(c.num, c.section) for c in t.chapters] == [
        ("1", "2025.1"), ("2", "2025.1"), ("3", "2025.2"), ("4", "2025.2")]


def test_a_creator_shared_by_every_work_is_the_folder_picked(lib, tmp_path):
    src = creator_tree(tmp_path / "src") / "vidhub @kumo Kumo Works"
    p = fi.Profile(levels=[fi.Level(role="creator", pattern="{site} @{handle} {creator}"),
                           fi.Level(role="work")],
                   workTitle="{creator} {folder}", creatorTo=["studio"])
    pl = fi.plan(lib, fi.scan(src), p)
    assert [(w.title, w.meta.get("studio")) for w in pl.works] == [
        ("Kumo Works 2025.1", ["Kumo Works"]), ("Kumo Works 2025.2", ["Kumo Works"])]


def test_a_folder_that_does_not_read_as_its_pattern_says_so(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "Just A Name" / "batch" / "a.mp4")
    pl = fi.plan(lib, fi.scan(src), by_creator())
    assert pl.works[0].meta["authors"] == ["Just A Name"]  # the whole name, never a guess
    assert any("does not read as" in w for w in pl.works[0].warnings)


def test_the_work_can_be_wherever_the_entries_are(lib, tmp_path):
    """For trees whose depth varies above the work."""
    src = tmp_path / "src"
    mp4(src / "Loose Work" / "e1.mp4")
    mp4(src / "Studio X" / "Deep Work" / "e1.mp4")
    pl = fi.plan(lib, fi.scan(src), fi.Profile(anchor="media", levels=[fi.Level(role="collection")]))
    assert sorted(w.title for w in pl.works) == ["Deep Work", "Loose Work"]


# ---- a manga tree ------------------------------------------------------------

def manga_tree(src: Path) -> Path:
    b = src / "Berserk"
    image(b / "cover.jpg")
    for n in (1, 2):
        for page in range(3):
            image(b / "Vol. 01" / f"Ch. {n:03d}" / f"{page + 1}.jpg")
    archive(b / "Vol. 02" / "Berserk Ch. 003 [Scans].cbz")
    (b / "Vol. 02").mkdir(parents=True, exist_ok=True)
    (b / "Vol. 02" / "Ch. 004.7z").write_bytes(b"this is no archive at all")
    (b / "Thumbs.db").write_bytes(b"junk")
    return src


def manga_profile(**kw) -> fi.Profile:
    return fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                      numbering="name", numPattern="Ch. {n}", remove=["[*]"],
                      language="en", meta={"type": "manga"}, **kw)


def test_image_folders_and_archives_are_entries_and_a_pattern_numbers_them(lib, tmp_path):
    src = manga_tree(tmp_path / "src")
    pl = fi.plan(lib, fi.scan(src), manga_profile())
    w = pl.works[0]
    assert w.cover == "Berserk/cover.jpg"
    assert [(e.num, e.title, e.section, e.kind, e.state) for e in w.entries] == [
        ("1", "Ch. 001", "Vol. 01", "images", "new"),
        ("2", "Ch. 002", "Vol. 01", "images", "new"),
        ("3", "Berserk Ch. 003", "Vol. 02", "archive", "new"),
        ("", "", "Vol. 02", "archive", "unreadable")]  # listed, never stored
    assert any(i.path == "Berserk/Thumbs.db" for i in pl.ignored)


def test_a_video_under_another_containers_name_is_imported_as_what_it_is(lib, tmp_path):
    """An mkv called `.mp4` is a good episode under a wrong name: imported, and
    stored as `.mkv`. Bytes that are no video at all are still left out."""
    src = tmp_path / "src"
    mp4(src / "Work" / "a.mp4")
    _mkv(src / "Work" / "b.mp4", (1, "V_MPEG4/ISO/AVC"), (2, "A_PCM/INT/LIT"))
    (src / "Work" / "c.mp4").write_bytes(b"<html>not found</html>")
    profile = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")])
    pl = fi.plan(lib, fi.scan(src), profile)
    assert [(e.path, e.state) for e in pl.works[0].entries] == [
        ("Work/a.mp4", "new"), ("Work/b.mp4", "new"), ("Work/c.mp4", "unreadable")]

    report = go(lib, src, profile)
    assert (report.imported, report.failed) == (2, [])
    t = titles(lib)["Work"]
    assert {c.origName: lib.vault.chapter_media_path(t.id, c.id).suffix for c in t.chapters} == {
        "a.mp4": ".mp4", "b.mp4": ".mkv"}
    assert all(c.playable for c in t.chapters)


def test_a_folder_of_pages_is_stored_as_one_plain_zip(lib, tmp_path):
    src = manga_tree(tmp_path / "src")
    report = go(lib, src, manga_profile())
    assert (report.imported, report.skipped, report.failed) == (3, 1, [])
    t = titles(lib)["Berserk"]
    assert t.ownCovers  # cover.jpg became the cover
    first = t.chapters[0]
    assert (first.pages, first.lang, first.section) == (3, "en", "Vol. 01")
    stored = lib.vault.chapter_media_path(t.id, first.id)
    assert stored.suffix == ".zip" and zipfile.is_zipfile(stored)


# ---- running again -----------------------------------------------------------

def test_running_the_same_import_again_stores_nothing_twice(lib, tmp_path):
    src = creator_tree(tmp_path / "src")
    go(lib, src, by_creator())
    again = go(lib, src, by_creator())
    assert (again.imported, again.skipped) == (0, 4)
    assert [len(t.chapters) for t in listed(lib)] == [2, 2]


def test_what_is_new_to_a_work_continues_after_what_it_holds(lib, tmp_path):
    src = creator_tree(tmp_path / "src")
    go(lib, src, by_creator())
    # a file that sorts FIRST arrives later: numbering by place must not shift
    # what is stored, nor take a number something else already has
    mp4(src / "vidhub @kumo Kumo Works" / "2025.1" / "0 intro.mp4", b"\x09" * 50)
    pl = fi.plan(lib, fi.scan(src), by_creator())
    assert [(e.title, e.num, e.state) for e in pl.works[0].entries] == [
        ("0 intro", "3", "new"),
        ("月光 - Moonlight", "1", "exists"),
        ("桜の舞(春)", "2", "exists")]


def test_a_work_already_in_the_library_keeps_what_the_owner_typed(lib, tmp_path):
    lib.create(DraftIn(meta=TitleMeta(title="Kumo Works 2025.1", type="dance", tags=["keep"],
                                      authors=["Typed By Hand"]),
                       provenance={"type": FieldProvenance(origin="auto"),
                                   "tags": FieldProvenance(origin="auto"),
                                   "authors": FieldProvenance(origin="manual")}))
    go(lib, creator_tree(tmp_path / "src"), by_creator())
    t = titles(lib)["Kumo Works 2025.1"]
    assert t.authors == ["Typed By Hand"]       # manual: untouched
    assert t.tags == ["keep", "vidhub", "mmd"]   # automatic list: gains, never loses
    assert t.type == "mmd"                      # automatic single: filled
    assert len(t.chapters) == 2


def test_an_entry_the_work_already_has_is_skipped_or_replaced(lib, tmp_path):
    """Numbered by place, what is new to a work goes after what it holds; a
    number read from the name can name an entry the work already has."""
    src = tmp_path / "src"
    mp4(src / "Show" / "Ep 1.mp4", b"\x05" * 10)
    out = lib.create(DraftIn(meta=TitleMeta(title="Show"), chapters=[ChapterRow(id="c1", num="1")]))
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                   numbering="name", numPattern="Ep {n}")

    assert fi.plan(lib, fi.scan(src), p).works[0].entries[0].state == "exists"
    report = go(lib, src, p.model_copy(update={"entryExists": "replace"}))
    assert report.replaced == 1
    t = lib.get(out.id)
    assert [(c.id, c.dl) for c in t.chapters] == [("c1", True)]  # same entry, media attached


def test_a_separate_work_is_made_beside_one_of_the_same_name(lib, tmp_path):
    lib.create(DraftIn(meta=TitleMeta(title="Show")))
    mp4(tmp_path / "src" / "Show" / "e1.mp4")
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")], workExists="separate")
    go(lib, tmp_path / "src", p)
    assert sorted(len(t.chapters) for t in listed(lib) if t.title == "Show") == [0, 1]


# ---- what is refused ---------------------------------------------------------

def test_two_entries_with_one_number_are_a_conflict_not_an_overwrite(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "Show" / "Ep 1.mp4", b"\x01")
    mp4(src / "Show" / "Ep 1 (v2).mp4", b"\x02")
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                   numbering="name", numPattern="Ep {n}")
    pl = fi.plan(lib, fi.scan(src), p)
    assert [e.state for e in pl.works[0].entries] == ["conflict", "conflict"]
    assert go(lib, src, p).imported == 0


def test_two_folders_that_give_one_title_are_a_conflict(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "A" / "Show" / "e.mp4")
    mp4(src / "B" / "Show" / "e.mp4")
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="collection"), fi.Level(role="work")])
    assert [w.action for w in fi.plan(lib, fi.scan(src), p).works] == ["conflict", "conflict"]


def test_a_profile_that_cannot_mean_anything_is_refused():
    with pytest.raises(fi.InvalidProfile):
        fi.check(fi.Profile(levels=[fi.Level(role="work"), fi.Level(role="work")]))
    with pytest.raises(fi.InvalidProfile):
        fi.check(fi.Profile(levels=[fi.Level(role="work", pattern="{folder} x")]))
    with pytest.raises(fi.InvalidProfile):
        fi.check(fi.Profile(numbering="name", numPattern="no number here"))
    with pytest.raises(fi.InvalidProfile):
        fi.check(fi.Profile(meta={"title": "x"}))


# ---- this run's own choices --------------------------------------------------

def test_a_work_can_be_given_values_of_its_own_and_another_title(lib, tmp_path):
    src = creator_tree(tmp_path / "src")
    o = fi.Overrides(titles={"vidhub @kumo Kumo Works/2025.2": "Spring batch"},
                     meta={"vidhub @kumo Kumo Works/2025.2": {"tags": ["extra"], "year": "2025"}},
                     off=["vidhub @kumo Kumo Works/2025.1/月光 - Moonlight.mp4"])
    go(lib, src, by_creator(), o)
    t = titles(lib)
    assert t["Spring batch"].tags == ["vidhub", "mmd", "extra"] and t["Spring batch"].year == "2025"
    assert t["Kumo Works 2025.1"].tags == ["vidhub", "mmd"]
    assert len(t["Kumo Works 2025.1"].chapters) == 1  # the one left out


def test_values_arrive_through_the_librarys_rules(lib, tmp_path):
    lib.rules.save([Rule(field="tags", match=["MMD"], action="rename", to="3d dance")])
    src = creator_tree(tmp_path / "src")
    pl = fi.plan(lib, fi.scan(src), by_creator())
    assert pl.works[0].meta["tags"] == ["vidhub", "3d dance"] and pl.works[0].ruled == ["tags"]


def test_parts_arrive_through_the_librarys_rules(lib, tmp_path):
    lib.rules.save([Rule(field="section", match=["2025.1"], action="rename", to="Spring 2025")])
    src = creator_tree(tmp_path / "src")
    p = by_creator().model_copy(update={
        "levels": [fi.Level(role="collection"), fi.Level(role="work", pattern="{site} @{handle} {creator}")],
        "workTitle": "{creator}", "creatorTo": []})
    pl = fi.plan(lib, fi.scan(src), p)
    assert [e.section for e in pl.works[0].entries] == ["Spring 2025", "Spring 2025", "2025.2", "2025.2"]
    go(lib, src, p)
    assert [c.section for c in titles(lib)["Kumo Works"].chapters] == [
        "Spring 2025", "Spring 2025", "2025.2", "2025.2"]


def test_a_field_the_profile_hides_is_left_alone(lib, tmp_path):
    """A hidden row cannot show what it would write: its value — every work's
    or one work's own — waits in the profile until the field is shown again."""
    src = creator_tree(tmp_path / "src")
    p = by_creator().model_copy(update={"hidden": ["tags"]})
    o = fi.Overrides(meta={"vidhub @kumo Kumo Works/2025.2": {"tags": ["extra"], "year": "2025"}})
    pl = fi.plan(lib, fi.scan(src), p, o)
    assert [w.meta.get("tags") for w in pl.works] == [None, None]
    assert pl.works[1].meta["year"] == "2025" and pl.works[1].meta["authors"] == ["Kumo Works"]
    go(lib, src, p, o)
    assert titles(lib)["Kumo Works 2025.2"].tags == []

    # the creator a level names is a value like any other: hidden, it waits too
    p = by_creator().model_copy(update={"hidden": ["authors"]})
    assert [w.meta.get("authors") for w in fi.plan(lib, fi.scan(src), p).works] == [None, None]


# ---- moving ------------------------------------------------------------------

def test_a_move_deletes_an_original_only_once_its_entry_is_stored(lib, tmp_path):
    src = manga_tree(tmp_path / "src")
    report = go(lib, src, manga_profile(files="move"))
    assert report.imported == 3 and report.kept == 0
    b = src / "Berserk"
    assert not (b / "Vol. 01").exists()                  # emptied, so gone
    assert not (b / "cover.jpg").exists()
    assert (b / "Vol. 02" / "Ch. 004.7z").is_file()      # never stored, so never deleted
    assert (b / "Thumbs.db").is_file() and src.is_dir()  # not media; and never the root
    assert titles(lib)["Berserk"].chapters[2].pages == 2


def test_a_move_flushes_what_it_stored_before_the_original_goes(lib, tmp_path, monkeypatch):
    src = tmp_path / "src"
    ep = mp4(src / "Show" / "e1.mp4")
    cover = image(src / "Show" / "cover.jpg")
    flushed: list[tuple[str, bool]] = []
    real = fi.media.flush

    def watch(path):
        flushed.append((path.suffix, (cover if path.suffix == ".jpg" else ep).exists()))
        real(path)

    monkeypatch.setattr(fi.media, "flush", watch)
    report = go(lib, src, fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                                     files="move"))
    assert report.imported == 1 and report.kept == 0
    # the cover, then the episode — each while its original was still there
    assert flushed == [(".jpg", True), (".mp4", True)]
    assert not ep.exists() and not cover.exists()


def test_flushing_a_cover_flushes_every_cover_the_title_has(lib, monkeypatch):
    tid = lib.create(fi.DraftIn(meta=fi.TitleDoc().meta.model_copy(update={"title": "T"}))).id
    lib.set_cover(tid, JPEG, "jpg")
    lib.set_cover(tid, JPEG, "jpg", append=True)  # one taking a place while a move ran
    flushed: list[str] = []
    monkeypatch.setattr(fi.media, "flush", lambda path: flushed.append(path.name))
    lib.flush_stored(tid)
    assert len(flushed) == 2


def test_a_move_that_cannot_flush_keeps_the_original(lib, tmp_path, monkeypatch):
    src = tmp_path / "src"
    ep = mp4(src / "Show" / "e1.mp4")

    def fail(path):
        raise OSError(5, "the disk said no")

    monkeypatch.setattr(fi.media, "flush", fail)
    report = go(lib, src, fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                                     files="move"))
    t = titles(lib)["Show"]
    assert report.imported == 1 and report.kept == 1 and ep.is_file()
    assert "the original is kept" in report.failed[0].reason
    # the original stays, so the vault's file must not be the same one
    assert lib.vault.chapter_media_path(t.id, t.chapters[0].id).stat().st_nlink == 1


def test_a_run_reports_its_bytes_as_well_as_its_files(lib, tmp_path):
    """A run of films would sit on one percent for a whole film: progress also
    counts the bytes stored, and names the file it is on."""
    src = creator_tree(tmp_path / "src")
    size = sum(f.stat().st_size for f in src.rglob("*.mp4"))
    calls = []
    go(lib, src, by_creator(), progress=lambda *a: calls.append(a))
    assert calls[0] == (0, 4, "", 0, size)
    assert calls[-1][:2] == (4, 4) and calls[-1][3:] == (size, size) and calls[-1][2].endswith(".mp4")
    assert [c[3] for c in calls] == sorted(c[3] for c in calls)


def test_stop_puts_the_run_down_between_entries(lib, tmp_path):
    stop = threading.Event()
    stop.set()
    report = go(lib, creator_tree(tmp_path / "src"), by_creator(), stop=stop)
    assert report.stopped and report.imported == 0 and listed(lib) == []


# ---- profiles and the API ----------------------------------------------------

def test_profiles_travel_with_the_library(lib):
    saved = fi.ProfileStore(lib.vault).save([by_creator().model_copy(update={"hidden": ["studio"]})])
    again = fi.ProfileStore(lib.vault).profiles()
    assert [p.id for p in again] == [saved[0].id] and again[0].workTitle == "{creator} {folder}"
    assert again[0].hidden == ["studio"]
    assert (lib.root / fi.DOC).is_file()


def test_scan_plan_and_run_through_the_api(tmp_path):
    lib = Library(tmp_path / "lib")
    src = creator_tree(tmp_path / "src")
    with TestClient(create_app(lib)) as c:
        sc = c.post("/api/import/scan", json={"root": str(src)}).json()
        assert sc["levels"][1]["names"] == ["vidhub @kumo Kumo Works"] and sc["counts"]["video"] == 4
        body = {"scanId": sc["scanId"], "profile": by_creator().model_dump()}
        assert c.post("/api/import/plan", json=body).json()["entries"] == 4
        report = c.post("/api/import/run", json=body).json()
        assert report["imported"] == 4
        assert c.get("/api/import/runs").json()[0]["imported"] == 4
        # the library itself is never a folder to import
        assert c.post("/api/import/scan", json={"root": str(lib.root)}).status_code == 422
        bad = {**body, "profile": {"levels": [{"role": "work"}, {"role": "work"}]}}
        assert c.post("/api/import/plan", json=bad).status_code == 422
    lib.close()


def test_a_paused_import_is_carried_on_where_it_stopped(tmp_path, monkeypatch):
    """Pause puts the run down between two entries and remembers it on this
    machine, so it outlives a restart; carrying it on stores the rest, counts on
    from where it stopped, and stores nothing twice."""
    from app.routers import imports

    lib = Library(tmp_path / "lib")
    src = creator_tree(tmp_path / "src")
    real, stored = fi._store, []
    monkeypatch.setattr(fi, "_store", lambda *a, **kw: (real(*a, **kw), stored.append(1),
                                                        len(stored) == 1 and imports.pause()))
    with TestClient(create_app(lib)) as c:
        sc = c.post("/api/import/scan", json={"root": str(src)}).json()
        report = c.post("/api/import/run", json={"scanId": sc["scanId"], "profile": by_creator().model_dump()}).json()
        assert report["paused"] and report["stopped"] and report["imported"] == 1
        held = c.get("/api/import/paused").json()
        assert [(p["root"], p["done"], p["total"]) for p in held] == [(str(src), 1, 4)]
        assert c.post("/api/import/pause").status_code == 409  # nothing is running
    with TestClient(create_app(lib)) as c2:
        held = c2.get("/api/import/paused").json()
        report = c2.post(f"/api/import/paused/{held[0]['id']}/resume").json()
        assert (report["imported"], report["skipped"], report["paused"]) == (3, 1, False)
        assert (imports.PASS["done"], imports.PASS["total"]) == (4, 4)  # counted on from 1 of 4
        assert c2.get("/api/import/paused").json() == []
    assert [len(t.chapters) for t in listed(lib)] == [2, 2]
    lib.close()


def test_a_paused_import_is_kept_in_its_own_vault_and_can_be_forgotten(tmp_path):
    from app.routers import imports

    lib = Library(tmp_path / "lib")
    other = Library(tmp_path / "other")
    src = creator_tree(tmp_path / "src")
    imports._keep_paused(lib, lambda rows: [imports.PausedImport(id="here", root=str(src), profile=by_creator())])
    assert (tmp_path / "lib" / ".longbox" / "state.json").is_file()
    with TestClient(create_app(other)) as c:
        assert c.get("/api/import/paused").json() == []  # another vault's is not this one's
    with TestClient(create_app(lib)) as c:
        assert [p["id"] for p in c.get("/api/import/paused").json()] == ["here"]
        assert c.delete("/api/import/paused/here").status_code == 204
        assert c.get("/api/import/paused").json() == []
    other.close()
    lib.close()


def test_a_run_imports_what_is_in_the_folder_now(tmp_path):
    """Files added after the folder was chosen are part of the run: it reads the
    folder again rather than trusting the preview's reading."""
    lib = Library(tmp_path / "lib")
    src = creator_tree(tmp_path / "src")
    with TestClient(create_app(lib)) as c:
        sc = c.post("/api/import/scan", json={"root": str(src)}).json()
        body = {"scanId": sc["scanId"], "profile": by_creator().model_dump()}
        mp4(src / "vidhub @kumo Kumo Works" / "2025.2" / "zzz late.mp4", b"" * 50)
        assert c.post("/api/import/run", json=body).json()["imported"] == 5
        assert c.post("/api/import/plan", json=body).json()["entries"] == 0  # the new reading is kept
    lib.close()


# ---- what the review of the first cut found ----------------------------------

def test_the_scan_asks_the_disk_about_a_folder_only_when_it_could_be_the_library(lib, tmp_path, monkeypatch):
    for i in range(5):
        mp4(tmp_path / "src" / f"Show {i}" / "e1.mp4")
    asked: list[str] = []
    real = os.stat

    def counting(path, *a, **k):
        asked.append(os.path.basename(str(path)))
        return real(path, *a, **k)

    monkeypatch.setattr(fi.os, "stat", counting)
    fi.scan(tmp_path / "src", skip=lib.root)
    monkeypatch.undo()
    assert not any(n.startswith("Show") for n in asked)


@pytest.mark.skipif(os.name != "nt", reason="a directory junction is a Windows thing")
def test_a_junction_is_never_followed_into_the_library(lib, tmp_path):
    """A junction reads as a plain folder. Followed into the vault, a move would
    have imported the library's own media — and deleted it."""
    import _winapi
    src = tmp_path / "src"
    mp4(src / "Show" / "e.mp4")
    out = lib.create(DraftIn(meta=TitleMeta(title="Kept"), chapters=[ChapterRow(id="c1", num="1")]))
    lib.attach_chapter_media(out.id, num="1", lang="", group="", src=mp4(tmp_path / "k.mp4"),
                             sidecar={"filename": "k.mp4"})
    _winapi.CreateJunction(str(lib.root), str(src / "Library"))
    s = fi.scan(src)
    assert any("not followed" in x for x in s.skipped)
    report = fi.run(lib, s, fi.Profile(anchor="media", levels=[fi.Level(role="collection")], files="move"))
    assert report.imported == 1
    assert lib.vault.chapter_media_path(out.id, "c1") is not None


def test_the_library_is_never_a_source_whatever_the_path_says(lib, tmp_path):
    out = lib.create(DraftIn(meta=TitleMeta(title="Kept")))
    inside = mp4(lib.root / "stray" / "x.mp4")
    with pytest.raises(ValueError):
        lib.import_entry(out.id, [inside], num="1", lang="", group="", title="", section="", date="",
                         sidecar={}, filename="x.mp4", link=True, replace=False)
    assert inside.is_file()


def test_a_read_only_original_is_copied_not_linked(lib, tmp_path):
    src = tmp_path / "src"
    ep = mp4(src / "Show" / "e1.mp4")
    os.chmod(ep, stat.S_IREAD)
    try:
        report = go(lib, src, fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                                         files="move"))
        t = titles(lib)["Show"]
        stored = lib.vault.chapter_media_path(t.id, t.chapters[0].id)
        assert report.imported == 1 and stored.stat().st_nlink == 1
        assert os.access(stored, os.W_OK)  # the vault can still rewrite it atomically
    finally:
        if ep.exists():
            os.chmod(ep, stat.S_IWRITE | stat.S_IREAD)


def test_a_move_whose_original_stays_leaves_the_vault_its_own_file(lib, tmp_path, monkeypatch):
    src = tmp_path / "src"
    mp4(src / "Show" / "e1.mp4")
    monkeypatch.setattr(fi, "_drop", lambda path: False)  # Explorer holding the file
    report = go(lib, src, fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                                     files="move"))
    t = titles(lib)["Show"]
    assert report.kept == 1
    assert lib.vault.chapter_media_path(t.id, t.chapters[0].id).stat().st_nlink == 1


def test_one_file_that_fails_does_not_stop_the_run(lib, tmp_path, monkeypatch):
    src = creator_tree(tmp_path / "src")
    real = Library.import_entry

    def flaky(self, tid, sources, **kw):
        if sources[0].name == "step.mp4":
            raise RuntimeError("the disk said no")
        return real(self, tid, sources, **kw)

    monkeypatch.setattr(Library, "import_entry", flaky)
    report = go(lib, src, by_creator())
    assert report.imported == 3 and [f.reason for f in report.failed] == ["the disk said no"]


def test_old_file_dates_neither_break_the_plan_nor_the_pages(lib, tmp_path):
    src = tmp_path / "src"
    for i in (1, 2):
        os.utime(image(src / "Book" / "Ch 1" / f"{i}.jpg"), (86400, 86400))  # 1970: no zip can say it
    old = mp4(src / "Book" / "x.mp4")
    try:
        os.utime(old, (-86400 * 400, -86400 * 400))  # before 1970
    except OSError:
        pass  # a filesystem that cannot hold it cannot hand it to the plan either
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")])
    pl = fi.plan(lib, fi.scan(src), p)
    assert {e.kind for e in pl.works[0].entries} == {"images", "video"}
    assert go(lib, src, p).imported == 2


def test_two_files_never_take_turns_at_one_entry(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "Show" / "Ep 1.mp4", b"\x01" * 10)
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                   numbering="name", numPattern="Ep {n}", entryExists="replace")
    go(lib, src, p)
    mp4(src / "Show" / "Ep 1 v2.mp4", b"\x02" * 20)
    pl = fi.plan(lib, fi.scan(src), p)
    assert sorted((e.path, e.state) for e in pl.works[0].entries) == [
        ("Show/Ep 1 v2.mp4", "conflict"), ("Show/Ep 1.mp4", "exists")]
    assert go(lib, src, p).replaced == 0 and go(lib, src, p).replaced == 0


def test_a_file_that_changed_is_its_entry_changed_not_a_new_one(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "Show" / "a.mp4", b"\x01" * 10)
    mp4(src / "Show" / "b.mp4", b"\x02" * 10)
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")])
    go(lib, src, p)
    mp4(src / "Show" / "a.mp4", b"\x03" * 99)  # re-encoded in place
    e = fi.plan(lib, fi.scan(src), p).works[0].entries[0]
    assert (e.num, e.state) == ("1", "exists") and "changed" in e.reason
    report = go(lib, src, p.model_copy(update={"entryExists": "replace"}))
    assert report.replaced == 1 and report.imported == 0
    assert [c.num for c in titles(lib)["Show"].chapters] == ["1", "2"]


def test_a_same_named_file_from_another_folder_never_replaces_an_entry(lib, tmp_path):
    """Two trees whose works land in one title, each with its own `Ep 1.mp4`:
    the second is not "the first one changed", whatever the profile says."""
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")], entryExists="replace")
    mp4(tmp_path / "a" / "Show" / "Ep 1.mp4", b"\x01" * 100)
    go(lib, tmp_path / "a", p)
    t = titles(lib)["Show"]
    first = lib.vault.chapter_media_path(t.id, t.chapters[0].id).read_bytes()

    mp4(tmp_path / "b" / "Show" / "Ep 1.mp4", b"\x02" * 300)
    pl = fi.plan(lib, fi.scan(tmp_path / "b"), p)
    assert [e.state for e in pl.works[0].entries] == ["conflict"]
    report = go(lib, tmp_path / "b", p)
    assert (report.replaced, report.imported) == (0, 0)
    assert lib.vault.chapter_media_path(t.id, t.chapters[0].id).read_bytes() == first

    # the folder it came from, changed, is still that entry changed
    mp4(tmp_path / "a" / "Show" / "Ep 1.mp4", b"\x03" * 200)
    assert go(lib, tmp_path / "a", p).replaced == 1


def test_an_entry_stored_before_a_rule_is_not_doubled(lib, tmp_path):
    out = lib.create(DraftIn(meta=TitleMeta(title="Show"),
                             chapters=[ChapterRow(id="c1", num="1", lang="English")]))
    lib.rules.save([Rule(field="language", match=["English"], action="rename", to="en")])
    mp4(tmp_path / "src" / "Show" / "Ep 1.mp4")
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")], language="English",
                   numbering="name", numPattern="Ep {n}", entryExists="replace")
    go(lib, tmp_path / "src", p)
    assert [(c.id, c.lang, c.dl) for c in lib.get(out.id).chapters] == [("c1", "English", True)]


def test_a_token_nothing_filled_is_never_stored(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "Just A Name" / "batch" / "a.mp4")
    pl = fi.plan(lib, fi.scan(src), by_creator().model_copy(update={"language": "{site}"}))
    assert pl.works[0].meta["tags"] == ["mmd"] and pl.works[0].entries[0].lang == ""
    assert any("{site} is not read" in w for w in pl.works[0].warnings)


def test_a_webp_page_never_hides_a_jpeg_of_the_same_name(lib, tmp_path):
    from PIL import Image
    src = tmp_path / "src"
    (src / "Book" / "Ch 1").mkdir(parents=True)
    Image.new("RGB", (4, 4), (200, 30, 90)).save(src / "Book" / "Ch 1" / "01.webp", "WEBP")
    image(src / "Book" / "Ch 1" / "01.jpg")
    go(lib, src, fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")]))
    assert titles(lib)["Book"].chapters[0].pages == 2


def test_a_title_typed_for_one_work_is_the_owners_own(lib, tmp_path):
    src = creator_tree(tmp_path / "src")
    go(lib, src, by_creator(), fi.Overrides(titles={"vidhub @kumo Kumo Works/2025.1": "Winter"}))
    t = titles(lib)
    assert t["Winter"].provenance["title"].origin == "manual"
    assert t["Kumo Works 2025.2"].provenance["title"].origin == "auto"


def test_running_again_brings_new_metadata_to_works_already_imported(lib, tmp_path):
    src = creator_tree(tmp_path / "src")
    go(lib, src, by_creator())
    again = by_creator().model_copy(update={"meta": {"type": "mmd", "tags": ["{site}", "mmd", "dance"]}})
    go(lib, src, again)
    assert titles(lib)["Kumo Works 2025.1"].tags == ["vidhub", "mmd", "dance"]


def test_run_refuses_values_a_field_cannot_hold(tmp_path):
    lib = Library(tmp_path / "lib")
    src = creator_tree(tmp_path / "src")
    with TestClient(create_app(lib)) as c:
        sid = c.post("/api/import/scan", json={"root": str(src)}).json()["scanId"]
        r = c.post("/api/import/run", json={"scanId": sid, "profile": by_creator().model_dump(),
                                            "overrides": {"meta": {"x": {"title": "no"}}}})
        assert r.status_code == 422
    lib.close()


# ---- entries with no number at all -------------------------------------------

def test_entries_can_be_their_file_names_with_no_number(lib, tmp_path):
    """The label of an entry typed by hand is its whole name; an import can do
    the same, and the work keeps the order the files were found in."""
    src = creator_tree(tmp_path / "src")
    p = by_creator().model_copy(update={"numbering": "none"})
    pl = fi.plan(lib, fi.scan(src), p)
    assert [(e.num, e.title) for e in pl.works[1].entries] == [("step", ""), ("step ロングver", "")]

    go(lib, src, p)
    t = titles(lib)["Kumo Works 2025.2"]
    assert [(c.num, c.title) for c in t.chapters] == [("step", ""), ("step ロングver", "")]
    assert t.chapterOrder == "manual"
    again = go(lib, src, p)
    assert (again.imported, again.skipped) == (0, 4)


def test_two_files_of_one_name_in_one_work_are_a_conflict_with_no_numbers(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "Show" / "Day 1" / "intro.mp4", b"\x01")
    mp4(src / "Show" / "Day 2" / "intro.mp4", b"\x02")
    p = fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")], numbering="none")
    assert [e.state for e in fi.plan(lib, fi.scan(src), p).works[0].entries] == ["conflict", "conflict"]
    with_part = p.model_copy(update={"entryTitle": "{part} · {file}"})
    assert [e.num for e in fi.plan(lib, fi.scan(src), with_part).works[0].entries] == [
        "Day 1 · intro", "Day 2 · intro"]


# ---- every entry a work of its own -------------------------------------------

def clips_tree(src: Path) -> Path:
    """A folder of loose clips, the thumbnail of one beside it."""
    mp4(src / "Clips" / "beach day.mp4", b"\x01" * 100)
    mp4(src / "Clips" / "night_drive.mp4", b"\x02" * 200)
    archive(src / "Clips" / "storyboard.cbz")
    image(src / "Clips" / "beach day.jpg")
    return src


def clips_profile(**kw) -> fi.Profile:
    return fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")], entryWorks=True,
                      workTitle="{file}", underscores=True, **kw)


def test_every_entry_of_a_folder_can_be_a_work_of_its_own(lib, tmp_path):
    pl = fi.plan(lib, fi.scan(clips_tree(tmp_path / "src")), clips_profile())

    assert [(w.key, w.folder, w.title, len(w.entries)) for w in pl.works] == [
        ("Clips/beach day.mp4", "beach day.mp4", "beach day", 1),
        ("Clips/night_drive.mp4", "night_drive.mp4", "night drive", 1),
        ("Clips/storyboard.cbz", "storyboard.cbz", "storyboard", 1)]
    # the image of the same name is its clip's cover, not something left out
    assert [w.cover for w in pl.works] == ["Clips/beach day.jpg", "", ""]
    assert not any(i.path.endswith("beach day.jpg") for i in pl.ignored)
    # a title typed for one of them, and one switched off, name it by its own path
    o = fi.Overrides(titles={"Clips/night_drive.mp4": "Night Drive (2024)"}, off=["Clips/storyboard.cbz"])
    pl = fi.plan(lib, fi.scan(tmp_path / "src"), clips_profile(), o)
    assert [(w.title, w.action) for w in pl.works] == [
        ("beach day", "new"), ("Night Drive (2024)", "new"), ("storyboard", "off")]


def test_works_of_one_entry_each_are_stored_and_known_again(lib, tmp_path):
    src = clips_tree(tmp_path / "src")
    report = go(lib, src, clips_profile())

    assert (report.imported, report.failed) == (3, [])
    t = titles(lib)
    assert sorted(t) == ["beach day", "night drive", "storyboard"]
    assert [(c.kind, c.origName) for c in t["beach day"].chapters] == [("video", "beach day.mp4")]
    assert t["beach day"].ownCovers and not t["night drive"].ownCovers
    again = go(lib, src, clips_profile())
    assert (again.imported, again.skipped) == (0, 3)
    # a clip changed since: its own folder recorded, so it is replaced, not taken for another's
    mp4(src / "Clips" / "night_drive.mp4", b"	" * 900)
    pl = fi.plan(lib, fi.scan(src), clips_profile(entryExists="replace"))
    assert [e.state for w in pl.works for e in w.entries] == ["exists", "replace", "exists"]


def test_a_profile_that_cuts_every_entry_into_a_work_travels_with_the_library(lib):
    saved = fi.ProfileStore(lib.vault).save([clips_profile(name="Clips")])
    assert fi.ProfileStore(lib.vault).profiles()[0].entryWorks is True
    assert saved[0].entryWorks is True


# ---- what is cut out of names ------------------------------------------------

def test_fragments_are_cut_out_of_names_with_any_text_for_a_star(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "Clips" / "Kumo Works - beach day (1080p) [HEVC].mp4")
    mp4(src / "Clips" / "KUMO WORKS - night_drive 【4K】.mp4")
    mp4(src / "Clips" / "(720p).mp4")  # nothing would be left: kept whole
    pl = fi.plan(lib, fi.scan(src), clips_profile(remove=["Kumo Works", "(*p)", "[*]", "【*】"]))
    # the prefix's own separator goes with it; case does not matter
    assert [w.title for w in pl.works] == ["(720p)", "beach day", "night drive"]
    assert [w.entries[0].title for w in pl.works] == ["(720p)", "beach day", "night drive"]


def test_a_work_titled_from_its_folder_is_cut_as_well(lib, tmp_path):
    src = tmp_path / "src"
    mp4(src / "[Erai] Lantern Witch" / "05.mp4")
    pl = fi.plan(lib, fi.scan(src), fi.Profile(levels=[fi.Level(role="collection"), fi.Level(role="work")],
                                               remove=["[*]"]))
    assert pl.works[0].title == "Lantern Witch"


def test_a_profile_that_dropped_tags_now_cuts_them(lib):
    old = fi.Profile.model_validate({"name": "old", "dropTags": True, "remove": ["(*)"]})
    assert old.remove == ["(*)", "[*]"]
    assert fi.Profile.model_validate({"dropTags": False}).remove == []
    with pytest.raises(fi.InvalidProfile):
        fi.check(fi.Profile(remove=[" * "]))


# ---- a move onto the vault's own volume ----------------------------------------

def _sides(lib, title):
    t = titles(lib)[title]
    return [lib.vault.chapter_sidecar(t.id, c.id) for c in t.chapters]


def test_a_move_onto_the_vaults_volume_links_and_reads_nothing(lib, tmp_path):
    src = clips_tree(tmp_path / "src")
    report = go(lib, src, clips_profile(files="move"))

    assert (report.imported, report.inPlace, report.copied, report.copiedWhy) == (3, 3, 0, "")
    # none of a linked file was read: its digest is left to Health
    assert all("sha256" not in side for side in _sides(lib, "beach day"))
    assert not (src / "Clips" / "beach day.mp4").exists()


def test_a_copy_reads_what_it_writes_and_a_move_says_why_it_copied(lib, tmp_path, monkeypatch):
    src = clips_tree(tmp_path / "src")
    report = go(lib, src, clips_profile())
    assert (report.inPlace, report.copied) == (0, 0)  # a copy was asked for
    assert all(side.get("sha256") for side in _sides(lib, "beach day"))

    def refused(a, b):
        raise OSError(1, "the drive refuses links")
    monkeypatch.setattr("app.library.service.os.link", refused)
    other = clips_tree(tmp_path / "src2")
    for f in (other / "Clips").iterdir():
        f.rename(f.with_name("again " + f.name))
    report = go(lib, other, clips_profile(files="move"))
    assert (report.inPlace, report.copied) == (0, 3)
    assert report.copiedWhy == "no hard link: the drive refuses links"
    assert all(side.get("sha256") for side in _sides(lib, "again beach day"))


# ---- the library's downloads folder is a source ---------------------------------

def test_the_librarys_downloads_folder_can_be_imported_and_keeps_where_each_file_came_from(lib, tmp_path):
    """The one place inside the vault an import may read: it holds none of the
    library's media, only what the browser downloaded with nothing armed."""
    got = tmp_path / "got.mp4"
    mp4(got)
    lib.loose.take(got, "Beach day.mp4", "https://x.site/beach.mp4", "https://x.site/watch/1")
    folder = lib.loose.folder
    assert not lib.loose.in_library(folder)

    report = go(lib, folder, fi.Profile(levels=[fi.Level(role="work")], entryWorks=True,
                                         workTitle="{file}", files="move"))
    assert (report.imported, report.inPlace) == (1, 1)
    assert not (folder / "Beach day.mp4").exists()  # moved: it left the downloads
    [side] = _sides(lib, "Beach day")
    assert (side["pageUrl"], side["fileUrl"]) == ("https://x.site/watch/1", "https://x.site/beach.mp4")


def test_the_rest_of_the_library_is_still_never_a_source(lib, tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app

    out = lib.create(DraftIn(meta=TitleMeta(title="Kept")))
    shelf = lib.vault.root / "stray"
    mp4(shelf / "x.mp4")
    assert lib.loose.in_library(shelf) and lib.loose.in_library(lib.vault.root)
    with pytest.raises(ValueError):
        lib.import_entry(out.id, [shelf / "x.mp4"], num="1", lang="", group="", title="", section="",
                         date="", sidecar={}, filename="x.mp4", link=True, replace=False)
    with TestClient(create_app(lib)) as c:
        assert c.post("/api/import/scan", json={"root": str(shelf)}).status_code == 422
        lib.loose.folder.mkdir()
        assert c.post("/api/import/scan", json={"root": str(lib.loose.folder)}).status_code == 200


def test_a_link_standing_at_downloads_that_leads_into_the_library_is_not_the_downloads_folder(lib, tmp_path):
    """A junction (or a symbolic link) named downloads that leads to a shelf
    would make the library's own media look like downloads, and a move would
    delete them."""
    shelf = lib.vault.root / "manga"
    shelf.mkdir()
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(shelf), str(lib.loose.folder))
    else:
        os.symlink(shelf, lib.loose.folder, target_is_directory=True)
    assert lib.loose.in_library(lib.loose.folder)
