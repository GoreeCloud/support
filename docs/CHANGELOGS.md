# Changelogs

## December 26, 2026 — one report format
- Agreed on [version 3 of the report format](https://github.com/GoreeCloud/gc-ui/blob/main/docs/UNIVERSAL_SUPPORT.md#report-format-version-3) with GoreeCloud UI, in its [pull request 388](https://github.com/GoreeCloud/gc-ui/pull/388). The web, Android and Qt give the same bytes for the same report.
- The server gets the same examples as its first test. The small [proof](../proof/README.md) still uses a simpler format of its own.

## December 26, 2026 — threat model
- Added the [threat model](THREAT-MODEL.md): 10 borders, 44 threats, a protection and a test for each, and what stays even if all of it works.
- Found while writing it: request numbers have to belong to one person. The proof has one list for everybody, which would tell that somebody else used a number. The real server must not copy that.
- At first only pictures and plain text are accepted as attachments. Other files wait for a check for malware.

## December 26, 2026 — Codi can carry the server
- Added a [proof](../proof/README.md): a small service in Codi with PostgreSQL that lost none of 10,000 made-up reports, although it and the database were killed on the way. The same request number always gave one ticket.
- Recorded what the real server still needs from Codi.
- GitHub repeats the proof with PostgreSQL 16 and 18 when it changes.

## December 25, 2026 — icons approved
- Three icons of one family are approved: Support, Support Desk and Report a bug.
- This repository shows the Support icon. Source code may now begin.

## December 25, 2026 — plan recorded
- Started GoreeCloud Support with its plan, documents and work list.
- The public repository was created with documents only.

No version was ever released.

| Document control | Value |
| --- | --- |
| Status | Planning |
| Internal document revision | rev.5 |
| External document version | 1.0.0 |
| Last edited | 2026-12-27T05:13:49+00:00 |
