# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
import smtplib

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class MailingMailing(models.Model):
    _inherit = "mailing.mailing"

    ahasend_marketing_missing = fields.Boolean(
        string="Not on the AhaSend marketing server",
        compute="_compute_warning_message",
        help="This mailing has no mail server, while Email Marketing is "
        "connected to AhaSend.",
    )

    def _compute_email_from(self):
        res = super()._compute_email_from()
        # Odoo proposes the address of the user or the notification address.
        # Neither is on the marketing domain, so propose the marketing sender.
        server = self.env["ir.mail_server"]._ahasend_marketing_server()
        marketing_from = (
            self.env["ir.config_parameter"].sudo().get_param("ahasend.marketing_from")
        )
        if not server or not marketing_from:
            return res
        for mailing in self:
            if mailing.mail_server_id == server and not server._match_from_filter(
                mailing.email_from, server.from_filter
            ):
                mailing.email_from = marketing_from
        return res

    @api.depends("state")
    def _compute_warning_message(self):
        res = super()._compute_warning_message()
        self.ahasend_marketing_missing = False
        mail_servers = self.env["ir.mail_server"]
        server = mail_servers._ahasend_marketing_server()
        if not server:
            return res
        domain = mail_servers._ahasend_marketing_domain()
        for mailing in self:
            if mailing.mailing_type != "mail" or mailing.state == "done":
                continue
            if mailing.mail_server_id == server:
                if not server._match_from_filter(
                    mailing.email_from, server.from_filter
                ):
                    mailing.warning_message = self.env._(
                        "The AhaSend marketing server only sends from "
                        "addresses on %(domain)s. Change the address in Send "
                        "From, or AhaSend refuses this mailing.",
                        domain=domain,
                    )
            elif not mailing.mail_server_id:
                mailing.ahasend_marketing_missing = True
                mailing.warning_message = self.env._(
                    "This mailing does not go through the AhaSend marketing "
                    "server, so it is not sent from your marketing domain "
                    "%(domain)s.",
                    domain=domain,
                )
        return res

    def action_ahasend_use_marketing_server(self):
        """Send the mailing through the AhaSend marketing server.

        The sender follows when it is not on the marketing domain.
        """
        server = self.env["ir.mail_server"]._ahasend_marketing_server()
        if server:
            self.filtered(
                lambda mailing: mailing.state == "draft"
            ).mail_server_id = server
        return True

    def _ahasend_marketing_check(self):
        """Stop a mailing that AhaSend would refuse, or would not send as
        marketing email.

        The marketing domain can change in AhaSend after Email Marketing was
        connected: someone sets it back to Transactional, or AhaSend pauses
        it. When AhaSend cannot be asked, the mailing goes ahead.
        """
        mail_servers = self.env["ir.mail_server"]
        server = mail_servers._ahasend_marketing_server()
        if not server or not self.filtered(
            lambda mailing: mailing.mailing_type == "mail"
            and mailing.mail_server_id == server
        ):
            return True
        domain = mail_servers._ahasend_marketing_domain()
        try:
            info = self.env["ahasend.api"]._ahasend_domain_get(domain)
        except UserError as error:
            _logger.warning(
                "AhaSend: could not check the marketing domain %s: %s", domain, error
            )
            return True
        if not info:
            raise UserError(
                self.env._(
                    "Your AhaSend account has no domain %(domain)s anymore, so "
                    "this mailing cannot go out. Connect Email Marketing to "
                    "AhaSend again in the settings.",
                    domain=domain,
                )
            )
        if info.get("paused"):
            raise UserError(
                self.env._(
                    "AhaSend paused sending from %(domain)s, so this mailing "
                    "cannot go out now. The domain's page in AhaSend shows "
                    "the reason.",
                    domain=domain,
                )
            )
        if info.get("sending_type") != "marketing":
            raise UserError(
                self.env._(
                    "%(domain)s is set to Transactional in AhaSend. Set its "
                    "sending type back to Marketing before you send this "
                    "mailing.",
                    domain=domain,
                )
            )
        self._ahasend_marketing_check_login(server)
        return True

    @api.model
    def _ahasend_marketing_check_login(self, server):
        """Stop a mailing when AhaSend refuses the login of the marketing
        server.

        AhaSend accepts a new SMTP credential a minute or two after it was
        made. A mailing that is sent sooner fails for every recipient. Any
        other problem with the connection does not stop the mailing: Odoo
        tries again when it sends.
        """
        try:
            connection = self.env["ir.mail_server"]._connect__(mail_server_id=server.id)
        except smtplib.SMTPAuthenticationError as error:
            raise UserError(
                self.env._(
                    "AhaSend does not accept the login of the marketing mail "
                    "server. After you connect Email Marketing, this takes a "
                    "minute or two: try again then. When it stays this way, "
                    "disconnect Email Marketing in the settings and connect "
                    "it again."
                )
            ) from error
        except Exception as error:
            _logger.warning(
                "AhaSend: could not test the marketing mail server: %s", error
            )
            return
        # Odoo makes no connection while it runs tests
        if connection:
            try:
                connection.quit()
            except smtplib.SMTPException:
                _logger.debug("AhaSend: the marketing mail server hung up")

    def action_put_in_queue(self):
        # Not for the superuser: a scheduled action that queues a mailing,
        # such as the A/B test, must not stop on this
        if not self.env.su:
            self._ahasend_marketing_check()
        return super().action_put_in_queue()
