# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Email Marketing through AhaSend",
    "summary": "Send mailings from a marketing domain of their own in AhaSend",
    "version": "18.0.1.0.0",
    "category": "Marketing/Email Marketing",
    "website": "https://github.com/AhaSend/odoo-ahasend",
    "author": "AhaSend B.V.",
    "maintainers": ["MarkNLD"],
    "development_status": "Beta",
    "license": "AGPL-3",
    "application": False,
    "installable": True,
    "depends": ["mail_ahasend", "mass_mailing"],
    "data": [
        "views/mailing_mailing_views.xml",
        "wizards/res_config_settings_views.xml",
    ],
}
