# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.exceptions import UserError

from ..models.ahasend_inbox_message import DEFAULT_KEEP_DAYS


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    mail_sandbox_ahasend_inbox_api_key = fields.Char(
        string="Test inbox key",
        config_parameter="ahasend.inbox_api_key",
        help="An AhaSend API key that may only read messages. Test copies of "
        "this database take it with them and load their email with it.",
    )
    mail_sandbox_ahasend_inbox_keep_days = fields.Integer(
        string="Keep test email for",
        config_parameter="ahasend.inbox_keep_days",
        default=DEFAULT_KEEP_DAYS,
        help="The test inbox deletes email older than this number of days. "
        "0 keeps all email. AhaSend itself keeps the content of an email for "
        "a few days to a month, depending on the plan.",
    )
    mail_sandbox_ahasend_inbox_is_test = fields.Boolean(
        compute="_compute_mail_sandbox_ahasend_inbox_is_test"
    )

    def _compute_mail_sandbox_ahasend_inbox_is_test(self):
        is_test = self.env["ahasend.inbox.message"]._inbox_is_test_database()
        for settings in self:
            settings.mail_sandbox_ahasend_inbox_is_test = is_test

    def set_values(self):
        icp = self.env["ir.config_parameter"].sudo()
        was_test = self.env["ahasend.inbox.message"]._inbox_is_test_database()
        old_key = icp.get_param("ahasend.inbox_api_key")
        res = super().set_values()
        if icp.get_param("ahasend.inbox_api_key") != old_key:
            # A key filled in by hand: Odoo did not create it, so it does
            # not delete it either
            icp.set_param("ahasend.inbox_api_key_id", False)
        if self.env["ahasend.inbox.message"]._inbox_is_test_database() != was_test:
            # The test inbox menu shows only in test databases
            self.env.registry.clear_cache()
        return res

    def action_ahasend_inbox_create_key(self):
        """Create a read-only AhaSend API key for the test inbox of copies."""
        self.ensure_one()
        self.execute()
        api_helper = self.env["ahasend.api"]
        api_helper._ahasend_check_admin()
        icp = self.env["ir.config_parameter"].sudo()
        if icp.get_param("ahasend.inbox_api_key"):
            raise UserError(
                self.env._("The test inbox has a key already. Remove it first.")
            )
        domains = api_helper._ahasend_domains()
        scopes = (
            [f"messages:read:{{{domain}}}" for domain in domains]
            if domains
            else ["messages:read:all"]
        )
        key = api_helper._ahasend_request(
            "POST",
            "/api-keys",
            json={
                "label": f"Odoo test inbox ({self.env.cr.dbname})",
                "scopes": scopes,
            },
        )
        secret = key.get("secret_key")
        if not secret:
            raise UserError(
                self.env._("AhaSend created the key but did not return its secret.")
            )
        icp.set_param("ahasend.inbox_api_key", secret)
        icp.set_param("ahasend.inbox_api_key_id", key.get("id") or False)
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_ahasend_inbox_remove_key(self):
        """Forget the key of the test inbox, and delete it in AhaSend when
        Odoo created it."""
        self.ensure_one()
        icp = self.env["ir.config_parameter"].sudo()
        key_id = icp.get_param("ahasend.inbox_api_key_id")
        if key_id and icp.get_param("ahasend.api_key"):
            api_helper = self.env["ahasend.api"]
            api_helper._ahasend_check_admin()
            api_helper._ahasend_delete(f"/api-keys/{key_id}")
        icp.set_param("ahasend.inbox_api_key", False)
        icp.set_param("ahasend.inbox_api_key_id", False)
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_ahasend_inbox_open(self):
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "ahasend_inbox",
            "name": self.env._("Test inbox"),
        }
