To configure this module, you need to:

1.  Set up the AhaSend account in *Settings \> General Settings \>
    Emails*, as the *AhaSend* module (`mail_ahasend`)
    describes. To create the credential from Odoo, the API key needs
    the scope `smtp-credentials:write:all`, or
    `smtp-credentials:write:{domain}` for the sending domain.
2.  In the production database, in the *AhaSend for test databases* box, click *Turn on for test copies*. Odoo creates an SMTP credential in
    sandbox mode in AhaSend, limited to the sending domain when one is
    set, and stores its username and password. This changes nothing
    for the email of the production database: it keeps going out
    through its own mail servers.

To use a credential that you created in the AhaSend dashboard instead,
turn on *Sandbox* for it, turn on developer mode in Odoo and fill in
its username and password under *Test-only login, set up by hand* in the same
box.

From then on, neutralizing a copy of the database, for example with
`odoo-bin neutralize`, sets up the *AhaSend sandbox* mail server in
the copy.

For a copy that was neutralized before the credential was set, turn on
developer mode in the copy, fill in the credential under *Test-only login, set up by hand* and click *Use the AhaSend test inbox*.

To send all email of a database that is no neutralized copy to the
sandbox too, for example to test before a go-live, set *Send to the test inbox* to *Always* in the same box. Odoo then sends every email through the
*AhaSend sandbox* mail server, whatever mail server it would have
used, and nothing is delivered. Set it back to *Automatic* to send
email normally again. The system parameter `ahasend.sandbox_mode`
holds the mode.

*Remove the test-only login* removes the username and password from Odoo,
so that copies made from then on send no email at all, as with Odoo's
own neutralization, and sets *Send to the test inbox* back to *Automatic*. The
credential stays in the AhaSend account, where you can delete it.
