[AhaSend](https://ahasend.com) sends transactional and marketing email
apart from each other. Each sending domain of an AhaSend account is set
to Transactional or to Marketing. Email from a Marketing domain goes out
over the marketing infrastructure of AhaSend, with a daily marketing
limit of its own, so a large mailing does not hold up your invoices and
password resets.

This module gives the mailings of Odoo's Email Marketing a marketing
domain of their own, such as `news.example.com`:

- One button creates an SMTP credential that can send from that domain
  only, and makes it the dedicated mail server of Email Marketing. The
  domain must be set to the sending type Marketing in AhaSend.
- New mailings use that mail server, with a sender on the marketing
  domain. A mailing that does not shows a warning.
- When you send or schedule a mailing, Odoo checks the domain in
  AhaSend. It stops the mailing when the domain was set back to
  Transactional, or when AhaSend paused it.

Your other Odoo email keeps going out through your other mail servers.

With *Mail tracking for AhaSend* (`mail_tracking_ahasend`) and the OCA
module *Mail tracking for mass mailing* (`mail_tracking_mass_mailing`),
the bounces and opens that AhaSend reports show in the statistics of a
mailing.
