# AhaSend for Odoo

[![Pre-commit Status](https://github.com/AhaSend/odoo-ahasend/actions/workflows/pre-commit.yml/badge.svg?branch=18.0)](https://github.com/AhaSend/odoo-ahasend/actions/workflows/pre-commit.yml?query=branch%3A18.0)
[![Build Status](https://github.com/AhaSend/odoo-ahasend/actions/workflows/test.yml/badge.svg?branch=18.0)](https://github.com/AhaSend/odoo-ahasend/actions/workflows/test.yml?query=branch%3A18.0)

Odoo modules that connect Odoo to [AhaSend](https://ahasend.com), the European
email service: sending in one click, delivery tracking, inbound email, Email
Marketing from a marketing domain of its own, and test copies in the AhaSend
sandbox.

> **In testing.** The first users are testing these modules now. Expect
> changes before the first release. Tell us what you find at
> [support@ahasend.com](mailto:support@ahasend.com).

This branch is for Odoo 18.0. The setup guide is at
<https://ahasend.com/docs/guides/odoo>.

<!-- prettier-ignore-start -->

[//]: # (addons)

Available addons
----------------
addon | version | summary
--- | --- | ---
[mail_ahasend](mail_ahasend/) | 18.0.1.0.0 | Connect Odoo to AhaSend, the European email service
[mail_tracking_ahasend](mail_tracking_ahasend/) | 18.0.1.0.0 | Mail tracking and AhaSend webhooks integration
[mail_inbound_ahasend](mail_inbound_ahasend/) | 18.0.1.0.0 | Receive email for Odoo's aliases from AhaSend inbound routes
[mass_mailing_ahasend](mass_mailing_ahasend/) | 18.0.1.0.0 | Send mailings from a marketing domain of their own in AhaSend
[mail_sandbox_ahasend](mail_sandbox_ahasend/) | 18.0.1.0.0 | Send the email of neutralized copies to the AhaSend sandbox

[//]: # (end addons)

<!-- prettier-ignore-end -->

Install the features you want. Each one installs `mail_ahasend`, which holds
the account settings. Delivery tracking also needs `mail_tracking` from
[OCA/mail](https://github.com/OCA/mail). To see AhaSend events in the statistics of a mailing, add mail_tracking_mass_mailing from the same repository.

## License

This repository and all its modules are licensed under [AGPL-3.0](LICENSE).

## Support

Questions and feedback: [support@ahasend.com](mailto:support@ahasend.com).
