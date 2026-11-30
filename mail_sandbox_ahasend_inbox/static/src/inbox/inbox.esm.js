// Copyright 2026 AhaSend B.V.
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

// The test inbox: the email of a test copy, loaded from AhaSend, in a screen
// like Mailpit's.
import {Component, onWillStart, onWillUnmount, useState} from "@odoo/owl";
import {deserializeDateTime, formatDateTime} from "@web/core/l10n/dates";
import {_t} from "@web/core/l10n/translation";
import {browser} from "@web/core/browser/browser";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";

export const MODEL = "ahasend.inbox.message";
export const NEW_EMAIL_EVENT = "AHASEND_INBOX:NEW";
export const UNREAD_EVENT = "AHASEND_INBOX:UNREAD";
const PAGE_SIZE = 50;
const WIDTHS = {desktop: "100%", tablet: "768px", mobile: "375px"};

export function formatSize(bytes) {
    if (!bytes) {
        return "";
    }
    if (bytes < 1024) {
        return `${bytes} B`;
    }
    if (bytes < 1024 * 1024) {
        return `${(bytes / 1024).toFixed(1)} kB`;
    }
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export class AhaSendInbox extends Component {
    static template = "mail_sandbox_ahasend_inbox.Inbox";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.widths = WIDTHS;
        this.state = useState({
            available: true,
            reason: "",
            keepDays: 0,
            tag: "",
            query: this.props.action?.params?.query || "",
            messages: [],
            total: 0,
            unread: 0,
            selected: null,
            message: null,
            tab: "html",
            width: "desktop",
            showImages: false,
            loading: false,
            syncing: false,
            links: null,
            htmlCheck: null,
            openWarning: null,
            tagInput: "",
            testOpen: false,
            testTo: "",
            testSending: false,
        });
        this.onNewEmail = () => this.reload();
        onWillStart(async () => {
            const info = await this.orm.call(MODEL, "inbox_state", []);
            Object.assign(this.state, {
                available: info.available,
                reason: info.reason,
                keepDays: info.keep_days,
                tag: info.tag,
                testTo: info.user_email,
            });
            if (info.available) {
                await this.sync(false);
            }
            await this.load();
        });
        this.env.bus.addEventListener(NEW_EMAIL_EVENT, this.onNewEmail);
        this.timers = [];
        onWillUnmount(() => {
            this.env.bus.removeEventListener(NEW_EMAIL_EVENT, this.onNewEmail);
            this.timers.forEach((timer) => browser.clearTimeout(timer));
        });
    }

    // List

    async load(append = false) {
        this.state.loading = true;
        try {
            const result = await this.orm.call(MODEL, "inbox_list", [], {
                query: this.state.query,
                offset: append ? this.state.messages.length : 0,
                limit: PAGE_SIZE,
            });
            this.state.messages = append
                ? [...this.state.messages, ...result.messages]
                : result.messages;
            this.state.total = result.total;
            this.setUnread(result.unread);
        } finally {
            this.state.loading = false;
        }
    }

    async reload() {
        const shown = Math.max(this.state.messages.length, PAGE_SIZE);
        const result = await this.orm.silent.call(MODEL, "inbox_list", [], {
            query: this.state.query,
            offset: 0,
            limit: shown,
        });
        Object.assign(this.state, {
            messages: result.messages,
            total: result.total,
        });
        this.setUnread(result.unread);
    }

    async sync(force = true) {
        this.state.syncing = true;
        try {
            const result = await this.orm.call(MODEL, "inbox_poll", [], {force});
            if (result.error) {
                this.notification.add(result.error, {type: "warning"});
            }
        } finally {
            this.state.syncing = false;
        }
    }

    async onRefresh() {
        await this.sync(true);
        await this.load();
    }

    // Test email

    toggleTestForm() {
        this.state.testOpen = !this.state.testOpen;
    }

    onTestKeydown(ev) {
        if (ev.key === "Enter") {
            this.sendTest();
        }
    }

    async sendTest() {
        this.state.testSending = true;
        try {
            const recipient = await this.orm.call(MODEL, "inbox_send_test", [], {
                email_to: this.state.testTo,
            });
            this.state.testOpen = false;
            this.notification.add(
                _t(
                    "Test email sent to %s. It shows up here in a few seconds.",
                    recipient
                ),
                {type: "success"}
            );
        } finally {
            this.state.testSending = false;
        }
        // AhaSend lists a new email after a few seconds
        for (const delay of [3000, 8000, 15000]) {
            this.timers.push(browser.setTimeout(() => this.onRefresh(), delay));
        }
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter") {
            this.state.query = ev.target.value;
            this.load();
        }
    }

    searchFor(query) {
        this.state.query = query;
        this.load();
    }

    clearSearch() {
        this.searchFor("");
    }

    setUnread(count) {
        this.state.unread = count;
        // The counter in the systray follows
        this.env.bus.trigger(UNREAD_EVENT, {unread: count});
    }

    formatDate(value) {
        return value ? formatDateTime(deserializeDateTime(value)) : "";
    }

    formatSize(bytes) {
        return formatSize(bytes);
    }

    // One message

    async open(id) {
        this.state.selected = id;
        Object.assign(this.state, {links: null, htmlCheck: null, openWarning: null});
        const message = await this.orm.call(MODEL, "inbox_get", [[id]], {
            show_images: this.state.showImages,
        });
        if (this.state.selected !== id) {
            return;
        }
        if (message.removed) {
            this.state.selected = null;
            this.notification.add(message.reason, {type: "warning"});
            await this.reload();
            return;
        }
        this.state.message = message;
        this.state.tagInput = message.tags.join(", ");
        if (this.state.tab === "html" && !message.has_html && message.text) {
            this.state.tab = "text";
        }
        const row = this.state.messages.find((item) => item.id === id);
        if (row && !row.is_read) {
            row.is_read = true;
            this.setUnread(Math.max(0, this.state.unread - 1));
        }
    }

    async toggleImages() {
        this.state.showImages = !this.state.showImages;
        if (this.state.message) {
            const message = await this.orm.call(
                MODEL,
                "inbox_get",
                [[this.state.message.id]],
                {
                    show_images: this.state.showImages,
                }
            );
            this.state.message.html = message.html;
        }
    }

    setWidth(width) {
        this.state.width = width;
    }

    setTab(tab) {
        this.state.tab = tab;
        if (tab === "links" && !this.state.links) {
            this.checkLinks();
        }
        if (tab === "check" && !this.state.htmlCheck) {
            this.checkHtml();
        }
    }

    async checkLinks() {
        const id = this.state.message.id;
        this.state.links = {checking: true, links: []};
        const result = await this.orm.call(MODEL, "inbox_check_links", [[id]]);
        if (this.state.message?.id === id) {
            this.state.links = result;
        }
    }

    async checkHtml() {
        const id = this.state.message.id;
        this.state.htmlCheck = {checking: true};
        const result = await this.orm.call(MODEL, "inbox_check_html", [[id]]);
        if (this.state.message?.id === id) {
            this.state.htmlCheck = result;
        }
    }

    toggleWarning(slug) {
        this.state.openWarning = this.state.openWarning === slug ? null : slug;
    }

    percent(value) {
        return `${Math.round(value * 10) / 10}%`;
    }

    async markUnread() {
        const id = this.state.message.id;
        await this.orm.call(MODEL, "inbox_set_read", [[id]], {read: false});
        const row = this.state.messages.find((item) => item.id === id);
        if (row) {
            row.is_read = false;
        }
        this.setUnread(this.state.unread + 1);
        this.state.message = null;
        this.state.selected = null;
    }

    async deleteMessage() {
        const id = this.state.message.id;
        await this.orm.call(MODEL, "inbox_delete", [[id]]);
        const index = this.state.messages.findIndex((item) => item.id === id);
        this.state.message = null;
        this.state.selected = null;
        await this.reload();
        const next =
            this.state.messages[Math.min(index, this.state.messages.length - 1)];
        if (next) {
            await this.open(next.id);
        }
    }

    async deleteAll() {
        // eslint-disable-next-line no-alert
        if (!window.confirm(_t("Delete all email from the test inbox?"))) {
            return;
        }
        await this.orm.call(MODEL, "inbox_delete_all", []);
        this.state.message = null;
        this.state.selected = null;
        await this.load();
    }

    async markAllRead() {
        await this.orm.call(MODEL, "inbox_mark_all_read", []);
        await this.load();
    }

    async saveTags() {
        const message = this.state.message;
        const names = this.state.tagInput
            .split(",")
            .map((name) => name.trim())
            .filter(Boolean);
        message.tags = await this.orm.call(MODEL, "inbox_set_tags", [[message.id]], {
            names,
        });
        this.state.tagInput = message.tags.join(", ");
        const row = this.state.messages.find((item) => item.id === message.id);
        if (row) {
            row.tags = message.tags;
        }
    }

    onTagKeydown(ev) {
        if (ev.key === "Enter") {
            this.saveTags();
        }
    }

    openRecord() {
        const record = this.state.message.record;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: record.model,
            res_id: record.id,
            views: [[false, "form"]],
        });
    }

    openPartner() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: this.state.message.partner.id,
            views: [[false, "form"]],
        });
    }

    get emlUrl() {
        return `/ahasend_inbox/${this.state.message.id}/eml`;
    }

    screenshotUrl(width) {
        return `/ahasend_inbox/${this.state.message.id}/screenshot?width=${width}`;
    }

    attachmentUrl(attachment) {
        return `/web/content/${attachment.id}?download=true`;
    }
}

registry.category("actions").add("ahasend_inbox", AhaSendInbox);
