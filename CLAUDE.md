# AhaSend for Odoo

Odoo modules that connect Odoo to AhaSend. Branches `19.0` and `18.0`, one per Odoo
version; the repository follows the OCA addons template.

## Release process

A change is not done until its documentation is. Do these in the same pull request,
without being asked:

1. Update the `readme/` files of every changed module so they match the code. pre-commit
   rebuilds `README.rst` and `static/description/index.html` from them; never edit those
   by hand.
2. Raise `version` in `__manifest__.py` of every changed module.
3. Check the repository `README.md`: the addons table (`oca-gen-addons-table`) and the
   notes on what the modules need.
4. Update the setup guide `guides/odoo.mdx` in the AhaSend/docs repository when buttons,
   settings, scopes, requirements or behaviour change. Make it a separate branch and
   pull request there, and link it from this pull request.
5. Make the same change on the other version branch, as its own branch and pull request.
6. For `mail_ahasend` and `mail_tracking_ahasend`, prepare the same change for the
   OCA/mail pull request.

Fill in the checklist of `.github/pull_request_template.md`.

## Conventions

- One branch per Odoo version, named `<version>-<type>-<topic>`, for example
  `19.0-imp-tracking-deferred-events`; commit subjects use the OCA tags `[ADD]`,
  `[IMP]`, `[FIX]`, `[DOC]`.
- Commits are authored as Mark Kraakman <mark@ahasend.com>; Mark pushes and opens the
  pull requests.
- Text for users is plain English with short sentences. No em dashes.
