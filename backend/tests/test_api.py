"""Offline API tests via Starlette's TestClient. The vault lives under a pytest
tmp_path, so nothing touches a real library and each test is isolated. The
fixture library is built through the public API (there is no seed module).
"""
from __future__ import annotations

import base64
import json
import os

import pytest
from fastapi.testclient import TestClient

from app.library.service import Library
from app.main import create_app
from app.settings import get_settings


@pytest.fixture(autouse=True)
def _clean_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def draft(**meta) -> dict:
    """A minimal valid draft commit body; meta fields overridable per test."""
    base = {"title": "Untitled"}
    base.update(meta)
    return {"meta": base, "provenance": {}, "chapters": []}


def seed(c: TestClient) -> None:
    """A small library exercising every filter axis, created via the API."""
    c.post("/api/titles", json={
        "meta": {"title": "Berserk", "authors": ["Kentaro Miura"],
                 "type": "manga", "status": "Paused", "year": "1989",
                 "genres": ["Action", "Dark Fantasy"], "tags": ["Revenge"],
                 "flags": {"adult": True, "ai": False, "censored": False},
                 "source": {"domain": "mangadex.org", "url": "https://mangadex.org/title/berserk"}},
        "provenance": {"title": {"origin": "auto", "url": "https://mangadex.org/title/berserk", "recipeVersion": 1}},
        "chapters": [
            {"id": "b-1-en", "num": "1", "title": "The Black Swordsman", "lang": "EN", "group": "dex"},
            {"id": "b-1-ua", "num": "1", "title": "Чорний мечник", "lang": "UA", "group": "ukr"},
        ],
    })
    c.post("/api/titles", json={
        "meta": {"title": "Solo Ascension", "authors": ["Bai Ye"], "type": "manhwa",
                 "status": "Ongoing", "genres": ["Action"], "tags": ["Cultivation"],
                 "source": {"domain": "toonily.example", "url": "https://toonily.example/solo"}},
        "chapters": [{"id": "s-1-en", "num": "1", "lang": "EN", "group": "g"}],
    })
    c.post("/api/titles", json={
        "meta": {"title": "Immortal Ledger", "authors": ["Bai Ye"], "type": "manhua",
                 "status": "Ongoing", "genres": ["Xianxia"], "tags": ["Cultivation"]},
    })
    c.patch("/api/titles/berserk/user", json={"fav": True, "rating": 5, "read": {"b-1-en": "reading"}})
    c.patch("/api/titles/immortal-ledger/user", json={"rating": 3, "read": {}})


@pytest.fixture
def client(tmp_path):
    lib = Library(tmp_path)
    with TestClient(create_app(lib)) as c:
        seed(c)
        yield c
    lib.close()


# ---- health & the wire contract ----

def test_health_is_open_and_never_asks_the_vault(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["sha256"] is None
    assert body["vault"] == "ok" and "titles" not in body  # asked every few seconds: no index query


def test_dto_is_flat_and_composed_from_layers(client):
    t = client.get("/api/titles/berserk").json()
    assert t["authors"] == ["Kentaro Miura"]
    assert t["fav"] is True and t["rating"] == 5              # user layer
    assert t["provenance"]["title"]["origin"] == "auto"       # provenance exposed
    assert t["source"]["domain"] == "mangadex.org"
    chapters = {c["id"]: c for c in t["chapters"]}
    assert chapters["b-1-en"]["read"] == "reading"            # composed read state
    assert chapters["b-1-ua"]["read"] == "unread"
    assert t["unread"] == 2                                   # nothing marked fully read


# ---- create ----

def test_create_slugs_and_uniquifies(client):
    a = client.post("/api/titles", json=draft(title="Dup")).json()
    b = client.post("/api/titles", json=draft(title="Dup")).json()
    assert a["id"] == "dup" and b["id"] == "dup-2"


def test_a_titles_folder_is_its_place_in_the_vault(client, tmp_path):
    """"Show in folder" opens the vault's own copy — after a type change too,
    never the place the title's files were imported from."""
    got = client.get("/api/titles/berserk/folder").json()["path"]
    assert got == os.path.abspath(tmp_path / "manga" / "berserk")
    client.put("/api/titles/berserk", json=draft(title="Berserk", type="manhwa"))
    assert client.get("/api/titles/berserk/folder").json()["path"] == os.path.abspath(tmp_path / "manhwa" / "berserk")
    assert client.get("/api/titles/nope/folder").status_code == 404


def test_create_requires_a_title(client):
    assert client.post("/api/titles", json=draft(title="  ")).status_code == 422


def test_create_transliterates_cyrillic(client):
    t = client.post("/api/titles", json=draft(title="Я Хочу Це")).json()
    assert t["id"] == "ia-khochu-tse"


# ---- commits vs the user layer ----

def test_commit_replaces_meta_and_keeps_user_layer(client):
    body = draft(title="Berserk (Deluxe)", desc="new desc")
    r = client.put("/api/titles/berserk", json=body)
    assert r.status_code == 200
    t = r.json()
    assert t["title"] == "Berserk (Deluxe)" and t["desc"] == "new desc"
    assert t["fav"] is True and t["rating"] == 5   # user layer untouched by the commit
    assert t["chapters"] == []                     # commit is truthful: replaces what the draft holds


def test_commit_unknown_404(client):
    assert client.put("/api/titles/nope", json=draft(title="X")).status_code == 404


def test_user_patch_is_partial_and_clamped(client):
    r = client.patch("/api/titles/solo-ascension/user", json={"rating": 99})
    assert r.json()["rating"] == 5
    r = client.patch("/api/titles/solo-ascension/user", json={"read": {"s-1-en": "read"}})
    t = r.json()
    assert t["rating"] == 5            # earlier patch survives — partial writes
    assert t["unread"] == 0            # the only chapter is now read


def test_provenance_persists_in_the_vault(client, tmp_path):
    from app.library.migrations import CURRENT_SCHEMA

    doc = next(tmp_path.rglob("berserk/title.json")).read_text(encoding="utf-8")
    assert '"origin": "auto"' in doc and '"recipeVersion": 1' in doc
    # the document says which shape it is in, whatever that shape currently is
    assert f'"schema": {CURRENT_SCHEMA}' in doc


# ---- filters, search, sort, facets ----

def test_filter_type(client):
    assert {t["id"] for t in client.get("/api/library", params={"f": "type:manga"}).json()} == {"berserk"}
    both = {t["id"] for t in client.get("/api/library", params={"f": ["type:manga", "type:manhwa"]}).json()}
    assert both == {"berserk", "solo-ascension"}  # single-valued facet: include = OR


def test_filter_status_and_excludes(client):
    # vocab values are folded to lowercase on write ("Paused" was seeded)
    assert {t["id"] for t in client.get("/api/library", params={"f": "status:paused"}).json()} == {"berserk"}
    rest = {t["id"] for t in client.get("/api/library", params={"nf": "status:paused"}).json()}
    assert rest == {"solo-ascension", "immortal-ledger"}


def test_filter_genre_tag_language(client):
    assert {t["id"] for t in client.get("/api/library", params={"f": "genres:Xianxia"}).json()} == {"immortal-ledger"}
    assert {t["id"] for t in client.get("/api/library", params={"f": "tags:Cultivation"}).json()} == {"solo-ascension", "immortal-ledger"}
    assert {t["id"] for t in client.get("/api/library", params={"f": "language:UA"}).json()} == {"berserk"}
    # multi-valued facet: include = AND (narrowing), exclude removes carriers
    narrowed = {t["id"] for t in client.get("/api/library", params={"f": ["tags:Cultivation", "genres:Action"]}).json()}
    assert narrowed == {"solo-ascension"}
    excluded = {t["id"] for t in client.get("/api/library", params={"nf": "tags:Cultivation"}).json()}
    assert excluded == {"berserk"}


def test_filter_flags(client):
    assert {t["id"] for t in client.get("/api/library", params={"f": "flags:adult"}).json()} == {"berserk"}
    rest = {t["id"] for t in client.get("/api/library", params={"nf": "flags:adult"}).json()}
    assert rest == {"solo-ascension", "immortal-ledger"}
    f = client.get("/api/library/facets").json()
    assert {x["v"]: x["n"] for x in f["flags"]} == {"adult": 1}


def test_filter_fav_and_min_rating(client):
    assert {t["id"] for t in client.get("/api/library", params={"fav": "true"}).json()} == {"berserk"}
    assert {t["id"] for t in client.get("/api/library", params={"min_rating": 4}).json()} == {"berserk"}


def test_progress_is_reading_progress_not_manga_status(client):
    # berserk has a chapter in 'reading' → started; the others have no read marks
    assert {t["id"] for t in client.get("/api/library", params={"progress": "reading"}).json()} == {"berserk"}
    unread = {t["id"] for t in client.get("/api/library", params={"progress": "unread"}).json()}
    assert unread == {"solo-ascension", "immortal-ledger"}  # not started (no chapters counts too)
    # completed = every chapter read — independent of the manga's own status
    assert client.get("/api/library", params={"progress": "completed"}).json() == []
    client.patch("/api/titles/solo-ascension/user", json={"read": {"s-1-en": "read"}})
    done = {t["id"] for t in client.get("/api/library", params={"progress": "completed"}).json()}
    assert done == {"solo-ascension"}


def test_search_matches_title_and_people(client):
    assert {t["id"] for t in client.get("/api/library", params={"search": "solo"}).json()} == {"solo-ascension"}
    assert {t["id"] for t in client.get("/api/library", params={"search": "miura"}).json()} == {"berserk"}


def test_sort_rating_desc(client):
    ratings = [t["rating"] for t in client.get("/api/library", params={"sort": "rating"}).json()]
    assert ratings == sorted(ratings, reverse=True)


def _facet(f: dict, key: str) -> dict[str, int]:
    return {x["v"]: x["n"] for x in f[key]}


def test_the_app_reports_its_own_version(client, monkeypatch, tmp_path):
    """Settings shows what the app IS. A frozen sidecar keeps that file inside
    its bundle, where the source layout's path lands in an empty temp directory
    — which is how every packaged build came to report itself as 0.0.0."""
    from app.routers import settings as mod

    assert client.get("/api/settings").json()["app"]["version"] != "0.0.0"

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "app-meta.json").write_text('{"name": "longbox", "version": "9.9.9"}',
                                          encoding="utf-8")
    monkeypatch.setattr(mod.sys, "_MEIPASS", str(bundle), raising=False)
    assert mod.app_meta()["version"] == "9.9.9"  # the bundle wins when frozen


def test_facets_carry_counts(client):
    f = client.get("/api/library/facets").json()
    assert _facet(f, "type") == {"manga": 1, "manhwa": 1, "manhua": 1}
    assert _facet(f, "status") == {"paused": 1, "ongoing": 2}
    assert _facet(f, "tags")["Cultivation"] == 2
    assert _facet(f, "language") == {"EN": 2, "UA": 1}
    assert _facet(f, "authors")["Bai Ye"] == 2


def test_facets_are_linked_to_the_selection(client):
    # with tag=Cultivation applied, the other facets count only its two titles —
    # while the single-valued type facet keeps showing the alternatives
    f = client.get("/api/library/facets", params={"f": "tags:Cultivation"}).json()
    assert _facet(f, "genres") == {"Action": 1, "Xianxia": 1}
    assert _facet(f, "authors") == {"Bai Ye": 2}
    assert _facet(f, "type") == {"manhwa": 1, "manhua": 1}
    assert "manga" not in _facet(f, "type")  # berserk has no Cultivation tag


# ---- delete ----

def test_delete_removes_the_title_dir(client, tmp_path):
    assert client.delete("/api/titles/berserk").status_code == 204
    assert client.get("/api/titles/berserk").status_code == 404
    assert client.delete("/api/titles/berserk").status_code == 404
    assert not (tmp_path / "berserk").exists()


# ---- covers ----

FAKE_PNG = b"\x89PNG\r\n\x1a\n-not-a-real-png-but-bytes"


def test_cover_upload_serve_delete(client):
    body = {"data": base64.b64encode(FAKE_PNG).decode(), "contentType": "image/png",
            "sourceUrl": "https://mangadex.org/covers/b.png"}
    r = client.post("/api/titles/berserk/cover", json=body)
    assert r.status_code == 200
    t = r.json()
    assert t["cover"].startswith("/api/titles/berserk/cover?v=")
    assert t["coverSource"] == "https://mangadex.org/covers/b.png"
    got = client.get("/api/titles/berserk/cover")
    assert got.status_code == 200 and got.headers["content-type"] == "image/png"
    assert got.content == FAKE_PNG                       # exact bytes back
    t = client.delete("/api/titles/berserk/cover").json()
    assert t["cover"] == "" and t["coverSource"] == ""
    assert client.get("/api/titles/berserk/cover").status_code == 404


def test_cover_upload_survives_a_later_commit_and_user_patch(client):
    body = {"data": base64.b64encode(FAKE_PNG).decode(), "contentType": "image/png"}
    client.post("/api/titles/berserk/cover", json=body)
    client.put("/api/titles/berserk", json=draft(title="Berserk"))
    client.patch("/api/titles/berserk/user", json={"rating": 1})
    assert client.get("/api/titles/berserk/cover").status_code == 200


def test_cover_url_fallback_fetch(client, monkeypatch):
    import app.routers.library as lr
    monkeypatch.setattr(lr, "fetch_cover", lambda url, referer="": (FAKE_PNG, "jpg"))
    r = client.post("/api/titles/berserk/cover",
                    json={"url": "https://x/c.jpg", "referer": "https://x/title"})
    assert r.status_code == 200
    assert client.get("/api/titles/berserk/cover").headers["content-type"] == "image/jpeg"


def test_cover_rejects_bad_payloads(client):
    assert client.post("/api/titles/berserk/cover", json={}).status_code == 422
    assert client.post("/api/titles/berserk/cover",
                       json={"data": "AAAA", "contentType": "text/html"}).status_code == 422
    assert client.post("/api/titles/berserk/cover",
                       json={"data": "not-base64!!", "contentType": "image/png"}).status_code == 422


# ---- derived collections ----

def test_authors_derived_with_tags(client):
    authors = {a["value"]: a for a in client.get("/api/browse/authors").json()}
    assert authors["Kentaro Miura"]["titles"] == 1
    assert authors["Bai Ye"]["titles"] == 2
    assert authors["Bai Ye"]["works"][0]["id"] in {"solo-ascension", "immortal-ledger"}
    assert "Cultivation" in authors["Bai Ye"]["topTags"]


def test_sources_derived_from_source_bindings(client):
    sources = {s["domain"]: s for s in client.get("/api/sources").json()}
    assert sources["mangadex.org"]["titles"] == 1
    assert sources["mangadex.org"]["homepage"] == "https://mangadex.org/"
    assert "toonily.example" in sources


def test_author_favorite_is_persisted_in_the_vault(client, tmp_path):
    authors = client.post("/api/authors/bai-ye/favorite", params={"value": "true"}).json()
    assert next(a for a in authors if a["id"] == "bai-ye")["fav"] is True
    assert (tmp_path / "authors.json").is_file()  # user layer, vault-level
    lib2 = Library(tmp_path)  # survives a full reopen + index rebuild
    try:
        assert next(g for g in lib2.browse("authors") if g.id == "bai-ye").fav is True
    finally:
        lib2.close()
    assert client.post("/api/authors/nobody/favorite").status_code == 404


def test_authors_and_sources_empty_when_library_empty(tmp_path):
    with TestClient(create_app(Library(tmp_path / "empty"))) as c:
        assert c.get("/api/browse/authors").json() == []
        assert c.get("/api/sources").json() == []


# ---- the vault is the source of truth ----

def test_vault_survives_index_rebuild(client, tmp_path):
    lib2 = Library(tmp_path)  # fresh index built purely from the on-disk files
    try:
        ids = {tid for tid in lib2.vault.list_ids()}
        assert ids == {"berserk", "solo-ascension", "immortal-ledger"}
        t = lib2.get("berserk")
        assert t is not None and t.fav is True and t.rating == 5
        assert t.provenance["title"].origin == "auto"
    finally:
        lib2.close()


def test_atomic_write_leaves_no_tmp_files(client, tmp_path):
    leftovers = list(tmp_path.rglob("*.tmp"))
    assert leftovers == []


# ---- settings ----

def test_get_settings_reports_real_path(client, tmp_path):
    body = client.get("/api/settings").json()
    assert body["title_count"] == 3
    assert body["library_path"] == str(tmp_path)


def test_the_library_list_and_forgetting_one(client, tmp_path, monkeypatch):
    """The registered libraries are the config's (the shell registers them as
    they are opened or created); the open one is always listed, forgetting only
    drops the entry (never files), and the open one cannot be forgotten."""
    monkeypatch.setenv("LONGBOX_CONFIG_DIR", str(tmp_path / "cfg"))
    from app.config_store import save_config
    a = tmp_path / "lib-a"
    a.mkdir()
    save_config({"libraries": [str(a)], "library_path": str(tmp_path)})
    body = client.get("/api/settings").json()
    assert body["libraries"] == [str(tmp_path), str(a)]
    assert client.request("DELETE", "/api/settings/libraries", json={"path": str(tmp_path)}).status_code == 409
    body = client.request("DELETE", "/api/settings/libraries", json={"path": str(a)}).json()
    assert body["libraries"] == [str(tmp_path)]
    assert a.is_dir()  # forgetting never touches the folder


def test_rebuild_index(client):
    assert client.post("/api/settings/rebuild").json()["title_count"] == 3


# ---- the loopback guard ----

def test_guard_blocks_without_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("LONGBOX_AUTH_TOKEN", "s3cret")
    get_settings.cache_clear()
    lib = Library(tmp_path)
    with TestClient(create_app(lib), base_url="http://127.0.0.1") as c:
        assert c.get("/api/library").status_code == 401
        c.cookies.set("lb_auth", "s3cret")
        assert c.get("/api/library").status_code == 200
        assert c.get("/health").status_code == 200
    lib.close()


def test_guard_rejects_non_loopback_host(monkeypatch, tmp_path):
    monkeypatch.setenv("LONGBOX_AUTH_TOKEN", "s3cret")
    get_settings.cache_clear()
    lib = Library(tmp_path)
    with TestClient(create_app(lib), base_url="http://evil.example") as c:
        c.cookies.set("lb_auth", "s3cret")
        assert c.get("/api/library").status_code == 403
    lib.close()


# ---- the user's own layer over a source ----------------------------------
#
# Group and bookmarks are NOT recipe material: a recipe is what longbox learned
# about a site, these are how the user relates to it. Both live in the vault
# (sources.json), so a library carried to another machine keeps them.

@pytest.fixture
def own_client(tmp_path, monkeypatch):
    monkeypatch.setenv("LONGBOX_CONFIG_DIR", str(tmp_path / "cfg"))
    get_settings.cache_clear()
    lib = Library(tmp_path / "lib")
    with TestClient(create_app(lib)) as c:
        seed(c)
        yield c
    lib.close()
    get_settings.cache_clear()


def test_a_source_carries_its_group_and_saved_links(own_client):
    after = own_client.put("/api/sources/mangadex.org", json={
        "group": "Manga",
        "bookmarks": [{"name": "Follows", "url": "https://mangadex.org/titles/feed"}],
    }).json()
    mine = next(s for s in after if s["domain"] == "mangadex.org")
    assert mine["group"] == "Manga"
    [link] = mine["bookmarks"]
    assert (link["name"], link["url"]) == ("Follows", "https://mangadex.org/titles/feed")
    assert link["added"]  # stamped by the sidecar: the star sends a name and an address

    # partial: sending only the group leaves the links alone
    own_client.put("/api/sources/mangadex.org", json={"group": "Comics"})
    again = {s["domain"]: s for s in own_client.get("/api/sources").json()}
    assert again["mangadex.org"]["group"] == "Comics"
    assert len(again["mangadex.org"]["bookmarks"]) == 1
    # and a source nobody touched says so plainly
    assert again["toonily.example"]["group"] == ""
    assert again["toonily.example"]["bookmarks"] == []


def test_a_link_keeps_when_it_was_saved(own_client):
    """The list is sent whole on every change, by clients that may not carry
    the date: a link already stored keeps its own, a new one is stamped."""
    first = own_client.put("/api/sources/mangadex.org", json={
        "bookmarks": [{"name": "Follows", "url": "https://mangadex.org/follows"}]}).json()
    stamped = next(s for s in first if s["domain"] == "mangadex.org")["bookmarks"][0]["added"]
    after = own_client.put("/api/sources/mangadex.org", json={"bookmarks": [
        {"name": "Renamed", "url": "https://mangadex.org/follows"},
        {"name": "Latest", "url": "https://mangadex.org/latest"},
    ]}).json()
    links = {b["url"]: b for b in next(s for s in after if s["domain"] == "mangadex.org")["bookmarks"]}
    assert links["https://mangadex.org/follows"]["added"] == stamped
    assert links["https://mangadex.org/follows"]["name"] == "Renamed"
    assert links["https://mangadex.org/latest"]["added"]


def test_a_link_from_before_dates_stays_undated(own_client, tmp_path):
    """A link stored before links were dated reads as "earlier" — changing
    another link of its site must not make it look saved today."""
    import json as _json
    path = tmp_path / "lib" / "sources.json"
    doc = _json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": 3}
    doc.setdefault("sources", {})["mangadex.org"] = {"bookmarks": [
        {"name": "Old", "url": "https://mangadex.org/old"}, {"name": "Gone", "url": "https://mangadex.org/gone"}]}
    path.write_text(_json.dumps(doc), encoding="utf-8")
    listed = next(s for s in own_client.get("/api/sources").json() if s["domain"] == "mangadex.org")
    kept = [b for b in listed["bookmarks"] if b["name"] == "Old"]  # as the client sends it back: added ""
    after = own_client.put("/api/sources/mangadex.org", json={"bookmarks": kept}).json()
    [old] = next(s for s in after if s["domain"] == "mangadex.org")["bookmarks"]
    assert old["added"] == ""
    # … nor taking back that it was deleted, nor giving it another address
    own_client.put("/api/sources/mangadex.org", json={"bookmarks": []})
    back = own_client.put("/api/sources/mangadex.org", json={
        "bookmarks": [{**old, "url": "https://mangadex.org/moved"}]}).json()
    assert next(s for s in back if s["domain"] == "mangadex.org")["bookmarks"][0]["added"] == ""


def test_a_group_renamed_or_deleted_takes_its_sites_along_in_one_write(own_client, tmp_path):
    own_client.put("/api/source-layer", json={"groups": ["Manga", "Art"]})
    own_client.put("/api/sources/mangadex.org", json={"group": "Manga"})
    own_client.put("/api/sources/toonily.example", json={"group": "Manga"})
    own_client.delete("/api/sources/toonily.example")  # removed: its group must follow all the same
    renamed = {s["domain"]: s for s in own_client.post(
        "/api/source-groups/rename", json={"name": "Manga", "to": "Comics"}).json()}
    assert renamed["mangadex.org"]["group"] == "Comics"
    doc = _sources_doc(tmp_path)
    assert doc["groups"] == ["Comics", "Art"]
    assert doc["sources"]["toonily.example"]["group"] == "Comics"
    assert own_client.post("/api/source-groups/rename", json={"name": "Comics", "to": "Art"}).status_code == 409

    left = {s["domain"]: s for s in own_client.post("/api/source-groups/delete", json={"name": "Comics"}).json()}
    assert left["mangadex.org"]["group"] == ""
    assert _sources_doc(tmp_path)["groups"] == ["Art"]


def test_a_site_dragged_into_another_group_moves_in_one_write(own_client):
    domains = [s["domain"] for s in own_client.get("/api/sources").json()]
    moved = domains[-1]
    listed = own_client.put("/api/source-layer", json={
        "order": [moved, *domains[:-1]], "sites": {moved: {"group": "Manga"}}}).json()
    assert listed[0]["domain"] == moved and listed[0]["group"] == "Manga"


def test_removing_names_its_sites(own_client):
    assert own_client.post("/api/sources/remove", json={"domains": []}).status_code == 422
    assert own_client.post("/api/sources/remove", json={"domains": [" "]}).status_code == 422
    assert own_client.put("/api/sources/mangadex.org", json={"homepage": "https:foo"}).status_code == 422


def test_sites_are_listed_in_the_owners_order(own_client):
    """The list is the order the Sources page and the browser's rail draw
    sites in; a site never placed comes after the placed ones."""
    domains = [s["domain"] for s in own_client.get("/api/sources").json()]
    assert len(domains) >= 2
    wanted = list(reversed(domains))
    listed = [s["domain"] for s in own_client.put("/api/source-layer", json={"order": wanted}).json()]
    assert listed == wanted
    # placing only the last one moves it to the front; the rest keep coming after
    listed = [s["domain"] for s in own_client.put("/api/source-layer", json={"order": [domains[-1]]}).json()]
    assert listed[0] == domains[-1]


def test_a_site_has_a_homepage_of_its_own(own_client):
    got = own_client.put("/api/sources/mangadex.org", json={"homepage": "https://mangadex.org/titles/follows"})
    assert next(s for s in got.json() if s["domain"] == "mangadex.org")["homepage"] == \
        "https://mangadex.org/titles/follows"
    back = own_client.put("/api/sources/mangadex.org", json={"homepage": ""}).json()
    assert next(s for s in back if s["domain"] == "mangadex.org")["homepage"] == "https://mangadex.org/"
    assert own_client.put("/api/sources/mangadex.org", json={"homepage": "javascript:alert(1)"}).status_code == 422


def test_several_sites_change_in_one_write(own_client, tmp_path):
    domains = [s["domain"] for s in own_client.get("/api/sources").json()][:2]
    grouped = {s["domain"]: s for s in own_client.put(
        "/api/source-layer", json={"sites": {d: {"group": "Manga"} for d in domains}}).json()}
    assert all(grouped[d]["group"] == "Manga" for d in domains)
    hidden = {s["domain"]: s for s in own_client.put(
        "/api/source-layer", json={"sites": {d: {"frozen": True} for d in domains}}).json()}
    assert all(hidden[d]["frozen"] and hidden[d]["group"] == "Manga" for d in domains)
    left = {s["domain"] for s in own_client.post("/api/sources/remove", json={"domains": domains}).json()}
    assert not (left & set(domains))
    assert _sources_doc(tmp_path)["schema"] == 4


# ---- the folders a site's links are kept in ----

def _link(name: str, folder: str = "") -> dict:
    return {"name": name, "url": f"https://mangadex.org/{name}", "folder": folder}


def _site(listed: list[dict], domain: str = "mangadex.org") -> dict:
    return next(s for s in listed if s["domain"] == domain)


def test_a_sites_links_are_kept_in_its_folders(own_client, tmp_path):
    site = _site(own_client.put("/api/sources/mangadex.org", json={
        "folders": ["Artists", "Read later"], "saveTo": "Read later",
        "bookmarks": [_link("a", "Artists"), _link("b")]}).json())
    assert site["folders"] == ["Artists", "Read later"] and site["saveTo"] == "Read later"
    assert [(b["name"], b["folder"]) for b in site["bookmarks"]] == [("a", "Artists"), ("b", "")]
    # in no folder is the absence of one, not a name of its own
    assert "folder" not in _sources_doc(tmp_path)["sources"]["mangadex.org"]["bookmarks"][1]
    # partial: what is not sent stays
    again = _site(own_client.put("/api/sources/mangadex.org", json={"group": "Manga"}).json())
    assert again["folders"] == ["Artists", "Read later"] and again["saveTo"] == "Read later"
    assert again["bookmarks"][0]["folder"] == "Artists"
    # and a site nobody filed says so plainly
    other = _site(own_client.get("/api/sources").json(), "toonily.example")
    assert other["folders"] == [] and other["saveTo"] == ""


def test_folders_and_the_links_in_them_never_disagree(own_client):
    """A folder a link names is one of the site's — a list sent without it must
    not leave the link in a folder nothing shows — and the folder last saved
    into is forgotten with the folder."""
    site = _site(own_client.put("/api/sources/mangadex.org", json={
        "folders": [" Artists ", "Artists", ""], "saveTo": "Gone",
        "bookmarks": [_link("a", " Artists "), _link("b", "Series")]}).json())
    assert site["folders"] == ["Artists", "Series"] and site["saveTo"] == ""
    assert [b["folder"] for b in site["bookmarks"]] == ["Artists", "Series"]
    # renamed: the name and the links in it go over together, in one write
    site = _site(own_client.put("/api/sources/mangadex.org", json={
        "folders": ["People", "Series"], "saveTo": "People",
        "bookmarks": [_link("a", "People"), _link("b", "Series")]}).json())
    assert site["folders"] == ["People", "Series"] and site["saveTo"] == "People"
    # deleted: its links stay, in no folder
    site = _site(own_client.put("/api/sources/mangadex.org", json={
        "folders": ["Series"], "bookmarks": [_link("a"), _link("b", "Series")]}).json())
    assert site["folders"] == ["Series"] and site["saveTo"] == ""
    assert [b["name"] for b in site["bookmarks"]] == ["a", "b"]


def test_a_folder_only_a_link_names_is_listed(own_client, tmp_path):
    """A document edited by hand: the link would be in a folder nothing draws."""
    path = tmp_path / "lib" / "sources.json"
    path.write_text(json.dumps({"schema": 4, "sources": {"mangadex.org": {"bookmarks": [
        {"name": "a", "url": "https://mangadex.org/a", "folder": "Artists"}]}}}), encoding="utf-8")
    assert _site(own_client.get("/api/sources").json())["folders"] == ["Artists"]


def test_an_empty_folder_keeps(own_client):
    own_client.put("/api/sources/mangadex.org", json={"folders": ["Artists"]})
    own_client.put("/api/sources/mangadex.org", json={"bookmarks": []})
    assert _site(own_client.get("/api/sources").json())["folders"] == ["Artists"]


def test_links_kept_before_folders_are_in_none(own_client, tmp_path):
    path = tmp_path / "lib" / "sources.json"
    path.write_text(json.dumps({"schema": 3, "sources": {"mangadex.org": {"bookmarks": [
        {"name": "Old", "url": "https://mangadex.org/old", "added": "2026-01-02T03:04:05+00:00"}]}}}), encoding="utf-8")
    site = _site(own_client.get("/api/sources").json())
    assert site["folders"] == [] and site["bookmarks"][0]["folder"] == ""
    own_client.put("/api/sources/mangadex.org", json={"group": "Manga"})
    doc = _sources_doc(tmp_path)
    assert doc["schema"] == 4  # a build that knows no folders must not write over them
    assert doc["sources"]["mangadex.org"]["bookmarks"][0]["added"] == "2026-01-02T03:04:05+00:00"


def test_a_link_moves_to_another_site_in_one_write(own_client):
    own_client.put("/api/sources/mangadex.org", json={"bookmarks": [_link("a"), _link("b")]})
    listed = own_client.put("/api/source-layer", json={"sites": {
        "mangadex.org": {"bookmarks": [_link("a")]},
        "toonily.example": {"bookmarks": [{"name": "b", "url": "https://toonily.example/b"}]}}}).json()
    assert [b["name"] for b in _site(listed)["bookmarks"]] == ["a"]
    assert [b["name"] for b in _site(listed, "toonily.example")["bookmarks"]] == ["b"]
    # a change that cannot be made makes none of it
    assert own_client.put("/api/source-layer", json={"sites": {
        "mangadex.org": {"bookmarks": []}, "toonily.example": {"homepage": "ftp:x"}}}).status_code == 422
    assert len(_site(own_client.get("/api/sources").json())["bookmarks"]) == 1


def test_a_link_saved_on_a_removed_site_brings_it_back_with_what_it_kept(own_client):
    """A removed site's links are kept and not shown, so the browser's star
    sends a list without them: it must not be taken as the whole of them."""
    own_client.put("/api/sources/mangadex.org", json={
        "folders": ["Empty", "Artists"], "saveTo": "Empty", "bookmarks": [_link("a", "Artists")]})
    own_client.delete("/api/sources/mangadex.org")
    assert not [s for s in own_client.get("/api/sources").json() if s["domain"] == "mangadex.org"]
    site = _site(own_client.put("/api/sources/mangadex.org", json={
        "folders": ["Later"], "bookmarks": [_link("new", "Later")]}).json())
    assert [(b["name"], b["folder"]) for b in site["bookmarks"]] == [("a", "Artists"), ("new", "Later")]
    assert site["folders"] == ["Empty", "Artists", "Later"] and site["saveTo"] == "Empty"
    # shown again, what is sent is the whole list again
    site = _site(own_client.put("/api/sources/mangadex.org", json={"bookmarks": [_link("new")]}).json())
    assert [b["name"] for b in site["bookmarks"]] == ["new"]


def test_freezing_a_source_keeps_it_listed(own_client):
    """Freezing is not removing: the source stays here with its links and its
    recipe, and only the browser's rail stops offering it."""
    after = own_client.put("/api/sources/mangadex.org", json={"frozen": True}).json()
    mine = next(s for s in after if s["domain"] == "mangadex.org")
    assert mine["frozen"] is True and mine["titles"] == 1
    # partial, like every other pref: a later group change does not thaw it
    own_client.put("/api/sources/mangadex.org", json={"group": "Manga"})
    again = next(s for s in own_client.get("/api/sources").json() if s["domain"] == "mangadex.org")
    assert again["frozen"] is True and again["group"] == "Manga"
    thawed = own_client.put("/api/sources/mangadex.org", json={"frozen": False}).json()
    assert next(s for s in thawed if s["domain"] == "mangadex.org")["frozen"] is False


def _sources_doc(tmp_path) -> dict:
    return json.loads((tmp_path / "lib" / "sources.json").read_text(encoding="utf-8"))


def test_a_thawed_source_with_nothing_else_leaves_no_husk(own_client, tmp_path):
    own_client.put("/api/sources/mangadex.org", json={"frozen": True})
    own_client.put("/api/sources/mangadex.org", json={"frozen": False})
    assert "mangadex.org" not in _sources_doc(tmp_path)["sources"]


def test_clearing_both_forgets_the_entry_instead_of_keeping_a_husk(own_client, tmp_path):
    own_client.put("/api/sources/mangadex.org", json={"group": "Manga"})
    own_client.put("/api/sources/mangadex.org", json={"group": "", "bookmarks": []})
    assert "mangadex.org" not in _sources_doc(tmp_path)["sources"]


def test_group_names_are_ordered_deduped_and_trimmed(own_client):
    own_client.put("/api/source-layer", json={"groups": ["  Manga ", "Doujin", "Manga", "", "Art"]})
    assert own_client.get("/api/source-groups").json() == ["Manga", "Doujin", "Art"]
