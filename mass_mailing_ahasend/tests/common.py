# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.addons.mail_ahasend.tests.common import ACCOUNT_ID, json_response
from odoo.addons.mail_ahasend.tests.common import configure as configure_base

MARKETING_DOMAIN = "news.example.com"


def configure(env):
    """Set known AhaSend settings, whatever the database already holds."""
    configure_base(
        env,
        **{
            "ahasend.marketing_domain": False,
            "ahasend.marketing_from": False,
            "ahasend.marketing_credential_id": False,
            "ahasend.marketing_server_id": False,
            "ahasend.webhook_id": False,
            "mass_mailing.outgoing_mail_server": False,
            "mass_mailing.mail_server_id": False,
            "web.base.url": "https://odoo.example.com",
        },
    )


class FakeAhaSend:
    """Answer the calls of the modules like the AhaSend Management API."""

    def __init__(self, **domain):
        # The marketing domain as AhaSend describes it; None: no such domain
        self.domain = {
            "domain": MARKETING_DOMAIN,
            "dns_valid": True,
            "sending_type": "marketing",
            "paused": False,
            **domain,
        }
        self.calls = []
        self.get_domain_status = 200
        self.delete_status = 204

    def __call__(self, method, url, **kwargs):
        path = url.split(f"/accounts/{ACCOUNT_ID}", 1)[1]
        self.calls.append((method, path, kwargs.get("json")))
        if path.startswith("/domains/"):
            if self.domain is None:
                return json_response({"message": "domain not found"}, 404)
            if method == "GET":
                if self.get_domain_status != 200:
                    return json_response({"message": "error"}, self.get_domain_status)
                return json_response(self.domain)
            raise AssertionError("Odoo must not change a domain in AhaSend")
        if method == "POST" and path == "/smtp-credentials":
            return json_response(
                {"id": "cred-1", "username": "smtp-user", "password": "smtp-password"},
                201,
            )
        if method == "DELETE" and path.startswith("/smtp-credentials/"):
            if self.delete_status == 404:
                return json_response({"message": "not found"}, 404)
            return json_response(None, 204)
        if method == "PUT" and path.startswith("/webhooks/"):
            return json_response({"id": path.rsplit("/", 1)[1]})
        raise AssertionError(f"Unexpected AhaSend call: {method} {path}")

    def called(self, method, path):
        """Return the JSON bodies of the calls of ``method`` to ``path``."""
        return [
            body
            for call_method, call_path, body in self.calls
            if call_method == method and call_path == path
        ]
