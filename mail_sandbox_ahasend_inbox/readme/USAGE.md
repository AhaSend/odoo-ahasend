Open the *Test inbox* app in a test copy. It loads new email from
AhaSend when you open it, when you click *Refresh*, and every 20
seconds while Odoo is open in a browser. A test copy runs no scheduled
actions, so it loads email only while someone has Odoo open.

The search box takes words, which search the subject, the addresses and
the text, and these filters: `from:`, `to:`, `subject:`, `tag:`,
`status:`, `is:read`, `is:unread`, `has:attachment`, and `before:` and
`after:` with a date such as `2026-11-30`. Quote a phrase with `"`, and
put `-` before a filter or word to leave it out.

Tags: email sent from an Odoo document gets the kind of document as a
tag, and email of an email marketing mailing gets the mailing. Add your
own tags to an email in its *Tags* field.

The *Test inbox* button of a contact opens the email sent to that
contact.

Spam testing is not part of the test inbox: AhaSend does not give a
spam score for email.
