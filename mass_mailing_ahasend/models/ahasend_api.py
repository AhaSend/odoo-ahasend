# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class AhaSendApi(models.AbstractModel):
    _inherit = "ahasend.api"

    @api.model
    def _ahasend_domains(self):
        # With a sending domain set, the webhook and the credentials are
        # limited to it: they must cover the marketing domain as well
        domains = super()._ahasend_domains()
        marketing_domain = self.env["ir.mail_server"]._ahasend_marketing_domain()
        if domains and marketing_domain and marketing_domain not in domains:
            domains = [*domains, marketing_domain]
        return domains
