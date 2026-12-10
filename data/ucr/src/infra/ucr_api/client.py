"""ASP.NET postback helpers for the UCR consultation pages.

Both the GGH (guiahorarios.ucr.ac.cr) and the ORI Cortes page are classic
ASP.NET WebForms: every interaction is a POST carrying the hidden fields
(``__VIEWSTATE`` etc.), ``__EVENTTARGET``/``__EVENTARGUMENT`` and the current
value of every ``<select>``. Selects must be posted with their ``selected``
option value (not the first option), as the measured spike scripts proved.
"""

from __future__ import annotations

from typing import Any

import requests
from bs4 import BeautifulSoup

USER_AGENT = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "Chrome/120 Safari/537.36"
    )
}

HTTP_TIMEOUT = 120


def new_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(USER_AGENT)
    return session


def parse_page(html: str) -> dict[str, Any]:
    """Extract hidden fields, selects (with ``selected``) and links."""
    soup = BeautifulSoup(html, "lxml")
    hidden = {
        field["name"]: (field.get("value", "") or "")
        for field in soup.find_all("input")
        if field.get("type") == "hidden" and field.get("name")
    }
    selects: dict[str, Any] = {}
    for select in soup.find_all("select"):
        options = [
            {
                "value": option.get("value", ""),
                "text": option.get_text(" ", strip=True),
                "selected": option.has_attr("selected"),
            }
            for option in select.find_all("option")
        ]
        selects[select.get("id")] = {
            "options": options,
            "selected": next(
                (opt["value"] for opt in options if opt["selected"]), None
            ),
        }
    links = [
        {
            "id": link.get("id"),
            "text": link.get_text(" ", strip=True),
            "href": link.get("href"),
        }
        for link in soup.find_all("a")
        if link.get("id")
    ]
    return {"hidden": hidden, "selects": selects, "links": links, "soup": soup}


def postback(
    session: requests.Session,
    url: str,
    html: str,
    target: str,
    extra: dict[str, str] | None = None,
) -> requests.Response:
    """POST one WebForms postback for ``target`` from the current page."""
    page = parse_page(html)
    data: dict[str, str] = dict(page["hidden"])
    data["__EVENTTARGET"] = target
    data["__EVENTARGUMENT"] = ""
    for select_id, select in page["selects"].items():
        if select_id is None:
            continue
        if select["selected"] is not None:
            data[select_id] = select["selected"]
        elif select["options"]:
            data[select_id] = select["options"][0]["value"]
        else:
            data[select_id] = ""
    if extra:
        data.update(extra)
    response = session.post(url, data=data, timeout=HTTP_TIMEOUT)
    response.raise_for_status()
    return response


def get_page(session: requests.Session, url: str) -> str:
    response = session.get(url, timeout=HTTP_TIMEOUT)
    response.raise_for_status()
    return response.text
