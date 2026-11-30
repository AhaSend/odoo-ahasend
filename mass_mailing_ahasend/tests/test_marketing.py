# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import smtplib
from email.message import EmailMessage
from types import SimpleNamespace
from unittest.mock import patch

from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.mail_ahasend.tests.common import REQUEST
from odoo.addons.mass_mailing.tests.common import MassMailCommon

from .common import MARKETING_DOMAIN, FakeAhaSend, configure


@tagged("post_install", "-at_install")
class TestAhaSendMarketing(MassMailCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        configure(cls.env)
        cls.icp = cls.env["ir.config_parameter"].sudo()
        cls.mail_servers = cls.env["ir.mail_server"]
        cls.env.company.write({"name": "Acme", "email": "info@example.com"})
        cls.mailing_model = cls.env["ir.model"]._get("res.partner")

    def _settings(self, **values):
        values.setdefault("mass_mailing_ahasend_domain", MARKETING_DOMAIN)
        return self.env["res.config.settings"].create(values)

    def _connect(self, ahasend=None, **values):
        ahasend = ahasend or FakeAhaSend()
        with patch(REQUEST, side_effect=ahasend):
            self._settings(**values).action_ahasend_connect_marketing()
        return ahasend

    def _mailing(self, **values):
        values = {
            "subject": "Our news",
            "mailing_model_id": self.mailing_model.id,
            "body_html": "<p>News</p>",
            **values,
        }
        return self.env["mailing.mailing"].create(values)

    # Settings

    def test_settings_are_in_email_marketing(self):
        arch = self.env["res.config.settings"].get_view(view_type="form")["arch"]
        tree = etree.fromstring(arch)
        self.assertTrue(
            tree.xpath(
                "//app[@name='mass_mailing']//setting[@id='mass_mailing_ahasend']"
            )
        )

    def test_domain_is_stored_in_lower_case(self):
        self._settings(mass_mailing_ahasend_domain=" News.Example.COM ").execute()
        self.assertEqual(
            self.icp.get_param("ahasend.marketing_domain"), MARKETING_DOMAIN
        )

    def test_domain_must_be_a_domain_name(self):
        with self.assertRaisesRegex(UserError, "not a domain name"):
            self._settings(mass_mailing_ahasend_domain="news@example.com").execute()

    def test_sender_must_be_on_the_marketing_domain(self):
        with self.assertRaisesRegex(UserError, "marketing sender"):
            self._settings(mass_mailing_ahasend_from="info@example.com").execute()
        self._settings(
            mass_mailing_ahasend_from="Acme <hello@news.example.com>"
        ).execute()
        self.assertEqual(
            self.icp.get_param("ahasend.marketing_from"),
            "Acme <hello@news.example.com>",
        )

    # Connect

    def test_connect(self):
        ahasend = self._connect()
        # The domain was a marketing domain already: nothing to change
        self.assertFalse(ahasend.called("PUT", f"/domains/{MARKETING_DOMAIN}"))
        self.assertEqual(
            ahasend.called("POST", "/smtp-credentials"),
            [
                {
                    "name": f"Odoo Email Marketing ({self.env.cr.dbname})",
                    "scope": "scoped",
                    "domains": [MARKETING_DOMAIN],
                }
            ],
        )
        server = self.mail_servers._ahasend_marketing_server()
        self.assertEqual(server.name, "AhaSend marketing")
        self.assertEqual(server.smtp_host, "send.ahasend.com")
        self.assertEqual(server.smtp_port, 587)
        self.assertEqual(server.smtp_encryption, "starttls_strict")
        self.assertEqual(server.smtp_user, "smtp-user")
        self.assertEqual(server.smtp_pass, "smtp-password")
        self.assertEqual(server.from_filter, MARKETING_DOMAIN)
        self.assertEqual(
            self.icp.get_param("ahasend.marketing_credential_id"), "cred-1"
        )
        # Email Marketing's own setting follows
        self.assertTrue(self.icp.get_param("mass_mailing.outgoing_mail_server"))
        self.assertEqual(
            self.env["mailing.mailing"]._get_default_mail_server_id(), server.id
        )
        self.assertEqual(
            self.icp.get_param("ahasend.marketing_from"),
            '"Acme" <info@news.example.com>',
        )
        settings = self._settings()
        self.assertTrue(settings.mass_mailing_ahasend_is_default)
        self.assertTrue(settings.mass_mailing_ahasend_unsubscribe_ok)

    def test_connect_keeps_the_sender(self):
        self._connect(mass_mailing_ahasend_from="hello@news.example.com")
        self.assertEqual(
            self.icp.get_param("ahasend.marketing_from"), "hello@news.example.com"
        )

    def test_connect_refuses_a_transactional_domain(self):
        """The owner sets the domain to Marketing in AhaSend, not Odoo."""
        ahasend = FakeAhaSend(sending_type="transactional")
        with self.assertRaisesRegex(UserError, "set its sending type to Marketing"):
            self._connect(ahasend)
        self.assertFalse(ahasend.called("PUT", f"/domains/{MARKETING_DOMAIN}"))
        self.assertFalse(ahasend.called("POST", "/smtp-credentials"))
        self.assertFalse(self.mail_servers._ahasend_marketing_server())

    def test_connect_refuses(self):
        cases = [
            ("Enter the marketing domain", FakeAhaSend(), {"domain": False}),
            ("has no domain", FakeAhaSend(), {"missing": True}),
            ("not verified", FakeAhaSend(dns_valid=False), {}),
            ("paused", FakeAhaSend(paused=True), {}),
            # The domain of the company's own email
            ("domain of their own", FakeAhaSend(), {"domain": "example.com"}),
        ]
        for message, ahasend, options in cases:
            with self.subTest(message=message):
                if options.get("missing"):
                    ahasend.domain = None
                domain = options.get("domain", MARKETING_DOMAIN)
                with self.assertRaisesRegex(UserError, message):
                    self._connect(ahasend, mass_mailing_ahasend_domain=domain)
                self.assertFalse(ahasend.called("POST", "/smtp-credentials"))
                self.assertFalse(self.mail_servers._ahasend_marketing_server())

    def test_connect_refuses_the_sending_domain_of_the_other_email(self):
        self.icp.set_param("ahasend.domain", "mail.acme.test")
        with self.assertRaisesRegex(UserError, "domain of their own"):
            self._connect(mass_mailing_ahasend_domain="mail.acme.test")

    def test_connect_refuses_the_domain_of_another_mail_server(self):
        self.mail_servers.create(
            {
                "name": "Invoices",
                "smtp_host": "smtp.acme.test",
                "from_filter": "info@other.test, mail.acme.test",
            }
        )
        with self.assertRaisesRegex(UserError, "domain of their own"):
            self._connect(mass_mailing_ahasend_domain="mail.acme.test")

    def test_connect_twice(self):
        self._connect()
        with self.assertRaisesRegex(UserError, "already connected"):
            self._connect()

    def test_domain_is_locked_while_connected(self):
        self._connect()
        with self.assertRaisesRegex(UserError, "Disconnect Email Marketing"):
            self._settings(mass_mailing_ahasend_domain="other.example.com").execute()

    def test_cannot_turn_off_while_connected(self):
        self._connect()
        settings = self._settings(mail_ahasend_enabled=False)
        with self.assertRaisesRegex(UserError, "Email Marketing"):
            settings.execute()

    # Sending domains

    def test_sending_domains(self):
        api = self.env["ahasend.api"]
        self.icp.set_param("ahasend.marketing_domain", MARKETING_DOMAIN)
        # Without a sending domain, everything covers all domains already
        self.assertEqual(api._ahasend_domains(), [])
        self.icp.set_param("ahasend.domain", "example.com")
        self.assertEqual(api._ahasend_domains(), ["example.com", MARKETING_DOMAIN])
        self.icp.set_param("ahasend.domain", MARKETING_DOMAIN)
        self.assertEqual(api._ahasend_domains(), [MARKETING_DOMAIN])

    # Disconnect

    def test_disconnect(self):
        self._connect()
        server = self.mail_servers._ahasend_marketing_server()
        draft = self._mailing()
        done = self._mailing(state="done")
        self.assertEqual(draft.mail_server_id, server)
        ahasend = FakeAhaSend()
        with patch(REQUEST, side_effect=ahasend):
            self._settings().action_ahasend_disconnect_marketing()
        self.assertEqual(
            [call[:2] for call in ahasend.calls],
            [("DELETE", "/smtp-credentials/cred-1")],
        )
        self.assertFalse(server.exists())
        self.assertFalse(self.mail_servers._ahasend_marketing_server())
        self.assertFalse(self.icp.get_param("ahasend.marketing_credential_id"))
        self.assertFalse(self.env["mailing.mailing"]._get_default_mail_server_id())
        self.assertFalse(self.icp.get_param("mass_mailing.outgoing_mail_server"))
        self.assertFalse(draft.mail_server_id)
        self.assertFalse(done.mail_server_id)
        self.assertFalse(draft.warning_message)
        # The domain stays, so that a tracking webhook keeps covering it
        self.assertEqual(
            self.icp.get_param("ahasend.marketing_domain"), MARKETING_DOMAIN
        )

    def test_neutralized_copy(self):
        self._connect()
        server = self.mail_servers._ahasend_marketing_server()
        draft = self._mailing()
        # Odoo's neutralization archives every mail server
        self.icp.set_param("mass_mailing.mail_server_id", False)
        draft.mail_server_id = False
        server.active = False
        self.assertFalse(self.mail_servers._ahasend_marketing_server())
        # The mailings behave as without the connection
        draft.invalidate_recordset(["warning_message"])
        self.assertFalse(draft.warning_message)
        self.assertFalse(self._mailing().mail_server_id)
        # Disconnect still cleans up
        with patch(REQUEST, side_effect=FakeAhaSend()):
            self._settings().action_ahasend_disconnect_marketing()
        self.assertFalse(server.exists())

    def test_disconnect_a_credential_that_is_gone(self):
        self._connect()
        ahasend = FakeAhaSend()
        ahasend.delete_status = 404
        with patch(REQUEST, side_effect=ahasend):
            self._settings().action_ahasend_disconnect_marketing()
        self.assertFalse(self.icp.get_param("ahasend.marketing_credential_id"))

    def test_disconnect_keeps_another_dedicated_server(self):
        self._connect()
        other = self.mail_servers.create(
            {"name": "Other", "smtp_host": "smtp.example.com"}
        )
        self.icp.set_param("mass_mailing.mail_server_id", other.id)
        self.assertFalse(self._settings().mass_mailing_ahasend_is_default)
        with patch(REQUEST, side_effect=FakeAhaSend()):
            self._settings().action_ahasend_disconnect_marketing()
        self.assertEqual(
            self.env["mailing.mailing"]._get_default_mail_server_id(), other.id
        )
        self.assertTrue(self.icp.get_param("mass_mailing.outgoing_mail_server"))

    # Mailings

    def test_new_mailing_uses_the_marketing_domain(self):
        self._connect()
        server = self.mail_servers._ahasend_marketing_server()
        mailing = self._mailing()
        self.assertEqual(mailing.mail_server_id, server)
        self.assertEqual(mailing.email_from, '"Acme" <info@news.example.com>')
        self.assertFalse(mailing.warning_message)
        # A sender on the marketing domain that the user chose is kept
        mailing = self._mailing(email_from="hello@news.example.com")
        self.assertEqual(mailing.email_from, "hello@news.example.com")
        self.assertFalse(mailing.warning_message)

    def test_envelope_sender_is_on_the_marketing_domain(self):
        # AhaSend checks the envelope sender against the domain of the SMTP
        # credential. Odoo uses the bounce address there only when the mail
        # server may send from it, and that address is on another domain.
        self._connect()
        server = self.mail_servers._ahasend_marketing_server()
        sender = '"Acme" <info@news.example.com>'
        message = EmailMessage()
        message["From"] = sender
        message["To"] = "customer@example.org"
        message["Return-Path"] = "bounce@example.com"
        message["Subject"] = "Our news"
        message.set_content("News")
        session = SimpleNamespace(from_filter=server.from_filter, smtp_from=sender)
        smtp_from = self.mail_servers._prepare_email_message__(message, session)[0]
        self.assertEqual(smtp_from, "info@news.example.com")

    def test_mailing_warnings(self):
        draft = self._mailing()
        self.assertFalse(draft.warning_message)
        self._connect()
        server = self.mail_servers._ahasend_marketing_server()
        # A mailing from before the connection has no mail server
        draft.invalidate_recordset(["warning_message"])
        self.assertIn("does not go through", draft.warning_message)
        self.assertTrue(draft.ahasend_marketing_missing)
        # The button in the warning moves it, and the sender follows
        draft.action_ahasend_use_marketing_server()
        self.assertEqual(draft.mail_server_id, server)
        self.assertEqual(draft.email_from, '"Acme" <info@news.example.com>')
        self.assertFalse(draft.warning_message)
        self.assertFalse(draft.ahasend_marketing_missing)
        draft.email_from = "info@example.com"
        self.assertIn("only sends from", draft.warning_message)
        self.assertIn(MARKETING_DOMAIN, draft.warning_message)
        # Another mail server is the user's own choice
        other = self.mail_servers.create(
            {"name": "Other", "smtp_host": "smtp.example.com"}
        )
        draft.mail_server_id = other
        self.assertFalse(draft.warning_message)
        # A mailing that was sent needs no warning anymore
        done = self._mailing(mail_server_id=False, state="done")
        self.assertFalse(done.warning_message)

    def _queue(self, ahasend, mailing=None):
        mailing = mailing or self._mailing()
        with patch(REQUEST, side_effect=ahasend):
            mailing.with_user(self.user_marketing).action_put_in_queue()
        return mailing

    def test_queue_checks_the_marketing_domain(self):
        self._connect()
        ahasend = FakeAhaSend()
        mailing = self._queue(ahasend)
        self.assertEqual(mailing.state, "in_queue")
        self.assertEqual(
            [call[:2] for call in ahasend.calls],
            [("GET", f"/domains/{MARKETING_DOMAIN}")],
        )

    def test_queue_stops_on_a_domain_that_cannot_send_marketing(self):
        self._connect()
        cases = [
            ("paused", FakeAhaSend(paused=True)),
            ("set to Transactional", FakeAhaSend(sending_type="transactional")),
        ]
        gone = FakeAhaSend()
        gone.domain = None
        cases.append(("has no domain", gone))
        for message, ahasend in cases:
            with self.subTest(message=message):
                mailing = self._mailing()
                with self.assertRaisesRegex(UserError, message):
                    self._queue(ahasend, mailing)
                self.assertEqual(mailing.state, "draft")

    @mute_logger("odoo.addons.mass_mailing_ahasend.models.mailing_mailing")
    def test_queue_goes_ahead_when_ahasend_cannot_be_asked(self):
        self._connect()
        ahasend = FakeAhaSend()
        ahasend.get_domain_status = 500
        self.assertEqual(self._queue(ahasend).state, "in_queue")

    def test_queue_stops_while_ahasend_refuses_the_login(self):
        """A new credential works a minute or two after it was made."""
        self._connect()
        mailing = self._mailing()
        refused = smtplib.SMTPAuthenticationError(535, b"5.7.8 AUTH invalid")
        with (
            patch.object(type(self.mail_servers), "_connect__", side_effect=refused),
            self.assertRaisesRegex(UserError, "does not accept the login"),
        ):
            self._queue(FakeAhaSend(), mailing)
        self.assertEqual(mailing.state, "draft")

    @mute_logger("odoo.addons.mass_mailing_ahasend.models.mailing_mailing")
    def test_queue_goes_ahead_when_the_server_cannot_be_reached(self):
        self._connect()
        with patch.object(
            type(self.mail_servers), "_connect__", side_effect=OSError("no route")
        ):
            mailing = self._queue(FakeAhaSend())
        self.assertEqual(mailing.state, "in_queue")

    def test_queue_does_not_check_other_mailings(self):
        self._connect()
        ahasend = FakeAhaSend(paused=True)
        # Another mail server: not our mailing
        mailing = self._queue(ahasend, self._mailing(mail_server_id=False))
        self.assertEqual(mailing.state, "in_queue")
        self.assertFalse(ahasend.calls)
        # The superuser: a scheduled action
        mailing = self._mailing()
        with patch(REQUEST, side_effect=ahasend):
            mailing.action_put_in_queue()
        self.assertEqual(mailing.state, "in_queue")
        self.assertFalse(ahasend.calls)

    # Check

    def test_check_the_domain(self):
        self._connect()
        with patch(REQUEST, side_effect=FakeAhaSend()):
            action = self._settings().action_ahasend_check_marketing()
        self.assertEqual(action["params"]["type"], "success")
        ahasend = FakeAhaSend(sending_type="transactional", paused=True)
        with patch(REQUEST, side_effect=ahasend):
            action = self._settings().action_ahasend_check_marketing()
        self.assertEqual(action["params"]["type"], "warning")
        self.assertIn("Transactional", action["params"]["message"])
        self.assertIn("paused", action["params"]["message"])
