"""WordPress catalog client (carreras.una.ac.cr) and pure helpers.

Protocol measured in spike 07: ``GET /wp-json/wp/v2/posts`` paginated with
``per_page=100`` (140 posts), taxonomies ``campus`` (8), ``grado_academico``
(5) and ``categories`` (61). Every post carries campus, degree and a DSpace
link in ``content.rendered``.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from src.infra.una_api.client import UnaApiClient

WP_BASE_URL = "https://www.carreras.una.ac.cr"
POST_FIELDS = (
    "id,date,modified,slug,link,title,content,campus,grado_academico,categories"
)
_HANDLE_RE = re.compile(r"/(?:bitstream/)?handle/unadocs/(\d+)")
_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


def clean_wp_title(value: Any) -> str:
    """Strip tags/entities from a WP rendered title."""
    text = _TAG_RE.sub(" ", str(value or ""))
    text = html.unescape(text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def extract_dspace_handle_ids(content_rendered: Any) -> list[str]:
    """Return DSpace item ids linked from WP post HTML, in order, deduped.

    Handles both item-page links (``/handle/unadocs/<id>``) and direct
    bitstream links (``/bitstream/handle/unadocs/<id>/<file>.pdf``); the
    bitstream pattern is matched first so ids are not double counted.
    """
    raw = html.unescape(str(content_rendered or ""))
    ordered = [match.group(1) for match in _HANDLE_RE.finditer(raw)]
    seen: set[str] = set()
    result: list[str] = []
    for handle in ordered:
        if handle not in seen:
            seen.add(handle)
            result.append(handle)
    return result


class WpClient(UnaApiClient):
    """Downloader for the WP posts and taxonomies of the UNA catalog."""

    def __init__(self) -> None:
        super().__init__()

    def _fetch_paginated(
        self, path: str, params: dict[str, Any] | None = None
    ) -> tuple[list[Any], dict[str, str]]:
        items: list[Any] = []
        headers: dict[str, str] = {}
        page = 1
        while True:
            query = {"per_page": 100, "page": page, **(params or {})}
            response = self.get_with_retries(f"{WP_BASE_URL}{path}", params=query)
            headers = {
                "x-wp-total": response.headers.get("X-WP-Total", ""),
                "x-wp-total-pages": response.headers.get("X-WP-TotalPages", ""),
            }
            payload = response.json()
            if not isinstance(payload, list) or not payload:
                break
            items.extend(payload)
            if len(payload) < 100:
                break
            page += 1
        return items, headers

    def fetch_posts(self) -> tuple[list[dict[str, Any]], dict[str, str]]:
        items, headers = self._fetch_paginated(
            "/wp-json/wp/v2/posts", {"_fields": POST_FIELDS}
        )
        return [item for item in items if isinstance(item, dict)], headers

    def fetch_taxonomies(self) -> dict[str, list[dict[str, Any]]]:
        taxonomies: dict[str, list[dict[str, Any]]] = {}
        for name in ("campus", "grado_academico", "categories"):
            items, _ = self._fetch_paginated(f"/wp-json/wp/v2/{name}")
            taxonomies[name] = [item for item in items if isinstance(item, dict)]
        return taxonomies

    def download_raw(self, raw_dir: Path) -> dict[str, Any]:
        """Download posts and taxonomies into ``raw_dir/wp``."""
        wp_dir = raw_dir / "wp"
        wp_dir.mkdir(parents=True, exist_ok=True)
        posts, headers = self.fetch_posts()
        taxonomies = self.fetch_taxonomies()
        (wp_dir / "posts.json").write_text(
            json.dumps(posts, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (wp_dir / "taxonomies.json").write_text(
            json.dumps(taxonomies, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        meta = {
            "posts": len(posts),
            "x_wp_total": headers.get("x-wp-total", ""),
            "x_wp_total_pages": headers.get("x-wp-total-pages", ""),
            "taxonomies": {name: len(rows) for name, rows in taxonomies.items()},
        }
        (wp_dir / "meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return meta
