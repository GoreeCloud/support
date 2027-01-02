# Backup, Restore and Export

How to keep a Support server safe, and how to take everything out of it. All steps on this page are part of the [server's test](../server/test.py), with made-up reports.

> **In development.** The server runs nowhere yet, so none of this was done on a real server.

## What to keep

| What | Where it goes |
| --- | --- |
| The database | Into the encrypted backup of the server, every night |
| The key for files (`files_key_file`) | **Somewhere else.** Whoever has both can open every picture. Without it, pictures and logs are lost for good |
| Settings, the key for Identity and the passwords | With the key for files. New ones can be made if they are lost |

A backup of the database holds the words of all tickets in plain text. Pictures and logs in it are locked. So the backup has to be encrypted by the program that makes it.

```
pg_dump -Fc -h 127.0.0.1 -U support_owner -d support -f support.backup
```

It can run while the server works. Everything that had a receipt before it began is in it.

## Restore

1. Make the three database accounts and an empty database that belongs to the owner's account.
2. `pg_restore --exit-on-error -h 127.0.0.1 -U support_owner -d support support.backup`
3. Put the settings and keys back, and start the server. It refuses to start with a wrong key for files.
4. **Delete again what people had deleted after this backup.** If the old database can still be read, or a newer backup exists, make a list there with `support deletions SETTINGS > list`. Then use it here: `support delete-again SETTINGS list`. The list holds numbers, and why a ticket was closed.
5. Start `support keep SETTINGS`, so that what is over by now goes too.
6. Look in Support Desk at who helps with which products, who may report, and the choices. Somebody who was a helper then is one again, and a form that was on then is on again. Whoever is blocked at Identity stays out.

A deletion stays in older backups until those are replaced. So don't keep them for longer than needed.

## Take everything out

```
support export SETTINGS FOLDER
support import SETTINGS FOLDER
```

The export is a new folder with a page to read and a file for programs for each ticket, all pictures and logs, the people, the choices and the record of changes. It fits together, also while the server works. **Nothing in it is locked, and Support never deletes it.** Only the account that made it can open it.

An import needs an empty database after `support prepare`. It brings the choices along, so look whether the form without sign-in should be on there. The numbers, times and receipts stay the same. It brings back all or nothing, and checks each part as if it were new, so a folder that somebody changed is refused.

## A power cut

The database confirms a report on disk before its receipt is given. [`server/powercut.py`](../server/powercut.py) plays a disk, cuts its power at random moments while people send reports, and starts everything again from what had arrived. Every receipt has to be true. With a database that does not wait for the disk, the same test finds lost reports.

This does not show what a real disk does that says "written" too early. PostgreSQL's `fsync` and `synchronous_commit` have to stay on.

| Document control | Value |
| --- | --- |
| Status | In development |
| Internal document revision | rev.2 |
| External document version | 1.0.0 |
| Last edited | 2027-01-02T00:55:52+00:00 |
