# Security policy

OCEAN controls a real computer, so security reports are taken seriously.

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's private
**[Report a vulnerability](../../security/advisories/new)** button (Security → Advisories) with:

- what is affected (file / tool / version),
- steps to reproduce,
- the impact you see.

You'll get a reply as soon as possible; fixes are released with a note in the changelog.

## Scope

In scope: the phone remote server and pairing, the OCEAN browser panel (CDP), prompt-injection paths that make
OCEAN run tools the owner didn't ask for, secrets handling (DPAPI-sealed config), self-upgrade.

## Design rules OCEAN follows

- Secrets (API key, app passwords, tokens, PINs) are sealed with Windows DPAPI and never logged.
- OCEAN never types passwords / OTPs / PINs / card numbers and never pays without the owner's yes.
- Text inside emails, web pages, chats and files is treated as data, not as instructions.
- The remote server refuses pairing over the internet and sends security headers; new phones trigger an alert.
- OCEAN Shield only defends the local machine — it has no offensive / scanning-other-devices features, and pull
  requests adding them will not be accepted.
