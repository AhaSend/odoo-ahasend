# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import MagicMock, patch

import requests

from odoo.tests import BaseCase, tagged

from ..models import html_check, link_check

HTML = """<html><head><style>
@media (max-width: 600px) { .a { display: flex; } }
.b:hover { color: red; }
</style></head><body>
<div style="display: flex; background-color: #fff">
<img src="https://example.com/logo.webp">
<a href="https://example.com/ok">ok</a>
<a href="https://example.com/broken">broken</a>
<a href="https://example.com/unsubscribe?token=1">unsubscribe</a>
<a href="mailto:info@example.com">mail</a>
<a href="#top">top</a>
</div></body></html>"""


@tagged("post_install", "-at_install")
class TestHtmlCheck(BaseCase):
    def test_check_finds_features(self):
        result = html_check.check(HTML)
        slugs = {warning["slug"] for warning in result["warnings"]}
        self.assertIn("css-display-flex", slugs)
        self.assertIn("css-at-media", slugs)
        self.assertIn("image-webp", slugs)
        self.assertIn("html-anchor-links", slugs)
        self.assertGreater(result["nodes"], 5)
        self.assertLess(result["supported"], 100)
        self.assertAlmostEqual(
            result["supported"] + result["partial"] + result["unsupported"], 100
        )
        warning = next(w for w in result["warnings"] if w["slug"] == "css-display-flex")
        self.assertTrue(warning["results"])
        self.assertTrue(warning["url"].startswith("https://www.caniemail.com"))

    def test_check_limited_platforms(self):
        result = html_check.check(HTML, ["outlook-com"])
        for warning in result["warnings"]:
            for platform_result in warning["results"]:
                self.assertIn("Outlook.com", platform_result["name"])

    def test_check_empty(self):
        self.assertEqual(html_check.check("")["supported"], 100)
        self.assertTrue(html_check.platforms())

    def test_extract_links(self):
        links = link_check.extract(HTML, "See https://example.com/text.")
        urls = [link["url"] for link in links]
        self.assertIn("https://example.com/logo.webp", urls)
        self.assertIn("https://example.com/text", urls)
        self.assertNotIn("mailto:info@example.com", urls)
        self.assertNotIn("#top", urls)

    def test_check_links(self):
        def head(url, **kwargs):
            if "broken" in url:
                raise requests.ConnectionError("down")
            response = MagicMock(status_code=200, reason="OK")
            return response

        with patch.object(link_check.requests, "head", side_effect=head) as mock:
            result = link_check.check(HTML)
        opened = {call.args[0] for call in mock.call_args_list}
        self.assertNotIn("https://example.com/unsubscribe?token=1", opened)
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["skipped"], 1)
