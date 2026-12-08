# AhaSend for Odoo

[![Pre-commit Status](https://github.com/AhaSend/odoo-ahasend/actions/workflows/pre-commit.yml/badge.svg?branch=19.0)](https://github.com/AhaSend/odoo-ahasend/actions/workflows/pre-commit.yml?query=branch%3A19.0)
[![Build Status](https://github.com/AhaSend/odoo-ahasend/actions/workflows/test.yml/badge.svg?branch=19.0)](https://github.com/AhaSend/odoo-ahasend/actions/workflows/test.yml?query=branch%3A19.0)

Odoo modules that connect Odoo to [AhaSend](https://ahasend.com), the European
email service: sending in one click, delivery tracking, inbound email, Email
Marketing from a marketing domain of its own, and test copies in the AhaSend
sandbox.

> **In testing.** The first users are testing these modules now. Expect
> changes before the first release. Tell us what you find at
> [support@ahasend.com](mailto:support@ahasend.com).

This branch is for Odoo 19.0. The setup guide is at
<https://ahasend.com/docs/guides/odoo>.

<!-- prettier-ignore-start -->

[//]: # (addons)

Available addons
----------------
addon | version | maintainers | summary
--- | --- | --- | ---
[mail_ahasend](mail_ahasend/) | 19.0.1.0.0 | <a href='https://github.com/MarkNLD'><img src='https://github.com/MarkNLD.png' width='32' height='32' style='border-radius:50%;' alt='MarkNLD'/></a> | Connect Odoo to AhaSend, the European email service
[mail_inbound_ahasend](mail_inbound_ahasend/) | 19.0.1.0.0 | <a href='https://github.com/MarkNLD'><img src='https://github.com/MarkNLD.png' width='32' height='32' style='border-radius:50%;' alt='MarkNLD'/></a> | Receive email for Odoo's aliases from AhaSend inbound routes
[mail_sandbox_ahasend](mail_sandbox_ahasend/) | 19.0.1.0.1 | <a href='https://github.com/MarkNLD'><img src='https://github.com/MarkNLD.png' width='32' height='32' style='border-radius:50%;' alt='MarkNLD'/></a> | Send the email of neutralized copies to the AhaSend sandbox
[mail_sandbox_ahasend_inbox](mail_sandbox_ahasend_inbox/) | 19.0.1.0.0 | <a href='https://github.com/MarkNLD'><img src='https://github.com/MarkNLD.png' width='32' height='32' style='border-radius:50%;' alt='MarkNLD'/></a> | Read the email of test copies in Odoo, loaded from AhaSend
[mail_tracking_ahasend](mail_tracking_ahasend/) | 19.0.1.1.0 | <a href='https://github.com/MarkNLD'><img src='https://github.com/MarkNLD.png' width='32' height='32' style='border-radius:50%;' alt='MarkNLD'/></a> | Mail tracking and AhaSend webhooks integration
[mass_mailing_ahasend](mass_mailing_ahasend/) | 19.0.1.0.0 | <a href='https://github.com/MarkNLD'><img src='https://github.com/MarkNLD.png' width='32' height='32' style='border-radius:50%;' alt='MarkNLD'/></a> | Send mailings from a marketing domain of their own in AhaSend

[//]: # (end addons)

<!-- prettier-ignore-end -->

Install the features you want. Each one installs `mail_ahasend`, which holds
the account settings.

Delivery tracking (`mail_tracking_ahasend`) also needs two OCA modules:
`mail_tracking` from [OCA/mail](https://github.com/OCA/mail) and `queue_job`
from [OCA/queue](https://github.com/OCA/queue). `queue_job` holds AhaSend
events that arrive before Odoo has saved the email, and applies them once the
email is there. Its jobs only run with the job runner: add `queue_job` to
`server_wide_modules` in the Odoo configuration and run Odoo with at least one
worker. On Odoo.sh, use `queue_job_cron_jobrunner` where it exists for your
Odoo version. The configuration section of `mail_tracking_ahasend` has the
details.

When you update from an earlier version of `mail_tracking_ahasend`, put
`queue_job` in the addons path first; the update fails without it.

To see AhaSend events in the statistics of a mailing, add
`mail_tracking_mass_mailing` from OCA/mail as well.

## License

This repository and all its modules are licensed under [AGPL-3.0](LICENSE).

## Support

Questions and feedback: [support@ahasend.com](mailto:support@ahasend.com).
