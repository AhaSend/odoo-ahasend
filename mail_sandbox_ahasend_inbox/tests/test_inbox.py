# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
from datetime import timedelta
from email.message import EmailMessage
from unittest.mock import patch

from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon
from odoo.addons.mail_ahasend.tests.common import REQUEST, configure, json_response

from ..models import ahasend_inbox_message
from ..models.ahasend_inbox_message import _parse_time

ONE_PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA"
    "60e6kgAAAABJRU5ErkJggg=="
)


def raw_email(subject="Your order", html=True, attachment=True):
    message = EmailMessage()
    message["From"] = "shop@example.com"
    message["To"] = "customer@example.org"
    message["Subject"] = subject
    message["Message-ID"] = "<order-1@example.com>"
    message.set_content("Thank you for your order.")
    if html:
        message.add_alternative(
            "<html><head><title>Order</title></head><body><p>Thank you</p>"
            '<img src="cid:logo"><img src="https://example.com/pixel.gif">'
            '<a href="https://example.com/order">Order</a></body></html>',
            subtype="html",
        )
        message.get_payload()[1].add_related(
            ONE_PIXEL, "image", "png", cid="<logo>", filename="logo.png"
        )
    if attachment:
        message.add_attachment(
            b"%PDF-1.4", maintype="application", subtype="pdf", filename="order.pdf"
        )
    return message.as_bytes()


def list_item(ahasend_id="msg-1", **values):
    return {
        "id": ahasend_id,
        "message_id": "<order-1@example.com>",
        "subject": "Your order",
        "sender": "shop@example.com",
        "recipient": "customer@example.org",
        "status": "Sandbox Delivered",
        "tags": ["odoo-test"],
        "created_at": (fields.Datetime.now() - timedelta(hours=1)).isoformat()
        + ".123456789Z",
        **values,
    }


@tagged("post_install", "-at_install")
class TestAhaSendInbox(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        configure(cls.env)
        cls.icp = cls.env["ir.config_parameter"].sudo()
        cls.icp.set_param("database.is_neutralized", True)
        cls.icp.set_param("ahasend.api_key", False)
        cls.icp.set_param("ahasend.inbox_api_key", "aha-sk-inbox")
        cls.messages = cls.env["ahasend.inbox.message"]

    def setUp(self):
        super().setUp()
        ahasend_inbox_message._last_sync.clear()

    def _sync(self, items, content=None):
        """Sync with AhaSend answering ``items`` to the list and ``content``
        to every message."""

        def answer(method, url, **kwargs):
            if url.endswith("/messages"):
                return json_response({"data": items, "pagination": {}})
            if content is None:
                return json_response({"message": "not found"}, status=404)
            return json_response(content)

        with patch(REQUEST, side_effect=answer) as request:
            self.messages._inbox_sync(force=True)
        return request

    def test_unavailable_in_production(self):
        self.icp.set_param("database.is_neutralized", False)
        self.assertTrue(self.messages._inbox_unavailable_reason())
        with patch(REQUEST) as request:
            self.assertEqual(self.messages._inbox_sync(force=True), 0)
        request.assert_not_called()
        self.icp.set_param("ahasend.sandbox_mode", "always")
        self.assertFalse(self.messages._inbox_unavailable_reason())

    def test_unavailable_without_key(self):
        self.icp.set_param("ahasend.inbox_api_key", False)
        self.assertTrue(self.messages._inbox_unavailable_reason())

    def test_sync_loads_the_email_of_this_database(self):
        partner = self.env["res.partner"].create(
            {"name": "Customer", "email": "customer@example.org"}
        )
        request = self._sync(
            [list_item()], {"id": "msg-1", "content": raw_email().decode()}
        )
        list_call = request.call_args_list[0]
        self.assertEqual(
            list_call.kwargs["params"]["tags"],
            self.env["ir.mail_server"]._ahasend_sandbox_tag(),
        )
        self.assertEqual(
            list_call.kwargs["headers"]["Authorization"], "Bearer aha-sk-inbox"
        )
        message = self.messages.search([("ahasend_id", "=", "msg-1")])
        self.assertEqual(message.subject, "Your order")
        self.assertEqual(message.partner_id, partner)
        self.assertEqual(message.content_state, "loaded")
        self.assertIn("Thank you", message.body_html)
        self.assertIn("Thank you for your order", message.body_text)
        self.assertTrue(message.has_attachments)
        self.assertIn("logo", message.inline_images)
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", message._name), ("res_id", "=", message.id)]
        )
        self.assertEqual(sorted(attachments.mapped("name")), ["logo.png", "order.pdf"])
        # A second sync updates, and adds nothing
        self._sync([list_item(status="Sandbox Bounced")])
        self.assertEqual(self.messages.search_count([]), 1)
        self.assertEqual(message.status, "Sandbox Bounced")

    def test_only_sandbox_email(self):
        self._sync(
            [
                list_item("msg-1"),
                list_item("msg-2", status="Delivered"),
                list_item("msg-3", status="Bounced"),
            ]
        )
        self.assertEqual(self.messages.search([]).mapped("ahasend_id"), ["msg-1"])
        # A message that AhaSend no longer lists as sandbox email is removed
        self._sync([list_item("msg-1", status="Delivered")])
        self.assertFalse(self.messages.with_context(active_test=False).search_count([]))

    def test_only_email_of_the_sending_domain(self):
        self.icp.set_param("ahasend.domain", "example.com")
        self._sync(
            [
                list_item("msg-1", sender="shop@example.com"),
                list_item("msg-2", sender="news@other.example.net"),
                list_item("msg-3", sender="Shop@EXAMPLE.COM"),
            ]
        )
        self.assertEqual(
            sorted(self.messages.search([]).mapped("ahasend_id")), ["msg-1", "msg-3"]
        )
        # Without a sending domain in the settings, every domain counts
        self.icp.set_param("ahasend.domain", False)
        self._sync([list_item("msg-2", sender="news@other.example.net")])
        self.assertEqual(self.messages.search_count([]), 3)

    def test_no_content_of_email_that_is_no_sandbox_email(self):
        self._sync([list_item()])
        message = self.messages.search([])
        message.content_state = "pending"
        answer = json_response(
            {"id": "msg-1", "status": "Delivered", "content": raw_email().decode()}
        )
        logger = "odoo.addons.mail_sandbox_ahasend_inbox.models.ahasend_inbox_message"
        with patch(REQUEST, return_value=answer), self.assertLogs(logger, "WARNING"):
            result = message.inbox_get()
        self.assertTrue(result["removed"])
        self.assertFalse(message.exists())

    def test_send_test_email(self):
        self.icp.set_param("ahasend.sandbox_smtp_user", "sandbox-user")
        self.icp.set_param("ahasend.sandbox_smtp_password", "sandbox-password")
        server = self.env["ir.mail_server"]._ahasend_sandbox_server_setup()
        recipient = self.messages.inbox_send_test("Tester@Example.org")
        self.assertEqual(recipient, "tester@example.org")
        mail = self.env["mail.mail"].search(
            [("email_to", "=", "tester@example.org")], order="id desc", limit=1
        )
        self.assertEqual(mail.mail_server_id, server)
        # Odoo sends no email in tests, so the email stays outgoing there
        self.assertNotEqual(mail.state, "exception")
        self.assertIn(self.env.cr.dbname, mail.subject)
        with self.assertRaises(UserError):
            self.messages.inbox_send_test("not an address")

    def test_test_email_sender(self):
        server_class = type(self.env["ir.mail_server"])
        user = self.env.user
        with patch.object(
            server_class, "_get_default_from_address", return_value=False
        ):
            user.email = False
            with self.assertRaises(UserError):
                self.messages._inbox_test_sender()
            user.email = "tester@elsewhere.org"
            self.assertIn("tester@elsewhere.org", self.messages._inbox_test_sender())
            # The sandbox credential only sends from the sending domain
            self.icp.set_param("ahasend.domain", "example.com")
            self.assertEqual(self.messages._inbox_test_sender(), "odoo@example.com")
            user.email = "tester@example.com"
            self.assertIn("tester@example.com", self.messages._inbox_test_sender())
        with patch.object(
            server_class, "_get_default_from_address", return_value="info@example.com"
        ):
            self.assertEqual(self.messages._inbox_test_sender(), "info@example.com")

    def test_no_test_email_without_sandbox_server(self):
        self.env["ir.mail_server"]._ahasend_sandbox_server().active = False
        with self.assertRaises(UserError):
            self.messages.inbox_send_test("tester@example.org")

    def test_no_test_email_from_production(self):
        self.icp.set_param("database.is_neutralized", False)
        with self.assertRaises(UserError):
            self.messages.inbox_send_test("tester@example.org")

    def test_content_from_parsed_content(self):
        content = {
            "id": "msg-1",
            "content_parsed": {
                "headers": {"Subject": "Your order", "X-Test": ["a", "b"]},
                "parts": [
                    {"content_type": "text/plain; charset=utf-8", "content": "Hi"},
                    {"content_type": "text/html", "content": "<p>Hi</p>"},
                ],
                "attachments": [
                    {
                        "filename": "order.pdf",
                        "content_type": "application/pdf",
                        "content": base64.b64encode(b"%PDF").decode(),
                    }
                ],
            },
        }
        self._sync([list_item()], content)
        message = self.messages.search([])
        self.assertEqual(message.body_html, "<p>Hi</p>")
        self.assertEqual(message.body_text, "Hi")
        self.assertIn(["X-Test", "b"], message.headers)
        self.assertTrue(message.has_attachments)

    def test_expired_content(self):
        self._sync([list_item()])
        self.assertEqual(self.messages.search([]).content_state, "expired")

    def test_deleted_email_stays_deleted(self):
        self._sync([list_item()], {"id": "msg-1", "content": raw_email().decode()})
        message = self.messages.search([])
        message.inbox_delete()
        self._sync([list_item()])
        self.assertFalse(self.messages.search([]))
        self.assertEqual(
            self.messages.with_context(active_test=False).search_count([]), 1
        )

    def test_cleanup(self):
        self.icp.set_param("ahasend.inbox_keep_days", 7)
        self._sync([list_item()], {"id": "msg-1", "content": raw_email().decode()})
        message = self.messages.search([])
        message.date = fields.Datetime.now() - timedelta(days=8)
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", message._name), ("res_id", "=", message.id)]
        )
        self.assertTrue(attachments)
        self.messages._inbox_cleanup()
        self.assertFalse(message.exists())
        self.assertFalse(attachments.exists())
        # 0 keeps everything
        self._sync([list_item("msg-2")])
        self.messages.search([]).date = fields.Datetime.now() - timedelta(days=800)
        self.icp.set_param("ahasend.inbox_keep_days", 0)
        self.messages._inbox_cleanup()
        self.assertTrue(self.messages.search([]))

    def test_html_document(self):
        self._sync([list_item()], {"id": "msg-1", "content": raw_email().decode()})
        message = self.messages.search([])
        document = message._inbox_html_document()
        self.assertIn("Content-Security-Policy", document)
        self.assertIn("img-src data: ;", document)
        self.assertIn("data:image/png;base64,", document)
        self.assertNotIn("cid:logo", document)
        self.assertIn('<base target="_blank">', document)
        self.assertIn("https:", message._inbox_html_document(show_images=True))
        result = message.inbox_get()
        self.assertTrue(result["has_remote_images"])
        self.assertTrue(message.is_read)
        self.assertEqual(len(result["attachments"]), 2)

    def test_text_only_email(self):
        raw = raw_email(html=False, attachment=False)
        self._sync([list_item()], {"id": "msg-1", "content": raw.decode()})
        message = self.messages.search([])
        self.assertFalse(message.body_html)
        self.assertIn("<pre", message._inbox_html_document())

    def test_link_to_the_document(self):
        partner = self.env["res.partner"].create({"name": "Customer"})
        mail = self.env["mail.message"].create(
            {
                "model": "res.partner",
                "res_id": partner.id,
                "message_id": "<order-1@example.com>",
                "body": "Hi",
            }
        )
        self._sync([list_item()])
        message = self.messages.search([])
        self.assertEqual(message.mail_message_id, mail)
        self.assertEqual(message.res_model, "res.partner")
        self.assertEqual(message.res_id, partner.id)
        self.assertEqual(message.tag_ids.name, "Contact")

    def test_search(self):
        self._sync(
            [
                list_item("msg-1"),
                list_item(
                    "msg-2",
                    subject="Password reset",
                    recipient="admin@example.net",
                    message_id="<other@example.com>",
                ),
            ]
        )
        first = self.messages.search([("ahasend_id", "=", "msg-1")])
        second = self.messages.search([("ahasend_id", "=", "msg-2")])
        second.inbox_set_tags(["Important"])
        first.is_read = True

        def find(query):
            return self.messages.search(self.messages._inbox_search_domain(query))

        self.assertEqual(find("to:admin"), second)
        self.assertEqual(find('subject:"password reset"'), second)
        self.assertEqual(find("-to:admin"), first)
        self.assertEqual(find("tag:important"), second)
        self.assertEqual(find("is:unread"), second)
        self.assertEqual(find("is:read order"), first)
        yesterday = fields.Date.today() - timedelta(days=1)
        tomorrow = fields.Date.today() + timedelta(days=1)
        self.assertEqual(find(f"after:{yesterday}"), first | second)
        self.assertFalse(find(f"before:{yesterday}"))
        self.assertFalse(find(f"after:{tomorrow}"))
        self.assertEqual(find("from:shop@example.com"), first | second)
        self.assertEqual(find(""), first | second)
        result = self.messages.inbox_list(query="reset")
        self.assertEqual(result["total"], 1)

    def test_access(self):
        users = self.env["res.users"]
        # Odoo 19 renamed groups_id to group_ids
        groups = "group_ids" if "group_ids" in users._fields else "groups_id"
        user = users.create(
            {
                "name": "Tester",
                "login": "inbox-tester",
                groups: [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        with self.assertRaises(AccessError):
            self.messages.with_user(user).inbox_state()

    def test_setting_follows_the_test_copies_box(self):
        arch = self.env["res.config.settings"].get_view(view_type="form")["arch"]
        tree = etree.fromstring(arch)
        box = tree.xpath("//setting[@id='mail_sandbox_ahasend']")[0]
        following = box.getnext()
        self.assertEqual(following.get("id"), "mail_sandbox_ahasend_inbox")
        self.assertIn("#test-inbox-in-odoo", following.get("documentation"))

    def test_menu_only_in_test_databases(self):
        menu = self.env.ref("mail_sandbox_ahasend_inbox.menu_ahasend_inbox_root")
        self.assertNotIn(menu.id, self.env["ir.ui.menu"]._load_menus_blacklist())
        self.icp.set_param("database.is_neutralized", False)
        self.assertIn(menu.id, self.env["ir.ui.menu"]._load_menus_blacklist())

    def test_parse_time(self):
        self.assertEqual(
            str(_parse_time("2026-11-30T10:00:00.123456789+01:00")),
            "2026-11-30 09:00:00.123456",
        )
        self.assertFalse(_parse_time("yesterday"))

    def test_create_and_remove_key(self):
        self.icp.set_param("database.is_neutralized", False)
        self.icp.set_param("ahasend.api_key", "aha-sk-test")
        self.icp.set_param("ahasend.inbox_api_key", False)
        self.icp.set_param("ahasend.domain", "example.com")
        settings = self.env["res.config.settings"].create({})
        created = {"id": "key-1", "secret_key": "aha-sk-read"}
        with patch(REQUEST, return_value=json_response(created, 201)) as request:
            settings.action_ahasend_inbox_create_key()
        self.assertTrue(request.call_args.args[1].endswith("/api-keys"))
        self.assertEqual(
            request.call_args.kwargs["json"]["scopes"],
            ["messages:read:{example.com}"],
        )
        self.assertEqual(self.icp.get_param("ahasend.inbox_api_key"), "aha-sk-read")
        self.assertEqual(self.icp.get_param("ahasend.inbox_api_key_id"), "key-1")
        settings = self.env["res.config.settings"].create({})
        with self.assertRaises(UserError):
            settings.action_ahasend_inbox_create_key()
        with patch(REQUEST, return_value=json_response(None, 204)) as request:
            settings.action_ahasend_inbox_remove_key()
        self.assertEqual(request.call_args.args[0], "DELETE")
        self.assertTrue(request.call_args.args[1].endswith("/api-keys/key-1"))
        self.assertFalse(self.icp.get_param("ahasend.inbox_api_key"))

    def test_ip_allow_list(self):
        settings = self.env["res.config.settings"]
        self.assertEqual(
            settings._ahasend_inbox_ip_list(
                "203.0.113.4, 198.51.100.7/24\n2001:db8::1 203.0.113.4"
            ),
            ["203.0.113.4/32", "198.51.100.0/24", "2001:db8::1/128"],
        )
        self.assertEqual(settings._ahasend_inbox_ip_list(""), [])
        for wrong in ("not-an-ip", "0.0.0.0/0", "::/0"):
            with self.assertRaises(UserError):
                settings._ahasend_inbox_ip_list(wrong)

    def test_create_key_with_ip_allow_list(self):
        self.icp.set_param("database.is_neutralized", False)
        self.icp.set_param("ahasend.api_key", "aha-sk-test")
        self.icp.set_param("ahasend.inbox_api_key", False)
        self.icp.set_param("ahasend.inbox_ip_allow_list", "203.0.113.4")
        settings = self.env["res.config.settings"].create({})
        created = {"id": "key-1", "secret_key": "aha-sk-read"}
        with patch(REQUEST, return_value=json_response(created, 201)) as request:
            settings.action_ahasend_inbox_create_key()
        self.assertEqual(
            request.call_args.kwargs["json"]["ip_allow_list"], ["203.0.113.4/32"]
        )

    def test_change_ip_allow_list_updates_the_key(self):
        self.icp.set_param("database.is_neutralized", False)
        self.icp.set_param("ahasend.api_key", "aha-sk-test")
        self.icp.set_param("ahasend.inbox_api_key_id", "key-1")
        settings = self.env["res.config.settings"].create(
            {"mail_sandbox_ahasend_inbox_ip_allow_list": "198.51.100.7/24"}
        )
        with patch(REQUEST, return_value=json_response({"id": "key-1"})) as request:
            settings.execute()
        calls = [call for call in request.call_args_list if call.args[0] == "PUT"]
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].args[1].endswith("/api-keys/key-1"))
        self.assertEqual(
            calls[0].kwargs["json"], {"ip_allow_list": ["198.51.100.0/24"]}
        )
        self.assertEqual(
            self.icp.get_param("ahasend.inbox_ip_allow_list"), "198.51.100.0/24"
        )
        # Saving again without a change calls AhaSend no more
        settings = self.env["res.config.settings"].create({})
        with patch(REQUEST, return_value=json_response({})) as request:
            settings.execute()
        self.assertFalse(
            [call for call in request.call_args_list if call.args[0] == "PUT"]
        )
        # Emptying the list removes it from the key
        settings = self.env["res.config.settings"].create(
            {"mail_sandbox_ahasend_inbox_ip_allow_list": ""}
        )
        with patch(REQUEST, return_value=json_response({"id": "key-1"})) as request:
            settings.execute()
        calls = [call for call in request.call_args_list if call.args[0] == "PUT"]
        self.assertEqual(calls[0].kwargs["json"], {"ip_allow_list": []})

    def test_ip_allow_list_in_a_copy_changes_no_key(self):
        # The copy has no API key of the settings to change the key with
        self.icp.set_param("ahasend.inbox_api_key_id", "key-1")
        settings = self.env["res.config.settings"].create(
            {"mail_sandbox_ahasend_inbox_ip_allow_list": "203.0.113.4"}
        )
        with patch(REQUEST, return_value=json_response({})) as request:
            settings.execute()
        self.assertFalse(
            [call for call in request.call_args_list if call.args[0] == "PUT"]
        )

    def test_neutralization_keeps_the_inbox_key(self):
        from odoo.modules.neutralize import neutralize_database

        self.icp.set_param("ahasend.api_key", "aha-sk-test")
        self.env.flush_all()
        neutralize_database(self.env.cr)
        self.env.invalidate_all()
        self.assertFalse(self.icp.get_param("ahasend.api_key"))
        self.assertEqual(self.icp.get_param("ahasend.inbox_api_key"), "aha-sk-inbox")

    def test_partner_button(self):
        partner = self.env["res.partner"].create(
            {"name": "Customer", "email": "customer@example.org"}
        )
        self._sync([list_item()])
        self.assertEqual(partner.ahasend_inbox_count, 1)
        action = partner.action_ahasend_inbox()
        self.assertEqual(action["params"]["query"], "to:customer@example.org")
