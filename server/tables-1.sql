-- Step 1. A step that was ever used is never changed. New ones get a file of their own.
-- SPDX-License-Identifier: AGPL-3.0-only
create table people (id bigint generated always as identity primary key, issuer text not null, subject text not null, name text, role text not null default 'person' check (role in ('person', 'helper', 'administrator', 'program')), since timestamptz not null default now(), unique (issuer, subject));
create table helps (person bigint not null references people, product text not null, primary key (person, product));
create table files (id bigint generated always as identity primary key, owner bigint not null references people, sha256 text not null, mime text not null, size bigint not null, made timestamptz not null default now(), unique (owner, sha256));
-- A file in locked pieces, so that a large one never has to be in memory to be sent.
create table pieces (file bigint not null references files on delete cascade, place integer not null, sealed bytea not null, primary key (file, place));
alter table pieces alter column sealed set storage external;
create table tickets (id bigint generated always as identity primary key, owner bigint not null references people, request uuid not null, kind text not null check (kind in ('bug-report', 'help-request', 'feature-request', 'feedback', 'security-report')), product text, title text not null, digest text not null, report bytea not null, state text not null default 'new' check (state in ('new', 'looking', 'waiting', 'fixing', 'check', 'closed')), reason text check (reason in ('fixed', 'not-confirmed', 'answered', 'duplicate', 'will-not-change', 'withdrawn')), turn bigint not null default 1, received timestamptz not null default clock_timestamp(), changed timestamptz not null default clock_timestamp(), unique (owner, request), check ((state = 'closed') = (reason is not null)));
create index on tickets (state, id);
create table evidence (ticket bigint not null references tickets, place integer not null, kind text not null, mime text not null, size bigint not null, sha256 text not null, label text, file bigint references files, removed timestamptz, primary key (ticket, place), check ((file is null) = (removed is not null)));
create index on evidence (file);
create table messages (id bigint generated always as identity primary key, ticket bigint not null references tickets, author bigint not null references people, support boolean not null, request uuid not null, text text not null, at timestamptz not null default clock_timestamp(), unique (author, request));
create index on messages (ticket, id);
create table notes (id bigint generated always as identity primary key, ticket bigint not null references tickets, author bigint not null references people, request uuid not null, text text not null, at timestamptz not null default clock_timestamp(), unique (author, request));
create index on notes (ticket, id);
create table changes (id bigint generated always as identity primary key, at timestamptz not null default clock_timestamp(), who bigint references people, address text, ticket bigint references tickets, about bigint references people, what text not null, old text, new text);
create index on changes (ticket, id);
