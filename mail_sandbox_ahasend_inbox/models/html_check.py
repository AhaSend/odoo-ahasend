# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""HTML compatibility check of an email against the caniemail.com data.

The approach follows the HTML check of Mailpit (MIT licensed): find the HTML
and CSS features an email uses, look up how many email clients support each
one, and weigh the result by how often the feature occurs.
"""

import functools
import json
import re
from pathlib import Path

from lxml import html as lxml_html

DATA_FILE = Path(__file__).parent.parent / "data" / "caniemail.json"

# Features found with an XPath expression
HTML_TESTS = {
    "html-object": "//object | //embed",
    "html-link": "//link",
    "html-hr": "//hr",
    "html-dialog": "//dialog",
    "html-srcset": "//*[@srcset]",
    "html-picture": "//picture",
    "html-svg": "//svg",
    "html-progress": "//progress",
    "html-required": "//*[@required]",
    "html-meter": "//meter",
    "html-audio": "//audio",
    "html-form": "//form",
    "html-button-reset": "//button[@type='reset']",
    "html-button-submit": "//button[@type='submit'] | //input[@type='submit']",
    "html-input-submit": "//input[@type='submit']",
    "html-base": "//base",
    "html-input-checkbox": "//input[@type='checkbox']",
    "html-input-hidden": "//*[@type='hidden']",
    "html-input-radio": "//input[@type='radio']",
    "html-input-text": "//input[@type='text']",
    "html-video": "//video",
    "html-semantics": " | ".join(
        f"//{tag}"
        for tag in (
            "article",
            "aside",
            "details",
            "figcaption",
            "figure",
            "footer",
            "header",
            "main",
            "mark",
            "nav",
            "section",
            "summary",
            "time",
        )
    ),
    "html-select": "//select",
    "html-textarea": "//textarea",
    "html-anchor-links": "//a[starts-with(@href, '#')]",
    "html-style": "//style",
    "html-image-maps": "//map | //img[@usemap]",
    "html-marquee": "//marquee",
}

# HTML attributes that set a style
STYLE_ATTRIBUTES = {
    "bgcolor": "css-background-color",
    "background": "css-background",
    "border": "css-border",
    "height": "css-height",
    "width": "css-width",
}

# Image formats, by the address of the image
IMAGE_TESTS = {
    "image-apng": re.compile(r"\.apng$", re.I),
    "image-avif": re.compile(r"\.avif$", re.I),
    "image-base64": re.compile(r"^data:image/", re.I),
    "image-bmp": re.compile(r"\.bmp$", re.I),
    "image-gif": re.compile(r"\.gif$", re.I),
    "image-heif": re.compile(r"\.heif$", re.I),
    "image-ico": re.compile(r"\.ico$", re.I),
    "image-svg": re.compile(r"\.svg$", re.I),
    "image-tiff": re.compile(r"\.tiff?$", re.I),
    "image-webp": re.compile(r"\.webp$", re.I),
}

# CSS that is found by its value, not its property name
CSS_VALUE_TESTS = {
    "css-display-flex": re.compile(r"display\s*:\s*flex\b", re.I),
    "css-display-grid": re.compile(r"display\s*:\s*grid\b", re.I),
    "css-display-none": re.compile(r"display\s*:\s*none\b", re.I),
    "css-important": re.compile(r"!important\b", re.I),
    "css-rgb": re.compile(r"\brgb\(", re.I),
    "css-rgba": re.compile(r"\brgba\(", re.I),
    "css-unit-calc": re.compile(r"\bcalc\(", re.I),
    "css-linear-gradient": re.compile(r"\blinear-gradient\(", re.I),
    "css-radial-gradient": re.compile(r"\bradial-gradient\(", re.I),
    "css-conic-gradient": re.compile(r"\bconic-gradient\(", re.I),
    "css-variables": re.compile(r"(?:^|[;{\s])--[\w-]+\s*:|\bvar\(", re.I),
    "css-unit-rem": re.compile(r"\b\d+(?:\.\d+)?rem\b"),
    "css-unit-vh": re.compile(r"\b\d+(?:\.\d+)?vh\b"),
    "css-unit-vw": re.compile(r"\b\d+(?:\.\d+)?vw\b"),
    "css-unit-vmin": re.compile(r"\b\d+(?:\.\d+)?vmin\b"),
    "css-unit-vmax": re.compile(r"\b\d+(?:\.\d+)?vmax\b"),
    "css-unit-ch": re.compile(r"\b\d+(?:\.\d+)?ch\b"),
    "css-unit-initial": re.compile(r":\s*initial\b", re.I),
}

# CSS that only occurs in a <style> block
CSS_BLOCK_TESTS = {
    "css-at-font-face": re.compile(r"@font-face\b", re.I),
    "css-at-import": re.compile(r"@import\b", re.I),
    "css-at-keyframes": re.compile(r"@keyframes\b", re.I),
    "css-at-media": re.compile(r"@media\b", re.I),
    "css-at-supports": re.compile(r"@supports\b", re.I),
    "css-pseudo-class-active": re.compile(r":active\b"),
    "css-pseudo-class-checked": re.compile(r":checked\b"),
    "css-pseudo-class-first-child": re.compile(r":first-child\b"),
    "css-pseudo-class-first-of-type": re.compile(r":first-of-type\b"),
    "css-pseudo-class-focus": re.compile(r":focus\b"),
    "css-pseudo-class-has": re.compile(r":has\("),
    "css-pseudo-class-hover": re.compile(r":hover\b"),
    "css-pseudo-class-lang": re.compile(r":lang\("),
    "css-pseudo-class-last-child": re.compile(r":last-child\b"),
    "css-pseudo-class-last-of-type": re.compile(r":last-of-type\b"),
    "css-pseudo-class-link": re.compile(r":link\b"),
    "css-pseudo-class-not": re.compile(r":not\("),
    "css-pseudo-class-nth-child": re.compile(r":nth-child\("),
    "css-pseudo-class-nth-last-child": re.compile(r":nth-last-child\("),
    "css-pseudo-class-nth-last-of-type": re.compile(r":nth-last-of-type\("),
    "css-pseudo-class-nth-of-type": re.compile(r":nth-of-type\("),
    "css-pseudo-class-only-child": re.compile(r":only-child\b"),
    "css-pseudo-class-only-of-type": re.compile(r":only-of-type\b"),
    "css-pseudo-class-target": re.compile(r":target\b"),
    "css-pseudo-class-visited": re.compile(r":visited\b"),
    "css-pseudo-element-after": re.compile(r"::?after\b"),
    "css-pseudo-element-before": re.compile(r"::?before\b"),
    "css-pseudo-element-first-letter": re.compile(r"::?first-letter\b"),
    "css-pseudo-element-first-line": re.compile(r"::?first-line\b"),
    "css-pseudo-element-marker": re.compile(r"::marker\b"),
    "css-pseudo-element-placeholder": re.compile(r"::placeholder\b"),
}

PROPERTY = re.compile(r"(?:^|[;{\s])([a-zA-Z-]+)\s*:")
STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style>", re.I | re.S)
MARKDOWN_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
NOTE = re.compile(r"#(\d+)\s*$")


@functools.cache
def _data():
    with DATA_FILE.open(encoding="utf-8") as file:
        data = json.load(file)
    data["by_slug"] = {feature["slug"]: feature for feature in data["data"]}
    return data


def platforms():
    """Return the platforms of the data, as (key, name) pairs."""
    return sorted(_data()["nicenames"]["platform"].items(), key=lambda item: item[1])


def _plain(markdown):
    """Show a caniemail description as text: links keep their label."""
    return MARKDOWN_LINK.sub(r"\1", markdown or "").replace("`", "").strip()


def _properties(css):
    """Return the CSS property names in a style attribute or block."""
    return {name.lower() for name in PROPERTY.findall(css or "")}


def _feature_result(slug, found, limit_platforms):
    data = _data()
    feature = data["by_slug"].get(slug)
    if not feature:
        return None
    families = data["nicenames"]["family"]
    platform_names = data["nicenames"]["platform"]
    results = []
    counts = {"yes": 0, "no": 0, "partial": 0}
    for family, stats in sorted(feature["stats"].items()):
        for platform, versions in sorted(stats.items()):
            if limit_platforms and platform not in limit_platforms:
                continue
            for version, support in versions.items():
                if support == "y":
                    state = "yes"
                elif support == "n":
                    state = "no"
                else:
                    state = "partial"
                counts[state] += 1
                note = NOTE.search(support or "")
                results.append(
                    {
                        "name": f"{families.get(family, family)} "
                        f"{platform_names.get(platform, platform)} ({version})",
                        "support": state,
                        "note": _plain(
                            feature["notes_by_num"].get(note.group(1), "")
                            if note
                            else ""
                        ),
                    }
                )
    total = sum(counts.values())
    if not total:
        return None
    return {
        "slug": slug,
        "title": feature["title"],
        "url": feature["url"],
        "category": feature["category"],
        "description": _plain(feature["description"]),
        "found": found,
        "supported": counts["yes"] / total * 100,
        "partial": counts["partial"] / total * 100,
        "unsupported": counts["no"] / total * 100,
        "results": results,
    }


def _add(found, slug, count=1):
    found[slug] = found.get(slug, 0) + count


def _html_features(document, found):
    """Count the HTML elements, attributes and image formats of an email."""
    for slug, xpath in HTML_TESTS.items():
        count = len(document.xpath(xpath))
        if count:
            _add(found, slug, count)
    for attribute, slug in STYLE_ATTRIBUTES.items():
        count = len(document.xpath(f"//*[@{attribute}]"))
        if count:
            _add(found, slug, count)
    for image in document.xpath("//img[@src]"):
        source = image.get("src", "").split("?")[0]
        for slug, pattern in IMAGE_TESTS.items():
            if pattern.search(source):
                _add(found, slug)


def _css_features(css, tests, found, count_all):
    """Count the CSS properties and values in a style attribute or block.

    :param count_all: count every occurrence of a value test, not one
    """
    by_slug = _data()["by_slug"]
    for name in _properties(css):
        if f"css-{name}" in by_slug:
            _add(found, f"css-{name}")
    for slug, pattern in tests.items():
        count = len(pattern.findall(css)) if count_all else bool(pattern.search(css))
        if count:
            _add(found, slug, int(count))


def _find_features(document, html):
    """Count the HTML and CSS features of caniemail that an email uses.

    :return: a dict with the number of occurrences of each feature slug
    """
    found = {}
    _html_features(document, found)
    # Inline styles: one node per occurrence
    for node in document.xpath("//*[@style]"):
        _css_features(node.get("style", ""), CSS_VALUE_TESTS, found, False)
    # Style blocks: each occurrence counts once
    for block in STYLE_BLOCK.findall(html):
        tests = {**CSS_VALUE_TESTS, **CSS_BLOCK_TESTS}
        _css_features(block, tests, found, True)
    return found


def check(html, limit_platforms=None):
    """Check how well email clients support the HTML of an email.

    :param limit_platforms: platform keys to count, such as ``outlook-com``;
        all platforms when empty
    :return: a dict with the total score, the number of nodes and a warning
        for each feature that is not supported everywhere
    """
    response = {
        "nodes": 0,
        "supported": 100.0,
        "partial": 0.0,
        "unsupported": 0.0,
        "warnings": [],
        "platforms": platforms(),
        "data_date": _data()["last_update_date"][:10],
    }
    if not html or not html.strip():
        return response
    try:
        document = lxml_html.document_fromstring(html)
    except Exception:  # pylint: disable=broad-except
        return response
    nodes = [
        node
        for node in document.iter()
        if isinstance(node.tag, str) and node.tag not in ("html", "head", "meta")
    ]
    response["nodes"] = len(nodes)
    partial = unsupported = 0.0
    for slug, count in _find_features(document, html).items():
        result = _feature_result(slug, count, set(limit_platforms or ()))
        if not result or (not result["partial"] and not result["unsupported"]):
            continue
        response["warnings"].append(result)
        if response["nodes"]:
            weight = min(count, response["nodes"]) / response["nodes"]
            partial = max(partial, result["partial"] * weight)
            unsupported = max(unsupported, result["unsupported"] * weight)
    response["partial"] = partial
    response["unsupported"] = unsupported
    response["supported"] = max(0.0, 100 - partial - unsupported)
    response["warnings"].sort(
        key=lambda warning: (warning["unsupported"] + warning["partial"])
        * warning["found"],
        reverse=True,
    )
    return response
