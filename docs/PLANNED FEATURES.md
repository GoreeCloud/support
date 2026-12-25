# Planned features

Everything here is planned. Nothing is implemented.

## Signature features

### Fixed for you
A ticket does not close when a fix is merged. It closes when the fixed version is on the device of the person who reported it.

- The ticket links to a fix and to the first fixed version for each platform. The kit knows which version is installed.
- At the fixed version, the app asks once: "You reported this. Is it working now?"
- **Yes** closes the ticket. **Not yet** opens it again, with the new version attached.
- Without an answer within 14 days it closes as "not confirmed", counted apart from "confirmed".

**Accepted when** a fix on one platform does not close a ticket from another, a rolled-back version opens the ticket again, and nobody is asked twice.

### See what leaves
A person sees every item before anything is sent, and can remove any of it.

- Diagnostics and attachments start unselected.
- Text in a screenshot starts blurred. The person reveals only what matters.
- Redaction happens on the device. The original picture is never uploaded.
- Passwords, keys, tokens, email addresses and file names are removed from logs before the preview.
- What was sent stays visible to the person, who can delete the evidence.

**Accepted when** a test picture and a test log with planted secrets arrive without them, and the bytes received equal the bytes previewed.

### Retrace
The kit can remember the names of the last actions, such as "opened folder" and "tapped Share".

- Never typed text, file names or screen content.
- In memory only, for the last two minutes, and gone when the app closes.
- Off until the person allows it, and shown in the preview.
- It fills in the steps, and Support Desk can export them as the outline of an automated test.

**Accepted when** no typed character and no file name can be found in memory exports or reports.

### Already known
While a person types, the kit compares the words with the known issues for the installed version. The list is downloaded in advance, so matching works offline and the text stays on the device. One tap adds "this happens to me too" and follows the existing issue.

**Accepted when** matching sends nothing, and works in airplane mode.

### Was it us?
When a report arrives, the server asks Mesh whether the related service was down or had just been updated. The ticket shows "Drive was restarted 3 minutes earlier" without a search through logs.

**Accepted when** a missing answer is shown as unknown, never as healthy.

## The four classes

| Class | Features |
| --- | --- |
| Signature | Fixed for you, See what leaves, Retrace, Already known, Was it us? |
| Advanced | Merge and split, saved views, templates, private notes, custom fields, bulk actions, keyboard control, command line, import and export |
| Intelligent, without AI | Duplicate matching, crash grouping by cause, routing by app, reminders for quiet tickets, known issues by version |
| AI, optional and off | Summarize a long ticket, suggest duplicates by meaning, draft a reply to edit, draft an article from a solved ticket |

AI uses a GoreeCloud AI server or the administrator's own OpenRouter key. It names the provider and the cost, asks before ticket text leaves the server, and never sends a reply by itself. Everything works without it.

## How a report travels
1. The person opens Settings > Support, or a shortcut they turned on.
2. They choose **Something is broken**, **I need help** or **I have an idea**. Security problems have a private choice of their own.
3. Known issues and articles appear while they type.
4. They review each item and confirm the exact report and where it goes.
5. A ticket number appears only after the server has stored the report and sent a receipt. Without a connection the app says "Saved on this device. Not sent yet".
6. Replies arrive in the app, and through Notify once that is ready.

**Unclear results:** when a connection breaks during sending, the kit asks the server whether that exact report was stored. It never sends a second copy blindly.

**Without sign-in:** the sign-in page may offer a small write-only form. It is limited in size and rate, reveals nothing about any account, and returns a private code for reading the reply.

**When Support is down:** reports wait on the device, and the person can save the report as a file.

## States of a ticket
New → Looking → Waiting for you → Fix on the way → Check it → Closed

Each state has a plain sentence, an icon and a label, never color alone. Closed always gives a reason: confirmed fixed, not confirmed, answered, duplicate, will not change (with an explanation), or withdrawn.

## What every GoreeCloud app includes
Grouped and searchable settings, Profile, AI section, screenshot choices, Support with help and FAQ, version and build, About with license and thanks, changelog and known issues, official links, setup wizard and interactive tips. Support uses its own kit for its own reports.

| Document control | Value |
| --- | --- |
| Status | Planning |
| Internal document revision | rev.1 |
| External document version | 1.0.0 |
| Last edited | 2026-12-25T15:27:23+00:00 |
