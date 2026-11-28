# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from odoo.addons.mass_mailing.tests.common import MassMailCommon

from .common import configure


@tagged("post_install", "-at_install")
class TestAhaSendMailingStatistics(MassMailCommon):
    """The events of AhaSend reach the statistics of a mailing.

    This needs the AhaSend delivery tracking (mail_tracking_ahasend) and the
    OCA module mail_tracking_mass_mailing, which this module does not depend
    on: without them, the tests are skipped.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        configure(cls.env)
        cls._create_mailing_list()
        cls.mailing = cls.env["mailing.mailing"].create(
            {
                "subject": "Our news",
                "mailing_model_id": cls.env["ir.model"]._get("mailing.list").id,
                "contact_list_ids": [(4, cls.mailing_list_1.id)],
                "body_html": "<p>News</p>",
            }
        )

    def setUp(self):
        super().setUp()
        tracking = self.env.get("mail.tracking.email")
        if (
            tracking is None
            or "mail_stats_id" not in tracking._fields
            or not hasattr(tracking, "_ahasend_event_process")
        ):
            self.skipTest("AhaSend delivery tracking for mailings is not installed")

    def _send(self):
        with self.mock_mail_gateway(mail_unlink_sent=True):
            self.mailing.action_send_mail()
        return self.mailing.mailing_trace_ids.sorted("id")

    def _process(self, event_type, trace, event_id):
        return self.env["mail.tracking.email"]._ahasend_event_process(
            {
                "type": event_type,
                "timestamp": "2026-11-25T09:50:16.687031577Z",
                "data": {
                    "recipient": trace.email,
                    "message_id_header": trace.message_id,
                    "is_bot": False,
                },
            },
            event_id,
        )

    def test_events_reach_the_mailing_statistics(self):
        traces = self._send()
        self.assertGreaterEqual(len(traces), 3)
        bounced, opened, delivered = traces[:3]
        # Email Marketing deleted the messages: only the traces have the
        # Message-ID that AhaSend reports
        self.assertFalse(bounced.mail_tracking_id.mail_message_id)
        self.assertTrue(self._process("message.bounced", bounced, "evt-1"))
        self.assertEqual(bounced.trace_status, "bounce")
        self.assertTrue(self._process("message.opened", opened, "evt-2"))
        self.assertEqual(opened.trace_status, "open")
        self.assertTrue(self._process("message.delivered", delivered, "evt-3"))
        self.assertEqual(delivered.trace_status, "sent")
        self.assertEqual(delivered.mail_tracking_id.state, "delivered")
        self.assertEqual(self.mailing.bounced, 1)
        self.assertEqual(self.mailing.opened, 1)

    def test_unsubscribe_in_ahasend_reaches_the_blacklist(self):
        trace = self._send()[0]
        self.assertTrue(
            self.env["mail.tracking.email"]._ahasend_suppression_process(
                {
                    "type": "suppression.created",
                    "data": {
                        "origin": "recipient",
                        "recipient": trace.email,
                        "reason": "Unsubscribed",
                        "sending_domain": "news.example.com",
                    },
                }
            )
        )
        self.assertTrue(
            self.env["mail.blacklist"].search([("email", "=", trace.email)])
        )
        # The next mailing skips the address
        mailing = self.mailing.copy()
        with self.mock_mail_gateway(mail_unlink_sent=True):
            mailing.action_send_mail()
        skipped = mailing.mailing_trace_ids.filtered(lambda t: t.email == trace.email)
        self.assertEqual(skipped.trace_status, "cancel")
