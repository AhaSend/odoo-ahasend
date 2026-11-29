Use a neutralized copy as usual. The email it sends shows up in the
AhaSend dashboard as a sandbox message, with its content and headers,
and tagged `odoo-<database name>`. Nothing reaches the recipients.

Odoo turns off the scheduled actions of a neutralized copy, also the
one that sends the email queue. Email that Odoo sends at once, such as
a message you post on a record, reaches the sandbox right away. Email
that waits in the queue is sent when you run *Mail: Email Queue
Manager* by hand, or send the email from *Settings \> Technical \>
Emails*.

In the copy, the *AhaSend for test databases* box of the email settings has a link to the
messages in the AhaSend dashboard.
