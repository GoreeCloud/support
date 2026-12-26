# Can Codi carry the Support Server?

A small service in [Codi](https://github.com/GoreeCloud/codi) that keeps made-up reports in PostgreSQL, and a test that kills both in the middle of the work. **It is a proof and not the product.** It has no accounts, no screens and one key for everything, and it only listens on the same computer. The real server starts from what was learned here.

## What it shows

| Question | Answer |
| --- | --- |
| Does a report get lost? | No. 10,000 were sent by 16 senders at once. The service was killed after 3,000 and PostgreSQL after 6,000. All came back with exactly the same bytes |
| Does a receipt ever lie? | No. What had a receipt before a crash was still there after it, with the same receipt |
| What if a phone sends twice? | One ticket. Also with 16 at the same moment, and also when the answer got lost |
| What if a request number is used for other words? | It is refused, and the first report stays |
| What is refused? | 21 kinds of wrong requests, among them a wrong key, damaged or oversized reports and a name that appears twice. Nothing of them is stored |
| And without the database? | An error and no receipt. The service goes on by itself when the database is back |
| How much memory? | 8 MB at the start and 16 MB at most, for 10,000 and also for 40,000 reports. PostgreSQL is not included |
| How fast? | About 3,900 reports a second with 16 senders, and 99 of 100 within 15 ms. Measured on two processors that also ran PostgreSQL and the senders |

Measured on December 26, 2026 with Codi 0.0.34 (`6571c93`) and PostgreSQL 16.16. GitHub's computers repeated all of it with PostgreSQL 16.16 and 18.7, with the same result and up to 6,000 reports a second. The numbers for speed depend on the computer. The test was also tried against five deliberate mistakes in copies of the service and its settings. Four were named by the matching check. With the fifth, a table without a unique request number, no report could be stored at all.

## What it does not show

- Sign-in with Identity, access for each person, attachments, search, backup and restore.
- A power cut of the whole computer. Killing the programs is not the same.
- Speed on the server where Support will run.

## What the real server needs from Codi

| Missing | Until then |
| --- | --- |
| Orderly logs, numbers for monitoring, and settings | Plain lines without words from reports, and settings from the environment |
| Errors that say of what kind they are | Every trouble with the database gives the same answer. The server can't tell "try again later" from "this is a mistake" |
| Uploads that go on after a cut connection | Attachments are sent again from the start |
| Answers that stay open, for new messages as they come | The app asks again |

## Run it

It needs Linux, Python 3, a C compiler, PostgreSQL's server programs and a built Codi. It starts its own PostgreSQL in a temporary folder and removes it at the end.

```
python3 proof/test.py path/to/codi 10000
```

| Document control | Value |
| --- | --- |
| Status | Proof, not a product |
| Internal document revision | rev.1 |
| External document version | 1.0.0 |
| Last edited | 2026-12-26T23:44:30+00:00 |
