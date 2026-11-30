# Copyright 2026 AhaSend B.V.
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import email
import email.policy
import logging
import re
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone

from markupsafe import escape

from odoo import api, fields, models, modules
from odoo.exceptions import AccessError, UserError
from odoo.tools import email_normalize
from odoo.tools.misc import find_in_path

from odoo.addons.mail_ahasend.models.ahasend_api import AhaSendError

from . import html_check, link_check

_logger = logging.getLogger(__name__)

GROUP = "mail_sandbox_ahasend_inbox.group_ahasend_inbox"
DEFAULT_KEEP_DAYS = 30
# A sync looks this far back past the newest message it has, so that late
# messages and status changes are picked up
SYNC_OVERLAP = timedelta(minutes=10)
# Several screens poll for new messages; AhaSend is asked at most this often
SYNC_INTERVAL = 15
SYNC_MAX_PAGES = 10
CONTENT_PER_SYNC = 20
# pg_try_advisory_xact_lock key, so that one sync runs at a time
SYNC_LOCK = 718246501
# The last sync of each database, in this worker
_last_sync = {}

TOKEN = re.compile(r'(-?)(\w+):"([^"]*)"|(-?)(\w+):(\S+)|(-?)"([^"]*)"|(-?)(\S+)')
CID = re.compile(r"""cid:([^"'\s)>]+)""", re.I)
HEAD = re.compile(r"<head\b[^>]*>", re.I)
HTML_TAG = re.compile(r"<html\b[^>]*>", re.I)
REMOTE_IMAGE = re.compile(
    r"""<img\b[^>]*\bsrc\s*=\s*["']?https?://|url\(\s*["']?https?://""", re.I
)


def _parse_time(value):
    """Turn an RFC 3339 time of AhaSend into a naive UTC datetime."""
    if not value:
        return False
    value = value.strip().replace("Z", "+00:00")
    # Python before 3.11 reads at most six digits of a fraction
    value = re.sub(r"(\.\d{6})\d+", r"\1", value)
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return False
    if moment.tzinfo:
        moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    return moment


def _part_text(part):
    """Return the text of an email part, also with an unknown charset."""
    try:
        return part.get_content()
    except (LookupError, UnicodeError, KeyError):
        data = part.get_payload(decode=True) or b""
        return data.decode("utf-8", "replace")


def _html_to_png(html, width):
    """Render HTML to a PNG image with wkhtmltoimage, or return None.

    Unlike Odoo's own helper, an image that cannot be loaded leaves a gap
    instead of failing the whole image.
    """
    if modules.module.current_test:
        return None
    try:
        binary = find_in_path("wkhtmltoimage")
    except OSError:
        _logger.warning("AhaSend: wkhtmltoimage is missing, no screenshots")
        return None
    with tempfile.TemporaryDirectory() as directory:
        source = f"{directory}/email.html"
        target = f"{directory}/email.png"
        with open(source, "w", encoding="utf-8") as file:
            file.write(html)
        command = [
            binary,
            "--quiet",
            "--disable-local-file-access",
            "--disable-javascript",
            "--load-error-handling",
            "ignore",
            "--load-media-error-handling",
            "ignore",
            "--width",
            str(width),
            "--format",
            "png",
            source,
            target,
        ]
        try:
            subprocess.run(command, capture_output=True, timeout=60, check=False)
            with open(target, "rb") as file:
                return file.read() or None
        except (OSError, subprocess.TimeoutExpired) as error:
            _logger.warning("AhaSend: screenshot failed: %s", error)
            return None


def _is_sandbox(status):
    """Tell whether an AhaSend status is that of a sandbox email, such as
    Sandbox Delivered. The test inbox keeps no other email."""
    return (status or "").strip().lower().startswith("sandbox")


def _rfc3339(moment):
    return moment.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


class AhaSendInboxMessage(models.Model):
    _name = "ahasend.inbox.message"
    _description = "AhaSend test inbox message"
    _order = "date desc, id desc"
    _rec_name = "subject"

    ahasend_id = fields.Char(string="AhaSend ID", required=True, index=True)
    message_id_header = fields.Char(string="Message-ID", index=True)
    subject = fields.Char()
    email_from = fields.Char(string="From")
    email_to = fields.Char(string="To", index=True)
    date = fields.Datetime(index=True)
    status = fields.Char()
    ahasend_tags = fields.Char(string="AhaSend tags")
    is_read = fields.Boolean(string="Read")
    active = fields.Boolean(default=True)
    tag_ids = fields.Many2many("ahasend.inbox.tag", string="Tags")
    content_state = fields.Selection(
        [
            ("pending", "Not loaded yet"),
            ("loaded", "Loaded"),
            ("expired", "No longer kept by AhaSend"),
        ],
        default="pending",
        required=True,
    )
    body_html = fields.Text(string="HTML")
    body_text = fields.Text(string="Text")
    headers = fields.Json()
    raw = fields.Binary(string="Source", attachment=True)
    size = fields.Integer()
    inline_images = fields.Json()
    has_attachments = fields.Boolean()
    partner_id = fields.Many2one("res.partner", string="Recipient", index=True)
    mail_message_id = fields.Many2one("mail.message", ondelete="set null")
    res_model = fields.Char(string="Document model")
    res_id = fields.Many2oneReference(model_field="res_model", string="Document")
    record_name = fields.Char(string="Document name")

    def unlink(self):
        self.env["ir.attachment"].sudo().search(
            [("res_model", "=", self._name), ("res_id", "in", self.ids)]
        ).unlink()
        return super().unlink()

    # Availability and keys

    @api.model
    def _inbox_check_access(self):
        if not (self.env.su or self.env.user.has_group(GROUP)):
            raise AccessError(self.env._("You have no access to the test inbox."))

    @api.model
    def _inbox_api_key(self):
        """The read-only key of the test inbox, or in a database that still
        has it, the API key of the AhaSend settings."""
        icp = self.env["ir.config_parameter"].sudo()
        return icp.get_param("ahasend.inbox_api_key") or icp.get_param(
            "ahasend.api_key"
        )

    @api.model
    def _inbox_is_test_database(self):
        servers = self.env["ir.mail_server"]
        return servers._ahasend_is_copy() or servers._ahasend_sandbox_is_forced()

    @api.model
    def _inbox_unavailable_reason(self):
        """Explain why this database has no test inbox, or return False."""
        icp = self.env["ir.config_parameter"].sudo()
        if not self._inbox_is_test_database():
            return self.env._(
                "This database sends real email. The test inbox shows the "
                "email of test copies of this database, and of a database "
                "whose AhaSend setting Send to the test inbox is Always."
            )
        if not icp.get_param("ahasend.account_id") or not self._inbox_api_key():
            return self.env._(
                "The test inbox has no AhaSend key to read the email with. In "
                "the production database, click Turn on the test inbox in the "
                "Test inbox in Odoo box, then make a new copy. Or fill in a key "
                "under Test inbox key in this database (developer mode)."
            )
        return False

    @api.model
    def _inbox_keep_days(self):
        value = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("ahasend.inbox_keep_days", DEFAULT_KEEP_DAYS)
        )
        try:
            return max(0, int(value))
        except (TypeError, ValueError):
            return DEFAULT_KEEP_DAYS

    # Sync

    @api.model
    def _inbox_sync(self, force=False):
        """Fetch the new email of this database from AhaSend.

        :param force: ask AhaSend even when it was asked a moment ago
        :return: the number of new messages
        """
        if self._inbox_unavailable_reason():
            return 0
        dbname = self.env.cr.dbname
        now = time.monotonic()
        if not force and now - _last_sync.get(dbname, 0) < SYNC_INTERVAL:
            return 0
        self.env.cr.execute("SELECT pg_try_advisory_xact_lock(%s)", [SYNC_LOCK])
        if not self.env.cr.fetchone()[0]:
            return 0
        _last_sync[dbname] = now
        messages = self.sudo().with_context(active_test=False)
        keep_days = self._inbox_keep_days()
        utcnow = fields.Datetime.now()
        newest = messages.search([], order="date desc", limit=1).date
        since = newest - SYNC_OVERLAP if newest else utcnow - timedelta(days=30)
        if keep_days:
            since = max(since, utcnow - timedelta(days=keep_days))
        params = {
            "tags": self.env["ir.mail_server"]._ahasend_sandbox_tag(),
            "from_time": _rfc3339(since),
            "limit": 100,
        }
        api_helper = self.env["ahasend.api"]
        key = self._inbox_api_key()
        domains = self._inbox_domains()
        new = 0
        for _page in range(SYNC_MAX_PAGES):
            result = api_helper._ahasend_request(
                "GET", "/messages", params=params, api_key=key
            )
            for item in result.get("data") or []:
                new += messages._inbox_upsert(item, domains)
            pagination = result.get("pagination") or {}
            if not pagination.get("has_more") or not pagination.get("next_cursor"):
                break
            params["after"] = pagination["next_cursor"]
        pending = messages.search(
            [("content_state", "=", "pending")], limit=CONTENT_PER_SYNC
        )
        pending._inbox_load_content(raise_errors=False)
        self._inbox_cleanup()
        return new

    @api.model
    def _inbox_domains(self):
        """Return the sending domains whose email the test inbox shows, in
        lower case, or an empty list when the settings name none."""
        return [
            domain.strip().lower()
            for domain in self.env["ahasend.api"]._ahasend_domains()
            if domain and domain.strip()
        ]

    @api.model
    def _inbox_sender_allowed(self, sender, domains):
        """Tell whether an email from this sender belongs in the test inbox:
        its domain is one of the sending domains, when the settings name
        any."""
        if not domains:
            return True
        address = email_normalize(sender or "")
        return bool(address) and address.rsplit("@", 1)[1] in domains

    @api.model
    def _inbox_upsert(self, item, domains=None):
        """Add or update a message from the list of AhaSend.

        :return: 1 when the message is new
        """
        ahasend_id = item.get("id")
        if not ahasend_id:
            return 0
        tags = ", ".join(item.get("tags") or [])
        existing = self.with_context(active_test=False).search(
            [("ahasend_id", "=", ahasend_id)], limit=1
        )
        if domains is None:
            domains = self._inbox_domains()
        if not _is_sandbox(item.get("status")) or not self._inbox_sender_allowed(
            item.get("sender"), domains
        ):
            # Only sandbox email of the sending domains belongs in the test
            # inbox: email that was delivered for real or sent from another
            # domain stays out, also with the tag of this database, and a
            # message that turns out not to belong is removed
            existing.sudo().unlink()
            return 0
        if existing:
            if existing.status != item.get("status") or existing.ahasend_tags != tags:
                existing.write({"status": item.get("status"), "ahasend_tags": tags})
            return 0
        values = {
            "ahasend_id": ahasend_id,
            "message_id_header": item.get("message_id"),
            "subject": item.get("subject"),
            "email_from": item.get("sender"),
            "email_to": item.get("recipient"),
            "date": _parse_time(item.get("created_at")) or fields.Datetime.now(),
            "status": item.get("status"),
            "ahasend_tags": tags,
        }
        values.update(self._inbox_link_values(values))
        self.create(values)
        return 1

    @api.model
    def _inbox_link_values(self, values):
        """Link a message to its recipient and to the Odoo document it came
        from, and tag it with the kind of document."""
        result = {}
        env = self.sudo().env
        recipient = email_normalize(values.get("email_to") or "")
        if recipient:
            partner = env["res.partner"].search(
                [("email_normalized", "=", recipient)], limit=1
            )
            result["partner_id"] = partner.id or False
        tag_names = []
        header = (values.get("message_id_header") or "").strip()
        if header:
            bare = header.strip("<>")
            candidates = [bare, f"<{bare}>"]
            message = env["mail.message"].search(
                [("message_id", "in", candidates)], limit=1
            )
            if message:
                result.update(
                    mail_message_id=message.id,
                    res_model=message.model or False,
                    res_id=message.res_id or False,
                    record_name=message.record_name or False,
                )
                if message.model:
                    tag_names.append(env["ir.model"]._get(message.model).name)
            if "mailing.trace" in env:
                trace = env["mailing.trace"].search(
                    [("message_id", "in", candidates)], limit=1
                )
                if trace.mass_mailing_id:
                    tag_names.append(trace.mass_mailing_id.display_name)
        if tag_names:
            result["tag_ids"] = [
                (6, 0, env["ahasend.inbox.tag"]._inbox_get_or_create(tag_names).ids)
            ]
        return result

    def _inbox_load_content(self, raise_errors=True):
        """Fetch the content of messages from AhaSend."""
        api_helper = self.env["ahasend.api"]
        key = self._inbox_api_key()
        for message in self:
            try:
                result = api_helper._ahasend_request(
                    "GET", f"/messages/{message.ahasend_id}", api_key=key
                )
            except AhaSendError as error:
                if error.status == 404:
                    message.content_state = "expired"
                    continue
                if raise_errors:
                    raise
                _logger.warning(
                    "AhaSend: could not load message %s: %s",
                    message.ahasend_id,
                    error,
                )
                continue
            except UserError:
                if raise_errors:
                    raise
                continue
            status = result.get("status") or message.status
            if not _is_sandbox(status):
                _logger.warning(
                    "AhaSend: message %s is no sandbox email (%s), not shown "
                    "in the test inbox",
                    message.ahasend_id,
                    status,
                )
                message.sudo().unlink()
                continue
            message.status = status
            raw = result.get("content")
            if raw:
                message._inbox_store_raw(
                    raw.encode("utf-8", "surrogateescape")
                    if isinstance(raw, str)
                    else raw
                )
            elif result.get("content_parsed"):
                message._inbox_store_parsed(result["content_parsed"])
            else:
                message.content_state = "expired"

    def _inbox_store_raw(self, raw):
        """Keep the RFC 822 source of a message, with its parts."""
        self.ensure_one()
        parsed = email.message_from_bytes(raw, policy=email.policy.default)
        html_part = parsed.get_body(preferencelist=("html",))
        text_part = parsed.get_body(preferencelist=("plain",))
        headers = [[name, str(value)] for name, value in parsed.items()]
        attachments = []
        for part in parsed.walk():
            if part.is_multipart() or part in (html_part, text_part):
                continue
            data = part.get_payload(decode=True)
            if data is None:
                continue
            content_id = (part.get("Content-ID") or "").strip().strip("<>")
            attachments.append(
                {
                    "filename": part.get_filename() or content_id or "attachment",
                    "content_type": part.get_content_type(),
                    "data": data,
                    "content_id": content_id,
                    "inline": part.get_content_disposition() != "attachment"
                    and bool(content_id),
                }
            )
        values = {
            "raw": base64.b64encode(raw),
            "size": len(raw),
            "headers": headers,
            "body_html": _part_text(html_part) if html_part else False,
            "body_text": _part_text(text_part) if text_part else False,
        }
        if not self.subject and parsed["Subject"]:
            values["subject"] = str(parsed["Subject"])
        self._inbox_store(values, attachments)

    def _inbox_store_parsed(self, parsed):
        """Keep a message from the parsed content of AhaSend, when AhaSend
        gives no source."""
        self.ensure_one()
        values = {"headers": [], "body_html": False, "body_text": False}
        for name, value in (parsed.get("headers") or {}).items():
            for item in value if isinstance(value, list) else [value]:
                values["headers"].append([name, str(item)])
        for part in parsed.get("parts") or []:
            kind = (part.get("content_type") or "").split(";")[0].strip()
            if kind == "text/html" and not values["body_html"]:
                values["body_html"] = part.get("content")
            elif kind == "text/plain" and not values["body_text"]:
                values["body_text"] = part.get("content")
        attachments = []
        for item in parsed.get("attachments") or []:
            content_id = (item.get("content_id") or "").strip("<>")
            attachments.append(
                {
                    "filename": item.get("filename") or content_id or "attachment",
                    "content_type": item.get("content_type"),
                    "data": base64.b64decode(item.get("content") or ""),
                    "content_id": content_id,
                    "inline": bool(content_id),
                }
            )
        values["size"] = sum(len(item["data"]) for item in attachments) + len(
            (values["body_html"] or "") + (values["body_text"] or "")
        )
        self._inbox_store(values, attachments)

    def _inbox_store(self, values, attachments):
        attachment_model = self.env["ir.attachment"].sudo()
        attachment_model.search(
            [("res_model", "=", self._name), ("res_id", "=", self.id)]
        ).unlink()
        inline = {}
        for item in attachments:
            attachment = attachment_model.create(
                {
                    "name": item["filename"],
                    "raw": item["data"],
                    "mimetype": item["content_type"],
                    "res_model": self._name,
                    "res_id": self.id,
                    "description": item["content_id"] or False,
                }
            )
            if item["content_id"]:
                inline[item["content_id"]] = attachment.id
        values.update(
            content_state="loaded",
            inline_images=inline,
            has_attachments=any(not item["inline"] for item in attachments),
        )
        self.write(values)

    @api.model
    def _inbox_cleanup(self):
        """Delete the messages older than the number of days to keep them."""
        keep_days = self._inbox_keep_days()
        if not keep_days:
            return
        limit = fields.Datetime.now() - timedelta(days=keep_days)
        old = (
            self.sudo()
            .with_context(active_test=False)
            .search([("date", "<", limit)], limit=1000)
        )
        old.unlink()

    @api.model
    def _inbox_cron(self):
        if not self._inbox_unavailable_reason():
            try:
                self._inbox_sync(force=True)
            except UserError as error:
                _logger.warning("AhaSend: test inbox sync failed: %s", error)
        self._inbox_cleanup()

    # Search

    @api.model
    def _inbox_search_domain(self, query):
        """Turn a search like Mailpit's into a domain.

        ``from:``, ``to:``, ``subject:``, ``tag:``, ``status:``, ``is:read``,
        ``is:unread``, ``has:attachment``, ``before:`` and ``after:``
        (YYYY-MM-DD), quoted phrases and plain words, which match the
        subject, the addresses and the text. A leading ``-`` excludes.
        """
        domain = []
        for match in TOKEN.finditer(query or ""):
            if match.group(2):
                negate, key, value = match.group(1, 2, 3)
            elif match.group(5):
                negate, key, value = match.group(4, 5, 6)
            elif match.group(8) is not None:
                negate, key, value = match.group(7), None, match.group(8)
            else:
                negate, key, value = match.group(9), None, match.group(10)
            key = (key or "").lower()
            value = value.strip()
            if not value:
                continue
            term = self._inbox_search_term(key, value)
            if term is None:
                # An unknown key: search it as text
                term = self._inbox_search_term("", f"{key}:{value}")
            if negate:
                term = ["!"] + term
            domain.append(term)
        result = []
        for term in domain:
            result = term if not result else ["&"] + result + term
        return result

    @api.model
    def _inbox_search_term(self, key, value):
        lowered = value.lower()
        if key == "from":
            return [("email_from", "ilike", value)]
        if key == "to":
            return [("email_to", "ilike", value)]
        if key == "subject":
            return [("subject", "ilike", value)]
        if key == "status":
            return [("status", "ilike", value)]
        if key == "tag":
            return [
                "|",
                ("tag_ids.name", "ilike", value),
                ("ahasend_tags", "ilike", value),
            ]
        if key == "is":
            if lowered in ("read", "seen"):
                return [("is_read", "=", True)]
            if lowered in ("unread", "unseen", "new"):
                return [("is_read", "=", False)]
            if lowered == "tagged":
                return [("tag_ids", "!=", False)]
            return None
        if key == "has" and lowered.startswith("attachment"):
            return [("has_attachments", "=", True)]
        if key in ("before", "after"):
            moment = _parse_time(value) or _parse_time(f"{value}T00:00:00")
            if not moment:
                return None
            return [("date", "<" if key == "before" else ">=", moment)]
        if key:
            return None
        return [
            "|",
            "|",
            "|",
            ("subject", "ilike", value),
            ("email_from", "ilike", value),
            ("email_to", "ilike", value),
            ("body_text", "ilike", value),
        ]

    # Display

    def _inbox_html_document(self, show_images=False):
        """Return the HTML of a message, ready for a sandboxed frame.

        Inline images are embedded. Remote images, fonts and styles load only
        with ``show_images``: they could tell a server that the email was
        read. Links open in a new tab.
        """
        self.ensure_one()
        body = self.body_html
        if not body:
            body = (
                '<pre style="white-space:pre-wrap;font-family:monospace">'
                f"{escape(self.body_text or '')}</pre>"
            )
        inline = self.inline_images or {}
        if inline:
            attachments = self.env["ir.attachment"].sudo().browse(inline.values())
            by_id = {attachment.id: attachment for attachment in attachments.exists()}

            def embed(match):
                attachment = by_id.get(inline.get(match.group(1)))
                if not attachment:
                    return match.group(0)
                data = base64.b64encode(attachment.raw or b"").decode()
                return f"data:{attachment.mimetype};base64,{data}"

            body = CID.sub(embed, body)
        remote = "https: http:" if show_images else ""
        policy = (
            "default-src 'none'; "
            f"img-src data: {remote}; "
            f"style-src 'unsafe-inline' data: {remote}; "
            f"font-src data: {remote}; "
            "media-src data:"
        )
        head = (
            '<meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
            '<base target="_blank">'
        )
        if HEAD.search(body):
            return HEAD.sub(lambda match: match.group(0) + head, body, count=1)
        if HTML_TAG.search(body):
            return HTML_TAG.sub(
                lambda match: f"{match.group(0)}<head>{head}</head>", body, count=1
            )
        return f"<!DOCTYPE html><html><head>{head}</head><body>{body}</body></html>"

    def _inbox_screenshot(self, width=600):
        """Return a PNG image of the HTML of a message, or None.

        Remote images load, as for a recipient who shows them.
        """
        self.ensure_one()
        if self.content_state == "pending":
            self._inbox_load_content()
            if not self.exists():
                return None
        if not (self.body_html or self.body_text):
            return None
        width = min(max(int(width), 320), 1600)
        return _html_to_png(self._inbox_html_document(show_images=True), width)

    def _inbox_summary(self):
        return [
            {
                "id": message.id,
                "subject": message.subject or "",
                "email_from": message.email_from or "",
                "email_to": message.email_to or "",
                "date": fields.Datetime.to_string(message.date),
                "is_read": message.is_read,
                "has_attachments": message.has_attachments,
                "size": message.size,
                "status": message.status or "",
                "tags": message.tag_ids.mapped("name"),
            }
            for message in self
        ]

    # Methods of the test inbox screen

    @api.model
    def inbox_state(self):
        self._inbox_check_access()
        reason = self._inbox_unavailable_reason()
        return {
            "available": not reason,
            "reason": reason or "",
            "unread": self.search_count([("is_read", "=", False)]),
            "tags": self.env["ahasend.inbox.tag"].search([], limit=500).mapped("name"),
            "platforms": html_check.platforms(),
            "keep_days": self._inbox_keep_days(),
            "tag": self.env["ir.mail_server"]._ahasend_sandbox_tag(),
            "user_email": self.env.user.email or "",
        }

    @api.model
    def inbox_send_test(self, email_to=None):
        """Send a test email through the AhaSend sandbox of this database.

        It only goes out where the sandbox mail server sends all email, so
        that it never reaches the recipient.

        :return: the address it was sent to
        """
        self._inbox_check_access()
        reason = self._inbox_unavailable_reason()
        if reason:
            raise UserError(reason)
        servers = self.env["ir.mail_server"]
        server = servers._ahasend_sandbox_server()
        if not server:
            raise UserError(
                self.env._(
                    "This database has no AhaSend sandbox mail server, so a "
                    "test email could not reach the test inbox. Click Use the "
                    "AhaSend test inbox in the AhaSend for test databases box."
                )
            )
        recipient = email_normalize(email_to or self.env.user.email or "")
        if not recipient:
            raise UserError(self.env._("Fill in a valid email address."))
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        body = "<p>{greeting}</p><p>{text}</p><p>{when}</p>".format(
            greeting=escape(self.env._("Hello,")),
            text=escape(
                self.env._(
                    "This is a test email of the Odoo database %(database)s. "
                    "It went to the AhaSend sandbox and was not delivered.",
                    database=self.env.cr.dbname,
                )
            ),
            when=escape(now.strftime("%Y-%m-%d %H:%M:%S %Z")),
        )
        mail = (
            self.env["mail.mail"]
            .sudo()
            .create(
                {
                    "subject": self.env._(
                        "Test email from %(database)s", database=self.env.cr.dbname
                    ),
                    "body_html": body,
                    "email_from": self._inbox_test_sender(),
                    "email_to": recipient,
                    "mail_server_id": server.id,
                    "auto_delete": False,
                }
            )
        )
        mail.send(raise_exception=False)
        if mail.state == "exception":
            raise UserError(
                self.env._(
                    "The test email could not be sent: %(reason)s",
                    reason=mail.failure_reason or "",
                )
            )
        return recipient

    @api.model
    def _inbox_test_sender(self):
        """Return the sender of a test email.

        The sandbox credential can only send from the sending domains, so the
        sender must be on one of them: the company's default sender or the
        user's address when it is, else an address on the sending domain.
        """
        domains = self._inbox_domains()
        candidates = [
            self.env["ir.mail_server"]._get_default_from_address(),
            self.env.user.email_formatted if self.env.user.email else False,
        ]
        for candidate in candidates:
            if candidate and self._inbox_sender_allowed(candidate, domains):
                return candidate
        if domains:
            return f"odoo@{domains[0]}"
        raise UserError(
            self.env._(
                "Odoo has no sender for the test email. Fill in a Sending "
                "domain in the AhaSend settings, or an email address on your "
                "user."
            )
        )

    @api.model
    def inbox_poll(self, force=False):
        """Fetch new email if it is time to, and return the unread count and
        the newest unread messages, for notifications."""
        self._inbox_check_access()
        error = False
        new = 0
        if not self._inbox_unavailable_reason():
            try:
                new = self._inbox_sync(force=force)
            except UserError as exception:
                error = exception.args[0]
        unread = self.search([("is_read", "=", False)], limit=5)
        return {
            "available": not self._inbox_unavailable_reason(),
            "new": new,
            "unread": self.search_count([("is_read", "=", False)]),
            "latest": unread[:new]._inbox_summary() if new else [],
            "error": error,
        }

    @api.model
    def inbox_list(self, query="", offset=0, limit=50):
        self._inbox_check_access()
        domain = self._inbox_search_domain(query)
        messages = self.search(domain, offset=offset, limit=limit)
        return {
            "messages": messages._inbox_summary(),
            "total": self.search_count(domain),
            "unread": self.search_count([("is_read", "=", False)]),
        }

    def inbox_get(self, show_images=False):
        self._inbox_check_access()
        self.ensure_one()
        if self.content_state == "pending":
            self._inbox_load_content()
            if not self.exists():
                # Removed, not refused: a refusal would undo the removal
                return {
                    "removed": True,
                    "reason": self.env._(
                        "This email is no sandbox email, so the test inbox "
                        "does not show it."
                    ),
                }
        if not self.is_read:
            self.is_read = True
        attachments = (
            self.env["ir.attachment"]
            .sudo()
            .search([("res_model", "=", self._name), ("res_id", "=", self.id)])
        )
        inline_ids = set((self.inline_images or {}).values())
        return {
            **self._inbox_summary()[0],
            "ahasend_id": self.ahasend_id,
            "message_id_header": self.message_id_header or "",
            "ahasend_tags": self.ahasend_tags or "",
            "content_state": self.content_state,
            "html": self._inbox_html_document(show_images=show_images),
            "has_html": bool(self.body_html),
            "has_remote_images": bool(
                self.body_html and REMOTE_IMAGE.search(self.body_html)
            ),
            "text": self.body_text or "",
            "headers": self.headers or [],
            "source": base64.b64decode(self.raw).decode("utf-8", "replace")
            if self.raw
            else "",
            "attachments": [
                {
                    "id": attachment.id,
                    "name": attachment.name,
                    "mimetype": attachment.mimetype,
                    "size": attachment.file_size,
                    "inline": attachment.id in inline_ids,
                }
                for attachment in attachments
            ],
            "partner": {"id": self.partner_id.id, "name": self.partner_id.display_name}
            if self.partner_id
            else False,
            "record": {
                "model": self.res_model,
                "id": self.res_id,
                "name": self.record_name or "",
            }
            if self.res_model and self.res_id
            else False,
        }

    def inbox_set_read(self, read=True):
        self._inbox_check_access()
        self.write({"is_read": read})
        return True

    def inbox_delete(self):
        """Hide messages. They stay out of the inbox, also when the next sync
        sees them again, until the cleanup removes them."""
        self._inbox_check_access()
        self.write({"active": False})
        return True

    @api.model
    def inbox_delete_all(self):
        self._inbox_check_access()
        self.search([("active", "=", True)]).write({"active": False})
        return True

    @api.model
    def inbox_mark_all_read(self):
        self._inbox_check_access()
        self.search([("is_read", "=", False)]).write({"is_read": True})
        return True

    def inbox_set_tags(self, names):
        self._inbox_check_access()
        tags = self.env["ahasend.inbox.tag"]._inbox_get_or_create(names)
        self.write({"tag_ids": [(6, 0, tags.ids)]})
        return self.tag_ids.mapped("name")

    def inbox_check_links(self):
        self._inbox_check_access()
        self.ensure_one()
        return link_check.check(self.body_html, self.body_text)

    def inbox_check_html(self, platforms=None):
        self._inbox_check_access()
        self.ensure_one()
        return html_check.check(self.body_html, platforms)
