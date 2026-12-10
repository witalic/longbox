"""What Activity remembers: downloads that ended, jobs that ran, imports' reports."""
from __future__ import annotations

import base64
import io
import json
import zipfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.library import history
from app.library.copies import CopyJob
from app.library.service import Library
from app.main import create_app
from app.passes import _pass
from app.routers import downloads as downloads_router
from app.settings import get_settings


@pytest.fixture(autouse=True)
def _clean_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def lib(tmp_path):
    library = Library(tmp_path / "lib")
    yield library
    library.close()


@pytest.fixture
def client(lib):
    with TestClient(create_app(lib)) as c:
        c.post("/api/titles", json={
            "meta": {"title": "Berserk"},
            "chapters": [{"id": "b-5-en", "num": "5", "lang": "EN", "group": ""}],
        })
        yield c


def make_zip(tmp_path, name="dl.zip"):
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("p1.jpg", b"img")
    return path


def begin(c, *, armed=True, name="dl.zip"):
    if armed:
        c.post("/api/downloads/arm", json={"titleId": "berserk", "num": "5", "lang": "EN"})
    return c.post("/api/downloads/start", json={
        "filename": name, "fileUrl": "https://cdn.site/f.zip", "pageUrl": "https://www.site/title/berserk"}).json()


def past(c):
    return c.get("/api/history/downloads").json()


# ---- downloads ----

def test_a_stored_download_is_remembered_with_where_it_went_and_where_it_came_from(client, tmp_path):
    src = make_zip(tmp_path)
    size = src.stat().st_size
    item = begin(client)
    client.post(f"/api/downloads/{item['id']}/complete", json={"path": str(src)})
    [row] = past(client)
    assert (row["state"], row["titleId"], row["title"], row["num"], row["lang"]) == \
        ("done", "berserk", "Berserk", "5", "EN")
    assert (row["file"], row["site"], row["pageUrl"], row["size"]) == \
        ("dl.zip", "site", "https://www.site/title/berserk", size)


def test_one_nobody_armed_is_remembered_by_its_file(client, tmp_path):
    item = begin(client, armed=False, name="extra.srt")
    src = tmp_path / "t.part"
    src.write_text("1")
    client.post(f"/api/downloads/{item['id']}/complete", json={"path": str(src)})
    [row] = past(client)
    assert (row["state"], row["titleId"], row["file"]) == ("done", "", "extra.srt")


def test_a_failed_one_says_why_and_a_stopped_one_is_not_a_failure(client):
    lost = begin(client)
    client.post(f"/api/downloads/{lost['id']}/failed", json={"reason": "interrupted"})
    # Stop: the shell cancels the transfer, then the window forgets it — whichever answers first
    first = begin(client)
    client.post(f"/api/downloads/{first['id']}/failed", json={"reason": "cancelled"})
    client.delete(f"/api/downloads/{first['id']}")
    second = begin(client)
    client.post(f"/api/downloads/{second['id']}/progress", json={"received": 500, "total": 2000, "speed": 9})
    client.delete(f"/api/downloads/{second['id']}")
    assert client.post(f"/api/downloads/{second['id']}/failed", json={"reason": "cancelled"}).status_code == 404
    assert [(r["id"], r["state"], r["why"], r["size"]) for r in past(client)] == [
        (second["id"], "stopped", "", 500), (first["id"], "stopped", "", 0), (lost["id"], "failed", "interrupted", 0)]


def test_one_that_was_refused_is_remembered_with_the_reason(client, tmp_path):
    item = begin(client, name="notes.txt")
    src = tmp_path / "notes.txt"
    src.write_text("not an archive")
    assert client.post(f"/api/downloads/{item['id']}/complete", json={"path": str(src)}).status_code == 422
    [row] = past(client)
    assert row["state"] == "failed" and "Kept in the library's downloads" in row["why"]


def test_a_forgotten_failure_is_not_remembered_twice(client):
    item = begin(client)
    client.post(f"/api/downloads/{item['id']}/failed", json={"reason": "interrupted"})
    client.delete(f"/api/downloads/{item['id']}")
    assert len(past(client)) == 1


def test_one_stopped_while_it_is_being_stored_ends_once(client, tmp_path, monkeypatch):
    item = begin(client)
    store = Library.attach_chapter_media

    def stopped_meanwhile(self, *args, **kw):
        client.delete(f"/api/downloads/{item['id']}")
        return store(self, *args, **kw)

    monkeypatch.setattr(Library, "attach_chapter_media", stopped_meanwhile)
    client.post(f"/api/downloads/{item['id']}/complete", json={"path": str(make_zip(tmp_path))})
    assert [(r["id"], r["state"]) for r in past(client)] == [(item["id"], "done")]


def test_one_that_cannot_be_moved_in_is_a_failure_not_a_row_that_never_ends(client, lib, tmp_path, monkeypatch):
    def full(*args):
        raise OSError("no space left")

    monkeypatch.setattr(lib.loose, "take", full)
    item = begin(client, armed=False, name="extra.srt")
    src = tmp_path / "t.part"
    src.write_text("1")
    assert client.post(f"/api/downloads/{item['id']}/complete", json={"path": str(src)}).status_code == 500
    assert client.get("/api/downloads").json()["items"][0]["state"] == "failed"
    [row] = past(client)
    assert row["state"] == "failed" and "no space left" in row["why"]


def test_a_pause_is_not_time_spent_downloading(client, tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(downloads_router.time, "monotonic", lambda: clock[0])
    item = begin(client)
    clock[0] += 10
    client.post(f"/api/downloads/{item['id']}/interrupted", json={"reason": "paused", "resume": {"path": "p"}})
    clock[0] += 5000
    client.post(f"/api/downloads/{item['id']}/resumed")
    clock[0] += 7
    client.post(f"/api/downloads/{item['id']}/complete", json={"path": str(make_zip(tmp_path))})
    assert past(client)[0]["seconds"] == 17


def test_a_transfer_says_how_fast_it_goes_and_a_stalled_one_says_nothing(client, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(downloads_router.time, "monotonic", lambda: clock[0])
    item = begin(client)
    client.post(f"/api/downloads/{item['id']}/progress", json={"received": 5, "total": 20, "speed": 4096})
    assert client.get("/api/downloads").json()["items"][0]["speed"] == 4096
    clock[0] += downloads_router.STALLED_S + 1
    assert client.get("/api/downloads").json()["items"][0]["speed"] == 0


def test_the_history_outlives_a_restart_and_a_row_can_go(lib, tmp_path):
    with TestClient(create_app(lib)) as c:
        c.post("/api/titles", json={"meta": {"title": "Berserk"}, "chapters": []})
        a, b = begin(c, armed=False), begin(c, armed=False)
        for i in (a, b):
            c.post(f"/api/downloads/{i['id']}/failed", json={"reason": "interrupted"})
    again = Library(tmp_path / "lib")
    with TestClient(create_app(again)) as c:
        assert [r["id"] for r in past(c)] == [b["id"], a["id"]]
        assert c.delete(f"/api/history/downloads/{b['id']}").status_code == 204
        assert [r["id"] for r in past(c)] == [a["id"]]
    again.close()


def test_clearing_takes_what_it_is_told_to(lib):
    old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat(timespec="seconds")

    def fill():
        lib.history.clear("downloads", "all")
        for i, (at, state) in enumerate([(old, "done"), (history.now(), "failed"), (history.now(), "done")]):
            lib.history.add_download(history.Download(id=str(i), at=at, state=state))

    with TestClient(create_app(lib)) as c:
        fill()
        c.delete("/api/history/downloads?what=old")
        assert [r["id"] for r in past(c)] == ["2", "1"]
        fill()
        c.delete("/api/history/downloads?what=failed")
        assert [r["id"] for r in past(c)] == ["2", "0"]
        c.delete("/api/history/downloads")
        assert past(c) == []
        assert c.delete("/api/history/everything").status_code == 422


def test_the_list_is_bounded_and_a_row_it_cannot_read_is_skipped(lib, monkeypatch):
    monkeypatch.setattr(history, "KEEP_DOWNLOADS", 3)
    for i in range(5):
        lib.history.add_download(history.Download(id=str(i), at=history.now(), state="done"))
    assert [r.id for r in lib.history.downloads()] == ["4", "3", "2"]
    path = lib.root / history.DOC
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["downloads"][1] = {"id": "3"}
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert [r.id for r in lib.history.downloads()] == ["4", "2"]


def test_a_history_that_cannot_be_written_fails_nothing(client, lib, tmp_path):
    (lib.root / history.DOC).parent.mkdir(exist_ok=True)
    (lib.root / history.DOC).write_text(json.dumps({"schema": 99}), encoding="utf-8")
    item = begin(client)
    assert client.post(f"/api/downloads/{item['id']}/complete", json={"path": str(make_zip(tmp_path))}).status_code == 200


def test_captured_pages_are_a_download_too(client):
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, "PNG")
    client.post("/api/titles/berserk/chapters/b-5-en/pages/capture", json={
        "pageUrl": "https://site/read/5",
        "images": [{"key": "1.png", "url": "https://site/1.png", "contentType": "image/png",
                    "data": base64.b64encode(buf.getvalue()).decode()}]})
    assert client.post("/api/history/captures", json={
        "titleId": "berserk", "chapterId": "b-5-en", "pages": 1, "size": 900, "pageUrl": "https://site/read/5",
        "seconds": 12}).status_code == 204
    [row] = past(client)
    assert (row["pages"], row["num"], row["site"], row["file"], row["size"]) == (1, "5", "site", "", 900)
    assert client.post("/api/history/captures", json={
        "titleId": "berserk", "chapterId": "nope", "pages": 1}).status_code == 404


# ---- jobs ----

def test_every_job_over_the_library_is_remembered(client):
    client.post("/api/titles", json={"meta": {"title": "Tideline", "tags": ["x"]}, "chapters": []})
    client.post("/api/settings/check")
    client.post("/api/settings/rebuild")
    ran = client.post("/api/metadata/run", json={"actions": [
        {"kind": "rename", "field": "tags", "values": ["x"], "to": "y"}]})
    assert ran.status_code == 200, ran.text
    got = client.get("/api/history/jobs").json()
    assert [(j["key"], j["state"]) for j in got] == [("metadata", "done"), ("rebuild", "done"), ("check", "done")]
    assert all(j["op"] and j["at"] for j in got)


def test_a_job_that_breaks_is_remembered_and_one_refused_is_not(lib):
    with pytest.raises(OSError), _pass(lib, "rebuilding the index", "rebuild"):
        raise OSError("the share went away")
    with pytest.raises(HTTPException), _pass(lib, "importing X", "import"):
        raise HTTPException(status_code=422, detail="no such folder")
    [job] = lib.history.jobs()
    assert (job.key, job.op, job.state, job.outcome) == \
        ("rebuild", "rebuilding the index", "failed", "the share went away")


def test_media_given_by_hand_is_a_job(client, tmp_path):
    client.post("/api/titles/berserk/chapters/import?chapter_id=b-5-en&filename=mine.zip",
                content=make_zip(tmp_path).read_bytes())
    [job] = client.get("/api/history/jobs").json()
    assert (job["key"], job["outcome"]) == ("media", "Berserk · ch. 5: mine.zip")


@pytest.mark.parametrize(("ended", "failing", "expected"), [
    ("made", False, [("done", "Film · 1")]),
    ("stopped", False, [("stopped", "Film · 1")]),
    ("failed", True, [("failed", "Film · 1: no such codec")]),
    ("not needed any more", False, []),
])
def test_a_copy_that_was_made_stopped_or_failed_is_remembered(lib, monkeypatch, ended, failing, expected):
    def work(job):
        if failing:
            job.state, job.error = "failed", "no such codec"
        else:
            lib.copies._forget(job)
        return ended

    monkeypatch.setattr(lib.copies, "work", work)
    lib.copies._held = False  # a vault just made waits for its one-time pass
    lib.copies._jobs["j"] = CopyJob("j", "t", "c", "Film", "1", "0.1.x")
    lib.copies._loop()
    assert [(j.state, j.outcome) for j in lib.history.jobs()] == expected


# ---- imports ----

def test_an_imports_report_says_how_much_and_how_long_and_can_be_cleared(client, tmp_path):
    folder = tmp_path / "shelf" / "Tideline"
    folder.mkdir(parents=True)
    src = make_zip(folder, "ch 1.zip")
    scan = client.post("/api/import/scan", json={"root": str(tmp_path / "shelf")}).json()
    body = {"scanId": scan["scanId"], "profile": {"id": "p", "name": "P", "levels": [{"role": "work"}]}}
    ran = client.post("/api/import/run", json=body)
    assert ran.status_code == 200, ran.text
    report = ran.json()
    assert report["imported"] == 1 and report["bytes"] == src.stat().st_size and report["seconds"] >= 0
    client.delete("/api/history/imports?what=failed")
    client.delete("/api/history/imports?what=old")
    assert len(client.get("/api/import/runs").json()) == 1
    client.delete("/api/history/imports")
    assert client.get("/api/import/runs").json() == []
