"""Build hook: the PyPI long description is README.md with links pinned to the release tag.

On GitHub the README uses relative paths (``docs/images/hero.svg``), which PyPI cannot
resolve. At build time every relative image becomes an absolute raw.githubusercontent.com URL
and every relative link an absolute github.com URL, both at the tag of the version being
built (``0.1.0`` -> ``v0.1.0``, ``0.1.0rc1`` -> ``v0.1.0-rc1``; a development version points
at ``main``). The README file itself is never changed. docs/decisions.md D27.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from hatchling.metadata.plugin.interface import MetadataHookInterface

REPO = "siddharthkumarx/scrapewatch"
RAW = f"https://raw.githubusercontent.com/{REPO}"
BLOB = f"https://github.com/{REPO}/blob"
IMAGE_SUFFIXES = (".svg", ".png", ".gif", ".jpg", ".jpeg", ".webp")
_VERSION_RE = re.compile(r'__version__\s*=\s*"([^"]+)"')
# Markdown links and images: [text](target) / ![alt](target); HTML src, srcset and href.
_MD_RE = re.compile(r"(!?\[[^\]]*\]\()([^)\s]+)(\))")
_HTML_RE = re.compile(r'(\b(?:src|srcset|href)=")([^"]+)(")')


def tag_for(version: str) -> str:
    """The git tag a version is released under; ``main`` for development versions."""
    if ".dev" in version or "+" in version:
        return "main"
    m = re.fullmatch(r"(\d+\.\d+\.\d+)(?:(a|b|rc)(\d+))?", version)
    if m is None:
        return "main"
    base, pre, num = m.groups()
    return f"v{base}-{pre}{num}" if pre else f"v{base}"


def _absolute(target: str, ref: str) -> str:
    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith(("#", "//")):
        return target  # absolute URL, mailto:, or an in-page anchor
    path = target.removeprefix("./")
    bare = path.split("#", 1)[0].split("?", 1)[0]
    if bare.lower().endswith(IMAGE_SUFFIXES):
        return f"{RAW}/{ref}/{path}"
    return f"{BLOB}/{ref}/{path}"


def pin_links(text: str, version: str) -> str:
    """README text with relative images and links made absolute at the version's tag."""
    ref = tag_for(version)
    text = _MD_RE.sub(lambda m: m.group(1) + _absolute(m.group(2), ref) + m.group(3), text)
    return _HTML_RE.sub(lambda m: m.group(1) + _absolute(m.group(2), ref) + m.group(3), text)


def read_version(root: Path) -> str:
    """The version string from src/scrapewatch/_version.py."""
    text = (root / "src" / "scrapewatch" / "_version.py").read_text("utf-8")
    m = _VERSION_RE.search(text)
    if m is None:
        raise ValueError("no __version__ in src/scrapewatch/_version.py")
    return m.group(1)


class PinnedReadmeHook(MetadataHookInterface):
    """Sets ``readme`` from README.md with links pinned to the release tag."""

    PLUGIN_NAME = "custom"

    def update(self, metadata: dict[str, Any]) -> None:
        """Fill the dynamic ``readme`` field."""
        root = Path(self.root)
        text = (root / "README.md").read_text("utf-8")
        metadata["readme"] = {
            "content-type": "text/markdown",
            "text": pin_links(text, read_version(root)),
        }
