// Copyright 2026 AhaSend B.V.
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

// The test inbox in the systray: the number of unread test email, and a
// notification when new email arrives. A test copy runs no crons, so this
// also makes Odoo load new email from AhaSend while someone has it open.
import {Component, onWillStart, onWillUnmount, useState} from "@odoo/owl";
import {MODEL, NEW_EMAIL_EVENT, UNREAD_EVENT} from "../inbox/inbox.esm";
import {_t} from "@web/core/l10n/translation";
import {browser} from "@web/core/browser/browser";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";
import {user} from "@web/core/user";

const GROUP = "mail_sandbox_ahasend_inbox.group_ahasend_inbox";
const POLL_INTERVAL = 20000;

export class AhaSendInboxSystray extends Component {
    static template = "mail_sandbox_ahasend_inbox.Systray";
    static props = {};

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({available: false, unread: 0});
        onWillStart(async () => {
            if (!(await user.hasGroup(GROUP))) {
                return;
            }
            const info = await this.orm.silent.call(MODEL, "inbox_state", []);
            this.state.available = info.available;
            this.state.unread = info.unread;
            if (info.available) {
                this.timer = browser.setInterval(() => this.poll(), POLL_INTERVAL);
                this.poll();
            }
        });
        this.onUnread = (ev) => {
            this.state.unread = ev.detail.unread;
        };
        this.env.bus.addEventListener(UNREAD_EVENT, this.onUnread);
        onWillUnmount(() => {
            browser.clearInterval(this.timer);
            this.env.bus.removeEventListener(UNREAD_EVENT, this.onUnread);
        });
    }

    async poll() {
        if (document.hidden) {
            return;
        }
        let result = null;
        try {
            result = await this.orm.silent.call(MODEL, "inbox_poll", []);
        } catch {
            return;
        }
        this.state.unread = result.unread;
        if (result.new) {
            this.env.bus.trigger(NEW_EMAIL_EVENT, result);
            this.notify(result);
        }
    }

    notify(result) {
        const first = result.latest[0];
        const title =
            result.new === 1
                ? _t("New test email")
                : _t("%s new test emails", result.new);
        const body = first ? `${first.email_to}: ${first.subject}` : "";
        this.notification.add(body, {
            title,
            type: "info",
            buttons: [
                {name: _t("Open"), primary: true, onClick: () => this.openInbox()},
            ],
        });
        const Notification = browser.Notification;
        if (Notification && Notification.permission === "granted" && document.hidden) {
            const notification = new Notification(title, {body});
            notification.onclick = () => {
                window.focus();
                this.openInbox();
            };
        }
    }

    openInbox() {
        const Notification = browser.Notification;
        if (Notification && Notification.permission === "default") {
            Notification.requestPermission();
        }
        this.action.doAction("mail_sandbox_ahasend_inbox.action_ahasend_inbox");
    }
}

registry
    .category("systray")
    .add(
        "mail_sandbox_ahasend_inbox.systray",
        {Component: AhaSendInboxSystray},
        {sequence: 40}
    );
