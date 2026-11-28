To configure this module, you need to:

1.  In AhaSend, add a domain for your mailings, verify its DNS
    records and set its sending type to Marketing. Odoo does not
    change the sending type for you. Use a domain that sends nothing
    else, such as the
    subdomain `news.example.com`: all email from a Marketing domain
    goes out as marketing email, with an unsubscribe header.
2.  Set up the AhaSend account in *Settings \> General Settings \>
    Emails*, as the *AhaSend* module (`mail_ahasend`) describes. The
    API key needs these scopes: `domains:read`,
    `smtp-credentials:write:all` and `smtp-credentials:delete:all`.
    The two SMTP credential scopes also work for the marketing domain
    alone, such as `smtp-credentials:write:{domain}`.
3.  In *Settings \> Email Marketing*, in the *Email Marketing through AhaSend* box,
    fill in the *Marketing domain* and click *Connect Email Marketing*.

Odoo then checks that the domain is verified, set to Marketing and not
paused, creates an SMTP credential for it in AhaSend,
and adds the mail server *AhaSend marketing*, which sends from that
domain only. Odoo's own setting *Dedicated Server* is turned on with
this mail server. Odoo refuses a domain that your other Odoo email
uses: the domain of a company's email address, an alias domain, or the
*Sending domain* of the AhaSend settings.

*Send from* is the sender that new mailings get. Odoo fills in the name
of your company, with the local part of the company's email address on
the marketing domain. Change it to any address on that domain.

*Check the domain in AhaSend* shows whether the domain is still
verified, set to Marketing and not paused.

*Disconnect Email Marketing* deletes the SMTP credential in AhaSend and
the mail server in Odoo. Mailings that are not sent yet then go out
through your other mail servers. The domain keeps the sending type
Marketing in AhaSend.

**Unsubscribe links**

Odoo adds its own unsubscribe link and one-click unsubscribe header to
each mailing. AhaSend keeps that header when its link is an `https://`
address, so run Odoo on https. Odoo then handles the unsubscribe
itself, with the mailing list or its blacklist.

On an Odoo without https, AhaSend replaces the header with its own
link. A recipient who uses it is suppressed in AhaSend for the
marketing domain. *Mail tracking for AhaSend* puts that address on
Odoo's blacklist as well.

**Statistics**

AhaSend handles the bounces of your email. To see them in the
statistics of a mailing, install *Mail tracking for AhaSend*
(`mail_tracking_ahasend`) and connect tracking. The OCA module
`mail_tracking_mass_mailing` links the events to the mailing. It comes
from the same repository as `mail_tracking`, and installs itself when
it is in the addons path.

With a *Sending domain* set in the AhaSend settings, the tracking
webhook is limited to that domain. Connecting Email Marketing adds the
marketing domain to the webhook.

The full setup guide is at <https://ahasend.com/docs/guides/odoo>.
