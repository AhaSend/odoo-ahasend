# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    ahasend_inbox_count = fields.Integer(
        string="Test inbox",
        compute="_compute_ahasend_inbox_count",
        groups="mail_sandbox_ahasend_inbox.group_ahasend_inbox",
    )

    def _compute_ahasend_inbox_count(self):
        counts = dict(
            self.env["ahasend.inbox.message"]._read_group(
                [("partner_id", "in", self.ids)], ["partner_id"], ["__count"]
            )
        )
        for partner in self:
            partner.ahasend_inbox_count = counts.get(partner, 0)

    def action_ahasend_inbox(self):
        """Open the test inbox with the email sent to this contact."""
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "ahasend_inbox",
            "name": self.env._("Test inbox"),
            "params": {"query": f"to:{self.email_normalized or self.email or ''}"},
        }
