# Security and privacy

> The [server](server/README.md) shows rules 2, 5 and 6 in its tests, rule 1 with the real Identity in throwaway realms, and the times below. Nothing runs yet, and the rest is planned. What can go wrong, what stops it and how that is tested is in the [threat model](docs/THREAT-MODEL.md).

## Rules
1. **Sign-in:** GoreeCloud Identity only. There is no open sign-up. An administrator adds people and helpers, and the server enforces it.
2. **Access:** people see their own tickets. Helpers see only the apps they are assigned. Private notes never reach the person's view or API.
3. **Installations are separate.** No address is built in. A missing address switches sending off and offers a file instead. No server is ever a fallback for another.
4. **Nothing is published automatically.** A person with the right to publish sees the exact public text, with names and evidence removed, and confirms it.
5. **Security problems** go to a separate private queue that helpers cannot see.
6. **Attachments** are only pictures and plain text at first. They have limits for size and type, are refused if they hold more than the picture, are stored encrypted, and are never opened under the server's own address.
7. **Reports are untrusted text.** AI and MCP treat them as data and cannot follow instructions inside them.
8. **Limits** apply to each person, device and address.
9. **The form without sign-in** can only write, and its private code opens nothing but the reply. It never proves who wrote, gives the same answer whether or not an account exists, and its code cannot be guessed.
10. **No cryptography of our own.** Proven libraries only.

## Privacy
- Evidence is deleted 30 days after a ticket closes, and conversations after one year. An administrator can choose other times.
- A person can delete their evidence at any time and can export their own tickets.
- Analytics belongs to this app alone, is off, and starts only after someone agrees.
- Security records are kept apart from tickets.
- No ads, trackers or paid features. Nothing is sent to GoreeCloud from another installation.

## Report a problem

Use [private vulnerability reporting](https://github.com/GoreeCloud/support/security/advisories/new). Please do not open a public issue for a security problem.

| Document control | Value |
| --- | --- |
| Status | Planning |
| Internal document revision | rev.5 |
| External document version | 1.0.0 |
| Last edited | 2026-12-27T13:32:12+00:00 |
