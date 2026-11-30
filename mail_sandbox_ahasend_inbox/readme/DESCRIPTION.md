A test copy of a production database sends its email to the
[AhaSend](https://ahasend.com) sandbox with the *AhaSend sandbox for
test copies* module (`mail_sandbox_ahasend`). This module shows that
email in Odoo itself, in a *Test inbox* app, so testers read what Odoo
sent without leaving Odoo or using another tool such as Mailpit.

The test inbox loads the email of the database from AhaSend, by the tag
that the sandbox module gives it. It shows:

- a list of the email, newest first, with search and tags;
- each email as its recipient would see it, in a desktop, tablet or
  phone width, with remote images blocked until you show them;
- the text part, the headers, the source and the attachments, and a
  download of the email as an `.eml` file;
- a link check, which opens every link and image of the email and shows
  the ones that fail, without opening links that act, such as an
  unsubscribe link;
- an HTML check, which shows how well mail programs support the HTML
  and CSS of the email, from the data of
  [caniemail.com](https://www.caniemail.com);
- a screenshot of the email as an image;
- the contact the email went to and the Odoo document it was sent from.

A counter in the top bar shows the unread test email, and a
notification shows when new email arrives.

The test inbox shows only in a database whose email goes to the AhaSend
sandbox: a neutralized copy, or a database whose *Send to the test
inbox* setting is *Always*.
