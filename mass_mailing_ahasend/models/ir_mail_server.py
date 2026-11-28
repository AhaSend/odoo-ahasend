# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

MARKETING_SERVER_NAME = "AhaSend marketing"
MARKETING_HOST = "send.ahasend.com"
MARKETING_PORT = 587
# The connection encryption of the marketing server, as Odoo names it
MARKETING_ENCRYPTION = "starttls_strict"
# After the other mail servers: Odoo falls back on the first mail server
# when none matches the sender of an email, and that must not be this one
MARKETING_SEQUENCE = 100


class IrMailServer(models.Model):
    _inherit = "ir.mail_server"

    @api.model
    def _ahasend_marketing_domain(self):
        """Return the AhaSend domain that the mailings are sent from."""
        icp = self.env["ir.config_parameter"].sudo()
        return (icp.get_param("ahasend.marketing_domain") or "").strip().lower()

    @api.model
    def _ahasend_marketing_server(self, archived=False):
        """Return the mail server of the marketing domain.

        A neutralized copy of the database has this mail server archived.
        There, the mailings behave as when Email Marketing is not connected.

        :param archived: also return the mail server when it is archived
        :return: an empty recordset when Email Marketing is not connected to
            AhaSend
        """
        icp = self.env["ir.config_parameter"].sudo()
        if not icp.get_param("ahasend.marketing_credential_id"):
            return self.browse()
        try:
            server_id = int(icp.get_param("ahasend.marketing_server_id") or 0)
        except ValueError:
            return self.browse()
        server = self.sudo().with_context(active_test=False).browse(server_id).exists()
        return server if archived else server.filtered("active")
