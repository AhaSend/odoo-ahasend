# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Check the links and images of an email."""

import re
from concurrent.futures import ThreadPoolExecutor

import requests
from lxml import html as lxml_html

TIMEOUT = 10
WORKERS = 5
MAX_LINKS = 100
TEXT_LINK = re.compile(r"https?://[^\s<>\"')\]]+", re.I)
# Links that act when they are opened: checking them could unsubscribe the
# recipient or confirm an action, so they are listed but not opened
ACTION_WORDS = re.compile(
    r"unsubscribe|optout|opt-out|confirm|validate|verify|activate|approve|"
    r"accept|decline|cancel|delete|remove|signup|sign_up|reset_password|"
    r"/web/signup|/web/reset_password|/mail/unfollow|/mail/mailing/",
    re.I,
)


def extract(html, text=""):
    """Return the http(s) links and images of an email, without duplicates.

    :return: a list of dicts with ``url`` and ``kind`` (link or image)
    """
    seen = {}
    if html and html.strip():
        try:
            document = lxml_html.document_fromstring(html)
        except Exception:  # pylint: disable=broad-except
            document = None
        if document is not None:
            for node in document.xpath("//a[@href]"):
                seen.setdefault(node.get("href").strip(), "link")
            for node in document.xpath("//img[@src]"):
                seen.setdefault(node.get("src").strip(), "image")
    for url in TEXT_LINK.findall(text or ""):
        seen.setdefault(url.rstrip(".,;"), "link")
    return [
        {"url": url, "kind": kind}
        for url, kind in seen.items()
        if url.lower().startswith(("http://", "https://"))
    ][:MAX_LINKS]


def _check_one(item):
    url = item["url"]
    if item["kind"] == "link" and ACTION_WORDS.search(url):
        return dict(item, status=None, skipped=True, error=False)
    try:
        response = requests.head(url, allow_redirects=True, timeout=TIMEOUT)
        if response.status_code in (403, 405, 501):
            # Some servers refuse HEAD but answer GET
            response = requests.get(
                url, allow_redirects=True, timeout=TIMEOUT, stream=True
            )
            response.close()
        return dict(
            item,
            status=response.status_code,
            reason=response.reason,
            skipped=False,
            error=response.status_code >= 400,
        )
    except requests.RequestException as error:
        return dict(
            item,
            status=None,
            reason=str(error.__class__.__name__),
            skipped=False,
            error=True,
        )


def check(html, text=""):
    """Request every link and image of an email and report its status.

    Links that look like they act when opened, such as an unsubscribe or a
    confirmation link, are not requested.
    """
    items = extract(html, text)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(_check_one, items))
    return {
        "links": results,
        "errors": sum(1 for result in results if result["error"]),
        "skipped": sum(1 for result in results if result["skipped"]),
    }
