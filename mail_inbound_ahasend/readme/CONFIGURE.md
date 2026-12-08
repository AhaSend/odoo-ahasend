To configure this module, you need to:

1.  Set up the AhaSend account in *Settings \> General Settings \>
    Emails*, as the *AhaSend* module (`mail_ahasend`)
    describes. The API key needs the scopes `routes:write:all` and
    `routes:delete:all`.
2.  Add the domain of Odoo's aliases to the AhaSend account, and point
    its MX records to AhaSend, as the domain details in the AhaSend
    dashboard show. Odoo can only connect inbound email for a domain
    that is in the AhaSend account.
3.  In AhaSend, set the message data retention of the account to 1 day
    or more: AhaSend discards inbound email at 0 days.
4.  In the *AhaSend inbound email* box, check the *Inbound domain*. It is
    filled in with the alias domain of the company.
5.  Click *Connect inbound email*. Odoo creates a route in AhaSend that
    posts all email for that domain to Odoo, with attachments and
    headers, once per email.

Odoo then gets all email that AhaSend receives for the inbound domain,
also email for addresses that Odoo does not know. Use a domain or
subdomain that only Odoo receives email on, not the domain of your
mailboxes: pointing the MX records of that domain to AhaSend would take
the email away from those mailboxes.

To create the route in the AhaSend dashboard instead, turn on developer
mode and use *Manual route setup* in the *AhaSend inbound email* box: copy the *Route
endpoint URL* (`https://<your-odoo>/mail/inbound/ahasend/<database>`)
into the route's endpoint URL, turn on attachments, headers and
deduplication by Message ID, and copy the route's secret into *Route
secret*.
