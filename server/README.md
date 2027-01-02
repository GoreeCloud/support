# Support Server

The core of the server, in [Codi](https://github.com/GoreeCloud/codi) with PostgreSQL. It takes reports with pictures, gives receipts, keeps tickets with their conversation, and decides who may see what.

> **In development. Do not use it yet.** It runs nowhere and has no screens. It was tested with the real GoreeCloud Identity in throwaway realms, which is now part of [Identity's own check](https://github.com/GoreeCloud/identity/blob/main/tools/support_fixture.py). The test in this folder uses a stand-in.

| File | Job |
| --- | --- |
| [`report.codi`](report.codi) | Reads a report in the [shared format](https://github.com/GoreeCloud/gc-ui/blob/main/docs/UNIVERSAL_SUPPORT.md#report-format-version-3), to the last byte |
| [`picture.codi`](picture.codi) | Looks into every file, and refuses what is more than a picture or plain text |
| [`signin.codi`](signin.codi) | Asks Identity who somebody is, by its [rules for services](https://github.com/GoreeCloud/identity/blob/main/docs/SERVICE-ACCESS-TOKENS.md) |
| [`store.codi`](store.codi), [`tables-1.sql`](tables-1.sql), [`tables-2.sql`](tables-2.sql), [`tables-3.sql`](tables-3.sql), [`tables-4.sql`](tables-4.sql) | Everything that is kept, and the one rule about who sees it |
| [`carry.codi`](carry.codi), [`export.txt`](export.txt) | Takes everything out into a folder, and brings it back |
| [`web.codi`](web.codi) | The addresses, and the permission that each one needs |
| [`main.codi`](main.codi) | Settings and start |
| [`test.py`](test.py) | More than 220 checks of what has to work and what has to be refused |
| [`powercut.py`](powercut.py) | Cuts the power of a played disk again and again, and looks whether every receipt was true |
| [`storm.py`](storm.py) | Random, damaged and senseless requests from everybody at once, for minutes or hours. Marked words must never reach the wrong person, and every receipt has to stay true |
| [`speed.py`](speed.py) | Thousands of made-up reports: is each one there, how long does it take, and how much memory |
| [`examples.json`](examples.json) | The [examples](https://github.com/GoreeCloud/gc-ui/blob/ed63fb2e6a0c7cccdc473877f8c500332eb347eb/lab/support/examples.json) of the shared format, unchanged, from GoreeCloud UI (MIT) |

## Addresses

All start with `/v1`, speak JSON and need `Authorization: Bearer` with an access token for `support-api`. Only `/health` and the form without sign-in do not.

| For a person | |
| --- | --- |
| `PUT /files/SHA256` | Sends a file, before the report that names it |
| `PUT /reports/REQUEST` | Sends a report. The answer is the receipt, or the list of files that are missing |
| `GET /reports/REQUEST` | The receipt again, or `unknown` |
| `GET /tickets`, `GET /tickets/N` | Own tickets, and one of them with its messages |
| `GET /tickets/N/files/PLACE`, `DELETE /tickets/N/files` | One file, or delete all of them |
| `PUT /tickets/N/messages/REQUEST` | Writes something: `{"text": "…"}` |
| `PUT /tickets/N/state` | Takes it back, or says whether a fix works: `{"turn": 4, "state": "closed", "reason": "fixed"}` |
| `GET /me` | Whether this person may report right now: `{"may_report": true}` |

| For the desk, below `/desk` | |
| --- | --- |
| `GET /me`, `GET /tickets?state=`, `GET /tickets/N`, `GET /tickets/N/files/PLACE` | Own role, the queue, one ticket with its private notes, a file |
| `PUT /tickets/N/messages/REQUEST`, `PUT /tickets/N/notes/REQUEST`, `PUT /tickets/N/state` | Answers, notes and states |
| `DELETE /tickets/N/code` | Ends the private code of a message from the form without sign-in |
| `GET /people`, `PUT /people/ID`, `GET /changes` | For the administrator: who helps with which products, and the record of changes |
| `GET /choices`, `PUT /choices` | For the administrator: the choices below, all of them at once |
| `PUT /people/ID/reports` | For the administrator: `{"may": true}` chooses somebody who may report |
| `PUT /tickets/N/deletion` | For the administrator: `{"turn": 4, "delete": true}` has the words of a closed ticket deleted at the next `support keep`. Until then, `false` takes it back, and so does whoever opens the ticket again |

| Without sign-in, below `/outside`. Off until an administrator turns it on | |
| --- | --- |
| `PUT /messages/REQUEST` | Sends `{"name": "…", "text": "…"}`, the name only if somebody likes. The answer is a private code |
| `GET /answer` | The conversation, with the code in the header `X-Support-Code` |
| `PUT /answer/messages/REQUEST`, `PUT /answer/done` | Writes something more, or says that it works |

**Such a message never proves who wrote it.** The desk gets `outside: true` and the written name apart from real senders, and has to show that. Nobody's sign-in may be changed because of it alone. The form never looks at an account, takes no files, and has limits for each address and for everybody together. A code ends 30 days after the ticket is closed.

Lists come in parts of 100. `?after=` with the last number gives the next part. `turn` counts the changes of a ticket: if somebody else was faster, nothing is overwritten.

## Choices

An administrator who has just signed in can change them at any time. They count at once, and each change stands in the record.

| Name | Possible | At first |
| --- | --- | --- |
| `who` may report | `everyone` with an account, or only `chosen` people | `everyone` |
| `outside`, the form without sign-in | `true`, `false` | `false` |
| `evidence_days`, for pictures and logs of a closed ticket | 7, 30 or 90 | 30 |
| `words_days`, for its conversation | 183, 365, or `null`: until an administrator deletes it | 365 |

Somebody who may not report can still read and answer their old tickets. Helpers, administrators and programs are not affected. When the form is turned off, its private codes rest until it is on again.

## A new server

Without an administrator, `support serve` prints a setup code. Until somebody has used it, only its own computer can reach the server, whatever the settings say, and it answers one thing:

`PUT /v1/setup` with `{"code": "…"}`, from somebody who is signed in at Identity and whose app has `support.desk.write`. That person becomes the administrator, and the ordinary server starts by itself. The code works once and for an hour, and a new start makes a new one. If the server's own computer can't be used for this, `support administrator` does the same by hand.

## Permissions

The founder approved these names on December 27, 2026. They are part of Identity's [rules for services](https://github.com/GoreeCloud/identity/blob/main/docs/SERVICE-ACCESS-TOKENS.md). A permission alone opens nothing: Support still looks at whose ticket it is, and at the role.

| Name | Allows |
| --- | --- |
| `support.tickets.read`, `support.tickets.write` | A person's own tickets, in every app with a Support section |
| `support.reports.create` | A service without a person reports problems of its own product |
| `support.desk.read`, `support.desk.write` | Support Desk, for helpers and administrators |

Every request is checked with Identity while it waits. A blocked account or a sign-out counts at the next request. If Identity is away, nobody gets in.

## Settings

One JSON file. Every key and password stands in a file of its own that only the server's account may read.

```json
{
  "id": "support", "address": "127.0.0.1", "port": 8080, "names": ["support.example.org"], "proxy": true,
  "files_key_file": "/etc/support/files.key",
  "identity": {
    "issuer": "https://identity.example.org/realms/family", "key_file": "/etc/support/identity.key",
    "people": ["support-web", "drive-android"], "programs": {"backup-worker": "backup"}
  },
  "database": {
    "host": "127.0.0.1", "port": 5432, "name": "support",
    "owner": {"name": "support_owner", "password_file": "/etc/support/owner.password"},
    "server": {"name": "support_server", "password_file": "/etc/support/server.password"},
    "keeper": {"name": "support_keeper", "password_file": "/etc/support/keeper.password"}
  },
  "keep_days": {"addresses": 30}
}
```

- `support prepare SETTINGS` makes the tables with the owner's account. `support administrator SETTINGS SUBJECT` makes the first administrator, by the name that Identity gives. `support serve SETTINGS` starts the server, with an account that cannot change the record of changes. It refuses to start with a stronger one.
- `support export SETTINGS FOLDER`, `support import SETTINGS FOLDER`, `support deletions SETTINGS` and `support delete-again SETTINGS FILE` belong to [backup, restore and export](../docs/BACKUP.md).
- `support keep SETTINGS` deletes what has been kept long enough. Start it once a day. It counts from the day a ticket was closed, and for as long as was [chosen](#choices): pictures and logs go first, and later every word of the conversation. What an administrator wanted deleted goes too. The number, the state and the checksum stay, so a receipt is still true. Network addresses leave the record of changes, and the record itself stays. It has a database account of its own, which can do this and nothing else.
- `proxy` is only for a server that nobody can reach except the program in front of it. That program has to write one plain address at the end of `X-Forwarded-For`, without a port. Anything else there counts as the address of the program itself.
- **Set these in its environment:** `MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=1048576 MALLOC_MMAP_THRESHOLD_=262144`. Without them it needed 260 MB after many large pictures. With them it was 48 MB at most, and 17 MB afterwards.

## Try it

```
codi build server/main.codi -o support
python3 server/test.py path/to/codi
sudo python3 server/powercut.py path/to/codi
python3 server/storm.py ./support 10
python3 server/speed.py ./support
```

The test needs Linux, Python 3, OpenSSL, a C compiler and PostgreSQL's server programs. It starts everything by itself in a temporary folder and removes it.

## How fast, and how much memory

Measured on December 27, 2026 in containers without a network on a busy server with 8 cores: 2 cores each for PostgreSQL 18 and for the server together with the program that sent the reports. Three times 10,000 made-up reports from 201 people, 8 at a time, every tenth with a picture of 150 KB. Every report came back unchanged each time.

| | In the middle | 95 of 100 | At most |
| --- | --- | --- | --- |
| Send a report | 13 to 18 ms | 28 to 39 ms | 685 ms |
| Open a ticket | 12 to 14 ms | 22 to 29 ms | 211 ms |
| The queue of the desk, 100 tickets | 4 to 6 ms | 9 to 12 ms | 71 ms |

The server needed 20 MB of memory at most, and PostgreSQL about 190 MB. Identity was a stand-in on the same computer, so a real one adds the way to it.

## Not there yet

- A test with real people and a real Identity on a server.
- Search, and joining tickets.
- A power cut on a real computer, and a long storm after the repairs of January 2, 2027.
- Pages of other apps can't call it from a browser yet.

| Document control | Value |
| --- | --- |
| Status | In development |
| Internal document revision | rev.7 |
| External document version | 1.0.0 |
| Last edited | 2027-01-02T08:00:22+00:00 |
