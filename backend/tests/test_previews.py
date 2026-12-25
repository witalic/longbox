"""Tile previews (library/previews.py): made ahead of the grid that asks for
them, one at a time, and never by re-reading an original a cached one covers."""
from __future__ import annotations

import sqlite3
import threading
import time
import zipfile
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.library import media, pictures
from app.library.models import DraftIn, TitleMeta
from app.library.previews import TILE_W
from app.library.service import Library
from app.library.vault import APP_DIR, Vault
from app.main import create_app


@pytest.fixture
def lib(tmp_path):
    lib = Library(tmp_path / "lib")
    yield lib
    lib.close()


def _jpeg(size=(900, 1300), color=(180, 40, 40)) -> bytes:
    out = BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG")
    return out.getvalue()


def _zip(path, pages=2):
    with zipfile.ZipFile(path, "w") as z:
        for i in range(pages):
            z.writestr(f"{i + 1:03}.jpg", _jpeg(color=(40 * i, 90, 120)))
    return path


def _thumbs(lib: Library) -> list[str]:
    d = lib.vault.root / APP_DIR / "cache" / "thumbs"
    return sorted(p.name for p in d.glob("*.jpg")) if d.is_dir() else []


def _coverless_title(lib: Library, tmp_path, name="Glass Ward") -> tuple[str, str]:
    out = lib.create(DraftIn(meta=TitleMeta(title=name)))
    lib.attach_chapter_media(out.id, num="1", lang="", group="", src=_zip(tmp_path / f"{name}.zip"), sidecar={})
    return out.id, lib.get(out.id).chapters[0].id


def test_a_cached_page_preview_never_opens_its_archive(lib, tmp_path, monkeypatch):
    """A coverless tile shows its first page: once made, serving it again must
    not read the zip — on a spinning network disk that read is the request."""
    tid, cid = _coverless_title(lib, tmp_path)
    made = lib.chapter_page(tid, cid, 0, TILE_W)
    assert made is not None and made[1] == "image/jpeg"

    def no_archive(*_a, **_kw):
        raise AssertionError("the archive was opened for a cached preview")

    monkeypatch.setattr(media, "image_entries", no_archive)
    monkeypatch.setattr(media, "read_entry", no_archive)
    assert lib.chapter_page(tid, cid, 0, TILE_W) == made


def test_a_write_offers_the_tile_its_preview(lib, tmp_path):
    """What a write leaves a tile to show is made behind it, before any grid
    asks — an import of hundreds of titles leaves nothing for the first look."""
    covered = lib.create(DraftIn(meta=TitleMeta(title="Iron Harbor")))
    lib.set_cover(covered.id, _jpeg(), "jpg")
    coverless, _cid = _coverless_title(lib, tmp_path)
    assert _thumbs(lib) == []  # nothing made on the request path of a write

    lib.previews._loop()  # the worker, driven here (conftest)

    made = _thumbs(lib)
    assert any(n.startswith("cover-") and covered.id in n and n.endswith(f"-{TILE_W}.jpg") for n in made)
    assert any(n.startswith("page-") and coverless in n for n in made)
    # …and the grid's own request is now a hit: the same files, nothing new
    lib.cover_thumb(covered.id, TILE_W)
    assert _thumbs(lib) == made


def test_previews_are_made_one_at_a_time(lib, monkeypatch):
    """Forty tiles asking at once must not become forty reads of forty
    originals at once — the disk seeks between them and every tile waits."""
    ids = []
    for i in range(6):
        t = lib.create(DraftIn(meta=TitleMeta(title=f"Title {i}")))
        lib.set_cover(t.id, _jpeg(color=(i * 30, 20, 20)), "jpg")
        ids.append(t.id)
    running, peak, guard = 0, 0, threading.Lock()
    real = media.thumbnail

    def slow_thumbnail(data, width, cap=None):
        nonlocal running, peak
        with guard:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        try:
            return real(data, width, cap)
        finally:
            with guard:
                running -= 1

    monkeypatch.setattr(media, "thumbnail", slow_thumbnail)
    out: dict[str, tuple[bytes, str] | None] = {}
    threads = [threading.Thread(target=lambda tid=tid: out.__setitem__(tid, lib.cover_thumb(tid, 300)))
               for tid in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert peak == 1
    assert all(out[tid] and out[tid][1] == "image/jpeg" for tid in ids)


def test_a_tile_asked_for_twice_at_once_is_made_once(lib, monkeypatch):
    t = lib.create(DraftIn(meta=TitleMeta(title="Paper Moons")))
    lib.set_cover(t.id, _jpeg(), "jpg")
    calls = []
    real = media.thumbnail

    def counted(data, width, cap=None):
        calls.append(width)
        time.sleep(0.05)
        return real(data, width, cap)

    monkeypatch.setattr(media, "thumbnail", counted)
    threads = [threading.Thread(target=lambda: lib.cover_thumb(t.id, 200)) for _ in range(3)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=10)
    assert calls == [200]


@pytest.mark.previews
def test_content_stored_before_is_given_its_previews_once(lib, tmp_path):
    """A vault filled before writes made previews gets them in one pass after
    the launch's verification, and the vault remembers it was done."""
    covered = lib.create(DraftIn(meta=TitleMeta(title="Hollow Crown")))
    lib.set_cover(covered.id, _jpeg(), "jpg")
    coverless, _cid = _coverless_title(lib, tmp_path)
    lib.create(DraftIn(meta=TitleMeta(title="Saltwind")))  # nothing to show: nothing to make
    assert lib.vault.needs_previews()

    lib.previews.backfill()

    made = _thumbs(lib)
    assert len(made) == 3  # two tiles, and the chapter's card
    assert any(covered.id in n for n in made) and any(n.startswith("card-") and coverless in n for n in made)
    assert not lib.vault.needs_previews()


@pytest.mark.previews
def test_the_pass_reads_nothing_for_previews_already_made(lib, tmp_path, monkeypatch):
    """A library whose previews exist must not have them read back, nor every
    title's folder listed, to find that out: on a network disk that is the
    whole library re-read at launch. The cache is listed once; the keys come
    from the index."""
    covered = lib.create(DraftIn(meta=TitleMeta(title="Hollow Crown")))
    lib.set_cover(covered.id, _jpeg(), "jpg")
    _coverless_title(lib, tmp_path)
    lib.previews.backfill()
    lib.vault._update_vault_meta(tilePreviews=0)  # as if this vault had never had the pass

    touched: list[str] = []
    for name in ("cover_thumb", "chapter_page", "chapter_frames", "_cached"):
        monkeypatch.setattr(lib, name, lambda *a, _n=name, **kw: touched.append(_n))
    monkeypatch.setattr(lib.vault, "cover_paths", lambda *a, **kw: touched.append("cover_paths") or [])

    lib.previews.backfill()

    assert touched == []
    assert not lib.vault.needs_previews()


@pytest.mark.previews
def test_a_pass_cut_short_is_not_marked_done(lib, tmp_path):
    covered = lib.create(DraftIn(meta=TitleMeta(title="Night Shift")))
    lib.set_cover(covered.id, _jpeg(), "jpg")
    lib._closing.set()  # the app closing as the pass starts
    lib.previews.backfill()
    assert lib.vault.needs_previews()


@pytest.mark.parametrize(("size", "cap", "want"), [
    ((4000, 3000), None, (420, 315)),   # a wide cover: width decides
    ((2000, 3000), None, (420, 630)),   # a tall cover
    ((1000, 9000), 1.5, (420, 630)),    # a webtoon strip, cropped from the top
    ((300, 200), None, (300, 200)),     # never enlarged
])
def test_a_large_jpeg_is_previewed_at_the_size_asked(size, cap, want):
    """Decoded at a fraction of its size (Pillow's draft) — and still exactly
    the preview the full decode made."""
    out = media.thumbnail(_jpeg(size), 420, cap)
    assert out is not None
    assert Image.open(BytesIO(out)).size == want


def _no_vault(monkeypatch):
    """A preview served by the version its URL names asks the vault nothing."""
    def asked(*_a, **_kw):
        raise AssertionError("the vault was asked for a preview the URL already names")

    for name in ("cover_path", "cover_paths", "chapter_media_path", "chapter_sidecars", "title_dir"):
        monkeypatch.setattr(Vault, name, asked)


def test_a_made_cover_preview_is_served_by_its_url_version_alone(lib, monkeypatch):
    out = lib.create(DraftIn(meta=TitleMeta(title="Iron Harbor")))
    lib.set_cover(out.id, _jpeg(), "jpg")
    lib.set_cover(out.id, _jpeg(color=(20, 20, 220)), "jpg", append=True)
    urls = lib.get(out.id).covers
    first, second = (parse_qs(urlsplit(u).query)["v"][0] for u in urls)
    made = [lib.cover_thumb(out.id, TILE_W, slot) for slot in (0, 1)]
    assert made[0] != made[1]
    _no_vault(monkeypatch)
    assert lib.cover_thumb(out.id, TILE_W, 0, first) == made[0]
    assert lib.cover_thumb(out.id, TILE_W, 1, second) == made[1]  # each slot its own file


def test_a_version_that_is_not_one_goes_the_long_way(lib, monkeypatch):
    out = lib.create(DraftIn(meta=TitleMeta(title="Iron Harbor")))
    lib.set_cover(out.id, _jpeg(), "jpg")
    made = lib.cover_thumb(out.id, TILE_W)
    asked: list[int] = []
    real = Vault.cover_path
    monkeypatch.setattr(Vault, "cover_path",
                        lambda self, tid, slot=0: (asked.append(slot), real(self, tid, slot))[1])
    for v in ("../../escape", "1.2.jpg/..", "0.0.jpg"):  # malformed, or never written
        assert lib.cover_thumb(out.id, TILE_W, 0, v) == made
    assert asked == [0, 0, 0]


def test_a_made_page_preview_is_served_by_its_url_version_alone(lib, tmp_path, monkeypatch):
    tid, cid = _coverless_title(lib, tmp_path)
    v = lib.get(tid).chapters[0].v
    made = lib.chapter_page(tid, cid, 0, TILE_W)
    _no_vault(monkeypatch)
    assert lib.chapter_page(tid, cid, 0, TILE_W, None, v) == made


# ---- the one picture an entry's card wears (library/pictures.py)

RED, GREEN, BLUE = (200, 30, 30), (30, 170, 30), (30, 30, 200)


def _chapter(lib: Library, tmp_path, pages: list[bytes], name="Moss Street", num="1", ext="jpg") -> tuple[str, str]:
    """A chapter of these pages, in a title of its own."""
    src = tmp_path / f"{name}-{num}.zip"
    with zipfile.ZipFile(src, "w") as z:
        for i, data in enumerate(pages):
            z.writestr(f"{i + 1:03}.{ext}", data)
    tid = lib.create(DraftIn(meta=TitleMeta(title=name))).id
    lib.attach_chapter_media(tid, num=num, lang="", group="", src=src, sidecar={})
    return tid, lib.get(tid).chapters[0].id


def _near(pixel, color) -> bool:
    return all(abs(a - b) < 25 for a, b in zip(pixel, color))


def test_a_chapters_card_is_one_picture_of_three_pages_side_by_side(lib, tmp_path):
    tid, cid = _chapter(lib, tmp_path, [_jpeg(color=c) for c in (RED, GREEN, BLUE)])
    data, ct = lib.previews.picture(tid, cid)
    img = Image.open(BytesIO(data))
    assert ct == "image/jpeg" and img.size == pictures.CARD
    w, h = img.size
    assert [_near(img.getpixel((round(w * x), h // 2)), c) for x, c in ((1 / 6, RED), (1 / 2, GREEN), (5 / 6, BLUE))] == [True] * 3


def test_a_wide_first_page_is_the_card_whole_and_a_strip_shows_its_top(lib, tmp_path):
    wide, wcid = _chapter(lib, tmp_path, [_jpeg((1600, 900), RED), _jpeg(color=GREEN)], "Spread")
    img = Image.open(BytesIO(lib.previews.picture(wide, wcid)[0]))
    assert all(_near(img.getpixel((x, 200)), RED) for x in (20, 400, 780))
    strip = Image.new("RGB", (800, 9000), BLUE)
    strip.paste(GREEN, (0, 0, 800, 1200))
    out = BytesIO()
    strip.save(out, "JPEG")
    tid, cid = _chapter(lib, tmp_path, [out.getvalue()], "Strip")
    img = Image.open(BytesIO(lib.previews.picture(tid, cid)[0]))
    assert _near(img.getpixel((400, 10)), GREEN) and _near(img.getpixel((400, 440)), GREEN)


def test_a_card_opens_its_archive_once_and_then_never(lib, tmp_path, monkeypatch):
    """A card that asked for every page by itself cost a read of the archive for
    each: on a spinning disk, that is what a feed waited for."""
    tid, cid = _chapter(lib, tmp_path, [_jpeg() for _ in range(8)])
    v = lib.get(tid).chapters[0].v
    opened = []
    real = zipfile.ZipFile

    class Counted(real):
        def __init__(self, file, *a, **kw):
            opened.append(file)
            super().__init__(file, *a, **kw)
    monkeypatch.setattr(zipfile, "ZipFile", Counted)
    made = lib.previews.picture(tid, cid, v)
    assert len(opened) == 1
    _no_vault(monkeypatch)
    assert lib.previews.picture(tid, cid, v) == made
    assert len(opened) == 1


def test_a_write_makes_the_pictures_of_its_entries_and_only_of_what_changed(lib, tmp_path, monkeypatch):
    tid, cid = _chapter(lib, tmp_path, [_jpeg() for _ in range(3)])
    lib.previews._loop()
    assert set(lib.index.looks(tid)) == {(tid, cid)}
    asked = []
    real = pictures.read
    monkeypatch.setattr(pictures, "read", lambda path, seed: (asked.append(seed), real(path, seed))[1])
    more = tmp_path / "more.zip"
    lib.attach_chapter_media(tid, num="2", lang="", group="", src=_zip(more), sidecar={})
    lib.previews._loop()
    assert len(asked) == 1 and len(lib.index.looks(tid)) == 2  # the second chapter's alone
    was = lib.index.looks(tid)[(tid, cid)]
    assert lib.delete_chapter_pages(tid, cid, [0])
    lib.previews._loop()
    assert len(asked) == 2 and lib.index.looks(tid)[(tid, cid)] != was  # its pages changed: another picture
    lib.delete(tid)
    assert lib.index.looks() == {}


def test_a_chapter_nothing_decodes_is_not_tried_again_until_it_changes(lib, tmp_path, monkeypatch):
    tid, cid = _chapter(lib, tmp_path, [b"not a picture", b"nor this"])
    lib.previews._loop()
    assert set(lib.index.looks(tid)) == {(tid, cid)}
    monkeypatch.setattr(pictures, "read", lambda *_a: pytest.fail("tried again"))
    lib.previews.offer(tid)
    lib.previews._loop()


def test_the_background_keeps_off_the_disk_while_the_window_reads(lib, tmp_path):
    tid, _cid = _chapter(lib, tmp_path, [_jpeg()])
    lib.previews.aside(0.4)
    started = time.monotonic()
    lib.previews._loop()
    assert time.monotonic() - started >= 0.35
    assert lib.index.looks(tid)


@pytest.mark.previews
def test_a_pass_cut_short_goes_on_where_it_stopped(lib, tmp_path, monkeypatch):
    for i in range(5):
        _chapter(lib, tmp_path, [_jpeg()], f"Work {i}")
    real, done = pictures.read, []

    def some(path, seed):
        done.append(seed)
        if len(done) == 2:
            lib._closing.set()  # the app closes as the second is made
        return real(path, seed)
    monkeypatch.setattr(pictures, "read", some)
    lib.previews.backfill()
    assert lib.vault.needs_previews() and len(lib.index.looks()) == 2
    lib._closing.clear()
    assert lib.previews.owed() and lib.previews.state["running"]
    lib.previews.backfill()
    assert len(done) == 5 and len(set(done)) == 5  # each once
    assert not lib.previews.owed() and lib.previews.state == {
        "running": False, "paused": False, "done": 5, "total": 5}  # how far it is, the two made before among it


@pytest.mark.previews
def test_an_index_begun_again_learns_what_is_made_without_the_archives(lib, tmp_path, monkeypatch):
    _chapter(lib, tmp_path, [_jpeg()])
    lib.previews.backfill()
    for tid in lib.index.ids():  # an index.db deleted by hand, filled again off the vault
        lib.index.remove(tid)
    lib.sync()
    assert not lib.vault.needs_previews() and lib.previews.owed()
    monkeypatch.setattr(pictures, "read", lambda *_a: pytest.fail("an archive was read again"))
    lib.previews.backfill()
    assert len(lib.index.looks()) == 1


@pytest.mark.previews
def test_the_pass_clears_what_cards_asked_for_before(lib, tmp_path):
    tid, cid = _chapter(lib, tmp_path, [_jpeg() for _ in range(4)])
    for i, w in ((0, 960), (1, 400), (2, 400), (0, 280)):
        lib.chapter_page(tid, cid, i, w, 1.5)
    lib.previews.backfill()
    left = _thumbs(lib)
    assert not any("-960-" in n or "-400-" in n for n in left)
    assert any("-280-c1.5-0" in n for n in left)  # the title page's own


def test_a_tiny_picture_is_tiny():
    data = pictures.tiny(_jpeg((1600, 900), GREEN))
    assert 0 < len(data) < 400
    assert Image.open(BytesIO(data)).size == pictures.TINY
    assert pictures.tiny(b"nothing of the kind") == b""


# ---- a title's files let go of, what is damaged, what is owed

def _worker(lib: Library) -> threading.Thread:
    """The worker on a thread of its own, as the app runs it (conftest keeps it off)."""
    thread = threading.Thread(target=lib.previews._loop)
    thread.start()
    return thread


def _slow_archives(monkeypatch) -> threading.Event:
    """Every archive held open a while, as on a drive that is slow to answer."""
    opened, real = threading.Event(), media.image_names

    def slow(z):
        opened.set()
        time.sleep(0.3)
        return real(z)
    monkeypatch.setattr(media, "image_names", slow)
    return opened


def _many(lib: Library, tmp_path, chapters=6) -> str:
    tid = lib.create(DraftIn(meta=TitleMeta(title="Wrong Folder", type="manga"))).id
    for n in range(1, chapters + 1):
        lib.attach_chapter_media(tid, num=str(n), lang="", group="", src=_zip(tmp_path / f"w{n}.zip"), sidecar={})
    return tid


def test_a_title_is_deleted_whole_while_its_pictures_are_being_made(lib, tmp_path, monkeypatch):
    """Windows refuses to delete a file that is open: the delete stopped half-way,
    the title gone from the index and most of it still on the disk."""
    tid = _many(lib, tmp_path)
    folder = lib.vault.title_dir(tid)
    opened = _slow_archives(monkeypatch)
    worker = _worker(lib)
    assert opened.wait(5)
    assert lib.delete(tid)
    assert not folder.exists()
    worker.join(10)
    assert not worker.is_alive() and lib.index.looks() == {}


def test_a_title_changes_shelf_while_its_pictures_are_being_made(lib, tmp_path, monkeypatch):
    tid = _many(lib, tmp_path)
    opened = _slow_archives(monkeypatch)
    worker = _worker(lib)
    assert opened.wait(5)
    doc = lib.get(tid)
    draft = DraftIn(meta=TitleMeta(title=doc.title, type="comic"), chapters=lib.index.get(tid)[0].chapters)
    assert lib.commit(tid, draft).type == "comic"
    worker.join(20)
    lib.previews._loop()
    assert len(lib.index.looks(tid)) == 6  # the write that moved it offered them again


def _damaged(path, pages=5, bad=(0,)) -> None:
    """An archive whose pages `bad` fail their checksum."""
    _zip(path, pages)
    raw = bytearray(path.read_bytes())
    with zipfile.ZipFile(path) as z:
        for i in bad:
            info = z.infolist()[i]
            raw[info.header_offset + 30 + len(info.filename) + 40] ^= 0xFF
    path.write_bytes(raw)


def _break(lib: Library, tid: str, cid: str, **how) -> None:
    _damaged(lib.vault.chapter_media_path(tid, cid), **how)


def test_a_damaged_page_is_one_page_fewer_and_a_damaged_chapter_no_picture(lib, tmp_path):
    tid, cid = _chapter(lib, tmp_path, [_jpeg() for _ in range(5)])
    v = lib.get(tid).chapters[0].v
    _break(lib, tid, cid, bad=(0,))
    with TestClient(create_app(lib)) as c:
        got = c.get(f"/api/titles/{tid}/chapters/{cid}/picture", params={"v": v})
        assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg"
        assert "immutable" in got.headers["cache-control"]
        other, ocid = _chapter(lib, tmp_path, [_jpeg() for _ in range(2)], "All Bad")
        _break(lib, other, ocid, pages=2, bad=(0, 1))
        assert c.get(f"/api/titles/{other}/chapters/{ocid}/picture").status_code == 404
        assert c.get(f"/api/titles/{other}/chapters/nothing/picture").status_code == 404
    lib.previews._loop()
    assert lib.index.look(other, ocid)[1] is False  # known, and not tried again
    assert not lib.index.owes_looks()


def test_a_disk_that_did_not_answer_says_nothing_of_the_chapter(lib, tmp_path, monkeypatch):
    tid, cid = _chapter(lib, tmp_path, [_jpeg()])
    real = pictures.read

    def gone(*_a):
        raise OSError("the network name is no longer available")
    monkeypatch.setattr(pictures, "read", gone)
    assert lib.previews.picture(tid, cid) is None
    lib.previews._loop()
    assert lib.index.look(tid, cid) is None and lib.index.owes_looks()
    monkeypatch.setattr(pictures, "read", real)
    assert lib.previews.picture(tid, cid)


@pytest.mark.previews
def test_what_the_app_closed_before_making_is_made_at_the_next_launch(lib, tmp_path):
    _chapter(lib, tmp_path, [_jpeg()])
    lib.previews.backfill()
    assert not lib.previews.owed()
    tid, cid = _chapter(lib, tmp_path, [_jpeg()], "Late")  # offered, and the app closes before its turn
    lib.previews._queue.clear()
    assert lib.previews.owed()
    lib.previews.backfill()
    assert lib.index.look(tid, cid)[1] and not lib.previews.owed()


def test_an_index_that_fails_once_does_not_end_the_worker(lib, tmp_path, monkeypatch):
    first, _ = _chapter(lib, tmp_path, [_jpeg()], "First")
    second, cid = _chapter(lib, tmp_path, [_jpeg()], "Second")
    real = lib.index.looks

    def blink(title_id=None):
        if title_id == first:
            raise sqlite3.OperationalError("disk I/O error")
        return real(title_id)
    monkeypatch.setattr(lib.index, "looks", blink)
    lib.previews._loop()
    assert lib.index.look(second, cid)


@pytest.mark.previews
def test_the_pass_makes_what_a_title_holds_when_its_turn_comes(lib, tmp_path, monkeypatch):
    """The list it starts from may be hours old by then."""
    gone, _ = _chapter(lib, tmp_path, [_jpeg()], "Gone Since")
    tid, cid = _chapter(lib, tmp_path, [_jpeg() for _ in range(3)], "Changed Since")
    real, changed = lib.previews._owing, []

    def later(title_id, made):
        if not changed:
            changed.append(True)
            lib.delete(gone)
            lib.delete_chapter_pages(tid, cid, [0])
        return real(title_id, made)
    monkeypatch.setattr(lib.previews, "_owing", later)
    lib.previews.backfill()
    v = lib.get(tid).chapters[0].v
    assert lib.index.looks() == {(tid, cid): v}
    assert [n for n in _thumbs(lib) if n.startswith("card-")] == [f"card-{v}-{tid}-{cid}-800.jpg"]


def test_the_index_is_told_only_of_what_is_there_at_its_version(lib, tmp_path):
    tid, cid = _chapter(lib, tmp_path, [_jpeg() for _ in range(2)])
    v = lib.get(tid).chapters[0].v
    lib.index.note_looks([(tid, cid, "9.9.9", b"x"), (tid, "nobody", v, b"x"), ("no-title", cid, v, b"x")])
    assert lib.index.looks() == {}
    lib.index.note_looks([(tid, cid, v, b"x")])
    lib.delete_chapter_row(tid, cid)
    assert lib.index.looks() == {}


def test_the_sweep_takes_only_what_the_old_cards_asked_for():
    from app.library.previews import _LEFT_OVER
    from app.library.versions import cache_key
    for tid, cid in (("x-960", "ch-1"), ("400-c1.5-3", "960-c1.5-0"), ("poster-1-960", "ch-960")):
        for w, cap, i in ((420, "", 0), (280, "c1.5", 4), (160, "c1.5", 400), (960, "", 0), (400, "", 12)):
            assert not _LEFT_OVER.fullmatch(cache_key("page", "1.2.3", tid, cid, w, cap, i) + ".jpg")
        for kind, w in (("poster", 420), ("poster", 640), ("sheet", 960), ("cover", 960), ("card", 800)):
            assert not _LEFT_OVER.fullmatch(cache_key(kind, "1.2.3", tid, cid, w) + ".jpg")
        assert _LEFT_OVER.fullmatch(cache_key("page", "1.2.3", tid, cid, 400, "c1.5", 7) + ".jpg")
        assert _LEFT_OVER.fullmatch(cache_key("page", "1.2.3", tid, cid, 960, "c1.5", 0) + ".jpg")
        assert _LEFT_OVER.fullmatch(cache_key("poster", "1.0123456789ab", tid, cid, 960) + ".jpg")


def test_the_window_can_ask_how_far_the_pass_is(lib):
    with TestClient(create_app(lib)) as c:
        assert c.get("/api/settings/library/status").json()["previews"] == {
            "running": False, "paused": False, "done": 0, "total": 0}


@pytest.mark.previews
def test_a_chapter_changed_just_before_closing_is_owed_its_new_picture(lib, tmp_path):
    tid, cid = _chapter(lib, tmp_path, [_jpeg() for _ in range(3)])
    lib.previews.backfill()
    assert not lib.previews.owed()
    lib.delete_chapter_pages(tid, cid, [0])
    lib.previews._queue.clear()  # the app closes before its turn
    assert lib.previews.owed() and lib.index.unmade_looks() == [(tid, 1)]
    lib.previews.backfill()
    assert lib.index.look(tid, cid) == (lib.get(tid).chapters[0].v, True)
    assert not lib.previews.owed() and lib.index.unmade_looks() == []


@pytest.mark.previews
def test_a_title_let_go_of_is_come_back_to_whatever_came_of_the_change(lib, tmp_path):
    """A shelf renamed by a bulk edit, a type change refused: nothing offers the
    title again, and the pass counted it as done."""
    tid, cid = _chapter(lib, tmp_path, [_jpeg()])
    lib.previews._queue.clear()
    lib.previews.release(tid)  # …and the change ended without a write that offers it
    lib.previews.backfill()
    assert lib.index.look(tid, cid) and not lib.vault.needs_previews()


@pytest.mark.previews
def test_the_pass_waits_for_a_title_being_changed(lib, tmp_path):
    tid, cid = _chapter(lib, tmp_path, [_jpeg()])
    other, ocid = _chapter(lib, tmp_path, [_jpeg()], "Other")
    lib.previews._queue.clear()
    held, over = threading.Event(), threading.Event()

    def change():
        with lib.vault.title_lock(tid):
            lib.previews.release(tid)
            held.set()
            over.wait(10)
    changing = threading.Thread(target=change)
    changing.start()
    assert held.wait(5)
    run = threading.Thread(target=lib.previews.backfill)
    run.start()
    deadline = time.monotonic() + 5
    while not lib.previews._noted and time.monotonic() < deadline:
        time.sleep(0.02)
    assert [r[0] for r in lib.previews._noted] == [other]  # the others meanwhile, and no file of this one
    over.set()
    changing.join(5)
    run.join(10)
    assert set(lib.index.looks()) == {(tid, cid), (other, ocid)} and not lib.vault.needs_previews()


@pytest.mark.previews
def test_the_pass_is_held_and_goes_on_and_is_remembered_as_a_job(lib, tmp_path):
    tids = [_chapter(lib, tmp_path, [_jpeg()], name)[0] for name in ("One", "Two", "Three")]
    lib.previews._queue.clear()
    with TestClient(create_app(lib)) as c:
        assert c.post("/api/settings/previews/hold", json={"on": True}).json()["paused"]
        run = threading.Thread(target=lib.previews.backfill)
        run.start()
        time.sleep(0.5)
        state = c.get("/api/settings/library/status").json()["previews"]
        assert state == {"running": True, "paused": True, "done": 0, "total": 3} and lib.index.made_looks() == 0
        c.post("/api/settings/previews/hold", json={"on": False})
        run.join(10)
        assert c.get("/api/settings/library/status").json()["previews"]["running"] is False
    assert {t for t, _ in lib.index.looks()} == set(tids)
    job = lib.history.jobs()[0]
    assert (job.key, job.state, job.outcome) == ("previews", "done", "3 entries")


@pytest.mark.previews
def test_a_pass_carried_on_says_how_far_it_is_and_a_held_one_lets_the_app_close(lib, tmp_path):
    first, _ = _chapter(lib, tmp_path, [_jpeg()], "One")
    _chapter(lib, tmp_path, [_jpeg()], "Two")
    lib.previews._queue.clear()
    lib.previews._owing(first)
    lib.previews._tell()
    lib.previews.hold(True)
    run = threading.Thread(target=lib.previews.backfill)
    run.start()
    time.sleep(0.3)
    assert (lib.previews.state["done"], lib.previews.state["total"]) == (1, 2)
    lib.closing()
    run.join(5)
    assert not run.is_alive() and lib.vault.needs_previews()  # the next launch goes on with it
    assert lib.history.jobs() == []


def test_a_very_large_page_is_not_taken_for_an_attack(monkeypatch, recwarn):
    """Pillow's own limit is a setting of the whole process: ours stands before
    anything is opened, and what is past it twice over is still refused."""
    monkeypatch.setattr(media, "MOST_PIXELS", 5_000)
    page = _jpeg((100, 80))  # past the limit, not twice
    assert media.thumbnail(page, 50) is not None and pictures.card([page]) is not None
    assert media.thumbnail(_jpeg((200, 100)), 50) is None
    monkeypatch.undo()
    recwarn.clear()
    assert media.thumbnail(page, 50) is not None
    assert Image.MAX_IMAGE_PIXELS == media.MOST_PIXELS == 180_000_000 and not recwarn.list


def test_an_archive_damaged_in_its_directory_is_no_picture(tmp_path, monkeypatch):
    src = _zip(tmp_path / "c.zip")
    for error in (NotImplementedError("zip file version 8.1"), OSError(22, "Invalid argument"),
                  zipfile.BadZipFile("bad magic")):
        def broken(*_a, _e=error, **_kw):
            raise _e
        monkeypatch.setattr(zipfile, "ZipFile", broken)
        assert pictures.read(src, "s") == []
    monkeypatch.setattr(zipfile, "ZipFile", lambda *_a, **_kw: (_ for _ in ()).throw(OSError(64, "the network name is gone")))
    with pytest.raises(OSError):
        pictures.read(src, "s")


@pytest.mark.parametrize("size", [(971, 1449), (670, 811), (817, 822), (1303, 1955), (700, 7000), (1, 1), (4001, 3)])
def test_a_page_of_any_size_is_in_the_picture(size):
    """Some sizes put the cut a billionth of a pixel past the page's edge."""
    page = Image.new("RGB", size, RED)
    out = BytesIO()
    page.save(out, "PNG")
    for box in (pictures.CARD, (pictures._span(3, 0)[1], pictures.CARD[1]), pictures.TINY):
        got = pictures._filled(out.getvalue(), box)
        assert got is not None and got.size == box and _near(got.getpixel((box[0] // 2, box[1] // 2)), RED)


@pytest.mark.previews
def test_what_was_wrongly_found_to_have_no_picture_is_looked_at_again_once(lib, tmp_path):
    tid, cid = _chapter(lib, tmp_path, [_jpeg()])
    lib.previews.backfill()
    v = lib.get(tid).chapters[0].v
    lib.index.note_looks([(tid, cid, v, b"")])  # as the beta before noted it
    lib.previews.backfill()
    assert lib.index.look(tid, cid) == (v, False)  # a pass done with: left alone
    lib.vault._update_vault_meta(tilePreviews=2)
    lib.previews.backfill()
    assert lib.index.look(tid, cid) == (v, True) and not lib.vault.needs_previews()


def test_pictures_open_in_the_vaults_own_formats_only():
    """Every kind of page opens, whatever it is called; a format no page is in is
    not even tried, though Pillow reads it."""
    reads = Image.registered_extensions()
    assert {reads[ext] for ext in media.IMAGE_EXTS} == set(media.IMAGE_FORMATS)
    page = Image.new("RGB", (300, 400), BLUE)
    for fmt in (*media.IMAGE_FORMATS, "TIFF", "PPM", "ICO", "TGA"):
        out = BytesIO()
        page.save(out, fmt)
        data, ours = out.getvalue(), fmt in media.IMAGE_FORMATS
        assert Image.open(BytesIO(data)).format == fmt
        assert (media.thumbnail(data, 100) is not None) == ours, fmt
        assert (pictures.card([data]) is not None) == ours, fmt
        assert media.normalize_page(data, "webp")[1] == (".jpg" if ours else "webp"), fmt


def test_pages_that_decode_fill_the_card_unstretched():
    """One bad page of three: the others are cut again for the room they have."""
    page = Image.new("RGB", (900, 1300), BLUE)
    page.paste(RED, (350, 550, 550, 750))  # a square in the middle
    out = BytesIO()
    page.save(out, "JPEG", quality=95)
    img = Image.open(BytesIO(pictures.card([out.getvalue(), b"not a picture", out.getvalue()])))
    assert img.size == pictures.CARD
    row = [x for x in range(398) if _near(img.getpixel((x, 225)), RED)]
    column = [y for y in range(450) if _near(img.getpixel((198, y)), RED)]
    assert abs(len(row) - len(column)) <= 4
