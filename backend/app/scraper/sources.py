"""The owner's own layer over the sources — IN THE VAULT (`<root>/sources.json`).

Not recipe material: a recipe is what longbox LEARNED about a site, while a
group, a bookmark or a freeze is how the owner relates to it. Both describe the
library's sites, so both travel with the vault.

    {"schema": 4,
     "groups":  ["Manga", "Art"],          the owner's order of group names
     "order":   ["<domain>", …],           the owner's order of sites (inside each group)
     "sources": {"<domain>": {"group": "…", "homepage": "https://…", "frozen": true,
                              "folders": ["Artists", …],   the site's folders, in the owner's order
                              "saveTo": "Artists",         the folder a page was last saved into
                              "bookmarks": [{"name", "url", "added", "folder"}]}},
     "removed": ["<domain>"]}              taken out of the Sources list

A folder is a name inside one site: a link with no `folder` is in none, and
every folder a link names is in its site's `folders`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from ..library.vault import UnreadableDocument, Vault
from .models import domain_key

DOC = "sources.json"
# the shape this build writes; ANY change to it bumps this (Vault.doc_transaction).
# 2 is the shape 1 had — development builds stamped every document with one
# shared number, and the libraries they wrote are read as they are.
# 3: the order of sites, a homepage per site, and when each link was saved.
# 4: a site's folders, the one each link is in, and the one last saved into.
SCHEMA = 4


def _section(doc: dict, key: str, kind: type) -> dict | list:
    value = doc.setdefault(key, kind())
    if not isinstance(value, kind):
        raise UnreadableDocument(f"{DOC} holds {key} in a shape this build cannot read")
    return value


def _strings(value: object) -> list[str]:
    return [x for x in value if isinstance(x, str) and x.strip()] if isinstance(value, list) else []


def _names(value: list[str]) -> list[str]:
    """Names as the owner ordered them: trimmed, none twice, none empty."""
    return list(dict.fromkeys(name for name in (x.strip() for x in value) if name))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stamped(bookmarks: list[dict], before: list) -> list[dict]:
    """A list as sent, each link carrying when it was saved: kept from the link
    already stored at that address — "" for one saved before that was kept,
    which stays "" rather than reading as new — and stamped now for one that
    is new. A client never has to know: the star in the browser sends a name
    and an address."""
    had = {b["url"]: b.get("added") or "" for b in before if isinstance(b, dict) and b.get("url")}
    return [{**b, "added": b.get("added") or (had[b["url"]] if b["url"] in had else _now())}
            for b in bookmarks]


def _filed(mine: dict) -> None:
    """A site's folders and its links made to agree: a folder a link names is
    one of the site's, and the folder last saved into is still there."""
    folders = _names(_strings(mine.get("folders")))
    links = []
    for b in mine.get("bookmarks") or []:
        if not isinstance(b, dict):
            continue
        link = dict(b)
        name = str(link.pop("folder", "") or "").strip()
        if name:
            link["folder"] = name
            if name not in folders:
                folders.append(name)
        links.append(link)
    mine["bookmarks"], mine["folders"] = links, folders
    if mine.get("saveTo") not in folders:
        mine.pop("saveTo", None)


@dataclass(frozen=True)
class Snapshot:
    # per domain: group, homepage, bookmarks, folders, saveTo, frozen — only what was ever said
    prefs: dict[str, dict]
    groups: list[str]
    removed: set[str]
    order: list[str]         # sites in the owner's order; one never placed sorts after


class SourcePrefs:
    def __init__(self, vault: Vault) -> None:
        self.vault = vault

    def snapshot(self) -> Snapshot:
        """The whole layer from ONE read, so a listing never mixes two versions."""
        doc = self.vault.read_doc(DOC)
        raw = doc.get("sources")
        prefs = ({domain_key(d): p for d, p in raw.items() if isinstance(p, dict)}
                 if isinstance(raw, dict) else {})
        return Snapshot(prefs, _strings(doc.get("groups")),
                        {domain_key(d) for d in _strings(doc.get("removed"))},
                        [domain_key(d) for d in _strings(doc.get("order"))])

    def put(self, domain: str, **change) -> None:
        """What is supplied of `_put` changes; the rest stays."""
        self.put_layer({domain: change})

    def put_many(self, domains: list[str], *, group: str | None = None, frozen: bool | None = None) -> None:
        """The same change to several sites, as one write."""
        self.put_layer({domain: {"group": group, "frozen": frozen} for domain in domains})

    def put_layer(self, sites: dict[str, dict], *, groups: list[str] | None = None,
                  order: list[str] | None = None) -> None:
        """Several sites, the groups and the order of sites, in one write: a site
        dragged into another group, a link that moves to another site, a change
        taken back. As two, a failure between them leaves one thing on disk and
        another on screen."""
        with self.vault.doc_transaction(DOC, schema=SCHEMA) as doc:
            if groups is not None:
                doc["groups"] = _names(groups)
            if order is not None:
                doc["order"] = _names([domain_key(d) for d in order])
            for domain, change in sites.items():
                self._put(doc, domain, **change)

    @staticmethod
    def _put(doc: dict, domain: str, *, group: str | None = None, bookmarks: list[dict] | None = None,
             folders: list[str] | None = None, save_to: str | None = None,
             frozen: bool | None = None, homepage: str | None = None) -> None:
        key = domain_key(domain)
        if not key:
            return  # no site: nothing to say about it
        prefs = _section(doc, "sources", dict)
        mine = dict(prefs.get(key) or {})
        had = [b for b in mine.get("bookmarks") or [] if isinstance(b, dict) and b.get("url")]
        if group is not None:
            mine["group"] = group.strip()
        if folders is not None:
            mine["folders"] = folders
        removed = _strings(doc.get("removed"))
        if bookmarks and key in map(domain_key, removed):
            # A link saved on a removed site brings the site back, with what it
            # kept: the list sent was built by someone never shown those.
            doc["removed"] = [d for d in removed if domain_key(d) != key]
            kept = {b["url"] for b in had}
            bookmarks = had + [b for b in bookmarks if b["url"] not in kept]
        if bookmarks is not None:
            mine["bookmarks"] = _stamped(bookmarks, had)
        if save_to is not None:
            mine["saveTo"] = save_to.strip()
        if frozen is not None:
            mine["frozen"] = frozen
        if homepage is not None:
            mine["homepage"] = homepage.strip()
        _filed(mine)
        for default in ("frozen", "homepage", "group", "folders", "bookmarks"):
            if not mine.get(default):
                mine.pop(default, None)  # the default is not worth storing
        # an entry that says nothing is not worth keeping
        if mine:
            prefs[key] = mine
        else:
            prefs.pop(key, None)

    def rename_group(self, old: str, new: str) -> None:
        """A group renamed, and every site in it — the removed ones too, which
        would otherwise bring the old name back when restored — in one write."""
        old, new = old.strip(), new.strip()
        with self.vault.doc_transaction(DOC, schema=SCHEMA) as doc:
            groups = _strings(_section(doc, "groups", list))
            if new in groups and new != old:
                raise ValueError(f'a group called "{new}" already exists')
            doc["groups"] = [new if g == old else g for g in groups]
            for mine in _section(doc, "sources", dict).values():
                if isinstance(mine, dict) and mine.get("group") == old:
                    mine["group"] = new

    def delete_group(self, name: str) -> None:
        """A group gone, its sites with no group — in one write."""
        name = name.strip()
        with self.vault.doc_transaction(DOC, schema=SCHEMA) as doc:
            doc["groups"] = [g for g in _strings(_section(doc, "groups", list)) if g != name]
            prefs = _section(doc, "sources", dict)
            for key in list(prefs):
                if isinstance(prefs[key], dict) and prefs[key].get("group") == name:
                    self._put(doc, key, group="")

    def set_groups(self, groups: list[str]) -> list[str]:
        self.put_layer({}, groups=groups)
        return _names(groups)

    def set_removed(self, domain: str, removed: bool) -> None:
        self.set_removed_many([domain], removed)

    def set_removed_many(self, domains: list[str], removed: bool) -> None:
        keys = {domain_key(d) for d in domains}
        known = self.snapshot().removed
        if (keys <= known) if removed else not (keys & known):
            return  # nothing to say — and nothing to write
        with self.vault.doc_transaction(DOC, schema=SCHEMA) as doc:
            have = {domain_key(d) for d in _strings(_section(doc, "removed", list))}
            have = have | keys if removed else have - keys
            doc["removed"] = sorted(have)

    def adopt(self, prefs: dict[str, dict], groups: list[str], removed: list[str]) -> None:
        """Take another store's layer, filling only what this vault leaves empty:
        a group it already gave a site stays, bookmarks join by URL, a freeze from
        either side holds, and its group order stays first. Removals are taken only
        by a vault that never recorded any — one that did may have restored a site
        on purpose."""
        with self.vault.doc_transaction(DOC, schema=SCHEMA) as doc:
            mine = _section(doc, "sources", dict)
            for domain, theirs in prefs.items():
                if not isinstance(theirs, dict):
                    continue
                key = domain_key(domain)
                entry = dict(mine.get(key) or {})
                if not entry.get("group") and theirs.get("group"):
                    entry["group"] = theirs["group"]
                marks = list(entry.get("bookmarks") or [])
                have = {b.get("url") for b in marks if isinstance(b, dict)}
                marks += [b for b in theirs.get("bookmarks") or []
                          if isinstance(b, dict) and b.get("url") and b["url"] not in have]
                if marks:
                    entry["bookmarks"] = marks
                if entry.get("frozen") or theirs.get("frozen"):
                    entry["frozen"] = True
                if entry:
                    mine[key] = entry
            order = _strings(_section(doc, "groups", list))
            doc["groups"] = order + [g for g in _strings(groups) if g not in order]
            if "removed" not in doc:
                doc["removed"] = sorted({domain_key(d) for d in _strings(removed)})
