# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import re

from odoo import api, models
from odoo.exceptions import UserError

SANDBOX_SERVER_NAME = "AhaSend sandbox"
SANDBOX_HOST = "send.ahasend.com"
SANDBOX_PORT = 587
# The connection encryption of the sandbox server, as Odoo names it
SANDBOX_ENCRYPTION = "starttls_strict"
# Odoo's neutralization adds this server so that no email leaves the copy
NEUTRALIZATION_SERVER_NAME = "neutralization - disable emails"
# The values of the system parameter ahasend.sandbox_mode
SANDBOX_MODE_AUTO = "auto"
SANDBOX_MODE_ALWAYS = "always"


class IrMailServer(models.Model):
    _inherit = "ir.mail_server"

    @api.model
    def _ahasend_is_copy(self):
        icp = self.env["ir.config_parameter"].sudo()
        return bool(icp.get_param("database.is_neutralized"))

    @api.model
    def _ahasend_sandbox_tag(self):
        """Tag the email of this database, to tell copies apart in AhaSend."""
        return re.sub(r"[^A-Za-z0-9_-]", "-", f"odoo-{self.env.cr.dbname}")[:64]

    @api.model
    def _ahasend_sandbox_mark(self, message):
        """Mark an email for the AhaSend sandbox, which never delivers it."""
        del message["AhaSend-Sandbox"]
        message["AhaSend-Sandbox"] = "true"
        if not message["AhaSend-Tags"]:
            message["AhaSend-Tags"] = self._ahasend_sandbox_tag()
        return message

    @api.model
    def _ahasend_sandbox_is_forced(self):
        """Tell whether all email of this database must go to the sandbox,
        whether it is a neutralized copy or not."""
        icp = self.env["ir.config_parameter"].sudo()
        return icp.get_param("ahasend.sandbox_mode") == SANDBOX_MODE_ALWAYS

    @api.model
    def _ahasend_sandbox_server(self):
        """Return the active sandbox mail server, or an empty recordset."""
        return self.sudo().search([("name", "=", SANDBOX_SERVER_NAME)], limit=1)

    @api.model
    def _ahasend_sandbox_forced_server(self):
        """Return the sandbox mail server that all email must go through.

        Without it, another mail server would deliver the email, so sending
        stops.
        """
        server = self._ahasend_sandbox_server()
        if not server:
            raise UserError(
                self.env._(
                    "This database sends all its email to the AhaSend "
                    "sandbox, but the AhaSend sandbox mail server is missing. "
                    "Save the AhaSend settings to add it again."
                )
            )
        return server

    def send_email(self, message, *args, **kwargs):
        # In a neutralized copy, every email is a sandbox email, also through
        # another mail server than the sandbox server
        if self._ahasend_is_copy() or self._ahasend_sandbox_is_forced():
            self._ahasend_sandbox_mark(message)
        return super().send_email(message, *args, **kwargs)

    def _find_mail_server(self, email_from, mail_servers=None):
        # With the sandbox forced, no other mail server may be chosen
        if self._ahasend_sandbox_is_forced():
            mail_servers = self._ahasend_sandbox_forced_server()
        return super()._find_mail_server(email_from, mail_servers=mail_servers)

    @api.model
    def _ahasend_sandbox_connect_kwargs(self, args, kwargs):
        """Return the keyword arguments of ``_connect__`` with the sandbox forced.

        A connection for sending goes to the sandbox server, whatever server
        the caller chose. The connection test of a mail server
        (``allow_archived``) and a connection to a given host stay as they
        are.
        """
        if (
            self._ahasend_sandbox_is_forced()
            and not args
            and not kwargs.get("host")
            and not kwargs.get("allow_archived")
        ):
            kwargs = dict(
                kwargs, mail_server_id=self._ahasend_sandbox_forced_server().id
            )
        return kwargs

    def _connect__(self, *args, **kwargs):  # noqa: PLW3201
        kwargs = self._ahasend_sandbox_connect_kwargs(args, kwargs)
        return super()._connect__(*args, **kwargs)

    @api.model
    def _ahasend_sandbox_mode_apply(self):
        """Make the mail servers follow the sandbox mode.

        With the sandbox forced, add the sandbox server. Without it, in a
        database that is no neutralized copy, turn the sandbox server off, so
        that the email goes out normally again.
        """
        if self._ahasend_sandbox_is_forced():
            return self._ahasend_sandbox_server_setup()
        if not self._ahasend_is_copy():
            servers = self.sudo().search([("name", "=", SANDBOX_SERVER_NAME)])
            servers.active = False
        return self.browse()

    @api.model
    def _ahasend_sandbox_server_setup(self):
        """Send the email of this copy through the AhaSend sandbox.

        Odoo's neutralization turns every mail server off and adds one that
        sends nothing. This turns that one off and adds a server with the
        sandbox SMTP credential.

        :return: the sandbox mail server, or an empty recordset when no
            sandbox credential is set
        """
        icp = self.env["ir.config_parameter"].sudo()
        user = icp.get_param("ahasend.sandbox_smtp_user")
        password = icp.get_param("ahasend.sandbox_smtp_password")
        servers = self.sudo().with_context(active_test=False)
        if not user or not password:
            return servers.browse()
        servers.search([("name", "=", NEUTRALIZATION_SERVER_NAME)]).active = False
        values = {
            "name": SANDBOX_SERVER_NAME,
            "smtp_host": SANDBOX_HOST,
            "smtp_port": SANDBOX_PORT,
            "smtp_encryption": SANDBOX_ENCRYPTION,
            "smtp_authentication": "login",
            "smtp_user": user,
            "smtp_pass": password,
            "sequence": 1,
            "active": True,
        }
        server = servers.search([("name", "=", SANDBOX_SERVER_NAME)], limit=1)
        if server:
            server.write(values)
        else:
            server = servers.create(values)
        return server
