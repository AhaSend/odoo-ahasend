# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ipaddress
import re

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.ahasend_inbox_message import DEFAULT_KEEP_DAYS

# The most entries AhaSend takes in the IP allow list of a key
MAX_IP_ENTRIES = 100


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
    mail_sandbox_ahasend_inbox_ip_allow_list = fields.Char(
        string="Test inbox key works from",
        config_parameter="ahasend.inbox_ip_allow_list",
        help="The IP addresses or ranges, such as 203.0.113.4 or "
        "198.51.100.0/24, of the servers that run test copies, separated by "
        "commas. The test inbox key then works from those addresses only, so "
        "a key that leaks cannot be used elsewhere. Empty lets the key work "
        "from any address. Odoo applies a change to a key it created; for a "
        "key filled in by hand, set the list in the AhaSend dashboard.",
    )
    mail_sandbox_ahasend_inbox_is_test = fields.Boolean(
        compute="_compute_mail_sandbox_ahasend_inbox_is_test"
    )

    def _compute_mail_sandbox_ahasend_inbox_is_test(self):
        is_test = self.env["ahasend.inbox.message"]._inbox_is_test_database()
        for settings in self:
            settings.mail_sandbox_ahasend_inbox_is_test = is_test

    @api.model
    def _ahasend_inbox_ip_list(self, value):
        """Read an IP allow list as AhaSend stores it.

        :param value: IP addresses and CIDR ranges, separated by commas,
            spaces or new lines
        :return: the entries in CIDR form, without duplicates
        :raise UserError: for an entry that is no address or range, a range
            that allows every address, or too many entries
        """
        entries = []
        for entry in re.split(r"[\s,;]+", value or ""):
            if not entry:
                continue
            try:
                network = ipaddress.ip_network(entry, strict=False)
            except ValueError:
                raise UserError(
                    self.env._(
                        "%(entry)s is no IP address or range. Write an "
                        "address such as 203.0.113.4 or a range such as "
                        "198.51.100.0/24.",
                        entry=entry,
                    )
                ) from None
            if network.prefixlen == 0:
                raise UserError(
                    self.env._(
                        "%(entry)s allows every address. Leave the list empty instead.",
                        entry=entry,
                    )
                )
            if str(network) not in entries:
                entries.append(str(network))
        if len(entries) > MAX_IP_ENTRIES:
            raise UserError(
                self.env._(
                    "AhaSend takes at most %(count)s addresses or ranges.",
                    count=MAX_IP_ENTRIES,
                )
            )
        return entries

    def set_values(self):
        icp = self.env["ir.config_parameter"].sudo()
        was_test = self.env["ahasend.inbox.message"]._inbox_is_test_database()
        old_key = icp.get_param("ahasend.inbox_api_key")
        old_ips = icp.get_param("ahasend.inbox_ip_allow_list") or ""
        for settings in self:
            ips = settings._ahasend_inbox_ip_list(
                settings.mail_sandbox_ahasend_inbox_ip_allow_list
            )
            settings.mail_sandbox_ahasend_inbox_ip_allow_list = ", ".join(ips)
        res = super().set_values()
        new_ips = icp.get_param("ahasend.inbox_ip_allow_list") or ""
        if new_ips != old_ips:
            self._ahasend_inbox_apply_ip_list()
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
        body = {
            "label": f"Odoo test inbox ({self.env.cr.dbname})",
            "scopes": scopes,
        }
        ips = self._ahasend_inbox_ip_list(icp.get_param("ahasend.inbox_ip_allow_list"))
        if ips:
            body["ip_allow_list"] = ips
        key = api_helper._ahasend_request("POST", "/api-keys", json=body)
        secret = key.get("secret_key")
        if not secret:
            raise UserError(
                self.env._("AhaSend created the key but did not return its secret.")
            )
        icp.set_param("ahasend.inbox_api_key", secret)
        icp.set_param("ahasend.inbox_api_key_id", key.get("id") or False)
        return {"type": "ir.actions.client", "tag": "reload"}

    @api.model
    def _ahasend_inbox_apply_ip_list(self):
        """Give the test inbox key that Odoo created the IP allow list of the
        settings. A key filled in by hand, or a copy without the API key of
        the settings, is left as it is."""
        icp = self.env["ir.config_parameter"].sudo()
        key_id = icp.get_param("ahasend.inbox_api_key_id")
        if not key_id or not icp.get_param("ahasend.api_key"):
            return False
        api_helper = self.env["ahasend.api"]
        api_helper._ahasend_check_admin()
        ips = self._ahasend_inbox_ip_list(icp.get_param("ahasend.inbox_ip_allow_list"))
        # The list replaces the one of the key; an empty list removes it
        api_helper._ahasend_request(
            "PUT", f"/api-keys/{key_id}", json={"ip_allow_list": ips}
        )
        return True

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
