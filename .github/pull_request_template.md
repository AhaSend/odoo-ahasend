<!-- What changes, and why. -->

## Release checklist

Every change that users can notice ships with its documentation. Tick each item, or
write why it does not apply.

- [ ] **Module readmes**: the `readme/` files of each changed module match the code
      (DESCRIPTION, CONFIGURE, USAGE, ROADMAP). pre-commit rebuilds `README.rst` and
      `static/description/index.html` from them.
- [ ] **Version**: `version` in `__manifest__.py` is raised for each changed module.
- [ ] **Repository README**: the addons table is current (`oca-gen-addons-table`), and
      the notes on what the modules need, such as `mail_tracking` and `queue_job`, still
      hold.
- [ ] **Setup guide**:
      [guides/odoo.mdx](https://github.com/AhaSend/docs/blob/main/guides/odoo.mdx) in
      AhaSend/docs describes the change: new or renamed buttons and settings, scopes,
      requirements, troubleshooting. Docs PR:
- [ ] **Other Odoo version**: the same change for the other branch (18.0 or 19.0). PR:
- [ ] **OCA**: for `mail_ahasend` or `mail_tracking_ahasend`, the same change for the
      OCA/mail pull request, or a note that it follows later.
