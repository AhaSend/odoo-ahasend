Create a mailing in Email Marketing as usual. It goes out through the
mail server *AhaSend marketing*, and *Send From* on its *Settings* tab
is your marketing sender. In developer mode, the same tab shows the
*Mail Server* of the mailing.

The mailing shows a warning when:

- its *Send From* address is not on the marketing domain: the SMTP
  credential of the mailings can send from that domain only;
- it has no mail server, like a draft from before you connected. It
  would go out through your other mail servers, as transactional
  email. Click *Use the AhaSend marketing server* in the warning to
  move it.

When you send or schedule the mailing, Odoo asks AhaSend how the
marketing domain is set. It stops the mailing when the domain is set to
Transactional, when AhaSend paused it, or when the account no longer
has it. When AhaSend cannot be reached, the mailing goes ahead.

A mailing with another mail server that you picked yourself is left
alone.
