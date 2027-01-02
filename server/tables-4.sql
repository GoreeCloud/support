-- Step 4. What the administrator chose in the setup, and may change later. There is exactly one row.
-- SPDX-License-Identifier: AGPL-3.0-only
create table choices (
  one boolean primary key default true check (one),
  who text not null default 'everyone' check (who in ('everyone', 'chosen')),
  outside boolean not null default false,
  evidence_days integer not null default 30 check (evidence_days in (7, 30, 90)),
  -- Without a number, words stay until an administrator deletes them.
  words_days integer default 365 check (words_days in (183, 365)),
  turn bigint not null default 1
);
insert into choices default values;
-- Counts only while `who` is 'chosen'.
alter table people add may_report boolean not null default false;
-- An administrator wants the words of this closed ticket deleted. `keep` does it at its next run.
alter table tickets add delete_asked timestamptz check (delete_asked is null or state = 'closed' and emptied is null);
