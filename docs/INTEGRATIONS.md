# Integrations

None is built yet.

## Platform systems

| System | Use | What stays with it |
| --- | --- | --- |
| GoreeCloud UI | The form, preview and Support section. See its [report contract](https://github.com/GoreeCloud/gc-ui/blob/main/docs/UNIVERSAL_SUPPORT.md) | Look and accessible behavior |
| Identity | Sign-in, roles and profile | Accounts |
| Mesh | State of a service at the time of a report, and MCP tools | Discovery and connections |
| Open Sync | Settings, and drafts only if the person agrees | App state |
| Wardveil | Checks of attachments, and the private route for vulnerabilities | Security evidence |
| GoreeShield | Consent, minimization and retention | Privacy rules |

## Other products

| Product | Use |
| --- | --- |
| Notify | Delivers "there is a reply". Until it is ready, replies appear in the app |
| Relay | Carries events such as a new release. Until it is ready, the desk is told by hand |
| Task Projects, later GoreeCloud Work | A ticket links to a task. No copy is made |
| GitHub, later GoreeCloud Code | Links to issues, pull requests and releases, and publishing by hand |
| App Store | The first fixed version for each platform |
| GoreeCloud AI or OpenRouter | Optional and off |
| Email | Optional, last, and matched by a signed address for each ticket |

## Interfaces

| Interface | Scope |
| --- | --- |
| API | Versioned, with a published schema. Every action needs its own right |
| Command line | `support report`, `list`, `show`, `reply`, `close`, `export`, also through UCLI |
| MCP | Stateless and reading only at first: list tickets, read one without its evidence, find duplicates. Writing needs a separate right |
| Webhooks | Signed, through Relay |
| Import | Zammad first, then Markdown and JSON |
| Export | Markdown and JSON with attachments |

Every integration must show that it is refused without the right, survives an outage of the other side, and stops when access is taken back.

| Document control | Value |
| --- | --- |
| Status | Planning |
| Internal document revision | rev.1 |
| External document version | 1.0.0 |
| Last edited | 2026-12-25T15:27:23+00:00 |
