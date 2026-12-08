# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "AhaSend test inbox",
    "summary": "Read the email of test copies in Odoo, loaded from AhaSend",
    "version": "19.0.1.0.0",
    "category": "Social Network",
    "website": "https://github.com/AhaSend/odoo-ahasend",
    "author": "AhaSend B.V.",
    "maintainers": ["MarkNLD"],
    "development_status": "Beta",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["mail_sandbox_ahasend"],
    "external_dependencies": {"python": ["lxml", "requests"]},
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/ahasend_inbox_views.xml",
        "views/res_partner_views.xml",
        "wizards/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mail_sandbox_ahasend_inbox/static/src/**/*",
        ],
    },
}
