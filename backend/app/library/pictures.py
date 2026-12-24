"""The picture an entry's card wears, and the tiny one that stands in for it.

A card is always 16:9. A chapter's is its first page when that is wider than
tall (a spread, an artbook), else three of its pages side by side — picked at
random, but seeded by the chapter and its version, so the same three come back
until the pages themselves change. It is composed HERE, once, into one small
file: a card that asked for each page by itself cost a read of the archive for
every one of them, and on a spinning disk that is what a feed waited for.

The tiny picture is a few hundred bytes the index carries with the entry: a feed
brings it along, so a card looks like something before any file is read.
"""
from __future__ import annotations

import errno
import random
import zipfile
import zlib
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING

from . import media

if TYPE_CHECKING:
    from PIL.Image import Image as Picture

CARD = (800, 450)
TINY = (32, 18)
SLICES = 3
GAP = 3
GAP_COLOR = (24, 26, 31)
TALL = 1.5  # a webtoon strip is cut to a page's shape from its top


# what a damaged entry raises — never the disk's own errors, which say nothing of it
DAMAGED = (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, KeyError, EOFError)


def read(path: Path, seed: str) -> list[bytes]:
    """The pages a chapter's card shows, as they are stored: its first when that
    is wide, else three — the archive opened once, and closed before anything is
    made of them (while it is open, Windows lets nobody delete or move it). A
    page that cannot be read is one page fewer; none at all, an empty list."""
    try:
        with zipfile.ZipFile(path) as z:
            names = media.image_names(z)
            first = _entry(z, names[0]) if names else None
            if first is not None and _wide(first):
                return [first]
            picks = sorted(random.Random(seed).sample(range(len(names)), min(SLICES, len(names))))
            pages = [first if i == 0 else _entry(z, names[i]) for i in picks]
    except DAMAGED:
        return []
    except OSError as e:
        if e.errno == errno.EINVAL:  # an offset in it that points nowhere: the file's fault
            return []
        raise
    return [p for p in pages if p is not None] or ([first] if first is not None else [])


def _entry(z: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        return z.read(name)
    except DAMAGED:
        return None


def _wide(data: bytes) -> bool:
    """Wider than tall — its header says, nothing is decoded."""
    Image = media.imaging()
    try:
        with Image.open(BytesIO(data)) as img:
            return img.width > img.height
    except Exception:  # noqa: BLE001 — not a picture anything here reads
        return False


def card(pages: list[bytes]) -> bytes | None:
    """The pages side by side, filling the card — each made small as it is
    decoded, so no two are held whole. None when none can be decoded."""
    Image = media.imaging()
    if not pages:
        return None
    slices = [_filled(p, (_span(len(pages), i)[1], CARD[1])) for i, p in enumerate(pages)]
    if None in slices:  # the others fill the card, each cut for the room it has then
        return card([p for p, s in zip(pages, slices) if s is not None])
    out = Image.new("RGB", CARD, GAP_COLOR)
    for i, img in enumerate(slices):
        out.paste(img, (_span(len(slices), i)[0], 0))
    buf = BytesIO()
    out.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def _span(many: int, i: int) -> tuple[int, int]:
    """Where a slice starts, and how wide it is."""
    left = round(i * (CARD[0] + GAP) / many)
    return left, round((i + 1) * (CARD[0] + GAP) / many) - GAP - left


def _filled(data: bytes, size: tuple[int, int]) -> Picture | None:
    """A picture covering a box whole, its middle kept — a strip's top. None for
    one nothing here decodes."""
    Image = media.imaging()
    try:
        with Image.open(BytesIO(data)) as img:
            scale = min(1.0, max(size[0] / img.width, size[1] / img.height))
            # a JPEG decodes at a fraction of its size when told the size it is for
            img.draft("RGB", (max(1, round(img.width * scale)), max(1, round(img.height * scale))))
            tall = min(img.height, max(1, int(img.width * TALL)))
            scale = max(size[0] / img.width, size[1] / tall)
            w, h = size[0] / scale, size[1] / scale
            x, y = (img.width - w) / 2, (tall - h) / 2
            # what the division leaves over an edge, a billionth of a pixel, is refused
            box = (max(0.0, x), max(0.0, y), min(float(img.width), x + w), min(float(img.height), y + h))
            return img.convert("RGB").resize(size, Image.Resampling.LANCZOS, box=box)
    except Exception:  # noqa: BLE001 — a page that does not decode is one page fewer
        return None


def tiny(data: bytes) -> bytes:
    """The picture as a few hundred bytes — empty when it cannot be read."""
    img = _filled(data, TINY)
    if img is None:
        return b""
    out = BytesIO()
    try:
        img.save(out, "WEBP", quality=75)
    except Exception:  # noqa: BLE001 — a Pillow without WebP: a card simply has no stand-in
        return b""
    return out.getvalue()
