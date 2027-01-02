# Changelogs

## January 2, 2027 — what five hours of storm found
- 24 million random requests in five hours, with 237,335 receipts, all true, and nobody read what was not for them. Four answers were wrong, for two reasons, both repaired:
  - Messages from the form without sign-in got in each other's way in the database, and two were told to try again later. Now they take turns. 960 messages, 32 at a time, had to be tried again 3,875 times before, and not once now.
  - An address that is none, written by the program in front of the server, stopped the limit for wrong codes, and the answer was "Something went wrong". Now only real addresses count. The fault itself is in Codi's library.
- **Open:** the server's memory grew to about 100 MB in those five hours. Signed-in requests are not the main reason.

## January 1, 2027 — choices, and a storm
- An administrator chooses who may report, whether the form without sign-in is on, and how long pictures and conversations are kept. The choices are in the database, count at once and stand in the record of changes. **They no longer stand in the settings file,** and the server refuses to start while they do.
- An administrator can have the words of a closed ticket deleted. It happens at the next daily run and can be taken back until then.
- An export carries the choices. One from before gets the first ones.
- [`storm.py`](../server/storm.py) sends random and damaged requests to the running server. In its first minute it found two faults, both repaired: a request that broke off in the middle was answered with "try again later" and filled the log, and so was a question for a state with a zero byte in it.
- One hour of it brought no wrong answer, and each of 31,222 receipts was true. The server used 27 MB after five minutes and 52 MB at the end, so a longer run has to show whether that stops.
- Repaired in the test: it changed a settings file while the server was reading it, and then sometimes failed for no reason.

## December 27, 2026 — take it out, bring it back
- `support export` writes everything into a folder that people and programs can read, and `support import` brings it back with the same numbers and receipts. A folder that somebody changed is refused as a whole.
- [Backup and restore](BACKUP.md) are described and tested. What people deleted after a backup can be deleted again in the restored server. A wrong key for files is noticed at the start.
- A new server listens on its own computer only, until somebody has used the one-time setup code that it prints.
- In a test, the power of a played disk was cut 100 times while people sent reports. Every receipt was true.
- Found while measuring on a real server: reports from different people could get in each other's way in the database, and one of about 30,000 was told to try again, very likely because of that. Now each person's reports take turns, and nobody waits for a stranger.

## December 27, 2026 — the form without sign-in
- People who can't sign in can write to the person who runs the server, and read the answer with a private code. It is off until somebody turns it on, tells nothing about accounts and takes no files.
- The desk is told that nobody knows who wrote such a message.

## December 27, 2026 — tested with the real Identity
- The server passed with GoreeCloud Identity's own engine in throwaway realms: people, helpers, services, sign-out, blocked accounts and unknown keys. It needed no change. The test is part of [Identity's own check](https://github.com/GoreeCloud/identity/blob/main/tools/support_fixture.py) from now on.

## December 27, 2026 — deleting in time
- The server passed a rehearsal with the engine version that GoreeCloud Identity uses: people, helpers, services, sign-out, blocked accounts and unknown keys. It needed no change. The check with Identity itself is [on its way](https://github.com/GoreeCloud/identity/pull/80).
- `support keep` deletes pictures and logs 30 days after a ticket is closed, conversations after one year and network addresses after 30 days. The times can be changed. It has a database account of its own.

## December 27, 2026 — the core of the server
- Added the [server](../server/README.md) in Codi: sign-in by the rules of GoreeCloud Identity, reports with pictures and logs, receipts, tickets with messages and private notes, helpers for chosen products, and a record of changes that the server itself cannot rewrite.
- More than 100 checks of what has to work and what has to be refused, with PostgreSQL 16 and 18. Identity is a stand-in there.
- Changed in the plan: a picture that holds a place or a note is refused, and not cleaned. The receipt names the checksum of exactly what was sent.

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
| Internal document revision | rev.12 |
| External document version | 1.0.0 |
| Last edited | 2027-01-02T08:00:22+00:00 |
