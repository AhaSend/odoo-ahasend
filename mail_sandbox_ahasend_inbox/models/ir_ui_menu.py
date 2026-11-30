# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class IrUiMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        # The test inbox shows only in a database whose email goes to the
        # AhaSend sandbox: elsewhere it would stay empty
        result = super()._load_menus_blacklist()
        if not self.env["ahasend.inbox.message"]._inbox_is_test_database():
            menu = self.env.ref(
                "mail_sandbox_ahasend_inbox.menu_ahasend_inbox_root",
                raise_if_not_found=False,
            )
            if menu:
                result = list(result) + [menu.id]
        return result
