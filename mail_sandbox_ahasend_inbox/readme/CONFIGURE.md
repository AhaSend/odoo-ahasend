In the production database:

1.  Set up the *AhaSend for test databases* box, as the
    `mail_sandbox_ahasend` module describes.
2.  In the *Test inbox in Odoo* box below it, click *Turn on the test
    inbox*. Odoo creates an AhaSend API key that may only read messages,
    limited to the sending domain when one is set, and stores it. The API key of the AhaSend
    settings needs the scopes `api-keys:write`, to create the key and
    update its IP allow list, and `api-keys:delete`, to delete it again
    when you turn the test inbox off. To give the new key its scope, it
    also needs `messages:read:all`, or `messages:read:{domain}` for each
    domain that Odoo sends from.

To limit where the key works, fill in the IP addresses or ranges of the
servers that run test copies under *IP Allow List*, before or after
creating the key. Odoo gives the key that IP allow list, so a key that
leaks cannot be used from anywhere else. Changing the list later updates
the key; an empty list lets it work from any address. The key can read
every message of the sending domain, production email included. The
test inbox only shows sandbox email, but anyone with administrator
access to a test copy can take the key and read the other email with it. Keep this list as short as you can, and give Odoo a sending
domain of its own, so that the key reaches only email that Odoo sent.

Copies made from then on take that read-only key with them: Odoo's
neutralization removes the AhaSend API key of the settings, but not
this one.

To use a key that you created in the AhaSend dashboard instead, give it
the scope `messages:read:all` or `messages:read:{domain}`, turn on
developer mode and fill it in under *Test inbox key*. This also works
in a copy that was made before the key was set.

*Keep test email for* sets how many days the test inbox keeps email:
older email is deleted. 0 keeps all email. AhaSend itself keeps the
content of an email for a limited time, depending on the plan, so the
test inbox loads the content when the email arrives.

*Turn off the test inbox* forgets the key and, when Odoo created it,
deletes it in AhaSend, so that copies stop loading email.

Users of the group *AhaSend test inbox* see the test inbox.
Administrators are in it.
