"""Versions and cache keys for everything the app serves out of the vault.

Pages and covers are cached twice — by the browser (the version rides in the
URL) and on disk (downscaled previews) — so a version that survives an edit
shows the user a file they already deleted. That is not a hypothetical: it has
happened three times, each time because a NEW cached thing invented its own
scheme. Page count said nothing (delete two pages, add two), and a file
timestamp lies (a copy carries it over, a share rounds it, two writes share a
tick).

So there is one rule here, and `cache_key` refuses to build a key without a
version — a future cached artifact (a video poster, an extracted subtitle
track, another preview size) cannot quietly opt out of it.
"""
from __future__ import annotations

import hashlib
import re


class UnversionedCacheKey(ValueError):
    """Raised when something asks to be cached without saying which version of
    it is being cached."""


def stills_version(sidecar: dict | None) -> str:
    """What a chapter's STILLS are cached under: the counter every cut bumps,
    plus a digest of the stills actually stored.

    Their own version, never the media revision: a poster describes the same
    bytes it was cut from, and bumping the media version to refresh a tile
    re-versions the video URL too — which re-points the <video> element of an
    episode that may be playing at that very moment, and restarts it.

    The counter alone repeats. A re-ingest rebuilds the sidecar and a delete
    takes it away, so the next cut is `1` again — and not the same picture: the
    poster a tile asks for and the one a sheet pass picks are different frames
    of the same video. The digests name the bytes, so a repeated version can
    only mean the same files. A sidecar written before they were recorded keeps
    the bare counter, which no digest-bearing version can equal; and the counter
    stays in the version for a cut that an older build makes without one."""
    side = sidecar or {}
    count = int(side.get("stills") or 0)
    digests = side.get("stillsSha") or {}
    if not digests:
        return str(count)
    named = "|".join(f"{kind}:{digests[kind]}" for kind in sorted(digests))
    return f"{count}.{hashlib.sha256(named.encode()).hexdigest()[:12]}"


def chapter_version(sidecar: dict | None) -> str:
    """What a chapter's stored archive is cached under: the revision counter
    every page operation bumps, plus the size and page count. The counter alone
    is not enough — it restarts at 1 for a chapter written before it existed,
    which can land on the version that chapter is already cached under."""
    if not sidecar:
        return ""
    # an episode's playable copy is what its URL then serves, so it versions it too
    copied = sidecar.get("copy") or {}
    return (f"{int(sidecar.get('rev') or 0)}"
            f".{sidecar.get('size', 0)}.{sidecar.get('pages', 0)}"
            + (f".c{copied.get('size', 0)}.{copied.get('made', 0)}" if copied else ""))


def cover_version(name: str, mtime: int, size: int) -> str:
    """What a cover file is cached under. A cover has no revision counter, so
    the write itself guarantees a fresh stamp (`Vault.write_cover` moves the
    timestamp when a replacement would otherwise reuse this exact version)."""
    return f"{mtime:x}.{size}.{name.rsplit('.', 1)[-1]}" if name else ""


def page_image_version(name: str) -> str:
    """What a value page's image is cached under: its file name. Every image
    written gets a name of its own (`PageStore.write_image`), so a name can
    never come back with other bytes behind it."""
    return name


def cache_key(kind: str, version: str, *parts: object) -> str:
    """A disk-cache key. `version` MUST identify the exact bytes being cached:
    an empty one means the caller has nothing that changes when the file does,
    and a cache under such a key can only ever serve stale content."""
    if not version:
        raise UnversionedCacheKey(f"{kind}: refusing to cache without a version")
    tail = "-".join(str(p) for p in parts if p != "" and p is not None)
    return f"{kind}-{version}{'-' + tail if tail else ''}"


# What a preview URL's `v=` may be — the versions this sidecar hands out: a
# cover's mtime.size.ext, a chapter's rev.size.pages[.cSIZE.MADE], an episode's
# stills count[.digest]. A client's version is only a cache key to TRY first;
# anything else goes the long way, and it is checked so a version can never
# carry a path into the cache's file name.
V_COVER = re.compile(r"[0-9a-f]{1,20}\.\d{1,20}\.[A-Za-z0-9]{1,8}")
V_CHAPTER = re.compile(r"\d{1,20}\.\d{1,20}\.\d{1,20}(\.c\d{1,20}\.\d{1,20})?")
V_STILLS = re.compile(r"\d{1,20}(\.[0-9a-f]{12})?")
