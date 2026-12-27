-- Step 2. When the words of a ticket were deleted because their time was over. Its number, state and checksum stay.
-- SPDX-License-Identifier: AGPL-3.0-only
alter table tickets add emptied timestamptz;
create index on tickets (changed) where state = 'closed' and emptied is null;
create index on changes (at) where address is not null;
