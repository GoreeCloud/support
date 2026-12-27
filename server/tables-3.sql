-- Step 3. The form for people who can't sign in. They all share one entry in `people`, which nobody can sign in with.
-- SPDX-License-Identifier: AGPL-3.0-only
alter table people drop constraint people_role_check;
alter table people add constraint people_role_check check (role in ('person', 'helper', 'administrator', 'program', 'outside'));
insert into people (issuer, subject, role) values ('', '', 'outside');
-- The name is only what somebody wrote. Of the private code, only a checksum is kept.
alter table tickets add outside_name text;
alter table tickets add code text unique;
