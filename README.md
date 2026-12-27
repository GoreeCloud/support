<img src="docs/icon.svg" width="112" alt="The Support icon: a headset around a ticket with a bug on it">

# GoreeCloud Support

**Say what's wrong. See it fixed.**

A self-hosted support desk and bug reporter in one. People report a problem, ask for help or share an idea from inside the app they are using. The person who runs the server answers everything in one queue.

It is free and open source. There are no ads, trackers or paid features, and AI is optional and off.

> **Planning.** This repository holds documents and one [proof](proof/README.md): a small test service in Codi that lost none of 10,000 made-up reports, although it was killed on the way. There is no app, server or release to use yet.

## What will set it apart

| | |
| --- | --- |
| **Fixed for you** | A ticket closes when the fixed version is on the reporter's own device and they say that it works |
| **See what leaves** | Every item is shown before it is sent. Screenshots start blurred, and redaction happens on the device |
| **Already known** | Known issues for the installed version appear while someone types, also offline |
| **Retrace** | Optional memory of the last actions by name. Never typed text, file names or screen content |
| **Was it us?** | Shows whether a service was down or had just been updated at that moment |

## How it will be built

| Part | Technology |
| --- | --- |
| Support Server | [Codi](https://github.com/GoreeCloud/codi) and PostgreSQL |
| Support Kit, inside each app | Kotlin and Compose, TypeScript, Qt Quick |
| Support for people and Support Desk | Jetpack Compose, SvelteKit and Qt Quick, with [GoreeCloud UI](https://github.com/GoreeCloud/gc-ui) |
| First platforms | Linux servers, Android and the web. All are planned and untested |

The form and preview come from the [report contract](https://github.com/GoreeCloud/gc-ui/blob/main/docs/UNIVERSAL_SUPPORT.md) of GoreeCloud UI. This repository adds the delivery, the tickets and the desk.

## Find your way around

- [Roadmap](docs/ROADMAP.md)
- [Planned features](docs/PLANNED%20FEATURES.md) and [implemented features](docs/IMPLEMENTED%20FEATURES.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Integrations](docs/INTEGRATIONS.md)
- [Competitive objectives](docs/COMPETITIVE-OBJECTIVES.md)
- [Security and privacy](SECURITY.md) and the [threat model](docs/THREAT-MODEL.md)
- [Changelogs](docs/CHANGELOGS.md)

## Running your own

Your Support will use your own server, names, keys and accounts. No GoreeCloud address, account or key is a default. Without an address of your own, sending stays off, and reports can be saved as a file.

## License

[AGPL-3.0-only](LICENSE). If you change Support and offer it over a network, you share your changes. The kit that goes inside other apps will be Apache-2.0 in its own folder. No outside code is included yet. The license does not cover the icon, whose [source](https://github.com/GoreeCloud/brand-assets/tree/main/products/support) is in brand-assets.

| Document control | Value |
| --- | --- |
| Status | Planning |
| Internal document revision | rev.4 |
| External document version | 1.0.0 |
| Last edited | 2026-12-27T04:36:59+00:00 |
