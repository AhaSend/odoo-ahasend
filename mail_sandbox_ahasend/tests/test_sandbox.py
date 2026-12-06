# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from email.message import EmailMessage
from unittest.mock import patch

from lxml import etree

from odoo.exceptions import UserError
from odoo.modules.neutralize import neutralize_database
from odoo.tests import tagged

from odoo.addons.base.models.ir_mail_server import IrMail_Server
from odoo.addons.base.tests.common import BaseCommon
from odoo.addons.mail_ahasend.tests.common import REQUEST, configure, json_response

from ..models.ir_mail_server import NEUTRALIZATION_SERVER_NAME, SANDBOX_SERVER_NAME
from ..wizards.res_config_settings import ResConfigSettings


@tagged("post_install", "-at_install")
class TestAhaSendSandbox(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        configure(cls.env)
        cls.icp = cls.env["ir.config_parameter"].sudo()
        cls.mail_servers = cls.env["ir.mail_server"].with_context(active_test=False)
        cls.production_server = cls.mail_servers.create(
            {
                "name": "AhaSend production",
                "smtp_host": "send.ahasend.com",
                "smtp_port": 587,
                "smtp_user": "production-user",
                "smtp_pass": "production-password",
            }
        )

    def _message(self):
        message = EmailMessage()
        message["From"] = "from@example.com"
        message["To"] = "to@example.com"
        message["Subject"] = "Test"
        message.set_content("Body")
        return message

    def _set_credential(self):
        self.icp.set_param("ahasend.sandbox_smtp_user", "sandbox-user")
        self.icp.set_param("ahasend.sandbox_smtp_password", "sandbox-password")

    def _neutralize(self):
        # The neutralization runs SQL: write the pending changes first
        self.env.flush_all()
        neutralize_database(self.env.cr)
        self.env.invalidate_all()

    def test_settings_are_in_the_emails_block(self):
        arch = self.env["res.config.settings"].get_view(view_type="form")["arch"]
        tree = etree.fromstring(arch)
        self.assertTrue(
            tree.xpath("//block[@id='emails']/setting[@id='mail_sandbox_ahasend']")
        )

    def test_neutralize_with_credential(self):
        self._set_credential()
        self._neutralize()
        sandbox = self.mail_servers.search([("name", "=", SANDBOX_SERVER_NAME)])
        self.assertEqual(len(sandbox), 1)
        self.assertTrue(sandbox.active)
        self.assertEqual(sandbox.smtp_host, "send.ahasend.com")
        self.assertEqual(sandbox.smtp_user, "sandbox-user")
        self.assertEqual(sandbox.smtp_pass, "sandbox-password")
        dummy = self.mail_servers.search([("name", "=", NEUTRALIZATION_SERVER_NAME)])
        self.assertFalse(dummy.active)
        # Odoo's own neutralization still turns the other servers off
        self.assertFalse(self.production_server.active)
        self.assertFalse(self.production_server.smtp_pass)
        # A copy cannot act on the production account
        self.assertFalse(self.icp.get_param("ahasend.api_key"))

    def test_neutralize_without_credential(self):
        self.icp.set_param("ahasend.sandbox_smtp_user", False)
        self._neutralize()
        self.assertFalse(self.mail_servers.search([("name", "=", SANDBOX_SERVER_NAME)]))
        dummy = self.mail_servers.search([("name", "=", NEUTRALIZATION_SERVER_NAME)])
        self.assertTrue(dummy.active)

    def test_email_of_copy_is_sandboxed(self):
        self.icp.set_param("database.is_neutralized", True)
        message = self._message()
        self.env["ir.mail_server"].send_email(message)
        self.assertEqual(message["AhaSend-Sandbox"], "true")
        self.assertTrue(message["AhaSend-Tags"].startswith("odoo-"))

    def test_existing_tags_are_kept(self):
        message = self._message()
        message["AhaSend-Tags"] = "invoice"
        self.env["ir.mail_server"]._ahasend_sandbox_mark(message)
        self.assertEqual(message["AhaSend-Tags"], "invoice")
        self.assertEqual(message["AhaSend-Sandbox"], "true")

    def test_email_of_production_is_not_sandboxed(self):
        self.icp.set_param("database.is_neutralized", False)
        message = self._message()
        self.env["ir.mail_server"].send_email(message)
        self.assertIsNone(message["AhaSend-Sandbox"])

    def test_setup_button_in_copy(self):
        self._set_credential()
        self.icp.set_param("database.is_neutralized", True)
        settings = self.env["res.config.settings"].create({})
        self.assertTrue(settings.mail_sandbox_ahasend_is_copy)
        settings.action_ahasend_sandbox_server_setup()
        sandbox = self.mail_servers.search([("name", "=", SANDBOX_SERVER_NAME)])
        self.assertTrue(sandbox.active)
        # A second click updates the same server
        settings.action_ahasend_sandbox_server_setup()
        self.assertEqual(
            self.mail_servers.search_count([("name", "=", SANDBOX_SERVER_NAME)]), 1
        )

    def test_create_sandbox_credential(self):
        self.icp.set_param("ahasend.sandbox_smtp_user", False)
        self.icp.set_param("ahasend.domain", "example.com")
        settings = self.env["res.config.settings"].create({})
        created = {"id": "cred-1", "username": "sandbox-user", "password": "secret"}
        with patch(REQUEST, return_value=json_response(created)) as request:
            settings.action_ahasend_create_sandbox_credential()
        body = request.call_args.kwargs["json"]
        self.assertTrue(request.call_args.args[1].endswith("/smtp-credentials"))
        self.assertTrue(body["sandbox"])
        self.assertEqual(body["scope"], "scoped")
        self.assertEqual(body["domains"], ["example.com"])
        self.assertEqual(
            self.icp.get_param("ahasend.sandbox_smtp_user"), "sandbox-user"
        )
        self.assertEqual(self.icp.get_param("ahasend.sandbox_smtp_password"), "secret")
        settings = self.env["res.config.settings"].create({})
        with self.assertRaises(UserError):
            settings.action_ahasend_create_sandbox_credential()

    def test_setup_button_in_production(self):
        self._set_credential()
        self.icp.set_param("database.is_neutralized", False)
        settings = self.env["res.config.settings"].create({})
        with self.assertRaises(UserError):
            settings.action_ahasend_sandbox_server_setup()

    def test_clear_sandbox_credential(self):
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("ahasend.sandbox_smtp_user", "sandbox-user")
        icp.set_param("ahasend.sandbox_smtp_password", "sandbox-password")
        settings = self.env["res.config.settings"].create({})
        settings.action_ahasend_clear_sandbox_credential()
        self.assertFalse(icp.get_param("ahasend.sandbox_smtp_user"))
        self.assertFalse(icp.get_param("ahasend.sandbox_smtp_password"))
        self.assertEqual(icp.get_param("ahasend.sandbox_mode"), "auto")

    def _force_sandbox(self):
        self._set_credential()
        self.icp.set_param("database.is_neutralized", False)
        settings = self.env["res.config.settings"].create(
            {"mail_sandbox_ahasend_mode": "always"}
        )
        settings.execute()
        return self.mail_servers.search([("name", "=", SANDBOX_SERVER_NAME)])

    def test_mode_defaults_to_automatic(self):
        settings = self.env["res.config.settings"].create({})
        self.assertEqual(settings.mail_sandbox_ahasend_mode, "auto")
        self.assertFalse(settings.mail_sandbox_ahasend_is_forced)

    def test_always_needs_the_credential(self):
        self.icp.set_param("ahasend.sandbox_smtp_user", False)
        self.icp.set_param("ahasend.sandbox_smtp_password", False)
        settings = self.env["res.config.settings"].create(
            {"mail_sandbox_ahasend_mode": "always"}
        )
        with self.assertRaises(UserError):
            settings.execute()

    def test_always_sends_production_email_to_the_sandbox(self):
        sandbox = self._force_sandbox()
        self.assertEqual(len(sandbox), 1)
        self.assertTrue(sandbox.active)
        self.assertEqual(sandbox.smtp_user, "sandbox-user")
        mail_servers = self.env["ir.mail_server"]
        # Every email is marked, and no other mail server is chosen
        message = self._message()
        mail_servers.send_email(message)
        self.assertEqual(message["AhaSend-Sandbox"], "true")
        server, _smtp_from = mail_servers._find_mail_server("from@example.com")
        self.assertEqual(server, sandbox)
        kwargs = mail_servers._ahasend_sandbox_connect_kwargs(
            (), {"mail_server_id": self.production_server.id}
        )
        self.assertEqual(kwargs["mail_server_id"], sandbox.id)
        # The connection test of another server is left as it is
        kwargs = mail_servers._ahasend_sandbox_connect_kwargs(
            (), {"mail_server_id": self.production_server.id, "allow_archived": True}
        )
        self.assertEqual(kwargs["mail_server_id"], self.production_server.id)
        settings = self.env["res.config.settings"].create({})
        self.assertTrue(settings.mail_sandbox_ahasend_is_forced)

    def test_always_connects_to_the_sandbox_server(self):
        """Odoo's own connection method is the one that is redirected."""
        sandbox = self._force_sandbox()
        with patch.object(IrMail_Server, "_connect__", return_value=None) as core:
            self.env["ir.mail_server"]._connect__(
                mail_server_id=self.production_server.id
            )
        self.assertEqual(core.call_args.kwargs["mail_server_id"], sandbox.id)

    def test_always_without_the_server_sends_nothing(self):
        self._force_sandbox().unlink()
        with self.assertRaises(UserError):
            self.env["ir.mail_server"]._find_mail_server("from@example.com")

    def test_back_to_automatic_sends_normally(self):
        sandbox = self._force_sandbox()
        settings = self.env["res.config.settings"].create(
            {"mail_sandbox_ahasend_mode": "auto"}
        )
        settings.execute()
        self.assertFalse(sandbox.active)
        message = self._message()
        self.env["ir.mail_server"].send_email(message)
        self.assertIsNone(message["AhaSend-Sandbox"])

    def test_clear_credential_ends_always(self):
        sandbox = self._force_sandbox()
        settings = self.env["res.config.settings"].create({})
        settings.action_ahasend_clear_sandbox_credential()
        self.assertFalse(sandbox.active)
        self.assertFalse(self.env["ir.mail_server"]._ahasend_sandbox_is_forced())

    def test_neutralize_reuses_the_sandbox_server(self):
        sandbox = self._force_sandbox()
        self._neutralize()
        servers = self.mail_servers.search([("name", "=", SANDBOX_SERVER_NAME)])
        self.assertEqual(servers, sandbox)
        self.assertTrue(sandbox.active)
        self.assertEqual(sandbox.smtp_pass, "sandbox-password")

    def test_mode_change_clears_the_menu_cache(self):
        """A menu shown or hidden by the mode (the test inbox) must follow a
        change of the mode without a restart of the server."""
        self._set_credential()
        self.icp.set_param("database.is_neutralized", False)
        self.icp.set_param("ahasend.sandbox_mode", "auto")
        changed = "_ahasend_sandbox_mode_changed"
        with patch.object(ResConfigSettings, changed, autospec=True) as cleared:
            self.env["res.config.settings"].create(
                {"mail_sandbox_ahasend_mode": "always"}
            ).execute()
            self.assertEqual(cleared.call_count, 1)
            # Saving again without a change of the mode leaves the cache alone
            self.env["res.config.settings"].create(
                {"mail_sandbox_ahasend_mode": "always"}
            ).execute()
            self.assertEqual(cleared.call_count, 1)
            self.env["res.config.settings"].create(
                {"mail_sandbox_ahasend_mode": "auto"}
            ).execute()
            self.assertEqual(cleared.call_count, 2)

    def test_mode_change_clears_the_registry_cache(self):
        with patch.object(type(self.env.registry), "clear_cache") as clear_cache:
            self.env["res.config.settings"]._ahasend_sandbox_mode_changed()
        clear_cache.assert_called_once_with()

    def test_clear_credential_clears_the_menu_cache(self):
        self._force_sandbox()
        changed = "_ahasend_sandbox_mode_changed"
        with patch.object(ResConfigSettings, changed, autospec=True) as cleared:
            settings = self.env["res.config.settings"].create({})
            settings.action_ahasend_clear_sandbox_credential()
        self.assertEqual(cleared.call_count, 1)
