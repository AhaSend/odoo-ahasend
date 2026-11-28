# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
import re

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools import email_domain_extract, email_normalize, formataddr

from ..models.ir_mail_server import (
    MARKETING_ENCRYPTION,
    MARKETING_HOST,
    MARKETING_PORT,
    MARKETING_SEQUENCE,
    MARKETING_SERVER_NAME,
)

_logger = logging.getLogger(__name__)

DOMAIN_PATTERN = re.compile(
    r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$"
)


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    mass_mailing_ahasend_domain = fields.Char(
        string="AhaSend marketing domain",
        config_parameter="ahasend.marketing_domain",
        help="A verified domain of your AhaSend account that sends your "
        "mailings only, such as news.example.com. AhaSend sends its email "
        "apart from your other email.",
    )
    mass_mailing_ahasend_from = fields.Char(
        string="AhaSend marketing sender",
        config_parameter="ahasend.marketing_from",
        help="The Send From address of new mailings, on the marketing "
        "domain. Filled in when you connect.",
    )
    mass_mailing_ahasend_credential_id = fields.Char(
        string="AhaSend marketing credential ID",
        config_parameter="ahasend.marketing_credential_id",
        readonly=True,
    )
    mass_mailing_ahasend_is_default = fields.Boolean(
        string="Mailings use the AhaSend marketing server",
        compute="_compute_mass_mailing_ahasend_is_default",
    )
    mass_mailing_ahasend_unsubscribe_ok = fields.Boolean(
        string="AhaSend keeps Odoo's unsubscribe link",
        compute="_compute_mass_mailing_ahasend_unsubscribe_ok",
    )

    def _compute_mass_mailing_ahasend_is_default(self):
        server = self.env["ir.mail_server"]._ahasend_marketing_server()
        is_default = bool(
            server
            and self.env["mailing.mailing"]._get_default_mail_server_id() == server.id
        )
        for settings in self:
            settings.mass_mailing_ahasend_is_default = is_default

    def _compute_mass_mailing_ahasend_unsubscribe_ok(self):
        """AhaSend keeps the unsubscribe header of a mailing when its link is
        an https:// address. Odoo builds the link from its base URL."""
        base_url = self.env["ir.config_parameter"].sudo().get_param("web.base.url")
        is_https = bool(base_url and base_url.startswith("https://"))
        for settings in self:
            settings.mass_mailing_ahasend_unsubscribe_ok = is_https

    def set_values(self):
        icp = self.env["ir.config_parameter"].sudo()
        connected = icp.get_param("ahasend.marketing_credential_id")
        stored_domain = self.env["ir.mail_server"]._ahasend_marketing_domain()
        for settings in self:
            domain = (settings.mass_mailing_ahasend_domain or "").strip().lower()
            if connected and domain != stored_domain:
                raise UserError(
                    self.env._(
                        "Disconnect Email Marketing from AhaSend before you "
                        "change the marketing domain."
                    )
                )
            if domain and not DOMAIN_PATTERN.match(domain):
                raise UserError(
                    self.env._(
                        "%(domain)s is not a domain name. Enter one such as "
                        "news.example.com.",
                        domain=domain,
                    )
                )
            settings.mass_mailing_ahasend_domain = domain or False
            sender = (settings.mass_mailing_ahasend_from or "").strip()
            if sender and domain:
                address = email_normalize(sender, strict=False)
                if not address or email_domain_extract(address) != domain:
                    raise UserError(
                        self.env._(
                            "The marketing sender must be an address on %(domain)s.",
                            domain=domain,
                        )
                    )
            settings.mass_mailing_ahasend_from = sender or False
        return super().set_values()

    def _mass_mailing_ahasend_other_domains(self):
        """Return the domains that the other email of this database uses.

        The marketing domain must be another one. All email of a marketing
        domain gets the marketing rules of AhaSend, such as an unsubscribe
        header, and that must not happen to invoices and password resets.
        """
        companies = self.env["res.company"].sudo()
        addresses = companies.search([("email", "!=", False)]).mapped("email")
        addresses.append(self.env["ir.mail_server"]._get_default_from_address())
        domains = {
            email_domain_extract(email_normalize(address, strict=False) or "")
            for address in addresses
            if address
        }
        domains.update(
            companies.search([("alias_domain_id", "!=", False)]).mapped(
                "alias_domain_id.name"
            )
        )
        domains.add(self.env["ahasend.api"]._ahasend_values().domain)
        # Mail servers that only send from given domains or addresses
        marketing_server = self.env["ir.mail_server"]._ahasend_marketing_server(
            archived=True
        )
        servers = (
            self.env["ir.mail_server"]
            .sudo()
            .search(
                [("from_filter", "!=", False), ("id", "not in", marketing_server.ids)]
            )
        )
        for from_filter in servers.mapped("from_filter"):
            for part in from_filter.split(","):
                part = part.strip()
                domains.add(part.rpartition("@")[2])
        return {domain.lower() for domain in domains if domain}

    def _mass_mailing_ahasend_default_from(self, domain):
        """Return the sender that new mailings get: the company, with the
        local part of its own address on the marketing domain."""
        company = self.env.company
        address = email_normalize(company.email or "", strict=False) or ""
        local_part = address.partition("@")[0] or "news"
        return formataddr((company.name, f"{local_part}@{domain}"))

    def action_ahasend_connect_marketing(self):
        """Send the mailings from a marketing domain of the AhaSend account.

        The domain gets the sending type Marketing, and Email Marketing gets
        a mail server of its own that sends from that domain only.
        """
        self.ensure_one()
        self.execute()
        icp = self.env["ir.config_parameter"].sudo()
        if icp.get_param("ahasend.marketing_credential_id"):
            raise UserError(
                self.env._("Email Marketing is already connected. Disconnect it first.")
            )
        mail_servers = self.env["ir.mail_server"]
        domain = mail_servers._ahasend_marketing_domain()
        if not domain:
            raise UserError(self.env._("Enter the marketing domain first."))
        if domain in self._mass_mailing_ahasend_other_domains():
            raise UserError(
                self.env._(
                    "%(domain)s is the domain of the other email of this "
                    "database. Give your mailings a domain of their own, such "
                    "as news.%(domain)s: all email of a marketing domain gets "
                    "an unsubscribe header.",
                    domain=domain,
                )
            )
        api_helper = self.env["ahasend.api"]
        info = api_helper._ahasend_domain_get(domain)
        if not info:
            raise UserError(
                self.env._(
                    "Your AhaSend account has no domain %(domain)s. Add it in "
                    "AhaSend and verify its DNS records first.",
                    domain=domain,
                )
            )
        if not info.get("dns_valid"):
            raise UserError(
                self.env._(
                    "The DNS records of %(domain)s are not verified yet. "
                    "Finish the DNS setup in AhaSend first.",
                    domain=domain,
                )
            )
        if info.get("paused"):
            raise UserError(
                self.env._(
                    "AhaSend paused sending from %(domain)s. The domain's "
                    "page in AhaSend shows the reason.",
                    domain=domain,
                )
            )
        # Odoo never changes the sending type itself: all email of a
        # Marketing domain goes out as marketing email, and that is a choice
        # for the owner of the domain to make in AhaSend
        if info.get("sending_type") != "marketing":
            raise UserError(
                self.env._(
                    "%(domain)s is set to Transactional in AhaSend. Open the "
                    "domain in AhaSend and set its sending type to Marketing "
                    "first. All email from the domain then goes out as "
                    "marketing email, with an unsubscribe header.",
                    domain=domain,
                )
            )
        # A tracking webhook that is limited to the sending domain must
        # cover the marketing domain too
        api_helper._ahasend_domains_changed()
        credential = api_helper._ahasend_request(
            "POST",
            "/smtp-credentials",
            json={
                "name": f"Odoo Email Marketing ({self.env.cr.dbname})",
                "scope": "scoped",
                "domains": [domain],
            },
        )
        server = mail_servers.sudo().create(
            {
                "name": MARKETING_SERVER_NAME,
                "smtp_host": MARKETING_HOST,
                "smtp_port": MARKETING_PORT,
                "smtp_encryption": MARKETING_ENCRYPTION,
                "smtp_authentication": "login",
                "smtp_user": credential.get("username"),
                "smtp_pass": credential.get("password"),
                "from_filter": domain,
                "sequence": MARKETING_SEQUENCE,
            }
        )
        icp.set_param("ahasend.marketing_credential_id", credential.get("id"))
        icp.set_param("ahasend.marketing_server_id", server.id)
        if not icp.get_param("ahasend.marketing_from"):
            icp.set_param(
                "ahasend.marketing_from",
                self._mass_mailing_ahasend_default_from(domain),
            )
        # Email Marketing's own setting: this is now its dedicated server
        icp.set_param("mass_mailing.outgoing_mail_server", True)
        icp.set_param("mass_mailing.mail_server_id", server.id)
        _logger.info("AhaSend: connected Email Marketing to %s", domain)
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_ahasend_disconnect_marketing(self):
        """Delete the SMTP credential and the mail server of the mailings."""
        self.ensure_one()
        icp = self.env["ir.config_parameter"].sudo()
        credential_id = icp.get_param("ahasend.marketing_credential_id")
        server = self.env["ir.mail_server"]._ahasend_marketing_server(archived=True)
        if credential_id:
            # A credential that someone deleted in AhaSend is gone already
            self.env["ahasend.api"]._ahasend_delete(
                f"/smtp-credentials/{credential_id}"
            )
            _logger.info("AhaSend: deleted SMTP credential %s", credential_id)
        if server:
            if self.env["mailing.mailing"]._get_default_mail_server_id() == server.id:
                icp.set_param("mass_mailing.mail_server_id", False)
                icp.set_param("mass_mailing.outgoing_mail_server", False)
            # Mailings that are not sent yet go out as before the connection
            self.env["mailing.mailing"].sudo().with_context(active_test=False).search(
                [("mail_server_id", "=", server.id), ("state", "!=", "done")]
            ).mail_server_id = False
            server.unlink()
        icp.set_param("ahasend.marketing_credential_id", False)
        icp.set_param("ahasend.marketing_server_id", False)
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_ahasend_check_marketing(self):
        """Show how the marketing domain is set in AhaSend."""
        self.ensure_one()
        domain = self.env["ir.mail_server"]._ahasend_marketing_domain()
        if not domain:
            raise UserError(self.env._("Enter the marketing domain first."))
        info = self.env["ahasend.api"]._ahasend_domain_get(domain)
        if not info:
            raise UserError(
                self.env._(
                    "Your AhaSend account has no domain %(domain)s.", domain=domain
                )
            )
        problems = []
        if info.get("sending_type") != "marketing":
            problems.append(self.env._("Its sending type is Transactional."))
        if not info.get("dns_valid"):
            problems.append(self.env._("Its DNS records are not verified."))
        if info.get("paused"):
            problems.append(self.env._("AhaSend paused sending from it."))
        if problems:
            message = self.env._(
                "%(domain)s needs attention in AhaSend. %(problems)s",
                domain=domain,
                problems=" ".join(problems),
            )
        else:
            message = self.env._(
                "%(domain)s is verified, set to Marketing and not paused.",
                domain=domain,
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("AhaSend marketing domain"),
                "message": message,
                "type": "warning" if problems else "success",
                "sticky": bool(problems),
            },
        }

    def _mail_ahasend_connections(self):
        connections = super()._mail_ahasend_connections()
        icp = self.env["ir.config_parameter"].sudo()
        if icp.get_param("ahasend.marketing_credential_id"):
            connections.append(self.env._("Email Marketing"))
        return connections
