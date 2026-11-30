# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from random import randint

from odoo import api, fields, models


class AhaSendInboxTag(models.Model):
    _name = "ahasend.inbox.tag"
    _description = "AhaSend test inbox tag"
    _order = "name"

    name = fields.Char(required=True)
    color = fields.Integer(default=lambda self: randint(1, 11))

    _sql_constraints = [
        (
            "name_unique",
            "UNIQUE(name)",
            "A tag of the test inbox with this name exists already.",
        )
    ]

    @api.model
    def _inbox_get_or_create(self, names):
        """Return the tags with these names, created when they do not exist."""
        names = list(dict.fromkeys(name.strip() for name in names if name.strip()))
        tags = self.search([("name", "in", names)])
        missing = [name for name in names if name not in tags.mapped("name")]
        if missing:
            tags |= self.create([{"name": name} for name in missing])
        return tags
