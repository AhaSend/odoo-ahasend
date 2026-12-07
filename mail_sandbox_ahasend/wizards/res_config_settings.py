# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.exceptions import UserError

from ..models.ir_mail_server import SANDBOX_MODE_ALWAYS, SANDBOX_MODE_AUTO


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    mail_sandbox_ahasend_smtp_user = fields.Char(
        string="AhaSend sandbox SMTP username",
        config_parameter="ahasend.sandbox_smtp_user",
        help="Username of an AhaSend SMTP credential in sandbox mode. Copies "
        "of this database send their email with it.",
    )
    mail_sandbox_ahasend_smtp_password = fields.Char(
        string="AhaSend sandbox SMTP password",
        config_parameter="ahasend.sandbox_smtp_password",
    )
    mail_sandbox_ahasend_mode = fields.Selection(
        selection=[
            (SANDBOX_MODE_AUTO, "Automatic: only from copies of this database"),
            (SANDBOX_MODE_ALWAYS, "Always: this database too, nothing is delivered"),
        ],
        string="AhaSend sandbox mode",
        config_parameter="ahasend.sandbox_mode",
        help="Automatic sends email to the test inbox in AhaSend only from a "
        "copy of this database that Odoo neutralized. Always also sends all "
        "email of this database to the test inbox, for example to test before "
        "a go-live: nothing is delivered until you set it back to Automatic.",
    )
    mail_sandbox_ahasend_is_copy = fields.Boolean(
        string="This database is a neutralized copy",
        compute="_compute_mail_sandbox_ahasend_is_copy",
    )
    mail_sandbox_ahasend_is_forced = fields.Boolean(
        string="All email goes to the AhaSend sandbox",
        compute="_compute_mail_sandbox_ahasend_is_copy",
    )

    def _compute_mail_sandbox_ahasend_is_copy(self):
        mail_servers = self.env["ir.mail_server"]
        is_copy = mail_servers._ahasend_is_copy()
        is_forced = mail_servers._ahasend_sandbox_is_forced()
        for settings in self:
            settings.mail_sandbox_ahasend_is_copy = is_copy
            settings.mail_sandbox_ahasend_is_forced = is_forced

    def get_values(self):
        res = super().get_values()
        res["mail_sandbox_ahasend_mode"] = (
            res.get("mail_sandbox_ahasend_mode") or SANDBOX_MODE_AUTO
        )
        return res

    def set_values(self):
        for settings in self:
            if settings.mail_sandbox_ahasend_mode == SANDBOX_MODE_ALWAYS and not (
                settings.mail_sandbox_ahasend_smtp_user
                and settings.mail_sandbox_ahasend_smtp_password
            ):
                raise UserError(
                    self.env._(
                        "Turn on test copies before you send all email of "
                        "this database to the test inbox in AhaSend."
                    )
                )
        icp = self.env["ir.config_parameter"].sudo()
        mode_before = icp.get_param("ahasend.sandbox_mode") or SANDBOX_MODE_AUTO
        res = super().set_values()
        self.env["ir.mail_server"]._ahasend_sandbox_mode_apply()
        if (icp.get_param("ahasend.sandbox_mode") or SANDBOX_MODE_AUTO) != mode_before:
            self._ahasend_sandbox_mode_changed()
        return res

    def _ahasend_sandbox_mode_changed(self):
        """Clear the caches that depend on the sandbox mode.

        The menus are cached per user (``ir.ui.menu.load_menus``) with the
        menus that are hidden baked in, and a system parameter does not clear
        that cache. Modules that show or hide a menu by the sandbox mode, such
        as the test inbox, need it cleared, or the running server keeps
        serving the old menus until it restarts.
        """
        self.env.registry.clear_cache()

    def action_ahasend_create_sandbox_credential(self):
        """Create a sandbox SMTP credential in AhaSend for the test copies."""
        self.ensure_one()
        self.execute()
        icp = self.env["ir.config_parameter"].sudo()
        if icp.get_param("ahasend.sandbox_smtp_user"):
            raise UserError(
                self.env._("A test-only login is already set. Remove it first.")
            )
        api_helper = self.env["ahasend.api"]
        domains = api_helper._ahasend_domains()
        body = {
            "name": f"Odoo test copies ({self.env.cr.dbname})",
            "sandbox": True,
            "scope": "scoped" if domains else "global",
        }
        if domains:
            body["domains"] = domains
        credential = api_helper._ahasend_request("POST", "/smtp-credentials", json=body)
        icp.set_param("ahasend.sandbox_smtp_user", credential.get("username"))
        icp.set_param("ahasend.sandbox_smtp_password", credential.get("password"))
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_ahasend_clear_sandbox_credential(self):
        """Forget the sandbox credential, so that copies send nothing again."""
        self.ensure_one()
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("ahasend.sandbox_smtp_user", False)
        icp.set_param("ahasend.sandbox_smtp_password", False)
        # Without the credential the sandbox cannot be forced: the email of
        # this database goes out normally again
        mode_before = icp.get_param("ahasend.sandbox_mode") or SANDBOX_MODE_AUTO
        icp.set_param("ahasend.sandbox_mode", SANDBOX_MODE_AUTO)
        self.env["ir.mail_server"]._ahasend_sandbox_mode_apply()
        if mode_before != SANDBOX_MODE_AUTO:
            self._ahasend_sandbox_mode_changed()
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_ahasend_sandbox_server_setup(self):
        """Send the email of this copy through the AhaSend sandbox now."""
        self.ensure_one()
        self.execute()
        mail_servers = self.env["ir.mail_server"]
        if not mail_servers._ahasend_is_copy():
            raise UserError(
                self.env._(
                    "This database is not a neutralized copy. Its email keeps "
                    "going out normally."
                )
            )
        if not mail_servers._ahasend_sandbox_server_setup():
            raise UserError(
                self.env._("Fill in the username and password of the test-only login.")
            )
        return {"type": "ir.actions.client", "tag": "reload"}
