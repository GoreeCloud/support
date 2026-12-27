# Architecture

Planned. The core of the [server](../server/README.md) is in development, after a [proof](../proof/README.md) of its language. The rest is not built.

## Parts

| Part | What it does | Technology |
| --- | --- | --- |
| Support Kit | The report, outbox and Support section inside each app | Kotlin and Compose for Android, TypeScript for the web, Qt Quick for Linux, a command line for services without a screen |
| Support Server | Receives reports, keeps tickets, enforces access and retention, offers the API | Codi and PostgreSQL |
| Support for people | Replies, help and own tickets, in the browser and inside each app | SvelteKit on GoreeCloud UI |
| Support Desk | The queue for the administrator and helpers | Kotlin and Jetpack Compose, then SvelteKit, then Qt Quick with Qt 6.12.0 |

One repository holds all four, since they are one product. Family members do not have to install another app.

```
GoreeCloud app + Support Kit
      | HTTPS, Identity token, device outbox
      v
Support Server ---- PostgreSQL
      |        ---- encrypted attachment store
      |
      +-- Identity (who)          +-- Mesh (service state, tools)
      +-- Relay (events)          +-- Notify (delivery)
      +-- Wardveil (security)     +-- GitHub (only what is published by hand)
```

## Building on GoreeCloud UI
GoreeCloud UI already defines the [report contract](https://github.com/GoreeCloud/gc-ui/blob/main/docs/UNIVERSAL_SUPPORT.md). It owns the look, the local draft and the exact preview. Support supplies what that contract leaves to the product: authorization, transport and a receipt that can be verified.

| The contract says | What Support does |
| --- | --- |
| Diagnostics and attachments start unselected | The same, with redaction before the preview |
| Only the reviewed report is handed over, once | The server stores exactly those bytes under the report's request number |
| Success needs a verified receipt | The receipt names the request, the destination and the ticket number |
| No silent retry after an unclear result | The kit asks for the request number first, and sends the same bytes again only after a clear no. Sending it twice gives the same ticket |
| A private report never becomes public as a fallback | Publishing is a separate action in Support Desk |
| No storage by the interface itself | The outbox belongs to the kit, is encrypted, and is used only after the person confirms |

**The report format is agreed.** [Version 3](https://github.com/GoreeCloud/gc-ui/blob/main/docs/UNIVERSAL_SUPPORT.md#report-format-version-3) has been in GoreeCloud UI since December 26, 2026, for the web, Android and Qt. It has help requests, private security reports and room for pictures and a log. Later changes go there too, never into a second form.

What the server has to do with it:

- Read the report strictly, encode it again, and refuse it if a single byte differs. The [examples](https://github.com/GoreeCloud/gc-ui/blob/main/lab/support/examples.json) of the format are its first test.
- Answer with exactly the receipt of the format. `reference` is the ticket number and `sha256` belongs to the report as it came.
- Give the receipt only when the report and every file named in it are stored.
- Answer a question about a request number that this person never used by naming the number and the destination, with the status `unknown`.

## Language
Codi is the default beneath the interface. Its records list web services, PostgreSQL and encrypted connections, and it is not a production language yet. Stage 1 therefore began with a [proof](../proof/README.md). It passed on December 26, 2026, so the server will be written in Codi. A missing part is built into Codi. Another language covers a gap only until then, and the gap is recorded.

No engine is imported. If one is proposed, its answer to "can it be rewritten in Codi?" is written here.

## Data

| Record | Main contents |
| --- | --- |
| Ticket | Number, type, app, version, state, reason for closing, reporter, helper |
| Message | Author, text, visible to the person or a private note |
| Evidence | Kind, redacted file, checksum, time of consent, date of deletion |
| Fix link | Ticket, commit or release, first fixed version for each platform |
| Known issue | Title, affected versions, workaround, followers |
| Article | Text, app, versions, who may read it |
| Change record | Who did what and when. It cannot be edited |

Everything exports as Markdown and JSON with attachments, and [imports again](BACKUP.md#take-everything-out).

## Rules that hold everywhere
- Every change goes through the same checks, whether it comes from an app, the desk, the command line, the API, MCP or AI.
- The server decides access. Hiding a button is not enough.
- A change that cannot be recorded is not made.
- The server uses less than 256 MB of memory when idle, database included.

| Document control | Value |
| --- | --- |
| Status | Planning |
| Internal document revision | rev.5 |
| External document version | 1.0.0 |
| Last edited | 2026-12-27T14:27:02+00:00 |
