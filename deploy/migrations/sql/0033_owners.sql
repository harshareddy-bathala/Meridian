-- 0033 — station owners: keys, browser sessions and declared maintenance
--
-- Stage 39 gives a station's owner a page of their own (D-381). An owner is
-- known only by a key an operator issues at the command line and prints once.
-- **Nothing about the person is held**: no name, address, contact or label,
-- which settles D-107 as option (c) and leaves PROJECT.md §16 as written.
--
-- `owner_keys`: one row per key, bound to one station. Only the key's peppered
-- hash is stored, as a station's bearer token is (D-017), so a read-only copy of
-- this table confirms no guessed key on its own. A key is revoked, never
-- deleted, so a maintenance window still names the key that declared it.
--
-- `owner_sessions`: a browser's sign-in. The cookie carries a random session id;
-- only its hash is stored. A session expires on its own and ends at sign-out,
-- and a revoked key ends every session it opened (enforced by the reader,
-- which joins the key).
--
-- `maintenance_windows`: time an owner says the station will not be listening.
-- The scheduler assigns nothing inside one, and reliability counts a pass in
-- one as declared unavailable, never as a miss (rule 7, D-384, D-385). A window
-- is withdrawn rather than deleted, so a schedule made while it stood can still
-- be explained. No free text: a note is a place a person's details would go.
--
-- Plain tables: their volume is a handful of owners and their windows.

create table owner_keys (
    id              bigint      generated always as identity primary key,
    station_id      text        not null references stations (station_id),
    key_sha256      bytea       not null unique check (octet_length(key_sha256) = 32),
    created_at      timestamptz not null default now(),
    revoked_at      timestamptz,
    check (revoked_at is null or revoked_at >= created_at)
);

create index owner_keys_live_by_station
    on owner_keys (station_id) where revoked_at is null;

create table owner_sessions (
    session_sha256  bytea       primary key check (octet_length(session_sha256) = 32),
    owner_key_id    bigint      not null references owner_keys (id),
    created_at      timestamptz not null default now(),
    expires_at      timestamptz not null,
    ended_at        timestamptz,
    check (expires_at > created_at),
    check (ended_at is null or ended_at >= created_at)
);

create index owner_sessions_by_key on owner_sessions (owner_key_id);

create table maintenance_windows (
    id                  bigint      generated always as identity primary key,
    station_id          text        not null references stations (station_id),
    starts_at           timestamptz not null,
    ends_at             timestamptz not null,
    declared_at         timestamptz not null default now(),
    declared_by_key_id  bigint      not null references owner_keys (id),
    withdrawn_at        timestamptz,
    check (ends_at > starts_at),
    -- A fortnight at most: longer than that is a station leaving the network,
    -- which is an operator's revocation, not an owner's window.
    check (ends_at - starts_at <= interval '14 days'),
    check (withdrawn_at is null or withdrawn_at >= declared_at)
);

create index maintenance_windows_standing
    on maintenance_windows (station_id, starts_at) where withdrawn_at is null;

-- A declared window takes back the station's work in it that has not begun
-- (D-385): revoked, so never the station's miss (D-171), with its own reason so
-- an owner's absence is not mistaken for the station going offline.
alter table assignments
    drop constraint assignment_revoked_reason,
    add constraint assignment_revoked_reason
        check (revoked_reason in ('declined', 'offline', 'maintenance'));

alter table assignment_revocations
    drop constraint assignment_revocations_reason_check,
    add constraint assignment_revocations_reason_check
        check (reason in ('declined', 'offline', 'maintenance'));
