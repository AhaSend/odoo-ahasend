# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import re

from odoo import http
from odoo.http import request


class AhaSendInboxController(http.Controller):
    @http.route(
        "/ahasend_inbox/<int:message_id>/eml",
        type="http",
        auth="user",
        methods=["GET"],
    )
    def download_eml(self, message_id):
        """Download the source of a test email, to open it in a mail program."""
        messages = request.env["ahasend.inbox.message"]
        messages._inbox_check_access()
        message = messages.browse(message_id).exists()
        if not message:
            raise request.not_found()
        if message.content_state == "pending":
            message._inbox_load_content()
        if not message.exists() or not message.raw:
            raise request.not_found()
        name = re.sub(r"[^\w .-]", "", message.subject or "email").strip()[:80]
        return request.make_response(
            base64.b64decode(message.raw),
            headers=[
                ("Content-Type", "message/rfc822"),
                (
                    "Content-Disposition",
                    http.content_disposition(f"{name or 'email'}.eml"),
                ),
            ],
        )

    @http.route(
        "/ahasend_inbox/<int:message_id>/screenshot",
        type="http",
        auth="user",
        methods=["GET"],
    )
    def screenshot(self, message_id, width=600):
        """An image of the HTML of a test email, as a recipient sees it."""
        messages = request.env["ahasend.inbox.message"]
        messages._inbox_check_access()
        message = messages.browse(message_id).exists()
        if not message:
            raise request.not_found()
        image = message._inbox_screenshot(width=int(width))
        if not image:
            raise request.not_found()
        return request.make_response(
            image,
            headers=[
                ("Content-Type", "image/png"),
                (
                    "Content-Disposition",
                    http.content_disposition(f"email-{message.id}-{width}.png"),
                ),
            ],
        )
