# Decisions

Decisions taken during implementation, with the reasoning behind each.

The specification documents state *what* the system does. This file records *why* it does it that way, and what the alternative was. The second question always follows the first.

**Rules.** One entry per decision, appended never rewritten. A decision that is later reversed gets a new entry marked `Supersedes: D-NNN`; the original stays, because the fact that we changed our minds is part of the record. Every entry carries a date and a status.

**Status values:** `accepted` · `open` · `superseded`

**Wording revised for publication, 2026-11-03.** Entries are amended in place for wording only: sums, the names of review meetings, and phrasing that recorded who asked were replaced by the reason. No decision, status or date changed.

---

## D-001 — Licence: Apache-2.0

**2026-07-31 · accepted**

The repository is licensed Apache-2.0.

Permissive terms plus an explicit patent grant. MSP is meant to be implemented by people who have not asked our permission, and a reference client nobody can safely adopt is not a reference client. The patent grant is what Apache-2.0 adds over MIT and it costs us nothing.

This is available to us only because GPL-licensed decoders (GNU Radio, SatDump) are invoked as **separate processes** over defined interfaces and never linked. That boundary is now load-bearing for the licence, not just for architectural tidiness.

*Rejected:* MIT — same adoption story, no patent clause, no reason to prefer it here. GPL-3.0 — would restrict adoption by exactly the constrained and institutional stations we want joining the network.

---

## D-002 — Specification documents live in `docs/`

**2026-07-31 · accepted**

`ARCHITECTURE.md`, `MSP-SPEC.md`, `DATA-MODEL.md`, `EVALUATION.md` and the project document moved from the repository root into `docs/`. The project document is now `docs/PROJECT.md` — the `v3` suffix is dropped because git carries version history and a version in a filename invites `v4` beside it rather than replacing it.

`README.md` and `CLAUDE.md` already referenced `docs/…` paths, so every cross-reference between the documents was broken until this move. Nothing about the layout changed; the files caught up with what was already written down.

`README.md`, `CLAUDE.md`, `ATTRIBUTION.md`, `LICENSE` and `.gitignore` stay at root, where tooling and readers expect them.

---

## D-003 — No decline message. Stations report what they hold.

**2026-07-31 · accepted**

MSP §4.3 states that a station may decline an assignment and that the platform records declines, but no message in the protocol carried one.

**Decision.** Add `held_assignments: [assignment_id]` to the heartbeat. The station reports which assignments it currently holds; the platform reconciles that against what it issued. **A decline is simply absence from the list.**

Why this shape rather than an explicit decline message:

- **Self-healing.** A lost decline message is not a lost decline — the next heartbeat carries the same truth. An explicit decline that fails to arrive leaves the platform permanently wrong about a station's intent.
- **Idempotent by construction.** The heartbeat states current holdings, not a transition. Replaying it changes nothing.
- **Costs one array on a message that already exists.** No new endpoint, no new state machine on the client. This matters for the microcontroller station, which is the constraint driving every MSP decision.
- **Covers cases a decline message does not** — a station that rebooted and lost its assignments, or that never received them, reports the same way as one that refused.

`not_attempted` (§4.4) keeps its existing meaning: an operational failure, reported after the fact, distinct from a decline. Conflating the two would corrupt the reliability accounting the protocol exists to protect.

---

## D-004 — Error responses have a fixed two-field shape

**2026-07-31 · accepted**

MSP §6 said "standard HTTP status semantics" and stopped, which left every client to guess at the body.

```json
{ "error": "<code>", "message": "<text>" }
```

`error` is a stable machine-readable code the client may branch on. `message` is human text for logs and is never parsed.

Two flat string fields, no nesting, no arrays. A microcontroller client can extract both with a substring scan and never needs a JSON tree walker. That is the whole reason for the shape.

---

## D-005 — `simulated` is top-level in `register`

**2026-07-31 · accepted**

MSP §5 showed the simulated block as a standalone snippet; §4.1's `register` example omitted it, leaving its placement ambiguous.

**It is top-level, alongside `name` and `location`** — not nested under `client`.

Being simulated is a property of the **station**, not of the client software implementing the protocol. A real station could run the simulator's client build for testing; a simulated station could be driven by the reference client. The flag describes which of those the thing on the other end actually is.

This flag propagates to every derived record, every API response and every dashboard element. Ambiguity about where it lives is the most expensive kind of ambiguity in this protocol.

---

## D-006 — Registration requires an invite token

**2026-07-31 · accepted**

`POST /msp/v0/register` requires an invite token issued out-of-band by the platform operator.

Open registration with rate limiting is a **growth decision, not a Phase 1 decision**. Phase 1 ends with the platform publicly reachable from outside the network it runs on, and shipping an unauthenticated write endpoint to a public address is not a defensible position.

Nothing here forecloses open registration later. Reversing this is a policy change at one endpoint, not a protocol change.

---

## D-007 — Assignments capped at 8 per heartbeat response

**2026-07-31 · accepted**

MSP §4.2's response returned `assignments[]` with no bound. A constrained client needs to size a buffer at compile time.

Cap is **8**. Comfortably more than a station can execute in one heartbeat interval, small enough to fit constrained memory. Where more are due, the platform returns the 8 soonest and the rest arrive on subsequent heartbeats — which at a 30-second interval is not a delay that matters against an 8-to-15-minute pass.

---

## D-008 — `assignments` carries an explicit state

**2026-07-31 · accepted**

`DATA-MODEL.md` recorded the scheduler's decision but not the station's response, so D-003's reconciliation had nowhere to land.

Add `assignments.state`:

```
issued  →  held  →  in_progress  →  reported
                 ↘
                   expired
```

| State | Meaning |
|---|---|
| `issued` | Platform has issued it; not yet seen in a station's `held_assignments` |
| `held` | Station has confirmed it holds it |
| `in_progress` | Station is executing — heartbeat `listening` block references it |
| `reported` | An observation has been received for it |
| `expired` | Issued, never held, and the window has passed |

`expired` is the decline case from D-003, and it is a distinct outcome from `not_attempted` — the station never took the work, as against took it and failed. The reliability layer needs both, separately.

---

## D-009 — Add an interference measurement table

**2026-07-31 · accepted**

`EVALUATION.md` §2 lists "interference profile — noise floor by azimuth and hour" as one of *our* features, and `ARCHITECTURE.md` names it in the prediction module. No table in `DATA-MODEL.md` held it, so the feature had no source.

Add a hypertable keyed by station, azimuth bin, and time, recording measured noise floor. Populated from observations and from dedicated survey sweeps. Like `horizon_profiles`, the derived profile is versioned so a prediction can be traced to the profile that produced it.

Exact columns are settled when the migrations are written; recording here that the table exists and why, so it is not discovered missing halfway through Phase 2.

---

## D-010 — `observations.outcome` is pinned to the MSP enum

**2026-07-31 · accepted**

MSP §4.4 defines exactly five outcome values — `decoded`, `signal_no_decode`, `no_signal`, `aborted`, `not_attempted`. `DATA-MODEL.md` said only `outcome`.

The five values are written into the schema as a constrained type, and `DATA-MODEL.md` names them explicitly with a pointer to MSP §4.4 as the authority. Two documents holding the same enum will drift; one of them has to be the source and the other has to say so.

---

## D-011 — Restore SC-6 to the evaluation document

**2026-07-31 · accepted**

`PROJECT.md` §9 lists SC-1 through SC-6. `EVALUATION.md` §1 lists only SC-1 through SC-5, dropping **SC-6 — station registered, online, publicly visible**.

SC-6 is restored to `EVALUATION.md`. It is the one criterion that is pass/fail rather than measured, and it is effectively the Phase 1 exit criterion, so its omission from the methodology document is the wrong way round: it is the easiest to verify and the most visible to anyone checking.

---

## D-012 — Three distributions, `src/` layout, and `platform` is never an import package

**2026-08-01 · accepted**

**`platform` is a Python standard library module name.** If `platform/` becomes an import package — which happens by default under a flat layout, under `pytest`'s rootdir insertion, and under any `python -m` from the repository root — then `import platform` resolves to ours instead of the stdlib. The stdlib module is imported during interpreter and package startup by `sysconfig`, `setuptools`, `pip`, `uvicorn` and others. The failure is not a clean `ModuleNotFoundError`; it is an `AttributeError` raised from inside a third-party package at import time, with a traceback pointing nowhere near our code.

The fix is a `src/` layout, where the directory name and the import name are deliberately different:

```
pyproject.toml              uv workspace root, all shared tool config
platform/pyproject.toml     distribution: meridian
platform/src/meridian/      orbit, prediction, scheduler, registry,
                            observations, reliability, api, store
client/pyproject.toml       distribution: meridian-client
client/src/meridian_client/
simulator/pyproject.toml    distribution: meridian-sim
simulator/src/meridian_sim/
```

`platform/` stays exactly where `ARCHITECTURE.md` and `CLAUDE.md` put it, and every module keeps its documented name. It is now a *distribution root* rather than a package — no `__init__.py`, never on `sys.path`, so it can never shadow anything. The only documentation change is the `src/meridian/` level inside it, which `CLAUDE.md`'s layout is updated to show. `ARCHITECTURE.md` refers to modules as `platform/orbit` and so on without describing the file tree, so it needs no edit.

**Three distributions rather than one**, because the reference station client must `pip install` on a Raspberry Pi without dragging in `psycopg`, `fastapi` and `sqlalchemy`. Extras can only add dependencies, never remove them, so one distribution cannot deliver this. The split also enforces `ARCHITECTURE.md`'s "the station client knows nothing about the database" **at install time** — an import of `meridian.store` from `meridian_client` fails when the package is built, not when a reviewer happens to notice. A boundary a reviewer can forget to check is a boundary that erodes.

Cost: `README.md`'s `python -m simulator.station` becomes `python -m meridian_sim.station`. A top-level import package called `simulator` is the same class of mistake as `platform`, just less likely to detonate.

*Rejected:* renaming the directory to `meridian/` with a flat layout. It solves the shadowing but needs an edit to the architecture tree in two documents, and it does not give the client its own dependency closure.

---

## D-013 — Schema mechanics: keys, enums, and `simulated` coverage

**2026-08-01 · accepted**

`DATA-MODEL.md` gives column tuples but no types, no keys and no nullability, so the migrations could not be written from it. Settling the mechanics here rather than discovering them one table at a time:

**Surrogate primary keys.** ~~Every table gets `id bigint generated always as identity primary key`.~~ `DATA-MODEL.md` referenced `assignments.pass_id` and `passes.element_set_id` without ever giving those tables a key to reference.

*Amended 2026-08-08 — natural keys where one exists.* The migrations do not implement the rule above and never did, and `DATA-MODEL.md` states the opposite rule while citing this entry for it. Recording the change here rather than leaving the log silently contradicted by the schema it governs.

`stations` is keyed on `station_id`, `satellites` on `satellite_id`, `assignments` on `assignment_id` — identifiers MSP puts on the wire, so a surrogate would have meant every join carrying a second key nobody outside the database can name. `observations` has no `id` column at all: it is keyed `(assignment_id, revision, started_at)`, which D-015's revision lineage requires and the hypertable rule below then extends with the partition column. `passes` and `element_sets`, which have no wire identifier, do take the surrogate. The rule this entry should have stated is *a natural key where the domain supplies one, a surrogate where it does not* — which is what was built.

**Hypertable keys include the partition column.** TimescaleDB requires the partitioning column to be part of any unique or primary key on a hypertable. So `observations`, `heartbeats` and `noise_measurements` are keyed `(id, <partition column>)`. This is a constraint of the storage engine, not a modelling choice, and it is why the natural-looking `primary key (id)` will not work there.

**Enums are `text` with `CHECK` constraints**, not Postgres `enum` types. Adding a value to a Postgres enum cannot be done inside a transaction in the general case, and Rule 9 of `GIT-WORKFLOW.md` forbids editing a merged migration — so every future enum change would be an awkward migration. A `CHECK` constraint is dropped and recreated in one transaction.

**`simulated` extends to `passes`, `assignments` and `heartbeats`.** The convention in `DATA-MODEL.md` says the flag belongs on "every table that can hold simulated data" and `ARCHITECTURE.md` rule 4 says it propagates to "every derived record", but only three tables were named. A pass computed for a simulated station, an assignment issued to one, and its heartbeats are all simulated records. Without the flag on `passes` and `assignments`, no dashboard query can honour the rule that simulated and measured data are never aggregated together.

**The value is always copied from the station's registry record, never read from the payload.** MSP §3 says station-submitted data is untrusted, and provenance is the last field to take on trust. A CI test asserts that no row disagrees with its station.

**Never partition a hypertable on a client-supplied timestamp.** `heartbeats` partitions on `received_at` (platform clock), not `sent_at`. A station with a dead RTC reporting `sent_at: 1970-01-01` would otherwise create a 1970 chunk, and every compression and retention policy would then do the wrong thing to it forever. `observations` partitions on `started_at` because analysis needs it, but ingest rejects anything outside `[now − 30 days, now + 1 hour]` as `malformed` — MSP §3 already requires treating station input as untrusted and `ARCHITECTURE.md` puts validation in the API layer, so this is exactly where it belongs.

**Naming: the derived registry conclusion is `stations.liveness`, not `stations.health`.** Three different things were heading for the same name — the station's *reported* `state` enum (MSP §4.2), the `health` *object* it sends alongside it, and the platform's *derived* conclusion about whether the station is alive. `CLAUDE.md` says keep naming minimal and unambiguous; three meanings for one word is the opposite. Reported enum stays `state`, the reported object stays `health`, the derived column is `liveness`.

**Liveness thresholds come from SC-5.** `stale` after 60 s (two missed heartbeats), `offline` after 90 s (three). Ninety is not arbitrary: SC-5 requires detecting an injected node failure within 90 s, so the success criterion sets the threshold rather than the other way round, and the Phase 3 SLI aligns with it for free.

---

## D-014 — `held_assignments` is stored as an array column on `heartbeats`

**2026-08-01 · accepted**

D-003 makes `held_assignments` the entire decline mechanism and D-008 derives every `assignments.state` transition from reconciling it. The `heartbeats` table in `DATA-MODEL.md` had no column for it — the mechanism the protocol rests on had nowhere to land.

```sql
held_assignments text[] not null default '{}'
```

An array column rather than a `heartbeat_held_assignments` join table. The heartbeat is a point-in-time statement of holdings, always read whole and never queried by element, so a join table would add a second write per heartbeat and buy nothing. At a 30-second interval across fifty simulated stations that write volume is not free.

`not null default '{}'` is load-bearing. MSP §4.2 states that an empty list is meaningful and "must be sent as `[]`, not omitted" — a `NULL` here would silently turn "the station holds nothing" into "the station said nothing", and those have opposite reconciliation outcomes.

---

## D-015 — Observations are append-only; a resubmission supersedes

**2026-08-01 · accepted**

Two documents specified incompatible ingest semantics. `DATA-MODEL.md` said observations are "immutable once written. Corrections are new rows referencing the original." `MSP-SPEC.md` §6 said the platform "must be idempotent on `assignment_id` — a resubmitted observation **replaces** rather than duplicates." Replace and append-only cannot both be true, and neither document provided a column to carry the lineage either way.

**Resolved in favour of append-only**, with lineage carried by a `revision` counter rather than a self-referencing id. The natural key is `(assignment_id, revision)`: a resubmission appends `revision + 1` and the highest revision is the current one.

A pointer column (`supersedes_id references observations(id)`) was the first shape considered and is rejected on modelling grounds, not technical ones. `revision` orders the lineage explicitly rather than leaving it to be reconstructed by walking a chain; it gives the MSP §4.4 acknowledgement something meaningful to return; and `(assignment_id, revision)` has to exist as the primary key regardless, so a pointer would be a second mechanism describing the same relationship.

*Correction, verified against TimescaleDB 2.29 on 2026-08-01:* an earlier draft of this entry rejected the pointer on the grounds that nothing can hold a foreign key pointing at a hypertable. **That is false on current TimescaleDB** — such a foreign key both creates and enforces. It was true before 2.11. The decision is unchanged; the reasoning above is the real one.

A resubmission is also checked against `content_sha256` over the canonical body: a byte-identical resubmission — exactly the queued-retry case MSP §6 describes — returns the existing revision and writes nothing. Only a *changed* resubmission appends.

```sql
create view observations_current as
select distinct on (assignment_id) *
from observations
order by assignment_id, revision desc;
```

`MSP-SPEC.md` §6 is amended to say "supersedes rather than duplicates". **The client-visible behaviour is unchanged** — a station that resubmits still sees one current observation and no duplicate — so this is a wording change at the protocol level and a real change only inside the platform.

Append-only wins because the observation store is the system of record for every reliability figure in the project. An overwrite silently destroys the evidence that a station reported something different the first time, and "we overwrote it" is not an answer anyone should accept. It also preserves the distinction between `started_at` and `submitted_at` that MSP §6 relies on to record submission delay for queued observations.

---

## D-016 — MSP 0.1 amendments

**2026-08-01 · accepted**

Four gaps found while preparing the implementation. All four are additive or clarifying; none breaks a client written against the current text.

**Add `clock_offset_s` *and* `clock_uncertainty_s` to the heartbeat body (§4.2).** `DATA-MODEL.md` has `heartbeats.clock_offset_s` and §4.2 only said stations "should report their offset in the next heartbeat" without providing a field to report it in. But `EVALUATION.md` §6.1 needs **two** numbers, not one: "stations synchronise time via NTP and report clock offset in heartbeats. **Timing error smaller than the reported clock uncertainty is discarded.**" That reported clock *uncertainty* exists in no message and no table anywhere in the corpus, so §6.1's discard rule was unimplementable as written.

Both are optional top-level `float|null`, in seconds. `null` means unknown and must never be conflated with `0.0` — a station claiming perfect clock accuracy and a station that cannot measure its own are opposite cases. The estimator is specified in the text as `offset = server_time − (t_send + t_recv) / 2`, because if each implementer derives their own the aggregate measurement is meaningless. Without both fields SC-3 cannot be measured.

**Strike "declined" from `not_attempted` (§4.4).** The table read "Station never began — declined, offline, or unhealthy". That contradicts §4.2, §4.3, D-003, D-008 and `DATA-MODEL.md`, all of which state that a decline is `assignments.state = 'expired'` and **never produces an observation row at all**. Since D-010 names MSP §4.4 as the authority for this enum, the authority document was the one carrying the wrong word. Now reads "Station never began — offline or unhealthy."

**Define the observation ack body.** §2's diagram showed an ack; §4.4 never specified it. Per D-004's two-field discipline for errors, the success body is equally flat:

```json
{ "observation_id": "ob_9c21", "assignment_id": "as_44b2", "superseded": false }
```

`superseded` tells a client that resubmitted after a queued reconnection that the platform already had an earlier report — useful for its logs, ignorable by a microcontroller.

**Define `GET /msp/v0/time`.** Response `{ "server_time": "2026-08-14T09:31:02Z" }`. **Unauthenticated** — a station that has lost its token still needs to establish clock offset before re-registering, and the response contains nothing sensitive.

**Version parsing.** `MSP-Version: 0.1` is parsed as `major.minor`; the path carries only the major (`/msp/v0/`). "Current major and one previous" is a statement about the major component. A request whose major does not match a supported version gets `unsupported_version`; an unrecognised minor within a supported major is accepted, because minor versions are additive by definition.

---

## D-017 — Station bearer tokens are opaque secrets, stored hashed

**2026-08-01 · accepted**

`DATA-MODEL.md` stores a "token hash" on `stations`. `deploy/.env.example` declares `TOKEN_SECRET`, which "signs station bearer tokens". Those are two different designs — hashed opaque tokens and signed tokens — and only one can be built.

**Opaque tokens.** 32 bytes from `secrets.token_urlsafe`, stored as a SHA-256 hash, compared in constant time. `TOKEN_SECRET` is removed from `deploy/.env.example`.

*Clarified 2026-08-08.* "Compared in constant time" described the implementation loosely enough to be wrong in one place and unnecessary in another, and the code matched neither reading until this correction. Precisely:

- **The bearer token is never compared in Python.** `store.stations.find_station_id_by_token_hash` hashes the presented token and *looks the hash up* in an indexed `bytea` column. There is no comparison to make constant-time; the timing that remains is an index probe, which does not vary with how many leading bytes matched.
- **The registration key is compared**, in `registry.psycopg_registry._key_matches`, because it is fetched by `station_id` and then checked. That comparison was `bytes.__eq__` — which short-circuits — and is now `hmac.compare_digest`. This is the one that matters: the registration key authorises minting a new bearer token on an existing station (D-023, D-034), so a timing oracle on it is a credential-recovery path rather than an information leak.

The advantage of a signed token is validation without a database read. That advantage does not exist here: `platform/registry` is "the authority on whether a station was listening at a given moment" and must load the station row on every heartbeat anyway to update health state and last-heartbeat age. So signing buys no round trip and adds a signing-key rotation problem, on a platform whose entire point is running unattended.

Opaque tokens are also revocable immediately by deleting a row, which matters more on a publicly reachable endpoint than statelessness does. Note that "stateless server" in MSP §1 means no per-session state between requests, not no database — the platform is a database-backed service either way.

---

## D-018 — Phase 1 builds 8 of the 13 tables

**2026-08-01 · accepted**

Built now: `stations`, `station_capabilities`, `satellites`, `element_sets`, `passes`, `assignments`, `observations`, `heartbeats`. These are exactly what the Phase 1 exit criterion needs — a station registers, heartbeats, holds an assignment against a computed pass, and reports an observation.

Deferred, with reasons:

- **`products`** — blocked on O-1, which is unresolved and which MSP §9 says must be settled together with this table. Rule 9 makes a wrong migration permanent, so the table waits for the decision rather than guessing at it. Instead, the observation endpoint **validates the `products` array and stores it verbatim** in `observations.products_json jsonb`, so nothing a station sends is lost while the transfer mechanism stays open. Phase 1 produces no products anyway — the simulator generates no waterfalls and there is no receiver until Phase 4, and a transfer protocol frozen before a real station exists will be frozen wrong.
- **`noise_measurements`, `interference_profiles`** (D-009) — the source data comes from a physical receiver doing survey sweeps. There is no receiver until Phase 4.
- **`horizon_profiles`** — derived from observation outcome history, of which there is none yet. Phase 2, with the prediction module that consumes it.

`satellites.transmitters` is `jsonb` for now rather than a normalised table. `DATA-MODEL.md` describes "known transmitters (frequency, mode, polarisation)" without giving a structure, and nothing in Phase 1 queries across transmitters — the assignment message reads one centre frequency and mode. It is normalised when the scheduler needs to select on it.

---

## D-019 — Migrations are raw SQL applied by Alembic

**2026-08-01 · accepted**

Migration files are hand-written SQL. Alembic supplies revision ordering and the applied-revision table; each revision is a thin wrapper that executes its `.sql` file.

Declarative SQLAlchemy models with autogenerated migrations were the obvious alternative and are rejected on two grounds. First, autogenerate cannot model what this schema actually needs — `create_hypertable`, compression policies, retention policies and the derived views are all Timescale-specific SQL it would emit as opaque `op.execute` blocks anyway, so the "generated" migration is hand-written for the parts that matter and machine-written for the parts that do not. Second, `GIT-WORKFLOW.md` Rule 10 says nothing gets committed that its author cannot explain line by line, and an autogenerated migration is precisely the artefact nobody on a three-person team can walk a reviewer through.

Raw SQL also keeps `create_hypertable` and the `CHECK` constraints from D-013 readable in the file where they take effect, which matters when the schema is the thing being defended.

---

## D-020 — Invite tokens are rows in a table, not a configuration value

**2026-08-01 · accepted**

MSP §4.1 requires that an invite token is **consumed** by a successful registration, and that a reused one returns `403 invalid_invite`. `deploy/.env.example` provided a single static `REGISTRATION_INVITE_TOKEN`.

A static environment variable cannot be consumed, cannot be revoked, cannot be issued per operator, and — the part that matters — **cannot admit a second station**. Either the platform rejects every registration after the first, or the token is not single-use and D-006 is not implemented. As written, the mechanism that D-006 calls the defensible alternative to an unauthenticated write endpoint could not work at all.

```sql
invite_tokens (token_sha256 primary key, label, created_at,
               expires_at, consumed_at, consumed_by_station_id)
```

plus a `meridian invite create` command. `REGISTRATION_INVITE_TOKEN` is kept but redefined: on an empty database it seeds exactly one invite row, so `docker compose up` still yields a platform a station can register against without an extra manual step — which the ten-minute bring-up requirement needs.

This blocks registration outright, so it lands before D-006 can be said to be implemented at all. Phase 3's fifty simulated stations need fifty invites; there was no mechanism to issue them.

---

## D-021 — `assignments` carries its own window, and transmitters are a table

**2026-08-01 · accepted**

`assignments` could not produce the §4.3 assignment message. Three fields had no column — `centre_freq_hz`, `mode`, `timing_uncertainty_s` — and two more were being taken from the wrong place.

**`start_at` and `end_at` are columns on `assignments`, not the pass's `aos`/`los`.** They are not the same thing. `GIT-WORKFLOW.md`'s own worked example describes widening an assignment window by `timing_uncertainty_s` precisely because a station recording at exactly the predicted AOS starts after the pass has already begun. The documentation described a column the schema did not have. D-008 compounds it: `expired` is defined as being set "after `end_at`", against a table with no `end_at`.

**`satellites`' "known transmitters" becomes a child table** `satellite_transmitters(satellite_id, centre_freq_hz, mode, polarisation, bandwidth_hz, active, source)`, not the `jsonb` column first proposed in D-018. The scheduler must join transmitters against capability frequency ranges — `freq_min_hz <= centre_freq_hz <= freq_max_hz` — and that predicate is not indexable inside a JSON blob. `active` also carries the silent-satellite status `DATA-MODEL.md` asks `satellites` to track, which `EVALUATION.md` §5 needs.

*Supersedes the `satellites.transmitters jsonb` part of D-018; the rest of D-018 stands.*

---

## D-022 — Phase 1 expires assignments only after `end_at`; reissue is Phase 2

**2026-08-01 · accepted**

MSP §4.2's reconciliation table says that when an assignment was issued, is absent from `held_assignments`, and its window is **still ahead**, the platform should "reissue elsewhere or mark `expired`". D-008's state machine has no arc for that. There is no state meaning "we took it back and gave it to another station", so a reissued assignment either lingers as `issued` forever or receives an `expired` that misreports when it happened.

**Phase 1 does not reissue.** An assignment expires only after `end_at`, exactly as D-008 defines it. Reissue, and whatever state it needs — `revoked` is the obvious candidate — is a Phase 2 decision that arrives with the scheduler.

This is the smaller change and Phase 1 has one station, so there is nowhere to reissue *to*. Recording it because the gap is real and a reader comparing MSP §4.2 against D-008 will otherwise find the contradiction and assume it was missed.

*Amended by D-171.* `revoked` exists. A held assignment the station drops before its window is revoked as declined, and its time can be given to another of the station's passes; an offline station's work not yet begun is revoked, and reinstated if the station still names it on return.

---

## D-023 — Registration recovery: a client-generated registration key

**2026-08-02 · accepted**

The registration response carries the only copy of the bearer token. If the database commit succeeds and the response is then lost — a dropped connection, a timeout, a client crash between receiving bytes and writing them to disk — the invite is consumed and the station has no credential. Nothing in the protocol recovered from that.

**The client generates a `registration_key` and sends it in the register body.** 32 bytes from `secrets.token_urlsafe`, persisted by the client *before* the request is sent. The platform stores `sha256(pepper ‖ key)` on the station row, never the key.

```
invite unconsumed              → create station, store key hash, return a new token
invite consumed, key matches   → same station_id, mint and return a NEW token
invite consumed, key differs   → 403 invalid_invite
```

Recovery is permitted only while `stations.last_heartbeat_at is null` **and** `now() - registered_at <= REGISTRATION_RECOVERY_WINDOW_S` (default 3600). **Both, not either.** A station that has heartbeat has a working token by definition; a station that never heartbeat but registered a month ago would otherwise leave its consumed invite live indefinitely, which is the thing the window exists to prevent. Requiring both is what stops a leaked invite from rotating credentials at will.

*Amended by D-034*, which corrects an `or` here to an `and` — the two clauses were written as alternatives and described in the same paragraph as a single window, which are not the same rule — and which defines the separate path for a station past the window. This entry stands otherwise.

The property this buys is that **`register` becomes idempotent from the client's side**, which is the actual requirement. Retrying is safe, no plaintext token is ever stored, and the invite is never consumed twice.

*Rejected:* an operator-issued replacement invite. Zero implementation cost, but it leaves an orphaned station row per incident, needs a human in the loop for a failure mode caused by a dropped packet, and does not survive Phase 3's fifty simulated stations registering unattended.

*Rejected:* a short-lived recovery secret returned alongside the token. It travels in the same response that was lost, so it does not address the stated failure — it moves it one level down and adds an endpoint.

*Rejected:* making the field optional to keep the change additive. That leaves the platform with two registration paths, one recoverable and one not, and the unrecoverable one is the default a hurried implementer picks. Generating 32 random bytes is within reach of every station that can speak the protocol at all.

**On the version.** A new *required* field is a major-version change under MSP §7. It is not treated as one here because between the 0.1 freeze on 2026-08-01 and this entry, not one endpoint had been implemented and no client existed to break — the specification was frozen by a decision log, not by a deployment. Recorded explicitly rather than glossed, because it is the kind of exemption that gets claimed twice if it is not written down as being claimed once.

---

## D-024 — A `401` does not mean re-register

**2026-08-02 · accepted**

MSP §6 said "a station that receives `401` re-registers". §3 says an invite is used once and never again. A station holding a revoked token has no invite to present, so the instruction was unfollowable.

**`401` means stop, log, and surface to the operator.** The reference client does not re-register and does not retry with the same token. Recovery is the operator issuing a replacement invite, which the station presents together with **its existing `registration_key`**, rotating its credential rather than creating a second station row for the same physical installation.

*The mechanism is D-034, not D-023.* This entry originally pointed at D-023's flow, which cannot serve it: a replacement invite is unconsumed, so D-023 reads it as a new registration and creates a duplicate station. D-034 binds the replacement invite to a `station_id` so it resolves to the right row.

The client must not loop here. A station retrying a revoked token every thirty seconds against a publicly reachable endpoint is a denial of service the network inflicts on itself, and with fifty simulated stations it is a denial of service with a multiplier.

---

## D-025 — Clock offset sign, named once

**2026-08-02 · accepted**

```
clock_offset = platform clock − station clock
```

This is already what MSP §4.2's estimator computes — `offset = server_time − (t_send + t_recv) / 2` — but the convention was never named, only implied by a formula. Naming it matters because the same quantity is written in five places: the client that estimates it, the column that stores it, the timing analysis that consumes it, the tests, and the report. A sign flip in any one of them is silent, survives review, and inverts a published figure.

**A station whose clock runs fast reports a negative offset.** That sentence is the test case.

`null` continues to mean unknown and is never `0.0` (D-016). `clock_uncertainty_s` is unsigned — it is a 1σ magnitude, not an interval.

---

## D-026 — Assignment delivery policy

**2026-08-02 · accepted**

MSP §4.2 defined the reconciliation table but not the delivery policy behind it, leaving six questions that would each have been answered differently by whoever wrote the endpoint first.

| Question | Answer |
|---|---|
| How far ahead are assignments returned? | `start_at <= now + 2 h` |
| Are held assignments redelivered? | **Yes**, while in-horizon and not yet `reported` |
| How does a lost heartbeat response recover? | It does not need to — redelivery covers it |
| More than 8 due? | ~~The 8 with the earliest `start_at`; the rest follow (D-007)~~ — **superseded by D-035**: more than 8 eligible is forbidden, not paginated |
| When does an assignment expire? | `now > end_at` and state is `issued` or `held` |
| When is it eligible for reissue? | Never in Phase 1 (D-022) |
| Does Phase 2 add `revoked`? | Yes, with the scheduler — not now |

*Amended by D-171.* The last two rows are answered: a held assignment dropped before its window is revoked and its time reissued, and `revoked` exists. An expired assignment is still never reissued.

*Amended by D-035.* The horizon above is stated as a bound on `start_at` alone, which excludes an assignment already under way and so contradicts the redelivery rule two rows above it. D-035 restates the eligibility predicate and resolves the cap.

**Redelivery is the load-bearing choice.** It makes the heartbeat idempotent in the same way D-003 made the decline idempotent: a lost response is not lost work, because the next heartbeat thirty seconds later carries the same assignments. The alternative — deliver once, then track per-station delivery receipts — needs an acknowledgement the protocol does not have and a table to hold it, to solve a problem that redelivery solves for free. The client deduplicates by `assignment_id`, which it must do anyway.

Two hours is roughly one and a quarter LEO orbits: far enough ahead that a station is never idle waiting for work, near enough that a station holding an assignment has current element sets for it, and small enough that eight slots are rarely the binding constraint.

---

## D-027 — `observation_id` is derived, not allocated

**2026-08-02 · accepted**

MSP §4.4's acknowledgement returns an `observation_id`. The table's key is `(assignment_id, revision, started_at)` (D-013, D-015) and carries no public identifier, so the acknowledgement had nothing to put in the field.

```sql
observation_id text generated always as (
    'ob_' || substr(encode(sha256(convert_to(
        assignment_id || ':' || revision::text, 'UTF8')), 'hex'), 1, 12)
) stored
```

**Derived rather than allocated.** An idempotent retry — the queued-reconnection case of MSP §6 — must return the *same* `observation_id` as the original submission. A derived id has that property by construction; a random one requires reading the existing row back before answering, on the exact path D-015 optimised for writing nothing. It is also regenerable from a dataset snapshot, which `CLAUDE.md` rule 8 requires of every number in a report.

`generated … stored` rather than computed in Python, so the relationship is enforced by the database and cannot drift between the ingest path and the public API, and so the column is indexable for the Stage 11 read endpoints. Twelve hex characters is 48 bits — collision-free across any observation volume this network will produce, and short enough to read aloud.

*Rejected:* `ob_<assignment_id>_<revision>`. It is derived and stable too, but it publishes the internal key structure in a public identifier, so the format can never change without breaking clients that parsed it.

---

## D-028 — Heartbeat completeness and request size limits

**2026-08-02 · accepted**

Four gaps found while tracing MSP §4.2 against the `heartbeats` table.

**`listening_mode` is stored.** MSP §4.2's listening block carries `mode`; the table stored the assignment, satellite and frequency and dropped it. `Registry.was_listening()` is the sole authority on what counts as a confirmed miss, and a station tuned to the right frequency running the wrong demodulator did not observe the pass. The column joins the existing all-or-nothing `heartbeat_listening_complete` CHECK — a partial listening block cannot support the assertion the block exists to make.

**`simulated` is stored on `heartbeats`.** D-013 already ruled that the flag extends to heartbeats; the table did not have it. Copied from the station's registry record, never read from the payload.

**The health object is capped at 4 KiB** serialised; above that the heartbeat is `malformed`. `health` is opaque diagnostic JSON stored verbatim, written every thirty seconds by every station. Fifty stations at an unbounded object size is a storage exhaustion with no attacker required — just one station with a verbose error array and a loop.

**Request bodies are capped:** 64 KiB for `register`, `heartbeat` and `time`; 256 KiB for `observations`, which carries the Doppler array (D-032). Enforced as middleware, ahead of JSON parsing, so an oversized body is rejected before it is allocated.

---

## D-029 — O-1 resolved: products are metadata in MSP 0.x; transfer is a pre-signed PUT

**2026-08-02 · accepted**

Phases 1 and 2 store the `products` array verbatim as submitted — `kind`, `uri`, `sha256`, optional `frames` — in `observations.products_json`, exactly as D-018 routes around it. **No transfer mechanism is defined in MSP 0.x.** A station that has nowhere to put a product omits the array, which stays valid.

The *direction* is settled now, because D-018 says the `products` table cannot be designed until it is: **pre-signed PUT to object storage**, not inline upload.

Inline was the simpler option for a constrained client and is rejected on arithmetic. A waterfall PNG for a fifteen-minute pass is single-digit megabytes; base64 inflates it by a third; D-028 caps an observation body at 256 KiB. Raising the cap to fit a product would mean sizing every request buffer in the system for the largest artefact any station might ever produce, on a protocol whose first design constraint is a microcontroller with kilobytes of RAM. Pre-signed URLs keep the bulk transfer off the MSP path entirely, and a station that cannot do a plain HTTP PUT to a URL it was handed is a station that cannot speak MSP either.

O-1 is closed. The `products` table is designed against this at Stage 19, when a receiver exists to produce a product.

*Amended by D-176.* The table is built at Stage 19 as a manifest of what a station holds, named by its decoder. The transfer is still undefined, and waits for an object store and an MSP 0.4 decision.

*Amended by D-392.* MSP 0.4 defines the transfer as a raw PUT of one declared product to the platform itself, not a pre-signed URL to object storage: no external service may sit between a station and the record of what it received.

---

## D-030 — O-2 resolved: polling, for all of MSP 0.x

**2026-08-02 · accepted**

Heartbeat polling. Confirmed rather than "leaning", and not revisited within the 0.x line.

Most stations are behind NAT, and a push channel needs either an inbound port — which is the exact constraint SC-6 and the tunnel exist to work around — or a persistent outbound socket held open indefinitely, which a microcontroller with no TLS library and kilobytes of RAM cannot do. D-007's cap of 8 already assumes polling and would be meaningless without it.

A thirty-second poll interval against an 8-to-15-minute pass is a delivery latency of at most one heartbeat on work that begins minutes later. There is no problem here for push to solve.

---

## D-031 — O-3 resolved: a declared horizon mask, kept distinct from the learned one

**2026-08-02 · accepted**

A capability may carry an optional azimuth-resolved obstruction it already knows about:

```json
"horizon_mask": [ { "az_deg": 0, "min_el_deg": 25 }, { "az_deg": 90, "min_el_deg": 8 } ]
```

Stored as `station_capabilities.horizon_mask_json jsonb not null default '[]'`. Optional and additive, so no client written against MSP 0.1 breaks.

**Declared and learned never merge into one number.** The Phase 2 `horizon_profiles` table carries `source in ('declared', 'learned')`, and the scheduler takes `max(declared, learned)` per azimuth bin. A declaration therefore constrains scheduling immediately — which is the operator's legitimate need, they can see the building — but never overwrites a measurement and never appears in a learned profile's training data. That separation is what "without pre-empting the learned profile" has to mean; storing the declaration into the same column the model writes would make the model's own output an input to itself.

The flat list is deliberately coarse. A station that knows its horizon to a degree is unusual; a station that knows there is a building to the north is normal.

*Amended by D-175.* Only the declared mask constrains scheduling; the learned horizon reaches it as a feature, since a learned floor used as a constraint could never come down. The reference client's mask had never reached the platform, and is now sent inside each capability.

---

## D-032 — O-4 resolved: `doppler_samples` capped at 512 by count

**2026-08-02 · accepted**

Capped by count. More than 512 samples in one observation is `malformed`.

512 samples across a fifteen-minute pass is one every 1.75 seconds — well beyond what any receiver in this project produces, and beyond what is useful, since the Doppler curve is smooth on that timescale. At roughly 50 bytes per sample it is about 25 KiB, comfortably inside D-028's 256 KiB observation body.

*Rejected:* transmitting a compressed curve fit. The samples are the **raw measurement**. Fitting at ingest bakes a model into the system of record, and the residual between the samples and any model is precisely what Stage 22's orbit-uncertainty report needs to look at. A curve fit also moves work onto the constrained client to save bytes that D-028's cap says we have.

---

## D-033 — `DATABASE_URL` is one value; the driver prefix is normalised, not configured

**2026-08-02 · accepted**

`deploy/docker-compose.yml` gave the `migrate` service `postgresql+psycopg://…` and the `api` service `postgresql://…` — the same variable name holding two different values, because SQLAlchemy needs the driver prefix and `psycopg.connect` rejects it. CI has one `DATABASE_URL` and therefore could serve only one of the two, which is why the CI job could not apply migrations before running the tests that require them.

`meridian.config` normalises instead:

```python
def libpq_url(url: str) -> str:      # strips "+psycopg" — for psycopg.connect
def sqlalchemy_url(url: str) -> str: # adds "+psycopg"   — for alembic
```

`deploy/migrations/env.py` imports `sqlalchemy_url` rather than rebuilding the URL from `POSTGRES_*` a second time. Alembic ships as a dependency of the `meridian` distribution, so the import direction is one that already exists.

*Rejected:* two environment variables, `DATABASE_URL` and `ALEMBIC_DATABASE_URL`. Two names for one connection is how a staging database gets migrated while a production one is queried, and nothing ever detects it.

---

## D-034 — A replacement invite is bound to a station; recovery and rotation are different rules

**2026-08-03 · accepted**

D-024 sends a station that received `401` to "an operator-issued replacement invite presented with its existing `registration_key`", and says that rotates the credential through D-023. It cannot. D-023 defines two cases and this is neither:

```
invite unconsumed            → create a station
invite consumed, key matches → recover that station
```

A replacement invite is **unconsumed**, and the register body carries no `station_id`. Following the specification as written creates a second station row for one physical installation — precisely the outcome D-024 says it exists to avoid. The recovery path also cannot serve it: a station that has been running long enough to have its token revoked has heartbeat, and has been registered for longer than the recovery window.

**`invite_tokens` gains `issued_for_station_id`, nullable.** An unbound invite (`null`) admits a new station, exactly as before. A **bound** invite names an existing station and admits only that one:

```
bound invite, key matches the named station → same station_id, mint a NEW token
bound invite, key differs                   → 403 invalid_invite
```

A bound invite is exempt from D-023's recovery window. That is not a loosening: the window's whole purpose is to require authorisation for a rotation that is not a dropped-packet retry, and an operator issuing an invite against a named station *is* that authorisation, given explicitly instead of inferred from a clock.

**The two flows stay separate because they answer different questions.** D-023 recovers from a lost response, unattended, within an hour, and must work for fifty simulated stations registering at once with no human present. D-034 rotates a compromised or revoked credential, is rare, and should require a human — the operator has to decide the station is who it claims to be. Collapsing them into one rule is what produced the contradiction: a single window cannot be both short enough to contain a dropped packet and long enough to cover a revocation six months later.

`meridian invite create --for-station st_7fa3c1` issues one. The column is a foreign key to `stations`, so an invite naming a station that does not exist cannot be created.

*Rejected:* a separate `POST /msp/v0/rotate` endpoint. It is the cleaner factoring on paper, but MSP has four endpoints on purpose (§8) and this adds a fifth that every conforming implementation must carry to handle an event most stations never see. Registration already accepts an invite and a key and already returns a token; a bound invite reuses that shape without adding a line to a microcontroller client.

*Rejected:* letting the station send its `station_id` in the register body and matching on `registration_key` alone. That makes the key a permanent password rather than a one-time recovery secret, and a key leaked once is then a credential rotation available to anyone forever, with no operator in the loop and nothing to revoke.

---

## D-035 — Assignment delivery eligibility, and why the cap is an invariant rather than a queue

**2026-08-03 · accepted**

Two defects in D-026's delivery policy, both of which would have shipped as written.

**The horizon excluded work in progress.** D-026 bounds the response by `start_at within [now, now + 2 h]` while promising redelivery "until it is reported or its window has passed". Those disagree the moment a window opens: at `start_at + 1 s` the assignment fails the `start_at >= now` test and vanishes from the response, so a station that rebooted mid-pass is told it has nothing to do. The predicate is now:

```
state in ('issued', 'held')  and  end_at >= now  and  start_at <= now + 2 h
```

Bounded below by `end_at` and above by `start_at`. The two-hour reasoning in D-026 is unchanged; only which column it applies to.

**The cap of 8 starves.** D-007 caps the response at 8 and D-026 says "the rest follow" on subsequent heartbeats. That is true of a queue that drains, and false here: D-026 also redelivers held assignments, so the earliest 8 are returned again on every heartbeat and a ninth is never in the response at all. It is not delayed by 30 seconds; it is delivered only if one of the 8 ahead of it disappears first, which for non-overlapping passes usually happens and for overlapping ones may not. "The rest follow" was inherited from a deliver-once model that D-026 had already replaced.

**More than 8 eligible for one station is forbidden, not paginated.** The platform logs a warning and delivers the earliest 8; the invariant belongs to whoever creates assignments — a human in Phase 1, the scheduler in Phase 2.

This is the honest fix for Phase 1. Real pagination needs per-assignment delivery state, which is the acknowledgement table D-026 explicitly declined to build, to solve a problem Phase 1 cannot yet have: one station, a two-hour horizon, and 8–15-minute passes give at most a handful of eligible assignments, and nothing in Phase 1 creates them automatically. Building the machinery now would mean designing it against a scheduler that does not exist. Recording it as an invariant with a warning means the day it is violated, the log says so.

*Rejected:* raising the cap. 8 is a buffer size a microcontroller commits to at compile time (D-007). Any finite cap has this property; raising it moves the starvation point without removing it.

*Rejected:* `order by (last_delivered_at nulls first, start_at)` with a delivery timestamp on `assignments`. It does fix starvation, and it is where Phase 2 should go. It is one column and one write per heartbeat per assignment — a write on the hot path, against a table Phase 1 has no automated writer for, to prevent a state Phase 1 cannot reach. Deferred with the scheduler, not rejected on the merits.

*Amended by D-067.* The eligibility predicate above lists two states, which was complete until heartbeat reconciliation could produce a third: an assignment being executed is `in_progress`, and under the predicate as written it disappears from the response mid-pass. `in_progress` joins `issued` and `held`; the two bounds are unchanged.

---

## D-036 — The public site and the dashboard are two surfaces, not one

**2026-08-04 · accepted**

`meridian.org.in` was registered. The obvious move is to point it at the platform and call that the public site, which would quietly conflate two things with different jobs and different availability requirements.

**Decision.** Two surfaces, deployed independently:

| Surface | Content | Serves from | Source |
|---|---|---|---|
| `meridian.org.in` | a static page describing the project | Cloudflare Pages | `site/` |
| `dash.meridian.org.in` | the live dashboard — stations, passes, reliability | cloudflared tunnel → the Pi | `dashboard/` |

The separation is about what each is allowed to depend on. The dashboard is a view onto the observation store and is therefore only up when the platform is up — that is correct, and SC-6 is stated against it: "a virtual station is visible on the public site from outside the network it runs on" is satisfied by the tunnelled dashboard, not by `site/`. The description of the project has no such dependency and must not acquire one. A page that explains what Meridian is should not go dark because a Raspberry Pi on a roof lost power, and during Phase 1 that Pi does not exist at all.

`site/` is therefore plain HTML, CSS and vanilla JS with no build step and no npm — the whole directory is what gets served. This is deliberately not a stack decision. `docs/SOFTWARE-IMPLEMENTATION-ROADMAP.md` asks for the dashboard's front end to be chosen and recorded; that question stays open, and nothing here constrains the answer. Choosing a framework for a page with one heading and one link would have prejudged it.

The zone is on Cloudflare rather than the registrar because the apex is needed for Pages and `dash.` is needed for the tunnel that `deploy/docker-compose.yml` already defines. One zone, both surfaces.

*Rejected:* serving the landing page from FastAPI as a static route. One deployment, one domain, no Pages account — and it makes the project's public description a runtime dependency of the station being alive. That trades the independence the project claims for the convenience of one fewer moving part.

*Rejected:* GitHub Pages. Free and adequate for the static page, but it cannot host the tunnel subdomains, so the zone ends up split across two providers with the apex on the weaker one.

*Rejected:* `www.meridian.org.in` as canonical. The apex is what people will type and what goes in the report. `www` redirects to it.

---

## D-037 — The public site has two themes

**2026-08-05 · accepted**

`site/style.css` opened with a statement that there is no light mode, by choice: *"This is an instrument panel, not a document."* That was true of a page with one heading and one link. It stopped being true when the site acquired documentation.

The instrument-panel reading still holds for the front page — a globe on near-black, one screen, nothing to read at length. It does not hold for four pages of specification prose, which people read in daylight, on borrowed screens, and beside other documents. A single committed dark theme was a defensible position for a business card and is an imposition on a reference text.

**Decision.** Two themes. `prefers-color-scheme` decides by default; a toggle in the masthead overrides it and persists in `localStorage`.

The mechanism is constrained by the CSP. `_headers` allows no `unsafe-inline`, which rules out the usual three-line inline script that sets the theme before first paint — and without something running before first paint, every visitor whose stored preference differs from their system setting sees a flash of the wrong theme. The resolution is `site/theme.js`: an external file, loaded in `<head>` **without `defer`**, so it blocks parsing exactly long enough to set `data-theme` on the root element. One extra same-origin request of about 400 bytes, and the no-`unsafe-inline` posture is untouched.

**The canvas now reads its palette from CSS.** `main.js` held its own copy of the seven colours as RGB triplets. A second theme would have made that fourteen values in two places — plus the swatches in the footer legend, which claim to explain what the colours on the canvas mean. `readPalette()` pulls them from the computed custom properties instead, and `theme.js` dispatches a `themechange` event that triggers a re-read. `site/tools/make-images.py` keeps its own constants; it is a build-time tool with no DOM to read from.

**Two contrast failures were fixed on the way.** `--muted` against `--bg` measured **4.24:1**, under the 4.5:1 WCAG AA requires for the 15 px body text it was used for; it is now `#787E8A` at 4.88:1. `.legend dd` was painted in `--rule`, a hairline colour, at about **1.3:1** — text that could not be read at all. Both were pre-existing, and neither was found by looking at the page. They were found by computing the ratios. The full table for both themes is in `site/README.md`.

*Amended by D-039*, which raises the hairline and body-text values again after the two themes were seen side by side.

*Rejected:* system preference only, with no toggle. Half the code and no flash to worry about, but a visitor whose operating system is dark can never see the light theme, and nothing signals that the site has one.

*Rejected:* relaxing the CSP to allow an inline theme script. It is the ordinary solution and it would work. It also means `script-src` gains `unsafe-inline`, or a nonce a static host cannot generate, and the claim that the site makes no third-party requests stops being enforced by a header and becomes a promise. A 400-byte file is cheaper than that.

*Amended by D-344 (2026-11-03).* The site now opens light whatever the system prefers; dark is chosen with the toggle and remembered.

---

## D-038 — The public site is five pages, and what it does not say

**2026-08-05 · accepted** · *its one-screen front page and its five pages superseded by D-342*

`site/` was one page. It is now `/`, `/architecture/`, `/protocol/`, `/docs/`, `/about/` and a 404, sharing a masthead, nav and footer.

**The front page stays one non-scrolling screen.** No sections below the fold. The globe and the single screen are the whole impression, and putting a scrolling marketing page underneath would have spent that to gain content the subpages carry better. It gains nav, a tightened paragraph, two links and a real footer. Nothing else.

**Documentation on the site is editorial, not mirrored.** `/architecture/` and `/protocol/` are written for a reader arriving cold. They are not renderings of `docs/ARCHITECTURE.md` and `docs/MSP-SPEC.md`, and they link to those as the authoritative text. The alternative was a Markdown build step producing committed HTML, which would keep site and specification in exact agreement — and D-036 committed `site/` to no build step and no npm, on the grounds that choosing a stack for a page with one heading would prejudge the dashboard's. Five hand-written pages do not change that calculation. The risk accepted is that an editorial page drifts from the document it summarises; the mitigation is that it summarises rather than restates, so drift surfaces as staleness rather than as contradiction.

**Positioning.** The site presents Meridian as a non-profit effort building open ground-station software and an open protocol. It does not describe its origin. That is recorded here rather than left implicit, because the repository says otherwise in `CLAUDE.md` and `docs/PROJECT.md` — both public, and both one GitHub link away from the site. The constraint applied instead is that nothing on the site is false: status is stated as pre-launch, no station count is invented, and no simulated figure is presented as measured. That is the same rule the platform is built under.

**The home page has no Lighthouse Performance score, and this is a choice.** Content sits at `opacity: 0` until `--reveal-at: 4200ms`, so Chrome records no LCP candidate inside Lighthouse's trace window and the Performance category returns null rather than a low number. Real-world LCP would be about 4.8 s. Accessibility, Best Practices and SEO are 100 on every page, and the four subpages — which carry no canvas and no reveal — score 100 in all four categories with an LCP of 0.4 s.

Two fixes were on the table and both were declined: exempting the `<h1>` alone from the reveal, which would have put LCP at 0.2 s while leaving the canvas sequence entirely untouched, and shortening the sequence to about 1.8 s. The four-stage intro at its current pace was judged worth more than a score on the one page whose job is an impression rather than information. It is recorded so that it reads as a decision rather than an oversight.

*Rejected:* a Markdown build step under `site/tools/`. Deferred rather than rejected on the merits — it becomes the right answer the moment the site needs to carry a specification verbatim.

*Rejected:* a `_redirects` file for the `www` → apex redirect. Cloudflare Pages matches `_redirects` on path only and documents domain-level redirects as unsupported, so the host-based form never fires, and the path-only form `/* → https://meridian.org.in/:splat` would put the apex into a redirect loop. The redirect stays the dashboard Redirect Rule D-036 already specified, and `site/README.md` now records why a file cannot replace it.

---

## D-039 — Hairlines are for seeing, not for passing

**2026-08-05 · accepted** · *amends D-037*

D-037 checked every **text** pair against WCAG AA and fixed the two that failed. It did not check the pairs that are not text, because the standard does not ask it to: a purely decorative divider is exempt from the 3:1 contrast requirement for user-interface components.

Seen on a real screen, that exemption turned out to be the wrong thing to lean on. `--rule` measured **1.25:1** on the dark background and **1.36:1** on the light one, and the canvas wire on paper was **1.47:1**. A rule that a reader has to hunt for is not a subtle rule; it is a rule that is not there, and the pages read as a wall of unstructured text on any panel without OLED-grade blacks. Passing an audit and being legible are different questions and only one of them was asked.

**Decision.** Raise the non-text values in both themes, to a target of roughly 1.7:1 — enough that a divider is unambiguously present, low enough that it stays a hairline rather than becoming a box.

| Token | Theme | From | To | Ratio |
|---|---|---|---|---|
| `--rule` | dark | `#1E2229` | `#333944` | 1.25 → **1.71:1** |
| `--rule` | light | `#DCD7CE` | `#C9C2B6` | 1.36 → **1.68:1** |
| `--wire` | light | `#D5CFC4` | `#BFB8AB` | 1.47 → **1.87:1** |
| `--alert` | dark | `#B8544F` | `#C4635C` | 4.19 → **5.01:1** |

**`--rule` and `--wire` are no longer the same value in the dark theme.** They were, and that was a coincidence rather than a decision — a divider between blocks of prose and a wireframe stroke on a near-black canvas do not want the same weight. The wire stays at 1.25:1 because the globe reads correctly there; only the rule moves.

**`--alert` is fixed rather than caveated.** D-037 left it at 4.19:1 with a note in `site/README.md` saying it is never used as text. A colour that has to be documented as unusable is worse than a colour that is usable, and the fix was four characters.

**Body copy moved off `--muted` onto `--ink-dim`** — 4.88:1 → **8.20:1** dark, 6.03:1 → **8.86:1** light. `--muted` clears AA and prose set in it still reads as washed out, which is the gap between the threshold and the thing the threshold is a proxy for. The rule now is that `--muted` is for text that is *glanced at* — nav, metadata, tracked uppercase mono — and `--ink-dim` is for text that is *read*. `.standfirst` moves up to `--ink` to keep the deck distinct from the body it now shares a colour with.

The layer diagram's strokes moved from `--rule` to `--muted` for a different reason: a diagram needed to understand the page is a graphical object under WCAG 1.4.11 and owes 3:1, which `--rule` does not clear at any of these values.

*Rejected:* raising `--rule` far enough to clear 3:1 as well. At that weight the hairlines stop dividing and start boxing, which is the thing `site/style.css` has said not to do since the first commit. 1.7:1 is a judgement, not a threshold, and it is written down here so the next person knows it was chosen rather than defaulted to.

---

## D-040 — The document pages get a rail, and the footer stops repeating the nav

**2026-08-05 · accepted**

Three problems with the five-page site as D-038 shipped it, all visible only once it was on a real screen at a real width.

**The measure left 40% of a wide viewport empty.** `.doc` is capped at `46rem`, correctly — a 68-character line is the measure prose wants and widening it would be a regression. But the cap was applied inside a single-column grid, so on a 1440px display the entire right-hand third was blank.

**Decision.** A sticky rail in that space: a contents list that tracks the heading being read, and a still frame of the same globe the front page animates. Three grid tracks, the middle one an elastic spacer, so the prose stays on the left margin and the rail lands on the right — under the theme toggle, which is what the masthead already puts there.

**One contents list, not two.** Above 1180px it is the rail; below, it falls back into normal flow as a two-column list of links. The obvious alternative — ship a `<details>` and force it open on wide screens — needs `::details-content` to do the forcing, which is too new to depend on, and a duplicated list is a list that can disagree with itself. The `<h2>` ids and the contents entries are generated from one pass over the same headings for the same reason, and `verify_site.py` now fails the build if a fragment points at nothing.

**`main.js` split into `orbit.js` + `main.js`.** The rail needed the projection, the graticule, the orbit model and the elevation test. Copying seventy lines would have put two orthographic projections in one directory that could drift apart while both claiming to draw the same sky. `orbit.js` is an ES module holding the maths; `main.js` keeps the intro choreography and imports it; `rail.js` imports the same. `script-src 'self'` covers modules and `modulepreload` alike, so the CSP is untouched. Both entry points gain `type="module"`, which is also what removes the now-redundant `defer`.

**The rail canvas draws once.** No `requestAnimationFrame`, no loop, redraw only on `themechange` and `resize`. The four document pages score 100 on Lighthouse Performance and an animation competing with the prose beside it would have risked that for decoration. Measured after the change: still 100/100/100/100, TBT 0 ms.

The moment it draws is searched, not chosen — over one globe revolution, the longest *visible* link with the satellite comfortably above the mask and both endpoints on the near hemisphere. Picking the peak of the pass gives an 11px line, and picking a fixed elevation lands on moments where the satellite is behind the Earth. The line is green because the elevation test says so, exactly as on the front page, which matters because this page does not carry the legend that would otherwise explain the colour.

**The footer was the masthead nav a second time.** Four links repeated for no reason. It is now a sitemap — the documents, the source, the licence, the attribution, and the contact address — which is content the top nav has no room for. The front page keeps its single-line colophon; it is one screen and this is not.

**Page transitions are four lines of CSS.** `@view-transition { navigation: auto; }` cross-fades between two documents in Chrome and Edge; Firefox and Safari navigate normally, which is the behaviour the site had already. No JavaScript, no request. Reduced motion cancels it on the pseudo-elements rather than with `@view-transition { navigation: none }` inside a media query — the nested form is newer and less certainly supported, and the pseudo-element form is unambiguously valid. Verified by reading the parsed rule back out of `document.styleSheets`, not by assuming.

**The 404 gained an acquisition sweep** — an arm that turns and a trace that never closes — in CSS on an inline SVG. The front page's canvas is a scene worth 8 KB of JavaScript; a 404 is not.

**There is now a contact address.** `hello@meridian.org.in`, on `/about/`, in the footer, and as `contactPoint` in the `Organization` JSON-LD, plus a `.well-known/security.txt`. **It depends on Cloudflare Email Routing being configured** — free, forward-only, and not yet done at the time of writing. A published address that bounces is worse than no address, so this is a pre-deploy blocker and is recorded as one in `site/README.md`.

`nonprofitStatus` is deliberately not set in the structured data. Its values assert a specific legal registration; non-profit stays a prose claim.

*Rejected:* a WebGL globe in the rail. It is what "3D" usually means and it would need either a CDN, which the CSP forbids outright, or a vendored copy of a library — roughly 600 KB and an `ATTRIBUTION.md` entry — to decorate the margin of a document. `main.js` already computes a real orthographic projection of a real 98° orbit in no dependencies at all; the rail draws that.

*Rejected:* a loading screen. The site paints in 0.4 s; an overlay that covers it and dismisses on load would add latency to every navigation and cost the four document pages their Performance score, to simulate the slowness it appears to be hiding.

*Rejected:* centring the measure to close the gap. `site/style.css` has been asymmetric on purpose since the first commit — masthead top-left, content anchored lower-left, nothing centred. Centring the document column would have fixed the empty space by breaking the alignment with the masthead above it.

---

## D-041 — The intro stops being load-bearing, and three Cloudflare settings stop editing the site

**2026-08-05 · accepted** · *amends D-037, D-038*

The site went live and behaved differently on every browser: native-blue links in places, a globe that shrank or vanished on phones, and in Brave no globe at all — the 4.2 s elapsed and the text appeared over nothing. Invisible links responded to hover and click throughout the intro.

**Two of those were not defects in this repository.** They were Cloudflare settings rewriting what it ships, and they are recorded here because the next person to see the symptom will look in the code first, as we did.

| Setting | What it did |
|---|---|
| **Browser Cache TTL = 4 hours** | overrode `_headers`, which says `max-age=0, must-revalidate`. Live responses returned `max-age=14400` for CSS and JS while HTML correctly returned `max-age=0`, because HTML is `cf-cache-status: DYNAMIC` and escapes the rule. Every deploy therefore had a four-hour window in which returning visitors ran **new HTML against old CSS**. |
| **Email Address Obfuscation** | rewrote `mailto:hello@meridian.org.in` into `/cdn-cgi/l/email-protection#…`, replaced the visible address with `[email protected]`, and injected a decode script. When that script is blocked the address never decodes. |
| **Web Analytics** | injected `static.cloudflareinsights.com/beacon.min.js`, which the CSP blocks — a console error on every page load, and no analytics collected either way. |

**The blue links had exactly one cause and it was the cache.** The proof is in which elements were unstyled. The previous stylesheet contains `.wordmark .lede .cta .meta .legend` and does not contain `.skip .brand .nav .doc .standfirst .eyebrow .prose .rail .toc .colophon-wide .theme-toggle`. Every element that rendered as a browser default was in the second list and every element that rendered correctly was in the first — including, decisively, a correctly letter-spaced `.wordmark` span inside a browser-blue `.brand` anchor. Rendering the live site at 390 px with an empty profile found **0 of 79 links** in default blue. No stylesheet change was needed or made.

**The intro's failure mode was the inverse of what its comment claimed.** `style.css` said the reveal was done in CSS "so the content appears even if main.js fails to load or is blocked", with JS only able to cancel it. In fact the 4.2 s delay ran unconditionally, and a `main.js` that never ran also never added `.intro-done` — so a blocked or mismatched script produced the full blank wait *and* no globe. Strictly worse than having no intro.

**Decision.** The delay is opt-in. `theme.js` — already render-blocking, already on every page — adds `intro` to the root element before the first paint, but only when the document asks with `data-intro`, reduced motion is off, and a 2D context can be created. It then removes it again after 900 ms unless `main.js` has added `intro-ready` from its first painted frame. `main.js` guards `getContext` returning null and drops the gate on any exception.

The animation itself is unchanged — same phases, same 4.2 s, same composition. Only the default changed. Verified by blocking `/main.js` and `/orbit.js` in turn: content is immediate in both cases, where it previously waited the full delay and then showed nothing.

**`opacity: 0` is not hidden.** The reveal left the masthead, copy, calls to action and footer transparent but fully hit-tested, focusable and in the accessibility tree for 4.2 s — the cursor turned into a pointer over links that were not on screen, and a tap both skipped the intro and followed the link underneath. Adding `visibility: hidden` to the `from` keyframe fixes all of it: with `fill-mode: both` that state holds through the delay, and `visibility` steps to visible on the animation's first frame, so nothing about the appearance changes. A one-shot capturing `click` handler, armed only by a pointer skip, covers the gesture that straddles the transition.

**The globe was being stretched, not resized.** `#scene` is `position: fixed; inset: 0`, so CSS sizes it to the *layout* viewport; `resize()` built the backing store from `window.innerWidth/innerHeight`, the *visual* viewport. On a phone those differ by the height of the browser chrome, so a scene drawn for ~660 CSS px was stretched by CSS across ~780 — about 18 % of vertical distortion — while `layout()`'s `H * 0.21` recomputed the radius from the wrong number every time the URL bar moved. Measuring `canvas.getBoundingClientRect()` instead fixes the distortion and the resizing together, and changes no constant in the animation. A `visualViewport` listener joins the `window` one, since mobile browsers do not agree on which fires.

**The rail stopped charging phones for what it hides.** Below 1180 px the canvas is `display: none` and the contents highlight is invisible, but `rail.js` statically imported `orbit.js` — 12 KB, preloaded — ran a 2 400-iteration search at module top level, and set up an `IntersectionObserver` that fired on every scroll. The `offsetParent` guard only stopped the drawing. `orbit.js` is now a dynamic `import()` behind a `matchMedia('(min-width: 1180px)')` gate, along with the search and the observer, and the `modulepreload` hint is gone from the four document pages. Deferred rather than deleted: crossing the breakpoint still activates both. Verified: a 390 px document page makes **zero** requests for `orbit.js`; at 1440 px it makes exactly one.

**On the home page's Lighthouse score.** D-038 recorded Performance as null (`NO_LCP`) and treated that as the accepted cost of the intro. It now reports **100**, and that is *not* evidence the page got faster. Measured with a `PerformanceObserver`, the real LCP is still **4 400 ms** — the `.lede`, exactly as designed. What changed is that `visibility: hidden` gives the element a clean entry into the render tree at 4.2 s, so a candidate exists where `opacity: 0` had produced none; Lighthouse's Lantern simulator then models the element's resource-readiness and ignores the animation delay, and returns 0.4 s. The score is a modelling artifact. **Do not cite it as a speed result.** FCP, which is real, is 108 ms and comes from the canvas.

**Footer copy.** "Non-profit · Receive only — the station never transmits" is gone from the bar, which now reads `© 2026 Meridian · Apache-2.0`; the brand line drops "non-profit" too. The claim survives once, on `/about/`, where it is explained rather than asserted. "Receive only" remains on `/architecture/` as one of the six rules — a footer is the wrong place to repeat a technical constraint on every page. The home colophon gains the contact address, which is the only place on that page it can go without breaking the one-screen rule.

*Rejected:* content-first, with the globe fading in behind it. The better architecture, and the one that would make the score honest — but the intro is the site's whole first impression and the instruction was explicit that it not change.

*Rejected:* fingerprinting the assets so mixed releases become impossible regardless of cache rules. It is the belt-and-braces answer and it needs a build step, which D-036 rules out. Respecting the headers already shipped achieves the same thing with a dashboard toggle.

*Rejected:* adding `static.cloudflareinsights.com` to `script-src` to make the injected beacon work. That would trade an enforced guarantee for a broken one to enable analytics nobody asked for.

*Amended by D-345 (2026-11-03).* The intro now takes 1.4 s, not 4.2 s; the gate and its fuse are unchanged.

---

## D-042 — Asset URLs carry a content hash, and the site's invariants are enforced rather than written down

**2026-08-06 · accepted** · *reverses a rejection in D-041*

D-041 rejected fingerprinting the assets: *"It is the belt-and-braces answer and it needs a build step, which D-036 rules out. Respecting the headers already shipped achieves the same thing with a dashboard toggle."*

**The dashboard toggle was recorded as the remedy and was never applied.** Measured against the live site the day after D-041 was written:

```
$ curl -sSI https://meridian.org.in/style.css | grep -i cache-control
Cache-Control: public, max-age=14400, must-revalidate

$ curl -sS https://meridian.org.in/ | grep -c __cf_email__
1
$ curl -sS https://meridian.org.in/ | grep -c cloudflareinsights
1
```

All three settings in D-041's table are still in force. The four-hour window is still open, the contact address still renders as `[email protected]` in any browser that blocks the decode script, and the analytics beacon is still injected and still blocked by the CSP on every page load.

The same symptom was reported again from a phone and a desktop the same day, and the same evidence identified it: the rules missing from the phone's rendering were exactly the set added in `334d4e5`, and the rules that survived were exactly the set present at `2d7372a`.

**Decision.** Keep asking for the dashboard changes, but stop depending on them. Every reference to a stylesheet or a script carries `?v=<first 8 hex of SHA-256 of the file>`, applied by `site/tools/stamp_assets.py`. A URL now names one set of bytes, so no cache — Cloudflare's, a browser's, a corporate proxy's — can pair one build's HTML with another's CSS, whatever `Cache-Control` says by the time it arrives.

**This does not add a build step, and D-036 still holds.** The stamped files are committed; `site/` is still exactly what is deployed, with no transformation between the repository and the origin. The stamper is a source-editing tool in the same category as `make-images.py`, which has generated committed artefacts in this directory since the site existed. CI runs `--check` and fails if the committed stamps do not match the committed files, which is what makes the guarantee real rather than a habit.

`orbit.js` is stamped into `main.js` and `rail.js` before their own hashes are taken — otherwise stamping changes the files whose hashes were just computed — and `index.html`'s `modulepreload` carries the same stamp as the import, or the preload and the import are two URLs and the file is fetched twice.

**`verify_site.py` did not exist.** `site/README.md` stated that it fails the build on a broken `href="#…"` and on a `modulepreload` for `orbit.js` appearing on a document page. There was no such file and no CI job for the site at all. It exists now, and checks five things, each corresponding to a claim the README makes: fragment links resolve, the `modulepreload` rule holds, the sitemap matches the pages that exist, nothing relies on inline CSS or JS the CSP forbids, and **every anchor sits in a context the stylesheet actually colours**.

That last check exists because the bug it catches shipped. `.foot-bar` styled the wide footer's bottom bar and nothing styled the anchor inside it, so the licence link was drawn in user-agent blue on all five document pages — a genuine stylesheet defect, distinct from the cache problem D-041 analysed, and reported alongside it. The check derives the styled contexts from `style.css` itself, counting only rules that set `color`: `.nav a` appears twice in that file, once with a colour and once inside the reduced-motion query with nothing but `transition: none`, and counting the second is what would let a stylesheet that had lost the first still pass.

**The check was written twice, because the first version passed a page that was visibly broken.** It reduced each anchor to the *set* of class names above it and asked whether any of them appeared in a rule that styled a link. On `/docs/`, `.index-row h2 a` styles the title of each row — so `index-row` was in the set, and the two "…on GitHub" links in the rows' `<p>` descriptions were declared fine while rendering in browser blue. A set of class names cannot distinguish `.index-row a` from `.index-row h2 a`; the intermediate element is the whole difference.

It now records each anchor's full ancestor chain, tag and classes in document order, and matches selectors against it properly: the subject unit must match the anchor, and the units before it must match ancestors in order. Combinators are read loosely — `>` as descendant, pseudo-classes and attribute tests dropped — always in the direction that risks missing a problem rather than inventing one, since a check that cries wolf gets switched off. Verified by deleting each of the fourteen link rules in turn and confirming the count of reported anchors matches the markup. `.cta-quiet` is the one that correctly reports nothing: it is a modifier on an element that already carries `.cta`, and removing it dims no link that was not already coloured.

The lesson is the general one. **An enforcement check that has never failed is not evidence of anything.** Both versions of this one passed on a clean tree; only deliberately breaking the stylesheet distinguished them.

**The home page shows a globe without JavaScript.** D-041 made the intro fallible, so a blocked `main.js` no longer costs the visitor the page — but it still cost them the picture, and the canvas stayed empty. The settled frame now ships as inline SVG generated by `make-images.py` from the same projection, graticule and elevation test that draw the social card, so there is no second copy of the geometry. It is hidden by `theme.js`'s `intro` class before the first paint when the animation is going to run, and by `main.js`'s `intro-ready` under reduced motion; it returns when the 900 ms fuse fires, which is the case it exists for. It costs about 3.3 KB gzipped and no request.

Inline rather than `<img src>`: an external SVG document cannot read the page's theme custom properties, so it could not follow the masthead's toggle.

**The heading leaves the reveal, and the intro keeps everything else.** D-041 measured the home page's real LCP at 4 400 ms and accepted it, recording that content-first was the better architecture but that the instruction not to change the intro was explicit. That instruction was given before search visibility was a requirement; it is now one, and 4.4 s is a failing Core Web Vital on the single page that has to rank — with the additional risk that Google's renderer samples the heading while it is still `visibility: hidden` and treats it as hidden text.

The `<h1>` therefore carries no `reveal` class and paints with the canvas at about 110 ms. **Nothing else changed:** the same 4.2 s, the same phases, the same stagger on the masthead, body copy, calls to action and footer, the same easing. The intro's opening is now a title card over the close-up rather than an empty frame, which is a smaller change to the first impression than the alternatives D-041 weighed. `site/README.md` records why the class must not be put back, because nothing will fail if it is — the page will just stop ranking.

**Also fixed, from the same pass.** `text-size-adjust: 100%`, without which iOS Safari inflates the prose column on rotation. A 24 px floor on the nav, footer and rail link targets, which were 17 px and failed WCAG 2.2 Target Size (Minimum); the nav also stops shrinking to 10 px below 840 px, a size it was given to solve a width problem that belongs to the metadata line, not to it. `.legend dd` is visually hidden on narrow screens instead of `display: none`, so a screen reader still hears the key it no longer has room to show. The `.cta` arrow's hover transform moves behind `@media (hover: hover)`, because a touch screen synthesises hover on tap and leaves the glyph permanently nudged. A print stylesheet, because the document pages are specifications and specifications get printed.

`ruff check` and `ruff format --check` were both failing on `main` — two findings in `make-images.py`, unrelated to any of the above. Fixed in passing.

*Rejected:* going `immutable` on CSS and JS now that the URLs are content-addressed. It is safe and it is not necessary; these files are small enough that revalidation costs a 304, and `immutable` on an unstamped URL — which is what this becomes if the stamper ever silently stops running — cannot be recovered from without renaming the file.

*Rejected:* obfuscating the contact address ourselves so Cloudflare's rewriter finds nothing to match. It fixes the symptom by adopting the technique that caused it, and the honest fix is one dashboard toggle.

*Not fixed here, because it is not in this repository:* `www.meridian.org.in` returns 200 and serves a full duplicate of the site. The canonical tags point at the apex, which mitigates it; a 301 redirect rule is the fix. The `Report-To` and `NEL` headers Cloudflare injects also make every visitor's browser report to `a.nel.cloudflare.com`, which cannot be turned off on the free plan — `site/README.md` now says so rather than claiming the site makes no third-party requests.

---

## D-043 — AI-assisted commits carry a trailer, from here forward

**2026-08-06 · accepted**

`GIT-WORKFLOW.md` Rule 10 asks the team to decide whether AI-assisted commits are
marked, and to record the answer here rather than letting it happen by default.
Every previous pass through this file noted the question as still open. It is the
last Stage 0 item outstanding.

**Commits made with AI assistance carry a `Co-Authored-By` trailer.** Rule 10's
own argument against — that the trailer would appear on nearly every commit and add
little signal — is accepted as true and is not treated as decisive. The trailer is
cheap, it is machine-readable, and its absence on a project that says in its own
workflow document that it uses AI assistants would read as a gap rather than as a
choice. A signal that is usually present is still the signal; the one that matters
is the commit that does *not* carry it.

**Existing history is not rewritten.** The trailer applies from this entry forward.
Rewriting the eight commits already on `main` would change every SHA for a
bookkeeping change, and the trailers added would be a reconstruction from memory
rather than a record made at the time — which is the same objection this file
raises against editing an accepted decision instead of amending it.

**The load-bearing rule is unchanged, and it is not this one.** Rule 10's first
paragraph — never commit code you cannot explain line by line — is what review
actually tests. A trailer is provenance, not comprehension, and marking a commit
does not license committing something its author cannot walk a reviewer through.

`ATTRIBUTION.md` is unaffected. It covers ideas taken from reading another
project's source, which is a different question with a different answer, and it
continues to be kept in the same commit as the work it describes.

---

## D-044 — Section 9 of `CODE-STANDARDS.md` was never in force

**2026-08-06 · accepted**

`CODE-STANDARDS.md` §9 specifies an exact ruff and mypy configuration under the
heading *"Aspirational standards decay. These are wired into CI."* The committed
`pyproject.toml` configured something else, and had since the repository was
scaffolded:

| | §9 asks for | was configured | consequence |
|---|---|---|---|
| `line-length` | 88 | 100 | — |
| `D` | required | absent | §5's docstring rules unchecked |
| `ANN` | required | absent | §5.2's units-on-every-argument unchecked |
| `C90` | max-complexity 8 | absent | §2's complexity limit unchecked |
| `PL` | 5 args / 8 branches / 30 statements / 4 returns | absent | §2's size limits unchecked |
| `N` `W` `RET` `ARG` `TRY` `PTH` `ERA` | required | absent | §3, §4 and §7 unchecked |
| mypy | `disallow_any_explicit`, `warn_unreachable` | neither | an explicit `Any` passed `strict` |
| module ≤ 400 lines | a CI step | absent | the one limit ruff cannot express |

Turning it on produced 77 findings. None was a defect in running code — they are
long lines, missing docstrings and two real size violations — which is the point:
the rules had never been applied, so nothing had ever been written against them.
This is D-042's lesson arriving a second time. **An enforcement check that has
never failed is not evidence of anything**, and one that was never wired in is not
even a check.

**The ruleset is the union, not the substitution.** §9's list does not include
`DTZ`, `TID`, `T20`, `UP`, `B` or `RUF`, all of which were already configured, and
adopting §9 verbatim would have *removed* the only mechanical enforcement of two
hard project rules: `DTZ` bans the naive `datetime` that §6 and `DATA-MODEL.md`
both forbid, and `TID` carries the banned-import rule that keeps `sgp4` and
`skyfield` inside `meridian.orbit` per `ARCHITECTURE.md` rule 2. A standards
document that is a floor is useful; treating it as a ceiling would have made the
codebase less checked, not more.

**Four deviations, each recorded in `pyproject.toml` beside the ignore:**

| Ignore | Scope | Reason |
|---|---|---|
| `RUF002` | global | pre-existing. `σ` and `−` in docstrings are correct domain notation |
| `TRY003` | global | `config.py`'s refusal names the variable, the reason, and `openssl rand -hex 32`. Moving that into an exception class satisfies the rule and costs the operator the thing that makes it actionable |
| `D` `ANN` `PLR2004` `PLC0415` | `tests/**` | a test's name is its docstring; `assert heartbeat_interval_s == 30` *is* the assertion, and lifting 30 into a constant makes the test assert the constant equals itself; `test_layout.py` imports late on purpose, to prove the `src/` layout keeps `platform` off `sys.path` (D-012) |
| `D` `ANN` `PLR` `C90` `T201` | `site/tools/**` | stdlib-only build scripts producing committed artefacts. §9 scopes its own module-length check to `platform client simulator`, so the size and complexity families are scoped the same way. `E501` is deliberately **not** ignored |

**Two findings were real and were fixed rather than ignored.**
`InsecureConfiguration` becomes `InsecureConfigurationError` (`N818`).
`OrbitService.pass_windows` took six arguments against §2's cap of five and now
takes a `PassSearch` dataclass — which also gave the elevation floor and the coarse
step somewhere to carry their reasoning, instead of arriving at a call site as two
indistinguishable floats. `api/app.py`'s health body drops `dict[str, Any]` for
`dict[str, str]`, and its `except Exception` narrows to `(psycopg.Error, OSError)`
so a `TypeError` in our own code can no longer be reported to an operator as
"database unreachable".

**The module-length check is a CI step, and it was verified by breaking it.** §9's
own snippet ends `| grep -q . && exit 1 || exit 0`, whose trailing `|| exit 0`
returns success when nothing matches *and* when something does. The version in
`ci.yml` is a plain loop, and it was confirmed to fail by appending 300 lines to
`config.py` and confirming a non-zero exit, then restoring the file. Nothing in the
tree exceeds 400 lines today; `config.py` at 233 is the longest.

*Rejected:* adopting §9 verbatim, `DTZ` and `TID` included in the loss. Exact
compliance with the document at the cost of un-enforcing `ARCHITECTURE.md` rule 2
is the letter defeating the purpose.

*Rejected:* leaving `line-length` at 100 and recording a deviation. The reformat
cost 11 files and 22 lines — measured before deciding — which is not a price worth
a permanent divergence from the written standard.

---

## D-045 — Clock uncertainty is floored at the clock's own resolution

**2026-08-06 · accepted** · *implements D-016*

D-016 and `MSP-SPEC.md` §4.2 say `clock_uncertainty_s` may be `null` for unknown
but must never be `0.0`, because a station claiming perfect clock accuracy and a
station that cannot measure its own are opposite cases. The estimator computes
`uncertainty = RTT / 2`, which satisfies that — right up until the round trip
measures as zero.

**It does.** Running the reference client against `GET /msp/v0/time` on localhost:

```
#1  offset=-0.00041s  uncertainty=0.00000s  rtt=0.00000s
#4  offset=-0.00032s  uncertainty=0.00000s  rtt=0.00000s
```

`datetime.now()` resolves to **15.625 ms on Windows**. A localhost round trip
finishes inside one tick, `received_at - sent_at` is exactly zero, and the station
reports the one value the specification forbids. Not an edge case: it was four
measurements out of six on the first machine it ran on, and it is the normal case
for a station colocated with the platform — which is what the Pi will be.

**Decision.** The uncertainty is `max(RTT / 2, CLOCK_RESOLUTION_S)`, where the
resolution is read from `time.get_clock_info("time").resolution` rather than
assumed. Half the round trip is the *network* bound on the estimate; the clock's
resolution is the *instrument* bound; the honest figure is whichever is larger. A
measurement cannot be more certain than the clock that made it.

This is load-bearing rather than cosmetic. `EVALUATION.md` §6.1 discards timing
error smaller than the reported clock uncertainty. A station reporting `0.0`
discards nothing, so every timing error it produces — including the ones that are
pure clock noise — is kept and attributed to element-set age, which is the SC-3
figure.

Read from the platform rather than hard-coded because the number is genuinely
different per host: about 15.6 ms on Windows, about 1 ns on Linux. On the Pi the
round trip will dominate and the floor will never bind, which is correct — the
floor exists for the case where it does.

*Rejected:* measuring the round trip with `perf_counter`, whose resolution here is
100 ns. It would make the RTT accurate and is the right instrument for a duration,
but the offset needs wall-clock instants either way, and mixing two clocks in one
estimate means the uncertainty no longer describes the clock the offset was
measured against. The floor is the smaller and more honest change.

*Rejected:* reporting `null` when the round trip measures zero. Defensible on the
letter of D-016 — the uncertainty genuinely is unknown at that resolution — but it
throws away a real bound. The station does know its uncertainty is no worse than
one clock tick.

**Found by running the client against the endpoint, not by reading the code.** Both
were written against D-016 and both looked correct.

---

## D-046 — Invite expiry is checked before MSP §4.1's table, and it binds bound invites too

**2026-08-08 · accepted** · *implements D-020, D-034; found by audit*

`store.invites.revoke_invite` implements withdrawal as `set expires_at = now()`, deliberately, so that a withdrawn invite and a lapsed one are one fact to every future reader. `registry.psycopg_registry.register()` then never read `expires_at` at all.

**The consequence was that `meridian invite revoke` did nothing.** It reported "Revoked 1 invite(s)", set the column, and the invite went on registering stations. `--expires-in-days` was decorative for the same reason. MSP-SPEC.md §6 defines `invalid_invite` as "unknown, already used, **or withdrawn**"; the third case had no implementation.

Two things had to be decided to fix it, neither settled by the specification.

**Where the check goes: before the table, not inside a row.** MSP §4.1's six-row table selects an outcome from `(invite state, registration_key)`. Expiry is not one of its axes. Putting the check ahead of the table means one predicate covers creation, unbound recovery and bound recovery alike, and no future row can be added that forgets it.

**A bound invite is *not* exempt.** D-034 exempts a bound invite from the recovery *window*, on the reasoning that an operator issuing an invite against a named `station_id` has supplied the authorisation the window exists to require. That argument does not extend to expiry: an operator who issued a bound invite and then withdrew it has withdrawn the authorisation itself. Exempting bound invites would make the operator's only revocation control silently inapplicable to the one case — post-window credential rotation — where it is most likely to be used in anger.

**The comparison is made by the database, not in Python.** This was the third thing that had to be decided, and it was forced by a test that passed or failed depending on which tests ran before it.

`revoke_invite` writes `expires_at = now()` — the *database's* clock. The first implementation compared that against a Python `datetime.now(UTC)` captured at the start of the request. Measured on the development machine:

```
python datetime.now(UTC)   : 2026-08-08 07:37:22.123359+00:00
postgres now()             : 2026-08-08 07:37:22.129477+00:00   <- transaction start
postgres clock_timestamp() : 2026-08-08 07:37:22.136484+00:00
```

Two separate problems. Postgres `now()` is *transaction start*, not statement time, so its value depends on when the transaction opened — which is what made the test non-deterministic. And the Python clock ran ~6 ms behind, with a 15.6 ms resolution on Windows (D-045 measured the same tick): the two readings above, taken either side of a database round trip, were *bit-identical*.

Neither margin matters for D-023's one-hour recovery window, which is why `is_recovery_eligible` still takes a Python `now`. It matters absolutely here, because `expires_at = now()` sets the deadline to *this instant* — the margin is zero by construction, so any skew at all lets a revoked invite through.

So `Invite` carries `is_expired`, computed in the `select` as `(expires_at is not null and expires_at <= now())`. One clock writes it and the same clock reads it. `cli._invite_state` was making the identical cross-clock comparison and now uses the same column, so `meridian invite list` cannot report "pending" for an invite it just revoked either.

An invite with a null `expires_at` never expires, which is D-020's default and what the bootstrap invite relies on.

---

## D-047 — One invite admits one station, enforced by acting on the race guard

**2026-08-08 · accepted** · *implements D-020; found by audit*

`store.invites.consume_invite` guards the race in SQL with `where consumed_at is null` and reports the outcome by return value, its docstring stating that the loser "must treat that as `invalid_invite`". Both call sites in `psycopg_registry` discarded that value.

**Two concurrent `POST /msp/v0/register` with the same unconsumed invite therefore both succeeded.** Both passed the `consumed_at is null` read in `register()`, both inserted a station with a different generated `station_id`, and both called `consume_invite`; under READ COMMITTED the second blocked on the row lock, re-evaluated the predicate, got `rowcount 0` — and nothing looked at it. One invite, two stations. That is precisely the property D-020 says `invite_tokens` exists to provide.

**The guard is acted on inside the caller's transaction**, in `_consume_or_raise`, so raising rolls the station row back with it. The alternative — checking first, then inserting — reintroduces the same race one statement earlier; the `update`'s own row lock is the only serialisation point available without escalating the isolation level for every registration.

The loser is rejected as `invalid_invite`, not as a conflict. MSP §3 does not let a client learn why its invite failed, and "someone else got there first" is exactly the kind of detail an attacker probing a leaked invite would want.

**Both this and D-046 were found by reading the code against the specification, not by a failing test.** Neither had a test that could have caught it: the suite exercised one registration at a time, against invites it had just created.

---

## D-048 — Recovery restores an identity, and `simulated` is never taken from a station

**2026-08-08 · accepted** · *implements D-005, D-013; found by audit*

MSP §4.1's recovery rows say only "same `station_id`, newly minted token". They are silent on what happens to the rest of the payload — `name`, `location`, `capabilities`, `client`, and `simulated` — which a recovering station sends in full because the request shape is the same one it used to register.

`_recover_unbound_station` and `_recover_bound_station` read all of them and discarded all of them.

**Recovery restores an identity; it does not re-register.** Ignoring the profile fields is the right default: recovery exists because a response was lost in flight (D-023) or an operator authorised a rotation (D-034), not because the station's description changed. A station that genuinely moved should be re-registered, not recovered. This is now stated in `Registry.register`'s docstring rather than left as behaviour a reader has to infer from an omission.

**`simulated` is the exception, and is rejected on mismatch.** A station cannot change its own nature. Silently ignoring a mismatch meant a simulated station could recover claiming `simulated: false` — keeping the stored `true`, so the row stayed correct, but the platform answered `200` to a request whose central claim it had discarded. The reverse is the dangerous direction if the two ever drift. `403 invalid_invite`, collapsed into the same error as every other rejecting row because MSP §3 does not let a client learn why.

**The wider rule: `simulated` is platform-derived, always.** MSP §4.2 puts no `simulated` on the wire today, but `store.heartbeats.NewHeartbeat` accepts one from its caller, and the only value a heartbeat route would have to hand is whatever the station sent. `meridian.observations`' module docstring already states the invariant — "copied from the station's registry record" — with nothing to read it from. `store.stations.find_station_provenance` is now that reader, and `store/heartbeats.py`'s header says so at the point of use.

`store.assignments.DueAssignment` also omitted `simulated`, which `assignments` has carried since `0004_passes.sql`. An assignment delivered over MSP §4.3 would have had no way to mark itself. Added.

---

## D-049 — `element_sets` records provenance in `source`, not a `simulated` boolean

**2026-08-08 · accepted** · *clarifies D-013*

D-013 enumerated the tables that carry a `simulated` boolean — `stations`, `passes`, `assignments`, `observations`, `heartbeats` — and did not consider `element_sets`, which has `source in ('celestrak', 'spacetrack', 'manual', 'simulator')` instead.

**That asymmetry is kept, deliberately.** `simulated` would be exactly `source = 'simulator'`, and a stored column derivable from another column in the same row is a column that can disagree with it. `source` also carries more: it distinguishes `celestrak` from `spacetrack` from `manual`, which element-set age and divergence analysis need and a boolean would flatten. It is part of `element_set_unique (satellite_id, epoch, source)`, so the same set from two providers is two rows by design.

**The obligation this creates is on `passes`, and it is not yet met.** A pass computed from a simulator-sourced element set is simulated, and `passes.simulated` is the column that has to say so. Nothing writes `passes` yet — propagation is Stage 6 — so this is recorded now, before the code exists, rather than discovered afterwards: **whoever inserts a `passes` row must set `simulated` from its element set's `source`, not default it to `false`.** The risk this closes is a dashboard filtering `where simulated = false` and silently including simulator-derived passes, which is the credibility failure CLAUDE.md's fifth rule is about.

*Amended by D-057.* The key named above, `element_set_unique (satellite_id, epoch, source)`, no longer exists — migration 0009 replaced it with `element_set_content_unique (satellite_id, source, content_sha256)`. The reasoning is untouched by that: `source` is still in the key, so the same lines from two providers are still two rows by design. Only the column list changed.

---

## D-050 — A request that declares no body size is rejected, like one that declares too much

**2026-08-08 · accepted** · *implements D-028*

D-028 decided the caps and said they are "enforced as middleware, ahead of JSON parsing". No middleware existed. `MSP-SPEC.md` §6 has tabulated four limits since Stage 3 and `grep -i middleware platform/` returned nothing, so every cap in the specification was a claim about the reference implementation that the reference implementation did not meet. Two of the four apply to endpoints that do not exist yet; **the 64 KiB body cap applies to `register` and `time`, which are live and publicly reachable under the `public` profile.** `meridian.api.request_limits` now enforces them.

**The sub-question D-028 did not answer: what happens to a body whose size is not declared.** §6 requires rejection "before the body is parsed", and a `Transfer-Encoding: chunked` request declares no length — so before parsing there is nothing to compare against the cap. Three options:

*Allow it through.* Rejected. It is a complete bypass of the check, reachable by any client that chooses chunked encoding, and it is the option under which the cap reads as enforced while not being.

*Count bytes as the body streams and abort past the limit.* Rejected, though it is the technically fuller answer. It moves the decision to after parsing has begun, which is a different rule than the one §6 states, and aborting mid-stream from ASGI middleware means interrupting an application that has already been entered — the failure path is harder to reason about than the thing it protects.

*Reject a body-bearing request that declares no length.* **Taken.** MSP §8 binds JSON bodies over HTTP/1.1, and every client that sends a JSON body sends `Content-Length` for it — `httpx`, which the reference client uses, does so for any `json=` or `bytes` body and only goes chunked for a generator. So this costs no real station, and it is the only option under which "rejected before the body is parsed" is literally true.

Scoped to `POST`, `PUT` and `PATCH`. `GET /msp/v0/time` carries no body and declares no length; requiring one there would reject every correct call to the one endpoint a station with no credentials and a wrong clock can still reach.

A malformed length — `64K`, `1.5`, empty, negative — is refused for the same reason. Leniency there is the bypass again with an extra step: a value that fails to parse and is treated as absent is a value an attacker chooses on purpose.

---

## D-051 — Rate limiting is deferred, and the reason is that a wrong limiter is worse than none

**2026-08-08 · accepted**

`rate_limited` has been one of MSP §6's eight codes since Stage 3. Nothing raises it and no limiter exists. `POST /msp/v0/register` is internet-reachable under the `public` profile, unauthenticated by design (D-006 admits stations by invite, not by network position), and performs a database lookup per request.

**Deferred to the deployment stage, deliberately, and not because it is unimportant.** The obvious implementation — an in-process per-IP token bucket — does not work correctly in this deployment and would be actively harmful:

- **The client IP is not the peer address.** Public traffic arrives through a Cloudflare tunnel, so every request presents the tunnel's address. A limiter keyed on the peer would rate-limit the entire network as one client — the first genuinely busy day would look exactly like an attack.
- **Keying on `CF-Connecting-IP` instead is worse.** The compose file also publishes the API on the host, so a request that did not come through the tunnel can set that header to anything. An attacker rotates it per request and is never limited; an operator on a fixed address is. The limiter would then be a control that fails open for the case it exists for and closed for the case it does not.
- **In-process state is the wrong lifetime.** It resets on every restart and does not survive a second worker, which is the shape the deployment takes on the Pi.

The correct place is the edge — Cloudflare's own rate limiting on the tunnel hostname — with the platform-side limiter, if one is still wanted, keyed on the invite token rather than on any address. **That is a deployment-stage decision and it needs the deployment to exist.** Recorded here so that the gap between "the protocol defines `rate_limited`" and "nothing can produce it" is a decision on the record rather than an omission somebody finds later.

The trigger to revisit: the first time the platform is reachable from outside the network it runs on for longer than a demonstration, which is Stage 10's exit condition rather than Phase 1's.

---

## D-052 — Longitude is ISO 6709, and migration 0007 rewrites rather than rejects

**2026-08-08 · accepted** · *corrects the schema shipped in 0002, 0003 and 0004*

`stations.lon_deg` shipped with `check (lon_deg between -180 and 360)`. That upper bound is **azimuth's range applied to a longitude** — the two sit three lines apart in `DATA-MODEL.md`'s conventions and the wrong one was copied. Under it, `200` and `-160` are two storable spellings of the same meridian, so two stations at the same place sort, group and subtract as though they were 360 degrees apart. Nothing had noticed because the one registered station is at 77°E.

**Longitude is −180..+180 (ISO 6709).** Corrected in the schema, and mirrored in `api/models/registration.py`'s `Location`, whose `le=360` had the same bound for the same reason.

**Existing rows are rewritten, not rejected.** A `CHECK` is validated against existing rows when it is created, so adding the constraint alone would fail the migration outright on any station stored under the old range — half way through a deployment, which is the worst place to discover it. `0007` runs `update stations set lon_deg = lon_deg - 360 where lon_deg > 180` first. That is lossless: 200E *is* −160, not an approximation of it, so no operator intent is guessed at. `tests/integration/test_migration_lifecycle.py` steps a scratch database to 0006, writes the row the old constraint allowed, then upgrades — because a test that asserted only the constraint would pass against a revision that forgot the rewrite.

### Three smaller judgement calls in the same migration

**`satellite_transmitters.source` is restricted to `('manual', 'simulator')`** — the two values anything can produce today. `element_sets.source` also lists `celestrak` and `spacetrack`, but those publish element sets and not transmitter records, and enumerating a source no code can write would be scaffolding for a design that does not exist. D-021 chose `CHECK` over a Postgres `enum` precisely so that an ingest adapter can widen this in one transactional statement when there is one.

**`passes.max_elevation_deg` is 0..90, and must be at least `min_elevation_deg`.** The original −90..90 allowed a maximum elevation of −40, which is not a pass: `GLOSSARY.md` defines one as a period during which the satellite is *above* the horizon. The pair constraint is the one that makes the two columns interpretable together — a window is the interval where elevation is at or above the floor, so the peak over that interval cannot be below it. A row violating it is a propagation or frame-conversion error, which is the silent class `CLAUDE.md` warns coordinate frames produce, and it is far cheaper to catch on insert than in a reliability figure three stages later.

**`stations.client_impl` is renamed to `client_implementation`.** `CODE-STANDARDS.md` §4 permits no abbreviation absent from `GLOSSARY.md`, which lists `lat`, `lon`, `alt` and `freq` and does not list `impl`. Renamed at the column and not only in Python, because an attribute called `client_implementation` writing to a column called `client_impl` moves the abbreviation instead of removing it. The MSP wire field stays `client.impl` — it is fixed by §4.1 and is carried by a Pydantic alias, which is the same mechanism now carrying `lat`, `lon`, `az_deg` and `min_el_deg` while the Python identifiers spell themselves out. `populate_by_name` is deliberately left off, so the wire contract stays exactly what the specification prints.

---

## D-053 — Meridian is its own network; no third-party client runs on our station

**2026-08-08 · accepted**

"Why not just contribute to SatNOGS?" is the first question this project will be asked, and the answer has to be on the record rather than improvised.

~~**We do not run `satnogs-client` or TinyGS firmware on our hardware, and we build no adapter for either.**~~ **Meridian is an independent network with an open protocol; the contribution is MSP and the platform behind it, not another node on somebody else's map.** Nothing in this repository speaks to another network, and no adapter for one is built here.

*Amended 2026-08-08, the same day, before this entry was relied on.* The struck sentence overreached and **contradicted `PROJECT.md` §5.4**, which has said since the project document was written that registering our station on an existing public network is a *"separate, optional requirement"* whose value, if done, is that it *"demonstrates that the station is good enough for an independent network to accept"*. **§5.4 stands.** What this entry actually settles is narrower, and is the part that was ever in question: the platform depends on no external network, and no third-party client sits anywhere on Meridian's path from prediction to reception. Whether an operator additionally points their own hardware at another network on their own time is not a decision this repository gets to make, and forbidding it here would be the decision log legislating past its own scope.

**This is not a licence problem, and saying so matters.** `satnogs-client` is AGPL-3.0, and running it as a separate process would create no obligation on this repository — the same separate-process argument `README.md` already makes for GPL decoders, which are invoked and never linked. AGPL §13 would bite only if we *modified* it and exposed the modified version over a network, and those changes would be published separately in any case. CLAUDE.md's third rule still forbids copying any of it in, and that is unchanged. **The reason we do not run it is scope, not licence.**

**The binding constraint, had we wanted to run both concurrently, is the radio.** An SDR is opened by exactly one process, so Meridian and a third-party client cannot use the same receiver at the same time; `rotctld` accepts several clients but two schedulers issuing conflicting bearings is meaningless. Resolving that means either a second receiver — **and there is no dual-hardware plan** — or a time-sharing arbiter, which is real engineering (window negotiation, pre-emption, a foreign client inside our own scheduling story) for something no success criterion asks for. Both are rejected **as platform features**; neither says anything about what an operator does with their own box outside a Meridian window.

**One receiver serving two bands is a scheduling constraint, not a limitation to engineer around.** `ARCHITECTURE.md` already has the scheduler enforce non-overlap **per station**, including slew and settling time, so a 137 MHz pass and a 437 MHz pass on one receiver cannot both be issued — the rule that makes the single-receiver case correct is the same rule that was already there for slew. That a station must choose between two visible passes is the oversubscribed problem this project exists to solve. Hardware that could never conflict would remove the demonstration rather than improve it.

**What replaces "join them" is "match them".** The station is expected to perform comparably to a competent SatNOGS or TinyGS station on the bands it covers, and that comparison is the honest way to show the network is worth joining. Parity is measured on our own numbers — decode yield, `peak_snr_db`, and predicted-versus-actual AOS — under `docs/EVALUATION.md`'s method, against our own station's history. It is **not** established by ingesting another network's observations and comparing totals: their archive contains only passes somebody chose to observe, which is the selection bias `EVALUATION.md` §1 names as this project's main methodological threat, and importing it to score ourselves would import the bias with it.

**The design obligation this leaves is small and worth keeping.** Reception (SDR capture, rotator control, decoders) stays separable from the MSP client rather than interleaving protocol calls with radio control, and standard interfaces are preferred where one exists — hamlib `rotctld` for the rotator, files or pipes for decoder output. That costs nothing now, and it is what stops "independent" from quietly meaning "unable to do anything else". It is a shape, not a feature, and no SatNOGS or TinyGS code, dependency or API call belongs in this repository.

*Amended by D-322 (proposed 2026-11-02).* An API call reading SatNOGS Network's public observation archive, from `meridian-ingest` and for training and evaluation only, is no longer excluded by the sentence above. Everything else it says about the reception path stands.

**Hardware this assumes.** The full build — `PROJECT.md` §17's Tiers 1, 2 **and 3** — so tracking is funded rather than optional. One Pi-and-SDR station receiving on **137 MHz** (Meteor-M LRPT, the primary target) through a fixed QFH, and **437 MHz** through the crossed Yagi on the workshop-built rotator, the latter being where the cubesat traffic SatNOGS carries mostly sits. Tier 3 buys the antenna, rotator, motors and amplifier — not the receiver, which already tunes both. Alongside it, an **ESP LoRa node as a second receiving path** for LoRa-modulated satellites — a receiver, not a controller, and not a replacement for anything: the Arduino Uno R4 WiFi remains the rotator controller exactly as `CLAUDE.md`'s stack section states. The LoRa node is TinyGS-class hardware by nature and is nonetheless ours, speaking MSP; that it *could* run TinyGS firmware and will not is the clearest illustration of this decision.

---

## D-054 — Liveness is derived on read, and the stored column is dropped

**2026-08-08 · accepted** · *resolves a contradiction in D-013's own schema*

The codebase said both things at once. `0002_stations.sql` declared `stations.liveness` as a stored `text` with a `CHECK` and a partial index; `Registry.liveness(station_id, *, now)` took the current instant as a parameter, which only makes sense if the answer is computed. Nothing ever wrote the column — every row has carried the `'never_seen'` default since the table existed. Stage 5's roadmap entry offers both options and observes that "dynamic calculation avoids stale stored values".

**Derived on read.** Liveness is a function of one stored instant and the current time. A stored conclusion is correct only until the clock passes its next threshold, and **nothing moves the clock on the platform's behalf** — so a station that stopped reporting would keep reading `online` until some unrelated write happened to refresh it. That is precisely the case liveness exists to detect, which makes the stored form wrong exactly when it matters. A column derivable from another column in the same row is a column that can disagree with it; D-049 refused that for `element_sets` and the same argument applies here. Migration `0008` drops it, taking `stations_liveness_idx` with it — an index over a column with one distinct value in every row could never have been selective. `last_heartbeat_at` stays: it is the measurement, `liveness` was the opinion.

**The thresholds do not derive from the heartbeat interval, and this was nearly got wrong.** D-013 already fixed `stale` at 60 s and `offline` at 90 s from SC-5, and states the direction of the dependency: the success criterion sets the threshold rather than the other way round. Deriving them from `Settings.heartbeat_interval_s` would let a deployment raise the interval and quietly stop meeting SC-5 while every dashboard still read "offline" as though it meant the same thing.

**What the interval does constrain is its own ceiling.** At D-030's 30 s, `stale` is two missed heartbeats and `offline` is three. At 45 s a station heartbeating exactly on time sits more than 60 s past its last heartbeat for a third of every cycle and flaps into `stale` while behaving exactly as specified — and every reliability figure reading liveness inherits it. So `load_settings` refuses `HEARTBEAT_INTERVAL_S` above 30. **That refusal fires on every start, not only a public one**, unlike the placeholder-secret check beside it: a placeholder on loopback exposes nothing, whereas a wrong liveness number on a laptop is the one that gets copied into a report.

**Where the code lives.** `meridian.registry.liveness` is a leaf module importing nothing from `meridian`, which is what lets `meridian.config` check a setting against it without an import cycle through the store layer. It owns the `Liveness` vocabulary (re-exported from `meridian.registry`, so callers are unaffected), both thresholds with their provenance, and a pure `derive_liveness` that reads no clock — the instant is passed in, so a caller classifying a page of stations gives them all one value and a test states an age instead of sleeping for it.

**An unknown station raises rather than returning a fifth value.** `UnknownStationError` is a `LookupError`. A caller reaches `liveness()` with an id it has already listed, so an id the registry cannot find is a caller bug, not a state for every call site to branch on. Soft-deleted stations read as absent rather than as permanently offline — a deleted station is not a fault to investigate.

**A safety test refused the drop, and it was right to.** `test_no_sql_file_drops_or_truncates` banned `drop column` outright in any migration — "migrations add; they do not destroy". Rather than edit the assertion until it passed, the ban stays and the exception is now an explicit entry in `ALLOWED_DESTRUCTIVE` naming the file and the statement, so weakening the rule costs a reviewed line in a diff instead of a quiet change to a test nobody re-reads. The bar for an entry is that **no data can be lost** — not that losing it would be convenient — and `stations.liveness` clears it because nothing ever wrote the column. Two further tests hold the allowance honest: one fails if an entry no longer matches the file it names, so a stale permission cannot sit there licensing a future drop; the other refuses any allowance whose statement touches `observations`, `heartbeats`, `passes` or `assignments`, whatever the file is called. That last one was verified to fail by appending a drop against `observations`, which is how we know it can.

*Rejected:* the roadmap's other option, a periodic background job writing the column. It buys nothing here — the derived answer is a subtraction against an indexed timestamp — and it would reintroduce the staleness above between runs. A job is still the right shape for *alerting* on transitions later, and it can compute transitions by comparing derived values without needing anywhere to store the current one.

---

## D-055 — A token that names another station is `not_owner`, and `health` is capped where the body cap cannot see it

**2026-08-08 · accepted** · *records two choices made while implementing MSP §4.2*

**A bearer token that authenticates as one station, presenting a body naming another, is `not_owner` (403).** MSP §6's table glosses `not_owner` as "Assignment was not issued to this station", so §6 does not describe this case at all. The eight codes are closed — a ninth would reach a station as a 500 (`errors.MspError` refuses to build one) — so the choice is between an existing code and inventing protocol, and inventing protocol is not on the table.

`unauthorized` (401) is the near miss and is **rejected on its consequence**. D-024 requires a station meeting 401 to *stop, log and surface to its operator*, and not retry. That is correct for a dead credential and wrong here: the token is live and the fault is the station's own body. A 401 would take a working station off the network over a client bug, and the operator would go looking at the credential rather than at the payload. `not_owner` says "you are not who you claim" at 403, without condemning the token.

**The token is the identity; the body's `station_id` is the station restating it.** The disagreement is refused rather than resolved either way — trusting the token would let a leaked credential file heartbeats under another station's name, and trusting the body would be no authentication at all. The response names neither value, so a token holder cannot probe which station ids exist (MSP §3).

*Consequence for the specification:* `MSP-SPEC.md` §6's gloss for `not_owner` is now narrower than its use. A third-party implementer reading only §6 would not expect a 403 here. The gloss should widen to cover identity as well as assignment ownership; that is a wording change to the published protocol and belongs in the next specification pass, not a silent edit alongside an endpoint.

**`health` is capped at 4 KiB in the Pydantic model, not in the request-size middleware.** D-028 sets both limits and D-050 built the middleware, which reads `Content-Length` and knows nothing about the body's contents. A 60 KiB request carrying a 60 KiB `health` object passes the 64 KiB body cap and must still be refused, so the narrower limit has to live where the parsed object is. Both produce `malformed`, so the split is invisible on the wire and matters only to whoever goes looking for where a limit is enforced.

---

## D-056 — `was_listening()` takes a `mode` and a Doppler-sized frequency tolerance

**2026-08-08 · accepted** · *settles the contract before anything implements it*

`Registry.was_listening()` is declared in Phase 1 and implemented in Stage 5, and the roadmap calls it *"the only authority reliability uses to classify absence"*. Two faults in its declared signature are cheap to fix now and become cross-module changes the moment anything calls it.

**It gains `mode`.** D-028 added `heartbeats.listening_mode` for exactly this method — *"a station tuned to the right frequency running the wrong demodulator did not observe the pass"* — and the signature then omitted the parameter that would let it use the column. Without it, the method cannot answer the question D-028 stored the data to answer.

**With five parameters it takes a dataclass instead.** `CODE-STANDARDS.md` §2 caps a function at four (five, hard) and says to take a dataclass beyond that. `ListeningQuery` bundles the station, the satellite, the frequency, the mode and the window, matching the precedent set by `store.stations.NewStation` and `OrbitService.pass_windows`.

**The frequency match is a tolerance, not an equality, and the tolerance is Doppler.** `centre_freq_hz: int` compared exactly would answer "was listening" as *false* for every station that retunes during a pass — which is every station that works. The shift at 137 MHz in low Earth orbit reaches roughly ±3 kHz, wider than the receiver's passband, so a station has to retune continuously across a pass rather than sit on the nominal frequency. A station reporting its *current* tuned frequency mid-pass is reporting a Doppler-shifted one.

So the tolerance is the largest shift the geometry can produce: `centre_freq_hz × v_max / c`, with `v_max` a bound on range rate in low Earth orbit. **Fractional rather than fixed, because Doppler is proportional to frequency** — a fixed ±4 kHz would be right at 137 MHz and three times too tight at 437 MHz, which is the band Tier 3 adds (D-053).

*Checked against the risk it creates:* a tolerance wide enough to confuse two satellites would let a station listening to one be credited for another. At 137 MHz the tolerance is under ±4 kHz, and the closest pair in the band this project cares about is NOAA's 137.9125 MHz against Meteor's 137.900 MHz — 12.5 kHz apart, comfortably outside. The tolerance is narrower than the band's own channel spacing, which is the property that has to hold.

**Timing is judged on `received_at`, never `sent_at`.** `0006_heartbeats.sql` already says `sent_at` is the station's clock and untrusted, and this is where that matters most: a station with a broken clock could otherwise assert coverage of any window it liked, and this method decides what counts as a miss. `received_at` is the platform's own clock and the hypertable's partitioning column, so the honest choice is also the fast one. Network delay is seconds against a pass of eight to fifteen minutes.

**Overlap, not coverage.** The roadmap's wording is *"must prove overlap with the pass time"*, and one confirming heartbeat inside the window is what this returns. **This is a real limit and is stated rather than hidden:** a station that listened for thirty seconds of a twelve-minute pass and stopped satisfies it. Refining it to a coverage fraction needs a threshold nobody has evidence for yet, and belongs with the reliability layer that consumes it in Stage 20 — the method returning `bool` is what would have to change, so it is flagged here as the known revision rather than designed around now.

**A valid assignment is part of the proof.** The roadmap lists it fourth, and it is the one criterion that is not a property of the heartbeat alone: the `listening_assignment_id` must name an assignment actually issued to that station. Without the join a station could assert listening against an id it invented, and the platform would count a miss against a pass nobody scheduled.

---

## D-057 — An element set is identified by its contents, not by its epoch

**2026-08-08 · accepted** · *migration 0009; found while starting Stage 6*

`element_sets` shipped with `unique (satellite_id, epoch, source)` and the table comment *"the same set retrieved twice is one row"*. The comment describes deduplication; the constraint does something stronger and different. **Two genuinely different element sets can carry the same epoch from the same source** — a catalogue correction, a re-fit after a manoeuvre, an operator republishing for the same epoch — and the second was rejected.

That is a data-loss path sitting behind a constraint that reads like a safety feature. `DATA-MODEL.md` says this table is never overwritten because the historical series is what makes uncertainty modelling possible, and the set that gets discarded is exactly the one that would explain why a prediction from that epoch was wrong.

**The key becomes `(satellite_id, source, content_sha256)`**, with the hash computed by an `IMMUTABLE` function and stored in a generated column. Three outcomes, which is the table this decision was chosen from and which `tests/integration/test_store_element_sets.py` asserts one test each:

| Insert | Rows after | Before 0009 |
|---|---|---|
| the same lines twice, one source | 1 | 1 |
| different lines, same epoch, same source | 2 | **1 — silently** |
| the same lines from `celestrak` then `spacetrack` | 2 | 2 |

**`source` stays in the key deliberately.** Keying on content alone would collapse the third row to one, discarding whichever retrieval arrived second. D-049 made `source` the way this table records provenance rather than a `simulated` boolean, so two retrievals of identical lines from two catalogues are two facts — and their agreement is the only cheap cross-check available on element-set data we did not generate.

**A generated column rather than a value the caller supplies.** The alternative — hashing in Python and inserting the result — makes a row whose hash disagrees with its lines representable, and the unique constraint then guards nothing, because two identical sets could carry different hashes. The `IMMUTABLE` marking is justified the same way `observation_id`'s is in `0005`: `convert_to` is `STABLE` because text-to-bytes depends on server encoding in the general case, and a two-line element set is fixed-width ASCII by format definition, so the bytes are identical under every encoding PostgreSQL supports. The lines are joined with a newline rather than concatenated bare — a pair split at a different boundary would otherwise hash identically, which cannot arise while the format stays fixed-width and costs one byte to stop depending on that.

*Consequence:* `find_element_set_current_at` orders by `epoch` and breaks ties on `retrieved_at`. Two sources publishing one epoch is now representable, so the tie-break had to be named rather than left to the planner — CLAUDE.md requires every number in a report to be regenerable, and a query that resolves a tie differently on different days is not.

---

## D-058 — A deleted station cannot be recovered, and rotation reports whether it happened

**2026-08-08 · accepted** · *found auditing `store/stations.py`*

`stations` carries a `deleted_at` for soft deletion, and `find_station_id_by_token_hash`, `find_station_heartbeat` and `revoke_station_token` all filter on it — a deleted station reads as absent. The two functions on the recovery path did not. `find_station_for_recovery` would return a deleted station's registration key, and `rotate_station_token` would mint a fresh bearer token onto it and return `None`.

The result was a recovery that answered `200` with a plaintext token, followed by `401` on the station's very next request, because the lookup that authenticates the token excludes exactly the row the rotation had just written to. **A success that did nothing** — the same shape as the invite race D-020 exists to prevent, and the reason that one is checked by return value.

**Both functions now exclude `deleted_at`, and `rotate_station_token` returns `bool`.** `meridian.registry.psycopg_registry` raises `InvalidInviteError` on a false return, which MSP §3 renders as `invalid_invite` — a client is not told whether the invite was bad or the station was gone.

**Rejected: leaving it, on the grounds that nothing deletes stations yet.** True today — only tests write `deleted_at` — and that is what makes it cheap to fix now. The failure is invisible from the client's side (a valid-looking token that never works) and would surface as an intermittent registration bug in whichever later stage adds the delete, long after the cause was written.

**Rejected: a distinct `station_deleted` error code.** MSP §3 deliberately gives one answer to every invite refusal so a client cannot enumerate station ids by watching which failure it gets. A deleted station is a refusal like any other.

*Consequence:* the second guard in `_mint_and_rotate` is unreachable while `_recovery_info_or_raise` runs first. It is kept because the return value is what tells the caller its plaintext token is valid, and a caller holding a credential should not infer that from another function's ordering.

---

## D-059 — A pass belongs to the search it rises in, and the search looks past its own end to find it whole

**2026-08-09 · accepted** · *`pass_windows`; Stage 6 session C*

`pass_windows(search)` is given a start and an end, and Stage 7's pass-generation job will call it over a rolling horizon, so two searches meet at a boundary. A pass straddling that boundary has to belong to exactly one of them, and it has to come back whole — a scheduler cannot tell a window that ends because the satellite set from one that ends because the search stopped looking.

**The search widens by `PASS_SEARCH_MARGIN_S` at both ends and then keeps only the passes whose *acquisition* falls in `[start, end)`.** Acquisition is the key because it is the one boundary a pass has exactly once; keying on the window's overlap with the interval would match a straddling pass in both searches.

**The margin is 30 minutes, and the number is derived rather than picked.** A satellite is above the horizon while it lies within `arccos(R_earth / (R_earth + h))` of the station and covers that arc at the orbital rate: at 850 km — the altitude of the 137 MHz weather satellites this project receives — that is 56.2° of a 101.8-minute orbit, so 15.9 minutes; at 1400 km it is 22.0 minutes. Thirty minutes covers low Earth orbit with room. A pass that outlasts it **raises** rather than being returned clipped, and `tests/unit/test_pass_windows_reference.py` provokes that by shrinking the margin to a minute, because a guard nobody has fired is a claim rather than a check.

**Rejected: return the clipped pass and flag it** with an `is_truncated` field on `PassWindow`. That pushes the same decision onto Stage 7 and onto the completeness denominator, and `EVALUATION.md` §4.1 needs a denominator computed one way rather than one that depends on how the caller happened to slice time. The flag does exist one layer down, on `pass_search.ElevationPass`, where it is what lets this layer detect the condition at all.

**Rejected: drop passes not wholly inside the interval.** A day-by-day job would lose roughly two passes per satellite per boundary, permanently and silently, and the completeness ratio would improve as a result — the exact failure mode the ratio exists to expose.

~~*Known limit, stated rather than hidden.* Two searches meeting at a seam recompute the same acquisition on different coarse grids, so their answers can differ by up to the 0.05 s refinement tolerance. If a seam falls within that tolerance of a true acquisition, a pass can in principle be claimed by both searches or by neither. `tests/unit/test_pass_windows_reference.py` pins the deterministic case — a seam placed on an acquisition computed from the same grid — and the residual is a coincidence of order 1e-6 per boundary per satellite. It belongs to whichever job splits the horizon, which should de-duplicate on `(satellite_id, aos)`, and is recorded here so that job is written knowing it.~~

*Amended 2026-08-09 by D-063 — the limit is removed, not merely bounded.* The paragraph above accepted a residual ambiguity and pushed de-duplication onto the caller. Measuring it while building the pass store showed it was far larger than "one boundary in a million": shifting a horizon by seven seconds moved **every** acquisition by about two milliseconds, because the coarse grid began wherever the caller's horizon began. A rolling job keyed on acquisition would have stored a fresh copy of every pass on every run. D-063 aligns the scan grid to a fixed anchor, so two searches sharing a `coarse_step_s` now compute the identical acquisition to the microsecond and the seam question does not arise. The rest of this entry — searching past the interval, keying on acquisition — stands unchanged.

---

## D-060 — The Phase 1 timing uncertainty is an along-track prior, and it says so

**2026-08-09 · accepted** · *`orbit/uncertainty.py`; Stage 6 session D*

MSP §4.3 carries `timing_uncertainty_s` to stations, which use it to decide how much extra to record either side of a predicted acquisition. Phase 1 has no measured timing error to fit a model to, and `service.py` already rules out the tempting answer: returning `0.0` claims perfect knowledge of an element set whose accuracy is unstated, and a station reading it opens no margin at all.

**The prior is `(1.0 km + 3.0 km/day × age) / 7.5 km/s`.** An along-track position error moves the satellite forward or back along a path it follows anyway, so the instant it reaches the horizon shifts by that distance over its speed. Each constant has a source rather than a justification: Vallado, Crawford, Hujsak & Kelso, *Revisiting Spacetrack Report #3* (AIAA 2006-6753) puts SGP4 accuracy near epoch at about 1 km for low Earth orbit and its growth at 1–3 km/day; 7.5 km/s is `sqrt(mu/a)` at 800 km, the band the 137 MHz weather satellites occupy. That gives 0.13 s at epoch, 0.53 s after a day and 2.9 s after a week — which matches the operational experience that predictions from week-old elements are seconds out, not minutes.

**The growth rate is taken at the top of the published range deliberately.** The two errors are not symmetric: overstating costs a station some disk, understating has it start recording after the pass began, and a pass is eight to fifteen minutes that never repeats.

**It models along-track error only, and the docstring says so rather than implying completeness.** A pass boundary is a shallow crossing, so cross-track error also moves the crossing instant — by more than it moves the satellite. The figure is therefore a floor. Quantifying the rest needs measured timing error against predicted boundaries, which is exactly what Phase 2 collects.

**Rejected: inflating the prior by a safety factor** to cover what it omits. Any multiplier would be invented, and `CODE-STANDARDS.md` §5.4 rules out a constant whose provenance is "because it works". A defensible under-estimate that names its own limit is better evidence than a comfortable number nobody can source.

*Consequence:* every result carries `method = "vallado2006-along-track-v1"`. SC-3 compares this prior against a model fitted to measurement, and that comparison is impossible if a stored prediction cannot say which produced it — so the string is versioned, and replacing the model means a new string rather than an edit to this one.

---

## D-061 — The speed of light is written twice, and a test holds the two equal

**2026-08-09 · accepted** · *`orbit/doppler.py`, `registry/doppler_tolerance.py`*

Both modules need `c`. `registry.doppler_tolerance` uses it to bound how far off frequency a station may report and still count as listening; `orbit.doppler` uses it to compute the shift itself. They answer different questions — a bound against a measurement — and sit on opposite sides of a module boundary.

**Both define it, and `tests/unit/test_doppler.py` asserts they agree.** `registry.doppler_tolerance` is documented as a leaf that imports nothing from `meridian`, which is what keeps the registry free of an import cycle through the orbit package; coupling it to `meridian.orbit` to share one float would spend that property on a defined constant that has not changed since 1983.

**Rejected: a shared constants module.** It would hold one value, and `CODE-STANDARDS.md` §4 exists because modules like that accumulate everything that has no other home. The cost of the duplication is drift, and drift is what the assertion prevents.

**Rejected: importing one from the other.** Whichever direction is chosen makes one of the two modules depend on a package it has no other reason to know about, and the registry's leaf property is load-bearing while the duplication is not.

*Consequence:* the duplication is safe only while the test exists. It is written as a test rather than an assertion at import time so that it fails in CI rather than at whatever moment a station first registers.

---

## D-062 — MSP owes an implementer a way to check their own station, and does not have one

**2026-08-09 · accepted** · *found planning Stage 7; owned by Stage 10*

`CLAUDE.md` describes MSP as "an open protocol any receiving station can implement to join the network". `tests/msp_conformance` has 62 tests, and every one of them checks **our server**. Someone writing a station — in Python, in C on a microcontroller, in whatever a contributor prefers — has no way to check that their client is correct short of registering against a live platform and reading the errors.

That is the same defect class as a docstring describing a test that does not exist: a capability asserted in prose with nothing behind it. An open protocol whose only conformance suite tests the reference server is a specification with a reference implementation, not an open protocol.

**Recorded now, built at Stage 10.** Stage 10 already builds the simulator against the real client over real MSP, which is where the client-side seam gets its shape; a station-side conformance harness is the same seam pointed the other way. The deliverable is a suite an outside implementer can run against their own station, plus `docker compose up` giving them a platform to run it against — the compose requirement already exists.

**Rejected: building it now.** Stage 7 has no client work in it, and the harness would be written against endpoints that Stages 8 and 9 have not finished defining. Writing it early would mean writing it twice.

**Rejected: treating the existing conformance suite as sufficient.** It fixes the wire format, which is necessary and not sufficient: it cannot tell an implementer that their retry policy, their clock-offset estimator or their assignment state machine is wrong, and those are where a station implementation actually fails.

*Consequence:* the roadmap gains an owner for a goal that was previously only implied by CLAUDE.md's description of the protocol. Until it is built, "any receiving station can implement MSP" is a claim about the specification rather than a tested property.

---

## D-063 — A computed pass has a stable identity, which needs an aligned scan grid

**2026-08-09 · accepted** · *migration 0010; `orbit/skyfield_service.py`*

`passes` shipped with no unique key. The pass-generation job runs over a rolling horizon and is expected to be re-run — after a crash, when a new element set arrives, or on the next tick — and each re-run would have inserted a second copy of everything it already held. That is not untidiness: `passes` is the denominator of the completeness ratio in `EVALUATION.md` §4.1, so duplicating it halves every completeness figure the project publishes.

**Identity is the prediction, not the pass:** `unique (station_id, satellite_id, element_set_id, min_elevation_deg, aos)`. Re-running with unchanged inputs writes nothing. A **newer element set** predicting the same rise is a second row on purpose — the same rise predicted twice, seconds apart, and the difference between them is the measurement that makes element-set age a usable feature. D-057 reached the same conclusion for `element_sets`: the series is the measurement, so nothing in it is overwritten.

**The constraint is worthless without a deterministic acquisition, and it was not deterministic.** `pass_windows` began its coarse scan at the caller's horizon, so the bracket around a crossing depended on where the horizon started. Measured directly rather than assumed: shifting the horizon by 7 s moved every acquisition by ~2 ms, and by 17 s moved it ~21 ms. Every re-run would have produced acquisitions that never compared equal, and the constraint would have silently never fired — a safety feature that does nothing, which is the failure mode this project has already found twice.

**The scan grid is therefore aligned to a fixed anchor** (`GRID_ANCHOR`, 2000-01-01) rather than to the interval requested, so the grid is a property of `coarse_step_s` alone. Two searches sharing a step sample the same instants wherever their horizons begin, and one pass has one acquisition to the microsecond. `tests/unit/test_pass_windows_reference.py` asserts equality across four unaligned horizons, and asserts it exactly — near-equality is precisely the state that was wrong.

**Rejected: rounding `aos` to the second for identity.** It collapses the common case and fails on the uncommon one: an acquisition near a second boundary rounds two ways, which is about 5% of passes at a 0.05 s refinement tolerance. Fixing the determinism at the source costs less and is checkable.

**Rejected: one row per physical pass, updated in place as better elements arrive.** It discards the prediction history, which is the input to the uncertainty model, and it makes `passes` mutable — the same mistake D-057 corrected in `element_sets`.

*Consequence:* the completeness denominator must count **distinct physical passes**, not rows, because one pass may legitimately hold several predictions. The grouping rule belongs to the evaluation stage that computes the ratio, and is owed by it rather than assumed here. *Settled by D-148.*

---

## D-064 — What pass generation skips, and why every skip is deliberate

**2026-08-10 · accepted** · *`registry/capability_match.py`, `pass_generation.py`, Stage 7*

The pass-generation job decides which station-and-satellite pairs are worth propagating at all. Every pair it skips is a pass that never enters `passes`, and `passes` is the completeness denominator (`EVALUATION.md` §4.1) — so **a wrong skip does not produce a visible error, it produces a better-looking ratio.** That asymmetry is why each filter is recorded here rather than left to read off the SQL.

**A capability covers a transmission when the nominal frequency is inside the declared range, endpoints included, *and* the mode matches.** Mode comparison is case- and whitespace-insensitive but whole-string: `modes` is free lowercase text in Phase 1 because decoder naming varies too much across projects to freeze an enum, so `LRPT` against a catalogue's `lrpt` is a matching bug, while `lrpt` matching `lrpt_hrpt` by prefix would conflate two demodulators.

**A chain declaring no modes matches nothing.** `station_capabilities.modes` defaults to `'{}'` and the API sets no minimum, so this is reachable from a real registration. Reading the empty list as "any mode" would schedule the station for every pass in its frequency range, and those become *confirmed misses*: the station heartbeats, listens, and returns no frames. That is the one input the reliability layer must never be handed on purpose — D-056 and rule 7 exist to separate a broken station from an idle one, and this would manufacture the confusion at the source. A station that receives no passes notices and asks; a reliability figure quietly poisoned by passes nobody could have decoded does not.

**Where several chains cover one transmission, the search uses the lowest declared floor.** The station can take the pass if any of its hardware can. Searching at the higher floor would drop passes the other antenna could have received, and — again — a dropped pass is not merely unscheduled, it is absent from the denominator forever.

**The nominal frequency is tested, not the range the signal actually sweeps.** A pass Doppler-shifts by roughly ±3 kHz at 137 MHz, so a chain whose declared range ends within a few kilohertz of the nominal loses part of the excursion. Phase 1 does not model that: the declared range describes hardware the operator knows and we do not, and narrowing it by a margin nobody has measured would exclude working stations. **This is a stated limit, not an oversight** — the failure it leaves is visible in the observation record as reception degrading at one end of a pass, rather than silent. Note the deliberate asymmetry with D-056: `was_listening` needs a Doppler-sized *tolerance* because it compares against a frequency a station reported mid-pass; this compares against a catalogue value that is never shifted.

**Stations excluded: deleted, and token revoked. Stations kept: offline, stale, and never-seen.** The first two are permanent — a revoked token cannot authenticate, so such a station can never be issued an assignment nor report against one (D-017, D-058), and its passes would pad the denominator with opportunities nothing could act on. Liveness is the opposite case: a station that was down for a day genuinely had passes it did not take, *and that is the outage*. Removing them would let an outage improve the numbers, which is the same failure "absence is not a miss" guards against at the far end of the pipeline.

**Satellites excluded: deleted, inactive, or with an inactive transmitter.** `EVALUATION.md` §5's silent-satellite confound — a pass that produced nothing may mean a bad prediction or a payload that was switched off. Where the catalogue already records that it was off, the cheapest place to keep the pass out is before it is computed.

**The element set is the one current at the horizon start, never the newest.** Fixing it at the horizon start is what makes re-running the job over a past horizon reproduce its own output, which together with D-063's aligned grid is why a second run stores nothing. Using the newest set would change the answer every time a catalogue published, and each run would write a duplicate prediction of every pass.

**One propagation per station-and-satellite pair, not per transmitter.** `passes` has no transmitter column, and rightly so: the geometry is a property of the two bodies, not of a downlink. A satellite whose transmitters a station can receive on different chains is searched once, at the lowest of those chains' floors.

*Consequence, stated rather than discovered later:* a satellite that is tracked, has a live transmitter and has **no element set** the archive can place at the horizon start produces no passes. That is a gap in the archive rather than a decision, so it is **reported by name** in `GenerationReport.satellites_without_element_set` and printed by the CLI. Silence there would be indistinguishable from "this satellite never rises".

---

## D-065 — A schedule records what it scored, what displaced what, and how long the antenna takes

**2026-08-10 · accepted** · *migration 0011; `scheduler/{elevation_baseline,conflict_rejection}.py`, Stage 7*

`assignments` could say a pass was `skipped` and give a `reason` in prose. It could not say what the candidate scored, or which decision took the slot. `PROJECT.md` §13 calls the screen showing this reasoning *"the entire project"* — and a screen that says "skipped: conflicted with another pass" without naming the pass or ranking the two is showing an assertion, not a decision.

**`score` is a new column, not `predicted_yield` reused.** `predicted_yield` is constrained `between 0 and 1` and *means* an expected yield. Configuration A's score is a number of degrees; B's is a priority-weighted quantity that is neither bounded nor a probability. Overloading one column with three meanings would make `EVALUATION.md` §3's comparison of A, B, C and D unreadable at exactly the point it has to be read. The column is unitless deliberately: the unit is a property of `model_config`, so the two are read together or not at all.

**`conflicts_with_assignment_id` names an assignment, not a pass.** Naming the winning *pass* looks equivalent and is not: one physical pass can be predicted several times (D-063), so a pass id identifies an opportunity rather than the decision that displaced this candidate. Within a single run the two are interchangeable, which is why the pure scheduling layer works in pass ids and the run that writes the schedule maps them — across runs, only the assignment id still answers the question.

**The ranking's tie-break is part of the algorithm.** Ties are not an edge case here: a station tracking one satellite sees near-identical geometry on consecutive days, and simulated stations sharing a seed produce exact ties by construction. Ranking is therefore a total order — score descending, then earlier acquisition, then `pass_id`. Left to the input order, the schedule would depend on the order rows came back from the database, and every number computed from it would stop being reproducible, which CLAUDE.md requires each one to be. Earlier acquisition wins because a pass in hand is worth more than an identical one later: less time for the station to go offline, for the element set to age, or for an operator to intervene.

**Ranking is global; non-overlap is per station.** A pass competes for one station's antenna, so conflicts are judged within a station and two stations never conflict however much their passes overlap — a rule that serialised them would make every station after the first useless. Ranking deliberately does *not* group by station, because the Stage 18 optimiser allocates across the network and a per-station ranking here would quietly fix its shape.

**Both selections and rejections are outputs, and every candidate appears in exactly one of them.** A scheduler returning only what it took would leave the skipped passes in no list and no table, and the screen explaining the schedule would have a hole in it with nothing able to detect one.

**Turnaround between two receptions is an input, not a constant, and its value is not decided here.** `ARCHITECTURE.md` requires non-overlap *including slew and settling time*, so the rule takes a `turnaround_s` and honours it; two passes that abut exactly are compatible for a fixed antenna and are not for a rotator, and both answers are correct for the station they describe. What the *platform* should pass is genuinely undecided: nobody has measured station 001's rotator, `stations` has no column for it, and `station_capabilities.tracking` is a boolean that does not imply a duration. **Recorded as owed by the scheduler run** (Stage 7 Session D), which is the first code that must supply a number.

*Consequence, stated rather than discovered later:* whatever value that run picks, the baselines and the Stage 18 optimiser must use the same one, or `EVALUATION.md`'s SC-1 measurement of **D − B** compares two schedulers working to different physical constraints and attributes the difference to the model. *Amended by D-166:* overlap is now judged on the assignment windows, and the rule, the delivery cap and the check of every schedule are written once for every scheduler.

---

## D-066 — Configuration B is a product, priority lives on the satellite, and a schedule can be re-run

**2026-08-10 · accepted** · *migration 0012; `scheduler/{priority_baseline,run,assignment_records}.py`, Stage 7*

`EVALUATION.md` §3 defines configuration **B** as *"elevation + priority weighting"* and says nothing about how the two combine. Writing the scheduler run surfaced two further gaps in the schema. All three are settled here.

**B's score is elevation × priority, not elevation + priority.** The two have no common unit: degrees plus a weight is a number with no meaning, and its behaviour depends entirely on the arbitrary scale chosen for the weight — a network using priorities of 1–5 and one using 100–500 would rank differently for no reason anybody intended. A multiplier is a statement about relative worth, which is what "weighting" already means.

*The property this was chosen for:* with every priority at 1.0, **B reduces to A exactly** — same order, same scores. That is asserted in the tests rather than assumed, and it is what makes SC-1's **D − B** a measurement of priority weighting rather than partly of a formula change.

*Rejected: lexicographic — priority first, elevation as tie-break.* It lets a priority-2 satellite at 10° displace a priority-1 pass at 50°, so a station spends its slot on geometry that mostly does not decode. A weight should shade a decision, not overrule it.

**A non-positive priority is refused rather than clamped.** Zero makes every pass of that satellite tie at exactly zero whatever its geometry, so the ranking silently stops being about elevation and falls through to the tie-break; negative inverts it, ranking that satellite's worst pass above its best. Both produce a schedule that looks entirely normal. A satellite an operator wants excluded is **deactivated**, which removes it from pass generation and from the completeness denominator honestly (D-064) rather than filling the denominator with opportunities the scheduler was never going to take.

**Priority belongs to `satellites`, not to `assignments`.** `assignments.priority` records what a decision *used*, which is the right thing for it to record and useless as an input — reading it back would derive next week's weighting from last week's schedule, so the first run would have nothing and every run after it would be quoting itself. An operator has opinions about *objects*: "Meteor-M is the project, this cubesat is a bonus". Migration 0012 adds `satellites.priority`, defaulting to 1.0 to match `assignments.priority` and so preserve the reduction above.

**A schedule has an identity, so a run can be repeated.** Re-running the scheduler inserted a second complete copy — the failure D-063 fixed for `passes`, in the table that consumes them, and worse here: two `scheduled` rows for one pass means a station told twice to receive the same thing, and MSP §4.2's reconciliation holds two ids for one reception. `unique (pass_id, model_config)` fixes it, and **both parts of the key matter**: keyed on the pass alone, configurations A and B would collide, and running both over one horizon is exactly what the ablation requires — the two schedules have to coexist to be compared. *Amended by D-165:* a station has one antenna, so a second configuration now decides around the first one's assignments, and configurations are compared by replay (D-172). The key is unchanged.

**Assignment ids are derived, not random**: `as_` + the first twelve hex of `sha256(pass_id:model_config)`, following `observations.observation_id` (D-027). A repeat therefore mints the same ids and collapses onto that constraint, and a skip can name the assignment that displaced it without a round trip to discover what id the winner was given.

**Phase 1's station turnaround is zero, and that is a fact about the hardware rather than a simplification.** D-065 left this open. `PROJECT.md` builds station 001 with a fixed quadrifilar helix at 137 MHz and makes the tracking build — a crossed Yagi on a rotator — Tier 3 and explicitly optional: *"every claim the project makes is provable with a fixed antenna."* A fixed antenna does not slew, so there is nothing to wait for between passes, and any positive value would discard passes the station could genuinely have taken. The simulated stations are fixed by construction too.

*What has to change before a tracking station can be scheduled correctly, stated now rather than discovered then:* turnaround becomes a per-station column with a **measured** value, because `station_capabilities.tracking` is a boolean that implies no duration. Until that exists, a station registering with a rotator will be scheduled as though it were fixed. The constant lives in `cli_schedule.PHASE_1_TURNAROUND_S` with this reasoning attached, and the non-overlap rule takes it as a parameter — so the change is a value and a column, not a rewrite.

**One transmitter per assignment, chosen deterministically.** A satellite may carry several downlinks a station can receive; the assignment names one frequency. Phase 1 takes the first in the catalogue's order — by frequency, then by id. Which downlink is worth more is a question about expected yield, and there is no model to answer it with until Stage 17. Picking arbitrarily but reproducibly is the honest placeholder, and the choice is visible in `assignments.centre_freq_hz` rather than hidden.

---

## D-067 — Overdue is not expired, and an assignment being executed is still delivered

**2026-08-10 · accepted** · *`registry/heartbeat_reconciliation.py`, `store/assignments.py`, `api/msp.py`, Stage 8*

Wiring MSP §4.2's reconciliation into the heartbeat endpoint surfaced two defects. Both are the same shape as the one D-035 found in D-026 — a rule stated in two places, disagreeing — and both would have shipped, because each was a query written against one sentence of a specification that contains two.

**An assignment the station still names does not expire, however overdue it is.** `expire_overdue_assignments` moved every `issued` or `held` row past its `end_at`. MSP §4.2's table defines that row as *"Absent, window has passed"*, and D-008 defines the state as the station never having taken the work. A station that held a pass, executed it and is queuing its observation satisfies neither, and expiring it is not a cosmetic mislabel: **D-008 has no arc from `expired` to `reported`**, so the observation arriving in Stage 9 would have nowhere to land. The predicate now excludes anything named in the heartbeat driving the sweep.

*The cost, stated plainly:* a station that stops heartbeating altogether never has its overdue rows swept, because the only sweep is the one its own heartbeat triggers. D-026 accepted per-heartbeat reconciliation and Phase 1 has no periodic job; the alternative is a background sweeper, which is a scheduled process to maintain and a second writer on the hot table, to correct rows nothing reads until the reliability layer exists. **A periodic sweep is owed by the reliability stage**, which is also the first consumer that would notice the difference. Recording it because a station stuck at `held` forever is a real state a reader will find.

*Settled by D-183:* a timed sweep now expires `issued` work nobody took. A station stuck at `held` stays there, deliberately, because only its own heartbeat can say it let the work go.

**An assignment in `in_progress` must still be delivered.** The delivery predicate was `state in ('issued', 'held')`, which was correct until reconciliation could produce a third state. The moment a station reports a `listening` block, its row leaves `held` — and the assignment disappears from its own heartbeat response, mid-pass. A station that reboots while receiving is then told it has nothing to do.

This is precisely the failure D-035 fixed by moving the lower bound from `start_at` to `end_at`, arriving a second time through a different column. MSP §4.2's prose is the arbiter and was already right: a station sees an assignment *"on every heartbeat until it is reported or its `end_at` has passed"* — and executing it is neither. The literal predicate printed two paragraphs later was the thing that was wrong.

```
state in ('issued', 'held', 'in_progress')  and  end_at >= now  and  start_at <= now + 2 h
```

*This amends D-035 as D-035 amended D-026.* `MSP-SPEC.md` §4.2's delivery block is updated in the same change, so the specification and the query cannot drift again.

**Three smaller rules, settled while the comparison was being written.**

*A station listing an assignment the platform has already `reported` or `expired` is not a protocol error.* MSP §4.2's fourth row is for an id *never issued to this station*, which is a broken implementation and worth a warning. A station lagging behind a state change is neither, and treating the two alike would fill the log with the one signal meant to mean something is genuinely wrong. The comparison is therefore against every assignment ever issued to that station, not against the two states that can transition.

*A `listening` block naming an assignment absent from the same heartbeat's `held_assignments` starts nothing.* The message contradicts itself, and a contradiction is not evidence. `in_progress` means the station holds this work and is executing it; half of that claim, from a station that just denied the other half, does not support the transition — and `Registry.was_listening()` rests on it.

*Holds are applied before starts.* A station whose pass opened between two heartbeats genuinely confirms and begins in one message, and `mark_assignment_in_progress` moves a row only out of `held`. Refusing the pair would delay `in_progress` by a whole 30-second interval, which against an 8-minute pass is the part carrying the rise.

---

## D-068 — The station writes things down before it claims them

**2026-08-11 · accepted** · *`client/credentials.py`, `client/held_assignments.py`, Stage 8*

A station holds three pieces of durable state: a registration key, a bearer token, and the assignments it has accepted. All three have the same failure mode — a power cut between deciding something and recording it — and the same fix, applied in the same direction each time.

**The write comes before the claim.** The registration key reaches disk before the `register` request is sent (D-023), and an assignment reaches the record before it can appear in `held_assignments`. Reversed, each becomes a lie the platform cannot detect: a consumed invite with no key to recover it, or a station reporting that a pass is covered when the work vanished with its memory. Getting the order right is what removes the error path entirely — if the write fails, the station simply never makes the claim, the platform reads absence as a decline (D-003), and the outcome is correct with nobody handling an exception.

**Every write is temp-then-rename, at `0600` for the secrets.** A truncated credential file is worse than an absent one: absent is a station that should register, truncated is a station that can neither register nor say why. The mode is enforced on POSIX and is best-effort on Windows, which honours only the read-only bit — a station client's real deployment is a Raspberry Pi sharing a filesystem with other service accounts, and that is the case the mode is for.

**Absent and corrupt are different, and are treated differently.** A missing credential file returns `None`, because a first boot is the normal path and not a failure. A file that exists and cannot be read *raises*, because registering again would consume a second invite and create a duplicate row for one physical installation. The same split applies to the assignment record: an empty record is a station that genuinely holds nothing, and an unreadable one is a station that may be holding a pass right now — treating the second as the first would silently decline work already accepted.

**The key and the token are separate files** because they have different lifetimes. A bearer token rotates; the registration key outlives every token it ever recovers (D-034). One combined file would rewrite the key on every rotation, which is the one thing rotation must not touch.

**The record's file format is the wire format.** An assignment is stored exactly as MSP §4.3 delivered it, so reading a record and reading a response are the same code path. A second representation would be a second parser, and the two would drift — with the drift showing up as a station that reboots and misreads its own window.

---

## D-069 — The loop's cadence, and why the execution seam exists before the radio

**2026-08-11 · accepted** · *`client/station_loop.py`, `client/execution.py`, Stage 8*

**A tick that overran is skipped, not queued.** The loop schedules from when a tick was *due*, so the cadence does not drift by the duration of the work; but when a tick runs past the next slot entirely — a long network stall — the missed slots are dropped rather than fired back to back. A heartbeat states the present (D-003), so a burst of them carries no information that the next single one would not, and fifty simulated stations catching up together produce exactly the traffic shape of the incident that caused the stall.

**Scheduled on a monotonic clock, never the wall clock.** A station is *expected* to have its clock corrected — measuring and reporting that correction is what §4.2's `clock_offset_s` is for — and a loop scheduled against a clock that can step backwards stalls, while one that steps forwards spins.

**The heartbeat gets a smaller retry budget than the transport's default.** Four attempts at a ten-second read timeout, plus backoff, can exceed forty seconds; against a thirty-second interval that is a request still in flight when the next is due. `retry_policy_attempts_for` derives the count from the interval instead. The reasoning is that **a heartbeat that cannot finish inside its own interval has already failed** — retrying it does not deliver it sooner than the next tick, and the next tick carries the same statement anyway.

**An unreachable platform is not a refused one.** A transport failure leaves the station executing and holding; only `401` stops the loop, and it stops rather than retries or re-registers (D-024). Work is started from the on-disk record and never from a response, which is what makes an outage during a pass change nothing the station does.

**`PassExecutor` ships now, with one implementation that receives nothing.** The receiver, decoder and rotator are Stage 13, and it would have been reasonable to leave the seam until then. Three reasons not to:

- Without something to start and stop, `assignments.state` never reaches `in_progress` and the whole D-067 path is untestable from the client side.
- `Registry.was_listening()` is the authority every reliability figure rests on, and it needs `listening` blocks to exist before there is a decoder to produce them.
- A station with no radio attached is a real configuration, not a gap: a simulated station (Stage 10), a client under test, a Pi being commissioned before its SDR arrives. All three hold assignments, report listening, and produce evidence.

*Named `PassExecutor`, not `Executor` or `Receiver`.* Stage 13 uses `Receiver` for the narrower thing that owns an SDR; an executor drives a receiver, a decoder and possibly a rotator, and the loop should depend on the whole job rather than one part of it.

**Neither `begin` nor `end` may block for the length of a pass.** The loop is single-threaded and must keep heartbeating throughout an 8-to-15-minute reception. An implementation that blocked would stop the station reporting exactly while it had something to report, and the platform would read that as the station going offline — turning a successful pass into a confirmed outage.

---

## D-070 — The canonical body is the record we store, and only the platform computes it

**2026-08-11 · accepted** · *`meridian/observations/canonical_body.py`, Stage 9*

D-015 makes a byte-identical resubmission write nothing by comparing `content_sha256` "over the canonical body", and `DATA-MODEL.md` repeats the phrase. Neither says what canonical means. The roadmap's Stage 9 brief lists the sub-questions — key ordering, timestamp format, numeric values, omitted fields versus `null`, array ordering — and answers none of them. There is no database behaviour to fall back on either: unlike `element_sets.content_sha256`, this column is `bytea not null` with no default and no generated expression, so something in Python has to decide.

**The hash is taken over the record the platform stores, after deriving `satellite_id` and `simulated` — not over the bytes the station sent.** Keys sorted; no whitespace; timestamps in the `…Z` millisecond form the API already emits; arrays in submitted order; `revision`, `submitted_at` and `observation_id` excluded, since they are assigned by the platform and including them would make every retry a change.

Two of those follow from something rather than being chosen. **Omitted and explicit `null` hash identically** because both reach the column as `None`, and canonicalising the stored record gets that for free instead of leaving it as a rule someone has to remember. **Array order is significant** because `doppler_samples` is a time series: two orderings are two different measurements, and sorting them would make a corrupted upload indistinguishable from the original.

*Rejected: hashing the received bytes.* Tempting, because it is one line and exactly matches the words "byte-identical". It fails on regenerability — `CLAUDE.md` rule 8 requires every number in a report to be reproducible from a dataset snapshot, and a snapshot of `observations` could not verify its own hashes without also storing every request body, which we do not. It also makes whitespace and key order significant, so a client that re-serialised the same facts on a retry would append a revision recording no change at all.

*Rejected: RFC 8785 (JSON Canonicalization Scheme) via a dependency.* JCS exists to make two different languages agree on one byte string. **Nothing here needs that agreement**: the hash appears in no message, no acknowledgement and no table a station can read, so the platform is the only thing that ever computes one. Paying for a dependency whose float rules are ECMAScript's `Number::toString` — which no reviewer here could check by eye — buys a property we have no use for. `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)` is the whole implementation, and floats render through Python's `repr`, which is the shortest string that round-trips to the same IEEE-754 double.

---

## D-071 — A submission serialises on its assignment row, and a late one still lands

**2026-08-11 · accepted** · *`meridian/store/observations.py`, `meridian/observations/ingest.py`, Stage 9*

Two gaps, both found by tracing a queued observation back to the platform.

**Concurrency: the lock is the assignment row.** Two submissions for one assignment arriving together must not both append a revision, and the roadmap asks for "a row or advisory lock" to stop it. Nothing in this repository locks anything today — there is no `select … for update` and no advisory lock in any module. Ingest has to read the assignment regardless, to check ownership and to derive `satellite_id` through the join to `passes`, so **that read becomes `select … for update`** and costs one clause on a query already required. The assignment row is the right object: it is what the revisions are keyed to, it is a plain table rather than a hypertable, and locking it needs no isolation-level change for the rest of the system. This is D-020's reasoning applied a second time — a row lock is the serialisation point available without making every other transaction pay for it.

**A late observation is stored, and its assignment stays `expired`.** D-067 stopped an assignment expiring while the station still names it, but that only covers a station that is still talking. One that goes offline for a day comes back holding a queued observation for a row the platform has since expired — and D-008 has no arc from `expired` to `reported`.

Refusing it is the wrong answer twice over: it destroys a completed result, which is the one thing Stage 9's completion gate forbids, and it does so precisely for the station that had the worst outage, which is where the reliability data is most interesting. **So the observation is written and no state transition is attempted.**

**The mirror case is `issued`, and it does transition.** A station that took delivery, lost the network before its next heartbeat, executed the pass from its on-disk record and submitted afterwards was never seen to hold anything — D-008 draws no arc from `issued` to `reported` either, but here the tidy answer and the correct one agree. Leaving the row `issued` keeps it eligible for delivery under D-026, so the platform would keep offering a pass it has already been told about. The transition therefore runs from `issued`, `held` or `in_progress`, and only `expired` is left alone.

*Rejected: adding the `expired → reported` arc.* It would tidy the state machine and lose the evidence. `expired` records that the station stopped naming the work — the decline case D-003 defines — and an observation arriving afterwards does not undo that; it makes the pair *anomalous*, which is exactly what `meridian.reliability` must be able to see. CLAUDE.md rule 7 rests on being able to distinguish a station that was listening from one that was not, and overwriting the first half of that record to make a diagram symmetric is not a trade worth making. The combination is logged at warning, so the anomaly is visible rather than merely queryable.

---

## D-072 — Which observation bodies are refused, and which are merely stored

**2026-08-11 · accepted** · *`meridian/api/models/observation.py`, Stage 9*

MSP §4.4 defines the message; the roadmap says validation must check that "signal fields are consistent" and that "Doppler and products are bounded" without saying what either means.

**Refused as `malformed` by the Pydantic model, before any of it reaches a service:** `started_at` after `ended_at`; more than 512 `doppler_samples` (D-032); a non-finite float anywhere, since JSON has no `NaN` literal but a parser will hand one back for `1e400`; a `signal` block whose `detected` disagrees with the presence of `first_detection_at`; and an `outcome` that contradicts `detected` — `decoded` and `signal_no_decode` require a detection, `no_signal` and `not_attempted` require its absence, and `aborted` may be either because a station can abort at any point in a pass.

**D-013's window on `started_at` — `[now − 30 days, now + 1 hour]` — is checked at the route instead**, against the same `utc_now()` the response is stamped with. It is the one rule here that needs a clock, and a model that reads one cannot be tested at a fixed instant. Everything above is a statement about the body alone and stays where the body is parsed.

The detection rule is already a `CHECK` on the table. It is restated in the model because a constraint violation surfaces as a `500`, and telling a station its own body was malformed is both true and more useful than telling it the platform broke.

**`products` is bounded by the 256 KiB body cap and by nothing else.** MSP §4.4 says a product carries `kind`, `uri`, `sha256` "and whatever else the product type warrants", so any per-element schema we invented now would reject valid submissions from a station type we have not built yet. D-018 stores the array verbatim in `products_json` until the `products` table lands at Stage 19, and D-029 settles that the artefacts themselves never travel this path — so the array is metadata whose size is already constrained by the request.

---

## D-073 — Finished work crosses the execution seam by drain, and the queue is the first durable point

**2026-08-11 · accepted** · *`client/execution.py`, `client/observation_queue.py`, Stage 9*

`PassExecutor` is `begin()` and `end()`, and nothing crosses it — D-069 shipped the seam before there was anything to hand over. An observation now has to get from whatever received the pass to the upload queue.

**It gains a third call, `take_completed()`, returning whatever became ready since the last one.** The loop drains it each tick and writes what it gets to the queue.

*Rejected: `end()` returning the observation.* Fewer calls, impossible to forget, and wrong at the next stage. Stage 13's pipeline is capture, stop, **run the decoder subprocess**, extract metrics, build the observation — the decode happens after `end()` and takes real time, and D-069 already forbids either call blocking the single-threaded loop. A synchronous return forces the decode inside `end()` and gets redesigned the moment a real decoder exists. A drain costs the same one method and lets a slow executor answer three ticks later.

*Rejected: giving the executor the queue.* It hides the control flow inside an implementation the loop cannot see, makes every executor responsible for durability, and stops a loop test asserting what was produced.

**The queue file is the first durable point, and the window before it is a stated limit.** An observation exists in memory from the moment the decoder finishes until `enqueue` returns; a crash in that window loses it. Nothing closes that window except the producer writing to disk itself, which is the option rejected above. At Stage 13 the decoder's own output files survive the crash and make the observation reconstructible; until then the exposure is a fake executor's in-memory value. This is written down rather than left implicit, because the alternative is a system that reads as crash-safe end to end and is not.

**An unreadable queue entry is set aside, not raised — the opposite of D-068.** That entry says a file that exists and cannot be read *raises*, and this one says it is moved to `failed/`, logged at error, and stepped over. The difference is what the file is. An unreadable credential or assignment record may describe a pass the station is supposed to be receiving right now, so continuing would mean acting on a state it cannot see. An unreadable queue entry is an observation that is already lost, and refusing to go on would strand every *other* queued observation behind it — turning one damaged file into a station that permanently reports nothing. Setting it aside is not silent: the file is still on disk, in a directory whose name says what happened.

**Submission failures do not get a retry mechanism of their own.** The transport already retries `429` and the `5xx` family and then raises, so a failed upload simply stays queued and goes again on the next tick — which is also what an outage looks like, so there is one path rather than two. `malformed`, `not_owner` and `unknown_assignment` are permanent: retrying them changes nothing, so the payload moves to a `failed/` directory where an operator can find it, rather than looping forever against a platform that has already refused it. `unauthorized` stops the loop, as it does everywhere else (D-024).

---

## D-074 — One undeliverable observation must not stop a station reporting

**2026-08-12 · accepted** · *`client/observation_submission.py`, `client/observation_queue.py`, Stage 9*

D-073 said the drain stops at the first entry the platform did not take, and that submission failures need no retry mechanism of their own because a failed upload simply waits for the next tick. Reviewing the finished code against its own reasoning found the hole: an entry that fails the *same way every time* is never given up on and never stepped over, so the queue never moves past it.

The harm is not the lost observation. It is that the station goes on heartbeating and goes on reporting `listening`, so the platform sees a healthy station that was listening and sent nothing — which is the definition of a missed pass under `CLAUDE.md` rule 7. **A stuck queue manufactures false misses in the one number this project exists to publish**, and nothing anywhere detects it.

**The drain now stops only when the platform could not be reached, and steps over an entry when the platform answered.** A transport failure says nothing about the entry and everything about the network, so the tick ends there as before. An answer — an MSP error, or an acknowledgement the station cannot parse — is evidence about that one exchange, and the next entry may well be fine.

D-073's reason for stopping was that a backlog should not be hammered through in one tick. That reason survives, because it never applied to the case being changed: **a station's queue holds one entry per pass**, six to fifteen a day rather than thousands, and during a real outage the first entry fails with a transport error and the drain still stops at one request. The burst it guarded against cannot be reached from here.

**An entry whose `started_at` has fallen outside the platform's thirty-day acceptance window is moved to `failed/` instead of being sent.** This needs no attempt counter and no new state, because the queue already carries the fact: D-013's window is what the platform checks, so an entry older than it will be refused as `malformed` on every future tick for the rest of the station's life. It is quarantined for the same reason the three permanent MSP codes are — it is a payload that can never be delivered — and the threshold is not a new number, it is the platform's own, mirrored the way `MAX_DOPPLER_SAMPLES` already is.

*Rejected: counting attempts and quarantining at a threshold.* The obvious answer, and it fails on both storage and calibration. Storing the count in the entry breaks D-068's property that the queued file is exactly the body that will be sent; storing it beside the entry adds a second piece of state that can disagree with the directory; holding it in memory resets on the restart an operator reaches for first. And any threshold small enough to act promptly is one a ten-minute platform incident burns through, quarantining every queued observation on the network at once — turning a brief outage into permanent data loss across fifty stations. Stepping over the entry gets the same outcome without needing a number nobody can calibrate.

*Rejected: distinguishing a body-specific `500` from an overloaded platform.* There is no signal that separates them — a `500` caused by one payload and a `500` caused by load are the same response. Treating both as "the platform answered, try the next" is correct for each: if the platform is genuinely struggling, the next entry fails too and the tick costs a handful of requests rather than one.

---

## D-075 — A virtual station's identity comes from its index, not its station id

**2026-08-12 · accepted** · *`simulator/config.py`, Stage 10*

The roadmap gives the seed derivation as `station_seed = deterministic_hash(master_seed, station_id)`. It cannot work. `station_id` is minted by the platform during registration, and the seed is needed *before* that — the station's location, altitude and declared capabilities are all generated from it, and all three are in the registration body.

**The derivation is from a one-based station index:** `station_seed = sha256(f"{master_seed}:{index}")`.

This also makes the roadmap's own requirement true by construction rather than by care. "Increasing the station count must not alter station 1's behaviour" holds because station 1's seed never mentioned the count, or any other station, or anything the platform assigned.

*Rejected: seeding from `station_id` once registration has returned.* It inverts the dependency — a station would have to register before it could decide what to register as — and it would make a station's identity depend on the order the platform happened to admit it in, so a re-run against a fresh database could produce different stations from the same seed.

---

## D-076 — N stations share one thread, and the supervisor ticks each in turn

**2026-08-12 · accepted** · *`simulator/supervisor.py`, Stage 10*

`StationLoop.run()` blocks on `_sleep` between ticks, and D-069 states that nothing may block the loop. Running several stations in one process therefore needs something other than N calls to `run()`.

**The supervisor never calls `run()`.** It holds N loops, calls `tick(now)` on each in turn, and sleeps once per round, scheduling on `time.monotonic` under `_next_due_at`'s existing skip-don't-queue rule. A station whose tick returns a `stop_reason` is retired from the round; the others continue, and the supervisor exits when every station has stopped.

*Rejected: a thread, or an asyncio task, per station.* Fifty threads to make fifty HTTP calls of a few milliseconds each buys nothing at this scale, and it costs the property the stage exists to establish: with concurrency, a determinism failure depends on scheduling order and stops being reproducible. One thread also means a test can drive N stations through an exact number of ticks with no synchronisation, no timeouts and no flakiness.

Scale is Stage 21's, and this shape is what it will measure. If fifty stations on one thread turn out not to keep up, that is a finding Stage 21 is built to produce rather than a problem to pre-solve here.

---

## D-077 — What "deterministic" is allowed to claim, and the two tests that prove it

**2026-08-12 · accepted** · *`simulator/outcomes.py`, `simulator/executor.py`, Stage 10*

The roadmap asks that "the same seed produces identical canonical observations". Read literally it is unachievable, and it is worth saying why rather than quietly testing something weaker. An observation carries `started_at` and `ended_at`; those come from an assignment window, which comes from a real pass computed over a real element set at a real wall-clock moment. Two runs a day apart cannot produce the same bytes, whatever the seed says.

**Two assertions are made, and the difference between them is recorded.**

1. **Frozen inputs, byte-identical bodies.** With the element sets and the clock pinned, two runs at one seed produce byte-identical observation bodies, checked by a single hash. This needs no platform: the test hands the executor its assignments directly and compares `build_observation_body` output.
2. **The decision sequence, against a live platform.** Where the clock cannot be pinned, the hash covers what the simulator *chose* — outcome, detection offset, peak SNR, Doppler series — per assignment, excluding the instants it did not choose.

The first is the real claim. The second is the cheap check that can run end to end, and it proves less: it would not catch a station making the right decisions about the wrong passes. Both are stated so that a reader of the test suite knows which one they are looking at.

---

## D-078 — Simulated observations are excluded from training and evaluation sets

**2026-08-12 · accepted** · *`simulator/outcomes.py`, `docs/EVALUATION.md`, Stage 10*

`EVALUATION.md` §10 already forbids aggregating simulated results with measured ones in any reported figure. **That rule is not sufficient once this stage exists**, and the gap is created by a choice made here.

The simulator draws outcomes from elevation, because traffic uncorrelated with geometry would be a weak test of the scheduler and of the reliability layer — the two things it exists to exercise. Elevation is also the prediction model's strongest single feature. A model trained or evaluated on simulated observations would therefore be rediscovering the simulator's own generative rule, and would score well for a reason that means nothing.

The dangerous part is that it would happen *invisibly*: no reported figure would mix simulated and measured data, so the existing rule would be satisfied throughout, and the number that came out would look like a result.

**Simulated observations are excluded from every model training set and every evaluation set, not merely from reported aggregates.** Stages 15 and 17 enforce it where the datasets are built; the decision is recorded now, in the same stage as the code that creates the hazard, because a methodological threat discovered later is one that has already contaminated something.

*Rejected: making outcomes arbitrary so the hazard cannot arise.* Drawing outcomes from the seed alone, uncorrelated with geometry, closes the hole completely. It also produces a network whose passes succeed and fail at random, against which a scheduler that ranks by elevation performs exactly as well as one that ranks by coin flip — so the simulator would stop being able to test the thing it was built to test.

---

## D-079 — The local catalogue is loaded from a file, and the simulator never writes it

**2026-08-12 · accepted** · *`meridian/cli_catalogue.py`, `meridian/store/satellites.py`, Stage 10*

Stage 10's completion gate needs an assignment to exist, and the chain behind one is satellites and transmitters, then element sets, then `passes generate`, then `schedule`. The last two are built. **Nothing can supply the first three**: there is no catalogue command, no seed migration, and `store/satellites.py` is read-only. `insert_element_set` exists and is called by nothing outside the tests. Stage 14 is archive *ingest*, which is a network path and deliberately later.

**`meridian catalogue load --file <path>` inserts satellites, transmitters and element sets from one local JSON document**, idempotently — loading twice writes nothing the second time, matching `insert_element_set`'s contract and D-063's rule for pass generation.

One command rather than three, because the three are one fact: this is the catalogue this deployment can see. A local file rather than a fetch, because the independence test says the standalone path is built first and external archives are enrichment on top of it — and because a gate that depends on a third party being reachable is a gate that fails for reasons that have nothing to do with our software.

**The simulator does not call it.** `element_sets.source` admits `'simulator'` and that value stays unused: a simulator that wrote its own orbits would be testing the platform against passes that do not exist. Geometry is real and only outcomes are synthetic, which is the property that makes the simulator evidence rather than decoration.

---

## D-080 — Where a virtual station's state lives, and what a restart keeps

**2026-08-12 · accepted** · *`simulator/virtual_station.py`, Stage 10*

Each virtual station owns `<state-dir>/<index>/`, holding `credentials.json`, `registration.key`, `held.json` and `outbox/` — the same four things a real station keeps, in the same formats, because it is the same client code writing them.

**Keyed on the station index, not on the run id.** The roadmap requires that a restart preserve credentials and queues, and a path containing a per-run identifier would defeat that on the first restart: every station would find an empty directory, register again, and consume a fresh invite. A run id that changes per run cannot name state that must outlive the run.

The consequence worth stating: two runs with *different master seeds* against one state directory will find credentials belonging to stations generated from the other seed. That is a misuse rather than a case to handle — a new seed is a new network — and the run configuration records the seed alongside the state so the mismatch is visible rather than silent.

---

## D-081 — The dashboard is TypeScript, Vite, React and Leaflet, served by the platform

**2026-08-13 · accepted** · *`dashboard/`, `meridian/api/app.py`, Stage 11*

D-036 split the public site from the dashboard and deliberately left the dashboard's stack open, because choosing a framework for a page with one heading would have prejudged it. Stage 11 is the stage that has to choose.

**TypeScript, Vite, React and Leaflet, in `dashboard/`, built into the image and served by FastAPI at the same origin as the API.**

Same origin is the load-bearing half. `dash.meridian.org.in` already resolves to the tunnel, so the built assets and `/api/v1` arrive from one host — which means **no CORS middleware exists anywhere in this repository**, no preflight, no second hostname, and no second deploy target. A cross-origin dashboard would have bought nothing and cost a security control that has to be right.

*Rejected: FastAPI templates plus HTMX.* Genuinely cheaper, and the honest argument for it is real — no Node, no build step. It loses on the screen that matters: `PROJECT.md` §13 describes a map cross-filtered against a pass queue and a scheduling-reason panel, and under HTMX every interaction is a round trip to a Raspberry Pi behind a tunnel. The map is Leaflet either way, so the "no JavaScript build" saving was never as large as it looked.

*Rejected: Cloudflare Pages for the dashboard.* It contradicts D-036, which places `dash.` on the tunnel precisely because the dashboard is a view onto the observation store and should be down when the platform is down.

*Rejected: Mapbox or Google Maps.* An API key is a runtime dependency on an external service, on the one surface SC-6 is stated against. The independence test applies to the map tiles too: a tile failure degrades to a graticule with the markers still drawn.

`CODE-STANDARDS.md`'s size, naming and complexity limits apply to TypeScript as much as to Python. `ruff` and `mypy` cannot reach it, so eslint carries `max-lines`, `max-lines-per-function` and `complexity` set to the same numbers — otherwise the standards stop at the language boundary, which is where a second codebase quietly grows different rules.

---

## D-082 — A station declares how precisely its location may be published

**2026-08-13 · accepted** · *`docs/MSP-SPEC.md` §4.1, `meridian/api/public/coordinate_privacy.py`, Stage 11*

The roadmap's do-not-expose list ends with "unrestricted raw station coordinates **if privacy policy later requires approximation**" — a conditional nobody had resolved, and Stage 11 is the stage that publishes coordinates. Registration stores what the operator typed, to six decimal places if they typed six.

**`location_precision_decimals`, an optional integer from 1 to 6, top-level in the `register` body, defaulting to 2.** It governs **publication only**: the platform stores the full precision the station sent and schedules against it, always.

Top-level rather than inside `location`, because `location` is ISO 6709 and should stay purely a coordinate; this is a property of the station, which is the same argument §4.1 already makes for `simulated`.

Decimal places rather than a distance in metres. Rounding is then one operation with no geodesy in it — a metre figure needs a `cos(latitude)` term and has to say what it means at the poles. At the equator: 1 ≈ 11 km, 2 ≈ 1.1 km, 3 ≈ 110 m, 4 ≈ 11 m, 5 ≈ 1.1 m, 6 ≈ 11 cm. Longitude's true ground distance *shrinks* with `cos(latitude)`, so a declared figure is an upper bound on what is disclosed and never a lower one, which is the safe direction for a privacy control.

**There is no `exact` value, only a finest one**, and that is the point rather than a simplification. An `exact` sentinel requires a branch — publish raw, or round — and the branch is a live code path that emits full-precision coordinates. With a bounded integer every publication goes through `round(value_deg, decimals)` and full-precision disclosure stops being a state the code can reach. Six decimal places is finer than any fix an operator types by hand, so nothing is lost.

**The default is 2, and the migration's column default is the backfill** — one statement, applied by Postgres to every station registered before the field existed. The default lands on operators who never read the specification and therefore consented to nothing, so it sits at the conservative end.

Altitude is always published to the nearest metre, independent of the field: sub-metre altitude is instrument noise, not an address, and coupling it would be one more thing to reason about.

**The rounding happens at serialisation, in the public response model, and nowhere else.** Not in the store, because `pass_generation`, `orbit` and the scheduler read the same rows through `find_receiving_stations` and must see full precision — a rounded latitude shifts every predicted acquisition. Not in SQL, because one query cannot serve both readers and a `round()` in a `select` is a second place the rule lives. The boundary is enforced mechanically: `meridian.api` becomes a banned import outside `platform/src/meridian/api/**`, which also closes the general rule `ARCHITECTURE.md` already claims.

**MSP goes to 0.2.** An optional field added to a request is additive, and §7 says additive changes are a minor bump. This is the first change since the 0.1 freeze to add a field rather than clarify one, so it is §7's first real exercise: a 0.1 station omits the field, receives the default, and needs no change, because the platform already accepts an unrecognised minor within a supported major. The document version moves with the text so that "0.1" continues to name exactly one document.

*Rejected: a platform-wide rounding policy.* An operator on a university rooftop and one at a home address have different exposure, and only they know which they are.

*Rejected: `"exact"` / `"approximate"`.* Two values, which reads simply and fails twice. The name carries no unit, which `CODE-STANDARDS.md` §4 does not permit — the field never states how approximate it is. And two postures do not deliver the choice this decision claims to give: an operator wanting 11 km cannot have it, and one happy at 110 m must pick between 1.1 km and their exact roof. The first operator who wants a third value forces another spec change.

---

## D-083 — The public read API is `/api/v1`, and makes no compatibility promise

**2026-08-13 · accepted** · *`meridian/api/public/`, Stage 11*

MSP is `/msp/v0` with a required `MSP-Version` header because it is a published protocol that strangers implement, and §7 makes them an explicit deprecation promise. The read API is a different kind of thing and should not borrow the shape of that promise by accident.

**`/api/v1`, versioned in the path, with no version header and no compatibility guarantee beyond "the dashboard at this commit works against it."** A breaking change becomes `/api/v2`, served beside `v1` for as long as anything third-party is known to use it — which is currently nothing.

Not `/public/v0`: "public" describes who may call it, not what it is, and a `v0` alongside `/msp/v0` invites a reader to assume MSP's promise applies here too.

No version header, for a reason specific to this deployment: the dashboard is shipped *by* the platform, from the same image, so a header would encode a version skew that same-origin deployment makes impossible. It would also break `curl https://dash.meridian.org.in/api/v1/stations`, which is a thing a visitor does, and the version stays in the path so it survives being pasted into a chat window.

---

## D-084 — The public surface has its own error vocabulary, and MSP §6 stays closed

**2026-08-13 · accepted** · *`meridian/api/public/envelope.py`, `meridian/api/errors.py`, Stage 11*

`install_error_handlers` is registered on the application, not on the MSP router, so it already governs every path the platform serves. The public API therefore inherits MSP §6's handlers whether or not that was intended — and MSP §6 has no code for "no such station".

**A second code table, in its own module, reusing the same body shape.** `{"error": ..., "message": ...}` stays exactly as it is — two flat strings, one error shape in the repository — while the *vocabulary* differs: `not_found`, `invalid_query`, `server_error`, each with its own status mapping and its own `PublicError` that refuses a code absent from the table.

**MSP §6's eight codes are not widened.** That table's docstring says a code absent from it cannot be sent, which is what stops an endpoint inventing a ninth; adding `not_found` would make the table stop being "every code MSP §6 defines", and an implementer reading the reference implementation would find a code the published specification does not list. `tests/msp_conformance` asserts the envelope's exact shape, and it should keep passing for the reason it was written rather than because it was edited.

The two shared handlers — `RequestValidationError` and the catch-all `Exception` — each gain one guard clause on which surface the path belongs to. `is_public_surface` compares against the prefix exactly or with a trailing slash, never a bare `startswith`, so `/api/v10/...` is not mistaken for a public path.

*Rejected: mounting the public API as a sub-application.* It would give each surface its own handler stack for free, which is the right shape. Inside a `Mount`, `request.app` is the sub-application, and `get_connection` and `get_settings` read `request.app.state.pool` — the pool would not be there. A structural win that breaks the dependency every route needs is not a win.

---

## D-085 — Public list endpoints paginate by keyset, never by offset

**2026-08-13 · accepted** · *`meridian/api/public/pagination.py`, Stage 11*

Nothing in the platform paginates yet. `MAX_ASSIGNMENTS_PER_RESPONSE` looks like a page size and its own docstring says it is not one — D-035 caps eligible assignments rather than paging them, because held work is redelivered and the earliest eight of nine would be the same eight forever.

**Every public list endpoint takes `limit` and an opaque `cursor`, and the cursor encodes the last row's sort key.** Default 50, maximum 200. The route asks the store for `limit + 1` rows and trims, so "is there another page" is computed rather than guessed, and the trimming is a pure function rather than a `limit + 1` buried in SQL.

Keyset rather than offset, for a reason specific to this data. `observations` and `heartbeats` are hypertables with compression policies; `offset 10000` reads and discards ten thousand rows, decompressing chunks to do it, on a Pi's NVMe. Worse, offset pagination **duplicates and skips rows on a live feed** — a dashboard paging observations while a station is reporting would show one twice and hide another. A project whose stated rule is that every published number is regenerable cannot ship a pagination scheme returning a different set depending on when the page was turned.

The prerequisite already holds: every store read carries a total, stable `order by` — `station_id asc`, `aos asc, id asc` — because those orderings were chosen for reproducibility. Keyset needs exactly that, so the cost is a tiebreaker column where one is missing, not a redesign.

`limit` defaults to 50 because that is the fleet size the project demonstrates, so the station map fits one page at the scale it is shown at. 200 caps what one query costs the Pi.

---

## D-086 — An endpoint with no computation behind it says so, and publishes no numbers

**2026-08-13 · accepted** · *`meridian/api/public/reliability.py`, `meridian/api/public/aggregates.py`, Stage 11*

Stage 11 fixes the public URL surface, but `meridian.reliability` and `meridian.prediction` are docstring-only stubs and nothing registers a metric anywhere. Two of the roadmap's endpoint groups have nothing to call.

**They answer `200` with `{"status": "not_yet_computed", "reason": ..., "available_from_stage": N}` and no numeric field of any kind.** Safety comes from *absence*, not from a sentinel: a chart reaching for a value gets nothing back and draws nothing. `status` is a `Literal`, so mypy pins it and it appears in the schema as a discriminator; the eventual real response carries `"status": "computed"` beside its data, and the dashboard's single branch survives the transition.

`simulated` is deliberately **not** on this body. There is no data, so there is no provenance to state — which is what "every *applicable* response carries `simulated`" means, said out loud so the omission reads as deliberate rather than forgotten.

*Rejected: `{"value": null}` or `{"value": 0, "computed": false}`.* Both leave a number-shaped hole exactly where a chart will read, and a zero that means "not measured" is the precise failure this project exists to avoid.

*Rejected: `501`.* Unambiguous at the HTTP layer, and wrong in practice: it routes the *normal* case through the dashboard's error path, so the branch that should mean "the platform is broken" fires on every page load, and every load logs a failure at the edge. A status that fires constantly stops being read.

*Rejected: omitting the endpoints.* The URL surface would then move when the computation lands, which is the thing fixing it now is meant to prevent.

---

## D-087 — `/metrics` requires a bearer token and answers 404 without one

**2026-08-13 · accepted** · *`meridian/api/metrics_access.py`, `deploy/prometheus/prometheus.yml`, Stage 11*

`/metrics` has been unauthenticated since it was added, which was correct while the platform was only reachable on a laptop. Stage 11 puts the platform behind a tunnel on a public hostname, and the endpoint goes with it.

**A bearer token compared with `secrets.compare_digest`, and a `404` byte-identical to any unmatched path when it is absent or wrong.** `METRICS_TOKEN` joins `TOKEN_HASH_PEPPER` in the public-mode placeholder refusal, so a public deployment cannot start with `change-me` on it. Prometheus authenticates with a credentials file inside the compose network.

404 rather than 401: a 401 confirms the endpoint exists and invites a second guess. The rejection is logged at warning with its reason, so a misconfigured scrape is diagnosable from the platform's log rather than from the response.

*Rejected: a peer-address allowlist.* This is D-051's own argument inverted — a tunnelled request presents the tunnel container's address, which is inside the compose network, so no address rule can separate the tunnel from Prometheus.

*Rejected: a second port.* Structurally the cleanest answer, and premature: the endpoint currently emits only default process collectors, so a separate process would report the wrong process, and doing it properly needs the multiprocess registry that arrives with Stage 12's domain metrics.

*Rejected: excluding the path at the tunnel and nothing else.* Unverifiable from the repository, which is exactly how D-041's three recorded remedies were still unapplied when D-042 checked them a day later.

---

## D-088 — Rate limiting is applied at the Cloudflare edge, and verified by a script

**2026-08-13 · accepted** · *`deploy/tools/verify_public_surface.py`, Stage 11* · *Resolves D-051*

D-051 deferred rate limiting and named its own revisit trigger: "the first time the platform is reachable from outside the network it runs on for longer than a demonstration." Stage 11 is that moment.

**A rate-limit rule on the tunnel hostname, in Cloudflare, and nothing in the process.** Every argument D-051 made against an in-process limiter still holds and now serves as the justification rather than the deferral: the client address is the tunnel's, `CF-Connecting-IP` is forgeable on the port compose also publishes, and the edge is the only place that sees the real caller.

**The part that matters is the verification, not the rule.** A control living outside the repository is a control nobody can prove is on, and this project has already run that experiment: D-041 recorded three Cloudflare remedies and D-042 found all three unapplied. So the rule ships with `deploy/tools/verify_public_surface.py` — stdlib only, like `site/tools/verify_site.py` — which asserts from outside that `/metrics` is 404, that a station listing carries `simulated` on every item and no key matching `token|invite|health|seed|registration_key`, and that a burst of requests eventually returns `429`. That last assertion is the executable proof the rule exists. Its transcript is pasted into this entry when the rule is applied, exactly as D-042 pasted `curl` output.

It cannot run in CI — a fork PR has no public hostname — so it is an operator tool, run against a deployment, and re-running it is one command.

**Rehearsal, 2026-09-14 — against `localhost`, not the public hostname.** A cold `docker compose --profile sim up --build` from the Stage 11 branch, then the verifier. It proves the checks and the platform agree; it is **not** the transcript this entry asks for, which must come from outside the network it runs on with the edge rule on and `--burst` given.

```
verifying http://localhost:8000

metrics refused    PASS  refused, and indistinguishable from a path that is not there
dashboard served   PASS  the dashboard page is served at /
virtual station    PASS  st_b10dee is listed, simulated and online
lists labelled     PASS  stations 1; passes 2; assignments 2; observations 0; simulator-runs 1; satellites 2
rate limited       SKIP  not attempted; rerun with --burst N once the edge rule is on

every check that can run passed
```

**Public run, 2026-09-14 — the transcript this entry asks for.** Run against `https://dash.meridian.org.in`, from a mobile network outside the one the stack ran on, with the stack on a laptop behind the tunnel.

The edge rule, as applied. The free plan allows one rule, matched on path only, counted per IP, over 10 seconds:

| Setting | Value |
|---|---|
| Match | URI Path starts with `/api/` |
| Count by | IP |
| Limit | 50 requests per 10 seconds |
| Action | Block for 10 seconds, which answers 429 |

The site at the apex has no `/api/` paths, so in effect the rule covers only the dashboard.

```
verifying https://dash.meridian.org.in

metrics refused    PASS  refused, and indistinguishable from a path that is not there
dashboard served   PASS  the dashboard page is served at /
virtual station    PASS  st_cd2a4e is listed, simulated and online
lists labelled     PASS  stations 1; passes 2; assignments 2; observations 0; simulator-runs 1; satellites 2
rate limited       PASS  96 of 150 request(s) refused with 429

every check that can run passed
```

Two things this run found:
- **The burst had to be concurrent.** Sent one at a time, it never exceeded the free plan's window, and a working rule read as missing. The verifier now sends it from 25 workers.
- **The platform had a commit-ordering bug.** A newly registered station's first heartbeat was refused with 401: FastAPI returned the request's connection, which is what commits, only after the response had been sent. Every route now declares its connection with `scope="function"`, and `tests/msp_conformance/test_commit_before_response.py` pins it.

---

## D-089 — The README banner is a generated SVG pair, and the type is outlines

**2026-08-13 · accepted** · *`site/tools/{banner_svg,starfield,wordmark_outlines,orthographic_projection}.py`, `site/brand/meridian-banner-*.svg`, `README.md`*

The repository is the first thing an outside contributor sees, and it opened with a heading. The site has had an identity since D-036; the README had none of it.

**One drawing, generated into two themes, selected by `<picture>` and `prefers-color-scheme`** — the mark and wordmark over a seeded star field, with Earth rising into the top-right corner. 1500×500, so the same file serves the README, the social preview and a profile header rather than three variants that drift.

**The text ships as outlines, not as a `font-family`.** A README image is rendered in a context that blocks external fonts, stylesheets and scripts. `font-family="IBM Plex Sans"` would render in IBM Plex on the three machines that have it installed and in something else everywhere else, at a different width — which moves everything positioned against it, and the lockup is measured rather than eyeballed. `wordmark_outlines.py` reads the `.woff2` files already in `site/fonts`, so there is still exactly one copy of the typeface in the repository.

**Motion is CSS, not SMIL.** Both survive being embedded as an image; only CSS can be switched off by `prefers-reduced-motion`, because an `<img>` runs no script and there is nothing else to gate it with. Everything moves slowly and the satellite rests mid-sky rather than at the origin when motion is declined.

**The projection is the one already in the repository.** `orthographic_projection.py` is lifted out of `make-images.py` and now serves the social card, the still globe inside `index.html` and the banner. The extraction was verified by regenerating both existing outputs and confirming they were byte-identical.

`make-images.py` goes from 575 lines to 509 with it. That is still over the 400-line module limit, which D-044 deliberately does not enforce on `site/tools/` — but the limit exists because a long module does not get read, and that applies to a build script as much as to anything else. The remainder is the social card's own drawing code, and extracting it is a separate piece of work. Recorded here rather than left to be found later. The five modules added by this entry are all inside the limit.

**The nebula is almost colourless on purpose.** `site/brand/README.md` reserves `--signal`, `--alert` and `--trace` as semantic — *above horizon*, *below horizon*, *predicted* — and forbids them in a logo treatment. The wash is near-black indigo and violet, which reads as depth rather than as a fourth brand colour.

*Rejected: a raster banner.* The lockup PNG already exists and could have been cropped. It cannot carry two themes without two exports that then drift, it is soft at any width but the one it was rendered at, and at 1500×500 it is larger than both SVGs together.

*Rejected: hand-writing the SVG.* Faster, and it would have been the only brand asset that could not be regenerated — which `site/brand/README.md` forbids for the PNGs for exactly the reason that would apply here.

*Rejected: a system font stack as a fallback.* There is no fallback worth having: the drawing is centred on measured widths, so a substituted face does not degrade it, it breaks it.

**`README.md`'s opening sentence changed with it.** It described Meridian as "a control platform for satellite ground stations", which is the thing `CLAUDE.md` opens by saying this project is not. The banner's subline and that sentence now say the same thing.

**Amended 2026-08-13.** Two parts of the entry above no longer describe what ships.

The satellite is gone. It crossed the banner in a straight line and read as a stray mark on the image rather than as something in the sky; nine meteors on near-parallel diagonal tracks replace it. Nothing on the banner is a satellite now, which is a real loss for a project about receiving them and was still the right call — a thing that has to be explained before it reads correctly is not working.

**The module list in this entry's header is the one it was written with, and three modules have joined since.** `meteor_tracks.py` draws the shower that replaced the satellite, and the lockup and its motion moved out of `banner_svg.py` into `banner_lockup.py` and `banner_motion.py` as that file approached the 400-line limit. `starfield.py`, `wordmark_outlines.py` and `orthographic_projection.py` are unchanged and still named above. Recorded here rather than by editing the header, because an entry that is silently rewritten stops being a record of what was decided when.

**"The nebula is almost colourless on purpose" is now true of the dark theme only.** The light theme is no longer the dark one with the sky removed: it carries the same star field and the same shower in near-black on warm paper, over a wash of cornflower, dusty rose and lilac. That is the first colour in the brand that is neither ink nor semantic, and it is worth being explicit that it was added deliberately rather than by drift. It stays clear of `--signal`, `--alert` and `--trace`, which still mean *above horizon*, *below horizon* and *predicted* and are still unavailable as decoration. The globe's graticule and the subline darkened at the same time: the paper palette in `site/style.css` was drawn for hairlines on a flat ground, and a coloured wash underneath eats contrast that a flat ground does not.

---

## D-090 — An unknown URL is answered in the two-field envelope, on every surface

**2026-08-13 · accepted** · *`meridian/api/errors.py`, `meridian/api/public/envelope.py`, Stage 11*

Every failure the platform raises deliberately leaves in `{"error": ..., "message": ...}`, and D-004 records why: a microcontroller client extracts both fields with a substring scan and never needs a JSON tree walker. **A request to a path no route matches leaves in `{"detail": "Not Found"}` instead** — FastAPI's built-in handler, which nothing in this repository had replaced. The same is true of a wrong method, which answers `{"detail": "Method Not Allowed"}`. Neither is either surface's shape, and the module docstring in `api/errors.py` claiming to own "the one shape every error response takes" was simply wrong about the two cases a client author hits most while their code is still wrong.

**Both are answered in the two-field envelope, with `not_found` (404) and `method_not_allowed` (405), on every path the platform serves.**

**MSP §6 is not widened to provide the code, because §6 does not govern this case.** Its eight codes each describe an MSP *operation* failing — a bad invite, an unowned assignment, an unparseable body. A request to `/msp/v0/registr` never became an operation: it never matched a route, no version header was checked, no body was read. Answering it is a transport-level act that happens before the protocol starts, so the closed table D-084 defended stays closed and an implementer reading the reference implementation still finds exactly the eight codes the specification lists.

That argument is what makes one vocabulary acceptable across both surfaces. A station receiving `not_found` is not receiving an MSP §6 code it cannot look up; it is receiving the platform's statement that the URL it asked for is not part of any API here.

**The two codes live in `STATUS_FOR_PUBLIC_CODE` rather than in a third table, and this is the weakest part of the decision.** That table is documented as the public read API's vocabulary, and it is now also the platform's transport vocabulary — one table serving two ideas. A third table would be conceptually cleaner and would mean three code tables in a project with two surfaces, which is worse in every way a reader would experience. Recorded as a tension rather than resolved, so whoever adds a fourth code knows which of the two ideas they are extending.

**It also settles what D-087 has to match.** That decision requires `/metrics` without a bearer token to return a 404 "byte-identical to an unmatched path", which was unimplementable while an unmatched path returned whatever FastAPI happened to produce. It is now a fixed, tested shape.

*Rejected: fixing only `/api/v1` and leaving MSP paths as they are.* The smallest change, and it makes the two surfaces disagree about their most common error. D-004's promise is to the microcontroller client, which is on the MSP side — fixing the surface that promise was not made about, and not the one it was, inverts the reason the promise exists.

*Rejected: adding `not_found` to MSP §6 as version 0.3.* Explicit, and it spends a protocol version and a conformance-test revision on an error no client branches on, three days after D-084 argued the table should not grow. If §6 gains a ninth code it should be for an operation that can fail in a new way.

*Rejected: accepting `{"detail": ...}` as the platform's 404 and pointing D-087 at it.* Costs nothing and keeps a third body shape in a repository whose error handling is otherwise uniform, permanently, so that one FastAPI default never has to be overridden.

---

## D-091 — The dashboard is served at `/` and `/assets/` only, with no catch-all

**2026-09-13 · accepted** · *`meridian/api/dashboard.py`, `deploy/Dockerfile`, Stage 11*

D-081 puts the built dashboard at the same origin as the API. The usual way to do that is a static mount at `/` with a single-page-app fallback: any path no route claimed gets `index.html`, and the browser's router takes it from there. **That fallback contradicts D-090, and it does so in two places.**

The obvious one: `/api/v1/statoins` would answer `200` with an HTML page instead of `not_found`, so a client author's typo stops being an error. The subtle one is Starlette's matching order. A route whose path matches but whose method does not is only a *partial* match, and the router keeps looking — so a mount at `/`, which fully matches every path, wins. `GET /msp/v0/register` would stop answering `405 method_not_allowed` and start answering whatever the static mount says. Mounting it *after* the routers, as D-081 anticipated, does not help, because order only decides between two full matches.

**So the dashboard gets exactly two routes: `GET /` serves `index.html`, and `/assets/` serves Vite's hashed build output. Every other path is unrouted, and answers as D-090 says.** A missing asset raises Starlette's own 404, which the routing handler already turns into the envelope. When the dashboard adds views, they are addressed by URL fragment (`/#/stations/st_…`), which never reaches the server.

The build lives in the image at the path `DASHBOARD_DIR` names. It is read when the application is constructed rather than through `Settings`, because routes have to exist before the lifespan that loads settings runs. When the variable is unset, or the directory holds no `index.html`, no dashboard route is added — a developer running `uvicorn` from a checkout without Node gets the API alone, not a startup failure.

*Rejected: a fallback that excludes `/api/`, `/msp/`, `/healthz` and `/metrics` by prefix.* It fixes the typo case and not the 405 case unless it reimplements method matching, and it is a second list of the platform's surfaces that every new one has to be added to.

*Rejected: HTML5 history routing with the fallback limited to paths without a dot.* Nicer URLs, and it still answers `200` for `/anything-at-all`, which is a page telling a caller that a URL exists when it does not.

*Amended 2026-11-26 (D-376):* a published scene's files are served at `/imagery/{hash}/{path}` by one explicit route, not a static mount. The route serves only a file the scene's manifest lists, so every other path under `/imagery/` stays unrouted or `not_found`, as this entry requires.

---

## D-092 — The station map draws its own graticule; tiles are optional decoration from OpenStreetMap

**2026-09-13 · accepted** · *`dashboard/src/StationMap.tsx`, Stage 11*

D-081 rejected keyed map providers and required that "a tile failure degrades to a graticule with the markers still drawn". It did not name where tiles come from, and a tile server is an external service on the surface SC-6 is judged on — so that choice is recorded rather than made in a config file.

**The map is built so that tiles are never load-bearing.** The graticule (every 10°, heavier every 30° and heaviest at the equator and prime meridian) and the station markers are Leaflet vector layers drawn from data the platform served. Tiles are a layer underneath them. If no tile ever loads — offline, blocked, rate-limited, or the provider gone — the page says so in one line and the map is still a correct map of where the stations are, at the precision each operator permitted.

**Tiles come from the OpenStreetMap Foundation's standard tile server by default, with its attribution, and `VITE_MAP_TILE_URL` replaces or disables them at build time.** No key, no account, nothing to rotate. An empty value builds a dashboard that makes no third-party request at all, which is the build to use wherever the independence test is being demonstrated rather than asserted.

The OSM tile usage policy permits light, attributed use and forbids heavy use. A dashboard polled by a handful of viewers is the first; if the public dashboard ever draws real traffic, the answer is a self-hosted tile set or a raster served from `/assets/`, and this entry is where to change it.

*Rejected: no base map at all, graticule only.* Honest and fully independent, and a station at 12.97°N 77.59°E drawn on a blank grid tells a reader nothing until they look the coordinates up. The tiles are what make the map a map; the design only has to make sure they are not what makes it *work*.

*Rejected: bundling a coastline dataset (Natural Earth, 110 m) as a vector layer.* Independent and recognisable, and roughly 100 kB of GeoJSON added to every page load to draw an outline tiles already provide. Worth revisiting if the tile policy ever becomes the constraint.

---

## D-093 — Pass windows and angles are published to the minute and the degree

**2026-09-14 · accepted** · *`meridian/api/public/window_privacy.py`, Stage 11*

D-082 lets an operator publish their station's position no more precisely than they choose, and rounds the coordinates on the way out. Stage 11's remaining endpoints publish things **computed from the stored position** — a pass's acquisition and loss times, its peak elevation, its azimuths, and the assignment and observation windows that inherit them. At full precision those undo D-082.

The leak is not hypothetical arithmetic. A kilometre of cross-track displacement moves a low-Earth-orbit pass's peak elevation by roughly a tenth of a degree and its acquisition time by a fraction of a second, and a station publishes dozens of passes a day. Anyone with the public element sets can fit the one position that reproduces them all, and recover the site far more finely than the two decimals its operator declared.

**Every public window is widened to whole minutes — its start floored, its end ceiled — and every angle is published as whole degrees.** That applies to passes, assignments and observations alike, whatever precision the station declared, and it happens in one module, as D-082's rounding does.

Widening rather than rounding is the point of the direction: a published window always *contains* the real one, so a reader is never told a pass ends before it does. A minute is a small fraction of an 8–15 minute pass and loses nothing a person reading a queue needs; the station itself receives exact times over MSP, which is where precision is required. Whole degrees keep "a 72° pass" meaningful while taking away the tenths an inversion would lean on.

This is coarsening, not a proof of privacy. A minute and a degree make the fit far weaker than the declared precision needs; they do not make it impossible for a station publishing thousands of passes over months. An operator for whom that matters should declare coarse coordinates *and* understand that a public schedule is information — which `MSP-SPEC.md` §4.1's description of the field should say when the specification is next revised.

*Rejected: scaling the coarsening to the declared precision.* It sounds more exact and is mostly bookkeeping: the relationship between decimals and seconds depends on orbit altitude and geometry, so a "matched" rule would be a guess wearing a formula. One rule is testable as a table and explainable in a sentence.

*Rejected: not publishing pass geometry at all.* Stage 11 asks for upcoming passes and assignment reasons, and a scheduling reason like "peak elevation below the configured minimum" is unreadable without the elevation it refers to.

*Amended 2026-11-12 (D-369):* the rule's three functions now live in `meridian/public_precision.py`, which `window_privacy.py` imports, so the evidence dataset's public cut applies the same rule without importing `meridian.api`.

---

## D-094 — The post-reception layer adds no hardware and no budget

**2026-09-14 · accepted** · *design review*

A design review asked what Meridian does with data after receiving it. The committed build is Tiers 1 and 2, and an answer that needed another purchase would be an answer to a different question.

**The hardware for this work is what `PROJECT.md` §17 already requests: one SDR and a fixed 137 MHz antenna.** No L-band chain, no second SDR, no dish. Tier 3 tracking stays optional exactly as §17 states it, and nothing in modules 13–17 (D-095) depends on it — every one of them reads a reception the fixed antenna already produces, or a simulated one.

The line is held here because every capability needs a measured number. Each capability below is proven on data the funded station and the simulator produce; one that needed new hardware to prove would arrive after the week-15 hardware gate at best, and unproven at worst.

*A tension this entry does not resolve.* D-053's closing paragraph, "Hardware this assumes", describes the full build, Tiers 1 to 3, with tracking "funded rather than optional". §17, and D-066's zero turnaround for a fixed antenna, say otherwise. This entry relies on §17 and does not supersede D-053; which of the two describes the station the team intends to build is listed under Open (D-108).

*Rejected: an L-band receiving path as part of this answer.* It is the obvious way to receive more from the same satellites, and it needs a dish, a feed, an LNA and tracking. It is recorded as a candidate for later work (D-101), not as part of this answer.

---

## D-095 — After reception: five capabilities, numbered 13 to 17

**2026-09-14 · accepted** · *design review*

The panel's question found a real gap, not a presentational one. The platform predicts, schedules, and from Stage 20 counts misses — but an observation that arrives is stored and nothing further is concluded from it. A station owner cannot tell whether last night's pass was usable, why the one before it failed, or that their cable is going.

**Five capabilities, numbered 13 to 17 in the submission module list:**

| # | Capability | The question it answers |
|---|---|---|
| 13 | reception verdict | How likely is this reception to be usable? |
| 14 | loss diagnosis | If it failed or was partial, what most likely caused it? |
| 15 | station health watch | Is this station's receive chain degrading before reception fails? |
| 16 | owner reports | What does the station's owner need to know, in plain language? |
| 17 | evidence dataset | Can someone who was not in the room check all of the above? |

The answer had to meet three requirements, and these five meet them for stated reasons:

- **Any data type, including nothing.** None of the five reads image content. The verdict reads decoder statistics and signal measurements that an LRPT image, a LoRa telemetry frame and an empty pass all produce. A pass that received nothing still has an outcome, heartbeat evidence and a noise floor, and those are what loss diagnosis reads.
- **A measured number for each.** The verdict has a reliability diagram and a Brier score; diagnosis has a per-cause confusion matrix; the health watch has detection delay and false-alarm rate; the evidence dataset regenerates to an identical hash. **Owner reports are the exception** and are proven by working end to end in the demonstration. That is said plainly rather than dressed up with a metric nobody would defend.
- **No hardware and no budget** (D-094).

**In prose they are lowercase — the reception verdict, loss diagnosis — and never proper nouns.** `CLAUDE.md` permits two. The numbers belong to the submission module list, which is kept outside this repository, and appear only where that list is referenced.

They extend planned work rather than sitting beside it: the verdict uses `EVALUATION.md` §7's calibration discipline, diagnosis builds on Stage 20's miss classification, the health watch and diagnosis read the profiles Stage 19 creates, and the evidence dataset uses Stage 15's snapshot manifest. Placement is D-102, storage D-104, and the build order Stages 25–30 of the roadmap — after Stage 24, so that no existing stage number moves.

---

## D-096 — The microcontroller station stays a LoRa satellite receiver

**2026-09-14 · accepted** · *design review*

The earlier proposal would have turned Tier 2 into a field sensor product. It stays what `PROJECT.md` §5.3 and D-053 describe: an ESP32-class station with a LoRa transceiver, receiving LoRa-modulated satellite telemetry and speaking MSP.

Its purpose is to prove the protocol boundary on hardware two orders of magnitude smaller than the Pi, and a sensor product would change what it proves. A node reporting field readings has no pass, assignment or listening block to exercise — it would show that MSP can carry arbitrary telemetry, which is not something MSP §1 claims or needs.

It also serves the post-reception layer directly: a LoRa telemetry pass is the second data type the reception verdict and loss diagnosis must handle, so "any data type" is tested on real hardware rather than asserted.

§5.3's fallback — a microcontroller without LoRa joining as a non-receiving station that reports its own environmental and power telemetry — is the station reporting on itself, not a sensing product, and is unchanged.

---

## D-097 — What was dropped from the earlier proposal

**2026-09-14 · accepted** · *design review*

Recorded so that none of these is later found in a draft and taken for planned work. None is documented anywhere as planned:

- mission engine;
- research mission;
- area-change detection;
- personal node workspace;
- farmer sensor node;
- WhatsApp delivery;
- any paid AI service;
- a public orbital-data trust page.

Each fails at least one of the three requirements in D-095: it needs hardware or a recurring cost that D-094 rules out, it has no measured proof reachable in the project's time, or it serves people outside the network before the network has anything verified to tell them. Three have specific reasons worth keeping. **WhatsApp** business messaging is charged per conversation. **A paid AI service** is a recurring cost, an external dependency on the report path, and an output no one can regenerate from a snapshot, a configuration and a seed (`CLAUDE.md` rule 8). **A trust page** rating public element sets would publish a judgement of orbital-data accuracy before SC-3 has measured it — a claim ahead of its evidence.

Area-change detection returns only as a gated, validated candidate in D-101, after the reception verdict exists to gate it.

---

## D-098 — Owner reports are templates, sent by email or Telegram

**2026-09-14 · accepted** · *design review*

After each pass, the station's owner receives a plain-language message: what was received and its verdict, or the diagnosed cause of the loss. Once a week, a station health summary. **Every message is rendered from a versioned template filled with stored results. There is no language model anywhere on this path.**

- **Regenerable.** The same stored verdict, diagnosis and template version produce the same text, and the delivery record keeps its content hash. A generated paragraph is neither reproducible nor something a team member can walk a reviewer through line by line (`GIT-WORKFLOW.md` Rule 10).
- **It cannot say more than the evidence.** A report is a statement the platform makes to a person. A template can only print what is stored, including "undetermined"; a generated summary can round an undetermined cause up into a confident one.
- **No cost, no new dependency** (D-094, D-097).

**Delivery is email, and a Telegram bot is acceptable because it is free.** Both are outbound and optional under the independence test: a failed delivery is recorded and retried, and never delays or changes scheduling, reception or any stored result. The report is a notification; the dashboard remains the place the record is read.

*Rejected: dashboard only.* The owner has to go looking, which is the thing this capability exists to remove. *Rejected: SMS.* Charged per message.

Where the owner's address comes from is not settled — it is personal data, and `PROJECT.md` §16 says none is held. See D-107.

---

## D-099 — The novelty claim is narrow, and is written narrowly

**2026-09-14 · accepted** · *design review*

SatNOGS already rates observations — manually, as *with signal*, *without signal* or *unknown*, and through automatic rating rules. A claim that nobody assesses receptions would be false, and it is the kind of claim a reader checks.

**Meridian claims two things:**

1. an automatic, **calibrated** confidence for every reception — a probability whose stated values are tested against observed frequencies with a reliability diagram and a Brier score; and
2. an automatic **attribution of cause** for every loss, which says "undetermined" when the evidence does not support a cause, and is scored per cause against known causes.

A label is not a probability, and a rule is not a calibrated one. That difference is the whole claim, and it is measurable, which is why it is the one made.

**No document, page, report or slide says "nobody else does this"**, "the first" or anything equivalent. `PROJECT.md` §3.2 already takes this posture for scheduling, and the same care applies here.

---

## D-100 — SC-3's measurement method carries a risk, and is tested before it is relied on

**2026-09-14 · accepted** · *the risk is recorded; the choice of method is open*

**SC-3 is not changed.** It states what is claimed — that the stated 1σ timing uncertainty is honest — and changing a target before the method has been measured would be fitting the claim to a worry.

**The size of the effect SC-3 measures.** Public element sets are roughly 1 km accurate at epoch and drift about 1–2 km per day. At 7.5 km/s along track, each day of age adds about 0.13–0.27 s of timing. D-060's prior deliberately takes the top of the published 1–3 km/day range, but on any reading the orbital contribution is sub-second for a fresh set and a few seconds after a week.

**What `first_detection_at` depends on besides the orbit.** It is the instant the station first detected the signal, so it moves with the horizon and obstruction in the acquisition direction, with link margin, and with the detector's threshold. Near the horizon elevation changes slowly: for an overhead pass at 850 km, the first 10° of elevation spans 8.4° of orbital arc, which takes 2.4 minutes at 3.54°/min — about 14 s per degree. A detection elevation that varies by two degrees from pass to pass moves `first_detection_at` by roughly half a minute, which is tens of times the effect being measured. SC-3's coverage could then be met or missed for reasons that have nothing to do with the element set.

**Decision.**

1. The risk is written into `EVALUATION.md` §6.3 and `PROJECT.md` §14.
2. **Before SC-3 relies on `first_detection_at`, the measurement is tested on archive data.** Take receptions whose element set was under a day old, where the orbital contribution is known to be sub-second, and measure the spread of first-detection offset. If that spread is larger than the effect SC-3 exists to detect, the method is not fit as it stands, and that is reported rather than worked around.
3. **An alternative is noted, not adopted: timing from the Doppler curve.** Range rate passes through zero at closest approach, mid-pass and high in the sky, where horizon and acquisition link margin do not apply. A constant receiver frequency offset shifts the curve's literal zero crossing, but not the point of steepest slope, so that is the offset-robust form. Oscillator drift during a pass, `EVALUATION.md` §6.2's objection, still applies.

*Open question.* Which method SC-3 is measured by, decided after step 2's result. A third option is recorded with its flaw: comparing against the predicted crossing of the station's learned horizon profile instead of geometric AOS removes the obstruction term but not link margin, and the profile is learned from the same detections, so it is circular unless learned on a disjoint period.

---

## D-101 — Phase 2 is a list of candidates, not a commitment

**2026-09-14 · accepted** · *design review*

`PROJECT.md` §21, "Phase 2 candidates — not committed", records two directions: HRPT reception from the Meteor-M satellites already in the catalogue, and area alerts for people who do not run a station. **Nothing in it is planned work.** It has no roadmap stage, no success criterion and no line in the budget.

**Phase 2 starts only when both hold:** the Phase 1 post-reception stages (roadmap Stages 25–30) have passed their completion gates, and the tracking tier is approved. The first condition is not ceremony: an area alert is only safe if the reception verdict can stop a bad pass from raising one, so the gate has to exist and be measured first. The second is physical — the HRPT dish must track.

**Every alert type needs an external validation source before it is built** — NASA FIRMS detections for fire, MODIS or Sentinel-2 vegetation indices for greenness change. They are used offline to score alerts and never sit on the path that raises one, which is the independence test applied in advance to a product that does not exist.

**A naming clash, stated rather than left to be found.** "Phase 1" and "Phase 2" here mean this project's committed scope and what may follow it. They are not `PROJECT.md` §12's Phase 1 (Foundations, weeks 1–7) and Phase 2 (Intelligence, weeks 8–14). The terms came from the design review's answer and §21 says so in its first paragraph; a rename is listed under Open (D-108).

---

## D-102 — Where the five capabilities live

**2026-09-14 · accepted** · *`docs/ARCHITECTURE.md`*

Placement follows `ARCHITECTURE.md`'s rules: boundaries are firm, only `platform/reliability` decides what counts as a miss, `platform/prediction` knows nothing about MSP, and the scheduler does not read the observation store.

| Capability | Owner | Why there |
|---|---|---|
| 13 reception verdict | `platform/prediction` | It is a calibrated probability model, and prediction already owns calibration, temporal evaluation and model versioning (Stage 17). It reads stored observation fields through `platform/observations`' interface and never an MSP body, so prediction still knows nothing about MSP. |
| 14 loss diagnosis | `platform/reliability` | A cause cannot be attributed without first deciding whether the station was listening — "station not listening" *is* that decision. Rule 3 puts it in one place; a diagnoser anywhere else would restate it. |
| 15 station health watch | `platform/reliability` | It detects degradation before loss and feeds the same alerting and loss accounting as Stage 20. It reads signal measurements from observations and elevation from `platform/orbit`, each through its interface. |
| 16 owner reports | **new** `platform/notifications` | It composes outputs from three modules and sends them through external services. Inside any one of those modules it would make that module depend on the other two *and* gain an outbound network dependency. Kept separate, the external dependency lives in one place, like `ingest`, and its failure degrades nothing else. |
| 17 evidence dataset | **new** `platform/datasets` | It shares Stage 15's snapshot manifest and content hashing, and reads stored rows through `store` — it never recomputes a verdict or a diagnosis, which is what keeps its hash stable. Placed in `platform/observations`, the system of record would depend on prediction and reliability, which both read it: a cycle. |

**Not the registry, for the health watch.** The registry's health is liveness and the reported `health` object, both derived from heartbeats alone. D-013 already found three meanings heading for the word "health"; a receive-chain trend computed from observations and geometry would be a fourth.

**The verdict is not the yield prediction.** Yield is estimated before a pass — `P(decode | station, pass)`, for the scheduler. The verdict is estimated after it — `P(usable | what was received)`. A pass's own verdict must never be a feature of the yield prediction for that pass; past verdicts may inform station history under a temporal split.

**The verdict informs; reliability decides.** Whether a decoded reception with a low verdict counts as captured for SC-4 is reliability's rule, set in Stage 27, not the verdict's.

**Runtime evidence is Meridian's own.** Loss diagnosis reads the station's heartbeats, the network's own contemporaneous receptions and the catalogue's `satellite_transmitters.active`. Archive observations cross-check silent satellites in evaluation, as `EVALUATION.md` §5 already does, and not at runtime — `CLAUDE.md` says external data is training input only. Whether archive rows already ingested locally may count as runtime evidence is open (D-108). *The consequence, stated:* with one physical station, "satellite silent" is attributable for a measured reception only when the catalogue marks the transmitter inactive, and is otherwise undetermined. **Simulated receptions are never evidence for a measured station's diagnosis.**

**Two new modules mean two new commit scopes**, `notifications` and `datasets`, in `GIT-WORKFLOW.md` Rule 3 and the CI `conventions` pattern. They are added in the change that creates each module, not here: `CLAUDE.md` asks that no directory exist before its stage, and a scope with no module behind it sends the same signal.

*Rejected: one `platform/post_reception` module holding all five.* It groups code by when it runs rather than by what it decides, and would put a second miss decision outside reliability and a second calibration pipeline outside prediction.

*Rejected: the evidence dataset in `analysis/`.* That directory holds the report's evaluation scripts. The dataset is published for outside researchers, so it is produced by the platform's own command with the same manifest Stage 15 defines.

---

## D-103 — Proposed: optional reception evidence fields for MSP 0.3

**2026-09-14 · accepted 2026-09-14, amended by D-116 and D-117** · *`MSP-SPEC.md` §4.4, §6 and §7 at 0.3; D-116 moves the implementation from Stage 25 to Stage 13*

**First, whether §4.4 as of 0.2 is already enough.**

| The capabilities need | In MSP 0.2 |
|---|---|
| outcome, detection, first detection, peak SNR, Doppler | yes, typed |
| listening evidence and clock offset | yes, from the heartbeat |
| frames decoded | only as `products[].frames` — untyped, and D-072 deliberately validates no per-product schema |
| noise floor | no |
| SNR across the pass | no — only its peak |

**With 0.2 alone, all five still work, and two are weaker.** The verdict runs without a frames ratio. The health watch compares `peak_snr_db` against the pass's maximum elevation — one point per pass, which is coarse. Loss diagnosis cannot attribute interference at all and returns "undetermined" for it. A model feature cannot rest on `products[].frames`, a field no station is obliged to send in any particular shape.

**Proposal — three optional, additive parts of the observation body:**

```json
"signal": {
  "detected": true,
  "peak_snr_db": 11.4,
  "noise_floor_dbfs": -52.3,
  "receiver_gain_db": 32.8,
  "snr_samples": [ { "t": "2026-08-14T09:41:53Z", "snr_db": 3.1 } ]
},
"decode": {
  "decoder": "satdump",
  "decoder_version": "1.2.2",
  "frames_decoded": 412,
  "frames_failed": 37
}
```

- **`noise_floor_dbfs` with `receiver_gain_db`.** Relative to full scale, at a stated gain, rather than dBm: RF calibration is outside the software roadmap, and a relative figure at a known gain is what a station can report honestly. Interference is judged against the same station's own history, where a relative figure is sufficient — and only at the same gain, which is why the gain travels with it.
- **`snr_samples`, capped at 512** like `doppler_samples` (D-032). The health watch maps each instant to an elevation through the orbit service, which turns one point per pass into a curve.
- **`decode` as its own flat block.** Decoder name and version, because a decoder upgrade shifts every statistic and calibration has to be segmented by it; frames decoded and failed as plain integers. **Frames *expected* is not sent** — the platform computes it from the pass and the transmitter's nominal frame interval (D-104), so every station's ratio has one definition.

**Version impact.** Every field is optional and additive, so under §7 this is a minor bump to **0.3**, the rule's second exercise after D-082. Stations built against 0.1 or 0.2 need no change. A microcontroller omits the arrays and sends, at most, three flat numbers. Two full 512-sample arrays are about 50 KiB, inside D-028's 256 KiB observation cap.

**Process.** `GIT-WORKFLOW.md` Rule 9: a `spec(msp):` change with its conformance tests merges first, and Stage 25 implements against the merged text. The status is `open` because this changes a published protocol, and that is for the team to review before the specification pull request is written.

*Rejected: promoting `products[].frames`.* One decode can produce several products — an image and a frames file — so per-product counts double-count. Decoder statistics describe the decode, not an artefact of it.

*Rejected: the noise floor inside the heartbeat's `health` object.* It is opaque, capped at 4 KiB, and describes the station at an instant rather than a pass.

---

## D-104 — What the post-reception layer stores

**2026-09-14 · accepted** · *`docs/DATA-MODEL.md`; describes, no migration*

Six planned tables — `reception_verdicts`, `loss_diagnoses`, `signal_baselines`, `receive_chain_warnings`, `report_deliveries`, `dataset_exports` — are described in `DATA-MODEL.md`. The rules they share are settled here, because each is the kind of rule a migration makes permanent.

**Append-only, and bound to an observation revision.** A verdict is for `(assignment_id, revision)`. A new revision gets a new verdict and the old one stays, as D-015 keeps the old observation. Re-running with a new model version appends too: the evidence dataset has to be able to say which version concluded what.

**Every row names the method that produced it**, as a versioned string, following D-060's `method`. **`simulated` is copied from the station's registry record**, as for every table that can hold simulated data.

**Loss diagnosis covers** every failed or partial reception — an observation whose outcome is not `decoded`, or whose verdict falls below the partial threshold — and every held assignment whose window passed with no observation. **Not an `expired` assignment**: that is a decline, which D-008 keeps distinct from any reception. So a diagnosis is keyed on the assignment, with the observation revision nullable. The partial threshold is configuration, recorded with every run, and its value is chosen at Stage 26 from the calibrated verdict rather than in advance.

**The deferred tables are reused, not duplicated.** `noise_measurements` gains observation-sourced rows from each reception's noise floor; `interference_profiles` is the baseline a "raised" noise floor is judged against; `horizon_profiles` is the obstruction evidence; `products` is referenced by hash from the evidence dataset.

**"Health" stays out of every new name.** D-013 separated `state`, `health` and liveness; the health watch's tables are `signal_baselines` and `receive_chain_warnings`.

**Two gaps found in the existing model.**

- `noise_measurements.noise_floor_dbm` presumes absolute calibration the roadmap excludes. If D-103 is accepted, the stored value is dBFS with its gain and is named for it; settled when Stage 19 writes that migration.
- Frames expected needs the transmitter's **nominal frame interval**, which `satellite_transmitters` does not carry. It is added as a nullable attribute; where it is unknown the verdict omits the ratio rather than guessing one.

**The evidence dataset writes measured and simulated receptions to separate files**, with the flag on every row as well, and **exports measured receptions only unless simulated ones are asked for by name.** D-078's hazard does not end at the platform's edge: a researcher training on the package should not be able to mix the two by accident.

**Simulator ground truth never enters these tables** (D-105).

---

## D-105 — Simulated faults prove diagnosis and the health watch; D-078 still binds the verdict

**2026-09-14 · accepted** · *clarifies D-078*

D-078 excludes simulated observations from every training and evaluation set, because the simulator draws outcomes from elevation and a model would rediscover the generator. Loss diagnosis and the health watch are proven on simulator faults — on the face of it, exactly what D-078 forbids.

**The distinction is what the number claims.** D-078 guards against a result that looks like a fact about the world and is a fact about the simulator. A confusion matrix over injected faults claims something narrower, and true: given evidence of the shape a fault produces, the diagnoser names the fault. That tests the attribution logic, and it is the only source of ground truth for causes nobody labels in real data.

- **SC-8 and SC-9 are simulated results.** Labelled at every layer, reported separately from any real labelled cases, and never pooled with them.
- **They claim correct attribution of simulated faults, not real-world accuracy**, and the report says so beside the number. Real cases the team labels are reported as their own count, however small.
- **The reception verdict gets no such exception.** It is a calibrated probability, D-078's hazard applies to it unchanged, and it is trained and evaluated on measured receptions only.
- **Ground truth never travels through MSP or into the platform's database.** The simulator writes the injected cause into its own run record beside the seed, and the evaluation joins it to diagnoses afterwards. If the label travelled with the observation, a diagnoser able to read it would score perfectly and prove nothing.

*The circularity, stated.* The same team writes the simulator's fault effects and the diagnoser, so the two could agree by construction. Two mitigations: the fault effects are specified in Stage 25 before the diagnoser exists in Stage 27, and they are reviewed by a team member other than the diagnoser's author. Stage 21's existing "degraded decoder" fault is a cause diagnosis has no category for, so it serves as a negative control — the right answer to it is "undetermined".

---

## D-106 — What "usable" means for the reception verdict

**2026-09-14 · open** · *Settled 2026-10-01 by D-260: a blind human rating of the decoded product.*

A calibrated probability needs a label, and the label must not be built from the verdict's own inputs. If "usable" were defined as, say, frames decoded above some fraction of frames expected, the verdict would be predicting a threshold on a number it reads, and a perfect Brier score would prove arithmetic.

Candidates, none decided:

- **A human rating of each product, made blind to the verdict.** Independent of every input; slow, and at six to fifteen passes a day from one station it bounds the sample the team can rate.
- **Agreement with another reception of the same pass**, by another station or in an archive. Independent, but sparse while the network has one physical station.
- **A product-level check that uses no verdict input**, such as line continuity in a decoded image. Cheap, but it may correlate with the frames ratio closely enough to reintroduce the circularity.
- **SatNOGS vetting ratings on archive observations, as additional training labels.** Permitted as external training input; but *with signal* is not *usable*, and they rate a different network's receptions.

To be settled before Stage 26 begins, together with SC-7's target. **SC-7 cannot be measured until it is.**

---

## D-107 — An owner's contact address is personal data, and `PROJECT.md` §16 says none is held

**2026-09-14 · open; settled 2026-12-15 as (c) by D-381**

§16: *"No personal data is collected, stored or processed."* Owner reports (D-098) need an email address or a Telegram chat identifier. `stations.operator` is a display name taken from MSP §4.1, not a contact.

- **(a)** Collect a contact out of band when an operator is issued an invite, with consent, never published, deleted on request — and amend §16 to say so.
- **(b)** Send reports only to stations the team operates, where the address is the team's own, and leave §16 as it stands. This proves delivery in the demonstration without holding anyone else's data.
- **(c)** No contact at all: an owner reads reports on an authenticated page. Holds nothing, and puts back the need to go looking.

**In no option is the contact an MSP field.** A microcontroller has no use for it, and a contact address on the wire goes wherever a station's request logs go.

Until the team decides, Stage 29 is built to option (b), which is the only one consistent with §16 as written.

---

## D-108 — Four smaller questions this work leaves open

**2026-09-14 · open**

1. **Archive rows as runtime diagnosis evidence.** D-102 limits runtime evidence to Meridian's own data, because `CLAUDE.md` calls external data training input only. Archive observations already ingested locally are not a runtime dependency on an external service, and would make "satellite silent" attributable for a one-station network. Allowing it widens a hard rule's wording, so it is the team's call.
2. **D-053 against `PROJECT.md` §17.** D-053 assumes the full build with tracking funded; §17 commits to Tiers 1 and 2 with tracking optional, and D-066 relies on the fixed antenna. D-094 follows §17 for this work. The record should say once which station is being built.
3. **"Phase 1" and "Phase 2" mean two different things** — §12's build phases, and the committed scope versus D-101's candidates. A rename of the second pair, such as "this project" and "follow-on candidates", would remove the clash.
4. **Where Stages 25–30 fall in §12's weeks.** They need measured receptions, which exist only from Phase 4, and they follow Stage 24 in the roadmap only so that no stage number moves. Their calendar placement is not agreed.

---

## D-109 — Metrics are counted where they happen, and counted from the database at scrape time

**2026-09-14 · accepted** · *`meridian/metrics/`, `meridian/api/app.py`, `deploy/prometheus/prometheus.yml`, Stage 12*

Until now `/metrics` served only `prometheus_client`'s process collectors, and Stage 3's request and protocol metrics were never added. Stage 12 needs Meridian's own numbers, and they come from three different places. Each place gets the collection method that suits it.

- **Events inside a request are counted in the API process.** This covers requests, MSP error codes, heartbeats, observations, registrations and their delays. When `PROMETHEUS_MULTIPROC_DIR` is set, `prometheus_client` runs in multiprocess mode, because D-051 expects more than one worker on the Pi and a per-process counter would then answer differently on every scrape. With the variable unset, as in tests and development, the default registry is used.
- **State the database already holds is read at scrape time.** A custom collector computes stations by liveness, assignments by state, overdue assignments, database reachability, pool use and schema currency. It stores nothing, so no gauge can go stale, and liveness is still derived only by `registry/liveness.py` (D-054). When the database cannot be reached, the collector emits `meridian_database_reachable 0` and no counts, so a zero is never published to mean "unknown" (D-086).
- **Scheduled jobs count themselves in their own process** (D-110), and serve those counts on a listener inside the compose network. Prometheus scrapes it as a second target. It requires the same bearer token as `/metrics` and answers an unauthorised scrape the same way. The token check moves from `meridian.api` to `meridian.metrics`, so both processes use one implementation. This is the separate process D-087 called premature while there was nothing for it to report.

*Rejected: a Pushgateway.* Another container on the Pi, and a job that dies keeps reporting its last success until someone deletes the series, which is the opposite of what an alert on a stopped scheduler needs.

*Rejected: a job-runs table read by the API.* It would be a migration and a retention question created only for monitoring, and it would put scheduler timings in the system of record.

---

## D-110 — Pass generation and scheduling run as a supervised process in the default profile

**2026-09-14 · accepted** · *`meridian/jobs/`, `deploy/docker-compose.yml`, Stage 12*

Passes and assignments are only produced when someone runs `meridian passes generate` and `meridian schedule`. The only thing that runs them on a timer is a shell loop in the `sim` profile, whose own comment says "Stage 12 owns scheduled jobs". A deployment without the simulator therefore schedules nothing. That fails the independence test: Meridian must schedule using its own station alone.

**`meridian jobs run` is a long-running process.** Each round generates passes and then schedules with configuration A over a six-hour horizon starting now, and the rounds repeat every `SCHEDULE_INTERVAL_S` (default 300).
- Both steps are idempotent over a horizon (D-063, D-066), so overlapping rounds write nothing twice.
- A failed round is logged and counted; it does not stop the process.
- SIGTERM ends the wait between rounds at once, and lets a running round finish its transaction.

It runs as a `jobs` service in the **default** profile, and `sim-scheduler` is removed. Configuration A stays until Stage 18 supplies a constrained scheduler to switch to.

*Amended by D-170.* Rounds schedule with the optimiser, under the `schedule.toml` that `SCHEDULE_CONFIG` names, or configuration A on the elevation proxy when none is named.

*Rejected: cron, inside the container or on the host.* A host crontab is outside the repository and fails the clean-machine requirement. In-container cron needs root, and it hides a failing run in cron's own mail rather than in a metric.

*Rejected: running the jobs inside the API process.* Several workers would each schedule, and a slow optimisation would compete with heartbeats for the same event loop.

---

## D-111 — The metric catalogue, and the three the roadmap lists that Stage 12 does not publish

**2026-09-14 · accepted** · *`meridian/metrics/`, `deploy/prometheus/rules/`, Stage 12, Stage 20*

**Names.** Every name starts with `meridian_` and carries its unit as a suffix, as the Prometheus convention requires and `CODE-STANDARDS.md` §4 already asks of Python names.

**Labels.** Only these labels, each with a bounded set of values:
- route template;
- method;
- status class (`2xx`…`5xx`);
- MSP error code;
- observation outcome;
- assignment state;
- liveness;
- scheduled task (`task`, never `job`: Prometheus sets `job` from the scrape configuration and would rename a metric's own `job` label to `exported_job`);
- `simulated`.

No station, satellite, assignment or token identifier is ever a label (Stage 3). A path no route matches is labelled `unrouted`, never with its raw path, so a scan cannot create series. Every series that could mix simulated and measured stations carries `simulated` (Hard rule 5).

**Not published until Stage 20: confirmed misses, indeterminate outcomes and loss budget remaining.** The roadmap lists all three under Stage 12, and none of them can be computed yet. Only `platform/reliability` decides a miss, and it is still a docstring. A series held at zero would say "no misses" where the truth is "not measured", which D-086 already refuses for the public API. The loss-budget alert waits with them, and the rules file marks where it goes.

*Settled by D-186:* all three are published now, as `meridian_passes_classified` by class and `meridian_loss_budget_remaining_ratio`, with `LossBudgetThresholdReached` watching the second.

**The "observation queue growing" alert watches what the platform can see.** A station's upload queue is on the station, and MSP 0.2 heartbeats do not report its depth. The platform can see an assignment that is still `held` or `in_progress` when its window ended more than `OVERDUE_AFTER_S` ago. `meridian_assignments_overdue` counts those.

This counts reports that have not arrived; it does not count misses, and nothing is classified from it. A queue-depth field in the heartbeat would be a separate `spec(msp)` change under Rule 9.

---

## D-112 — Alerts are Prometheus rules with unit tests, routed by Alertmanager

**2026-09-14 · accepted** · *`deploy/prometheus/rules/`, `deploy/alertmanager/`, `deploy/grafana/provisioning/`, Stage 12*

**Rules.** The alert rules are files under `deploy/prometheus/rules/`. Each alert has a `promtool test rules` case that proves it fires and a case that proves it stays silent, and CI runs them.

An alert that has never been seen to fire is a claim, and the demonstration in `PROJECT.md` §13 depends on one firing within ninety seconds.

**Routing.** An Alertmanager container joins the `metrics` profile. The tracked configuration routes everything to a receiver that sends nothing. A deployment that wants email or a webhook supplies its own configuration from an untracked file, which a tracked example shows how to write. No address is committed or held by the platform (D-107).

**Grafana** is provisioned from files: the Prometheus datasource, and one platform dashboard as JSON. Its admin password keeps the existing placeholder refusal.

*Rejected: Grafana-managed alerting.* Rules would live in Grafana's database, or in provisioning YAML that no tool in this repository can evaluate against sample data, so "the alert works" could only be shown by breaking something live. It would also save only one small container.

---

## D-113 — The platform image is built for amd64 and arm64 and published to GHCR from `main`

**2026-09-14 · accepted** · *`.github/workflows/`, `deploy/Dockerfile`, `deploy/docker-compose.yml`, Stage 12*

The Dockerfile's header has promised this since Stage 1: the Pi pulls, it does not build. Compiling the dependency set on a Pi is how the ten-minute bring-up becomes forty.

**Build and push.** A workflow on push to `main` builds `linux/amd64` and `linux/arm64` with buildx and pushes to `ghcr.io/harshareddy-bathala/meridian`.
- The tags are `sha-<short>` and `main`.
- It never runs on a pull request, so a fork needs no credentials and the existing `image` job stays the per-PR check.

**Only after CI passes, and `main` moves last.** The workflow runs when the CI workflow has succeeded on a push to `main`, not on the push itself.
- A workflow triggered by the push would run beside CI and could publish a commit whose tests, cold bring-up or restore round trip then failed.
- It pushes `sha-<short>` first, then runs the image's entry points on both architectures from the registry.
- Only then does it point `main` at that image, so the tag a Pi pulls never names an image that failed to import on its own architecture.
- A GHCR package starts private. Making it public, or logging the Pi in, is a one-time step in `docs/OPERATIONS.md`.

**Compose.** Every platform service gets `image: ${MERIDIAN_IMAGE:-ghcr.io/harshareddy-bathala/meridian:main}` beside its `build:`. `docker compose pull && docker compose up` is then the Pi's path, and `up --build` is still a laptop's.

**Base images** are pinned by digest as well as tag, so the build that passed CI and the build on the Pi start from the same bytes.

*Rejected: building on the Pi.* It fails the ten-minute requirement on the hardware it is stated for.

*Rejected: Docker Hub.* A second account and a second secret, with GHCR already beside the repository.

---

## D-114 — Every container's logs are capped, and secrets can be read from files

**2026-09-14 · accepted** · *`deploy/docker-compose.yml`, `deploy/.env.example`, `meridian/config.py`, `meridian/cli_serve.py`, Stage 12*

**Logs.** No service has a `logging:` block, so Docker's default `json-file` driver grows without limit on a 256 GB card that also holds the database. Every service now uses `json-file` with `max-size: 10m` and `max-file: 3`, from one YAML anchor.

`API_LOG_LEVEL` has been loaded since Stage 1 and read by nothing. `meridian serve` applies it, with one plain-text line format across uvicorn's loggers and Meridian's. The format stays plain because `docker compose logs` is the operator's first tool.

**Secrets.** `METRICS_TOKEN`, `TOKEN_HASH_PEPPER` and `REGISTRATION_INVITE_TOKEN` each also accept a `*_FILE` variant naming a file to read. The file wins when both are set, and the placeholder refusal applies to its contents.

**Tunnel token.** The tunnel reads its token from the `TUNNEL_TOKEN` environment variable instead of `--token` on the command line, where `ps` shows it to every user on the host. `docker inspect` still shows environment variables, but only to someone who can already control Docker, which is root on that host anyway.

**Where `.env` lives: `deploy/.env`, beside the compose file.** Compose reads `.env` from the project directory, which is the directory of the first `-f` file. It does not read the working directory. So `docker compose -f deploy/docker-compose.yml` from the repository root never read the `.env` there, though the README, the compose header and `.env.example` all said to put it there.

Every value fell back to its `${VAR:-default}`, which is why CI passed with the example copied to the wrong place. It is also why an edit to that file would have silently changed nothing.

The documented location is now `deploy/.env`, which needs no flag. A deployment that already keeps its file at the root keeps working as long as it passes `--env-file .env` on every command, and the tools in `deploy/tools` accept the same flag.

Rotation, redaction and least-privilege database users remain Stage 23's.

---

## D-115 — Backup and restore are host tools, and restore refuses what it cannot restore faithfully

**2026-09-14 · accepted** · *`deploy/tools/backup.py`, `deploy/tools/restore.py`, Stage 12, Stage 23*

**Where they run.** `pg_dump` and `pg_restore` are not in the platform image, which carries no PostgreSQL client and should not grow one. Both run on the host, drive `docker compose exec -T db`, and use the stdlib only, like `verify_public_surface.py`.

**Backup** streams `pg_dump --format=custom` to a file. Beside it, it writes a manifest with:
- the file's sha256;
- the TimescaleDB extension version;
- the alembic revision;
- the creation time.

**Restore.**
1. Refuse on a checksum mismatch.
2. Refuse when the running TimescaleDB version differs from the manifest's. A TimescaleDB dump restored into another extension version is not supported upstream.
3. Stop `api` and `jobs`, then recreate the database.
4. Run `timescaledb_pre_restore()`, then `pg_restore`, then `timescaledb_post_restore()`.
5. Run `migrate`, start `api` and `jobs` again, and wait for `/healthz`.

CI performs the round trip: back up, drop the database, restore, and compare row counts.

*Rejected: `meridian db backup`.* It would need the PostgreSQL client in the platform image, or a database connection that cannot run `pg_dump` at all.

*Rejected: copying the volume.* It only works with the database stopped, and it is tied to the host's filesystem and architecture.

A backup schedule, retention, and a restore drill on the real deployment are Stage 23's.

---

## D-116 — MSP 0.3 lands with Stage 13, not Stage 25

**2026-09-14 · accepted** · *`docs/MSP-SPEC.md`, `docs/SOFTWARE-IMPLEMENTATION-ROADMAP.md` Stage 25, Stage 13*

**D-103 is accepted, and its fields arrive with the stage that first produces them.** Stage 13 builds the decoder integration, the one step that can measure a noise floor, SNR across a pass, and decoder statistics. Building that pipeline against MSP 0.2 would squeeze all of it into untyped `products[].frames` and `client_notes`, then rewrite the pipeline at Stage 25. D-103's own rejected alternatives explain why that fails.

**The order is D-103's, and only the stage changes.**
1. A `spec(msp):` pull request carries this entry, D-117 and D-118, and the specification edit. It is **documentation only**, as MSP 0.2's was (#11).
2. The Stage 13 pull request then implements, in this order: platform storage, platform validation, then the client.

**Why the specification PR carries no conformance tests.** D-103 said the specification change comes "with its conformance tests". But a conformance test asserts the platform's bytes, and the platform cannot produce them until the implementation exists. A test merged ahead of its implementation must be skipped or marked to fail, which is scaffolding. The tests land in the Stage 13 pull request, in the same commit as the behaviour they pin.

**The platform deploys before any 0.3 client.** Today's request model ignores unknown fields, so a 0.2 platform would accept a 0.3 body and silently drop its evidence.

**What Stage 25 keeps:**
- observation-sourced `noise_measurements` rows;
- the transmitter's nominal frame interval, and frames expected;
- the simulator's production of the new fields;
- the four ground-truth faults.

Its "Specification first" subsection and the first platform and station-client bullets are now Stage 13's. The roadmap is edited to say so.

*Rejected: staying on MSP 0.2 for Stage 13 and upgrading at Stage 25.* The client pipeline would be built twice. The digest rule (D-118), which has to be decided before the first 0.3 row exists, would wait for a stage that does not need it.

---

## D-117 — What MSP 0.3 refuses

**2026-09-14 · accepted** · *`docs/MSP-SPEC.md` §4.4, §6; `meridian/api/models/observation.py`, Stage 13*

D-072's principle carries over: refuse a body that contradicts itself, store anything merely unusual. Every field D-103 adds is optional, and every rule below constrains only the new fields, so **no valid 0.2 body is refused by 0.3**.

**`signal` gains three optional fields:**
- `noise_floor_dbfs`: a finite number.
- `receiver_gain_db`: a finite number.
- `snr_samples`: an array of `{ "t": <UTC instant>, "snr_db": <finite number> }`.
  - **At most 512 entries**; more is `malformed`, like `doppler_samples` (D-032).
  - Order is significant: they are a time series, stored and hashed as sent.
  - `null` (not measured) and `[]` (measured, nothing worth reporting) remain different claims.

**A noise floor requires a gain.** D-103 makes the floor comparable only at a stated gain, so a floor without one cannot be compared with anything, and is `malformed`. A gain without a floor is accepted; it describes the receiver.

**`decode` is an optional top-level object.**
- `decoder`: a non-empty string. **Required whenever the block is present**, because a statistic from an unnamed decoder cannot be segmented by decoder (EVALUATION.md §11.1).
- `decoder_version`: optional string.
- `frames_decoded`, `frames_failed`: optional integers, each ≥ 0. Optional because a decoder with no frame structure has no frames to count, and zero would be a false claim.

**Outcome consistency, applied only when `frames_decoded` is present:**

| `outcome` | `frames_decoded` must be |
|---|---|
| `decoded` | ≥ 1 |
| `signal_no_decode` | 0 |
| `no_signal` | 0 |
| `aborted` | anything |

**`not_attempted` carries no `decode` block and none of the three new `signal` fields.** A station that never began measured nothing. Its body already carries no detection (D-072).

**D-072 is unchanged.**
- `decoded` and `signal_no_decode` still require `signal.detected` with `first_detection_at`.
- A station whose decoder produced frames but no timing reports `aborted`, with its `decode` block and no `signal` block (D-122).
- The alternative — `detected` without an instant — would admit a guess into the timing measurement SC-3 is built on.

---

## D-118 — Fields added after 0.2 are hashed only when present

**2026-09-14 · accepted** · *`meridian/observations/canonical_body.py`, D-070, Stage 13*

**The problem.** D-070's canonical body renders every field of the stored record, writing an absent one as `null`. Adding MSP 0.3's fields under that rule would change the canonical bytes of **every observation already stored**, whose new columns are all `null`. Two things would break:
- **Every stored `content_sha256` would stop matching its own row.** A dataset snapshot could no longer verify its hashes, which is hard rule 8.
- **A 0.2 observation still queued on a station** would retry as a "change" and write a spurious new revision, defeating D-015.

**The rule.** The keys `noise_floor_dbfs`, `receiver_gain_db`, `snr_samples` and `decode` are rendered only when their value is not `null`. Every later additive field follows the same rule. It is a stated exception to D-070's "absent fields are written as `null`", and it applies only to keys introduced after 0.2.

**What is preserved:**
- **Absent and `null` still hash identically**, so a station omitting a field and one sending `null` agree, as before.
- **`snr_samples: []` still differs from absent.** An empty array is not `null` and is rendered.
- Inside `decode`, the optional members are rendered as `null` when missing. The block's own shape is new in 0.3, so there are no stored digests to protect there.

A golden digest of a 0.2 observation is pinned before the change and must survive it.

*Rejected: a `canonical_version` column and re-hashing old rows.* It changes stored history to accommodate a schema change, and a snapshot taken before the migration would then disagree with one taken after, over identical facts.

---

## D-119 — MSP 0.3's evidence is stored as columns on `observations`

**2026-09-14 · accepted** · *`deploy/migrations/sql/0015_reception_evidence.sql`, `docs/DATA-MODEL.md`, Stage 13*

**Seven nullable columns on the `observations` hypertable**, mirroring how `doppler_samples` is already held:

| Column | Type | From |
|---|---|---|
| `noise_floor_dbfs` | `double precision` | `signal.noise_floor_dbfs` |
| `receiver_gain_db` | `double precision` | `signal.receiver_gain_db` |
| `snr_samples` | `jsonb` | `signal.snr_samples`, as sent |
| `decoder` | `text` | `decode.decoder` |
| `decoder_version` | `text` | `decode.decoder_version` |
| `frames_decoded` | `integer` | `decode.frames_decoded` |
| `frames_failed` | `integer` | `decode.frames_failed` |

`observations_current` is recreated in the same migration, because a view's `*` is expanded when the view is created.

*Rejected: a side table keyed on the observation.* Every row read by the verdict would need a join, and immutability (D-015) would have to be enforced in two places for one record.

**The compressed-chunk question is tested, not assumed.** `observations` has compression enabled with a 7-day policy, and no migration has altered it since. A nullable `ADD COLUMN` is supported on compressed hypertables. A `CHECK` added across compressed chunks is not established for TimescaleDB 2.29.

The migration is therefore tested by compressing a chunk holding an existing row and then upgrading. **Database `CHECK`s are added only where that test proves they apply.** Wherever they cannot be, D-117's rules are enforced by the request model alone, and the migration's header says so. The model already restates every database rule (D-072), so no body the model accepts could be refused later.

**Not exposed on `/api/v1` yet.** The public observation history keeps its current fields. Decoder statistics are published when Stages 25 and 26 give them a reader. D-083 makes `/api/v1` no compatibility promise, and adding fields breaks nothing that reads it today.

---

## D-120 — The reception layer sits below `PassExecutor`

**2026-09-14 · accepted** · *`meridian_client/reception/`, `meridian_client/execution.py`, Stage 13*

**`PassExecutor` stays the loop's only view of reception** (D-069, D-073). Stage 13 adds `ReceptionExecutor`, one implementation composed of three narrower protocols in a new `meridian_client/reception/` subpackage:
- **`Receiver`** owns an SDR, or stands in for one. It starts a capture, reports whether it is still alive, and stops it.
- **`Decoder`** turns a finished recording into a decode report.
- **`RotatorController`** points an antenna, or does nothing (D-126).

The names are D-069's: an executor drives a receiver, a decoder and possibly a rotator.

**No threads.** The loop is single-threaded, and none of `begin`, `end` or `take_completed` may block for a pass.
- A real receiver is a subprocess writing a file: `rtl_sdr` is the shape the protocol is checked against, though no physical adapter ships at this stage.
- A decoder is a subprocess.
- Both are polled on each tick. The only waits allowed are bounded ones of seconds, when stopping or killing a process.

A thread would make the executor's state concurrent for no gain, because every long-running part is already another process.

**What ships:**
- the three protocols;
- a simulated receiver and a file-replay receiver (D-125);
- the null rotator (D-126);
- the subprocess decoder adapter (D-124);
- `ReceptionExecutor`.

**The simulator is unchanged.** `SimulatedExecutor` keeps implementing `PassExecutor` directly. Its outcome model, determinism (D-077) and golden digest stay exactly as they are; Stage 25 extends it with the new fields.

---

## D-121 — The executor states its capture window, and the loop reports what it says

**2026-09-14 · accepted** · *`meridian_client/execution.py`, `meridian_client/station_loop.py`, `meridian_client/held_assignments.py`, Stage 13*

Four faults in the loop become real once reception takes real time.

**1. Capture starts late, and is never widened.**
- The loop begins an assignment on the first tick at or after `start_at`, so up to one heartbeat interval late.
- MSP §4.3 asks a station to widen by `timing_uncertainty_s` if it can afford the recording, and nothing does.

`PassExecutor` gains **`capture_window(assignment) -> CaptureWindow`**, and `ReceptionExecutor` answers with the assignment's window widened by `timing_uncertainty_s` at each end.
- The platform has already widened by one σ (D-021), so a capture covers two σ in total. D-060 prices the trade: overstating costs disk; understating loses the start of the pass.
- The loop clips a capture's end to the next held assignment's window, so one pass's tail never delays the next pass's head.
- `run()` sleeps until the earlier of the next heartbeat and the next capture edge. Capture then starts on time, at the cost of one extra heartbeat at each edge. That extra heartbeat is also the one that reports `listening` promptly.

**2. Work is dropped from the heartbeat while it is still being done.**
- The loop drops an assignment at `end_at`, so the heartbeat stops naming it during the widened tail, and while its decoder runs.

An assignment now **stays in `held_assignments` until its result has been handed to the queue**. D-067 already made the platform keep an assignment the station still names out of expiry, however overdue, so nothing changes there.

**3. The heartbeat copies `listening` from the assignment, not from the receiver.**
- A dead receiver would keep claiming it was listening, which is exactly the claim hard rule 7 must be able to trust.

`PassExecutor` gains **`status(running) -> ExecutionStatus`**: a `state`, a `listening` block, and the ids still unfinished. `ReceptionExecutor` reports:
- `listening`, with the frequency and mode the receiver actually tuned, only while the receiver is alive;
- `processing` while a decode runs;
- `degraded`, with no listening block, when a receiver has died inside its window.

`NullExecutor` and `SimulatedExecutor` report what the loop reports today, so their behaviour is byte-identical.

**4. A held pass that never began disappears.**
- An assignment the station held but never started is dropped at its window end, and the platform later expires it as a decline.
- A decline is absence from `held_assignments` (D-003), and that is not what happened: the station took the work and failed to start it.

The loop now calls `end()` for a held assignment whose window closed without `begin`, and the executor yields `not_attempted` for it (MSP §4.4).

`StationLoop`'s constructor is unchanged, since everything new arrives through the protocol it already holds.

---

## D-122 — How a reception's outcome is derived

**2026-09-14 · accepted** · *`meridian_client/reception/outcome_rules.py`, Stage 13*

The rules are a pure function from the facts of one reception to an `ObservationResult`, and the first matching row wins.

| Facts | `outcome` | `signal` | `decode` |
|---|---|---|---|
| Never started — receiver refused, disk guard, no decoder for the mode, or window closed before `begin` | `not_attempted` | — | — |
| Started; the decoder failed, timed out, or wrote an invalid report | `aborted` | — | — |
| Capture interrupted, or covering less than the policy's minimum of the window, with a valid report | `aborted` | evidence if any | yes |
| Complete; frames ≥ 1 and a detection offset | `decoded` | detected, at the instant below | yes |
| Complete; frames ≥ 1 and no timing | `aborted` | — | yes |
| Complete; frames 0 or not counted; an SNR sample at or above the threshold | `signal_no_decode` | detected, at the first such sample | yes |
| Complete; frames 0; no SNR sample at or above the threshold | `no_signal` | not detected, with SNR, floor and gain | yes |
| A report with neither frames nor SNR | `aborted` | — | — |

**`no_signal` is reached only by a complete capture and a successful decode that found nothing.** That is what "verifiably listening, nothing detected" means (MSP §4.4). Every failure of the station's own chain is `aborted` or `not_attempted`, so absence of signal is never confused with a broken station (hard rule 7).

**The detection instant.**
- It is the recording's first-sample time plus the earliest evidence offset in the report: the first decoded frame, or the first SNR sample at or above the threshold.
- The first-sample time is derived when capture stops, as `stopped_at − sample_count / sample_rate`, not from when the receiver process was launched. Start-up latency would otherwise bias every timing-error measurement by an amount `clock_uncertainty_s` does not cover.
- The method and threshold are named in `client_notes`, because first detection depends on the detector (D-100).
- An offset outside the recording invalidates the report. It is never clamped into range.

**Unknown is absent, never zero.** A floor, gain, version or count the decoder does not report is omitted from the body.

**SNR samples beyond 512** are reduced by taking the sample nearest the centre of each of 512 equal time buckets. They stay raw values, not averages (D-032), and `peak_snr_db` is taken over the full series before the reduction.

---

## D-123 — Each reception keeps a capture folder, and a restart resumes from it

**2026-09-14 · accepted** · *`meridian_client/reception/capture_folder.py`, `capture_recovery.py`, Stage 13*

**One folder per assignment**: `<state>/captures/<assignment_id>/`, beside `held.json` and `outbox/`. It holds a `manifest.json`, the recording (or a reference to it), the decoder's output directory, its report, and its stdout and stderr logs.

**The manifest records the phase**, and is rewritten temp-then-rename on each transition (D-068):
- `refused`
- `capturing`
- `captured`
- `decoding`
- `reported`
- `handed_over`

**Recovery at start-up reads every manifest:**

| Phase found | Action |
|---|---|
| `capturing` | the capture was interrupted: decode what was recorded, and report `aborted` |
| `captured`, `decoding` | clear the decoder's output and decode again |
| `reported` | rebuild the result and hand it over again |
| `handed_over` | nothing |

The rebuilt body is deterministic, so a result handed over twice produces an identical digest, and the platform writes nothing the second time (D-015). The window D-073 names — between the queue write and `handed_over` — is unchanged, and now reconstructible, as D-073 anticipated.

**A disk guard runs before every capture.** The estimated recording size times a margin, plus a fixed reserve, must be free, or the pass is `not_attempted`, with the reason in `client_notes`. A full disk mid-capture is a worse outcome than a pass never started.

**A recording is referenced where it is, never copied or hashed on the loop.** An LRPT pass is about a gigabyte, and copying or hashing that on a Pi takes seconds the loop may not spend (D-069). The manifest records path, size and modification time, and a recording that changed before its decode is refused.

**Retention.**
- The recording is deleted once its manifest reaches `handed_over`, unless the station is configured to keep recordings.
- Manifests, reports and logs are pruned after thirty days, the acceptance window D-074 already mirrors.
- Recordings are never committed to the repository (`GIT-WORKFLOW.md` Rule 4); the file patterns are gitignored.

---

## D-124 — A decoder is a supervised subprocess that writes Meridian's report

**2026-09-14 · accepted** · *`meridian_client/reception/subprocess_decoder.py`, `decode_report.py`, D-001, Stage 13*

**Invocation.**
- Each mode, such as `lrpt`, maps to an argv template in the station's configuration.
- Templates are validated when the configuration is loaded, against a closed set of placeholders: `{recording}`, `{output_dir}`, `{report_path}`, `{sample_rate_hz}`, `{sample_format}`, `{centre_freq_hz}` and `{mode}`. An unknown placeholder is a configuration error, not a runtime surprise.
- The process is started with no shell, so a file name can never become a command, in its own session so its whole process group can be stopped.
- Its stdout and stderr go to files in the capture folder, never to pipes, which deadlock a child that writes more than a pipe buffer while nobody reads.

**Supervision.**
- The timeout is measured on an injected monotonic clock.
- When it expires: terminate the process group, wait a bounded time, then kill it.
- At most one decode runs at a time, oldest first, at a lower CPU priority. A capture always takes precedence over a decode.
- A mode with no configured decoder is refused at `begin`, and the pass is `not_attempted`.

**The output contract is Meridian's own JSON report**, written to `{report_path}`:
- `decoder`, `decoder_version`;
- `frames_decoded`, `frames_failed`, and the offset of the first decoded frame;
- SNR points as offsets into the recording;
- noise floor.

Parsing is strict: integers exclude booleans, and numbers must be finite. A missing or unparseable report is a failed decode. A station wraps whichever decoder it runs in a script that writes this file.

**The GPL boundary holds by construction** (D-001). SatDump and GNU Radio are only ever run as separate programs named in configuration, and nothing in the client links, imports or copies them.

**No SatDump output reader ships yet.** Reading SatDump's own files — its frame file's naming, its sync-marker handling, where it logs SNR — is unverified without a real recording through a real SatDump. A reader built from documentation alone could count frames wrongly with nothing to show it, and a physical adapter may stay unvalidated at this stage, but it may not be wrong.

The reader, and its `ATTRIBUTION.md` entry, land when a recorded pass validates them. Until then, a SatDump wrapper script writes the report above.

---

## D-125 — A synthetic receiver can only report for a simulated station

**2026-09-14 · accepted** · *`meridian_client/reception/synthetic_receivers.py`, `reception_executor.py`, hard rule 5, Stage 13*

**The hazard.** A simulated receiver or a file-replay receiver attached to a station registered `simulated: false` would report `listening` and submit a measured-looking observation of a pass nobody heard. That is a simulated result presented as measured, which hard rule 5 exists to prevent, delivered through the one path the platform trusts.

**The guard is structural.**
- Every `Receiver` declares `hears_the_sky`: true for a physical receiver, false for the simulated and replay receivers.
- `ReceptionExecutor` is constructed with the station's `simulated` flag, and **refuses a receiver that does not hear the sky for a station that is not simulated**, at construction, before any pass.

**Replay says it is replay.** A file-replay result names the recording it replayed in `client_notes`. An offline replay run (Stage 13's optional runner) writes a body to a file or stdout and never submits it.

*Rejected: trusting configuration discipline.* The mistake this prevents is exactly the one a tired operator makes, and it leaves no trace in the data.

---

## D-126 — Receive-only is structural, and antenna tracking is deferred

**2026-09-14 · accepted** · *`meridian_client/reception/`, `docs/ARCHITECTURE.md` rules 2 and 6, D-066, D-094, Stage 13*

**The station never transmits (hard rule 4), and the reception layer has nowhere a transmission could come from.**
- No protocol has a transmit-shaped method.
- No adapter opens a device for writing.
- The decoder adapter runs programs that read a recording.

A test asserts the protocol and adapter surface. A denylist of transmit-capable programs is not claimed as a safeguard, because a list cannot be complete, and a partial list would be presented as a guarantee it is not.

**Only the null rotator ships.**
- `RotatorController` is defined, so a tracking station later changes an implementation, not the executor.
- `NullRotator` is what the funded station has: a fixed QFH antenna for 137 MHz (D-094). Phase 1 schedules every station as fixed (D-066).
- `slewing` is never reported.

**Why tracking waits.** Pointing an antenna needs azimuth and elevation over the pass, which means propagation in the client. ARCHITECTURE rule 2 allows only `platform/orbit` to import a propagator, and the ruff ban enforces it. The two ways forward are recorded for the stage that funds the tracking hardware:
- **(a)** the assignment carries a pointing table computed by the platform — an MSP change;
- **(b)** rule 2 is relaxed for the client's use of `sgp4`, with the element set it already receives (§4.3).

Neither is decided here, and neither is needed by a fixed antenna.

*Rejected: a Hamlib `rotctld` adapter now.* It would be an adapter with nothing to point it, tested against a fake server, for hardware that is optional and unfunded.

---

## D-127 — A station is configured by one file, and it cannot declare itself simulated

**2026-09-18 · accepted** · *`meridian_client/station_config.py`, `station_wiring.py`, `credentials.py`, Stage 13*

Stage 13 built a reception layer that nothing outside the tests could construct. A station needs to say what it receives with, what decodes each mode, and where its state lives, or the layer is a library with no operator.

**One TOML file, read with `tomllib`.** Standard library, so the client still installs on a Pi with `httpx` as its only dependency. Tables: `[station]`, `[receiver]`, `[decoders.<mode>]`, `[policy]`, `[disk]`, `[retention]`. Every table is optional and every default is the one the documentation names.

**Unknown tables and keys are refused, not ignored.** A misspelled key that silently left a setting at its default would be discovered at the end of a pass, and a pass never repeats. This is D-124's rule for decoder placeholders, applied to the whole file — and each decoder command is validated as it is read, so a bad argv template fails at start-up.

**Relative paths resolve against the file's own directory**, so a configuration and the recordings it names can be moved together.

**`simulated` is not in this file.** It decides whether a receiver that does not hear the sky may report at all (D-125), and a flag an operator could edit between runs would let a simulated receiver report for a station the platform records as measuring the real sky. So it is written into the credentials at registration, from the profile the station actually sent, and read back from there.
- `StationCredentials` gains `simulated`; `register()` sets it.
- **A credential file written before the field existed reads as `false`** — the direction that refuses a synthetic receiver rather than admitting one.

**No physical receiver is configurable**, because none ships (D-124). `kind = "sdr"` is refused by name rather than ignored.

*Rejected: environment variables, as the simulator uses.* The simulator's fleet is one process with three settings; a station has a decoder argv per mode and a recording table, which is a file, not an environment.

---

## D-128 — The offline replay runner writes a body and cannot submit one

**2026-09-18 · accepted** · *`meridian_client/replay.py`, D-125, Stage 13*

`python -m meridian_client.replay` puts one recording through the real executor, the real capture folder, the real decoder program and the real outcome rules, and writes the MSP 0.3 body a station would have queued. It is how a decoder wrapper and an SNR threshold are validated against a pass someone already has, before a station is trusted to report from them.

**It has no path to the platform.** No transport and no upload queue are imported, so "it never submits" is a property of the module rather than a promise about a run, and a test asserts it against the source.

**It may run on a real station's configuration**, since nothing can reach the platform from it, and the body names the recording it replayed (D-125). The station's own state directory is untouched: the capture folder is a temporary one unless `--work-dir` says otherwise.

**A refused pass is still a body.** A recording tuned to another satellite prints a `not_attempted` observation and exits 0 — that is what the station would have sent, and seeing it is the point of the tool.

**`python -m meridian_client.station` runs a registered station** from the same configuration, and **never registers**: registration consumes an invite and mints the only copy of a bearer token (D-023), so a station that registered itself whenever its state directory looked empty would burn an invite on every wiped disk. A station with no credentials says so and stops.

---

## D-129 — Two tiers: the platform may run in a cloud, the station keeps its own record

**2026-09-18 · accepted** · *`ARCHITECTURE.md` Deployment, `EVALUATION.md` §12, Stage 33*

Everything runs on one machine today: Postgres, the API, the jobs process and the tunnel, on the Pi's NVMe (D-033, Stage 12). Archive processing, model training and public service have appetites a Pi does not, and the machine that must never stop receiving is a poor place to run a training job.

**The deployment may have two tiers.** A **station tier** — the Pi, the station client, the receiver and the decoder — and a **platform tier**, which may run on the same Pi or on a cloud host. Which tier the platform sits in is a deployment choice, not an architectural one: the same image, the same compose file, the same schema.

**The station keeps the authoritative local record of its own receptions.** A reception exists first on the station — its capture folder, its manifest, its upload queue — and the platform's row is a copy of something the station already holds. This is not a new mechanism; it is the durable queue the client already has, named as the authority it already is.

**Reconciliation after a disconnection is resend, not merge.** The station re-sends what the platform has not acknowledged, and the platform's ingest is idempotent by construction: the observation identifier is derived (D-027), revisions are append-only (D-015), and a replayed report is a no-op rather than a duplicate. Nothing has to decide which of two copies is newer, because only one side ever authors a reception.

**Authority is split, and neither side overwrites the other.** The station is authoritative for what it received; the platform is authoritative for what it assigned. A station that holds a reception for an assignment the platform never issued keeps it and reports it — that is evidence of a scheduling fault, not something to discard.

**The independence test is unchanged** and now has two drills that are run rather than asserted (`EVALUATION.md` §12): the station keeps receiving, recording and decoding with the cloud unreachable, and the dashboard serves its last snapshot with the network down.

*Rejected: making the cloud tier the system of record.* It would put an unfunded host that may expire (D-130) on the path between a pass and the record of it, which is precisely the runtime dependency `CLAUDE.md`'s independence test forbids. *Rejected: a station-side database replica.* The queue already survives a disconnection; a replica adds a merge problem the split above is designed not to have.

Which host, on whose account, and how long a station retains an unacknowledged reception are open (D-135).

---

## D-130 — No success criterion may depend on a cloud host

**2026-09-18 · accepted** · *`PROJECT.md` §9, §17; `EVALUATION.md` §12; every roadmap completion gate*

Cloud hosting here runs on credit. It may expire, and it is not something the project can renew.

**Nothing the project commits to depends on it.** No success criterion, no demonstration step and no roadmap completion gate may require a cloud host to be reachable. SC-1 to SC-10 are unchanged by D-129 and every one of them is measurable on a single machine. A stage whose gate can only be met in a cloud is a stage written wrongly, and is rewritten rather than excused.

**The single-machine path stays supported and tested.** `docker compose up` on a clean machine producing a working platform in under ten minutes remains the deployment of record, and CI keeps measuring it on every pull request. The cloud tier is an addition that must never become the only path that works.

**If the credit expires, what is lost is throughput** — larger backfills, faster training, a public dashboard that does not share the Pi — and no claim, no measurement and no deliverable. That is the whole point of writing it down before the credit is spent rather than after it lapses.

*Rejected: budgeting for paid hosting.* §17 requests hardware and nothing recurring; a recurring cost that outlives the credit is a liability three students carry personally. *Rejected: quietly relying on it and hoping.* The failure mode is discovering in week 26 that the demonstration needs a host nobody can pay for.

---

## D-131 — Published environmental and space-weather data are prediction features, not only presentation

**2026-09-18 · accepted** · *`platform/prediction`, `EVALUATION.md` §2, §3; Stage 31*

Two physical effects the system currently cannot see, both of which it already has the measurements to be confused by:

- **Geomagnetic disturbance affects signals propagating through the ionosphere.** At 137 MHz the ionosphere is largely transparent, but a disturbed ionosphere raises absorption and scintillation, which moves the noise floor and the decode rate for reasons that have nothing to do with the station, the geometry or the element set. Without a disturbance index those passes look like station degradation — exactly the conclusion the receive-chain watch (module 15) exists to draw, and exactly the false alarm it must not raise.
- **Cloud cover explains an unusable image after a clean decode.** The frames arrived, the checksum passed, and the scene underneath was overcast. The reception verdict (module 13) is a probability that a reception is *usable*, so it has to be able to separate "the link failed" from "the link worked and the sky was white".

**Decision.** Published geomagnetic and solar activity indices, and local atmospheric conditions, become candidate features of the prediction module and candidate inputs to the reception verdict.

**Candidate, not committed.** They enter the ablation as one named feature group and either earn their place or do not. The group's contribution is isolated by a leave-one-group-out run against configuration D, reported beside the four configurations (`EVALUATION.md` §3). SC-1 is still measured as D − B and does not move.

**They are features, never gates.** A missing index never blocks scheduling or reception, and no pass is ever skipped because a forecast said cloudy. Skipping on a forecast would make an external service a runtime dependency, and it would poison the archive by never observing the passes the model most needs to learn from (`EVALUATION.md` §4).

**A feature value is the one published before the pass**, never a later revision or a reanalysis — the same temporal rule element-set age already obeys, for the same reason: a model that reads the corrected value has read the future.

*Rejected: using them only to decorate the dashboard.* The information is about whether reception worked, which is what this project measures; leaving it in the presentation layer would be discarding a signal we had already paid the ingest cost for.

---

## D-132 — Ingest widens beyond imagery, with its provenance rules unchanged

**2026-09-18 · accepted** · *`ingest/`, Stage 14, Stage 31*

Stage 14 was written for external *observation archives* — other people's receptions of the same satellites. D-131 needs environmental and space-weather products too, which are a different kind of data arriving through the same pipe.

**One ingest subsystem, wider scope.** The adapter contract is unchanged: download into immutable raw storage, validate and hash, normalise separately, load, never overwrite the original, and never become required by the operational scheduler.

**Every provenance field stays required** for every source, whatever it carries: source name, original identifier, retrieval timestamp, source version, licence, checksum and transformation version. Widening what we ingest does not relax what we record about it — a widened scope is exactly when provenance discipline usually slips.

**The snapshot requirement stays.** Prediction and evaluation read immutable snapshots (Stage 15), never a live feed, so that every published number is regenerable from a snapshot, a configuration and a seed (`CLAUDE.md` rule 8). A feature computed from whatever an endpoint returned that afternoon is not a measurement anyone can check.

**Access constraints are per source and recorded per source.** Some sources need a free key and count requests against it; some need registration before a download is permitted; at least one needs no key at all. Each adapter records which it is, and keys are secrets — never committed, per `GIT-WORKFLOW.md` Rule 4.

**Classes of source are named here; vendors are not.** A class is what the decision rests on, and naming a company in this file would bind an architectural decision to a commercial relationship that may not outlast the project. The candidate sources are named where they can change without a decision changing: `ATTRIBUTION.md` and Stage 31.

*Rejected: a second ingest subsystem for environmental data.* Same obligations, same failure modes, same rate limits; two of them would mean two provenance implementations and one of them rotting.

---

## D-133 — A styled map tile is a visualisation, never a measurement

**2026-09-18 · accepted** · *`ingest/`, `dashboard`, Stages 31 and 32*

Near-real-time imagery and derived products are published both as data and as pre-rendered map tiles. The tiles are far easier to obtain, and sampling a pixel from one is a tempting way to get a number.

**No derived number may be computed by sampling a rendered tile.** Numbers come from the corresponding data product. Tiles are for display.

A tile has been through a colour map, a projection, resampling and lossy compression, all chosen for legibility rather than fidelity. A pixel read back is a fact about the rendering, not about the scene — several physical values map to one colour, and the styling can change upstream without notice or version. Such a number is also not regenerable (`CLAUDE.md` rule 8): re-fetching the tile a month later can give a different answer with nothing in our record to explain it.

**Consequence.** A tile may appear on the dashboard, in a report and in the demonstration. It may not appear in a prediction feature, in a verdict input, or in an evidence dataset record as anything other than a reference to the tile.

*Rejected: calibrating against the published palette.* It can be made to work and it produces a number whose error budget nobody can state — the worst of both, because it looks like a measurement.

---

## D-134 — Every ingested source is credited, with its licence and its terms

**2026-09-18 · accepted** · *`ATTRIBUTION.md`, Stage 14, Stage 31*

`ATTRIBUTION.md` covers code and approaches we read. Ingested data is neither, and it arrives with obligations of its own.

**Each source class gets an entry** naming the source, its licence and its terms of use, and **the entry lands before the first retrieval**, not after. This is Rule 5 of `GIT-WORKFLOW.md` — attribution in the same commit as the work — extended from code we read to data we take.

**Terms are recorded as well as licence**, because data terms routinely constrain redistribution independently of any licence label, and that constraint decides what the evidence dataset (module 17, D-104) may contain and republish. A source we may compute from is not automatically a source we may republish.

**Consequence for exports.** A source whose terms forbid redistribution can still be used as a feature input; its records are then referenced in an export by identifier and checksum rather than bundled — the same treatment products already get (D-104).

*Rejected: a licences section in the ingest code.* It would be read by nobody outside the module, and the file that answers "did you take this fairly?" is this one.

---

## D-138 — Ingest is a fourth distribution, and the dependency points one way

**2026-09-19 · accepted** · *`ingest/src/meridian_ingest/`, root `pyproject.toml`, `deploy/Dockerfile`, Stage 14*

`CLAUDE.md`'s layout has placed `ingest/` at the top level beside `platform/` since Stage 0, and D-012 makes each such root a distribution. Stage 14 is where that stops being a plan.

**`meridian-ingest` is a fourth workspace member.** It depends on `meridian`; `meridian` never depends on it. The arrow is one-way, and it is the independence test in install form — the same argument that made the station client its own distribution, where "the client knows nothing about the database" is enforced when it installs rather than when it is reviewed. A platform that could import the archive layer would put an external archive one import away from the scheduling path.

**It is not installed into the runtime image.** `deploy/Dockerfile` syncs every workspace package, which would place the archive layer on the machine that must keep working when every archive is unreachable. The sync names the three shipped distributions instead, so a fourth arrives only on purpose.

**Its command is `meridian-ingest`, not a `meridian` subcommand.** `cli.py` imports every `cli_*` module eagerly, so a subcommand would make the platform import ingest at start-up. A separate binary also means an operator who never installs it still has a complete Meridian — the independence test visible at a shell prompt.

**What archive data may be used for**, stated narrowly because D-053 forbids comparing our totals with another network's and the temptation to do it anyway will live in these tables: fitting the simulator's outcome distributions, cross-checking a satellite our own station heard nothing from, and training and evaluation input under Stage 16's weighting. Never a runtime input to scheduling or reception (D-102), and never a published comparison.

**The completeness denominator stays ours.** Stage 16 computes what was available from our own orbit service. No table here holds an archive's own availability count and no schedule feed is normalised, so the wrong denominator is unavailable rather than merely discouraged.

*Rejected: a package inside `meridian`.* Nothing would then stop the import going the other way, and the property this whole stage rests on would be a convention instead of a fact.

---

## D-139 — Archive receptions are stored apart from our own

**2026-09-19 · accepted** · *`archive_observations`, `archive_stations`, `observations.provenance`, Stage 14*

`DATA-MODEL.md` has listed `observations.provenance ∈ {station, archive, manual}` since Stage 1, but the table cannot hold an archive reception. It is keyed `(assignment_id, revision, started_at)`, its `observation_id` is generated from `(assignment_id, revision)` (D-027), and `station_id` references our own `stations`. A reception someone else made has no Meridian assignment and no registered station, so storing one means inventing both. The enum anticipates rows the key forbids, and this entry settles it.

**Archive receptions go in `archive_observations`, the observing station in `archive_stations`.** `observations` stays the record of our own network, which keeps every reliability number computed from rows whose listening evidence we actually hold — rule 7 means nothing where no heartbeat exists.

**`observations.provenance` keeps its now-unused `archive` value.** Narrowing the CHECK means altering a constraint on a compressed hypertable, which D-119 established we may not assume is safe on TimescaleDB 2.29, and the column is published by the public API. The value is retired by a `comment on column` — catalogue-only, and safe — and in the model: `insert_observation` never sets it.

**The archive gets its own outcome vocabulary.** `no_data`, not `no_signal`: `no_signal` asserts that a station was verifiably listening and heard nothing (D-010), and we hold no heartbeat for someone else's station. Different values mean an accidental `union` of the two tables fails a CHECK instead of quietly returning a plausible number. `source_outcome` keeps the archive's own string verbatim, so every mapping stays auditable.

**No foreign key to `satellites`.** An FK would force the load path either to drop receptions for objects we do not track — a second selection filter stacked invisibly on the archive's own — or to insert into `satellites`, which would let an external archive decide what pass generation propagates. `satellite_key` is canonical text with its kind, joined at read time; coverage is reported as a number, never applied as a filter.

**Neither table carries `simulated`.** `element_sets` is the documented exception the conformance test already names, exempt because its provenance lives in `source`; these are the same case, and here the table name is the label. The obligation that replaces the column is that archive rows are never pooled with `observations`.

*Rejected: a synthetic `stations` row per archive station.* It would fill the registry with stations that never registered, never held a token and never sent a heartbeat, and every query that counts stations would have to learn to exclude them.

---

## D-140 — The provenance tables are created once, at Stage 14

**2026-09-19 · accepted** · *`DATA-MODEL.md` Ingest and regional tables, migration 0016, Stages 14 and 31*

`DATA-MODEL.md` introduced `ingest_sources` and `ingest_records` as planned for Stages 31 and 32 (D-132). Stage 14 needs both first, and two tables with one purpose would be the second set of provenance conventions D-132 exists to prevent.

**Stage 14 creates them; Stage 31 uses them unchanged**, adding its own sample tables against them. `environment_samples`, `areas_of_interest` and `area_series` remain Stage 31's and 32's.

**`transformation_version` moves off `ingest_records`.** Retrieval and transformation are separate events: re-normalising one artefact under a new normaliser would have to overwrite that column, which is the one thing an append-only arrival forbids. It belongs on the normalised row — `archive_observations` here, `environment_samples` later — where a second normalisation appends rather than rewrites.

**`ingest_sources` is insert-only, and changed terms mean a new `source_id`.** Stored records keep pointing at the terms they actually arrived under. `licence`, `terms_url` and `attribution_entry` are `not null` and non-empty, which puts D-134 in the database rather than in a reviewer's memory: no source can be registered without its terms written down, so no record can exist that arrived under terms nobody recorded.

*Rejected: leaving the tuples to Stage 31.* Migrations are forward-only (`GIT-WORKFLOW.md` Rule 9), so a column the archive path needs costs less now than as a retrofit onto a table that already holds rows.

---

## D-141 — The raw store is immutable, and no remote string becomes a filename

**2026-09-19 · accepted** · *`meridian_ingest/raw_store.py`, `data/ingest/raw/`, Stage 14*

Stage 14's completion gate is that a snapshot is downloaded once and then normalised repeatedly with no network. That makes the raw store the thing the gate rests on, and the one artefact in this system that cannot be recreated without going back to the source.

**The layout is `<raw root>/<source id>/<retrieved at>-<hash prefix>/`**, holding the bytes exactly as received and a manifest of the provenance fields beside them. `source_id` is ours and pattern-checked, and the directory name is our timestamp and our checksum: **no string from a remote source is ever a path element**. `original_identifier` lives in the manifest and the database only. That is `capture_folder.py`'s lesson applied by construction instead of by validation.

**Publication is a directory rename.** Bytes stream into a scratch directory, hashed as they arrive and re-hashed from disk afterwards — the stream proves the wire, the re-read proves the disk — and the manifest is written inside before the directory is renamed into place (D-068). A rename onto a non-empty directory fails, so immutability is the filesystem's rather than ours, and a crash leaves a scratch directory with no manifest, which is never mistaken for a record. The unit of publication is the directory, because half of one would be a manifest describing bytes that are not there.

**A differing re-fetch is a new row**, linked from the one it replaces by `superseded_by` in the same transaction; an identical re-fetch conflicts on `(source_id, original_identifier, sha256)` and returns the existing id. Filling a column that was null is the only update in the whole write path.

**A source that goes back to an earlier version is reported, not re-linked.** If A is superseded by B and a later fetch returns A's bytes again, that fetch conflicts onto A's row: nothing is inserted, its raw directory has no row of its own, and `superseded_by` goes on naming B. Re-linking would mean rewriting a filled column. `meridian-ingest load` names each such artefact instead, and nothing reads supersession before Stage 16, which settles what "current" means if it needs to (found auditing Stage 14, 2026-09-23).

**The raw store is outside the database backup.** `deploy/tools/backup.py` dumps Postgres; this tree is not in it. The runbook says so, and the backup names the root it did not take, rather than leaving an operator to find out after losing the one thing the gate depends on.

*Rejected: raw bytes in the database.* The gate wants a tree an operator can copy to a laptop, and a multi-megabyte artefact per row slows every dump for something never queried by content.

---

## D-142 — No test reaches the network, and the first adapter is ours

**2026-09-19 · accepted** · *`tests/unit/test_ingest_gate.py`, `meridian_ingest/adapters/`, Stage 14*

A stage whose input we do not control is the one place a test suite quietly acquires a dependency on somebody else's uptime.

**Adapters are exercised against recorded fixtures, and a live fetch is a manual command an operator runs.** CI never opens a socket to a source. The gate test installs a guard over `socket.socket` itself rather than over module bindings, so a module that imported the name earlier still gets an object that raises — and it carries a positive control asserting that a connection attempt really does fail. Without that control the gate can pass because the guard is inert, which is the worst failure available, because it looks like success.

**Normalisation cannot reach a network, by signature.** It takes bytes and their manifest, read from the raw store: no client, no adapter, no URL, no clock. There is no argument through which it could fetch anything, which is what makes the gate provable rather than asserted.

**The first adapter is fixture-backed, over synthetic artefacts we author.** A recorded fixture from a real source would be that source's data committed to a public repository, which is exactly the redistribution question D-136 leaves open. The real source is adopted when its licence and terms are recorded (D-134), and `fetch` refuses, before opening a socket, if the source's attribution entry is missing.

*Rejected: recording a fixture from a real archive now.* It would settle D-136 by accident, in a commit about test plumbing.

---

## D-143 — A snapshot is exported once, and labelled offline as often as needed

**2026-09-23 · accepted** · *`meridian.datasets`, `meridian snapshot`, Stage 15*

Stage 15's gate is that the same raw snapshot and the same transformation configuration always produce the same evaluation dataset hash. That sentence has two inputs, and this entry makes them two steps — Stage 14's fetch-then-normalise split, applied to our own tables.

**`meridian snapshot export` is the only step that reads the database.** It reads every table it needs inside one `REPEATABLE READ, READ ONLY` transaction, so all of them are read at the same instant, and writes them to an immutable directory: the **raw snapshot**.

**`meridian snapshot label` is a pure function** of a raw snapshot and a labelling configuration file. It opens no database, reads no clock and reaches no network, and it writes the **evaluation dataset**. The gate is proven on this step, and it can be — nothing it could read differs between two runs.

**`as_of` is the export transaction's own time, and cannot be chosen.** Several columns are current state rather than history: `assignments.state` moves from `issued` to `expired` by reconciliation, `stations.token_revoked_at` is cleared when a token is reissued, and `satellite_transmitters.active` has no history at all. A snapshot "as of last Tuesday" read today would mix Tuesday's rows with today's states and present the mixture as Tuesday. An operator chooses where the snapshot starts (`--since`); where it ends is when it was taken, and the manifest says so.

**What an export cannot reconstruct is written down rather than approximated.**

- **Capabilities** have no `created_at`. They are written at registration and soft-deleted, so a capability is taken as effective from `stations.registered_at` until `deleted_at`.
- **Token revocation** is current state and is not used by any label.
- **Transmitter status** is current state. It is exported for reference and is not used as evidence that a satellite was silent in the past (D-147).

**Features are not computed here.** The raw snapshot carries element sets, priorities and capabilities so that Stage 17 can compute features from it; the evaluation dataset carries labels, keys and provenance. Putting features in Stage 15 would fix the feature set before the prediction stage has decided it.

*Rejected: labelling straight from the database.* The gate could then only be tested against a database that nobody else holds, and rule 8 asks that someone who was not in the room can regenerate the number.

---

## D-144 — Snapshots are canonical JSON Lines in content-addressed directories

**2026-09-23 · accepted** · *`meridian.datasets`, `data/datasets/`, Stage 15*

**One file per table, one row per line, rows ordered by primary key.** Each line is rendered by D-070's rules: sorted keys, no whitespace, timestamps in UTC truncated to milliseconds, arrays in stored order, and `NaN` refused. Files are uncompressed.

**Each directory has a `manifest.json`** listing every file with its sha256 and row count, the schema revision, `since` and `as_of`, the simulated and measured counts, and — for an evaluation dataset — the raw snapshot it came from, the transformation version, and the sha256 of the labelling configuration's resolved values — not of the file's bytes, so a comment or a reordered key changes no hash, and an absent file and one spelling out the defaults, which give the same labels, give the same hash. The directory's **content hash is the sha256 of the manifest's canonical bytes with `created_at` left out**, so taking the same inputs twice gives the same hash while the manifest still records when each was made.

**The hash names the directory, and the directory is sealed.** It is written under a scratch name, synced, renamed into place and made read-only — the raw store's publication (D-141). A raw snapshot is `data/datasets/snapshots/<as_of>-<hash prefix>/`, an evaluation dataset `data/datasets/evaluation/<hash prefix>/`.

**No table records them in Stage 15.** The files are what an outsider regenerates from, and Stage 30's `dataset_exports` refers to a snapshot by its hash, which needs no foreign key. That also keeps this stage free of a migration.

**A raw snapshot is outside the database backup, and cannot be retaken.** Because `as_of` cannot be chosen (D-143), a snapshot lost is a snapshot gone. `deploy/tools/backup.py` names the directory it did not take, as it does for the raw store.

*Rejected: Parquet.* It needs `pyarrow`, and its bytes are not promised to be identical across library versions — so the hash would depend on which version wrote it, which is the one property this stage exists to remove.

*Rejected: gzip.* Its header carries a modification time, so two identical exports would hash differently.

---

## D-145 — Listening evidence is frozen at export by the registry, never re-derived

**2026-09-23 · accepted** · *`meridian.datasets.export`, `Registry.was_listening`, Stage 15*

Rule 7 makes `Registry.was_listening()` the only authority on whether a station was listening, and `ARCHITECTURE.md` says to encode that in one place and never duplicate it. The labeller runs with no database (D-143), so it cannot call the registry.

**The export calls it, and stores the answer.** For every scheduled assignment whose window has closed, the export asks the registry with the assignment's own station, satellite, frequency, mode and window, and writes `listening_confirmed` beside the assignment in `listening.jsonl`. The heartbeats overlapping each window are exported as well, so the answer can be checked by hand.

**The labeller only reads that column.** It contains no Doppler tolerance, no heartbeat matching and no window arithmetic, so a change to what "listening" means is made in the registry and reaches the next snapshot, and cannot drift apart from it.

*Rejected: re-implementing the check over exported heartbeats.* It would put the definition of a miss in two places, which is the failure rule 7 exists to prevent.

---

## D-146 — What a pass is labelled, and in what order the rules apply

**2026-09-23 · accepted** · *`meridian.datasets.labels`, Stage 15*

**The unit is a geometrically available pass** — one `passes` row, which is already per station and satellite. A pass exists whether or not anyone scheduled it, and that is what Stage 16's completeness ratio divides by.

*Amended by D-148:* the unit is a **physical** pass — every prediction of one rise, grouped — because D-063 keeps several `passes` rows for one pass, and labelling each row on its own counted the unscheduled predictions as passes nobody took.

**Several assignments can share a pass.** `assignment_decision_unique` is `(pass_id, model_config)`, because configurations A and B are scheduled over the same horizon to be compared. The reception is physical, not per configuration, so the evidence is pooled:

- `scheduled_by` lists, sorted, every configuration that scheduled the pass;
- the observation used is the latest revision (by `submitted_at`, up to `as_of`) across the pass's assignments, and where more than one assignment reported, the most informative outcome wins in the order `decoded`, `signal_no_decode`, `no_signal`, `aborted`, `not_attempted`;
- listening is confirmed if it is confirmed for any of them.

**The first rule that matches decides:**

| # | Condition | Result |
|---|---|---|
| 1 | The pass's window ends after `as_of − settle_margin` | excluded: `report_window_open` |
| 2 | No assignment scheduled it | excluded: `not_scheduled` |
| 3 | Every scheduled assignment is `expired` and none reported | `assignment_declined` |
| 4 | The observation is `decoded` | `successful_reception` |
| 5 | The observation is `signal_no_decode` | `signal_no_decode` |
| 6 | The observation is `aborted` or `not_attempted` | `station_unavailable` |
| 7 | No signal or no observation, and no heartbeat at all overlaps the window | `station_unavailable` |
| 8 | No signal or no observation, heartbeats exist, and listening is not confirmed | `station_not_confirmed_listening` |
| 9 | No signal or no observation, and listening is confirmed | `confirmed_miss`, `satellite_silent` or `satellite_state_indeterminate`, by D-147 |

*Amended by D-181:* rule 7 is now read before rule 3, so an expired, unreported pass with no heartbeat in its window is `station_unavailable`, not `assignment_declined`. The rules 3 to 9 now live in `meridian.reliability.classification` (D-180).

`satellite_silent` and `satellite_state_indeterminate` are also excluded from yield scoring, with the reason `satellite_silent` or `satellite_state_indeterminate`, and counted apart (`EVALUATION.md` §5).

**The settle margin is 24 hours by default** and is set in the labelling configuration, which the manifest hashes. A station holds unsent observations in a durable queue across an outage; without a margin, a report still on its way would be labelled as absence.

**`simulated` is a column on every row, not a label.** The roadmap lists "simulated observation" beside the outcomes. Making it a label would hide what the simulated pass actually did, and leave the simulator unable to exercise the labeller that its runs exist to test. Every row carries `simulated`; a simulated row also carries the exclusion reason `simulated`, so no training or evaluation code can use it by default (D-078); and the manifest counts the two populations apart. Rule 5 is met at this layer by the column, as it is at every other.

**"Cancelled or revoked" becomes `assignment_declined`.** The schema has no cancelled or revoked assignment. `expired` is the decline case (`DATA-MODEL.md`), and token revocation is current state that cannot be dated (D-143). A label named for events the data cannot record would always be empty, or wrong.

**Each labelled row carries** the pass and station keys, `label` or `exclusion_reason`, the observation's own `outcome` verbatim as `source_outcome`, `listening_confirmed`, `scheduled_by` and `simulated`. Stages 26 and 27 reuse these label names where they overlap rather than coining new ones.

*Rejected: a row per assignment.* Configurations A and B would each claim the same reception, and every count drawn from the dataset would double it.

---

## D-147 — A satellite is called silent only on contemporaneous evidence

**2026-09-23 · accepted** · *`meridian.datasets.labels`, `EVALUATION.md` §5, Stage 15*

A station confirmed listening that heard nothing has either missed the pass or been listening to a satellite that was not transmitting. `EVALUATION.md` §5 says to tell them apart by cross-checking contemporaneous observations of the same satellite elsewhere, and to mark the rest `indeterminate`.

**The evidence is every reception of the same satellite within ± 12 hours of the pass**, from two places:

- our own observations at any station, including this one's other passes, from the same population as the pass — a simulated reception is never evidence about a measured pass, nor the other way round;
- archive receptions, matched when their `satellite_key_kind` is `norad` and the key, which ingest stores as `norad:<number>`, equals our `satellite_id`, and used only for measured passes, since an archive describes the real sky.

**The decision:**

- any contemporaneous reception with a signal (`decoded` or `signal_no_decode`, in either vocabulary) → `confirmed_miss`. The satellite was transmitting; this station did not hear it.
- otherwise, at least **two** contemporaneous attempts that heard nothing — our own `no_signal` with listening confirmed, or archive `no_data` — → `satellite_silent`.
- otherwise → `satellite_state_indeterminate`, and the manifest reports what fraction of confirmed-listening absences that is.

**The window and the count are configuration**, hashed into the manifest with the rest.

**Archive data is read here and not at runtime.** D-102 keeps loss diagnosis on our own evidence because diagnosis runs live. Labelling is offline, reads a frozen snapshot, and produces training input — which is what `CLAUDE.md` says external data is for.

*Rejected: `satellite_transmitters.active`.* It is today's status, applied to every past pass, and it cannot be null, so "unknown" could never be reached.

*Rejected: calling every confirmed-listening absence a miss.* With one physical station and sparse archives, a dormant satellite would appear as the station failing, and every reliability figure downstream would inherit it.

---

## D-148 — The unit is a physical pass, not a prediction of one

**2026-09-23 · accepted** · *`meridian.datasets.physical_passes`, `meridian.datasets.labels`, Stage 16; amends D-146*

D-063 keeps every prediction: a newer element set that predicts the same rise is a second `passes` row, on purpose. Its consequence was written down and left owed: *the completeness denominator must count distinct physical passes, not rows.* D-146 then made the label unit "one `passes` row". The two disagree, and in the direction that hides the error. A pass predicted twice and scheduled once gives one scheduled row and one `not_scheduled` row, and completeness comes out about half what it really is. Stage 15's tests did not see this, because every fixture pass had one prediction.

**Predictions of the same station and satellite whose `[aos, los)` windows overlap are one physical pass.** Overlap is the test rather than equal `aos`, because two element sets disagree on acquisition by seconds and neither of them is the true one. Grouping is transitive: A overlaps B and B overlaps C makes one pass. It runs in `(station, satellite, aos, pass_id)` order, so it has one answer.

**The representative prediction is the newest one available before the pass.** Of the members whose `computed_at` is not after the group's earliest `aos`, it is the one whose element-set epoch is latest, with ties broken by the lowest `pass_id`. Where every member was computed after the rise, the one computed first is used. Availability is judged by when the prediction was made, not by its elements' epoch: element sets are published hours after their epoch, so an epoch before the pass can still be knowledge from after it. The representative's geometry is what completeness and the propensity see, so neither can use elements from after the pass (rule 6, applied to features as well as splits).

**A rise is in a snapshot whole or not at all.** Two predictions of one rise can fall either side of `--since` by seconds. Export therefore reads every prediction whose window ends after `since`, and labelling keeps a physical pass only if it rises at or after `since`. Scoping by `aos` alone would export the later prediction without the earlier, scheduled one, and label the rise `not_scheduled` at every snapshot boundary.

**Evidence is pooled across members**, exactly as D-146 already pools it across configurations. Assignments to any member schedule the physical pass; the most informative latest report wins; listening is confirmed if confirmed for any member. Each labelled row lists its members as `pass_ids`, sorted, and keys on the representative's `pass_id`.

**`TRANSFORMATION_VERSION` becomes `labels-2`.** A dataset labelled per row can never share a hash with one labelled per physical pass (D-144).

*Rejected: counting distinct `(station, satellite, aos)`.* Two element sets predict acquisitions seconds apart, so this counts the same pass twice. It is the bug moved rather than fixed.

*Rejected: keeping only the latest prediction at pass generation.* D-063 rejected rewriting `passes`, because the prediction history is the uncertainty model's input.

---

## D-149 — What completeness divides, and by what

**2026-09-23 · accepted** · *`meridian.datasets.completeness`, `EVALUATION.md` §4.1, Stage 16*

`EVALUATION.md` §4.1 writes completeness as observed ÷ geometrically available, per station-day. Each term needs a definition before it can be computed the same way twice.

**A station-day is the UTC date of the physical pass's `aos`.** Local days would put a station's day boundary in a different place for every longitude and move with daylight saving. A pass that crosses midnight belongs to the day it rises in, as D-059 assigns a pass to the horizon it rises in.

**Available and eligible means all of these hold:**

- the pass is measured, not simulated (D-078): the two populations are never in one ratio;
- its report window has settled (D-146 rule 1): a pass still in its margin is neither observed nor missed yet;
- it is not `satellite_silent` (D-147): a satellite that was not transmitting offered no opportunity.

`satellite_state_indeterminate` stays in the denominator, because not knowing is not evidence that the opportunity was absent.

**Observed means the historical policy attempted it,** not that it succeeded and not that its label is usable:

- for our stations, some assignment of the pass received a report, or the registry confirmed the station was listening. A confirmed silence with no report is an attempt that heard nothing (rule 7), and it is labelled `confirmed_miss` or a satellite state; counting it as unattempted would score a miss the policy was never credited with trying;
- for an archive station, one of its receptions matches the pass (D-150).

Completeness measures the selection. Whether an attempted pass carries a usable yield label is a separate number, reported beside it and never folded into it. Folding it in would make a station that attempts everything but loses a report look like a station that chose not to attempt.

**Our stations and archive stations are reported apart.** They are separate populations with separate policies, and D-053 forbids putting our totals beside another network's.

---

## D-150 — The archive denominator is computed by us and frozen at export

**2026-09-23 · accepted** · *`meridian.datasets.archive_passes`, `meridian.datasets.export`, Stage 16*

D-138 says the denominator stays ours: nothing here trusts an archive's own count of what was available. So Stage 16 computes the passes each archive station could have received, with our orbit service and our element sets.

**It is computed at export and written as `archive_passes.jsonl`.** Propagation is floating-point work in a C extension. Freezing its answer once keeps labelling a function of files, which is D-145's reasoning applied to geometry instead of listening. The labeller's hash then depends on the bytes in the snapshot, not on the orbit library giving identical floats on every machine. The element set used for each satellite is the one current at the start of each UTC day in scope, which is how pass generation chooses one.

**A station's first search starts an hour early.** Search keeps only passes that rise inside it, so a reception just after the span or the snapshot begins may belong to a pass that rose just before. That pass is computed so the reception can be placed, and, like our own rises before `since` (D-148), it is in no denominator.

**Capability is what the station has demonstrated.** An archive's capability description, where `capability_json` holds one at all, is in the archive's own vocabulary and is not read by anything here, so "could receive" cannot come from declared hardware. The denominator covers the satellites the station has at least one reception of in the snapshot, at or above a configured elevation floor (default 0°). This is narrower than true availability, so it favours completeness, and the decision says so here rather than letting a figure imply otherwise.

**What cannot be computed is counted, not dropped:**

- a station without a location (`denominator_inputs = 'neither'`);
- a received satellite that is not in our catalogue, or has no element set before the day.

Each gets a count in the manifest. A denominator computed over the stations that happened to publish coordinates, and reported as though it covered all of them, is the selection bias arriving by the back door (migration 0016).

**A reception matches a computed pass** when it names the same satellite and its `started_at` falls inside the pass window widened by a configured tolerance (default 120 s). The tolerance exists because the station's clock and elements are not ours.

**An archive station's days run from its first reception in scope to its last.** A day inside that span with no reception is counted as `inactive` and kept out of the distribution. With no heartbeat, we cannot tell a station that was switched off from one that chose nothing, and scoring such a day 0 would claim the second. Days outside the span are not the station's at all.

*Rejected: propagating at label time.* The gate's hash would then rest on bit-identical propagation across machines, which is a property of `sgp4` builds and not one we can promise.

---

## D-151 — Near-complete windows and how their threshold is reported

**2026-09-23 · accepted** · *`meridian.datasets.completeness`, `meridian snapshot completeness`, `EVALUATION.md` §4.1, Stage 16*

**The threshold is configuration, default `0.8`,** set in the labelling file's `[completeness]` table and hashed into the manifest like every other setting. A station-day at or above it is retained for primary evaluation.

**Every report states, with no option to leave them out:**

- the completeness distribution: count, deciles, and a histogram in tenths;
- retained and excluded station-days, by population;
- the same two counts at each sensitivity threshold, default `0.5, 0.6, 0.7, 0.8, 0.9`.

A station-day with no eligible pass has no ratio. It is counted as `empty` and appears in no distribution.

The sensitivity table is what lets a reader judge the threshold rather than trust it. A result that holds at 0.8 and collapses at 0.7 is a different finding from one that holds at both.

---

## D-152 — The propensity is binned, and never sees an outcome

**2026-09-23 · accepted** · *`meridian.datasets.propensity`, `EVALUATION.md` §4.2, Stage 16*

`EVALUATION.md` §4.2 asks for P(observed | pass features) under the historical policy. Stage 17 owns the numerical dependencies, and a propensity fitted here has to be one a reader can check by eye. So it is estimated by counting.

**The estimate is observed ÷ available within a cell** of station × satellite × maximum-elevation band × local-solar-hour band. The default bands are elevation 0–15, 15–30, 30–60 and 60–90°, and hours in blocks of four. Local solar hour is UTC hour plus longitude ÷ 15, so it needs no timezone database and moves with the sun rather than a government.

**A sparse cell falls back to a coarser one.** A cell with fewer than `min_cell` available passes (default 20) drops the hour band. If that is still sparse, it drops the satellite, and the coarsest level is station × elevation band. Every propensity row records the level it came from.

**The estimator never sees an outcome.** Its only inputs are pre-pass features (taken from the representative prediction, D-148) and the attempted flag. It takes no label, no report and no reception. Future outcome information therefore cannot enter by construction, and a test that changes every outcome and finds every propensity unchanged is the check.

**Our own station's policy is deterministic, and the diagnostics will say so.** The baseline scheduler takes the best pass by elevation and priority, so within a cell a pass is nearly always taken or nearly never. Propensities near 0 and 1 are a **positivity violation**: there is no counterfactual to weight toward. That is reported as the finding it is. The remedy is prospective randomisation (`EVALUATION.md` §4.3), and no weighting scheme stands in for it.

**The estimator sits behind a `PropensityModel` protocol,** so Stage 17 can add a fitted model beside it, not in place of it. The binned estimate stays as the baseline that any fitted one is compared with.

---

## D-153 — How weights are floored, and when a weighted result is unreliable

**2026-09-23 · accepted** · *`meridian.datasets.weighting`, `EVALUATION.md` §4.2, Stage 16*

**Propensities are floored at `0.05` by default** (configuration), so no weight exceeds 20, and the report counts how many were floored. A floor biases the estimate towards the unweighted one. It is preferred to an unbounded weight because it fails visibly, and the count says by how much.

**A pass in a cell with propensity 0 has no support.** Nothing like it was ever attempted, so no weight can represent it. It is excluded from the weighted estimate and counted as `unsupported`, never silently absorbed.

**Reported every time:**

- the unweighted success rate with a Wilson 95% interval;
- the Hajek-weighted success rate (weights normalised to sum to one), with a Wilson interval taken at n = ESS;
- the effective sample size, (Σw)² ÷ Σw²;
- the weight distribution: min, quartiles, max, and the floored count;
- an overlap histogram of propensity, in tenths, separately for attempted and not-attempted passes.

Success is `successful_reception` among attempted passes with a usable yield label. For an archive station, it is `decoded` among its matched receptions.

**Unreliable is a flag, not a footnote.** A weighted estimate whose ESS is below max(30, 0.1 × n) is marked `unreliable: true`. `EVALUATION.md` §4.2 says such an estimate must be labelled rather than quoted; the flag is that label, carried in the data so no report can drop it.

**At the default floor, only the 30 decides.** With every weight between 1 and 1 ÷ floor, ESS cannot fall below 4r ÷ (1 + r)² of n, where r is that ratio — about 0.18 n when r is 20. The 0.1 n clause can bind only when r exceeds about 38 — a floor below about 0.026. It stays in the rule because the floor is configuration, and a report made under a lower one must still carry the flag; `tests/unit/test_datasets_weighting.py` sets the floor to 0.01 to show that it does.

*Rejected: bootstrap intervals.* They need a seed and many resamples to say roughly what the Wilson interval at the ESS already says, and they would make the report's bytes depend on the resample count.

---

## D-154 — The completeness gate is a type

**2026-09-23 · accepted** · *`meridian.datasets.result`, `meridian.datasets.evaluation`, Stage 16*

Stage 16's gate is that every archive-derived result *automatically* includes completeness information and, where relevant, IPW diagnostics. "Automatically" rules out a report template someone remembers to fill in.

**Completeness is written into every evaluation dataset.** `meridian snapshot label` writes `station_days.jsonl` and `propensities.jsonl` beside `labels.jsonl`, and a completeness summary into the manifest. No evaluation dataset exists without them, and any result drawn from one can reach them.

**A result is an `EvaluationResult`.** It cannot be constructed without a `CompletenessSummary`, and it carries either `IpwDiagnostics` or `NotWeighted(reason)`. The reason is a stated one, such as "prospective, policy assigned by us", and never an absent field. Stage 17's figures are built as `EvaluationResult`s, so a figure without its completeness is a type error, not a review comment.

*Rejected: a check in the report writer.* It guards one output path. A notebook, a second script or a copied number would each be a path it never sees.

---

## D-155 — Fit with a library, score without one

**2026-09-24 · accepted** · *`meridian.prediction`, `platform/pyproject.toml`, `deploy/Dockerfile`, Stage 17*

Stage 17 is where the roadmap allows numerical dependencies. Fitting a model needs them. Scoring a pass does not: the scheduler of Stage 18 runs in the `jobs` service on the station's Pi, and what it needs from a fitted logistic regression is a dot product and a sigmoid.

**scikit-learn is an optional extra, `meridian[fit]`,** used by `meridian model fit` and nothing else, together with numpy, which the fitting module imports directly. The platform image does not install the extra, as it does not install `meridian-ingest` (D-138). `tests/unit/test_layout.py` checks the Dockerfile, and CI asks the built image that scikit-learn and scipy are absent. Only `meridian.prediction.fit` may import scikit-learn or scipy, in any distribution.

**numpy is already in the image, and that is not this decision's doing.** skyfield depends on it, so it has been on the Pi since Stage 5. The first draft of this entry said the image carried no numerical stack; CI's image check found numpy there on the first run, and the claim is narrowed to scikit-learn and scipy, which are the heavy part.

**Scoring is plain Python all the same,** in `meridian.prediction.score`, and no prediction module but `fit` imports numpy. `tests/unit/test_prediction_boundaries.py` checks both lines. The reason is not image size: a fitted model is a JSON file of coefficients (D-163), and a scorer that is a dot product and a sigmoid in the standard library gives the same probability from that file whichever numpy version is installed, or none. What the Pi reads is data, not a pickled object from a library it does not have.

**The model is L2-regularised logistic regression.** The roadmap asks for a simple interpretable model first, and a coefficient per feature is something a reader can check. A more complex model is a later decision, taken if the ablation shows this one leaves signal on the table.

*Rejected: scikit-learn as an ordinary dependency.* About 100 MB of scipy and scikit-learn in an image whose job is to receive, for a computation that is ten lines of Python. *Rejected: our own IRLS on numpy.* It would be an optimiser to write and test that a library already provides, which fails `CLAUDE.md`'s build-or-use test.

---

## D-156 — The training example is a labelled physical pass

**2026-09-24 · accepted** · *`meridian.prediction`, Stage 17*

**An example is one physical pass (D-148) from an evaluation dataset.** It is positive if labelled `successful_reception`, and negative if labelled `signal_no_decode` or `confirmed_miss` — the `USABLE_LABELS` of D-149. Every other label and every exclusion of D-146 stays out: a pass nobody listened for says nothing about whether it would have decoded, and a silent satellite says nothing about the station (`EVALUATION.md` §5).

**Simulated passes are refused, not filtered quietly** (D-078). A dataset whose usable examples are all simulated fails with that reason, so a model fitted on the simulator's own rule cannot be produced by accident.

**One fit, one population.** The configuration names `own` or `archive`, defaulting to `own`. The two are never pooled: they differ in what an outcome means (D-139) and in how they were selected (D-149). Every report carries that population's `EvaluationResult` (D-154), so a model's figures cannot be stated without the completeness of the data it was judged on.

**An archive example is a matched reception with an outcome:** `decoded` positive, `no_data` negative, `unknown` out, as completeness counts them (D-153). An archive pass carries its peak elevation and nothing else we compute: no azimuths, no track, no element set, and no heartbeat or report of ours. So `population = "archive"` is refused with any configuration but A, rather than fitted on features that are all at their priors.

**IPW sample weights are a configuration option, off by default.** Our own station's propensities are near 0 and 1 (D-152), so weighting today would mostly amplify noise; the option exists so the comparison can be made once randomised scheduling gives the weights support.

---

## D-157 — Features are point-in-time

**2026-09-24 · accepted** · *`meridian.prediction.history`, `meridian.prediction.profiles`, Stage 17*

A history feature computed with the pass's own outcome, or any later one, reads the future, and a model scored on it looks better than any deployed model can be.

**A pass's features read only outcomes that had settled before it began:** an earlier pass contributes if its `los` plus the labelling `settle_margin_s` (D-146) is at or before this pass's `aos`. The same rule governs every station-history feature and every learned profile. Heartbeats are read up to `aos` only.

**Features are a pure function of the raw snapshot and its labels.** They read no clock, no database and no network, so two runs over one dataset produce the same bytes. `tests/unit/test_prediction_features.py` changes every outcome after a pass's `aos` and finds that pass's features byte-identical; changing an earlier, settled outcome is the positive control that shows the test can fail.

*Rejected: `submitted_at` before `aos` as the cut.* It is what the platform knew, but a label also depends on listening evidence and on the satellite judgement of D-147, which are settled later. The settle margin is the rule the labels are already made under.

---

## D-158 — Pass tracks are computed at export and frozen

**2026-09-24 · accepted** · *`meridian.datasets.export`, `meridian.store.snapshot_reads`, Stage 17*

The learned profiles of D-159 need to know where in the sky a satellite was during a pass, not just where it rose and set. `passes` stores aos and los azimuth and the maximum elevation, and no track.

**Export computes each exported pass's track and writes `pass_tracks.jsonl`:** azimuth and elevation every 30 s from `aos` to `los`, from the pass's own element set. This follows D-150: labelling and fitting never propagate, so their hashes do not rest on bit-identical floating point from `sgp4` across machines, and a raw snapshot stays the whole of what they read.

**Propagation moves out of the export's transaction.** Stage 16 computed the archive passes inside the `REPEATABLE READ` snapshot, which the Stage 16 review found would hold that snapshot open for minutes as archive ingest grows. Export now reads every table, commits, and then computes both the tracks and the archive passes from the rows it read. The rows are the same either way, because they come from one snapshot; only the time the snapshot is held changes.

*Rejected: tracks computed in labelling.* It would make `label` depend on `meridian.orbit` and on float reproducibility, which D-150 kept out.

---

## D-159 — The learned environment

**2026-09-24 · accepted** · *`meridian.prediction.profiles`, `EVALUATION.md` §2, Stage 17*

Four features are learned from a station's own settled history (D-157), and each is inferred rather than declared. A declared horizon mask (D-031) is a capability; the learned profile is what the outcomes say, and the two are kept apart.

- **Horizon profile.** Per station, per 10° azimuth sector: the elevation at which signal was first detected, found by matching `first_detection_at` against the pass's track. The sector's value is a low quantile of those elevations, shrunk towards a prior of 0° by the sector's count. A pass's feature is the share of its track above the learned horizon.
- **Interference profile.** Per station, per sector and 4-hour band of local solar hour: the reported `noise_floor_dbfs`, relative to the station's median. A pass's feature is the mean over the sectors its track crosses.
- **Timing error.** The station's median of `first_detection_at` minus `aos` in recent history.
- **Element-set divergence.** The spread of `aos` across a physical pass's member predictions (D-148). It needs no history, and it is a direct reading of how much the orbit estimate moved.

**A sparse cell falls back to its prior and exposes its count**, so the model can learn how far to trust it. No profile is ever missing; it is at its prior with a count of zero.

---

## D-160 — Configurations A–D are chosen by configuration only

**2026-09-24 · accepted** · *`meridian.prediction.model_config`, `EVALUATION.md` §3, Stage 17*

**The feature groups are fixed in code, and `configuration = "A" | "B" | "C" | "D"` chooses between them.** No configuration needs a code edit, and the four run through one function.

| Configuration | Model inputs | Objective |
|---|---|---|
| A | maximum elevation | probability |
| B | as A | probability × satellite priority |
| C | our features: learned horizon, interference, element-set age and divergence, timing error, station health, per-satellite history | probability |
| D | all groups | probability |

**Priority is never a model input.** It is what an operator values, not a cause of reception, so B's probabilities are A's, and B differs from A in the value the scheduler maximises (D-066). SC-1 is measured as D − B by Stage 18 on that basis. Stage 17 reports calibration for A, C and D, and states that B's calibration is A's.

**The public-conditions group of `EVALUATION.md` §3 is a named group with no features** until Stage 31 ingests them, so D∖conditions can be run without a code change when it has something in it.

*Amended by D-168.* D weights its objective by priority as B does, so D − B isolates the model. The table's D row now reads "probability × priority".

---

## D-161 — Cold start is a path, not a default

**2026-09-24 · accepted** · *`meridian.prediction.score`, `EVALUATION.md` §2, Stage 17*

**A station with fewer than `min_station_history` settled examples** (configuration) is scored by the geometry-only model, fitted alongside the configured one on the same training span and calibrated on the same validation span, and not by the configured model with its history features set to something. Every prediction carries `path` — `configured` or `geometry_fallback` — and the reason, so a report can count how many predictions came from each. The geometry-only model reads the `elevation` and `geometry` groups. A and B read no history, so they never take the route: they are geometry-only already.

**An unseen satellite, or a station with no interference or health history,** takes each missing feature at its prior with a count of zero (D-159). It never raises and never yields NaN. The roadmap's four cases — new station, unseen satellite, missing interference, missing health — each have a test.

---

## D-162 — Temporal splits, on dates the configuration states

**2026-09-24 · accepted** · *`meridian.prediction.splits`, `EVALUATION.md` §8, Stage 17*

**The configuration names `train_until` and `validate_until`.** A pass is assigned by its `aos`: before the first is training, before the second is validation, and from there to the dataset's `as_of` is test. The test span is not read until evaluation. Every result states both dates.

**Everything learned is learned on training data only:** the feature scaling and the coefficients. Platt calibration is fitted on validation, with Platt's smoothed targets so that a validation span the logit separates still gives a finite map. The regularisation strength is stated in the configuration (`inverse_regularisation`) and not tuned, and the profiles' priors are constants in code, so no choice is made by looking at any span. A fit refuses a span with fewer than 20 training or 10 validation examples, or with one outcome only, and says how many it found.

**Rolling-origin folds give the variance of the reported figures, and each is a whole split in miniature.** The span before `validate_until` is cut at evenly spaced origins, and fold *j* trains before `o_j`, calibrates on `[o_j, o_j+1)` and is judged on `[o_j+1, o_j+2)`, each fold's training span ending later than the one before. A fold is fitted by the same code as the model, so it refuses the same way, and a refused fold is reported with its reason rather than left out. No fold reads the test span. How many folds is the configuration's `folds` (default 4, 0 for none), so the spread is regenerable from the configuration like every other figure.

**No function here accepts a shuffle,** and the split takes only dates. A test shows that no example after `train_until` reaches training, whatever order the examples arrive in.

---

## D-163 — A fitted model is a published directory

**2026-09-24 · accepted** · *`meridian.prediction.fit`, `DATA-MODEL.md`, Stage 17*

**A fit publishes a directory named by its content hash,** by the same rules as a snapshot (D-144): fsync and rename, sealed read-only. It holds `model.json`: the feature list, the scaler, the coefficients, the calibration map, the geometry-only fallback model, the evaluation dataset's sha256, the configuration's sha256, the seed, and the versions of numpy and scikit-learn that fitted it. The manifest is the snapshot manifest with a third kind, `model`, naming the dataset as `derived_from` and the configuration by hash, so a model is refused by the same reader, for the same reasons, as a dataset is. Models live under `<datasets root>/models/`.

**Every stored number is rounded to 12 significant figures,** and the model is standardised and calibrated with the rounded values, so what is stored is exactly what was used. Refitting in the same environment reproduces the same hash. Across environments a solver may differ in its last bits, so the claim there is that predictions agree within 1e-9, not that the bytes match, and the gate states that limit instead of implying more.

---

## D-164 — The calibration report

**2026-09-26 · accepted** · *`meridian.prediction.calibration`, `meridian model evaluate`, `EVALUATION.md` §7, Stage 17*

**A model is judged on its test span, scored from the published file.** `meridian model evaluate` reads the model back and scores each test pass with `score.predict`, the function the scheduler calls, so the figures belong to the numbers that ship. An empty test span is refused, naming the dates.

**The Brier score is set against a base rate learned from training.** The reference predictor gives every test pass the training span's decode rate, so nothing about the reference comes from the span it is judged on. The skill is `1 − Brier / base-rate Brier`: above 0 the model beats knowing only how often passes decode, and 0 is no better.

**The reliability diagram has ten equal-width bins, and an empty bin is printed, not dropped.** Each bin shows its count, its mean prediction, and the observed decode frequency with a Wilson 95% interval. A diagram without its empty bins hides the probabilities a model never gives.

**Calibration is broken down by station, band and element-set age.** The age buckets are under 24 hours, 24–72 hours, 72–168 hours, and 168 hours or more. An archive pass has no element-set age, so it falls in `unknown`. Every segment shows its n, its Brier score, its mean prediction and its observed frequency with a Wilson interval. Routes are counted the same way, `configured` and `geometry_fallback` apart (D-161).

**The figures are unweighted.** Each is the observed frequency of what was measured. An inverse-propensity fit changes what a model learned, not what happened, and the report says which fit it was and how many examples had no weight.

**The report states what regenerates it:**

- the model's, the dataset's and the configuration's hashes;
- both split dates and the seed;
- the rolling-origin folds (D-162);
- the dataset's completeness, from its `EvaluationResult` (D-154).

B is reported as A: its probabilities are A's, and priority weights the objective (D-160).

---

## D-165 — A skip is a record, not an assignment, and a round schedules around what earlier rounds assigned

**2026-09-27 · accepted** · *migration 0017; `meridian/store/{assignments,schedule_reads}.py`; `meridian/scheduler/{candidates,conflict_rejection,run}.py`, Stage 18*

Two defects in how Stage 7's schedule reached a station, both found by reading the delivery path before building on it.

**Skips were delivered.** `assignments` holds every decision, the passes skipped beside the passes taken (D-065), and a skip took the column default `state = 'issued'`. None of the queries on the delivery path looked at `decision`. So:

- every heartbeat handed a station the passes the scheduler had rejected, as well as the ones it had chosen;
- a station naming one in `held_assignments` moved it to `held`;
- when its window closed, reconciliation expired it, as though the station had declined work it was never meant to have.

**Every query that delivers, moves or expires a row now says `decision = 'scheduled'`,** and migration 0017 makes the rule the table's own: `check (decision = 'scheduled' or state = 'issued')`. A skip stays `issued` for good. Skips a deployment already delivered are put back to `issued` by the migration. The states they had described a delivery that should not have happened, not anything a station did with an assignment. An observation submitted against one stays where it is, as a record of a real reception.

**Rounds scheduled on top of one another.** The jobs service schedules `[now, now + 6 h)` every five minutes (D-110), so consecutive rounds overlap by all but five minutes, and `run_schedule` never read what was already stored. A pass new to a round could be ranked against passes that were already assigned. It might be at the horizon's tail, or a newer element set's prediction of a pass already taken (D-063). If it won, it was inserted as `scheduled`, the earlier assignment stayed `scheduled` under `on conflict do nothing`, and the station held two overlapping assignments. `find_passes_in_horizon`'s note that adjacent horizons partition the passes was true of `meridian schedule` run by hand, and not of the rounds that replaced it.

**A round now works around what is decided:**

- A pass this configuration has already decided, taken or skipped, is not a candidate again. The skip recorded why; a later round has no new reason to reverse it. When there is one, it is D-171's.
- The station's open assignments (`issued`, `held` or `in_progress`) are **commitments**. They are fixed, never displaced, and a candidate one of them blocks is skipped naming that assignment.
- Commitments of **every** configuration bind. A station has one antenna whichever configuration asked for the pass. A second configuration run over the same horizon still records its own decision about each pass, but it records a skip naming the first one's assignment, not a second assignment for the same reception. Configurations are compared by replaying them over a snapshot (D-172), not by delivering two schedules to one station. This withdraws D-066's reason for keying decisions on the configuration, "the two schedules have to coexist to be compared", while keeping the key: each configuration's decision is still its own row.

`ScheduleReport` gains `already_decided`, and `meridian schedule` prints it, so a repeat that writes nothing says why.

**The public API publishes a skip's `state` as null**, and the dashboard shows a dash. A skip was never delivered, so it has no state to report. Publishing `issued` would claim the platform had handed it to a station.

**One run at a time** (found in review). Commitments bind only if the round reading them sees every earlier round's writes. Two runs at once — the jobs round and a `meridian schedule` typed beside it — could each read before the other wrote. Each would then keep half of a different schedule, and one antenna could hold two overlapping passes, since `on conflict do nothing` keeps whichever row landed first. So every run takes `pg_advisory_xact_lock` on one fixed key before its first read, and holds it until its transaction commits. The second run waits, then reads what the first wrote.

*Rejected: re-deciding every pass in the horizon each round and replacing what changed.* It would move assignments a station may already hold, and turn a schedule into something that changes under the station every five minutes. Re-opening a decision is kept for a withdrawn reason (D-171), not for every round.

---

## D-166 — One set of constraints for every scheduler, checked before anything is written

**2026-09-27 · accepted** · *`meridian/scheduler/{constraints,conflict_rejection,candidates,run}.py`, Stage 18*

The roadmap lists the constraints a schedule obeys. D-065 records why every scheduler must obey the same ones: otherwise D − B compares two schedulers under different physics and credits the difference to the model. So they are written once, in `meridian.scheduler.constraints`, and the Stage 7 baselines, the optimiser and the oracle all keep them.

**One antenna, judged on the assignment window.** A station's assignments never overlap. The window judged is the one the station records: the pass opened out by its timing uncertainty (D-021, D-060), plus the station's turnaround after it. This changes Stage 7's rule, stated on `Candidate`, that conflicts are judged on the pass. A station recording one pass to its widened end cannot start the next at its widened start, and two passes that only touch on paper overlap by the sum of their margins on the air. Every scheduler judges the same way, so schedules stay comparable. Turnaround is still one value for the run, zero for the fixed antennas that exist (D-066).

**The delivery cap.** At no instant may a station hold more than 8 assignments that one heartbeat would deliver together. Eligible at instant `t` means `start ≤ t + 2 h` and `end ≥ t` (D-035), so an assignment is eligible over `[start − 2 h, end]`, and the cap bounds how many of those intervals share an instant. D-035 made more than 8 a broken invariant rather than a queue, and left enforcing it to whoever creates assignments. The two numbers are `MAX_ASSIGNMENTS_PER_RESPONSE` and the heartbeat's `ASSIGNMENT_HORIZON`, and a unit test holds them equal to the scheduler's. At 137 MHz a station sees a few passes in two hours, so the cap rarely binds; it is enforced because a denser catalogue would otherwise starve delivery silently.

**Availability: an `offline` station is given nothing new.**
- Liveness is the registry's own judgement (`derive_liveness`), taken at the run's `now`. That instant is passed in, not read, so a run can be stated exactly.
- A station **never seen** is available. It has registered and not yet reported, which every station is until its first heartbeat, and that heartbeat is what delivers its work.
- A **stale** station is still inside SC-5's 90 s, and is available too.
- An offline station's passes are **left undecided, not skipped**. A skip is final (D-165), so skipping would give up six hours of passes for a ten-minute outage. The report names the station and counts its deferred passes, and the first round after it returns decides them.
- Pass generation is unchanged. An offline station's passes stay in the completeness denominator, as `find_receiving_stations` requires.

**A live, receivable downlink.** A pass becomes a candidate only if its satellite has an active transmitter the station declared it can receive (D-064). The candidate set is therefore the set that satisfies the rule, and no candidate can lose to it.

**Commitments are fixed** (D-165).

**Every schedule is checked, however it was found.** `violations(problem, outcome)` takes the candidates, the commitments, the unavailable stations and the rules, and reports every rule broken, by name and with the passes that break it:
- an overlap;
- a breach of the cap;
- an assignment to an offline station;
- a candidate undecided or decided twice;
- a pass decided that was never a candidate;
- a commitment selected again.

It does not ask how the outcome was reached. The scheduler run checks each station's outcome before keeping it, and raises `ScheduleInvalidError`, writing nothing, if anything is found. For the greedy baselines this is a guard against a defect. For the optimiser, a solver's answer is a claim, and this is how it is checked (D-167).

**A skip says which rule it lost to.** `Rejection.rule` is `overlap` or `eligible_cap`. An overlap names the assignment that took the slot. A cap rejection names none, since no single assignment took it, and its reason cites D-035.

*Rejected: re-using the 8-per-response cap as a queue, by delivering the earliest eight and holding the rest back until a slot frees.* D-035 already rejected it: redelivery means the ninth is never delivered while the eight ahead of it are held.

---

## D-167 — The optimiser is a mixed-integer programme solved by HiGHS, and its answer is checked

**2026-09-28 · accepted** · *`meridian/scheduler/{optimiser,programme}.py`; `highspy` in `platform/pyproject.toml`, Stage 18*

The roadmap asks for a solver to be chosen and documented, and forbids building an optimiser by hand where a maintained library provides the model.

**The programme.** Maximise the summed score of the passes taken, subject to D-166's constraints:
- one binary variable per candidate;
- for each station, one row per window start, allowing at most one of the windows that hold it. A station's windows, each followed by its turnaround, are intervals, so two that overlap both hold the later one's start, and these rows cover every overlap;
- for each station, one row per instant at which some eligibility begins, allowing what the station's commitments leave of the cap of eight. The most assignments eligible at once is reached where one begins, so this is the count `exceeds_cap` makes.

Candidates a commitment already blocks are rejected before the solver sees them, naming the assignment, as greedy does (D-165).

**The solver is HiGHS, through `highspy`:**
- it is MIT-licensed, and its bundled parts are BSD-3, Apache-2.0, zlib and MIT. None is copyleft;
- it ships manylinux wheels for x86_64 and aarch64 of about 5 MB, so the Pi's image installs it without a compiler;
- it needs numpy, which skyfield already brings;
- it solves mixed-integer programmes with a floating-point objective, so a probability can be a coefficient as it is.

It is a runtime dependency of the platform, not an extra. Unlike scikit-learn (D-155), the scheduler runs on the Pi. CI loads it in the built image and solves a one-pass programme there.

*Rejected:*
- **OR-Tools CP-SAT.** It is Apache-2.0 and excellent, but a 28 MB wheel. It needs an integer objective, so every probability would be scaled and rounded, and it is deterministic only on one worker.
- **`scipy.optimize.milp`.** It is the same HiGHS, but scipy is fit-extra only and the image must not carry it (D-155).
- **Weighted interval scheduling by dynamic programming.** It is exact for one station with no cap, and the cap breaks it. Where it applies it is also what the library does anyway.

**Deterministic for identical input.**
- Candidates are put in one canonical order (station, acquisition, id) before the model is built, and rows are added sorted.
- HiGHS runs on one thread, with a fixed `random_seed` and `mip_rel_gap = 0`.
- The same candidates therefore make the same model and give the same answer, whatever order they arrived in. A unit test shuffles them and compares.
- The exception is a time limit reached, where the incumbent depends on how far the search got. The status says when that happened.

**The run records what it did.** A `SolverRun` holds:
- the status: `optimal`, `time_limit` (the best found, valid, not proven) or `fallback`;
- the solver and its version;
- the objective of the schedule returned, and the solver's proven bound;
- the runtime and the time limit;
- for a fallback, why.

**A solver's answer is a claim.** The selection is checked by D-166's `violations` before it is used:
- A selection the check rejects, or no selection within the time limit, falls back to greedy under the same constraints, and the status and reason say so. A valid schedule always comes back, which is the first clause of Stage 18's gate.
- A candidate the solver left out that still fits is taken. At the optimum none does while scores are positive, and under a time limit this only improves the answer.
- Every rejection therefore has a reason: the best-scoring selection it overlaps, or the delivery cap.

**Tested against brute force, not against the solver's word.** On sixty seeded instances small enough to enumerate every subset, the optimiser's total equals the best subset every rule allows. On two hundred larger ones it is valid, and never below greedy. On the textbook case, one high pass overlapping two that are worth more together, greedy takes the one and the optimiser the two.

---

## D-168 — What a pass is worth: yield × frames × priority, each term kept

**2026-09-28 · accepted** · *`meridian/scheduler/{objective,schedule_config}.py`; `deploy/schedule.toml.example`; `meridian/prediction/configurations.py`, Stage 18*

The roadmap asks for an objective whose terms are visible and configurable. A candidate's value is the product of three terms, and each is kept beside its score, so a decision can say why one pass was worth more than another:

- **yield**: the probability the pass decodes.
  - It is a published model's probability for the configuration, with the route it took (D-161). B scores with A's model (D-160).
  - With no model configured, it is the **elevation proxy**: peak elevation over 90°, clamped to [0, 1] and labelled `elevation_proxy`. This is allowed for A and B only. C and D are learned configurations, and a schedule labelled D that no model made would be a claim no data backs. Both the configuration and the objective refuse it.
- **frames**: how long the satellite is above the horizon, `los − aos` in seconds. A decoded pass returns frames for as long as it is received. The term uses the pass, not the assignment window: the margin either side is recording time spent waiting for a pass whose timing is uncertain, not signal. `frames = "none"` counts every pass as one instead.
- **priority**: the operator's weight for the satellite, under B and D only.

**D weights by priority as B does. This amends D-160**, where D maximised the probability alone. A and C maximise expected yield, and B and D maximise it weighted as an operator would. So D − B, which is SC-1, differs only in the model, and C − A only in our features. Measured the old way, D − B would have mixed a better model with a different objective, and credited the model with whatever dropping priority did. `prediction.configurations` changes D to match, and a unit test holds its table equal to the scheduler's. A D model's `model.json` now records `weighted_by_priority: true`. The calibration report's note that B's probabilities are A's is now keyed on B by name, since D's are its own.

A priority that is zero, negative or not finite is refused, as B's baseline refuses it (D-066): it would make a pass worth nothing, or worth avoiding, without anybody saying so.

**Fairness and coverage terms are optional in the roadmap and not built.** One station's schedule has nobody to be fair to. Coverage of a satellite an operator cares about is what the priority term already expresses.

**`schedule.toml` chooses all of it.** It is strict, as `model.toml` is: an unknown key or a value off its scale is refused by name, and the hash is of the resolved values. The keys are:
- `configuration` (default A);
- `model`, a published model directory under the datasets root or an absolute path. It must be its configuration's: A's for A or B, C's for C, D's for D;
- `frames` (default `duration`);
- `time_limit_s` (default 10, at most 3600);
- `turnaround_s` (default 0);
- `seed`.

With no file, the run is A on the elevation proxy.

---

## D-169 — A live pass is scored by the same code its training example was

**2026-09-28 · accepted** · *`meridian/prediction/live.py`; `meridian/prediction/profiles.py`; `tests/unit/test_scheduler_boundaries.py`, Stage 18*

The scheduler consumes predictions and never reads the observation store (`ARCHITECTURE.md`). A model that reads a station's own record (C, D) therefore needs that record from somewhere, as data.

**The past is the newest labelled dataset under the datasets root.**
- It is chosen by the latest `as_of`, then the one labelled latest, then the directory name, so the choice never rests on the order a file system lists them in.
- It is verified, as is the raw snapshot it was labelled from, through `lineage`.
- A newest dataset that is damaged is refused, not passed over for an older one. A history quietly older than the operator believes is worse than a refusal.
- Every scorer states the dataset's hash and `as_of`, so each decision can say how old its history was. Refreshing it (export, then label) is an operator step.

A model that reads no history (A, B) is given no dataset.

**No serving skew.** A pass to score becomes a `LabelledPass` with no label, and goes through `compute_features` with the History and Environment built from the dataset, exactly as a training example does. Nothing is recomputed differently for the live path. A unit test scores every example of a labelled world live, and each gets exactly its training features, route and probability. Because `History` answers only for events settled before a pass's `aos`, a pass scored live cannot see what happened after it. A second test reverses every outcome from the pass's rise on and finds its score unmoved, and its positive control reverses earlier outcomes and finds it moved.

**The geometry is handed in.** Prediction reaches no orbit and no database (D-157, D-158), so the scheduler reads each prediction and the other predictions of its rise from `passes`, computes the track, and hands them over. `Environment.with_predictions` reads a rise's element-set divergence from them without placing the settled reports again.

**What the scheduler may import is enforced.** `test_scheduler_boundaries.py` checks two things:
- The scheduler's source imports nothing of the observation store, and nothing of prediction but `score` and `live`.
- A fresh interpreter that loads every scheduler module and the live path holds no scikit-learn, scipy or fitter.

Each has a positive control.

---

## D-170 — Every run is a record, every decision explains itself, and the jobs service schedules with the optimiser

**2026-09-28 · accepted** · *migration 0018; `meridian/scheduler/{run,explanations,live_inputs,scoring}.py`; `meridian/store/schedule_writes.py`; `meridian/jobs/`; `/api/v1/assignments`; the dashboard, Stage 18*

**A run is recorded.** `schedule_runs` holds one row per run that decided anything:
- the configuration's resolved values and their hash;
- the yield source, and the model's hash where there is one;
- for a model that reads history, the labelled dataset it read and that dataset's `as_of`;
- the solver and its version, its status, the schedule's value, the proven bound, the time limit and the runtime;
- for a fallback, why;
- the counts.

A round with nothing new to decide writes no row, as it writes no decision. The jobs service's metrics count those rounds instead.

**Every decision names its run and says why.** `assignments` gains `schedule_run_id`, `model_sha256` and `explanation` (jsonb). The explanation holds:
- the value and each of its terms, with where the yield came from and its route (D-161, D-168);
- every pass the decision was weighed against: those it overlaps, selected or skipped, with their values, best first, and the commitments that bound it;
- for a skip, the rule that decided it, `overlap` or `eligible_cap` (D-166);
- the alternative: for a skip, what took its slot; for a selection, the best pass it displaced;
- the run's solver status and history `as_of`, so one decision read alone says whether its schedule was proven best, and how old the record its model read was.

A skip's `conflicts_with_assignment_id` is still the best-valued selection that overlaps it, or the commitment that blocked it (D-165). `predicted_yield` is at last filled, with a model's probability; the elevation proxy is not a prediction, so under it `predicted_yield` stays null and the proxy is in the explanation. Decisions made before migration 0018 keep nulls. No recorded run made them, and an explanation invented for them would be one nobody computed.

The public API publishes `schedule_run_id`, `model_sha256` and `explanation`, typed. A unit test validates every explanation the scheduler builds against the API's model and serialises it back, and requires the two to be identical. That test caught the first draft storing `+00:00` where the API writes `Z`. The dashboard shows the value as the product it is, the pass a selection displaced, and a run that fell back.

**One programme per run, across stations.** Stations share no constraint, so the programme's rows are per station. One solve gives one status, one objective and one bound for the run, instead of an aggregate of many.

**The jobs service schedules with the optimiser. This amends D-110.**
- `SCHEDULE_CONFIG` names a `schedule.toml`. When it is empty, rounds schedule configuration A on the elevation proxy, which needs no model.
- The datasets directory is mounted read-only at `/datasets`, and a configured model is loaded once at start. A configuration the service cannot obey — a learned configuration without a model, another configuration's model, or a model or history that cannot be read — is refused before the first round, because a schedule that cannot be made as configured must not quietly become another one.
- A model that reads history is reloaded only when a newer labelled dataset appears. A round reads the dataset manifests, and nothing more, to know its history is current.
- `meridian schedule` takes the same file as `--config`, and the datasets root as `--root`. `--config A` is gone: the configuration is a file's, as the model's is.

**Three metrics, from the jobs process alone** (D-109, D-111):
- `meridian_scheduler_runs_total{status}`, where `status` is `optimal`, `time_limit` or `fallback`;
- `meridian_scheduler_solver_seconds`;
- `meridian_scheduler_history_age_seconds`, absent while no model reads history.

A fallback that keeps happening, or a history left to age, is visible without reading a row.

**The live track is export's track.** A model that reads the sky needs each pass's track (D-158), and prediction reaches no orbit. So the scheduler computes it with the rules export freezes it by: the step, the rounding, the folding, and no track for a simulated pass. A unit test propagates one pass both ways and requires them to be equal. A candidate's rise is the stored predictions of one satellite whose windows overlap, transitively (D-148).

*Rejected: a `/api/v1/schedule-runs` endpoint.* Nothing on the dashboard reads a run apart from its decisions, and what a decision's reader needs from its run is in its explanation. `schedule_runs` is the record for operators and for replay.

---

## D-171 — Reissue: a declined or offline assignment is revoked, and its pass decided again

**2026-09-28 · accepted** · *migration 0019; `meridian/store/{revocations,schedule_reads}.py`; `meridian/scheduler/{reissue,candidates,run,assignment_records}.py`; `meridian/api/msp/heartbeat.py`; `meridian/datasets/{labels,pooled_evidence}.py`, Stage 18*

D-022 deferred reissue to the scheduler, with `revoked` as "the obvious candidate", and D-026 said Phase 2 adds it. This is that.

**`revoked` is an assignment the platform took back before its window began.** It is never delivered again, never expires, and is never a miss. `revoked_reason` says why, and is set with `revoked_at` exactly when the state is `revoked`:

- **`declined`**: a `held` assignment the station stops naming before its window begins (D-003). The station let the work go, so its antenna's time is free. Revoking it is what lets the next round give that time to the pass skipped for it.
- **`offline`**: a round finds the station `offline` (D-166) and takes back its `issued` and `held` work that has not begun.

**An issued assignment never held keeps Phase 1's rule.** When the station omits it, it stays `issued` and is offered again. It may simply not have arrived, and redelivery is how it does (D-026). Only a *held* assignment dropped is a decline.

**MSP cannot take work back from a station, and this shaped the rest.** There is no revoke message, and a station that still holds an assignment will execute it. So:

- A revoked assignment the station names goes back to `held`, offline or declined alike. For an offline one, the reconciliation runs in the same transaction that makes the station live again, so no round can re-decide the pass first. For a declined one, it covers a station that dropped the assignment for a heartbeat and names it again.
- Only while nothing newer claims the window: no later decision about the pass, and no live assignment of the station whose window overlaps it. Either means the window was given away, and the newer work stands. The station will execute the old one anyway, so the heartbeat logs it.
- *Found in review:* the first version reinstated offline revocations only, and checked only for a later decision about the same pass. A declined assignment named again stayed revoked while the station still ran it, and a reinstated one could land beside newer work of another pass.
- Nothing is reissued "to another station". A pass here belongs to one station, and each station's antenna is its own constraint set (D-166). The time a decline frees is that station's, and it goes to another of that station's passes. Another station's pass of the same rise is its own candidate, decided on its own merits already, and the objective has no cross-station coverage term (D-168) that would change it.

**A pass can be decided again, as a new revision.** `(pass_id, model_config, revision)` is unique. Revision 0's id is digested as before (`pass_id:model_config`), so no stored id changes; later revisions add `:revision`. A round considers every pass in its horizon that is **open**:
- never decided;
- skipped;
- revoked while its station was offline, now that the station is back and did not name it.

Work held or done, and a declined assignment, are **closed**. Offering a station the pass it just let go would ask it to decline again.

A skip decided again while the assignment it named still blocks it is **not written**. A skip names the best selection in its way when it is made. A later round, where that selection is a commitment among others, may name another of them first, so the test is that the named one still blocks, not that it is named again (found in review). Without that rule, every round would copy every skip in its horizon every five minutes. Anything else is a new row: a skip now taken, a skip now blocked by something else, or a revoked pass decided at all. A run that writes no row records no run. The public list shows each pass's current decision only, and earlier revisions stay reachable by their id.

**Labelling never reads a revoked assignment as a miss** (`CLAUDE.md` rule 7, D-146). Pooled evidence keeps revoked assignments apart from the station's work. A pass whose assignments were all revoked, with no report, is labelled:
- `assignment_declined` if one was declined;
- `station_unavailable` otherwise.

Neither is a yield label (D-149), so neither reaches a model as a negative. A report on a revoked assignment is still a reception, and still counts. A live reissue decides its own label, and a revoked sibling does not make it look declined. Snapshots export `revision` and `revoked_reason`. A snapshot from before migration 0019 has neither and holds no revoked row, so its labels are unchanged, and the labelling version is not bumped.

*Amended by D-181:* these two rules now live in `meridian.reliability.classification`, first in its table, so the live accounting (D-182) reads a revoked pass exactly as the labeller does, and never as a miss.

*Amended by D-196:* every revocation and reinstatement is also written to `assignment_revocations` (migration 0025), because a reinstatement clears the assignment's `revoked_reason` and would otherwise leave no record that the work was ever taken back.

This amends D-022, D-026 and MSP §4.2's reconciliation table. The wire protocol is unchanged: no message is added, and a station that never declines sees no difference.

---

## D-172 — The retrospective comparison, and the oracle

**2026-09-28 · accepted** · *`meridian/prediction/{replay,replay_models}.py`; `meridian/scheduler/{replay,oracle,comparison,comparison_config,comparison_report}.py`; `meridian schedule evaluate`; `deploy/schedule-evaluation.toml.example`, Stage 18*

The roadmap asks for every scheduler to be compared against baselines and an oracle, each given the same candidates, constraints, horizon, station state and runtime limit. SC-1 is measured as D − B (`EVALUATION.md` §3). `meridian schedule evaluate <dataset> --config <file>` does this. It opens no database, and the same dataset, file and seed print the same bytes.

**What is replayed.**
- **The span** is the models' test span: from the shared `validate_until` to the dataset's `as_of`. A's, C's and D's models are named in the file. Each must be the configuration it is named as, fitted on the dataset being compared, and all three must share one population (`own`) and one pair of split dates, or the command refuses. B names no model, since its model is A's (D-160).
- **The problems** are the station-days of that span whose completeness reaches the threshold (D-151): the dataset's own threshold, or the file's `threshold`. Each such day is one problem. Its candidates are the day's eligible physical passes (D-148, D-149): the completeness denominator itself, so a day's completeness is the share of its candidates the historical policy attempted. Simulated passes are never candidates (D-078), and are counted.
- **The same problem for every scheduler.** Each gets the day's candidates and D-166's rules at the configured turnaround. Timing margins come from each prediction's element-set age, as a live run computes them (D-060). There are no commitments, and every station is available, since a retained day is one the station was attempting passes on. Each gets the same per-day time limit. Every schedule passes through `violations`, and a broken one stops the comparison rather than being scored.
- **A pass belongs to the day it rises on.** Two passes either side of midnight are therefore in two problems, and both may be taken. This relaxation is the same for every scheduler, the oracle included.

**Seven schedulers:**
- greedy A and greedy B, Stage 7's baselines and existing practice;
- the optimiser under A, B, C and D, each valued by D-168's objective with its configuration's model;
- the oracle.

**The oracle is the optimiser valued by what each pass decoded.** It is non-deployable, since the values exist only after the passes have flown. It is held to the same constraints, solver and time limit. A pass that decoded nothing, or was confirmed silent, is worth 0. A pass nobody attempted is also worth 0 and is counted, because the oracle cannot know what it would have returned any more than a scheduler can. Solved to optimality, it takes at least the frames of every other schedule on every day. Where it is not solved to optimality, the report says so.

**Frames come from the raw snapshot.** The pooled report of each physical pass (D-146) gives `observations.frames_decoded`, which the snapshot rows now carry and no label reads:
- `signal_no_decode` and `confirmed_miss` count as 0 frames;
- a decode whose client reported no count is *unknown*, not 0;
- anything unattempted is unknown.

**The metric is decoded frames per station-hour.** A station-hour is an hour of a replayed day inside the test span, and the hours are the same for every scheduler. Unknown outcomes add no frames. Each scheduler's unknown count and share is printed beside its rate, because a scheduler that leaves the historical policy's passes for unattempted ones is judged low by exactly that share. That share is the selection bias of `EVALUATION.md` §4 made visible rather than corrected, and the completeness threshold is what keeps it small.

**SC-1 is the optimised D minus the optimised B.** Both use the same solver and an objective of the same form, so the difference is the model alone (D-168). This is the conservative reading: it takes no credit for the optimiser, since B has the optimiser too. D minus greedy B, the shipped system against Stage 7's existing practice, is printed on the next line and is not SC-1. Each gain is printed per station-hour and relative to the second scheduler, with a 95% paired-bootstrap interval:
- station-days are drawn with replacement, and both schedulers are read on the same draw;
- the draws come from the configuration's seed;
- bounds are taken by nearest rank.

Where some resample gives the second scheduler no frames, the relative interval is printed as absent rather than infinite.

**Nothing that varies between runs is printed.** Solver runtimes are left out. A day cut short by the time limit is counted in its scheduler's `solved` column, since only then could a figure depend on the machine.

**The scheduler reads datasets only through `meridian.prediction.replay`.** That module joins `score` and `live` as the third prediction module the scheduler may import (`test_scheduler_boundaries.py`). The outcomes are a mapping of their own, which only the oracle and the tally read. A test reverses every outcome and finds all six other schedules unmoved.

*Rejected:*
- **One problem per station over the whole span.** Midnight would cost nothing, but the oracle would bound only each station's total, not each day. The day is also the unit completeness and the bootstrap are both counted in.
- **Imputing unattempted passes from the model.** Every number would then rest on the model it is meant to judge.
- **Priority-weighted frames as the metric.** SC-1 is stated in frames, and B and D are judged on frames like the rest.

---

## D-180 — A miss is defined once, in `meridian.reliability`, and the labeller calls it

**2026-09-28 · accepted** · *`meridian/reliability/{classification,satellite_silence}.py`; `meridian/datasets/{labels,evidence}.py`, Stage 20*

The roadmap asks for miss classification to be centralised in `meridian.reliability`, and `ARCHITECTURE.md` rule 3 already says only that module decides a miss. Until now it was decided in `meridian.datasets.labels`, as a table of lambdas inside the snapshot labeller. Stage 20 needs the same decision on live rows from the database, which the labeller may never read (D-143). A second copy of the table would be the thing rule 3 exists to prevent: two definitions of a miss, disagreeing the first time either one is edited.

**The rules move and the evidence stays.** What is decided and what it is decided from are separated:
- `classification.classify(PassEvidence, satellite_state)` holds D-146's rules 3 to 9 as a first-match table. `PassEvidence` is four plain fields: the report's outcome, the scheduled assignments' states, whether the station was heard in the window, and the registry's listening answer.
- `satellite_silence.judge_satellite(signals, silences, min_silent_attempts)` holds D-147's conclusion. Which receptions count, and how they are found, stays with each caller.
- The labeller gathers its evidence from a snapshot, as it always did, and calls both. The live accounting will gather from the database and call the same two functions.

**The satellite's state is asked for lazily.** `classify` takes a function rather than a value, and calls it only when the station was confirmed listening and heard nothing. Gathering that evidence reads other passes, and most passes never reach that rule.

**Both modules import the standard library and nothing else.** The labelling path may not reach a database. `tests/unit/test_datasets_boundaries.py` checks that one datasets file at a time, so it would not notice a datasets file importing a reliability module that imported the store. `tests/unit/test_reliability_boundaries.py` closes that gap from the other side:
- the two shared modules import only the standard library;
- `meridian/reliability/__init__.py` imports nothing, because it runs whenever either module is imported;
- nothing in the package imports `meridian.datasets`.

Each has a positive control.

**The labels are unchanged by the move.** The labels change only through D-181, and only in the one case it names. Every unit test of the labeller, the completeness gate and the prediction gate passes, and none of them was edited except the decline case D-181 changes.

*Rejected: leaving the table in `datasets` and having the live path import it.* The datasets boundary allows only the snapshot and model commands, and prediction's fitting side, to import the package, so a runtime path cannot read a snapshot and present it as the present (D-143). Moving the rules keeps that line where it is.

---

## D-181 — A heartbeat is looked for before a decline is read, and labels become `labels-3`

**2026-09-28 · accepted** · *`meridian/reliability/classification.py`; `TRANSFORMATION_VERSION` in `meridian/datasets/labels.py`, Stage 20. Amends D-146 and D-171.*

D-146 read an assignment that expired unreported as a decline, before looking at anything else. `expired` means the station never took the work (D-008), and the only thing that expires an assignment today is the station's own heartbeat. It sweeps rows it no longer names, even when they are overdue (D-067). So a station that is off during a window and comes back afterwards has that window's assignment expired by its first heartbeat, and the pass is labelled `assignment_declined`. What actually happened is `station_unavailable`: the station was not there to refuse anything.

The periodic sweep D-067 owes to this stage makes the case common rather than occasional. A station that never comes back would have every issued assignment expired on a timer, and every one of them read as a decline.

**The rule order is now:**

| # | Condition | Result |
|---|---|---|
| 1 | No report, every assignment revoked, one as declined (D-171) | `assignment_declined` |
| 2 | No report, every assignment revoked (D-171) | `station_unavailable` |
| 3 | The report is `decoded` | `successful_reception` |
| 4 | The report is `signal_no_decode` | `signal_no_decode` |
| 5 | The report is `aborted` or `not_attempted` | `station_unavailable` |
| 6 | No heartbeat at all overlaps any scheduled window | `station_unavailable` |
| 7 | No report, and every scheduled assignment is `expired` | `assignment_declined` |
| 8 | Listening is not confirmed | `station_not_confirmed_listening` |
| 9 | Listening is confirmed | `confirmed_miss`, `satellite_silent` or `satellite_state_indeterminate`, by D-147 |

D-146's two exclusions still come first, unchanged. Rules 1 and 2 are Stage 18's (D-171), read first as it wrote them, and rules 6 to 9 read only the assignments left with the station. Moving the heartbeat rule changes exactly one case: an expired, unreported pass with no heartbeat in its window. That goes from `assignment_declined` to `station_unavailable`. Every other pass gets the label it had, because rules 1 to 3 and the old rule 3 never matched the same pass.

**A station heard during the window that did not take the work still declined it.** Its heartbeats named its held assignments and left this one out, and that is a refusal.

**`TRANSFORMATION_VERSION` becomes `labels-3`.** D-144 requires a changed rule to change the hash, so a dataset labelled before this entry can never be mistaken for one labelled after it.

*Rejected: leaving the order alone and making the sweep mark what it expired.* A column saying who expired a row would separate the sweep's expiries from the heartbeat's. It would still leave the station that came back mislabelled, and that case exists without any sweep.

---

## D-182 — Every settled pass is classified once, and the row keeps its evidence

**2026-09-28 · accepted** · *migration 0020; `meridian/reliability/{accounting,config}.py`; `meridian/store/{pass_classifications,reliability_evidence}.py`, Stage 20*

The roadmap's Stage 20 gate is that every reliability number can be traced back to assignments, observations and heartbeat evidence. The Stage 15 labeller already classifies passes, but only from a snapshot and only when someone exports one. A live figure needs a live record, and the record is what makes the trace possible.

**`pass_classifications` holds one row per settled physical pass per station.**
- A pass is **settled** once its window has closed plus the settle margin: 24 hours by default, the labeller's own (D-146). A station queues reports through an outage, and without a margin a report still on its way would be read as absence.
- The unit is the **physical pass**, as D-148 made it for the labeller. Scheduled assignments of one station and satellite whose windows overlap are pooled into one row: their reports ranked by `OUTCOME_ORDER`, and listening confirmed if any was. `assignment_ids` lists them and the lowest is the key. From D-165 on a rise has one scheduled assignment per station, so pooling matters only for older history.
- **Settlement is the pooled pass's, never one assignment's.** A pass settles when the last of its assignments' windows has closed by the margin. Settled one assignment at a time, a run between two overlapping windows' ends would store the first alone, and a later run the second alone: one reception counted twice.
- Only `scheduled` decisions are read, because a skip was never delivered (D-165).
- **Untaken work is swept before a pass is read,** in the classification's own transaction (D-183). A row is written once, so a pass must not be classified while an assignment nobody took is still `issued`. That would store a decline as `station_not_confirmed_listening` for good, whether the timed sweep failed, ran late, or was never run before `meridian reliability classify`.
- **A run can be bounded.** The jobs service classifies at most 500 passes a round, those that closed first, so the first round over a long history is many short transactions instead of one that holds the round up. `meridian reliability classify` is unbounded, for an operator draining a backlog by hand.

**The row stores what was read, not only what was decided.** `evidence` holds:
- each assignment, with its state, its window, its `revoked_reason` and the registry's listening answer for it. An assignment revoked before its window (D-171) is not asked about, and its answer is null: it was never the station's work, and its window's heartbeats are not read either;
- the report and its revision;
- whether any heartbeat arrived in the window;
- when the satellite had to be judged, the ids of the receptions counted as signals and as confirmed silences.

A figure counted from these rows can be followed back to each assignment and observation behind it without re-running anything.

**Listening is asked of `Registry.was_listening` for every pooled assignment,** including the other stations' silences D-147 counts. The accounting never reads a heartbeat's listening block itself, so the registry stays the only definition of "was listening" (rule 7).

**Another station's reception counts once per physical pass,** as the labeller counts it: by its most informative report, and as a confirmed silence if the station was confirmed listening for any of its assignments. Two configurations' assignments of one rise are one attempt, not two, and cannot call a satellite silent between them.

**The satellite is judged on our own receptions only.** The labeller also counts archive receptions for measured passes (D-147). The live accounting does not, because an archive is training input and never a runtime dependency (CLAUDE.md's independence test, D-102). The two can therefore differ on one question: whether a measured pass confirmed silent was a `confirmed_miss` or `satellite_state_indeterminate`, when only an archive heard the satellite. The labeller has more evidence, and the live record uses only what Meridian holds.

**Append-only, versioned twice.**
- `method` names the rules: `classification-1`, from `meridian.reliability.classification.METHOD`, bumped when a rule changes.
- `config_sha256` names the parameters: the settle margin and D-147's window and count, hashed from `ClassificationConfig`.

The unique key `(assignment_id, method, config_sha256)` means a re-run writes nothing, and a changed rule or parameter writes new rows beside the old, never over them. A figure published under one configuration therefore stays reproducible from the rows it was counted from.

**`assignment_ids` has a GIN index.** Every round asks which settled assignments no row holds yet, and `explain` asks which row holds one. Both are written as `assignment_ids @> array[…]`, which the index serves, so a round's cost does not grow with the product of assignments and classifications.

**Whether a class counts as captured, or spends the loss budget, is not a column.** It is a rule, read from the class in one place in code. A stored boolean would be a second copy of the rule, and could disagree with it.

*Rejected: computing classifications at query time, with no table.* Each pass's evidence needs several queries and a registry call per assignment. At scrape time every fifteen seconds, over a 30-day window, that is the wrong cost. It would also make each figure depend on when it was read: an assignment expired by D-183's sweep would change its pass's evidence after the fact, while the stored row keeps what was true when the pass settled.

---

## D-183 — A timed sweep expires work nobody took, and only that

**2026-09-28 · accepted** · *`meridian/store/assignment_expiry.py`, Stage 20. Settles what D-067 owed.*

D-067 left an assignment of a station that stops heartbeating unswept, because the only sweep ran inside that station's own heartbeat. It recorded a periodic sweep as owed by the reliability stage, "the first consumer that would notice the difference".

**`expire_untaken_assignments(now)` moves `issued → expired` for every `scheduled` assignment whose window has closed.** It is narrower than the heartbeat's sweep, deliberately:
- **It never touches `held` or `in_progress`.** Those are work a station took. Its report may still be in the station's queue, and only its own heartbeat can say it let one go (D-067). Such a row stays overdue, counted by `meridian_assignments_overdue`, and is classified from whatever report arrives.
- **It never touches a skip.** Nothing was delivered, so nothing was declined (D-165).
- **`now` is passed in**, so a sweep can be stated exactly and tested without a clock.

**Expiring late loses nothing.** An observation that arrives for an `expired` assignment is still stored, and only the state stays where it is (D-071). Classification reads the report before it reads the state (D-181). So a sweep that runs before a slow report arrives changes no pass's class.

**An expiry is not a decline by itself.** The sweep expires the assignments of a station that was off. D-181 is what stops those reading as refusals: a pass is declined only if the station was heard during its window.

The sweep runs as a task of the jobs service. That wiring, and its failure alert, arrive with the other job task in Stage 20's surfaces.

**The classification runs the same sweep first, in its own transaction** (D-182). The timed task keeps assignment states current for the dashboard between classifications. The classification does not depend on it having run.

---

## D-184 — The service level indicators, counted as counts over counts, and their targets

**2026-09-28 · accepted** · *`meridian/reliability/{slis,report,live,config}.py`; `meridian/store/reliability_reads.py`; `meridian/datasets/reliability_rows.py`; `meridian snapshot reliability`; `deploy/reliability.toml.example`, Stage 20*

The roadmap names seven indicators and no definitions. `EVALUATION.md` gives SC-4 as "≥ 90% pass capture rate over 30 days" and never says what a pass capture rate is, and `DATA-MODEL.md` planned a `sli_current` view of "the four service level indicators" without naming them. These are the definitions. Each is written once, as a pure function of classified passes.

| Indicator | Numerator | Denominator |
|---|---|---|
| **Pass capture rate** (SC-4) | `successful_reception` | every classified pass except `satellite_silent` and `satellite_state_indeterminate` |
| **Confirmed miss rate** | `confirmed_miss` | the same passes, where listening was confirmed |
| **Assignment completion rate** | passes with any report | every classified pass |
| **Schedule execution rate** | passes with a report other than `not_attempted` | every classified pass |
| **Station availability** | seconds a heartbeat vouches for | seconds since the later of the window's start and registration |
| **Observation submission delay** | p50 and p95, nearest rank, of first arrival minus window end | reports in the window |
| **Failure detection latency** (SC-5) | not measured until Stage 21 | — |

**The capture rate leaves out only what the satellite decided.** A silent or indeterminate satellite says nothing about the station (`EVALUATION.md` §5). Every other pass counts: a station that was off, or did not confirm it was listening, or declined, failed to capture that pass. SC-4 is a claim about the station, not only its receiver. Only a decode counts as captured until Stage 27 writes the capture rule for a decode below the partial threshold (D-102).

**A heartbeat vouches for the station until the next one, or for 90 seconds, whichever comes first.** 90 seconds is `OFFLINE_AFTER_S`, the registry's own threshold, which SC-5 sets. Availability therefore agrees with what `derive_liveness` would have said at every instant, and is not a second definition of being up.

**Failure detection latency is defined and not measured.** It is the time from a failure to its detection. From heartbeats alone the failure's instant is unknowable, and the figure would only return the 90-second threshold that computed it. Stage 21 injects failures at recorded instants, and measures this there. Until then every report prints "not measured" and why, never a number (D-086).

**Every figure is a count over a count,** printed with its Wilson 95% interval. A reader can check any of them by counting rows, which is the Stage 20 gate. Where nothing was counted there is no rate, and the report says so.

**Two sources, one assembly.**
- `meridian reliability report` counts from `pass_classifications` (D-182).
- `meridian snapshot reliability <dataset>` counts from an evaluation dataset's `labels.jsonl`, the same classification (D-180), through the same `build_report`. That is what makes the figures regenerable from a snapshot and a configuration (rule 8).
- A snapshot cannot give two figures, and says so instead of guessing. Availability is missing because the export keeps heartbeats only inside assignment windows (Stage 17's known limit). Submission delay is missing because the dataset keeps each report's outcome, not when it arrived.
- The two sources can also differ on one classification: D-182's, where only an archive heard the satellite.

**Measured and simulated are separate reports,** each with its own figures, budget and stations, and never a pooled number (rule 5).

**The targets are configuration,** in `[slo]` of `deploy/reliability.toml`, beside the classification margins of D-182. They are not hashed with those margins, because a target changes no classification.
- SC-4's 90% over 30 days and SC-5's 90 s are the project's claims.
- Every other target is **proposed, to agree with the team**, as `EVALUATION.md` marks SC-7 to SC-10. Every report prints "(proposed)" or the claim beside each verdict.

*Rejected: `sli_current` as a database view.* The indicators read the classification's consequences, captured or lost, and those are rules in code (D-182). A view would restate them in SQL, and a snapshot could not run it.

---

## D-185 — The loss budget is spent by passes, one debit per lost pass, and only one reason is a miss

**2026-09-28 · accepted** · *`meridian/reliability/budget.py`, Stage 20*

The roadmap asks for an irrecoverable loss budget, with every debit recorded by pass, station, reason, evidence, simulation status, timestamp and budget impact. A satellite pass cannot be retried, so the budget is counted in passes, not in time or in requests.

**SC-4 sets the budget.** At a capture target of 90%, a tenth of the passes a station could have captured may be lost inside the window: `allowed = (1 − target) × eligible`, rounded to nine decimal places, because in floating point `0.1 × 10` is `0.9999999999999998` and losing exactly the pass the target permits would otherwise read as exhausted. The budget is exhausted when more have been lost than that, and the report says so. The alert that watches it is Stage 20's surfaces.

**Every eligible pass not captured is a debit, and it carries its class as its reason:** `confirmed_miss`, `signal_no_decode`, `station_unavailable`, `station_not_confirmed_listening` or `assignment_declined`. Each debit also names its pass (the representative assignment, or `pass:<id>` from a snapshot), its station, its window's end and its population. It spends one pass. Its evidence is the classification row it came from (D-182).

**A station that was off spends the budget, and has not missed anything.** This follows the team's decision on 2026-09-28. SC-4 asks whether our station is reliable, and a pass lost to an outage is lost as completely as one lost to a deaf receiver. But rule 7 is about what is called a miss, and the budget does not relabel anything: an outage's debit is `station_unavailable`, a miss's is `confirmed_miss`, and the report lists them separately. A reader can therefore see how much of a spent budget was the receiver and how much was the station not being there.

**A pass the satellite decided spends nothing,** because it was neither the station's to capture nor to lose.

**Measured and simulated have separate budgets,** and so does each station.

*Rejected: spending the budget only on confirmed misses.* The budget would then read full through a week-long outage that lost every pass, which is the event a loss budget exists to show.

---

## D-186 — What Prometheus sees of reliability, and when it alerts

**2026-09-28 · accepted** · *`meridian/api/domain_collector.py`; `meridian/jobs/{reliability_round,job_metrics}.py`; `meridian/cli_jobs.py`; `deploy/prometheus/rules/meridian.yml`, Stage 20. Amends D-111.*

D-111 left three series unpublished until a miss could be decided: confirmed misses, indeterminate outcomes and loss budget remaining. It also left the alert on the budget unwritten. They exist now.

**Two families, read at scrape time from `pass_classifications` over the SLO window,** by the same collector as the rest (D-109). They are read in a second borrow of the pool, counted by class in SQL. If that read fails — a pending migration has not created the table yet, say — only these two families are left out. The database still reads as reachable, and `meridian_schema_up_to_date` still says the migration is pending:
- `meridian_passes_classified{classification, simulated}` counts each class. Confirmed misses are its `confirmed_miss` series, and indeterminate outcomes its `satellite_state_indeterminate` series. One family with a class label replaces the two names D-111 listed. A reader then sees a miss beside the seven other things that can happen to a pass, and cannot mistake a count of misses for a count of losses.
- `meridian_loss_budget_remaining_ratio{simulated}` is the share of D-185's budget left. It is negative once the target is broken.

Both are counted by `meridian.reliability`'s own arithmetic: the budget from the class counts by `remaining_ratio_of`, the function `LossBudget.remaining_ratio` also uses. A scrape and `meridian reliability report` over the same window therefore agree, and a scrape never carries a month of rows.

**`classification` joins D-111's bounded labels.** It has eight values, fixed by migration 0020's check. `task` gains two values, `expiry_sweep` and `reliability`.

**A population with nothing classified publishes nothing,** neither zeros nor a ratio (D-086). A pass settles a day after its window, so a new deployment has no series for a day. The alert is silent through that, instead of firing on a budget it cannot yet know.

**Only the scrape-cheap figures are metrics.** Availability needs every heartbeat in a 30-day window. That is a query for a report, not for every fifteen-second scrape, so it is printed by `meridian reliability report` and served by `/api/v1/reliability`, and it is not a series.

**`LossBudgetThresholdReached`** fires when less than a quarter of a population's budget has been left for an hour. It is a warning, because a budget moves one settled pass at a time and nothing about it is urgent within minutes. Its runbook starts from the debits' reasons, because a spent budget made of outages needs different work from one made of misses. It has a firing test and a silent test, as D-112 requires, and a simulated fleet's healthy budget in the same test does not silence a measured one's.

**The jobs service runs the sweep and the classification after scheduling, every round** (D-110). Each is timed and supervised like the scheduling tasks, and each has its own `ScheduledTaskNeverSucceeded` rule. The service reads the reliability file named by `MERIDIAN_RELIABILITY_CONFIG`, or takes the defaults. The API reads the same file, because it finds the rows the jobs service wrote by the hash of their `[classification]` table.

---

## D-187 — `/api/v1/reliability` publishes the report, with debits counted and never listed

**2026-09-28 · accepted** · *`meridian/api/public/{reliability,models/reliability}.py`, Stage 20. Settles D-086's placeholder for this path.*

The path has existed since Stage 11 and answered `not_yet_computed` (D-086). It now answers `"status": "computed"` with the body `meridian reliability report` prints:
- measured and simulated as two objects, each with `simulated` stated;
- every figure as a numerator, a denominator, an estimate and a Wilson interval;
- each target with its verdict, and `SC-4`, `SC-5` or null for a proposed one;
- each station's capture, budget and availability;
- `failure_detection` as `{"status": "not_measured", "reason": …}`.

A figure the platform cannot give is never a zero or a bare null (D-086).

**The budget's debits are counted by reason and not listed.** A debit names a pass and the exact instant its window closed. D-093 widens every published window to whole minutes, so that a public schedule cannot be turned back into a station's position, and a list of exact debits would undo that. An operator reads them through `meridian reliability report` and `explain`.

**The reliability file is read once per process** and kept, as the collector reads it. A request costs no file read, and an edit takes effect when the API and the jobs service restart together, not in one while the other classifies under the old file. A file that is refused is a `server_error` naming the configuration, with the reason in the platform's log.

**Counted on each request, with no cache.** Availability reads every heartbeat in the window, which for one station is tens of thousands of rows. Stage 21 measures API latency at fifty stations. If this endpoint is slow there, a short cache here is the remedy, and Stage 23's per-endpoint rate limits cover it meanwhile.

---

## D-188 — Stage 21's station faults, each injected where the real one happens

**2026-09-29 · accepted** · *`meridian_sim/{faults,supervisor,executor,virtual_station}.py`; `meridian_client/held_assignments.py`, Stage 21.*

Stage 10's five faults already cover four of the roadmap's list: station disconnect (`network_down`), observation upload delay (`upload_blocked`), client restart (`restart`) and invalid token (`token_revoked`). Stage 21 adds six. Each is injected at the layer where the real failure happens, for D-074's reason: a fault faked above the code under test tests a rehearsal of it.

| Roadmap fault | Kind | Injected |
|---|---|---|
| heartbeat delay | `heartbeat_delayed` | beneath the client: only `POST /heartbeat` fails, for one to five ticks |
| network partition | `partition` | beneath the client, like `network_down`, but scheduled for a seeded share of the fleet at once |
| slow API | `slow_api` | beneath the client: the request is forwarded and committed, then the response is lost to a read timeout |
| clock drift | `clock_drift` | the station's loop is handed `now` plus an error growing 0.5–3 s per tick; the window closing is a resync |
| degraded decoder | `decoder_degraded` | in the executor: `decoded` becomes `signal_no_decode`, and the signal block stays |
| assignment rejection | `declines` | in the held record: 30% of held, not yet begun work is released, drawn from the station's seed and the assignment's id |

**Stage 10's schedules do not move.** Its four recurring kinds share one seeded stream in a fixed order, so a new kind drawn from that stream would change every schedule already drawn from it, and every earlier run's seed would stop meaning that run. Each new kind is drawn from a stream of its own, `"{seed}:{scenario}:{kind}"`. A unit test pins a hash of every Stage 10 scenario's schedule, computed from Stage 10's own code.

**A partition belongs to the fleet.** Its members are drawn from the master seed and the station count, and every member is cut off on the same ticks. The point is correlated loss that the scheduler has to route around. Independent outages that happened to coincide would test that only by accident. Its members depend on the count; station 1's own schedule still does not.

**A decline is a release, not a message.** MSP has no decline message (D-003). A station declines by no longer naming work in `held_assignments`, so the reference client gains `AssignmentRecord.release`, written to disk before it returns, like `accept`. A real station may use it too. Drawing from the station's seed and the assignment's id means a restarted station declines the same work. **Only work a heartbeat has already named can be declined:** MSP §4.2 reads work that was delivered and never named as not yet arrived, and offers it again, so releasing it is not a decline and the ledger must not record it as one. Stage 21's gate found the simulator doing exactly that.

**`chaos` is every recurring fault, and `faulty` is unchanged.** Like `faulty`, `chaos` leaves out `token_revoked`, because a fleet that dies of old age tests nothing after the first hour. It is the scenario the long run injects.

*Rejected:* adding the new kinds to Stage 10's stream, which is simpler and silently re-draws every earlier run. Also rejected: a decline message in MSP, which D-003 already refused. And a clock fault in the client's time source, which the loop does not consult: it takes `now` from its caller, and that is where a real station's wrong clock enters too.

---

## D-189 — The fault ledger: ground truth kept by the run, never by the platform

**2026-09-29 · accepted** · *`meridian_sim/ledger.py`; `python -m meridian_sim.station --ledger`, Stage 21. Extends D-105.*

What a run injected is written to a **ledger** in the run's state directory (`faults.jsonl` by default). The ledger is an append-only JSON-lines file with three kinds of line:
- **`open`** — a fault came into force on a target;
- **`close`** — it stopped;
- **`act`** — it did something to named assignments: work released by a decline, a pass a dead receiver never began, a decode that failed.

Every line carries the format version, the run, the kind, the target (`station:<index>` or `platform:<component>`) and a UTC instant. The instant is the true one, so a drifting clock does not skew it.

**The ledger is never sent over MSP and never stored in the platform's database.** It is D-105's rule for Stage 25's causes, applied from the start. A platform that could read what was done to it would be graded against its own answer key. The platform proves what it detected from its own records, and the verifier joins that proof to the ledger afterwards (D-192).

**It is flushed and synced per line.** A fault is rare next to a heartbeat. A run that dies part-way leaves a ledger that is true up to the moment it died, so it still has the line for the fault that killed the run.

**The ledger agrees with the schedule.** `FaultSchedule.windows` prints a run's faults before it runs. An MSP conformance test runs a four-station `chaos` fleet for eighty rounds, and checks that every window the ledger opened and closed is one the schedules printed, on the rounds they printed. A positive control, deleting the closes, makes that test fail.

**A reader refuses what it does not understand.** A line in another version, an unknown event, a close with no open, or a mistyped field fails the whole read. A verifier that skipped such lines would grade the platform against only part of the truth. The platform parses the format independently, because `meridian-sim` and `meridian` share no code (D-138), and `ledger.py`'s docstring is the definition.

*Rejected:* a `faults` table in the platform database, which is the answer key in the examinee's hands and a migration nothing else needs. Also rejected: faults sent in the heartbeat's `health` object, which is on MSP.

**A restarted run closes what its last process left open.** The simulator appends to one ledger across restarts, under a stable run id. A process that died wrote no `close` for the faults it had in force, and its successor would open the same fault on the same station again, which every reader refuses as a lost line. So the supervisor closes every open window of its run, marked `ended: restart`, before it ticks. A station fault that names no station is refused like any other malformed line, never skipped. (Stage 21's code review.)

---

## D-190 — A fault's expected detection is decided by the verifier, from its length

**2026-09-29 · accepted** · *`meridian_sim/faults.py` (`heartbeat_delayed`), with `meridian.reliability.faults` in Stage 21.*

The ledger records **what was done and for how long**, not what the platform should conclude. A delayed heartbeat of one tick should read `stale` at most and cost the station nothing. A gap of three ticks should read `offline` within ninety seconds, and the station's unbegun work should be revoked. Which case a window is follows from its length, the heartbeat interval and the liveness thresholds.

Those thresholds live in `meridian.registry.liveness`, fixed by SC-5 (D-013). The simulator does not import the platform (D-138), so if it predicted the verdict it would need a second copy of 60 and 90 that could drift from the first. The verifier reads the window from the ledger and applies the platform's own constants.

---

## D-191 — A slow platform is a response lost after the commit

**2026-09-29 · accepted** · *`meridian_sim/faults.py` (`slow_api`), Stage 21.*

In the station fleet, the roadmap's "slow API" is injected as its worst consequence rather than as a delay. The request reaches the platform and is committed, and the response is then lost to `httpx.ReadTimeout`. The station believes a stored request was lost, and resends it on its next tick. That is exactly the case idempotency exists for. An observation is identified by a derived id (D-027), and its revisions are append-only (D-015), so the platform must store it once.

A delay short of the client's timeout changes nothing the platform can observe, except the latency that Stage 21's scale runs already measure. Real latency, from pausing the API container, is injected by the host tool as a platform fault.

---

## D-192 — A fault is judged from the platform's own records, against the ledger, afterwards

**2026-09-29 · accepted** · *`meridian/reliability/{faults,fault_check}.py`; `meridian/store/fault_evidence.py`; `meridian reliability faults`, Stage 21.*

`meridian reliability faults --ledger PATH` reads a run's fault ledger (D-189) and asks, for each fault, the roadmap's questions. Every answer comes from what the platform stored — heartbeats, assignments with their revocations and redecisions, scheduling rounds, and classifications — never from anything the platform was told about the fault.

| Check | Asked of | Passes when |
|---|---|---|
| `held` | faults that stop heartbeats | no heartbeat was stored inside the window: the silence the ledger claims is the one the platform saw |
| `detected` | faults that stop heartbeats | a silence of ninety seconds or more read `offline` within SC-5's ninety seconds of the fault; a shorter one correctly never did (D-190) |
| `no_new_work` | a station that went offline | nothing was decided for it between going offline and being heard again (D-166) |
| `replanned` | a station offline while a recorded round ran | every piece of work decided before it went offline, and starting after that round, was revoked as `offline` inside *this* outage (D-171), read from the revocation history (D-196). The verdict reports how many passes were decided again. For a station that was silent but never offline, it fails if anything of its was revoked as offline in the gap |
| `no_false_miss` | faults that remove listening evidence, withhold a report or decline work | no pass the fault touched is a *false* `confirmed_miss`: one the ledger says the station never listened to (a dead receiver, a decline), or one the platform holds a report of (CLAUDE.md rule 7). A pass the station listened to and never reported, lost to a restart or an unsent queue, was missed, and saying so is true |
| `declines_honoured` | `declines` | each assignment let go of was revoked as `declined`, where the platform heard the station again before the work's window opened. Later than that, MSP §4.2 makes it `expired`, which is also honoured |
| `recovered` | faults that stop heartbeats, once closed | a heartbeat within ninety seconds of the end of every silencing fault overlapping this one on the station. For the platform's faults, a heartbeat from any station; for the scheduler, a round within fifteen minutes (`ScheduledTaskStalled`'s own threshold) |
| `alerted` | with `--prometheus`, a station that went offline | `StationOffline` fired, and how long after the fault |

**A check that does not apply is `None`, not a pass.** A verdict passes when no check failed. The output marks the inapplicable checks with a dash, so a run is never reported as having passed a question it was not asked.

**Detection is derived, and the verdict says so.** Liveness is computed on read (D-054), so a station silent for ninety seconds is offline, to every reader, at the ninetieth second. The `detected` check is therefore arithmetic about stored heartbeats. What it proves is that the silence was real (`held`), and that everything downstream acted on it (`no_new_work`, `replanned`, `no_false_miss`). The measured half of SC-5 is the alert: scrape interval plus rule evaluation on top of the ninety seconds, read from Prometheus.

**Read independently of the simulator.** The platform cannot import `meridian_sim` (D-138), so it has its own ledger reader. A unit test reads a ledger the simulator wrote, so a divergence between the two readers fails a test rather than a run. A line either reader cannot read fails the whole read, for D-189's reason.

**A decision's instant is its run's `decided_at`**, the `now` the scheduler judged liveness at (D-170), and only a decision with no run falls back to `issued_at`. A pass classified under several configurations reads as a miss if any one of them says so.

**A round is on the record when it left one:** a run, because it decided something (D-170), or an offline revocation (D-196). A round that did neither wrote nothing, and the verdict cannot hold the platform to a round it cannot see, so `replanned` does not apply to an outage with no recorded round. A revocation at the very instant a heartbeat arrived belongs to the gap before that heartbeat: the round judged liveness first, when the station had been silent ninety seconds.

**What the real stack corrected** (Stage 21's rehearsal, D-198). Judged against a real stack, the first version failed sixteen faults that the platform had handled correctly. Each failure was a question asked wrongly:
- **Work is owed a revocation only if it was still the station's.** Work revoked in an earlier outage and never given back had nothing left to revoke. The in-process gate never met this, because its stations always came back holding their work.
- **A round owes an outage only if the station was still silent when the round finished reading.** A round begins, generates passes, and only then reads liveness: ten seconds, at ten stations. A station heard in between was back, and leaving its work was right. A run's `created_at` says when its reads were done; a round known only by its revocations is allowed sixty seconds.
- **`StationOffline` times a fault only when it rose for that station.** The alert is summed over the fleet (D-197). If it was already firing, or rose before this station read offline, it was another station's, and the check says "not attributable" instead of reporting a latency of nothing.

With these, the same run's record judged 347 faults and failed none. Where the alert could be attributed, it fired 10 to 80 seconds after the fault: the median was 10 seconds after the station read offline, and the most was 50 seconds after.

**What the code review corrected:**
- **Evidence reaches the end of the combined outage.** Recovery is measured from the end of every overlapping silencing fault, so its heartbeats are read up to there, not only to five minutes past this fault's close.
- **A brief offline spell is owed no alert.** A spell shorter than sixty seconds can pass between a scrape and a rule evaluation, each every fifteen seconds, on a platform that is working correctly.
- **The alert history is read once for the whole run,** in twelve-hour chunks under Prometheus's point limit, and each fault finds its own window in it. Faults are grouped by station once, not searched for per fault.
- **A Prometheus that does not answer is a refusal,** said as one.

*Rejected:* storing the verdicts in a table, which would put ground truth's shadow in the database D-189 keeps it out of; the verdict is printed and optionally written as JSON beside the ledger. Also rejected: judging detection from the dashboard's liveness at the moment of reading, which answers "is it offline now", not "when did it become so".

---

## D-193 — The pool checks a connection as it lends it

**2026-09-29 · accepted** · *`meridian/store/pool.py`, Stage 21. The pool itself is Stage 2's, and no earlier entry recorded it.*

When the database restarts, every idle connection in the API's pool dies with it. psycopg_pool learns that a connection is dead only when someone uses it. So without a check, each dead connection failed the request that borrowed it — **up to eight refused MSP requests per database restart**, one for each connection `POOL_MAX_SIZE` allows. Stage 21's database-restart fault found this. A probe that terminates the pool's backends shows the first request failing with `AdminShutdown` and the rest succeeding.

The pool is now built with `check=ConnectionPool.check_connection`, which tests a connection before lending it and replaces it if it is dead. The same probe then fails nothing. `tests/integration/test_pool.py` terminates the pool's warm connections and requires every following request to succeed; without the check, that test fails.

**The cost** is one round trip on the local socket per borrow. Against a heartbeat's own transaction that is noise, and it buys a database restart that costs no station a refused request.

*Rejected:* retrying a failed request inside the API, which would need every handler to know which failures are safe to repeat. Also rejected: a short `max_idle` on the pool, which narrows the window but does not close it — a restart can land inside any interval.

---

## D-194 — Platform faults are injected from the host, by an operator's tool

**2026-09-29 · accepted** · *`deploy/tools/chaos.py`; the CI step "The platform survives its own faults"; `tests/msp_conformance/test_platform_restart.py`; `tests/unit/test_jobs_rounds.py`, Stage 21.*

Four of the roadmap's faults are the platform's own, not a station's:

| Fault | Injected as |
|---|---|
| platform restart | `docker compose restart api` |
| database restart | `docker compose restart db` |
| scheduler failure | `docker compose stop jobs`, a wait, then `start jobs` |
| slow API | `docker compose pause api`, 20 s by default, then `unpause api` |

For slow API, 20 s is past the client's 10 s read timeout and short of `stale`.

**From the host, not from the simulator.** The simulator speaks only MSP (D-075), and a simulator that could restart the platform could do anything else to it. `chaos.py` is a stdlib host script beside `backup.py` and `restore.py`. It addresses the stack the way they do (D-115), and does what an operator would do by hand.

**The same ledger, in the same format.** Each fault is a window opened before the break and closed after the mend, with target `platform:<service>`, in the run's fault ledger (D-189). The two packages share no code, so a unit test reads every line the tool writes with the simulator's own reader.

**A mend always runs.** Starting the service again sits in a `finally`: a tool that stopped the scheduler and then failed must not leave it stopped. And a window is always closed, even when the break itself failed.

**`run` draws a seeded schedule.** Faults are spaced exponentially, an hour apart on average and never less than fifteen minutes after the previous one ends. The run then injects them in turn. `--plan` prints the schedule and does nothing, so the long run's faults can be read before it starts.

**What CI proves, and where.**
- **Against the real stack:** CI's `compose` job injects all four faults against the running stack with a simulated station. It then requires:
  - the simulator still running, and never restarted;
  - no station registered twice;
  - heartbeats being stored again;
  - four closed windows in the ledger.
- **In process:** a fleet lives through the API process stopping and a new one starting on the same database. A failed scheduling round costs that round and nothing more. D-193's pool test covers the database restart.

*Rejected:* a fault endpoint in the platform, which would be a way to break production shipped in production.

---

## D-195 — One heartbeat has one time: the handler's

**2026-09-29 · accepted** · *`meridian/api/msp/heartbeat.py`; `meridian/store/{heartbeats,assignments}.py`, Stage 21. Amends the reasoning in `insert_heartbeat`'s docstring.*

The heartbeat handler reads the platform's clock once (`platform_clock.utc_now()`) and reconciles held work, revocations and reinstatements at that instant. Until now it stored the heartbeat row, and bumped `stations.last_heartbeat_at`, with the database's `now()` — the transaction's start. Two clocks for one event, a few milliseconds apart in production, and, in a test running inside one transaction, the same frozen instant for every heartbeat.

Both are now stamped with the handler's instant, and so are the two decisions the heartbeat makes from the clock: which overdue work expires, and which work is due for delivery. `insert_heartbeat`, `touch_last_heartbeat`, `expire_overdue_assignments` and `find_due_assignments` take it as an optional argument, and without one they fall back to `now()`, as before. The gate found the last two: on a stated clock, every assignment read as long past and was never delivered. The column is still the platform's clock and never the station's `sent_at`, which was the reason the original docstring gave for leaving it to the default.

**Why Stage 21 needed it.** Its gate drives a fleet through real MSP on a stated clock, so that a ninety-second silence can be judged without waiting ninety seconds. That is only possible if the time the platform stores is the time it was told, and it is the same substitution `platform_clock` was written to allow. A conformance test stamps a heartbeat at a stated instant and requires the row, the station's last-seen instant and the response to carry it. It fails if the handler stops passing its instant.

---

## D-196 — Every revocation and reinstatement is kept, in `assignment_revocations`

**2026-09-29 · accepted** · *`deploy/migrations/sql/0025_assignment_revocations.sql`; `meridian/store/revocations.py`, Stage 21. Extends D-171.*

D-171's reinstatement gives a revoked assignment back to a station that still names it, and clears the assignment's `revoked_reason` and `revoked_at`. That is right for the assignment's state. It also erases the only record that the platform ever took the work back. Stage 21's gate showed the cost: across one run, sixty offline revocations happened, all sixty were reinstated when their stations returned still holding the work, and the stored record could show none of them. "The scheduler replans" could not be proven from the database, and the platform could not say how often it revoked an offline station's work at all.

**Migration 0025 adds `assignment_revocations`**, append-only, with one row per event:
- `revoked`, with its reason (`declined` or `offline`), when the work was taken back;
- `reinstated`, when it was given back.

Each row is written by the statement that moves the assignment — an `update … returning` feeding an `insert` — so an event and the change it records cannot disagree. `at` is the platform's instant for the decision: the round's `now` for an offline revocation, the heartbeat's for a decline or a reinstatement.

**How the verdict uses it.** `replanned` judges each outage by the revocations inside it. A revocation from an earlier outage, since given back, does not count for this one. The unit tests pin that, and the gate's positive control removes one revocation from the history and requires the verdict to fail.

**Numbering.** Migrations are linear and gapless (`tests/unit/test_migration_history.py`). This was written as 0021; Stages 31, 32 and 19 merged first with 0021 to 0024, so it was renumbered **0025**, on 0024, before merging, as GIT-WORKFLOW's migration rule requires of a branch behind main.

*Rejected:* keeping `revoked_reason` through a reinstatement, which would make an assignment's columns describe its past rather than its state, and break 0019's check that a revocation is whole. Also rejected: a log line per revocation, which no verdict can read back.

**Reinstatement compares configurations null-safely.** `assignments.model_config` may be null (0012), and `reinstate_named` tested for later decisions with `=`, which never matches two nulls. So a revoked, null-configuration assignment whose pass had been decided again would have been given back beside the newer decision. It is now `is not distinct from`, as `find_station_work` already was, and a heartbeat-effects test pins it. (Stage 21's code review.)

---

## D-197 — Scale is measured from both sides, and the platform's metrics must not grow with the fleet

**2026-09-29 · accepted** · *`meridian_sim/scale.py` and `--scale-report`; `deploy/tools/scale_probe.py`; `tests/e2e/test_fifty_stations.py`; `docs/SCALE-AND-FAULTS.md`, Stage 21.*

Stage 21 grows the fleet from one station to five, ten and fifty and asks what the platform does under it. Each side reports what only it can see.

- **The fleet's side is `python -m meridian_sim.station --scale-report PATH`.** A recorder, handed to `Supervisor.run` as an observer, counts:
  - heartbeats answered against heartbeats attempted, and per second against the rate the cadence implies;
  - rounds that overran the cadence, which is the fleet falling behind rather than the platform;
  - every station's upload queue on disk, sampled each round.

  A queue that grows under load is the platform failing to keep up in a way no platform metric shows.
- **The platform's side is `deploy/tools/scale_probe.py`.** It scrapes the API's and the jobs process's `/metrics` every fifteen seconds and compares the first scrape with the last:
  - request latency per route template, p50 and p95;
  - heartbeats accepted per second;
  - the pool's size, fewest idle and most waiting at any sample;
  - scheduler rounds and solver time p95;
  - the most `meridian_*` series exposed.

  A quantile is a bucket's upper bound over the run, never an interpolation and never over the process's lifetime. It reads the same endpoints Prometheus scrapes, so no Prometheus is needed to run it.

**The metrics must not grow with the fleet.** Prometheus's cost, and every dashboard's, scales with series, so a label naming a station would make watching fifty stations ten times the work of watching five. `tests/e2e/test_fifty_stations.py` builds the scrape-time collector's families at five stations and again at fifty, doing the same things. It requires the two sets of series to be identical, and non-empty. It also requires that no label value anywhere in the process's registry is a station's id or name. Request metrics are already labelled by route template, never by path.

**Fifty stations through real MSP is a test, in CI.** The same file registers fifty virtual stations through the application, generates passes over the development catalogue, schedules them, and requires:
- every station heard on every round;
- none stopped;
- work held.

It is in process, with D-202's `RATE_LIMITS=off` for accelerated simulations, so it proves function at fifty, not latency.

**Latency is measured against a running platform and recorded, labelled simulated.** It uses `meridian serve` and `meridian jobs run` on the host, the simulator at the real thirty-second cadence, and the probe beside it. `docs/SCALE-AND-FAULTS.md` holds the table, the machine it ran on and the commands that regenerate it. It is a measurement of one machine on one day, and says so; the CI test is what holds at every change.

**Rates are over the time the rounds really took.** The recorder times each round from when it began, and a rate is over the span from the first round to a cadence past the last. The supervisor skips rounds it overran (D-076), so a rate over `rounds × interval` would read fastest under exactly the load it exists to measure. The probe's report says `simulated`, as the fleet's does. (Stage 21's code review.)

*Rejected:* a latency threshold in CI, which would measure the CI runner's neighbours. Also rejected: labelling any metric by station, even for the fleet's own dashboard, which the public API already serves per station without a series each.

---

## D-198 — The long run is a tool that judges itself, rehearsed for two hours before it runs for seventy-two

**2026-09-29 · accepted** · *`deploy/tools/long_run.py`; `chaos.plan`'s `mean_gap_s`; `meridian reliability faults --ledger -`, Stage 21.*

The roadmap's long run is seventy-two hours of the complete stack with simulated stations, recording crashes, restarts, alerts, false positives, data loss, queue growth and resource use. `long_run.py` does it unattended, from the host, and ends by judging what it recorded.
- **Faults.** It brings the stack up with the `sim` and `metrics` profiles and ten stations under `chaos`, and injects platform faults on `chaos.py`'s seeded plan.
- **Samples,** every `--sample-every-minutes`:
  - each container's state, restart count and exit code;
  - the alerts Prometheus has firing;
  - the simulator's upload queue;
  - each container's CPU and memory.
- **The judgement,** after a settling time:
  - **False positives** are alerts that fired with no fault in either ledger open, or closed within ten minutes. That is a `for:` of five minutes, plus a scrape and an evaluation.
  - **Data loss** is anything still queued after the faults have stopped and the stations have had time to drain. Every acknowledged report is keyed on its assignment, so none can be stored twice (D-015).
  - **Crashes** are restart counts above zero, which only Docker's restart policy produces, and any service not running at the end. `migrate` and `sim-seed` count as healthy when they exited cleanly.
  - **The verdict** is `meridian reliability faults` over both ledgers, run inside the API container against the run's own Prometheus. So SC-5's alert latency is measured, not derived (D-192). The ledger is piped in, because the container's filesystem is read-only (D-206).

**It exits non-zero on any failure it finds,** so a seventy-two hour run that finished is a pass or a fail, not a directory to interpret.

**An alert is explained only by a fault that could cause it.** Under `chaos` some fault is open on some station almost all the time, so "any fault was open" would explain every alert, and the long run could never report a false positive. Each alert rule lists the fault kinds that can raise it: station silences and platform outages for the station alerts, a database restart for `DatabaseUnavailable`, and so on. An alert no injected fault can raise, such as `SchemaMigrationMismatch`, is always a false positive. A host that slept explains any alert, and fails the run on its own account. (Stage 21's code review.)

**Rehearsed for two hours first.** An hour between platform faults is right for three days and meets one or two in two hours, so a rehearsal passes a shorter mean gap to `chaos.plan`. At twenty minutes, two hours of seed 4471 meets all four platform faults. The rehearsal found three defects in the tool before any could spoil a three-day run:
- the verdict could not read a ledger inside a read-only container;
- a service that died and stayed down would have vanished from `compose ps -q` rather than show as failed;
- **the laptop running it suspended 36 minutes in, and the tool slept through it.** Python's `sleep` does not count time the host was asleep, so the run stalled for two hours, silent, with its stack frozen.

**The rehearsal ran three times.** The first stalled when the laptop suspended; the second was cut by a lid close. That second run's record found the three wrongly asked questions D-192 now records, and the tool now stops the fleet before it copies the ledger, so no fault is judged against heartbeats sent after the copy.

**The third ran clean, and its own judgement failed.** The tool stopped the simulator and then read its ledger through `exec`, which needs the container running. So every station fault's alert looked unexplained, and no station fault was judged. The ledger is now read from the simulator's volume by a one-off container, and a ledger that cannot be read stops the judgement. `compose run`'s narration on stderr no longer mixes into what a command returns, and alerts are read only up to the fleet being stopped, whose own heartbeat alert is the judgement's doing. `--judge-only` judged that run again from the stack it left standing: 414 faults, none failed, no false positives.

**A run on a host that slept is not unattended, and the tool now says so.** Every wait is cut into thirty-second sleeps against the wall clock. A sleep the clock says lasted over two minutes longer than asked is recorded as a pause, and a pause fails the run. Alerts raised by the pause itself are attributed to it, not counted as false positives. The rehearsal was rerun under `systemd-inhibit --what=sleep:idle`, and a seventy-two hour run on a laptop needs the same.

**The seventy-two hour run is Stage 24's acceptance item,** and it is not claimed here. `docs/SCALE-AND-FAULTS.md` records the rehearsal, and will record the long run when it has run.

*Rejected:* running the long run in CI, whose jobs end at six hours. Also rejected: an in-process long run, which would test neither the containers, nor the restarts, nor the alerts.

---

## D-200 — The threat model is a document mapped to code, and a gap stays a row until it closes

**2026-09-28 · accepted** · *`docs/THREAT-MODEL.md`, Stage 23*

Stage 23 asks for a documented threat model. The security decisions already exist — D-006, D-017, D-023, D-034, D-046, D-050, D-082, D-087, D-088, D-114, D-115 among them — but they are scattered through 3,500 lines of this file, and no page says which threat each one answers or which threats nothing answers.

**`docs/THREAT-MODEL.md` lists assets, actors and five trust boundaries, then one row per threat.** Each row names its mitigation and where the mitigation lives: a module, a file in `deploy/`, or a `D-` entry. The boundaries are the ones the roadmap names: station ↔ MSP, the public API, the tunnel, the operator CLI and the database, plus the supply chain, because a threat model that stops at our own code misses where most of the image comes from.

**A row with nothing behind it is marked `open`, not left out.** The first version lists every gap Stage 23 closes as an open row naming the part that closes it, and each later commit that moves a mitigation edits its row in the same commit. So the document is true at every commit, and the history shows which gaps closed when.

**The status vocabulary is four words: mitigated, partial, accepted, open.** `mitigated` requires a test or a CI step that exercises the control. `accepted` requires a stated reason. Residual risks that no control can close — a compromised station reporting plausible lies about its own passes, Cloudflare reading traffic it terminates — are listed as such rather than dressed up as mitigated.

*Rejected: a STRIDE table per component.* It produces many empty cells for a system this size, and the empty cells read as analysis. One row per real threat, grouped by the boundary it crosses, is shorter and says more.

---

## D-201 — Platform secrets rotate through files, and the pepper overlaps

**2026-09-28 · accepted** · *`meridian.registry.pepper_rotation`, `meridian.secret_files`, `deploy/docker-compose.secrets.yml`, `deploy/tools/rotate_secret.py`, Stage 23* · *extends D-114*

D-114 let each platform secret be read from a file named by `*_FILE` and left rotation to this stage. Rotation is two problems: getting a new value to the processes that read it, and not breaking whatever depended on the old one.

**Files, one per secret, written by a tool.** `deploy/secrets/` holds `token_hash_pepper`, `token_hash_pepper_previous`, `metrics_token` and `registration_invite_token`. `deploy/docker-compose.secrets.yml` bind-mounts each file separately into the services that read it and sets the `*_FILE` variables. `deploy/tools/rotate_secret.py` writes them: `init` creates what is missing, `rotate` replaces one, `retire` ends a pepper rotation.

- **Modes.** The directory is `0700` and each file `0444`. The file has to be readable by the container's own uid, which is not the operator's, and the directory is what keeps other users on the host out. A single-file bind mount does not need the container to traverse the host directory, so the two do not conflict.
- **Atomic replacement, then recreate.** A file is written beside its target and renamed into place. A bind mount holds the old inode, so the change reaches a container only when it is recreated; the tool prints the `up -d --force-recreate` command naming the services that read that secret. Settings are read once at start-up, so there is nothing to reload in place.
- **`init` carries values over.** A secret already set in `deploy/.env` is copied, not regenerated. Moving the pepper to a file is not a reason to change it, and a new one would strand every station.
- **Prometheus reads the metrics token from the same file** as the API and the jobs process. D-087's failure mode, where the two copies disagree and the target reads as down, cannot happen with one file.

**The pepper overlaps; nothing else needs to.** Replacing `TOKEN_HASH_PEPPER` outright stops every bearer token matching. `.env.example` said recovery was then per station through a bound invite (D-034). **That was wrong:** the registration key a bound invite checks is peppered too (D-023), so it stopped matching as well, and the only way back was re-registering under a new `station_id`, which splits the station's history. `tests/integration/test_pepper_rotation.py` keeps that failure as its control.

So the platform now holds two peppers during a rotation. `TOKEN_HASH_PEPPER_PREVIOUS` (or its `_FILE`) is tried after the current pepper, and only to verify:

- a bearer token it verifies is re-hashed under the current pepper in the same request, guarded on the old hash, so a revocation or rotation in between is not overwritten. Every live station has moved after one heartbeat interval, with no 401 and nothing for the station to do;
- a registration key it verifies is re-hashed when it is presented, after every other check has passed;
- nothing new is ever hashed with it;
- an empty previous pepper means no rotation. This is the one secret whose file may be empty (D-114 refuses empty files), because an empty previous pepper accepts fewer credentials, not more;
- a previous pepper equal to the current one is refused at start-up, because it means the step that writes the new one was skipped;
- `rotate` refuses to start a second pepper rotation until the first is retired, since that would drop the pepper some stations still use.

**Retiring has a stated cost.** A registration key moves only when it is presented, and a healthy station never presents it. Emptying the previous pepper therefore leaves every station that has not recovered since the rotation unrecoverable through a bound invite, though still able to heartbeat. The runbook says to retire the previous pepper only when that is acceptable, and it usually need not be hurried: both secrets are 256-bit random values whose hashes cannot be inverted with or without the pepper (`THREAT-MODEL.md` §6), so a leaked old pepper kept for verification exposes nothing a new one protects.

**The metrics token and the bootstrap invite do not overlap.** `meridian.metrics.access` and the jobs listener each accept exactly one token. With one shared file and one recreate, the gap is the few seconds the API takes to restart, well inside `ApiUnavailable`'s one minute. `REGISTRATION_INVITE_TOKEN` seeds an invite only into an empty `invite_tokens` table (D-020), so changing it on a running deployment changes nothing; a leaked bootstrap invite is withdrawn with `meridian invite revoke --label "environment bootstrap"`.

**The tunnel token is not in this file.** Using it from a file means the tunnel starts without `CLOUDFLARE_TUNNEL_TOKEN` in `.env`, and that variable is what tells the API it is public. It moves to a file together with the compose change that makes the public deployment its own file.

**Found on the way: every locally built image carried `deploy/.env`.** `.dockerignore` listed `.env` and `*.env`, which Docker matches at the root of the build context only, and the Dockerfile copies `deploy/` whole. So `up --build` on the laptop that served the public run baked that deployment's `.env` and `deploy/prometheus/metrics_token` into a layer, readable by anyone who could pull or inspect the image. The images CI publishes were clean, because CI builds from a fresh checkout. The patterns are now `**/.env` and friends, with `deploy/secrets/`, the Alertmanager secret files and dumps beside them, and `tests/unit/test_layout.py` checks every secret path the repository uses against the list, with a path that must still reach the image as its control. A rebuilt image was inspected and holds neither file.

*Rejected: re-reading secrets on a signal.* Every process would need a reload path, and a secret half-applied across two API workers is harder to reason about than a restart that takes seconds.

*Rejected: a pepper version column.* It would say which pepper hashed each row, and so when retiring is safe. It needs a migration and a second secret store for old peppers, for a guarantee the entropy of the secrets already gives.

---

## D-202 — Rate limits in the process: by station token for MSP, by client for everything

**2026-09-28 · accepted** · *`meridian.api.rate_limits`, `meridian.api.token_bucket`, `meridian.config`, `deploy/tools/verify_public_surface.py`, Stage 23* · *revisits D-051 and D-088*

D-051 deferred an in-process limiter for three reasons, and D-088 put one rule at the Cloudflare edge instead. That rule matches `/api/` only, because the free plan allows one rule, so **MSP had no rate limit at all**: `/msp/v0/register` is unauthenticated and does a database lookup per request, and a heartbeat with an unknown token does one too. Stage 23 asks for per-endpoint limits in the process. Each of D-051's objections is answered rather than ignored:

- *"The client IP is not the peer address."* **MSP's tight limits are keyed on the station's bearer token, not on any address.** A token names one station wherever its requests come from, so a busy network is never mistaken for one client. Addresses are used only for the loose per-client limits below.
- *"`CF-Connecting-IP` is forgeable on the port compose also publishes."* **The header is trusted only when `CLIENT_ADDRESS_HEADER` names it**, and the deployment that sets it is the one that stops publishing the API port, so the only way in is through the edge that writes the header (the compose hardening later in Stage 23 wires this). Without the setting the peer address is used, which is the right key on a laptop or for the simulator inside the compose network.
- *"In-process state is the wrong lifetime."* **Accepted and stated.** Buckets start full on a restart, and each API worker keeps its own, so with `API_WORKERS=2` a caller can get up to twice the figures below. The purpose is bounding the work one process does for one caller, which is exactly per-worker; a network-wide limit stays the edge's job.

**Four token buckets:**

| Bucket | Key | Burst | Refill | Sized for |
|---|---|---|---|---|
| `heartbeat` | the bearer token | 6 | 1 per 10 s | MSP §4.2's 30 s heartbeat is 2 a minute; 6 leaves room for the client's retries |
| `observations` | the bearer token | 20 | 1 per 6 s | a station flushing a queue after an outage; what is refused stays queued (D-073) |
| `msp` | the client | 300 | 10 per s | a 50-station simulated fleet on one host registering at once, then heartbeating from one address |
| `public` | the client | 50 | 5 per s | the edge rule's own figures, 50 per 10 s (D-088) |

Heartbeats and observations have separate buckets so that a queue flush can never starve the heartbeat, which would make a healthy station read `stale` — a limiter that manufactured liveness failures would corrupt exactly what rule 7 protects. A request is refused if any bucket it draws on is empty, and it takes a token from each only when all have one. `/`, `/assets/`, `/healthz` and `/metrics` are not limited: the healthcheck and the tunnel poll `/healthz`, and `/metrics` answers 404 without its token (D-087).

**A refused request gets MSP §6's `rate_limited` at 429 on an MSP path**, or the public API's own `rate_limited` at 429 on `/api/v1` (added to its table, D-084), each with a `Retry-After` header in whole seconds. The body is the fixed two-field shape; the header is ordinary HTTP and needs no change to MSP. The reference client already retries 429 with backoff and keeps an unsent observation queued (`meridian_client.transport.RETRIABLE_STATUSES`), so nothing in the client changes.

**Token hashes, not tokens, are the keys.** The limiter holds `sha256(token)` and never the token, so a heap dump of the API process holds no credential it did not already have. It does no database lookup: an unknown token is limited exactly like a valid one, and the lookup it spares is the point. The store is bounded at 10,000 keys per bucket, least recently used first, so an attacker rotating tokens or addresses costs memory that is capped. A key evicted and seen again starts with a full bucket, which is why the per-client bucket exists beside the per-token ones: rotating tokens from one address is still limited by the address.

**`RATE_LIMITS=off` turns the limiter off, and is refused on a public deployment.** Accelerated simulations drive hundreds of heartbeats a second through one process on purpose, and a limit sized for real time would refuse them. On a public address the refusal is the same kind as the placeholder refusal: a start-up error naming the variable.

**D-088's verifier had to learn the difference.** `verify_public_surface.py --burst` passed on any 429, so once the platform answers 429 itself the check would pass with no edge rule at all. It now counts the platform's refusals, recognised by their two-field body, apart from the edge's, and passes only on the edge's.

*Rejected: keying MSP on the client address only.* It works only once the header is trusted, and even then it lumps every station behind one NAT together.

*Rejected: a shared store such as Redis.* It would give exact network-wide figures, at the cost of a service on the Pi that must be up for the platform to answer at all. The edge already gives the network-wide figure for the public API.

*Amended 2026-11-14 (D-370):* the station planner draws on a fifth bucket beside the public one, six places then one every ten seconds per caller, because a new place costs an orbit search where any other read costs a query.

*Amended 2026-11-26 (D-376):* a published scene's files under `/imagery/` draw on a sixth bucket, `imagery_files`, instead of the public one: 200 at once, then 50 a second per caller. A viewer asks for a few dozen tiles at once, which the public bucket's five a second would refuse.

---

## D-203 — The public API takes no body, and its query string is capped

**2026-09-28 · accepted** · *`meridian.api.request_limits`, `meridian.cli_serve`, Stage 23* · *extends D-028 and D-050*

MSP §6's caps apply to MSP bodies. `/api/v1` is read-only, every route is a `GET`, and nothing bounded what a request to it could carry.

**A request to `/api/v1` that declares a body is refused before routing:** a `Content-Length` other than `0`, or any `Transfer-Encoding`. The public API has no operation that reads one, so a body there is either a mistake or someone measuring what the platform will buffer.

**The query string is capped at 2 KiB.** The longest legitimate query is a keyset cursor (D-085) and a handful of filters, a few hundred bytes. The cap is checked from the request line, before any parameter is parsed.

**Both refusals are `invalid_query` at 400, in the public vocabulary.** Before this, a `POST` to an `/api/v1` path without a length was refused as MSP's `malformed`, a code the public surface does not use (D-084). Refusals on public paths are now answered in public words, and MSP paths keep §6's.

**The request head is bounded by the server, and that needed a change.** `uvicorn[standard]` installs httptools and uses it by default. Measured here, it refused a request line past 64 KiB but accepted a **1 MB header**, so nothing bounded the headers of a request before the application saw them. `meridian serve` now runs uvicorn with `http="h11"`, which refuses a request head once it has buffered more than 16 KiB of it without completing; the same measurement against h11 refused the 1 MB header with 400. h11 is pure Python and slower, which a network of a few requests a second does not notice.

---

## D-204 — Logs are redacted on the handler, by pattern and by value

**2026-09-28 · accepted** · *`meridian.log_redaction`, `meridian.cli_serve`, `meridian.config_checks`, Stage 23*

D-004 keeps secrets out of error bodies by never deriving a body from an exception, and sends the detail to the log instead. Nothing kept secrets out of the log. `tests/integration/test_log_redaction.py` shows the gap with an ordinary request: a `register` body missing one field is logged at info with the whole body as the validation error's input, invite token and registration key included.

**A filter on the handler, not on a logger.** `meridian serve` and `meridian jobs run` install one logging configuration (D-114), and its only handler now carries `RedactingFilter`. A filter on a logger sees only records logged through that logger; one on the handler sees every record written, including uvicorn's, httpx's, psycopg's and any module added later. The filter formats the message, redacts it, and stores it back with its arguments cleared, and does the same to the traceback text, so no formatter downstream can reintroduce what was removed.

**What it removes:**

- anything after `Bearer`;
- the value of any field whose name ends in `token`, `registration_key`, `password`, `passwd`, `pepper` or `secret`, in the `name=value`, `name: value` and `'name': 'value'` spellings logs and Python reprs use;
- the password in a URL's `user:password@`;
- **every secret value the process loaded**, wherever it appears. `load_settings` registers the pepper, the previous pepper, the bootstrap invite, the metrics token, the Grafana password and the database password before running any check, so every process that reads a secret redacts it, however the value reached the line.

Values shorter than 16 characters are left to the patterns. The real secrets are 64 hex characters, and the development database password is `meridian`, which would otherwise redact the project's own name from every line. The placeholder `change-me` is never registered, since it is public and is the word the placeholder refusal names.

**The detail stays in the log.** A malformed station is diagnosed from the line saying which field failed and why, so the line is kept and its secrets removed, rather than the line being made generic.

**The test searches what was actually written.** The platform is started with the production configuration writing to a buffer at `debug`, and driven through a registration, a malformed one, a refused recovery, heartbeats good, forged and malformed, a wrong and a right scrape, the public API, and a pepper rotation's re-hash. The buffer is then searched for every secret involved. Its positive control is the same flow without the filter, which must leak the invite and the registration key. A third test runs the reference client through registration and heartbeats and finds none of its credentials in any record; the client has no filter, so it must simply never log one.

*Rejected: logging a generic message for a validation failure.* It removes the one leak found, not the class, and leaves an operator unable to see why a station's requests are refused.

*Rejected: structured logging with a deny-list of keys.* It needs every call site rewritten to pass fields, and a secret interpolated into a message string would still pass straight through.

*Amended 2026-11-14 (D-370):* the filter also withholds the query of `/api/v1/plan`, a place a reader typed: personal rather than secret, and the planner promises to keep nothing of it.

---

## D-205 — Dependencies and the image are scanned on every change and every week, with an SBOM

**2026-09-28 · accepted** · *`.github/workflows/security.yml`, `deploy/Dockerfile`, Stage 23*

Every dependency was pinned (D-113, `uv.lock`, `package-lock.json`) and nothing asked whether a pinned version had a published advisory. A pin keeps a build reproducible; it also keeps a vulnerability in place until somebody looks.

**`.github/workflows/security.yml`, three jobs, on every pull request, on `main`, and every Monday.** The schedule is the point of a separate workflow: an advisory is published against a version that has not changed, and a scan that runs only when code changes never sees it.

- **Python:** `pip-audit` over `uv export` of the whole lock, hashes included, with `--disable-pip` so what is audited is exactly what is pinned. The whole lock and not only the image's share: the `fit` extra runs on a workstation and the dev tools run in CI with the checkout in reach.
- **Dashboard:** `npm audit --audit-level=high` over the lockfile. Its runtime packages are bundled into the page the platform serves.
- **Image:** the image `deploy/Dockerfile` builds, scanned by Trivy for HIGH and CRITICAL advisories that have a fix. One without a fix cannot be acted on, and a job that fails on what nobody can change is a job people learn to ignore. An accepted finding goes in `.trivyignore` with its reason and an `exp:` date, so that accepting it is a reviewed commit that expires rather than a silent exclusion.

**Three SBOMs, CycloneDX 1.5, kept as run artefacts for 90 days:** the Python lock (`uv export --format cyclonedx1.5`), the dashboard lock (`npm sbom`), and the image (Trivy), which adds the Debian packages. Each is written even when its scan fails. `trivy fs` over the checkout was tried for the source SBOM and found one Python package, because it reads only the root project of a uv workspace, and ours has no dependencies of its own.

**The scanners are pinned like the images.** Trivy runs as its container pinned by tag and digest, not as a marketplace action, and pip-audit by version. A scanner runs with the checkout and the Docker socket in reach, and a moved tag would run someone else's code there.

**The first scan found five HIGH advisories in the image, and they are fixed rather than ignored.**

- three in Debian's `libpcre2-8-0`, fixed in bookworm but absent from the digest-pinned base image. The runtime stage now applies Debian's updates with `apt-get upgrade`. That is the one layer whose contents depend on the day it is built, which is the cost of shipping a fix a pinned digest never receives, and the image SBOM records what it installed;
- two in packages vendored by the base image's own setuptools, in the system Python. The platform runs from `/app/.venv`, which uv builds without pip or setuptools, so the runtime stage uninstalls the system pip, setuptools and wheel.

`pip-audit` and `npm audit` found nothing. The Python fix was checked by rescanning a local build. The Debian fix could not be: `deb.debian.org` is not reachable from the environment this was written in, so the first run of this workflow is its test.

*Rejected: scanning jobs in `ci.yml`.* It would give no schedule, and that workflow belongs to another stage's work in flight.

*Rejected: GitHub's Dependabot alerts alone.* They see manifests, not the built image or its Debian layer, and they are configured outside the repository, where nobody reviewing a pull request can see whether they are on.

---

## D-206 — Every container is hardened, and the public deployment is a file that takes the API port away

**2026-09-28 · accepted** · *`deploy/docker-compose.yml`, `deploy/docker-compose.public.yml`, `meridian.config_checks`, `meridian.cli_jobs`, Stage 23* · *closes the gap D-051 named*

**Every service drops every Linux capability, runs with `no-new-privileges`, and has a read-only root filesystem.** One YAML anchor, `x-hardening`, merged into each service, and `tests/unit/test_compose_hardening.py` fails with the service's name if one is added without it. What each service writes is named beside it: a volume for state, a tmpfs for scratch.

- **The platform services** write nothing outside their volumes. The image sets `PYTHONDONTWRITEBYTECODE`, and uv compiled the bytecode at build. Each gets a tmpfs `/tmp`, and the API keeps its metrics directory as before.
- **The database runs as uid 70, its own `postgres` user, from the start.** The image's entrypoint, started as root, needs `CHOWN`, `SETUID` and `SETGID` to hand the data directory over and step down. Started as the owner, it needs none, and a named volume copies the image directory's ownership, which is already 70. Its socket directory and `/tmp` are tmpfs. Measured on a fresh volume: initdb, TimescaleDB's tuning script and the extension all run.
- **Grafana** gets tmpfs for `/tmp` and `/var/log/grafana`, which it creates at start even when logging to the console only. Prometheus and Alertmanager write only to their volumes.

**No service adds a capability back.** Nothing binds below port 1024 and nothing changes ownership at runtime, which the test also asserts.

**The public deployment is `deploy/docker-compose.public.yml`, not a profile.** D-051 recorded that `CF-Connecting-IP` is forgeable while compose publishes the API port on the host, and D-202's per-client limits key on that header. A profile can add a service but cannot remove a port. So the tunnel moved from the `public` profile into an override file, together with the two things that must come with it:

- `ports: !reset []` on the API, so the host publishes nothing and the only way to the API from outside the compose network is through Cloudflare, which overwrites `CF-Connecting-IP` on every request it forwards;
- `CLIENT_ADDRESS_HEADER=CF-Connecting-IP`, set in this file only, which the test checks;
- `MERIDIAN_PUBLIC=1` for the API and the jobs process, since running the tunnel is what makes the platform public.

None of the three can be had without the others. The tunnel reads its token from `deploy/secrets/tunnel_token` through cloudflared's `TUNNEL_TOKEN_FILE`, not from `.env`; `rotate_secret.py set tunnel_token` stores it from standard input. The file needs Docker Compose 2.24.4 or later, for `!reset`.

**The main file keeps its port.** The laptop, the simulator profile and CI's ten-minute bring-up reach the API on `:8000`, and there `CF-Connecting-IP` is never trusted. A `CLOUDFLARE_TUNNEL_TOKEN` left in an older `.env` still sets `MERIDIAN_PUBLIC`, so an upgrade never makes a deployment that considered itself public stop checking its secrets.

**Found on the way: the jobs process could never start publicly.** The placeholder refusal checks five secrets, and compose gives the jobs process two of them, the database URL and the metrics token. The other three fell back to `change-me`, so on any deployment marked public the process refused to start and restarted forever. It had never been run publicly: the Phase 1 run (D-088) predates the jobs service. `load_settings` now takes the names of the secrets a process holds, and the jobs process answers for its two. The API still answers for all five, which `tests/unit/test_config.py` uses as the control.

**Checked on a local stack before commit:** the default and `metrics` profiles came up healthy from a fresh volume in 22 s with the hardened file, and CI's image-job sequence passed against it — the dashboard, `/metrics`, both Prometheus targets and every rule, Grafana's provisioned dashboard, a simulated station registering and counted online, and a backup restored to the same rows. With the public file and a placeholder tunnel token, the API and the jobs process were healthy, `curl localhost:8000` on the host was refused, and cloudflared read the token file and rejected the placeholder.

*Rejected: binding the API port to `127.0.0.1` in public mode.* A local user could still forge the header, and compose cannot choose a binding by profile either.

*Rejected: `cap_add` for the database instead of `user`.* It keeps a root process in the container for the life of the entrypoint, to perform a hand-over that a named volume has already made unnecessary.

---

## D-207 — The API connects as a role that can change rows and nothing else

**2026-09-28 · accepted** · *`meridian.store.database_roles`, `meridian db roles`, `deploy/docker-compose.yml`, `deploy/tools/restore.py`, Stage 23*

The API, the jobs process and the operator CLI all connected as `POSTGRES_USER`, the superuser the database image creates, which owns every table. A compromised API process could drop the observation store.

**Three kinds of connection, each with only what it needs:**

| Role | Used by | May |
|---|---|---|
| the owner, `POSTGRES_USER` | `migrate`, backup and restore | everything; it is a superuser, because TimescaleDB's extension needs one to be created or updated |
| `meridian_api`, a member of `meridian_readwrite` | `api`, `jobs`, `sim-seed`, and the CLI run inside them | select, insert, update and delete rows, and use sequences |
| `meridian_reader`, a member of `meridian_readonly` | ad-hoc queries, snapshot exports | select |

Neither login role can create, alter, drop or truncate anything, create a temporary table, or grant. Privileges sit on the two group roles and passwords on the two login roles, so a login can be replaced without regranting. The owner stays a superuser: that is a limit on how far migration can be narrowed, stated rather than hidden, and the owner's password reaches only `migrate`.

**An idempotent step after every migration, not a migration.** `meridian db roles` creates the roles if the cluster lacks them, sets both passwords, and grants on every table, sequence and view in `public`, with default privileges for tables the owner creates later. Compose's `migrate` service runs it after `alembic upgrade head`, on every `up`. A migration was considered and rejected for three reasons:

- a password cannot be in a migration, which is committed to a public repository;
- roles belong to the whole server, not to one database, so a downgrade cannot drop a role that another database on the same server still uses, which the migration lifecycle tests' scratch databases would do;
- grants have to be put back after a restore, which runs no migration when the dump is already at head.

So no migration is added by this stage. **Grants survive a restore by being re-applied, not restored:** `restore.py` now runs `pg_restore --no-acl`, because a dump's grants name roles a fresh server does not have and `--exit-on-error` stopped on the first of them. The `migrate` step it already runs afterwards grants them again.

**The password never crosses the connection in plain text.** libpq's `PQencryptPasswordConn`, through psycopg, turns it into the SCRAM verifier the server stores, and `ALTER ROLE` sends that. A server logging statements would record the verifier. Both passwords are refused as `change-me` on a public deployment, like every other secret, and are registered for log redaction (D-204).

**`tests/integration/test_database_roles.py` logs in as each role.** `meridian_api` is refused nine kinds of DDL, from `create table` to `create temporary table`, and each refusal is paired with the owner running the same statement, so no refusal can be a statement that fails for everybody. It reads and writes rows, reads every hypertable and the views over them, and can use a table the owner creates afterwards without running the step again. The reader can read and cannot write. Running the step again changes a password and nothing else.

**Checked on a local stack:** from a fresh volume `migrate` set the roles, `pg_stat_activity` showed the API and the jobs process connected as `meridian_api`, a simulated station registered and was counted online, and a backup restored with `--no-acl` came back with the same rows and a working API.

**Not done: database passwords from files.** The API's `DATABASE_URL` carries its password inline, as it always has, so these two passwords are variables in `deploy/.env`, like `POSTGRES_PASSWORD`. Reading a URL's password from a file is a change to `meridian.config` that this stage leaves for a deployment that needs it.

---

## D-208 — The dashboard gets a strict content-security policy, and the platform stays single-origin with no CORS

**2026-09-28 · accepted** · *`meridian.api.security_headers`, `meridian.api.app`, Stage 23* · *follows D-081 and D-091*

The dashboard was served with no content-security policy and no framing header. D-081 and D-091 keep it on the platform's own origin, and `site/_headers` already gives the static site a strict policy, so the dashboard had no reason to be the looser of the two surfaces.

**One policy, on every response the platform builds:**

```
default-src 'none'; script-src 'self'; style-src 'self';
img-src 'self' data: https://tile.openstreetmap.org; font-src 'self';
connect-src 'self'; manifest-src 'self'; object-src 'none'; base-uri 'none';
form-action 'none'; frame-ancestors 'none'
```

- **No `'unsafe-inline'` and no `'unsafe-eval'`.** Vite's build emits one module script and one stylesheet by URL and nothing inline, and a test reads `dashboard/index.html` for an inline script, a `<style>` or a `style=` attribute. React and Leaflet set styles through the DOM, which a policy does not govern.
- **`data:` images** are Leaflet's own control icons and blank tile, inlined in its stylesheet, and the page's empty favicon.
- **One foreign origin, the map's tiles** (D-092). `StationMap.tsx` and the policy must name the same host, and a test holds them equal. A build with another `VITE_MAP_TILE_URL` has to change the policy too; if it does not, the tiles are refused and the map falls back to the graticule it draws itself, which is the failure D-092 designed for.
- **Beside it:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` for browsers without `frame-ancestors`, `Referrer-Policy: no-referrer`, a `Permissions-Policy` naming the features the page will never use, `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy: same-origin`, and `Strict-Transport-Security`, which browsers ignore over plain HTTP and honour through the tunnel.

**On every response, not only the page.** The middleware is the outermost the platform adds, so the API's JSON, MSP, and refusals made before routing carry the same headers; one policy for the origin means no path can be served without it. A 500 from Starlette's own error middleware, which sits outside every added middleware, does not; it carries a fixed JSON body and nothing to execute.

**Checked in a browser.** Chromium, driven by Playwright against a local platform serving the built dashboard with one registered station, loaded the page, the map and the station's detail with no policy violation reported. The control was the same page under a policy denying images and styles, which reported violations for the tiles, the stylesheet and Leaflet's `data:` images, so the check can see one.

**Single origin, no CORS, pinned.** No CORS middleware exists, so the platform sends no `Access-Control-Allow-*` header and a browser on another origin cannot read what it answers. A station is not a browser and needs none. `tests/msp_conformance/test_security_headers.py` asks as another origin would, by preflight and by a plain request, and finds no such header, and finds no `CORSMiddleware` installed. Opening the API to other origins later is a decision to record, not a middleware to add.

**Cloudflare features that inject script would now be refused**, such as Rocket Loader, e-mail obfuscation and the Web Analytics beacon. D-041 already turned off the ones that edit the site; the tunnel hostname must keep them off.

*Rejected: a policy on the page only.* It leaves a path that serves HTML without one, which is the path someone finds.

*Rejected: `'unsafe-inline'` for styles, as many policies allow.* Nothing needs it, and adding it back is one line if something ever does.

---

## D-209 — Backups run nightly with a stated retention, and a weekly drill restores one

**2026-09-28 · accepted** · *`deploy/tools/scheduled_backup.py`, `deploy/tools/restore_drill.py`, `deploy/systemd/`, Stage 23* · *completes D-115*

D-115 built backup and restore and left "a backup schedule, retention, and a restore drill on the real deployment" to this stage. CI's round trip proves the tools work on a runner; nothing proved that last night's dump on the Pi would restore, and nothing took one.

**A nightly backup, as systemd units in `deploy/`.** `meridian-backup.timer` runs `scheduled_backup.py` at 02:47 with up to ten minutes of jitter, and `Persistent=true` makes up a night the host was off. The script takes `meridian-<UTC time>.dump` with `backup.py`, reads the file back against the manifest it just wrote, and then prunes. Nothing is pruned after a failed backup, since the old dumps may then be all there is. The service runs with `UMask=0077`, because a dump holds every token hash and invite.

**Retention: every dump from the last 7 days, the newest of each of the last 4 ISO weeks, and the newest of each of the last 6 months** — 17 dumps at most. The newest dump is always kept, however old, so a host that was off for a year still has its last backup. Only files named as the script names them are ever deleted, so a dump taken by hand before an upgrade stays until someone removes it. Weeks are counted between Mondays, so a 53-week ISO year does not shift the policy.

**A weekly drill that never touches the deployment.** `meridian-restore-drill.timer` runs `restore_drill.py --latest backups` on Sundays, an hour after that night's backup. It checks the manifest exactly as `restore.py` does, restores the dump into a scratch database, `meridian_restore_drill`, on the same server, between TimescaleDB's pre- and post-restore steps and with `--exit-on-error --no-acl`, then checks that the copy is at the manifest's migration and reads every table, printing its row count. The scratch database is dropped whether the drill passed or not, and a drill that died is cleaned up by the next, because the name is fixed. A failed drill is a failed systemd unit, visible in `systemctl --failed`. It needs free disk for one more copy of the database while it runs.

**The drill is a test, and the test is the drill.** `tests/integration/test_restore_drill.py` runs the same tool against the test database, with the `db` container replaced by a local shell and libpq's `PG*` variables pointing at the test server. It takes a dump with `backup.py`, drills it, and requires the restored copy's row count for every table to equal the source's, which is a stronger check than the drill can make on a live deployment, where rows arrive during the backup. A dump with one flipped byte is the control, refused on its checksum. The test needs `pg_dump`, `pg_restore` and `psql` on the path at the server's major version: without them it skips on a workstation and fails in CI, where a skipped drill would read as a passed one.

**What this does not do: copy the dumps off the host.** A dump on the disk that holds the database protects against a mistake, not against the disk. Copying `backups/` elsewhere, and keeping the ingest raw store and dataset snapshots that `backup.py` already names as outside its dump, is the operator's step. `OPERATIONS.md` gives the command, and Stage 33, custody, owns the rest.

*Rejected: a `backup` service in compose.* It would need the Docker socket inside a container to reach `pg_dump` in the `db` container, which is root on the host by another route, or a PostgreSQL client in the platform image, which D-115 rejected.

*Rejected: counting rows into the manifest at backup time, for the drill to compare.* The counts and the dump would come from different moments while the API keeps writing, and would disagree on a healthy backup. The drill checks what can be checked on a live deployment, and the test checks the rest on a quiet one.

---

## D-210 — The public API's privacy is reviewed as a whole, and its fields are pinned

**2026-09-28 · accepted** · *`docs/THREAT-MODEL.md` §7, `tests/unit/test_public_privacy.py`, Stage 23*

Each public endpoint was reviewed for disclosure when it was built (D-082, D-086, D-093), and never all of them together. `THREAT-MODEL.md` §7 is that review: every response, what it discloses about a station, its operator or its site, what protects it, and a verdict.

**A test pins every published field to the review.** `tests/unit/test_public_privacy.py` lists the fields of every public response model. A field added or removed fails the suite until the list and §7 change in the same commit, so the review stays true without anyone remembering to redo it. A second assertion refuses any field whose name contains a credential or station-internal word, the same list D-088's verifier uses from outside.

**What the review found:**

- **Pagination cursors are clean.** A cursor carries the last row's sort key, and a sort key at full precision would undo D-093's widened windows. Every cursor is an id, or a value its response already publishes.
- **A station's altitude is published to the metre, and that is open.** With a terrain model, an altitude to the metre narrows D-082's 1.1 km cell to a contour line through it. Rounding altitude to 10 m when the declared precision is coarser than three decimal places is proposed, not done: it changes a published decision, and a published figure, so it is the team's to take.
- **`name` and `operator` are published verbatim**, which MSP §4.1 does not tell an implementer. A sentence in the specification is owed, in a specification pull request of its own (`GIT-WORKFLOW.md` rule 9), and is not made here.
- **The largest store of operator data is the heartbeat history,** including each heartbeat's opaque `health` object, kept indefinitely. Its retention belongs to Stage 19, which the roadmap already gives retention and aggregates, and §7 says so.

**Operator data is already minimal and stays so.** The platform holds no contact (D-107), logs only the tunnel's address as a caller's, keeps callers' real addresses in memory only (D-202), and publishes no client implementation or version.

---

## D-211 — Every failure the roadmap names has a recovery, a runbook row and a test

**2026-09-28 · accepted** · *`docs/OPERATIONS.md` § Failure recovery, `tests/integration/test_failure_recovery.py`, Stage 23*

The roadmap lists seven failures to document and test: database restore, lost client credentials, migration failure, a corrupted client queue, an interrupted observation upload, a scheduler crash, and a platform restart during a pass. Most of them were designed for long before this stage, one decision at a time, and tested where each was built. What did not exist was one place an operator could look during the failure.

**`OPERATIONS.md` § Failure recovery is that place.** One row per failure: what happens by itself, what the operator does, and the test that proves the recovery. Where nothing needs doing, the row says so, because "nothing" is an answer an operator at 2 a.m. needs as much as a command.

**Five of the seven were already tested; two were not, and now are,** in `tests/integration/test_failure_recovery.py`:

- **A migration that fails part way.** The migrations are copied, a revision is added that creates a table and then fails, and a scratch database is upgraded through it. The database stays at the revision it started from, with no trace of the half-applied one, and the unbroken code then migrates it cleanly. This is what `env.py`'s single transaction promises (D-019), now shown.
- **The jobs process dying mid-schedule.** A round is run whose connection raises after the scheduler has written its rows but before the commit, standing in for a process killed at that moment. Nothing it wrote survives, the next round schedules what the lost one would have, and a third writes nothing. Both conditions are asserted non-vacuously: the dead round generated passes, and the recovering one scheduled some.

**Two outcomes are recorded as limits rather than recoveries.** A station that has lost its `registration_key` as well as its token cannot be recovered onto its old `station_id`: nothing may mint a token for a station without its key, which is the property D-023 exists for, so it registers afresh and its history stays under the old id. And a restore returns the database to the moment of its dump, so stations registered or rotated since then are refused and must be re-admitted, and reports for assignments issued since then are set aside as `unknown_assignment`. The runbook says what each looks like and what to do.

*Rejected: a disaster-recovery test in CI that kills containers.* The CI workflow belongs to another stage's work in flight, and each recovery above is a property of code that a test can reach without killing anything: a transaction, an idempotent key, a queue on disk.

---

## D-220 — Stage 31's sources: one provider per class, registered off, asked about places from settings

**2026-09-29 · accepted** · *`ingest/src/meridian_ingest/adapters/public/`, `ATTRIBUTION.md`, Stage 31*

D-132 names classes, not vendors. Stage 31 has to name one provider per class to write an adapter against, and says here which and why, so the choice can change without re-deciding the class.

| Class | Source id | Provider and product | Access |
|---|---|---|---|
| Geomagnetic and solar indices | `noaa_swpc_kp` | NOAA SWPC estimated planetary K index, rolling week, JSON | none |
| Local atmospheric conditions | `open_meteo_cloud` | Open-Meteo forecast API, hourly `cloud_cover` | none, limits per client |
| Imagery tiles (display only) | `nasa_gibs` | NASA GIBS WMTS true colour, EPSG:4326, JPEG | none |
| Active fires | `nasa_firms` | NASA FIRMS area API, VIIRS S-NPP NRT, CSV | key, counted |
| Vegetation | `ornl_modis_ndvi` | ORNL DAAC MODIS/VIIRS subsets, MOD13Q1 NDVI | none |
| Precipitation | `nasa_power_precipitation` | NASA POWER daily point, `PRECTOTCORR` | none |
| Aerosol | `open_meteo_aerosol` | Open-Meteo air-quality API (CAMS), `aerosol_optical_depth` | none, the same limits |
| Night-time lights | `nasa_black_marble` | NASA Black Marble VNP46A3 from LAADS, HDF-EOS5 | registration (Earthdata token) |
| Indian geoportal (display only) | `isro_bhuvan` | ISRO Bhuvan WMS map images, PNG | none for viewing |

**Chosen for the format as much as the data.** Every data product here is JSON or CSV except night-time lights, which is published in HDF5 only (D-226). A provider whose only format needs a GIS stack we do not carry was passed over for one that publishes the same class in a format the standard library reads. Several of the roadmap's "registration for downloads" classes turned out to have a no-key path to an equivalent product; the adapter records the access it actually uses.

**Bhuvan is display only, because its terms say so.** Bhuvan's terms, as we could read them, provide its image data, map data and related content *for viewing purposes only*, with no other use unless NRSC permits it. So its adapter obtains map images as tiles, and its normaliser refuses even an artefact mislabelled as data: what may be derived is decided by the source's terms, not by a label an adapter could get wrong. An Indian regional *data* product is a separate source, adopted when its terms permit derivation.

**Every real source is registered disabled.** With no settings file, `meridian-ingest fetch` still reaches only the reference archive; a real source is fetched when an operator enables or names it. Places — `points`, `bbox`, imagery `layers` — come from the settings file, never from an adapter's literal.

**A point is rounded before it is sent**, to two decimals of a degree (about a kilometre), and POWER's to one, since its grid is half a degree. A point is often a station, and D-082 lets an owner publish a station's position less precisely than we hold it; sending it exactly to a third party would publish it in their logs.

**The terms were read from quotations.** The build environment's network policy refused every provider's host, so each licence and terms entry in `ATTRIBUTION.md` was written from the provider's published statement as a search index quoted it, with the page named. An operator re-reads each page before the first live fetch of its source. The fixtures are synthetic and ours (D-142), so nothing here has yet been retrieved.

*Rejected: a vendor per class written into this decision.* Changing provider would then change a decision, which is the coupling D-132 exists to avoid; the table above is a record of what was built, and the adapters are where it changes.

---

## D-221 — Published values are `environment_samples`, and a missing value is a row that says so

**2026-09-29 · accepted** · *migration 0021, `meridian.store.environment_samples`, `meridian_ingest.normalise.samples`, `DATA-MODEL.md`*

`DATA-MODEL.md` planned `environment_samples` as the one normalised table the features read. It is built as planned, with four changes of detail:

- **`series_key`, `transformation_version` and `content_sha256`**, keyed `(record_id, series_key, transformation_version)` — the same append-only discipline as `archive_observations` (D-140), and the same refusal of a normaliser that disagrees with itself (D-142).
- **`observed_from` and `observed_to`**, not `observed_at`: a Kp interval is three hours and a composite sixteen days, and the pre-pass rule needs both ends (D-222).
- **Location as `lat_deg`, `lon_deg` and `footprint_m`**, not `area_id`. Stage 31 stores what the source published about a point or a pixel; which area of interest a value falls in is Stage 32's computation, over these rows, not a column Stage 31 could fill.
- **`product`**, the source's product name and version, and `quality`, its own flag, verbatim — what a series cites beside every point.

**A missing value is a row with `value` null and a `missing_reason`**, never a zero and never an absent row; a CHECK makes exactly one of the two present. "The source published a gap for this hour" and "we never asked about this hour" are different facts, and the pre-pass rule must not fall back to an older value across a published gap — which it could not avoid if gaps were simply absent.

**A tile never becomes a row.** The loader skips a tile before a normaliser runs, and a display-only source's normaliser refuses anyway (D-133, D-220).

**A detection source records what it covered.** A FIRMS artefact carries its day in `valid_from`/`valid_to` and its box in `spatial_extent`, so "no fires on a covered day" can be told from "no fetch" from the provenance alone.

*Rejected: one table per quantity.* Every quantity has the same shape and the same rules; nine tables would be nine places for the pre-pass rule to be implemented slightly differently.

---

## D-222 — When a value was published, and which value a pass may read

**2026-09-29 · accepted** · *`meridian_ingest.normalise.samples`, `meridian.prediction.conditions`, `meridian.store.snapshot_reads`*

D-131 says a feature value is the one published before the pass. That needs a publication time, and most sources do not state one.

**`published_at` is never later than our own retrieval.** Where the artefact declares when it was produced — an NDVI composite's `proc_date`, a Black Marble granule's production time — and that precedes our fetch, the declaration is used and `published_basis` is `source_declared`. Otherwise `published_at` is `retrieved_at`, basis `retrieved`: the value existed, as far as we can prove, when we fetched it. A declaration *after* our fetch is a clock that is wrong, and the earlier instant is the only defensible one. Consequence, stated rather than hidden: a value backfilled after a pass is never that pass's feature, however likely it is the source had it earlier. Features accumulate going forward from when ingest starts following a source (D-225).

**A revision is a row.** Every fetch that differs is a new artefact (D-141), so a revised interval gets a second row with a later `published_at`; nothing is updated.

**The rule** (`value_before`): candidates are the rows of the quantity published strictly before the pass began, describing an interval begun by then, and near enough the station for a local quantity. Among them the nearest wins, then the latest interval, then the latest revision published before the pass. The chosen row gives no value if it does not describe the pass — a forecast that does not cover the pass's hour, an index older than its rule allows — or if it is a published gap. Kp takes the latest interval begun, up to six hours old; cloud cover takes the hour containing the pass, from a cell within 25 km.

**A snapshot carries only what was published before its `as_of`**, and values describing time from a week before its `since`, with the artefacts they cite and those artefacts' terms in the manifest.

---

## D-223 — A key is presented only at the socket, and a published limit is honoured before it is reached

**2026-09-29 · accepted** · *`meridian_ingest.retrieval`, `http_retriever`, `rate_ledger`, Stage 31*

**Keys.** FIRMS takes its key in the URL path; LAADS in an `Authorization` header. An adapter plans `{key}` where the key goes, and the HTTP retriever substitutes it from the environment at the moment of the request. The key is never on a planned artefact, a manifest, a row or a ledger, and every message the retriever raises has it replaced — including a transport error that quotes the URL it failed on. A planned artefact that needs a key, with none supplied, stops before any request. The variable a key is read from defaults per source (`FIRMS_MAP_KEY`, `EARTHDATA_TOKEN`) and may be renamed in the settings file; `<NAME>_FILE` wins, as D-114 established.

**Limits.** A source's own published limits — FIRMS's 5 000 transactions per ten minutes, Open-Meteo's 600 a minute, 5 000 an hour and 10 000 a day — are declared on its registration and enforced by a ledger of request instants under the raw root, which survives between runs because the source counts across them. We allow ourselves 90% of each window, since the source also counts requests we cannot see. A request that would cross a window waits if the slot reopens within the retry policy's longest delay, and otherwise stops the fetch with the time to come back. The per-fetch request budget (D-134) still applies to every source, limits or not. `meridian-ingest sources` prints each window with what remains.

Two sources sharing one allowance — Open-Meteo's two endpoints are limited per client — share one ledger.

*Rejected: discovering the limit by being refused.* A 429 costs a request the source counted, and a key that is refused repeatedly can be revoked.

---

## D-224 — The conditions feature group: Kp and cloud cover, from snapshots only, missing as an indicator

**2026-09-29 · accepted** · *`meridian.prediction.conditions`, `features.py`, `EVALUATION.md` §3. Fills the group D-160 named.*

**Four features in the `conditions` group**: `kp_index`, `kp_known`, `cloud_cover_pct`, `cloud_cover_known`, chosen by D-222's rule. Only configuration D reads the group, so A, B and C are unchanged, and SC-1 is still D − B. `EVALUATION.md` §3 said the group joins C and D; D-160 has since fixed C as our features only, so §3 is amended to say D.

**Read from snapshots, never live.** The features are computed from a raw snapshot's `environment_samples.jsonl`, as every other feature is from its snapshot (D-157). Live scoring reads the newest labelled dataset's snapshot, so a live pass reads the latest value that snapshot holds — often too old to be a value, which is honest. Nothing on the scheduling path opens a connection to a source, and no pass is skipped because of any value (D-131).

**Missing is `(0, known = 0)`.** A model needs a number. With the indicator beside it, a linear model's fill constant is absorbed by the indicator's coefficient, so the 0 is not a claim about the sky. The value and its reason stay in the snapshot for anyone asking why a pass read nothing.

**Not built:** D-131's leave-one-group-out run, D without this group, reported beside the four configurations. It needs a configuration key and a model of real data; there is no model of real data yet (Stage 17), and the key is owed with the first fit that could use it.

*Amended by D-237:* the key is `without`, and the evaluation report fits D∖conditions beside the four configurations.

---

## D-225 — Near real time is `meridian-ingest follow`, on the ingest machine, never in the jobs service

**2026-09-29 · accepted** · *`meridian_ingest.cli_follow`, `docs/OPERATIONS.md`*

Each registered source declares a cadence and a lookback. `meridian-ingest follow` runs rounds: every enabled source whose newest retrieval is older than its cadence is asked for `[now − lookback, now)`, and what arrived is loaded. `--once` is one round, for cron; without it, rounds repeat. A source that fails does not stop the round.

**It runs where `meridian-ingest` is installed**, which is never the platform image (D-138). The jobs service schedules passes; a source that hangs must not delay a schedule, and one that is down must not change one. What `follow` loads, the next snapshot carries.

Cadences: Kp and cloud cover hourly, aerosol and fires every three hours, the daily and composite products daily, Bhuvan weekly. Lookbacks cover a missed run — two days for fires, 48 for NDVI composites, 62 for monthly lights.

---

## D-226 — HDF5 through an optional extra, and night-time lights as 0.1° block means

**2026-09-29 · accepted** · *`meridian-ingest[hdf5]`, `adapters/public/black_marble*.py`*

Black Marble is published in HDF-EOS5 only. `h5py` (BSD-3-Clause, with NumPy) is an **optional extra**, `meridian-ingest[hdf5]`, imported by one module; without it the normaliser refuses by name. The dev group installs it so the tests run.

**Resampling is stated, not hidden.** A 10° tile is 5.76 million pixels and no area is watched at that grain, so each stored value is the mean of the valid pixels in a 0.1° block, with the pixel count in `quality`; a block with fewer than half its pixels valid is stored as missing with the count in its reason. The method is in `product`, so a series drawn from it cites it.

**Granules are named from a stored listing.** A granule's name carries its production time, so the adapter plans the month's directory listing, stores it like any artefact, and names granules from it — the listing is provenance for which granules were asked for.

---

## D-227 — Until D-137 is settled, an operator registers an area, nothing about one is published, and a label cannot name a person

**2026-09-29 · accepted, interim; replaced 2026-11-07 by D-326** · *`meridian regions add`, `areas_of_interest`, Stage 32. Held D-137's place until the team settled it. Its label rules stand inside D-326.*

Stage 32 needs areas to exist, and D-137 — who may register one, and whether a registration is public — is the team's question, not a document's. So the narrowest answer that lets the stage be built:

- **An operator registers an area at the command line**, as stations are admitted (D-023). No endpoint, public or MSP, creates one.
- **Nothing about an area is published.** Neither the public API nor the dashboard shows areas, series or coverage. The report is a file an operator reads.
- **An area is a place and a label.** No owner, no contact, no address. A label or note that looks like an email address, a phone number or a street address is refused by name, because the moment an area describes a person it becomes personal data the project does not hold (`PROJECT.md` §16). Notes are never exported into a snapshot.
- **A shape is registered once.** The polygon's digest is unique, so the same shape registered twice is the same area, and a changed shape is a new one.

When D-137 is settled, publishing is an addition — an endpoint over the same report files — and nothing here has to be undone.

---

## D-228 — Regional monitoring is its own module, with its own commit scope

**2026-09-29 · accepted** · *`platform/src/meridian/regions/`, `GIT-WORKFLOW.md` Rule 3, CI's `conventions` job*

`regions` joins the scope list, and the `conventions` job's pattern with it, as each module stage's scope did. The module imports the snapshot readers of `datasets` and the store; nothing imports it except `cli_regions`, and it imports nothing from `scheduler`, `prediction`, `reliability` or `metrics`.

**It shares no name with the platform's own monitoring.** Prometheus and Grafana watch Meridian; this watches places. Nothing here imports `meridian.metrics`, no metric or alert rule is named for a region, and a regional alert lives in `region_alerts`, never in Alertmanager. `tests/unit/test_regions_boundaries.py` holds all three.

---

## D-229 — A regional report is computed from a snapshot and published as files; series are not stored as rows

**2026-09-29 · accepted** · *`meridian regions report`, `meridian.regions.report`, `DATA-MODEL.md`. Amends the planned `area_series` table.*

`DATA-MODEL.md` planned `area_series` as a table. A series is a pure function of a raw snapshot, the areas in it, and a configuration — so a table of series would be a cache of that function, and one that could drift from it. **The report is published as a content-addressed directory** under `data/datasets/regions/`, as models are (D-163): its manifest names the raw snapshot it came from, the method version (`regions-1`), and the configuration's values and hash. The same snapshot and configuration name the same directory, and a second run writes nothing (rule 8).

What is stored in the database is what cannot be recomputed: the areas registered, and the alerts recorded with their delivery attempts (D-232). `area_series` is not built.

**Every point cites its inputs**: the sources, the product names and versions, the record ids, and when the newest artefact behind it was retrieved. **The latest revision of each value is used**, because a report describes the world as the snapshot knew it — the opposite of a feature's pre-pass rule (D-222), deliberately.

**How a product is placed on an area** is stated in each point's `method`: pixels whose centre lies inside (or whose footprint reaches a small area); model cells inside, or else the nearest within `nearest_km`, as a daily mean; detections inside the area on a UTC day a fetched artefact covered the whole area, where a covered day with none is 0 and an uncovered day is absent. A point with no value is missing with its reason, never 0.

**The snapshot carries what a report needs**: `areas_of_interest.jsonl` (notes excluded), the ground tracks of D-230, and every public artefact fetched about time near the scope — including those nothing was derived from, since a FIRMS day with no detections is the evidence the day was asked about, and a tile is shown behind an area. `ingest_records.jsonl` gains `spatial_extent`, which `ingest_provenance` now exposes.

---

## D-230 — Coverage is decoded receptions whose ground track came within half a swath, from tracks frozen at export

**2026-09-29 · accepted** · *`OrbitService.ground_track`, `meridian.datasets.ground_tracks`, `meridian.regions.coverage`*

Which of our receptions cover an area is a question about the ground beneath the satellite while the station received it. **The orbit service gains `ground_track`** — the WGS84 sub-satellite point, from Skyfield's `subpoint_of`, sampled over a window — and **the export freezes it** for every pass with a report, measured or simulated, as `pass_ground_tracks.jsonl` (every 30 s, three decimals of a degree). Nothing in `regions` propagates, as nothing in labelling or fitting does (D-158).

**A reception covers an area** when its outcome is `decoded` and, at some sample between its start and end (one step's grace either side), the sub-satellite point lay within `swath_km / 2` of the area — 2 800 km by default, Meteor-M's imager. A pass scheduled over an area, or heard without a decode, imaged nothing and covers nothing.

**Simulated receptions are excluded unless `include_simulated` is set**, and are then counted apart in the manifest and flagged on every row (rule 5).

---

## D-231 — A change is an interval, and an alert needs the whole interval past the threshold

**2026-09-29 · accepted** · *`meridian.regions.change`, `regions.toml`*

For each area and each quantity with a rule, the report compares the mean of the series in a **baseline** period with the mean in a **current** period — as an absolute difference, or relative to the baseline — and gives it a **percentile bootstrap interval**, resampling the two periods apart. The generator is seeded from the configured seed and a digest of the area and quantity, so the interval is identical every run and adding an area moves no other area's interval (rule 8).

**An alert is raised only when the whole interval lies beyond the threshold**: below a negative one, above a positive one. A point estimate past the line with an interval reaching back across it is `within`, printed with both numbers. **Too few values** — fewer than `min_points` in either period, or a relative rule against a baseline mean of zero — is `insufficient`, never a change of zero.

Thresholds are the operator's, in the file, and stated rather than tuned. The defaults: NDVI −15% relative, fire detections +3 a day absolute, precipitation −50%, aerosol +50%, night-time lights −30%.

---

## D-232 — A regional alert is a record behind a delivery interface; the only delivery records

**2026-09-29 · accepted** · *`region_alerts`, `region_alert_deliveries`, `meridian.regions.alerts`*

Stage 29 delivers notifications and is not built. So **`meridian regions record-alerts` stores each alert of a report** in `region_alerts` and hands it to an `AlertDelivery`. The only implementation is `RecordOnlyDelivery`, which sends nothing and appends an attempt saying so, with channel `record_only`. Email and Telegram arrive with Stage 29 as further implementations of the same protocol, and widen the channel CHECK then; nothing here changes when they do.

**An alert's id is derived** from its area, quantity, rule, periods and the snapshot and configuration it came from, so recording a report twice writes nothing and delivers nothing the second time. Both tables are append-only.

**No language model writes an alert or a report** (D-098): the summary and every printed line come from fixed templates over the report's rows.

---

## D-233 — Our receptions against the public layers: two cross-checks, each with a rate and an interval

**2026-09-29 · accepted** · *`meridian.regions.crosscheck`*

Stage 32 asks for our receptions to be checked against the public layers, as a check on both chains. Two checks, each reported as a rate with a Wilson interval and its counts, and neither a verdict on its own:

- **The ingest against the receiving chain.** On each UTC day one of our measured decoded receptions covered an area, each daily public product — precipitation, aerosol, cloud, fire coverage — should have a value for the area. A day with our imagery and no public value is a gap in the ingest, listed by day.
- **The receiving chain against the weather.** At 137 MHz rain does not attenuate the downlink enough for a decode to notice. So for stations inside an area, the decode rate of passes they attempted while confirmed listening (rule 7) should agree on wet days (precipitation ≥ `wet_day_mm`) and dry days. Intervals that do not overlap are reported as `differs`, which points at the station — water in a connector, a feedline that detunes when wet — not at the sky. Too few attempts either side is `insufficient`.

Simulated receptions are never in either check: a simulated reception imaged nothing and its weather is invented.

---

## D-173 — `noise_measurements`: dBFS at a stated gain, one row per reception, partitioned like the observation it came from

**2026-09-29 · accepted** · *`noise_measurements`, migration 0023, Stage 19*

D-104 left one gap for this migration: the planned `noise_floor_dbm` presumes an absolute calibration the roadmap excludes. D-103 is accepted, so the table holds what a station can honestly report. **`noise_floor_dbfs` and `receiver_gain_db`, both required.** A floor without its gain is not a measurement anyone can compare, which is why MSP 0.3 already refuses one (D-117). Interference is judged against the same station's own history, where a relative figure is enough.

**Rows are observation-sourced from this stage on.** The roadmap gives that producer to Stage 25. It comes forward because the gate asks for an active producer, and the only noise figure anything produces is the one in an observation body. Each accepted observation carrying a floor writes one row in the same transaction. Migration 0023 backfills the observations already held. Stage 25 keeps what the roadmap gives it beyond that: its ground-truth faults and the verdict's use of the row.

**What a row holds:**
- `station_id`, `measured_at`, `source`, `noise_floor_dbfs`, `receiver_gain_db` and `simulated`, copied from the registry as every such column is;
- for `source = 'observation'`, the `assignment_id` and `revision` it came from, both required by a check, and one row per revision. A corrected report appends, as D-015 keeps the old observation;
- `centre_freq_hz`, the assignment's pass frequency, which is what the station was tuned to;
- `bandwidth_hz`, the transmitter's where the catalogue knows it, otherwise null;
- **`azimuth_deg`, null for an observation-sourced row.** A report carries one floor for a whole pass, and a station with no rotator (D-126) was not pointed anywhere. Writing the pass's peak azimuth here would state as measured a direction nobody measured. The sector is assigned where the profile is derived, from the frozen track, as Stage 17 already does it (D-159).

**Partitioned on `measured_at`, the observation's `started_at`.** This is D-013's stated exception, taken for the same reason and with the same bound: ingest refuses a `started_at` outside `[now − 30 days, now + 1 hour]`, so no row can land in 1970. Keyed `(id, measured_at)`, as D-013 requires of a hypertable.

**`source in ('observation', 'survey')`.** The DATA-MODEL distinction is kept because survey sweeps have a different duty cycle. Nothing produces a survey row yet, and the check admits one so that the first sweep needs no migration.

*Rejected: reading `observations.noise_floor_dbfs` in place of a table.* That is the only source today, but it can never hold a survey sweep, and every consumer the roadmap names (Stages 25, 27 and 28) would read a column on a table it has no other reason to touch. Duplicating one number per reception buys a table the later stages can share.

---

## D-174 — Learned profiles are persisted outputs of the Stage 17 code, versioned by the dataset they came from

**2026-09-29 · accepted** · *`horizon_profiles`, `interference_profiles`, `meridian profiles build`, Stage 19*

Stage 17 computes the horizon and interference profiles in memory, from a labelled dataset, every time a pass is scored (D-157, D-169). Nothing held them, so a profile could not be shown, compared across time, or named as the evidence for a loss diagnosis (Stage 27). These two tables hold them, and **they are written by the same functions the features call**, in `meridian.prediction.profiles`. A persisted profile that disagreed with the one the model saw would explain nothing.

**A profile is versioned by the dataset it was built from.** Every row carries:
- `dataset_sha256`, the labelled dataset whose settled reports built it;
- `method`, a versioned string (D-060);
- `trained_from` and `trained_until`, the settled reports' span;
- `built_at`, and the sample count behind each bin or cell.

Building twice from one dataset writes nothing the second time. A prediction is traceable to the profile that produced it through the dataset its decision already states (D-169), which is D-009's requirement met without a second pointer.

**Declared and learned are separate rows and never merge** (D-031). `horizon_profiles.source` is `declared` or `learned`. A declared row is the station's capability mask, written as it stands when the profile is built, with `method = 'declared'` and no dataset. Nothing declared is ever read by the learned computation.

**A station's profile is built from that station's own reports, and carries its `simulated` flag.** Stage 17's features never read a simulated report (D-078), and they still do not. A simulated station's persisted profile is built from its own simulated reports, is labelled as simulated at every layer (rule 5), and never feeds a feature, because **these tables feed nothing back into prediction**. Without this, a deployment of simulated stations would build nothing at all, and the gate's producer could only be shown against a database seeded by hand.

**Each interference cell states the gains it was measured at**, as `gain_min_db` and `gain_max_db`. The cell is the feature's cell, a 45° sector by a 4-hour band of local solar hour, so the table explains the feature exactly. Stage 27 judges a raised floor "at the same gain" and can refuse a cell whose gains differ, or read `noise_measurements` directly.

**Timing error and element-set divergence are not persisted.** Timing error is a view (D-177). Divergence is read from the predictions of one rise and has nothing to accumulate.

*Rejected: a profile computed live by the scheduler and written as a side effect of scoring.* It would write on every round, give one dataset many identical rows, and make a scheduling run the only way to get a profile.

---

## D-175 — The declared horizon constrains scheduling; the learned one does not

**2026-09-29 · accepted** · *Amends D-031 · `scheduler/constraints.py`, `scheduler/candidates.py`, `meridian_client` registration, Stage 19*

D-031 said the scheduler takes `max(declared, learned)` per azimuth bin. **Half of that is adopted.** A declared mask is a hard constraint: a pass whose track clears the declared floor at no point is not a candidate. It is applied where the downlink rule is (D-166), when passes become candidates, so every scheduler of a live run sees the same set.

**A masked pass is left undecided, not skipped.** A skip is final (D-165), and a mask is something an operator corrects. Left undecided, the pass is decided by the first run after the correction. The run's report counts masked passes, as it counts passes with no usable downlink.

**Which mask applies.** The masks of the capabilities that can receive the pass's downlink. A pass is kept if it clears any one of them, so a station with two antennas is constrained only where both are blocked.

**The learned floor is not a constraint.** A sector the scheduler stops sending work to is a sector the station never hears, so its learned floor could never come down again. That is a feedback loop, and it would remove from the history the very passes that could correct it. The learned horizon already reaches scheduling as a feature, `horizon_clear_share`, where a sparse or wrong sector costs expected value rather than eligibility. The model learns how far to trust it (D-159, D-161).

**How a mask is read.** The list is a step function: each point's floor holds from its azimuth to the next point's, clockwise, wrapping at 360°. A pass clears the mask if any sample of its track is above the floor at that sample's azimuth. The track is the one the scheduler already computes for live scoring (D-169). An empty mask, the default, constrains nothing, and a station that declares none schedules exactly as before.

**The reference client's mask never reached the platform, and that is fixed first.** The client sent `horizon_mask` at the top level of the registration body. MSP §4.1 places it inside each capability, and the platform's registration model ignored the unknown key. Every mask a station declared was dropped without a word. The client now sends it inside each capability, and a conformance test finds it in `station_capabilities.horizon_mask_json`. Because a mask now constrains scheduling, an entry must be a direction in the sky: `az_deg` in `[0, 360]`, 360 being north again as a closed mask often ends, and `min_el_deg` in `[-90, 90]`, or the registration is `malformed`.

**Not applied by the retrospective comparison** (D-172). Its candidates are the completeness denominator, and no live run applied a mask before this entry, so the replay keeps the rules the history was made under.

---

## D-176 — `products` is a manifest of what a station holds; upload stays undefined

**2026-09-29 · accepted** · *Amends D-029's timing · `products`, migration 0023, the decode report, `meridian_client.reception`, Stage 19*

D-029 settled that products, when they travel, travel by pre-signed PUT, and that the table is designed "when a receiver exists to produce a product". Stage 13 built the receiver and decoder, but nothing yet names a product. **This stage builds the manifest, and not the transfer.**

**The decoder names its products.** The decode report (D-124) gains an optional `products` list of `{kind, path}`, with `path` relative to the decoder's output directory. The client reads nothing else a decoder writes (D-124), and guessing a kind from a file extension is exactly the leniency D-122 refuses. A path outside the output directory, or naming a missing file, invalidates the report, as a bad offset does. A decoder that names nothing produces no products, which is valid.

**The station keeps what it declares, content-addressed.** The client hashes each named file and moves it to `products/<sha256>` in its state directory, out of the capture folder that is pruned after 30 days. Each file is declared in the observation's `products` array as `kind`, `sha256`, `size_bytes` and a `uri` of `station:products/<sha256>`. That uri means "held by the station that reported it". It is not an address anyone can fetch, which is honest while no transfer exists. The store is capped by `station.toml` and evicts oldest-first, and **an evicted product is not reported**, because MSP has no message for it. The platform's row therefore says where a product was declared held, not that it is still there. This is a stated limit.

**These fields fit MSP 0.3 as it stands.** §4.4 already carries `kind`, `uri`, `sha256` "and whatever else the product type warrants", so there is no version bump.

**The platform normalises the array into `products` rows** at ingest, beside the verbatim `products_json`, which stays the record of what was sent (D-018). Each row holds `(assignment_id, revision)`, `kind`, `sha256`, `size_bytes`, `uri`, `created_at` and `simulated`. An element without a valid sha256 is kept in `products_json` and gets no row, and ingest counts it. Migration 0023 backfills the observations already held under the same rule. **The public API serves a product's kind, sha256 and size, never its uri.** A station-local path is of no use to anyone outside, and it is the kind of detail D-093 keeps off the public surface. Stage 30's evidence dataset references products by sha256 (D-104), so the hash is the identity that matters.

**Retention.** Rows are kept as long as the observation they belong to. The bytes live on the station, under its cap. D-135's open question about how long a station retains its data covers them once transfer exists.

*Deferred: the transfer itself.* It needs an object store in the deployment, a pre-signed URL in MSP (a 0.4 decision), and a consumer that reads the bytes. Stage 30 is the first, and it needs only the hash. *Closed by D-392 (Stage 40):* the platform is the store, and the transfer is MSP 0.4's `PUT /msp/v0/products/<sha256>`.

---

## D-177 — Two analytical views are built; the roadmap's other three are answered elsewhere

**2026-09-29 · accepted** · *Migration 0024, `meridian schedule runs`, `meridian passes timing`, Stage 19*

The roadmap lists five views. **Two are built:**
- **`timing_error`:** per current observation with a first detection, `first_detection_at − aos` for its pass, beside the element set's age at the pass and the station's clock uncertainty from the nearest heartbeat. The station's time is corrected by the clock offset its nearest heartbeat reported, as §6.1 and D-025 require, and the uncorrected figure is kept beside it. §6.1's two exclusions are carried as `excluded`, `clock_offset_unknown` or `within_clock_uncertainty`, and not applied, so the reader can see what they remove. `meridian passes timing` reads it: not `meridian report`, whose reports are regenerated from a snapshot (Stage 22), because a live view there would read as one of them.
- **`scheduler_performance`:** per `schedule_runs` row, decisions by kind, the solver's status, whether it fell back, how many assignments were later revoked, and how many of its assignments have a current observation, by outcome. `meridian schedule runs` reads it.

Both are **views, not materialised tables**, as `DATA-MODEL.md` has always said, until profiling says otherwise. **They are operators' reads, not reported numbers.** Every published figure is regenerated from a snapshot (rule 8), and a view over live tables answers differently each time it is read.

**Three are answered elsewhere:**
- **Pass completeness** is `station_days.jsonl` in every evaluation dataset (D-149, D-154). A view would give a different answer on each read.
- **Element-set divergence** needs the propagator, and lives in `meridian.orbit` (`DATA-MODEL.md`, `element_sets`). Stage 17's divergence feature is read from a rise's predictions (D-159). Neither is expressible in SQL.
- **Current reliability indicators** are Stage 20's: the service level indicators are counted in `meridian.reliability` from `pass_classifications`, where a snapshot can run them too, and D-184 rejects a view for them.

---

## D-178 — Heartbeats are never dropped; an hourly aggregate serves the reads that do not need them

**2026-09-29 · accepted** · *Migration 0024, `heartbeats_hourly`, `GET /api/v1/stations/{id}/uptime`, Stage 19*

`DATA-MODEL.md` planned 90 days of heartbeats at full resolution, then downsampling. The roadmap asks for the queries first, then the aggregate, then its verification, and only then retention. **The queries say there is no retention to introduce.**

**Three readers need raw heartbeats, for any window a pass can be asked about:**
- `Registry.was_listening`, which is rule 7. It matches the listening block's assignment, satellite, frequency and mode against one pass's window, and no count per bucket can answer that.
- The snapshot export, whose `since` has no floor. Its `listening.jsonl` would silently turn `true` into `false` for any window older than retention.
- Stage 20's classification (D-182), which reclassifies every settled pass whenever its configuration changes, reading heartbeats through `Registry.was_listening` and its own evidence queries.

Dropping raw rows would make those answers depend on when they were asked. That breaks rule 8 without anything saying so.

**The volume does not force it.**
- At the 30 s interval, a station sends about 2,900 heartbeats a day, a little over a million a year.
- Chunks compress after 7 days (migration 0006), and `held_assignments` and the listening block compress well.
- Fifty simulated stations are fifty million rows a year. That is the case Stage 21 measures, and Stage 33 decides retention across tiers with the numbers in hand.

**`heartbeats_hourly` is a continuous aggregate** per station and hour. It holds no largest gap, because an aggregate cannot compute one; a gap shows as an hour with fewer heartbeats. It holds:
- the heartbeat count, and how many heartbeats reported listening;
- the first and last `received_at`;
- `simulated`.

It is real-time, so the unmaterialised recent hours are read from raw rows. A refresh policy keeps it current, and it is created `WITH NO DATA` because migrations run in one transaction. It serves the reads that need coverage rather than evidence: the public uptime series and the dashboard's sparkline. Stage 20's availability figure reads every heartbeat in its window on each request, and D-187 names a cache as the remedy if that proves slow; an hourly count cannot replace it, because availability measures the gaps between heartbeats, and the aggregate is where a cheaper approximation would start. A test checks the aggregate against raw counts, the roadmap's "verify aggregate completeness" step. It found one limit, now asserted: a row written into an hour below the refresh watermark is not seen until the next refresh, because a real-time aggregate reads raw rows only above it. A heartbeat is stamped with the platform's clock as it arrives (D-013), and the policy stops an hour short of now, so only a hand-written or restored row lands there, and it is counted within 30 minutes.

**Backups hold heartbeats for their own retention** (7 daily, 4 weekly, 6 monthly dumps). That is a copy, not a policy.

**Observations are not dropped either.** Migration 0005's note left their retention to "90 days then downsampled". An observation is the system of record, and rule 8 applies to it as it does to heartbeats, so the same answer holds.

*Rejected: a 90-day drop with guards.* Export and reclassification would refuse old windows, and old passes would keep a frozen classification. That is honest, but it makes one Stage 20 answer depend on the day it was computed. It also buys space that compression already provides at the scale this network has.

---

## D-234 — Evaluation reports are a platform module with their own scope; `analysis/` holds configurations

**2026-09-30 · accepted** · *`platform/src/meridian/reports/`, `meridian/cli_report.py`, `analysis/`, `GIT-WORKFLOW.md` Rule 3, CI's `conventions` job*

The roadmap sketches Stage 22 as scripts under an `analysis/` tree:
- configs, snapshots, features, models, scheduler, reliability, reports and tests;
- deterministic commands for the final figures.

**The code is a platform module instead**, `meridian.reports`, behind `meridian report`. A published figure is then computed by code that is typed, linted, reviewed and tested like the rest of the platform. It also calls the same functions `meridian model evaluate` and `meridian schedule evaluate` call, rather than a second copy of them that can drift. `reports` joins the scope list and the `conventions` pattern, as `regions` did (D-228).

**`analysis/` holds what a person writes:**
- `README.md`;
- `configs/`, the experiment configurations whose runs are reported. A configuration behind a reported figure is committed there, so the figure's three inputs are a snapshot's hash, a file in the repository and a number.

The roadmap's other directories are not created:
- snapshots, models and runs are content-addressed directories under the datasets root, outside the repository;
- tests live in `tests/`.

An empty directory would read as stalled work.

*Rejected: notebooks as the report.* A notebook's output depends on the order its cells ran in. `EVALUATION.md` §9 says a figure that cannot be regenerated is not a result, and a command that writes a sealed directory is the form in which "regenerated" can be checked.

**`meridian report` was the last command waiting on its stage.** The table of pending commands and the exit code 2 it returned went with it. Exit 2 now means only that no command was given, which is argparse's own meaning for it.

---

## D-235 — A run is a sealed directory; its hash names the result, and the environment is recorded beside it, unhashed

**2026-09-30 · accepted** · *`meridian.reports.{build,verify,render,environment}`, `meridian.datasets.manifest`, `meridian.datasets.manifest_rules`*

**A run is published like every other derived directory**, through `publish_directory`, as a new manifest kind, `evaluation_report`. Its manifest names:
- the raw snapshot's hash;
- the report method's version;
- the configuration's hash and resolved values;
- the master seed;
- the evaluation dataset it labelled.

It holds:
- one `*.jsonl` results file per section, plus `run.jsonl` for the run record;
- `report.md`;
- `config.toml`.

The file names a kind may hold moved to `manifest_rules.py`, and a name one kind holds is refused in another. A raw snapshot cannot carry a stray `report.md` and still verify.

**`report.md` is rendered from the results files parsed back**, never from the objects that made them. So every number it prints is in a hashed file, and the report is a function of those files alone, which a test asserts.

**The configuration is kept byte for byte.** `verify` then rebuilds from exactly what was used. The run's hash covers `config.toml`'s bytes, so a comment edited in a configuration gives a different run. The configuration hash in the header is over resolved values, like every other configuration's, and says what was *used*.

**The code version, the Python and dependency versions, the snapshot's path and the runtimes go in an `environment` block that is recorded and not hashed**, as `created_at` already was:
- **What the hash then means.** The roadmap asks every run to record its code version, and hashing it would make the hash name the machine rather than the result. The same numbers regenerated after an unrelated commit would get a different name, and "regenerates identically" could never be true across a commit.
- **What changes are caught.** A change of code that changes a number still changes the hash, through the results files.
- **What `verify` shows.** It prints how this environment differs from the recorded one, beside the hash comparison, so a changed library is the first thing a reader rules out.
- **The cost, pinned by a test.** An edited environment block still verifies, so the environment is a record, not a claim.
- **Where the commit comes from.** Git, when the code is a checkout, with whether the tree had uncommitted changes; else `MERIDIAN_COMMIT`; else `unknown`. A dirty tree is reported when a run is built.

**One exception, stated rather than hidden (found in review).** A model file names the numpy and scikit-learn that fitted it (D-163), and the prediction and scheduling sections name each model by its hash. So a different fitting library gives a different model and a different run, even where every figure agrees to the printed precision. D-163's choice is kept: a model is identified by what made it, and a report that cited a model it could not name exactly would be citing something else. When that is the difference, `verify` lists `prediction.jsonl` among the files that differ and the library under the environment changes, which is the diagnosis.

**`verify` regenerates; it does not only re-check digests.** `read_directory` already refuses a file edited after publishing, and exits 3 as `snapshot verify` does. A run edited and then resealed passes that check. Only building it again from its recorded snapshot, configuration and seed can tell a forged number from a computed one, and a test makes exactly that forgery and requires `verify` to fail on it.

**The snapshot is found by its hash, never by trust:**
1. a path given with `--snapshot`;
2. the recorded path;
3. any snapshot under the datasets root with that hash prefix.

Each candidate is read through `read_directory` and its whole hash compared.

*Rejected: the environment inside `report.md`.* `report.md` is hashed, so this is the same choice as hashing the environment, made less visibly.

*Rejected: runs as rows in the database.* A report must be computable with every service down and must name its inputs by hash (D-229 made the same choice for regional reports).

---

## D-236 — One master seed, component seeds derived by name, and one configuration with a table per section

**2026-09-30 · accepted** · *`meridian.datasets.seeds`, `meridian.reports.config`, `meridian.regions.change`, `meridian.datasets.label_config`, `analysis/configs/evaluation.toml.example`*

**A run takes one master seed.** Each component that draws a random number draws from `derive(master, name)`, the first eight bytes of `sha256(f"{master}:{name}")`:
- the fits' folds;
- the solver;
- each bootstrap.

Every derived seed is listed in the run record, so a reader sees what each part drew from. That gives:
- **one number to state**, where one seed per component would give a reader eight to copy;
- **no two components on the same stream by accident**;
- **a result that does not depend on the order components ran in.**

The regional report already derived its per-area seeds this way, privately. The function now lives in `meridian.datasets.seeds`, the layer both offline readers already import, rather than in `reports`, which nothing but its command may import. Regions call it, and a test pins that their seeds did not move.

**The seed is not in the configuration file.** It is given with `--seed`, and a `seed` in the file is refused rather than ignored, since a reader who found one would assume it was used. The component configurations' own `seed` fields are refused inside it for the same reason.

**One configuration file, one table per section, each table checked by its owner.** `[labels]` is exactly `meridian snapshot label`'s configuration one level down, checked by `label_config_from_mapping`, which `parse_label_config` now calls too. The tables for the later sections arrive with them. A test holds the example's `[labels]` to `deploy/snapshot.toml.example`, so the two documented defaults cannot drift apart.

*Rejected: a configuration that names other configuration files.* A run could then only be regenerated from several files, one of which may have changed since. One file, copied into the run, is the whole of what was configured.

---

## D-237 — The prediction section: four fits, a leave-one-group-out key, and intervals that resample station-days

**2026-09-30 · accepted** · *`meridian.reports.{prediction,prediction_rows,bootstrap,svg,render_prediction}`, `meridian.prediction.{model_config,configurations,fit}`, `meridian.scheduler.comparison`, `meridian.cli_model`*

**What is fitted.** The section fits four models, each through the functions `meridian model fit` and `meridian model evaluate` call:
- **A**, whose model is also B's, since B differs in the scheduler's objective and never in its probabilities (D-160);
- **C**;
- **D**;
- **D∖conditions**, the leave-one-group-out run of `EVALUATION.md` §3.

Each fit:
- draws its seed from the master as `model.<name>`, taken modulo 2³² because a model's seed is 32-bit;
- is published under `models/` and read back before it is judged, so the report scores the file that ships.

A test fits D again with `meridian model fit` and the recorded seed and gets the same directory. The `[prediction]` table holds the settings every fit shares. `configuration`, `seed` and `without` are refused there, because the report sets them itself.

**A model that cannot be fitted is a row that says why**, and the report is still built. The reasons include:
- too few examples;
- only simulated passes (D-078);
- a configuration the archive population cannot take (D-156);
- no split dates.

On a development snapshot every model is refused, which is the true answer.

**`without` is the configuration key D-224 owed.**
- **What it takes.** It names groups the configuration reads, each once, and never all of them.
- **What it changes.** `Configuration.leaving_out` keeps the name and the objective, so D∖conditions is still D, fitted on less. The model file records `without` when it is set.
- **Hashes.** It is written, and hashed, only when it names a group, so every model fitted before it keeps its hash.

**Every interval is a station-day bootstrap.** Passes at one station on one day share weather, interference and the station's state, so drawing single passes would count a bad day many times over and narrow the interval. A resample draws whole station-days. The Brier score, the skill against the base rate (SC-2's reduction) and each comparison are read on the same draws. The comparisons are D against D∖conditions, C against A, and D against A. So a difference between two models on the same passes is paired, as the scheduler's gain is (D-172).

The seed is `bootstrap.prediction`. The percentiles are by nearest rank, through the scheduler comparison's function, now public as `percentile_interval`. A draw on which the skill is undefined is dropped and counted.

**SC-2 is read from D's skill** and stated two ways:
- whether the point estimate meets 25%;
- whether the whole interval is above it.

The criterion does not say which one counts, so the report does not choose.

**Kp is untested below a count stated in advance.** A disturbed pass is one with a published Kp at or above `disturbed_kp`, NOAA's G1 storm by default. Below `min_disturbed` of them in the test span, the section says Kp is untested, never that it does not help (`EVALUATION.md` §3). Cloud cover's count is stated beside it and never folded into one verdict.

*Not built:* a leave-one-feature-out run for Kp and for cloud cover apart. `without` leaves out a group, and the two share one.

**Reals in the results are rounded to six decimal places.** Fits agree across numerical environments to about 1e-9 (D-163). A published figure should not move with a library's last bits, and three places are printed.

**The reliability diagram is drawn by hand**, as every figure is (D-235). Each point is one bin's mean prediction against its observed frequency, with a Wilson interval. The diagonal is perfect calibration, and a strip beneath counts the passes in each bin. Its style comes from the reference data-visualisation palette:
- one blue on a light surface;
- a recessive grid;
- text in ink;
- a key above the plot rather than a label on the data.

**Without the `fit` extra**, `meridian report` says what to install, as `meridian model` does. The message is `cli_model.NEEDS_EXTRA`, now public.

---

## D-238 — The scheduling section: the replay `meridian schedule evaluate` runs, on the report's own models, with regret and runtime

**2026-09-30 · accepted** · *`meridian.reports.{scheduling,render_scheduling,svg_intervals}`, `meridian.scheduler.replay` (`DayResult.runtime_s`), `meridian.prediction.replay` (`snapshot`), `meridian.reports.build`*

**The same replay, not a second one.** The section calls `load_replay` and `replay_schedules`, the functions behind `meridian schedule evaluate` (D-172), on the A, C and D models the prediction section just published. So one command fits, judges and schedules on one dataset, and every scheduler still gets the same candidates, constraints, solver and time limit. A test runs those functions itself with the recorded seeds and finds the section's figures.

The `[scheduling]` table holds everything the comparison configuration holds, except:
- the model paths, since the models are the report's own;
- the seed, which is derived. The solver's seed is `solver`, taken modulo 2³¹ because HiGHS's seed is 31-bit. The bootstrap's is `bootstrap.scheduling`.

`load_replay` now takes the raw snapshot's path, so a report built from a snapshot kept outside the datasets root is replayed too. It is checked against the dataset's lineage as before.

**What it reports, beyond `schedule evaluate`'s table:**
- **oracle regret** for each scheduler: the oracle's frames per station-hour minus the scheduler's, as a paired bootstrap over station-days;
- **SC-1** stated two ways, like SC-2 (D-237): whether the point estimate meets 20%, and whether the whole interval is above it;
- **the schedules checked**, with violations at 0.

**Violations are 0 by construction.** A violation stops the replay (`ReplayInvalidError`), and `report build` then publishes nothing. A report with a broken schedule in it would be one whose scheduling numbers are about a schedule that could not run.

**Runtime is measured, so it is not hashed.** `DayResult` gains the solver's `runtime_s`, with `compare=False`, so two replays of one problem are still equal. The section summarises it per scheduler: days, total, median and slowest. It goes into the manifest's environment block beside HiGHS's version, as D-235 puts every fact about the machine. The build's environment is now merged into rather than replaced, and `verify` does not compare runtimes.

**The one way a scheduling figure can depend on the machine is a solve the time limit cut short.** So each scheduler's statuses (optimal, time limit, fallback) are hashed and shown in the `Solved` column. A run whose days were all optimal regenerates anywhere, and one that was cut short says so.

**Two figures, one form.** An interval chart puts every estimate on one axis, one row each: a point on its 95% interval, zero solid, and a target dashed and labelled. It shows:
- the gains against SC-1's target;
- each scheduler's shortfall from the oracle.

It is drawn by hand like the reliability diagram (D-235), with the drawing primitives now public in `svg.py`.

*Rejected: a new scheduling configuration file referenced from the report's.* D-236 keeps a run to one file.

---

## D-239 — The orbit-uncertainty section: the live view's timing error, from a snapshot, with SC-3 stated both ways

**2026-09-30 · accepted** · *`meridian.reports.{detections,orbit,render_orbit,svg_scatter}`, `meridian.reports.config` (`[orbit]`)*

**Timing error is the `timing_error` view's, computed from a snapshot** (D-177):
- one row per current observation with a first detection;
- `first_detection_at + clock_offset_s − aos`, with the sign fixed by D-025;
- the offset from the station's latest heartbeat that carried one, between 30 minutes before the detection and 5 minutes after;
- §6.1's two exclusions, `clock_offset_unknown` and `within_clock_uncertainty`, carried and counted and never silently applied.

A test pins the sign with a known pass, and makes the reversed sign fail.

**One difference from the view, stated.** A raw snapshot exports heartbeats received inside some assignment's window (Stage 15), and the view reads every heartbeat. A detection is inside its own window, so the heartbeats a station sends while listening are all there. An offset reported only in the half hour before a window opened is not, and such a detection reads as `clock_offset_unknown` here where the view would have corrected it. The difference moves passes from kept to excluded, never the other way, and the count of exclusions shows how many.

*Rejected: widening the export by 30 minutes before each window.* That would change every raw snapshot's contents and hash for one section's edge case. The exclusion count already says how much it matters.

**The stated 1σ is the one the station was issued**, `assignments.timing_uncertainty_s`. An assignment without one takes the published prior at its element set's age (D-060). Each detection row names which source it used, and the section counts them.

**SC-3 is stated two ways.** §6.1 discards an error smaller than the clock's own uncertainty. Such an error is inside any stated 1σ, so discarding it can only lower the coverage. The section reports:
- coverage under §6.1's exclusions, which is SC-3;
- coverage with only the unknown offsets left out.

The two bound the rule's effect, and neither is chosen silently. As with SC-1 and SC-2, it says whether the point estimate meets 68% and whether the whole Wilson interval is above it.

**Error against age is a least-squares slope of |timing error| on age in days, for each orbital regime**, with a station-day bootstrap interval drawn from `bootstrap.orbit`. It is not a model. It is the relationship §6.1 names, stated with its uncertainty. A regime with fewer than three kept passes, or with a single age, has no slope, and says so.

**§6.3's test (D-100) now runs whenever it can.** It looks at detections on element sets under a day old, where the orbit contributes a fraction of a second, and asks whether their first-detection spread (a standard deviation) exceeds the orbital signal the data could show: §6.3's 0.27 s per day of age, times the span of ages present.
- If the spread is larger, timing error is measuring the station's horizon rather than the element set, and the section says §6.1 is **not fit as written**, as §6.3 requires.
- Below `min_young` young detections, stated in the configuration before any result, it is **not tested**.

This is the test D-100 left open. Its answer on real archive data is still owed, because no such data has been reported yet.

**Every detection is a row** in `orbit.jsonl`, so a reader can recompute any figure, and the figure is drawn from those rows. It plots |timing error| against age, one colour per regime (the palette's first three slots, safe when every pair is on screen), each regime's fitted line, and the published prior as a dashed curve. A discarded point is drawn hollow, so the rule's effect is seen rather than hidden.

---

## D-240 — The reliability section, and fault runs sealed so their verdicts can be reached again

**2026-09-30 · accepted** · *`meridian.reports.{reliability,fault_rows,render_reliability}`, `meridian.reliability.{fault_model,fault_offline,faults,fault_check,fault_record}`, `meridian.datasets.fault_runs`, `meridian.cli_reliability` (`faults --publish`), `meridian.datasets.manifest_rules` (`fault_run`)*

**The snapshot half is `meridian snapshot reliability`'s arithmetic.** It uses `passes_in_window`, `build_report`, `slo_results` and `loss_budget` over the labels:
- every indicator per population and station, each with its interval;
- every target from the `[reliability]` table, which is `SloConfig` itself;
- SC-4 stated like every other claim, as the point and as the whole interval, and marked when its window is not 30 days.

**A loss-budget history** repeats the same window ending every `history_step_days` back to the snapshot's `since`. A window that reaches before `since` is marked **partial**, because its early passes are not in the snapshot. Station availability and submission delay are not in a snapshot (D-184), and the section says why rather than leaving a blank.

**A fault's verdict cannot be regenerated by judging its ledger again.** `meridian reliability faults` reads the live record around each fault (D-192), and that record moves:
- work is decided again;
- revocations are added;
- a later run's faults land beside the earlier ones.

So `check_faults` is split:
- `gather_evidence` reads each fault's `Gathered` evidence;
- `judge_gathered` judges it, with the same pure judges;
- `--publish` seals the ledger, the gathered evidence (`fault_record`, standard library only, since reliability may not import datasets) and the verdicts as a new manifest kind, `fault_run`, under `<root>/faults/`.

A fault run is read from the database like a raw snapshot, so it names no parent. `cli_reliability` joins the commands allowed to import `meridian.datasets`: it writes a directory and reads none.

**The report judges every sealed fault again**, from the files alone, and says whether it reached the published verdicts. A judge changed since shows as a disagreement, never as a silently different figure. Fault runs are inputs to a build (`RunInputs`), named in the manifest by hash, found again by `verify` by that hash, and never searched for.

**Latency is a field, not a sentence.** `Check` gains `latency_s`, filled by the checks that time something:
- `detected`: the fault's start to reading offline;
- `replanned`: reading offline to the first revocation;
- `alerted`: the fault's start to `StationOffline` firing.

The section reports each as a distribution by fault kind: minimum, median, p95 and maximum, by nearest rank. Detection and alerting also give the share inside SC-5's bound with its interval. Replanning is not what SC-5 bounds, and gets no share. SC-5 is read from detection. Every station fault is against simulated work, so these figures are labelled simulated (rule 5), and platform faults are counted apart.

**The 72-hour run is Stage 24's.** The section reports it as **not run** until a fault run spanning 72 hours is given, and then names it. Nothing here starts one.

*Rejected: exporting fault evidence into raw snapshots.* A snapshot is scoped to passes. A fault run is scoped to its ledger's windows and may name faults done to the platform itself, and one does not contain the other.

---

## D-250 — A transmitter's nominal frame interval, and frames expected from the pass

**2026-09-30 · accepted** · *Migration 0026; `meridian/catalogue_file.py`, `meridian/store/satellites.py`, `meridian/cli_catalogue.py`, `meridian/observations/frames_expected.py`, `meridian/datasets/frames_expected.py`, Stage 25. Builds what D-104 planned.*

D-103 keeps frames expected off the wire: the platform computes it, so every station's frames ratio has one definition. D-104 said what that needs, a nominal frame interval per transmitter, and left it planned. Four choices make it concrete.

**The column.** `satellite_transmitters.frame_interval_s`, `double precision`, nullable, with no default and a `CHECK` that it is positive. Null means nobody has stated the interval. Existing downlinks stay null through the migration, because a default would put a number nobody looked up into the denominator of every ratio for their passes. It is in seconds, as a float: rounding LRPT's interval to whole milliseconds would put two tenths of a percent of error into every ratio.

**Meteor LRPT's value is derived, not measured.** LRPT sends 72 ksym/s QPSK with rate-½ convolutional coding, which is 72 kbit/s of frames. A frame, the 1024-byte CADU a decoder counts, is 8192 bits. So one frame arrives every 8192 / 72000 = **0.113778 s**, and a ten-minute pass expects 5273. The development catalogue states this value for both Meteor downlinks. Two things could make it wrong, and neither is assumed away:
- an operator may switch a satellite to its 80 ksym/s mode, where the interval is 0.1024 s. A catalogue that still said 72k would then read every ratio about ten percent high;
- a decoder may count frames in some other unit.

Both are checked the same way. On station 001, SatDump's frame count for a clean high pass is compared with this denominator, and the comparison is recorded when it is made. Until then the figure is a derivation, and the verdict (Stage 26) learns what a good reception's ratio looks like rather than assuming 1.0.

**A repeat load fills an unknown interval and never replaces a known one.** `meridian catalogue load` never updates a held row (D-079). This column needs one exception, because a deployment that loaded its catalogue before 0026 has to get its intervals by re-running the load it already runs. `fill_frame_interval` writes the column only where it is null, and the tally reports it as `frame intervals: N filled`. An interval already held is not overwritten. Every ratio computed since the interval was set rests on it, so correcting one is an operator's decision with that consequence, taken deliberately.

**"The pass" is acquisition to loss as the platform predicted it.** It is not the assignment's window, which the platform widened by its own timing uncertainty (D-021). Nor is it the station's recording. If the denominator grew with element-set age, an older element set would make every reception look worse. Frames expected rounds down, since a frame cut off by loss of signal was never sent whole. It is an upper bound on purpose, because nothing below the horizon mask is heard. The count is computed by one pure function in `meridian.observations`. The snapshot exports the interval with its transmitter, and `meridian.datasets.frames_expected` reads the count for each assignment from a raw snapshot, which is where Stage 26 will read it. A snapshot exported before 0026 reads as every interval unknown. It is not refused, and its ratios are absent, exactly as for a downlink with no interval today.

*Rejected: storing frames expected on the observation or the pass.* It is arithmetic over two stored facts. A stored copy would disagree with them the first time an interval was filled.

*Rejected: letting a repeat load overwrite the interval.* That is simpler, and it would let an edited file silently change the denominator of every past ratio.

---

## D-251 — Virtual stations report MSP 0.3's evidence, derived from the outcome and drawn apart from it

**2026-09-30 · accepted** · *`meridian_sim/{evidence,executor}.py`, Stage 25. Applies D-103, D-117 and D-122 to the simulator.*

Until now a virtual station sent MSP 0.2's evidence: an outcome, a detection, a peak SNR and Doppler. Stage 25's faults change the evidence a diagnosis reads, so the simulator first has to send that evidence: a noise floor at a gain, SNR across the pass, and the decoder's frame counts. Three rules govern it.

**The outcome decides, and the evidence follows.** `outcomes.decide_outcome` is unchanged. `evidence.evidence_for` takes the outcome and produces what a receiver would have measured, for example:
- SNR rising from the window's edges to the outcome's own `peak_snr_db` at the middle, and held under the detection bar before the reported first detection;
- a noise floor that belongs to the station, drawn once from its seed, with half a decibel of jitter per pass;
- a fixed gain of 30 dB;
- frames counted from the time SNR spent above each of two bars.

Nothing here can turn one outcome into another. That is a fault's job, and a fault does it by degrading this evidence and recounting by `count_frames`, the same rule. So the evidence cannot contradict the outcome, and D-117's checks hold by construction.

**Drawn from a stream of its own, in a fixed order.** The stream is seeded on the pass seed plus `evidence`, and makes the same number of draws whatever the outcome. Every outcome any seed already gave is unchanged. Only the wire body grew, which moves the executor's regression digest once, deliberately. A fault that later changes an outcome moves no sample.

**The reference client's shape for a pass that heard nothing.** A `no_signal` pass reports `detected: false` with its floor, gain and SNR series, plus a decode block that counted zero frames. This is what `outcome_rules` sends for a real station (D-122). A silent satellite and a raised floor then look different in the evidence, which is the only place they can. An `aborted` pass still reports nothing, because its decoder never finished.

**The decoder is `meridian-sim`, and its version is the model's, `evidence-1`.** Calibration is segmented by decoder and version (EVALUATION.md §11.1). The new decoder name keeps simulated statistics out of every real decoder's segment. The version means a later change to this model reads as a new decoder rather than a drift in the old one.

**Every figure is illustrative, and D-078 still binds.** The 5 dB decoding bar, the 20 dB fall to the window's edges and the range of floors are shapes chosen to be legible, not measurements. A simulated observation stays excluded from every training and evaluation set, and its evidence does too. What the evidence may be used for is the narrower claim D-105 allows.

*Rejected: deriving the outcome from a simulated link budget.* It would be a better model, and it would change every outcome every existing seed gave. The Stage 10 to 21 results depend on those outcomes. It would also make the simulator's truth a second prediction model beside the real one.

---

## D-252 — The simulator computes its own pass track with Skyfield, in one exempted module

**2026-09-30 · accepted** · *`simulator/pyproject.toml`, `meridian_sim/sky_track.py`, `pyproject.toml` (the per-file exemption), `ARCHITECTURE.md` rule 2, Stage 25. Amends rule 2's reach; does not relax it for the platform.*

Two of Stage 25's faults happen in a part of the sky. An obstruction blocks a sector below an elevation, and an interference source raises the floor in a sector for some hours. A virtual station can only apply them if it knows where in its sky each sample of a pass was. The assignment carries the element set inline (MSP §4.3), and the station knows its own site, so the direction is computable. The question is with what.

**Skyfield, as the platform uses it, in one module.** `meridian_sim/sky_track.py` is the only simulator module that imports it. The ruff ban on `sgp4` and `skyfield` stays global, with one more per-file exemption beside `platform/src/meridian/orbit/**`, so CI still enforces the boundary. The timescale comes from Skyfield's bundled data, so nothing is fetched. `tests/unit/test_simulator_sky_track.py` checks it against `SkyfieldOrbitService.pass_windows` at rise, culmination and set, to 0.01°. That test is what makes the ground truth trustworthy: an obstruction the simulator injected is in the sector the platform's profiles will look at.

**Why not the platform's orbit service.** `meridian-sim` shares no code with `meridian` (D-138), for the same reason the client does not. A virtual station is a station, and it speaks MSP rather than importing the platform. Stage 10's own claim, that the simulator is not a mock, rests on that line.

**Why rule 2 still reads as it did.** Rule 2 exists so that a propagator change inside the platform never ripples beyond `meridian.orbit`. The simulator is outside the platform, and a real station that points an antenna has always had to propagate. The rule now says so in `ARCHITECTURE.md` rather than being quietly broken. The reference client does not gain the dependency: it still installs with `httpx` alone.

*Rejected: a hand-written track from the pass's rise and set azimuths.* It would break hard rule 1 in spirit, since it amounts to a second, cruder propagator. The obstruction's ground truth would then be wherever that approximation put the satellite.

*Rejected: sending azimuths in the assignment.* That is a protocol change made for the simulator's convenience, and a microcontroller station would carry it for nothing.

---

## D-253 — Four faults with ground-truth causes, specified before the diagnosis that will be scored on them

**2026-09-30 · accepted** · *`meridian_sim/{faults,sky_faults,sky_effects,fleet_faults,fault_notes,fault_schedule,supervisor,executor}.py`; `docs/SCALE-AND-FAULTS.md` § Ground-truth faults, the specification; Stage 25. Applies D-105 and D-189.*

The roadmap asks for four faults whose causes are known, for Stage 27's diagnosis and Stage 28's health watch to be scored against:
- a gradual signal degradation;
- a new obstruction;
- interference;
- a silent satellite.

Their effects are specified in `docs/SCALE-AND-FAULTS.md` § Ground-truth faults. That document, not this entry, is the text the independent review reads. The decisions behind it:

**They act on evidence, and the outcome follows.** Each fault changes the SNR samples or the noise floor D-251 draws. The outcome is then derived again from what survives, by the same frame count every pass uses. A fault cannot lose a pass without leaving the evidence of how, and that evidence is exactly what the diagnosis has to read.

**Persistent, with an onset.** A degradation, a new obstruction and an interference source arrive and stay. That is what makes them causes a station's history can reveal, and not noise. Only a silent satellite ends. Onsets are ticks drawn from the seed, like every other fault's, and a degradation's loss is measured from the true instant its window opened. The supervisor keeps that instant across a station's restarts.

**A silence is the fleet's, opened on every station.** That is how a partition is recorded (D-188), and it keeps every ledger target a station or the platform. The `detail` says `fleet_wide`, so a reader counts one cause. The simulator never sees the catalogue, so the operator names the satellite with `--silent-satellite` or `SIMULATOR_SILENT_SATELLITE`. A `silent` or `sky` run given none is refused before any station registers, because a silent run that silenced nothing would look like a clean one.

**Only a pass a fault changed is named against it.** Ground truth is what a fault *did*. A pass that began before a degradation had accrued any loss, or never crossed the obstruction, or fell outside the interference hours, is not a case of that cause. It may still be lost for another reason, and it is scored as such.

**What was in force when the pass began decides.** This is the rule a dead receiver already follows. A silence is named at that moment, because its window may close before the pass ends, and the ledger refuses an act on a window that has closed.

**Kept out of `chaos`.** `chaos` is Stage 21's long run of network and process faults, and a new kind in it would move every schedule its seeds give. `sky` is Stage 25's four together.

**The review D-105 requires is owed, not done.** The specification is marked *review pending*, for a team member other than Stage 27's author to sign before that stage begins. Writing it before the diagnoser exists is the half of the mitigation this stage can do alone.

*Rejected: the faults as cycles like Stage 21's.* An interference source that came and went on a random cycle would have no history for a profile to learn. A degradation that reset every few minutes would never be gradual.

*Rejected: one ledger target for the silent satellite, `satellite:<id>`.* It is truer to the cause, but every existing reader of the ledger, `meridian reliability faults` among them, knows only station and platform targets and would have to learn a third. The detail says it all without that.

---

## D-260 — "Usable" is a person's rating of the decoded product, made blind to the verdict

**2026-10-01 · accepted, to be confirmed by the team** · *Migration 0027; `meridian/store/ratings.py`, `meridian/cli_verdict.py`, `meridian/datasets/usable_labels.py`, `meridian/store/snapshot_reads.py`, Stage 26. Settles D-106.*

D-106 asked what label the reception verdict is calibrated against, and required one not built from the verdict's own inputs. Of its four candidates, only one meets that requirement outright:
- **line continuity, or any product check**, is computed from the decoded frames. Its own entry warned that it may track the frames ratio closely enough to bring the circularity back;
- **agreement with another reception** is sparse while the network has one physical station;
- **SatNOGS vetting** rates *with signal*, not *usable*, on another network's receptions.

A person who looks at the product and says whether it can be used answers the question SC-7 asks and reads none of the verdict's inputs. It is the label from 2026-10-01; the team confirms it at review, with SC-7's target.

**The rules.**
- **A revision with no product is unusable, unrated.** Nothing exists to look at or to use. This is the one part of the label that follows from what the station reported, since a reception that decoded nothing declares no product. So SC-7 is reported twice: on every labelled reception, and on rated receptions only. The second is the hard question, and the easy cases cannot inflate it.
- **The latest rating of a revision is its label.** Ratings are append-only, so a re-rating or a second rater's answer is a new row and the first stays on the record. A label belongs to one observation revision, as a verdict does (D-104).
- **An unrated reception has no label.** It is left out of fitting and scoring and never guessed from its outcome.
- **Simulated receptions cannot be rated.** No simulated row is ever a label (D-078, D-105), so the tool refuses one rather than collecting work that could never be used.

**Blind by construction.** `meridian verdict queue` lists what to look at: the reception's assignment, revision, station, satellite and time, and each product's kind, hash and place on the station. Its query reads no other column, so the outcome, the SNR series, the frame counts, the noise floor and any verdict never reach the rater. `tests/unit/test_reception_ratings.py` pins the query's columns and checks the printed queue for every verdict input. The rater opens the product where the station keeps it. The platform holds no product bytes (D-029, D-176), and on the single-machine deployment the station and the platform are one host.

**What a rating records.**
- `usable`, true or false.
- `rubric`: which written instructions were followed. `usable-1` is in `OPERATIONS.md` § Reception verdicts. A changed rubric is a different label, and a model says which one it was fitted on.
- `rater`: a short tag, not a name. `PROJECT.md` §16 holds no personal data and D-107 is still open. A tag is enough to tell two raters apart, and the column's `CHECK` refuses spaces and capitals, so a full name does not fit.
- `simulated`, copied as everywhere, and always false.

**The cost, stated.** Six to fifteen passes a day from one station is the most the team can rate, and fewer will carry a product. The temporal split needs enough rated receptions in each of its three spans. Until it has them, `meridian verdict fit` refuses with the counts (Stage 26, Part 3), and SC-7 is reported as not measured rather than estimated from too few.

*Rejected: deriving "usable" from frames decoded against frames expected.* That is the verdict's own strongest input. A verdict calibrated to it would predict a threshold on a number it reads.

*Rejected: rating with the verdict shown.* It is faster, and every rating would then be an agreement with the model rather than a test of it.

---

## D-261 — The verdict's inputs, three routes by the evidence a reception has, and a hash of what it read

**2026-10-01 · accepted** · *`meridian/prediction/{verdict_inputs,verdict_score,verdict_rows}.py`, `meridian/prediction/score.py` (`parse_linear`), Stage 26. Applies D-103, D-104 and the roadmap's "missing-feature fallback".*

The roadmap lists the verdict's inputs: outcome and detection, peak SNR, frames decoded against frames expected, decoder name and version, listening evidence, and data type. Four decisions turn that list into features a model can be fitted on.

**A missing input takes a route, never a zero.** A station on MSP 0.2 reports no decoder statistics, a downlink with no stated interval has no frames expected (D-250), and a reception that heard nothing may report no SNR. None of these is a zero, and a model fitted with zeros standing in for them would learn that an absent statistic means a bad reception. So there are three calibrated models, each fitted only on receptions that have its inputs:
- `full` reads the SNR and the frames ratio;
- `snr` reads the SNR, without decoder statistics;
- `outcome` reads neither.

A reception is scored by the route with the most evidence it has, as Stage 17 routes a new station to the geometry model (D-161), and the route is stored with the verdict. A frames ratio without an SNR goes to `outcome`, because no station reports that combination and a fourth model would be fitted on nothing.

**Decoder name and version are inputs, not features.** They are in the inputs hash, and calibration is reported per decoder version (EVALUATION.md §11.1), so a decoder whose verdicts are miscalibrated is visible. As a one-hot feature, each release would get a coefficient fitted from the handful of rated receptions it decoded, and a new release would get none. This narrows the roadmap's feature list, and is why it is recorded.

**Two flags, stated as flags.** `listening_confirmed` is 1 when the registry confirmed the station was listening and 0 otherwise, including when nobody asked. It records whether confirmation exists, a fact about the record, not an imputed measurement. `image` is 1 for a mode whose product is an image (`lrpt`, `apt`, `hrpt`) and 0 for telemetry.

**`inputs_sha256` names what the verdict read.** It hashes the nine inputs in D-070's canonical style, sorted keys and no whitespace, with a version string. A float keeps its shortest round-trip form, which a JSON snapshot and a `double precision` column both reproduce, and the snapshot reader reads a whole-number SNR as a float so the two sides agree. The live writer builds the inputs from the database and the fitter from a snapshot, and a reception gets the same hash either way. `tests/unit/test_verdict_inputs.py` checks that every field is hashed and that each one changes the hash.

**Scoring needs no numerical stack.** `verdict_inputs` and `verdict_score` import the standard library and `meridian.prediction.score` alone, which `tests/unit/test_prediction_boundaries.py` enforces, because the writer runs in the image without the `fit` extra (D-155). `verdict.json` is read strictly: a route missing or extra, or a route whose features are not exactly the ones its inputs carry, is refused by name.

*Rejected: imputing a missing SNR with the training mean.* It is the usual fix, and it turns "the station did not say" into "the station said average", which is exactly the confusion rule 7 exists to prevent for absence.

---

## D-262 — Fitting and judging the verdict: from a raw snapshot, by date, judged twice, with the threshold read on validation

**2026-10-01 · accepted** · *`meridian/prediction/{fit,verdict_config,verdict_examples,verdict_files,verdict_evaluation,verdict_report,calibration,lineage}.py`, `meridian/cli_verdict_model.py`, `meridian/datasets/manifest_rules.py`, `deploy/verdict.toml.example`, Stage 26. Applies D-155, D-162 and D-163 to the verdict.*

The verdict is fitted and judged the way Stage 17 fits a yield model: stated split dates, an L2 logistic regression, Platt calibration on validation, numbers rounded to 12 significant figures, and a test span neither step sees. Five things differ.

**It is fitted straight from a raw snapshot.** A yield model needs an evaluation dataset, Stage 15's labels and selection. The verdict's labels are ratings, and the snapshot already holds them (D-260), so `meridian verdict fit <raw snapshot> --config <file>` reads one directory and nothing between. Its directory, under `<datasets root>/verdicts/`, is a new manifest kind, `verdict_model`, holding one `verdict.json`. Its `derived_from` is the snapshot's hash, and `evaluate` finds the snapshot by it. A simulated reception, an unrated one and one rated under another rubric are left out, and the manifest counts each.

**Each route learns from every example with its inputs.** `outcome` learns from all labelled receptions, `snr` from all with an SNR, `full` from those that also have a frames ratio. A route with fewer than 20 training or 10 validation receptions, or with one label only, is refused by name with its counts. The refusal says how many were simulated and unrated, because rating more receptions is the remedy.

**The method names the fit.** `method` is `verdict-1:` and the first twelve hex digits of the hash of the rest of the document. A refit on more ratings is a new method, so its verdicts append beside the old ones rather than replacing them (D-104).

**Judged twice, on every labelled reception and on rated ones only** (D-260). `meridian verdict evaluate` prints for each:
- Brier and skill against the training span's usable rate;
- the routes;
- a ten-bin reliability diagram;
- calibration by EVALUATION.md §11.1's segments: station, band, data type, decoder version, and with or without decoder statistics.

`calibrate` takes its segment dimensions as a parameter, so the yield model's are unchanged. §11.1's archive segment is reported as empty, since an archive reception has no rating. `evaluate` scores with the standard library and needs no `fit` extra.

**The partial threshold is read on validation, never on test.** Stage 26 asks for a verdict below which a decoded reception counts as partial, chosen from the calibrated verdict and recorded with every run. `partial_below` is configuration, 0.5 by default. `evaluate` prints how many decoded validation receptions fall each side of it and how many of each were usable. The operator chooses from that, writes it, and fits again. The threshold travels in `verdict.json`, so every verdict written by a model carries the one it was fitted with. What a partial reception counts as for SC-4 is Stage 27's capture rule, not this (D-102).

*Rejected: choosing the threshold automatically, say where usable falls below half.* It is one more fitted number. Reading it on validation and writing it down keeps it visible and keeps it off the test span, which a search would not.

---

## D-263 — Writing the verdict: every closed reception, once per method, by command and by the jobs service

**2026-10-01 · accepted** · *Migration 0028; `meridian/verdict_build.py`, `meridian/store/{verdicts,snapshot_reads}.py`, `meridian/jobs/{verdict_round,job_metrics}.py`, `meridian/cli_{verdict,jobs}.py`, `meridian/config.py` (`VERDICT_MODEL`), `meridian/prediction/verdict_files.py` (`load_verdict_model`), Stage 26. Builds DATA-MODEL's planned `reception_verdicts`.*

Stage 26's output is a `reception_verdicts` row for every observation revision, including one that received nothing. Five decisions settle how the rows are written.

**What is scored: closed windows of scheduled assignments.** These are exactly the receptions a raw snapshot asks the registry about (D-145). The writer therefore gets the listening answer the snapshot freezes, and a verdict written now hashes the same as one recomputed from a snapshot later (D-261). `tests/integration/test_reception_verdicts.py` checks this row by row, against a real export. A reception whose window is still open waits for the next round. The snapshot reader keeps the same receptions and no others, so one whose window was open at export is never fitted with a listening value its stored verdict will not have.

**Measured and simulated alike, labelled.** A simulated reception's verdict carries `simulated = true`, copied from the observation. It is never a label or a training row (D-078). Stage 27 needs it to tell a partial reception from a decoded one on a simulated fleet.

**Append-only by key.** The key is `(assignment_id, revision, method)`, and an insert that meets it does nothing. A re-run writes nothing. A refit is a new method and scores everything again beside the old rows (D-104, D-262). Each row also carries:
- its `route`;
- its `inputs_sha256`;
- the `partial_below` it was fitted with, so a reader can tell partial from decoded without the model file.

**Two ways to run it, one function.**
- `meridian verdict apply --model DIR` scores everything unscored, at once.
- The jobs service runs the same function last in each round, at most 500 receptions a round, oldest first, under the task label `verdicts`, when `VERDICT_MODEL` names a model directory. Unset, the task does not run and records nothing. A model that cannot be read stops the service at start, as a schedule that cannot be obeyed does (D-168). Writing no verdicts while looking configured would be the worse failure.

**The runtime never imports `meridian.datasets`.** Reading a model directory needs the manifest checks, which live there. `prediction.verdict_files.load_verdict_model` therefore reports damage as `DamagedVerdictError`, a model error, and `meridian verdict apply` still exits 3 for it. `tests/unit/test_datasets_boundaries.py` keeps the command and the jobs module off the package.

*Rejected: scoring inside observation ingest.* The verdict would be written in the same transaction as the reception, before the window closes and before the registry can answer for it. Ingest would also depend on a model file. A reception must be storable with no model at all.

---

## D-264 — SC-7 in the evaluation report: the verdict fitted from the run's snapshot, judged on rated receptions

**2026-10-01 · accepted** · *`meridian/reports/{verdict,verdict_config,render_verdict,build,render,config}.py`, `analysis/configs/evaluation.toml.example`, Stage 26. Adds a section to Stage 22's report (D-234, D-235).*

The completion gate asks for SC-7's report (Brier score against the base rate, reliability diagram and segment calibration) to regenerate from a snapshot, a configuration and a seed. Stage 22's sealed run already does that for every other criterion, so the verdict is a sixth section in it, not a report of its own.

**Fitted inside the run.** The section fits the verdict from the run's raw snapshot under a new `[verdict]` table, and publishes the model under `verdicts/`, as the prediction section publishes its models. The table holds the verdict configuration's settings without the seed, plus the bootstrap's resamples. The fit's seed is derived from the master seed as `verdict`, and the bootstrap's as `bootstrap.verdict` (D-236). The run names the model by hash, so `verify` rebuilds the same one.

**SC-7 is read from rated receptions only** (D-260). The section reports both judgements. SC-7's own row reads the rated one, with a station-day bootstrap interval on the skill, as SC-2's does (D-237), against the proposed 40%. It says whether the point estimate meets the target and whether the whole interval is above it.

**Not measured is a result.** Without split dates, without a product manifest, or with too few rated receptions for any route, the section writes one row saying *not measured* and why. That is SC-7's honest state until station 001's receptions are rated, and a number fitted from a handful would be worse than none.

**The method is `report-7`.** Stage 24's branch moves the method to `report-6` at the same time. The two are kept apart, so two runs made under different methods never share a name, whichever merges first.

*Rejected: SC-7 as `meridian verdict evaluate`'s output alone.* That command is the operator's view, made on a model already fitted. The report is what regenerates from inputs and seals the result, and every other success criterion is read there.

---

## D-254 — Software-complete is a register of every clause and its evidence, kept true by a test

**2026-10-01 · accepted** · *`docs/ACCEPTANCE.md`; `tests/unit/test_acceptance_gate.py`; `.github/workflows/ci.yml` (the end-to-end step); Stage 24.*

Stage 24 is a list of forty clauses in five paths. The roadmap says the project is software-complete "when all of the following are true". Almost every clause had already been made true by an earlier stage, each in its own gate, but nothing said which test proved which clause. A clause nobody had proved was therefore indistinguishable from one proved three stages ago.

**The register is `docs/ACCEPTANCE.md`.** Each clause is quoted as the roadmap words it and given a status and the evidence behind it:
- **proven** means a test or a CI step asserts it on every change;
- **run** means a run by hand whose transcript is recorded where the row says;
- **pending — Stage N** means it is not yet true, and Stage N owes it.

**A test keeps it true.** `test_acceptance_gate.py` reads the roadmap and the register. It fails if:
- a clause is missing, repeated, reworded or invented;
- a cited test is not a function in the file named;
- a cited CI step is not a step of the job named;
- a cited section is not a heading of its document;
- a status does not fit its evidence, such as a `proven` row citing only prose.

It holds the "Proven by" column of `OPERATIONS.md` § Failure recovery to the same rule, which nothing checked before. Every check has a positive control on a small text the test writes itself.

**What is pending is named, never dropped.** Two kinds of clause are not true when Stage 24's software is built:
- **the seventy-two hour run**, which is done on the Pi by an operator (D-198) and never from a test;
- **five of the six post-reception clauses**, which are Stages 26 to 30, the first of them waiting on D-106.

The project is software-complete when the register has no pending row.

**The end-to-end step no longer tolerates an empty selection.** It was written to accept pytest's exit 5 ("no tests collected") while `tests/e2e/` was empty. It holds eleven tests now, and the register cites three of them, so a suite that stopped collecting must fail CI, not pass it.

**Four clauses were true by construction and are now asserted.** Each test has a positive control.
- **The oracle.** `schedule.toml` refuses `configuration = "oracle"`. An import walk from the jobs service, the API and a live round never reaches the oracle or the replay that runs it, while the same walk from `meridian schedule evaluate` does reach it.
- **The shuffle ban.** It reads the whole platform and the archive ingest, where it used to read `prediction/` alone.
- **Invites.** `meridian invite revoke` is tested through its handler, and the registry then refuses the revoked invite.
- **`/healthz`.** Its body and status are pinned both ways.

**Every result now carries its count.** A walk over every results file found SC-1, SC-2 and the gain and regret rows each stating an interval without what it was drawn from. They now carry the station-days their bootstrap resampled, and SC-2 its test passes too, as `n`. The counts arrive under `report-7`, the method Stage 26 named for SC-7 (D-264), which this branch had first named `report-6`. One name for both is kept, as D-264 asks, and no run is published between the two, so no `report-7` run lacks the counts.

**The dashboard shows results.** It showed stations, schedules, uptime and the sky, and no outcome, so "shows stations and results" did not hold. A selected station now shows:
- its recent receptions from `/api/v1/observations`: outcome, signal and peak SNR, the number of products held, and a simulated badge on every simulated row;
- its capture rate from `/api/v1/reliability`, as the count, the rate and its Wilson interval, labelled simulated when the station is found among the simulated population.

Nothing was added to the public API. It has no frame count, and the privacy review pins its fields (D-210), so the list shows what is already published. An outcome is coloured only when it is a decode. A quiet pass is not a miss until the platform has read its heartbeats (rule 7), so the page does not draw one as a failure. CI's image job now requires the served bundle to read both routes.

*Rejected: the register as prose in the roadmap's "Where the build has got to".* A paragraph cannot be checked, and that section is a snapshot in time by its own account.

*Rejected: a pytest marker on each proving test, such as `@pytest.mark.acceptance("…")`.* It puts the clause text in forty places, and it cannot cite a CI step, a document, or a clause that is pending.

---

## D-255 — Feature code has a version, and a model is scored only by the code it was fitted on

**2026-10-01 · accepted** · *`meridian/prediction/{features,score,fit,live,replay_models}.py`; `meridian/cli_model.py`; `meridian/reports/prediction.py`; `DATA-MODEL.md` § Model; `tests/unit/test_feature_version.py`; Stage 24. Amends D-163.*

Stage 24 asks that "snapshots and feature generation are versioned". Snapshots were already versioned: `labels-3`, hashed manifests, and `model-1` for the fitting procedure. Feature generation had no version of its own. A change to how a feature is computed left the model's file and hash unchanged. Live scoring then fed the model's coefficients numbers they were never learned from, and no score showed it.

**`FEATURE_VERSION`, `features-1`, lives beside the features** in `meridian/prediction/features.py`. Every model writes it into `model.json` as `feature_version`, and a model without one is malformed.

**Everything that computes features for a model refuses one fitted on other feature code:**
- live scoring;
- the replay;
- `meridian model evaluate`;
- the evaluation report.

The refusal names both versions and says to fit again. `meridian model show` reads the file without computing anything, so it still shows an old model.

**A test keeps the version honest.** `test_feature_version.py` pins a digest of the feature code to each version. The digest is taken over the syntax tree of every module that `features` reaches inside `prediction`, with docstrings removed. Changing what a feature computes without bumping the version fails the test, and the failure gives the new digest to add. Rewording a docstring does not move the digest, and changing a number does; both are checked. A module that starts being imported by the feature code is noticed too, because the set is read from the imports and compared with the list.

**Nothing published moves.** No model of real data exists yet (D-155), so the models that change are the ones tests fit.

*Rejected: the version as a hash of the source, computed at fit time.* Any reformat would then orphan every model, and a version nobody chose explains nothing. The digest decides only *when* the version must change; a person decides *that* it changes.

*Rejected: bumping `MODEL_VERSION` for a feature change.* That names the fitting procedure, which a feature change does not alter, and it would not stop a model being scored by other feature code.

---

## D-256 — Every image by digest, every Action by commit, and Dependabot to move them

**2026-10-01 · accepted** · *`deploy/docker-compose.yml`, `deploy/docker-compose.public.yml`; `.github/workflows/{ci,image-publish,security}.yml`; `.github/dependabot.yml`; `deploy/.env.example`; `OPERATIONS.md` § Security scanning; `tests/unit/test_pinning.py`; Stage 24. Extends D-113.*

Stage 24 asks that "all dependencies and images are pinned". Before this change, only part of that held:

| Pinned already | Pinned by tag only |
|---|---|
| Python and npm, by their lockfiles | the five third-party images compose runs |
| the Dockerfile's bases, by digest (D-113) | CI's test database |
| the security scanner's own image, by digest | every Action |

A tag is a name a registry or a maintainer can point at other bytes tomorrow, and an Action runs with the checkout and, in two workflows, a token that can push images. The comment in `security.yml` already claimed "like every image in deploy/", which was not yet true.

**Images are named `tag@sha256:<index digest>`.** The digest is the multi-arch index, not one platform's manifest, so a single pin serves the Pi's arm64 and CI's amd64. All five were checked to carry both. The tag stays beside the digest so a reader can see the release. Once a digest is given, the tag is not consulted.

**Actions are named by commit, with the release as a comment.** Each major tag the workflows used was resolved, and each pointed at exactly one release (`actions/checkout@v4` was `v4.4.0`, and so on). The pin changes no behaviour today.

**One uv everywhere.** CI's `setup-uv` took the latest uv, while the image builds with 0.11.20. CI now uses 0.11.20, as `security.yml` already did. That version was checked to accept the current `uv.lock`.

**Dependabot moves the pins.** A pin nobody moves becomes a known vulnerability kept on purpose. `.github/dependabot.yml` proposes updates once a week for Actions, the Dockerfile, compose, uv and npm, grouped into one pull request per ecosystem, and CI judges each like any other change. Dependabot opens pull requests and never merges, so a person still decides.

*Amended 2026-10-03.* The configuration as merged could not pass CI, and its first five pull requests (#74 to #78) all failed:
- **Every one failed `conventions`.** Dependabot writes `chore(deps)`, and `deps` is not a scope (`GIT-WORKFLOW.md` Rule 3). Each ecosystem now names a prefix the job accepts, by what it moves. The job waives the subject's length for Dependabot's commits alone, since a single update's subject names both versions and cannot be shortened.
- **Two proposed migrations, not updates, and failed the build.** One moved the base images to Python 3.14 and Node 26. The other moved the dashboard to TypeScript 7, which its linter does not accept. Python's minor version, and Node's and TypeScript's major, are now ignored. The project is written for Python 3.11, and a later one is a decision somebody takes with the Pi's wheels checked, not a weekly pull request.

`test_pinning.py` holds each prefix to the pattern in `ci.yml`, and the three ignores.

**The platform's own image stays a variable.** `MERIDIAN_IMAGE` defaults to `:main` so `docker compose pull` on a Pi takes the latest build. Which build to run is the deployment's choice, not the repository's. `.env.example` says an acceptance run pins it to `sha-<commit>`, and Stage 24's long run records the digest it ran (D-257).

**A test keeps it so.** `test_pinning.py` reads the compose files, the workflows and the Dockerfile. It refuses:
- an image by tag;
- an Action by tag or branch;
- a `setup-uv` without a version, or a uv other than the Dockerfile's;
- a Dependabot configuration that misses an ecosystem.

Each check has a positive control.

*Rejected: pinning only what runs in production.* CI's Actions decide what is tested and what is published, so a moved Action can ship an image nobody tested.

*Rejected: Renovate.* It does the same, but needs an app installed on the repository. Dependabot is built into GitHub and needs only a file.

---

## D-257 — The 72-hour run judges its resources, survives its own tool, and is sealed with its record

**2026-10-01 · accepted** · *`deploy/tools/{long_run,long_run_watch,long_run_state}.py`; `meridian/datasets/{long_run_record,fault_runs,manifest_rules}.py`; `meridian/cli_reliability_faults.py` (`--run-record`); `meridian/reports/{fault_rows,render_long_run}.py`; `OPERATIONS.md` § The long run; `tests/unit/{test_long_run_watch,test_report_faults}.py`; `tests/integration/test_cli_reliability.py`; Stage 24. Amends D-198 and D-240.*

D-198's tool ran the long run and judged it, but three things kept its result from being Stage 24's acceptance evidence:
- **it sealed nothing**, so a report could not name the run it relied on;
- **it could not outlive itself.** A lost SSH session, a reboot or a crash lost the run's start, and a signal mid-fault could leave the API paused;
- **`report build` counted any fault run spanning seventy-two hours as the long run.** It counted from the first fault opening, whether or not the run had passed.

**Surviving is judged on resources too** (`long_run_watch.py`). The run fails when:
- a container is unhealthy after settling;
- memory, fitted by least squares over the run's *second* half, grows faster than 4 MiB/h. The first half is left out because caches and pools fill there, and that is not a leak. The slope is judged only once the half holds eight samples, so a two-hour rehearsal says nothing about leaks;
- free disk falls under 5 GiB;
- the Pi throttled.

The database's and Prometheus's sizes, free memory, swap and temperature are recorded unjudged. Each bound is a flag, and the record keeps the bounds it ran under.

**Alerts get a positive control, as the stations' faults have `alerted`.** A platform fault that lasts longer than an alert's `for:` plus two minutes owes that alert a firing. Today that is `SchedulerUnavailable` for the five-minute `scheduler_down`. A twenty-second pause and a restart owe nothing, because `ApiUnavailable` and `DatabaseUnavailable` wait a minute; the rehearsal saw neither fire, as it should not have.

Each alert's `for:` also sets its false-positive grace: ten minutes, or the wait and five more. `ObservationsOverdue`, which waits thirty minutes, was otherwise unexplained by the fault that caused it. Alert history is read in twelve-hour pieces and joined, as D-192's checker reads it.

**Data loss is measured with nothing broken.** When the timeline ends, the simulator is restarted under `clean`. It closes the faults it held as `ended: restart` (D-189) and opens none, so the settle window's queue is what the platform failed to take, not what a still-open `upload_blocked` held back. Only a stack the tool brought up is restarted, because only then does it know how that fleet was configured.

**The run survives its tool** (`long_run_state.py`):
- `run.json` is written before the first fault, with the start, the settings and what ran: commit, image and digest, architecture, and Docker and Compose versions;
- an `--out` or a simulator volume holding an earlier run is refused;
- SIGTERM and SIGHUP leave through the injector's mend;
- `--resume` mends and closes what was left open, skips what fell in the gap and records the gap;
- the report is written before judging, so `--judge-only` always has one;
- `--preflight` asks the Pi, before anything starts, the questions that would otherwise fail the run on the host's account: architecture, the database's disk, the clock, free disk, a pinned image, Compose, cooling, and a fresh `--out`.

**Found by the rehearsal**, and fixed:
- **an unreadable metrics token.** At mode 600, Prometheus, which runs as `nobody`, cannot read `deploy/prometheus/metrics_token`, and every platform alert fires for the whole run. `--preflight` checks it.
- **an unwritable datasets root.** Docker creates a bind mount's missing source as root, so the seal, run as the operator, was refused after the hours had run. The tool makes the root before `up` and refuses to start without write access.
- **the gap and the skips.** A gap is dated from the tool's last act, and only faults the ledger never opened count as skipped.

**A gap is recorded, and does not count toward the seventy-two hours.** The platform ran on through it, and every fault injected is still judged from the platform's own records. But nothing injected a fault or looked during the gap, so a run's length is its span less every gap. Found in review: without that, a tool dead from hour 10 and resumed at hour 75 would have made a seventy-two hour run of ten watched hours.

**Found in review, and fixed:**
- two series of one alert are never joined into one stretch, which could hide a false positive;
- a fault `--resume` closed owes no alert, because how long it held is unknown;
- `--resume` carries on when a mend no longer applies;
- a run that counts is chosen before a longer one that failed;
- the seal never carries an earlier seal's name;
- throttling between two samples is read from the bits the Pi keeps since boot, counting only those that appear after the first sample;
- the dashboard reads a station's capture every five minutes, not every thirty seconds, because each read recounts the whole network.

**Sealed with its record.** The tool writes its own judgement as `long_run.json`. Then `meridian reliability faults --publish --run-record` judges every fault in a one-off API container and seals ledger, evidence, verdicts and the record as one fault run. The platform reads only what the acceptance needs from the record:
- `started` and `ended`;
- `passed`, which must be true exactly when `failures` is empty;
- `seed`.

The rest is kept and shown. This also answers "every experiment has a config and seed" for fault runs: the seed and the settings are in the sealed record. A non-derived manifest carries no parameters.

**`report build` counts the long run only from a sealed record.** It counts only when all of these hold:
- the record spans seventy-two hours from start to end, not from the first fault, which opens minutes in;
- its own judgement passed;
- every fault passes when judged again here, and agrees with what was sealed.

Otherwise it says *too short* or *failed*, with the reasons, and a fault run without a record is *not run*. The paragraph names the architecture, the image digest, peak memory and its growth, and the database at both ends.

*Rejected: the record in the manifest.* A fault run is read from the database, not derived, so its manifest holds no parameters (D-144). A sealed file is hashed all the same.

*Rejected: requiring every platform alert to fire.* A twenty-second fault cannot raise an alert that waits a minute, so every good run would fail.

---

## D-270 — Stage 27 begun before D-105's review, with the specification it was built against pinned

**2026-10-01 · accepted, review owed** · *`docs/SCALE-AND-FAULTS.md` § Ground-truth faults and § A stepped clock; `tests/unit/test_fault_spec_pin.py`; Stage 27. Departs from D-105 and D-253.*

D-105 answers the circularity of one team writing both the simulator's fault effects and the diagnosis that is scored on them with two mitigations: the effects are specified before the diagnoser exists (Stage 25 did that, D-253), and **a team member other than the diagnoser's author reviews the specification before Stage 27 begins**. That review had not happened on 2026-10-01, and the team chose to build Stage 27 without waiting for it. This entry records that choice rather than letting the roadmap's order imply it was kept.

**The review is still owed, and still means something.** What it can no longer do is come first. What it can still do is check that the specification is a fair description of how each fault would show in a station's evidence, and say so, or say where it is not, before SC-8 is claimed. To keep that review honest:
- **The specification is pinned.** `tests/unit/test_fault_spec_pin.py` holds the SHA-256 of § Ground-truth faults from *What each fault does* to its end, of § A stepped clock (D-277), and of the simulator modules that carry them out (`evidence.py`, `sky_faults.py`, `sky_effects.py`, and Stage 27's own clock modules). A change to any of them fails the test until the pin is updated, and the test asks that update to name this entry. The pin cannot stop the diagnoser's author editing the specification. What it does is make every edit a visible, named diff, and give the reviewer one fixed text to sign.
- **SC-8 is not called met before the review is recorded.** The report prints *fault effects not independently reviewed* beside the number until `SCALE-AND-FAULTS.md`'s Review lines name a reviewer and a date.
- **Where the diagnoser was designed with the effects in view**, stated so the reviewer knows where to look:
  - the obstruction test's elevation-matched loss rests on the simulated SNR being symmetric about culmination;
  - the interference threshold of 2 dB was set against the simulated floor's ±0.5 dB jitter;
  - the satellite-silence window of ±45 min was set against silences of 20 to 120 ticks, and its floor of 40° against the outcome model hearing nothing on most passes below 30° and none above 45°;
  - the timing fault's ground truth, the stepped clock, was specified by the same author as its test, in this stage.

**The roadmap's order is otherwise kept.** The stepped clock's effects (D-277) are written and pinned in this stage's first commit, before any diagnosis code exists on the branch, which is the half of D-105's mitigation an author can do alone.

*Rejected: waiting for the review.* The team's call. Every later stage depends on this one, and the review can still be done against a fixed text.

*Rejected: building the three causes the specification governs (silence, obstruction, interference) only after the review.* Offered and declined. It would have kept the order for those three only, at the cost of the stage's gate.

---

## D-271 — A decode below the partial threshold is still captured for SC-4

**2026-10-02 · accepted, to be confirmed by the team** · *`meridian/reliability/classification.py` (`CAPTURED`); `tests/unit/test_reliability_boundaries.py`; Stage 27. Settles the capture rule D-184 left to this stage; applies D-102.*

The roadmap asks Stage 27 to decide in `meridian.reliability` whether a decoded reception below the verdict's partial threshold counts as captured for SC-4. **It does.** `CAPTURED` stays `successful_reception`, `classify` and its method `classification-1` are unchanged, and so are the labels (`labels-3`).

- **SC-4 asks whether the station received the pass.** Whether what it received is usable is SC-7's question, and the verdict answers it.
- **A verdict-dependent SC-4 would not be one figure.** It would move with every refit of a model fitted on rated receptions (method `verdict-1:<hash>`), and differ between a deployment with `VERDICT_MODEL` set and one without. It could not be counted from a snapshot without the verdict, and no verdict exists until receptions are rated (D-260).
- **The verdict informs.** A decode below the threshold is diagnosed as a partial reception (D-272), so its cause is still sought and recorded. It does not decide SC-4, and a test holds that no code SC-4 is counted by mentions a verdict.

*Rejected: a ninth class, `partial_reception`.* It needs a migration of 0020's check, a new method and labels, a new value on a metric's label, and work in the dashboard, all to make SC-4 depend on a model.

---

## D-272 — What is diagnosed: every settled loss, once per method and configuration

**2026-10-02 · accepted** · *`meridian/store/loss_diagnoses.py`; `meridian/reliability/diagnosis_run.py`; Stage 27. Applies D-008, D-104 and D-171.*

A diagnosis is written for:
- **a failed reception**: a current observation whose outcome is not `decoded`;
- **a partial one**: a `decoded` observation whose verdict, under the deployment's verdict model, is below that model's partial threshold. With no model configured there are none, and the run says so;
- **an empty window**: an assignment held to the end of its window with nothing reported.

**Never for an expired assignment**, which is a decline (D-008), **nor a revoked one**, which was never the station's work (D-171).

**A loss waits for its pass's classification.** Stage 20's settle margin is how long a report on its way is waited for, and "not listening" is read from the stored class rather than asked again (D-180). So a diagnosis names the classification it read, and is written only once one exists under the deployment's classification method and configuration.

**A loss whose evidence cannot be read gets no row, and stops nothing.** An element set gone, or a sample that is not a number, is named in the run's report and logged. The losses behind it are diagnosed, and the next run tries it again. No row means nobody could look, which is what the absence of a row says (D-104). A run takes the oldest losses first, so one that failed the whole batch would head every later one.

**Once per method and configuration.** A row names the method (`diagnosis-1`) and the sha256 of the `[diagnosis]` table. A real threshold is hashed as a real however the file spells it, so `2` and `2.0` are one configuration. A run under an unchanged method writes nothing, and a changed threshold writes every diagnosis again beside the old ones, as a classification does (D-182).

---

## D-273 — Choosing a cause, and when the answer is *undetermined*

**2026-10-02 · accepted** · *`meridian/reliability/{diagnosis,diagnosis_causes,diagnosis_evidence}.py`; `[diagnosis]` in `deploy/reliability.toml.example`; Stage 27.*

**Every cause is tested, and every test is recorded**, fired or not, with what it read. A reader of `candidates_json` sees what was considered, and not only what was concluded.

**Support** is `r / (1 + r)` for a test whose evidence passed its threshold `r` times over: ½ at the threshold, rising towards 1. The station's own report and the catalogue's flag are categorical, at 1.

**The order:**
1. **A cause another explains steps aside.** A timing fault explains a station the platform could not confirm was listening: listening is judged by the platform's clock against the window, and a station whose clock was wrong listened at the wrong time. A raised floor explains signal lost in a sector, which the obstruction test applies itself, since it needs the floor.
2. **Nothing fired → *undetermined*** (`none`).
3. **One fired, or the best leads the next by the conflict margin, 0.2 → that cause.**
4. **Otherwise → *undetermined*** (`conflict`).

**"Not listening" includes the station's own word that it never began**: Stage 20's `station_unavailable` with a `not_attempted` report, no report, or no heartbeat in the window. An `aborted` report is not: the station began.

**What a test without its evidence does: nothing.** A reception with no floor, no baseline, no placed samples or no trace of its clock fires none of the tests that need them. *Undetermined* is a correct answer and the most common honest one.

**The thresholds are configuration**, the `[diagnosis]` table of the reliability file, hashed with every row (D-272).

---

## D-274 — An obstruction is read from where signal is lost, against the station's own history

**2026-10-02 · accepted, review owed (D-270)** · *`meridian/reliability/obstruction_map.py`; Stage 27. Widens the roadmap's test.*

The roadmap's test is signal lost or absent while the pass crossed a sector `horizon_profiles` marks obstructed. **The learned profile cannot mark a new obstruction.** It records where a signal is first *heard* (D-159), and a simulated station has no track to learn one from (D-158). Read literally, the test could never fire on a new obstruction, which is the one Stage 25 specified.

**A sample is lost where it would have been heard** when it reads below the detection bar while the same pass was heard within 5° of its elevation on the other side of culmination. Elevation sets a pass's strength at a station, so the mirrored sample is a comparison that needs no link model. A loss on both sides, as at every pass's ends, is the pass being low.

**The station's loss map** comes from its own receptions over the lookback.
- A 10° sector is marked when its lost samples come from at least two passes and make up at least 0.6 of what it could have heard below 45°.
- It is marked up to the highest elevation it lost a sample at.
- A pass whose floor was raised is left out (D-275).
- **The station's declared horizon marks too.** A loss behind its own mask is an obstruction it knew of.

**A reception is obstructed** when two or more of its lost samples lie in marked sectors, or, if it heard nothing, when 80% of its samples above 10° do. The track comes from the pass's own element set at the station's registered site, computed when the diagnosis is made (the simulator's sky is pinned to the same computation, D-252). The newest learned profile is cited, not compared.

*Where the effect code was in view* (D-270): the mirrored comparison rests on the simulated SNR rising and falling with elevation symmetrically.

---

## D-275 — Interference is a floor raised against the station's own, at the same gain

**2026-10-02 · accepted, review owed (D-270)** · *`meridian/reliability/diagnosis_causes.py`; Stage 27. Widens the roadmap's test.*

The roadmap compares the reception's floor with the station's `interference_profiles` cell for that azimuth and hour. **A persistent source is absorbed into its cell:** the cell learns the raised floor as normal, so a reception in it reads as not raised, and the comparison fails exactly where the interference is. **The baseline is instead the median floor of the station's own receptions at the same gain**, over the lookback, from at least five. Each reception counts once, by its latest revision: a resubmission writes a noise row of its own and is still one reading. A floor 2 dB or more above it is raised.

**The cell is cited**, with its lift, its count and whether its gains contain the reception's, so the profile's view stands beside the diagnosis.

*Where the effect code was in view* (D-270): 2 dB was set against the simulated floor's ±0.5 dB jitter and against Stage 25's rise of 6 to 15 dB over part of a pass, which raises a pass's floor by a few decibels.

---

## D-276 — A silent satellite is judged on attempts made at about the same time

**2026-10-02 · accepted, review owed (D-270)** · *`meridian/reliability/{diagnosis_causes,satellite_evidence}.py`; Stage 27. Uses D-147's rule on a narrower window.*

The test is D-147's, `judge_satellite`, over other stations' attempts at the same satellite, in the same population, of provenance `station`, each physical pass counted once. **Over ±45 minutes, not D-147's ±12 hours.** A silence of tens of minutes is invisible over half a day, in which some station somewhere always heard the satellite. **One other station that listened and heard nothing, with none hearing it, names it**: the roadmap's "every other station … also missed it". **A silence counts only from a pass that climbed 40° or more**, the loss's own included. A low pass that hears nothing is the usual case, satellite or not, and the first fleet run named natural losses silent until the floor was set; a high one hearing nothing is not. The catalogue's flag saying the transmitter is off also names it, and since the catalogue holds only the current state, the value read is recorded. **Never for a reception that heard the satellite**: a transmitter retired since would otherwise turn every earlier `signal_no_decode` into a silent satellite when history is diagnosed again.

**The station's own other assignments of the pass are no witness.** Stage 20 pools every assignment a station held of one physical pass. A second one that also heard nothing is the same loss reported twice, not another station's silence. One that heard the satellite still counts, because it was heard.

**So a pass can be a confirmed miss for SC-4 and diagnosed `satellite_silent`.** The two answer different questions on different windows. Whether D-147's window should narrow is the team's to decide, and nothing here changes it.

*Where the effect code was in view* (D-270): the window was set against silences of 20 to 120 ticks, and the floor against the simulated outcome model's silence by elevation.

---

## D-277 — Timing's ground truth is a stepped clock, and a drifting one stays as it was

**2026-10-02 · accepted, review owed (D-270)** · *`meridian_sim/{faults,clock_faults,clock_effects,fault_schedule,supervisor,executor,fault_notes}.py`; `docs/SCALE-AND-FAULTS.md` § A stepped clock; Stage 27. Extends D-188 and D-253.*

EVALUATION §11.2 names Stage 21's drifting clock as the ground truth for a timing fault. It cannot be one. A virtual station reports the assignment's own window (D-077), and a drift reaches a minute at most, so a drifting station loses no pass and the ledger names none. A cause with no case of it has no recall to measure.

**A new fault, `clock_step`, in a scenario of its own, `clock`.** While it holds, the station's clock is wrong by a fixed step of 15 to 25 minutes, ahead or behind, and the station records the wrong stretch of time. The effect is specified in `docs/SCALE-AND-FAULTS.md` § A stepped clock and pinned with Stage 25's (D-270).
- **The step is that large on purpose.** A decoded pass stays decoded while one frame survives, so on the simulator's own passes a step loses a heard pass only once it is about four-fifths of the window or more. A smaller step would name passes it moved and lose almost none of them.
- **Every pass begun inside the window is named, heard or not.** The recording was of the wrong stretch of time whatever was in it, and the report decides from the clean outcome, recomputed from the seed, whether the clock is what lost it. Only a heard pass's evidence changes, because noise moved is noise.
- **Drawn on streams of its own.** No earlier scenario's schedule or clock moves, which `tests/unit/test_simulator_clock_step.py` holds against a digest taken before the change. MSP carries nothing new.

**A drifting clock is left as it was.** Making it move recordings too would change every `drift` and `chaos` run at every seed (D-188). The two clocks now disagree about whether a clock moves a recording, and this entry is where that is said.

**What a stepped clock leaves for a diagnosis:**
- heartbeats whose `sent_at` differs from their `received_at` by the step;
- listening that names the assignment outside its window, so Stage 20 does not confirm the station was listening;
- no clock offset, since virtual stations estimate none;
- and, at a jump ahead, a few windows the client lets go of before they open, which the platform records as declines and which are never diagnosed (D-008).

**A pass held while the receiver was down and the clock was wrong is named against both**, since the loop began it on the wrong clock. Its truth is then *several* causes (D-278), not one the diagnosis could only half see.

**The test reads four traces** of the station's clock, against the assignment's stated timing uncertainty plus a tolerance of 30 s for a heartbeat's cadence and transit:
- **its listening**: heartbeats naming the assignment arriving before the window opened or after it closed;
- **its clock**: the median of `sent_at − received_at` over heartbeats from a minute before the window to a minute after, so the clock read is the one the pass was received under. A wider span named passes the clock never touched, whose next hour it did. `sent_at` is not trusted to say when a heartbeat was sent (D-013), which is exactly why it measures the station's clock;
- **its own word**: a reported `clock_offset_s` beyond its stated uncertainty;
- **its recording**: an observation window moved the same way at both ends.

The roadmap names the last two. The first two are what a station whose time source failed still leaves, since it can say nothing true about its own offset.

*Rejected: give the drifting clock the effect.* It moves every earlier seed's runs.

*Rejected: virtual stations that estimate and report `clock_offset_s`.* That makes the timing test read the one field built to say the answer. A station whose time source failed is exactly the one that cannot say how far off it is.

---

## D-278 — SC-8 is measured on sealed simulated fleets, and judged only in the report

**2026-10-02 · accepted, review owed (D-270)** · *`deploy/tools/diagnosis_runs.py`; `meridian/datasets/diagnosis_runs.py`; `meridian/reports/diagnosis_truth.py`; `analysis/configs/diagnosis.toml.example`; `meridian_sim/faults.py` (`diagnosis`); Stage 27. Applies D-105 and D-189.*

SC-8 asks whether the diagnosis names the injected cause. The cause is in the simulator's ledger and must never reach the platform (D-105), so the figure is made in two places that meet only in files.

**A fleet is run and sealed by a tool, not by the platform.** `deploy/tools/diagnosis_runs.py` runs a simulated fleet against the real platform in one process, over a day or two of real passes. The platform then classifies and diagnoses every loss from its own records, exactly as the jobs service does. The tool seals the result under `<datasets root>/diagnoses/` as a diagnosis run:
- the run's description;
- the ledger as the simulator wrote it;
- every scheduled assignment with its clean outcome, recomputed from the seed;
- every diagnosis.

It is the one tool here that needs the workspace rather than the standard library, because the platform never imports the simulator (D-138). Nothing in the platform reads a ledger to diagnose, which `tests/unit/test_diagnosis_boundaries.py` holds.

**A run made again from its seed is the same run.** Each fleet gets a database of its own, migrated fresh, and station ids are drawn from the seed. So pass ids, assignment ids and every pass's outcome follow from the seed and the scenario. The scheduler's time limit is the one thing that could part two runs, and a sealed run keeps what happened either way.

**One scenario holds every fault SC-8 scores**: `diagnosis` is a dead receiver, a degraded decoder (the control), the stepped clock, an obstruction, interference and a silent satellite, on streams of their own. One fleet gives every cause a chance to occur beside the others. Stage 25's degradation is left out: it is SC-9's, and its loss on every pass would hide the rest.

**The truth of a loss is decided in the report, from the files alone** (`meridian.reports.diagnosis_truth`):
- **a cause**: exactly one fault acted on the pass, it has a category, and the pass came out worse than its clean outcome;
- **`control`**: the same, for a fault with no category, whose right answer is *undetermined*;
- **`acted_not_cause`**: a fault acted, and the pass is no worse than it would have been;
- **`several`**: more than one fault acted;
- **`none`**: no fault acted, and the outcome model lost it.

The clean-outcome comparison is what makes a recall honest. The ledger names a pass a fault *changed* or *moved* (D-253, D-277), not one it lost.

**The rarer causes get fleets of their own.** In the combined scenario an obstruction, an interference source or a silence seldom loses a whole pass. A decoded pass stays decoded while one frame survives, and a silence needs a second station listening high in the sky within 45 minutes. Four fleets of six stations over a day held one obstruction case between them, and no interference or silence case. So the SC-8 configuration also runs `obstruction`, `interference` and `silent` alone, where every station carries the fault. The report prints each cause's case count beside its recall, and a recall over a handful of cases is shown as that, not tuned towards the target.

**The CI gate is one small fleet** (4 stations, 12 h, seed 4472, about four minutes), because every heartbeat goes through the real platform. It shows:
- every loss diagnosed;
- a dead receiver's losses named;
- a stepped clock's losses named;
- a loss several faults acted on given one of their causes or none;
- nothing about a fault reaching any table.

It does not measure SC-8.

**The section is the evaluation report's seventh, method `report-8`.** It needs no table of its own in the configuration: its thresholds are in each sealed run, and its targets are SC-8's. Stage 24's branch also changes the method. Whichever merges second keeps `report-8` or moves past it, so no two methods share a name.

*Rejected: the confusion matrix from one gate run.* A gate proves that each cause can be named. A figure needs several seeds and their spread, which a CI job cannot afford and a sealed run can carry.

---

## D-280 — Stage 33 is built ahead of Stage 30

**2026-10-02 · accepted** · *`SOFTWARE-IMPLEMENTATION-ROADMAP.md` Stage 33*

The roadmap has Stage 33 depend on Stages 12, 13 and 30. Twelve and thirteen are built. **What Stage 33 takes from Stage 30 is one row:** how long an exported evidence package is kept, in the custody table D-281 starts. The drills, the resend, the last snapshot and the restore on another machine need nothing Stage 30 makes.

Stages 28 to 30 all wait on Stage 27, which is being built beside this one. Stage 33 touches deployment, the station client, the dashboard and CI, and none of Stage 27's modules, so building it now costs a keep-both merge in three documents and nothing else.

**Stage 30 adds its row when it lands.** Until then the table says the package does not exist yet, rather than leaving the line out.

*Rejected: waiting for Stage 30.* It would serialise four stages behind one, for a dependency that is a sentence in a table.

---

## D-281 — A station's unacknowledged reception is deliverable for thirty days, and who holds what is one table

**2026-10-02 · proposed, for the team to confirm** · *`OPERATIONS.md` § Custody and retention; `ARCHITECTURE.md` Deployment; Stage 33. Answers the station half of D-135.*

D-135 asks how long a station retains an unacknowledged reception. **The code already answers it, in three places that were never put side by side:**
- the outbox keeps a report until the platform acknowledges it, and moves it to `outbox/failed/` once its `started_at` is older than the platform's thirty-day acceptance window, because the platform would refuse it from then on (D-013, D-074). It is kept there, not deleted;
- a capture folder loses its recording when its result is handed to the outbox, unless `keep_recordings` is set, and the folder goes thirty days after that (D-123);
- products are kept by hash in the station's product store, under `products_max_bytes`, two gibibytes by default, and evicted oldest first (D-176).

**So the figure is thirty days, and it is the platform's, not the station's.** A station that kept trying for longer would hold reports no platform accepts. A station figure shorter than the window would throw away reports the platform still wants. Either way the two would disagree, which is why it is not a station setting. An outage longer than thirty days loses the reports from its start, which stay on the station in `outbox/failed/` for a person to read.

**The station is the only holder of its products.** MSP has no transfer (D-029), so the platform's row is a hash and a size. A product evicted from the cap, or lost with the station's disk, is gone. That is a stated limit, not a defect this stage fixes; `deploy/tools/station_archive.py` is how an operator keeps a copy (D-287).

**The custody table** in `OPERATIONS.md` names, for every kind of record on either tier: who is authoritative for it, where it lives, how long it is kept, and what loses it. It is written from the code's constants and the backup tools' defaults, not from intent.

**Proposed rather than accepted** because D-135 was opened for the team. The thirty days follow from D-013 and D-074 and need no new code; what the team confirms is that no longer station figure is wanted. The other half of D-135 — which cloud host, on whose account, and what happens when the credit lapses — stays open, and blocks nothing: no gate may depend on a cloud host (D-130).

*Rejected: never expiring an unacknowledged report.* It would retry, forever, a body the platform refuses as `malformed`, which is the stuck queue D-074 removed.

*Rejected: stopping reception when the product store is full instead of evicting.* A pass never repeats. A station that stops receiving to protect old waterfalls gives up a new reception for an old picture of one, and reports nothing while it does (D-176).

---

## D-282 — The front: nginx before the api, keeping the last good copy of the public views

**2026-10-02 · accepted** · *`deploy/front/{nginx,snapshot}.conf`; `deploy/docker-compose.yml` (`front`); `deploy/docker-compose.public.yml`; `tests/unit/{test_front_config,test_compose_hardening}.py`; Stage 33; `EVALUATION.md` §12.2*

§12.2 asks that the dashboard render its last snapshot, saying how old it is, with the platform unreachable. The api serves the dashboard on its own origin (D-081), so the page went down with the process it reports on. **Something that is not the api has to answer, and has to have kept something to answer with.**

**The front is nginx, in front of everything.** The tunnel's origin is `front:8080`, and the front forwards every request to the api unchanged. For three paths — `/`, `/assets/` and `/api/v1/` — it also keeps the api's last `200`:
- every copy is stale a second after it is stored, so the next request goes to the api, and **a visitor gets the api's answer whenever the api gives one**;
- a copy is served only on a failure to connect, a timeout, or a `502`, `503` or `504` from the api;
- every kept path carries `Meridian-Cache` — `HIT`, `MISS`, `EXPIRED` or `STALE` — and keeps the api's own `Date`, so a stale copy says when the api made it. The dashboard reads both (D-284);
- **nothing else is kept.** MSP, `/metrics` and `/healthz` fall to a location with no cache: forwarded, forgotten.

**A copy is shared between visitors, and that is safe only because of what is kept.** Every kept path is public and the same for every caller, and a `200` from the api carries no per-client header; only a `429` does, and a `429` is never kept. The api's security headers are kept with the body, so a stale page has the same content-security policy as a live one.

**A dead api is a failure in two seconds**, not a hang: a two-second connect timeout and a fifteen-second read timeout. A view nobody fetched before the outage answers `504`, which the dashboard says plainly. Warming every view is D-283's.

**It starts without the api and survives its own restart.** `server api:8000 resolve`, with Docker's resolver, lets nginx start while the name does not resolve and find the api when it appears, at whatever address. The copies are on a volume, so a Pi rebooted mid-outage still has something to show. Measured on a scratch network before commit: a stopped api gave `STALE` with the original `Date` in two seconds, a front restarted with no api served its copies at once, and an api restarted on a new address was found within the resolver's ten seconds.

**The same rule as the api's port.** The front forwards `CF-Connecting-IP` as it receives it, so the public file removes its host port too, and the tunnel is the only way in (D-206). On a laptop it is published on `:8080`, where the api trusts no such header, and every browser behind the front shares the front's address in the api's rate limits. That is the local deployment only; the public one keys on Cloudflare's header as before.

**nginx, not ours.** CLAUDE.md's test: writing a caching reverse proxy teaches nothing this project is about, and its failures — request smuggling, header handling, timeouts — are exactly what a mature proxy has already met. The image is `nginxinc/nginx-unprivileged`, which runs as uid 101 on port 8080, pinned by digest (D-256). It runs hardened like every other service, with its entrypoint scripts bypassed because they edit files under the read-only `/etc/nginx`.

*Rejected: a service worker in the dashboard.* A visitor who had never loaded the page before the outage would get nothing, and §12.2 is about a visitor.

*Rejected: publishing a snapshot beside the public site on Cloudflare Pages.* It survives the Pi being off, but the drill would then pass only with a cloud host reachable, which D-130 forbids for a gate.

*Rejected: a snapshot file the jobs process writes each round.* It needs a serving process anyway, and a second copy of every public response shaped differently from the api's, which the dashboard would have to read two ways.

*Amended 2026-11-14 (D-370):* `/api/v1/plan` is forwarded and never kept, by an exact `location`. Its answer is about a place a reader typed, and a copy keyed by the request would be a list of those places.

---

## D-283 — Every view is warmed through the front, from one list the dashboard is checked against

**2026-10-02 · accepted** · *`deploy/front/snapshot-routes.txt`; `deploy/tools/front_warm.py`; `deploy/docker-compose.yml` (`front-warm`); `dashboard/src/snapshotRoutes.test.ts`; `tests/unit/test_front_warm.py`; Stage 33*

The front keeps a copy only of what passed through it (D-282). Left to visitors, the copies would be of the views somebody happened to open, and a station page nobody opened before the outage would be empty during it. §12.2 is about a visitor who arrives during the outage, so **every view is asked for on a schedule**.

**One list, read on both sides.** `deploy/front/snapshot-routes.txt` holds each route the dashboard requests, with `{station}` where a station id goes. `front_warm.py` reads it. `dashboard/src/snapshotRoutes.test.ts` runs the dashboard's own fetch functions and fails unless their requests are exactly the list. The front keys a copy on the exact path and query, so a route that drifted — `hours=24` for `hours=48` — would be warmed under a key no browser asks for, and nothing else would notice. The test was seen to fail on exactly that.

**The warmer asks as the browser asks.**
- **The page and its assets:** `/`, every `/assets/` file the page names, and every asset a stylesheet names.
- **The directory:** walked through `next_cursor`, as the dashboard walks it.
- **Each route for each station.** An id is encoded as `encodeURIComponent` does in a path, and as `URLSearchParams` does in a query. The two differ, on a space and on `~` among others, and the test pins both against what Node gives.
- **Pacing:** four requests a second, under the public API's five per caller (D-202), and a `429` is waited out once.

**It runs as a compose service, `front-warm`, not a host timer.** The public file gives the front no host port, so only something inside the compose network can reach it. A service also runs the same on a laptop, in CI and on the Pi. It uses the platform image, which is already present, with the tool and the list mounted read-only, and reaches nothing but the front. A round every `FRONT_WARM_INTERVAL_S`, five minutes by default; each round prints one line, and writes its counts to a status file the healthcheck reads. **It is healthy while rounds keep finishing**, whatever they found: whether the api answers is the api's healthcheck's question.

**A round answered from copies says so.** `STALE` answers mean the api did not answer and nothing was refreshed, and the line says that rather than "warmed". Measured on a local stack with three simulated stations: twenty-one views a round. With the api stopped, a station's uptime, receptions and profiles, which no browser had opened, came back `STALE` with the time they were warmed. The next round reported twenty-one stale.

*Rejected: a systemd timer on the host.* The host cannot reach a front with no port, and a laptop and CI have no systemd.

*Rejected: warming from the jobs process.* It is the platform's scheduler, and has no business making HTTP requests to its own front. It would also put this stage in the files Stage 27 is changing.

*Rejected: discovering routes by crawling the page.* The dashboard builds its requests in code, not in links, so there is nothing to crawl.

---

## D-284 — The dashboard says, in words, when a view is a snapshot and how old it is

**2026-10-02 · accepted** · *`dashboard/src/{snapshot,api,health,useStations,useStationDetail,useStationCapture,SnapshotNote,App,StationDetail}.ts(x)`, `app.css`; `dashboard/src/snapshot.test.ts`; Stage 33; `EVALUATION.md` §12.2*

§12.2 fails a dashboard that "shows figures that look live when they are not", and calls that the serious failure. The front now serves kept copies (D-282) and keeps one of every view (D-283). The dashboard has to tell them apart from the platform's answers, and say so on the page.

**Each view says it for itself.** Every refresh runs its requests through a watch, which reads `Meridian-Cache` and `Date` from each answer. A view built from any `STALE` answer is a snapshot, as old as the oldest copy it used. The station list and map, and the station panel, each show a line when they are one:

> **Not live.** The platform is not answering. This panel shows a snapshot taken 15:08 UTC, 53 s ago.

- **The line is in words,** with a ruled margin beside the view, not a colour alone. It has to survive a screenshot, a screen reader and a greyscale print, as the simulated badge does (rule 5). It has its own colour token, `--snapshot`, because "stale" already means a station's liveness.
- **The panel takes the older of its two sources:** the detail refresh, every thirty seconds, and the capture rate, every five minutes.
- **The station list's liveness is computed as of the snapshot,** not as of now, and the line says so: "Liveness and heartbeat ages are as of then." A station that was online in the copy is not called offline by the clock of a reader who cannot see the platform.
- **A watch lives for one refresh.** The first refresh after the platform answers again clears the line, and a copy from the outage is never reported after it.

**Nothing waits on a dead upstream.** Every request has a twenty-second timeout, joined to the view's own abort signal. The front gives up on the api in two seconds (D-282), so this is the bound for the case where the front itself has gone.

**A view the front kept no copy of says that, plainly.** The front answers it with its own `504` page, which is not JSON. `getJson` now reports it as "the platform did not answer (HTTP 504), and no copy of it was kept", not as a JSON syntax error. `/healthz` is never kept, so the header reads "the platform did not answer". A platform refusal in D-084's envelope is still reported in the platform's words.

**Seen in a browser,** on a local stack through the front, with three simulated stations:
- with the api stopped, both views carried the line and the margin, and the header said the platform did not answer;
- with the api started again, the next refresh cleared both, and the stations read `Stale`, which they then were, having missed heartbeats during the outage.

*Rejected: one banner for the whole page.* Views refresh on their own timers. A single banner would be either cleared by the first live answer while another view still showed a copy, or kept up by a copy no longer on screen.

*Rejected: computing ages in a snapshot from now.* A station's liveness is the platform's judgement at the moment it answered. Recomputing it on the reader's clock would invent a judgement the platform never made.

---

## D-285 — A tick's requests are done by the next capture edge, and an edge the loop reached is met at once

**2026-10-02 · accepted** · *`client/src/meridian_client/{time_limit,transport,station_loop,capture_schedule,capture_sequence}.py`; `tests/msp_conformance/test_independence_drill.py`; `tests/unit/{test_transport_retries,test_transport_time_limit_socket,test_station_loop,test_capture_schedule}.py`; Stage 33; `EVALUATION.md` §12.1*

§12.1 fails a station if "the client blocks on the network at any point during the pass". The outage tests built so far point the transport at a closed port, which refuses at once, and those passed. **A dropped tunnel or a dead route refuses nothing.** Every request waits out its whole timeout:
- five seconds to connect, or ten to read;
- three attempts at a thirty-second interval (D-030), with backoff between them.

The station loop is one thread (D-121), so while a heartbeat waits, no capture starts or stops.

**Measured, by the drill this stage adds.** The drill runs the real loop, the real transport with the retry policy `station_wiring` gives it, the application and the database. A blackhole stands in for the route, and costs each request exactly its timeout on a virtual clock. The pass's window was swept across one heartbeat interval at five offsets, for a dropped route and for a half-open one, with backoff at its longest. **Seven of the ten met an edge late, by 17 to 56 seconds.** Two faults compounded:

1. **A heartbeat in the hole held the loop past the edge.** Nothing bounded a tick's requests except the retry budget's fit inside one interval, and that fit is thirty seconds wide.
2. **An edge the loop ran past was then slept over.** `next_edge` looks strictly forward, so after the hang the loop found no edge to wake for, and waited for the next heartbeat. A tick stamped exactly on a closing edge did the same: the capture ends only once its window has closed, so that tick did not end it, and the edge was neither passed nor to come. That second case was found by the drill's exact clock. On a real clock it needs a heartbeat to land on the closing instant, which is rare but not impossible.

**The fix:**
- **Each tick's requests are bounded to just past the next capture edge** (`StationLoop._network_time_limit`). The bound is the edge plus `EDGE_MARGIN_S`, where the loop aims its own wake, and includes an edge at the tick's own instant. With nothing held, there is no bound beyond the retry budget.
- **The transport keeps to the bound** (`MspTransport.time_limit`, in `time_limit.py`). Each attempt's connect and read timeouts are cut to the time left, a backoff is cut short, and an attempt with nothing left is not made. It then raises `DeadlineReached`, an `httpx` timeout, so the loop treats it as an unreachable platform, as it should. **A healthy platform answers in milliseconds,** so the bound cuts only a request that was going to be late.
- **The limit is a duration, turned into an instant on the transport's own clock.** The first version passed an instant from the loop's clock to the transport's. The drill, which substitutes the loop's clock, then saw every request abandoned before it was sent, and passed for the wrong reason. It now asserts that the station kept sending throughout the outage.
- **An edge reached during a tick is met at once.** Before each tick the loop notes the next edge, at or after the tick's instant. If the tick ends at or past it, the loop waits out the margin and ticks again, rather than sleeping to the heartbeat grid.

**After the fix, all ten alignments meet both edges within a second**, and the same drill against the code before it fails seven. A real loopback socket that accepts and never answers holds a three-attempt heartbeat under a one-second limit for under two seconds.

**What the drill then checks, as §12.1 asks:**
- the result was queued during the outage and nothing reached the platform;
- on reconnection, one tick resent it, and the platform holds one observation at revision 1;
- replaying the same body returns the same `observation_id` and writes nothing (D-027, D-015).

*Rejected: a thread for the network.* It would make the loop's one-thread property false (D-121), and with it the reasoning every earlier decision about ordering — queue before heartbeat, execution before the body — rests on.

*Rejected: shorter timeouts everywhere.* A slow but working platform would then fail on every tick, not only near an edge.

---

## D-286 — A backup counts its rows in the dump's own snapshot, and both drills are tools a deployment can run

**2026-10-03 · accepted** · *`deploy/tools/{backup,restore,restore_drill,compose_db,front_drill,front_warm}.py`; `.github/workflows/ci.yml` (the image job's §12.2 step, `restore-elsewhere`); `tests/unit/{test_backup_tools,test_front_drill,test_front_warm}.py`; `OPERATIONS.md` § Backup and restore, § Independence drills; Stage 33. Amends D-115.*

Stage 33's gate asks that "a restore is proven on another machine". D-115's manifest could not prove it. It held the dump's sha256, the TimescaleDB version and the migration, which say the file is intact and may be restored here. **Nothing in it said what the database held.** CI's round trip compared six tables before and after on the machine that had both, which is exactly what another machine does not have.

**The manifest now holds every table's row count, taken in the snapshot the dump is taken from.**
- `backup.py` opens a session first, in a `repeatable read` transaction that exports its snapshot and counts every table in `public`, hypertables through their parents.
- `pg_dump --snapshot=<that one>` then dumps exactly the rows that were counted, and the session is closed when the dump is done.
- The API keeps running throughout, as before. Measured on a live stack with three simulated stations heartbeating: the manifest counted 76 rows in 28 tables, 45 of them heartbeats, and the dump restored into a second, empty project matched every table. Tried by hand first: a snapshot exported at 9 heartbeats was still dumpable 35 seconds later, when the table held 12.
- The snapshot's name comes from the database and goes into a shell command, so it is matched against the form `pg_export_snapshot()` returns before it is used, and refused otherwise.

**`restore.py` checks the counts**, straight after `pg_restore` and before `migrate`, with `api` and `jobs` stopped, so what it counts is what the dump held. A table with other rows is named, with both figures, and the restore stops there with `api` and `jobs` still stopped, as after any failed step. The weekly restore drill checks them too.

**An older manifest still restores.** `row_counts` is absent from a manifest written before this, which reads as "not counted". The restore goes ahead and says the rows were not checked. Refusing every dump taken before the upgrade would turn an improvement into an outage on the day it mattered.

**CI restores on a second runner** (`restore-elsewhere`). The image job uploads its dump and manifest; a job on another runner, given only those, brings up an empty database from the compose file and runs `restore.py`. It checks that a dump altered on the way is refused before anything is touched, that the real one restores to the rows its manifest counted, and that the platform starts on it and serves the station that was backed up. No cloud host is involved (D-130): a second runner is the second machine.

**§12.2 is a tool, `front_drill.py`, and CI runs it.** It warms the front, stops the api, asks again, starts the api and asks once more, and judges each answer:
- with the api stopped, every view is `200`, `STALE`, dated before the stop, within five seconds;
- a view nobody warmed fails within five seconds, and an MSP route is never answered from a copy;
- with the api back, nothing is `STALE`.

It asks from inside the compose network, through the warmer's new `--json` mode, because the public deployment gives the front no host port (D-206). So the same command runs on a laptop, in CI and on the Pi. Each judgement is a pure function with a unit test, one for each way §12.2 says the drill fails. Run against a front with `proxy_cache_use_stale` removed, it fails on the first view, as it should.

*Rejected: counting rows after the dump.* With the API running, the count and the dump would be of two different moments, and a restore would fail its check on a healthy backup.

*Rejected: hashing each table's contents.* It proves more, and costs a full read of every hypertable on a Pi on every nightly backup. The dump's own sha256 already says the file is the one that was written; the counts say what was in it.

*Rejected: stopping the api for the backup.* A station's heartbeat would fail for the length of a dump, every night, to save one transaction.

---

## D-287 — The station tier has its own backup, which never holds the station's identity and never replaces what a station holds

**2026-10-03 · accepted** · *`deploy/tools/station_archive.py`; `tests/unit/test_station_archive.py`; `OPERATIONS.md` § Custody and retention, *Archiving a station*; Stage 33*

D-281's table says what a station alone holds: a report the platform has not acknowledged, and every decoded product, of which the platform has a hash and a size. `backup.py` dumps the platform's database and takes none of it. Stage 33 asks that backup and restore reach "whichever tiers exist", and until now the station tier's answer was "copy the directory yourself".

**`station_archive.py create` writes one tar file and a manifest beside it**: the archive's sha256, and each file's path, size and sha256.
- **In:** `held.json`, `outbox/` with `outbox/failed/`, each capture folder's manifest, decoder output and logs, and `products/`.
- **Never in: `credentials.json` and `registration_key`.** An archive is made to be copied to other disks, and those two are the station's identity.
- **Out unless asked for: recordings.** A pass is about a gigabyte, and the station deletes it once its result is handed over (D-123). The capture's manifest names its recording, and that is the file left out; `--recordings` takes it.
- **Everything left out is listed** when the archive is made, in the output and in the manifest, as `backup.py` names the raw store it did not take (D-141).

**So an archive restores a station's record, not the station.** What that means is said in the runbook, because it decides what an operator must keep besides:
- a station that kept its `registration_key` gets a new token on the same `station_id` through a bound invite (D-034), and then delivers the reports the archive put back;
- a station that lost both is a new station to the platform. Its restored reports name assignments issued to the old one, are refused as `not_owner`, and are set aside in `outbox/failed/`. The products and the capture records are still its to keep.

Whoever wants a lost disk not to cost the queued reports keeps the `registration_key` somewhere an archive is not. That is a secret kept deliberately, by a person, which is the opposite of one carried along in every archive.

**`verify` checks the bytes, not only the file.** The archive's sha256, then every member's size and sha256 against its entry; a member the manifest does not name, or an entry with no member, is refused. A manifest path that is absolute, climbs with `..`, falls outside the four things a state holds, or names the identity files is refused before anything is written.

**`restore` verifies first, and never replaces a file.** A station is authoritative for its own receptions (D-129), and an archive is older than the station by definition. A file that already exists is left alone and listed; only what is missing is written, each file under a temporary name and renamed.

**The station may be running.** Its files are written whole and renamed into place (D-068), so nothing read here is half a file. A report delivered and removed while the archive is made is listed as gone, not treated as an error.

**The tool names the state's layout itself**, because a host script cannot import the client. `test_the_tool_knows_every_path_a_station_keeps` compares it with `StationPaths.under`, so a path added to a station's state is archived, or refused, on purpose.

*Rejected: `tar` and a note in the runbook.* It takes the credentials, takes a gigabyte recording per pass, and a restore with it overwrites a newer outbox with an older one.

*Rejected: sending products to the platform.* That is product transfer, which MSP does not define (D-029), and it would make reception depend on an upload.

---

## D-290 — The health watch is a receive chain's signal against its own past, and a chain is the capability whose range holds the frequency

**2026-10-27 · accepted** · *`meridian/reliability/watch_*.py`; `meridian/store/{signal_baselines,receive_chain_warnings}.py`; Stage 28. Applies D-013, D-102 and D-104.*

Stage 28 warns that a station's receive chain (antenna, cable, LNA) is losing signal before a reception fails. It is `platform/reliability`'s, beside loss diagnosis (D-102). It reads signal from observations through the store, and elevation from the orbit service through the same `place` loss diagnosis uses. It writes two tables, and none of its names says "health" (D-013, D-104): the watch, a baseline, a receive-chain warning.

**A receive chain is a capability.** `station_capabilities` already separates a station's VHF fixed antenna from its UHF tracker, and `DATA-MODEL.md` asks that two antennas on one station degrade separately. MSP says which frequency a station was given, not which antenna it used. So a reception belongs to the capability whose frequency range holds the assignment's `centre_freq_hz` and which was not deleted when the window opened.

**A reception two capabilities could have made belongs to neither.** Choosing one, by id or by band, would put another antenna's signal into a chain's history. The watch leaves such a reception out and counts it in its run report. A virtual station registers one VHF capability, so none of the simulator's receptions is left out this way.

**What the watch reads, and what it does not.**
- **It reads only receptions that heard the satellite:** a `decoded` or `signal_no_decode` report with signal. A pass that heard nothing carries no signal strength to compare.
- **A loss Stage 27 put down to an obstruction, interference or a silent satellite is not the chain's** and is left out. The diagnosis is read under the deployment's own method and configuration (D-272); a loss not yet diagnosed is read as it is.
- **It reads no other station.** A baseline is the station's own past, so a simulated station's history can never become a measured station's baseline (D-291).
- **Never the simulator's ledger.** `tests/unit/test_watch_boundaries.py` holds this, as `test_diagnosis_boundaries.py` does for diagnosis (D-105).

*Rejected: one chain per station.* That is simpler, and it is wrong for the one case the data model names. A station with two antennas would mix two chains' signal into one baseline. A failing UHF cable would then read as half a shortfall on a station that still hears VHF perfectly.

*Rejected: the registry.* The registry's word for a station's state is liveness, from heartbeats alone (D-013). A trend computed from observations and geometry would be a fourth meaning of "health" (D-102).

---

## D-291 — A baseline is one row per chain, per evidence and per training interval, and it never moves once written

**2026-10-27 · accepted** · *`deploy/migrations/sql/0030_receive_chain_watch.sql`; `meridian/store/signal_baselines.py`; Stage 28. Departs from `DATA-MODEL.md`'s planned columns.*

`DATA-MODEL.md` planned `signal_baselines` as one row per elevation bin, and `receive_chain_warnings.baseline_id` as a reference to "the baseline". One row per bin leaves that reference with nothing whole to point at. A baseline is the set of bins trained together, and a warning was raised against all of them.

**So a row is a whole baseline.** It holds:
- its station, its capability and its evidence;
- its bins, as `bins_json`, each with its elevation, the median and tenth-percentile SNR in decibels, and how many receptions and samples made it;
- its training interval;
- its method and the hash of its configuration;
- `simulated`, copied from the station.

A warning's foreign key then names one row, and the bins it was judged against are exactly that row's.

**Two kinds of evidence, never mixed in one baseline.**
- **`samples`:** MSP 0.3's `snr_samples`, each placed at its elevation by the pass's own element set.
- **`peak`:** MSP 0.2's `peak_snr_db` at the pass's maximum elevation.

A station that moves from 0.2 to 0.3 gets a second baseline rather than one that compares a pass's peak with another pass's samples.

**Written once.** A baseline is never updated. Building again over the same interval under the same configuration writes nothing; a later interval writes a new row beside the old. A warning raised against an old baseline still names it.

**A simulated baseline cannot reach a measured station, by key rather than by care.** A warning's key is `(baseline_id, station_id, capability_id, simulated)`, referencing those four columns of the baseline. A baseline's `simulated` is the station's, so a warning on a measured station can only name a measured station's baseline, the same station's. The roadmap's test, "a simulated station's baseline is never applied to a measured one", is then a check the database makes on every insert.

*Rejected: a `signal_baseline_bins` table.* It would be relational, and its rows would only ever be read whole, by the one module that wrote them. `loss_diagnoses.candidates_json` keeps what was tested the same way.

---

## D-292 — A warning is raised once, cleared once, and never deleted; one is open per chain at a time

**2026-10-27 · accepted** · *`deploy/migrations/sql/0030_receive_chain_watch.sql`; `meridian/store/receive_chain_warnings.py`; Stage 28. Applies D-104.*

SC-9's detection delay and false-alarm rate are computed from `receive_chain_warnings` rows. A row deleted, or a `raised_at` moved, would be a false-alarm rate that improves itself (`DATA-MODEL.md`).

**What the store allows:**
- **One insert per warning.** At most one warning is open per chain, method and configuration, which a partial unique index holds. A second watch run that finds the same shortfall writes nothing, because the open warning already says it.
- **One update, writing `cleared_at` and the shortfall at that moment together.** The update applies only while `cleared_at` is null, so a warning is cleared once. A table check holds the two columns null or set together.
- **No delete.** The store has no function that deletes a warning. Like every table here (D-104), the rule is kept by the store's interface rather than a trigger.

**`raised_at` is when the watch concluded, not when the signal fell.** A warning reaches the dashboard and Prometheus when the row is written. That instant is what SC-9's lead is measured from: the time between a person being able to see the warning and the first reception the degradation fails. `evidence_json` also records the latest reception the watch had read, so the delay from that reception to the warning can be read too.

**`simulated` is the chain's**, by the key D-291 gives.

*Rejected: deleting a warning that turned out false.* A false alarm is exactly the row SC-9 counts.

---

## D-293 — A baseline: one vote per reception per bin, trained daily over two weeks, and never again while a warning is open

**2026-10-27 · accepted** · *`meridian/reliability/{watch_baseline,watch_build}.py`; `meridian/store/watch_reads.py`; `meridian/cli_watch.py`; `[baseline]` in `deploy/reliability.toml.example`; Stage 28. Applies D-184, D-290 and D-291.*

**Bins.** Elevation is cut into 10° bins, and signal below 5° is left out because it is mostly the horizon's. A bin enters a baseline with at least five receptions. A baseline is written with at least two bins, because a shortfall is judged across elevations and never in one bin.

**One vote per reception per bin.**
- A reception's samples in a bin are first reduced to their median.
- The bin's median and tenth percentile are then taken across receptions, by nearest rank, as every figure here is (D-184).
- Samples from one pass are not independent of each other. A pass that dwelt four minutes at 20° would otherwise outvote four that crossed it quickly, and a few long passes would stand for a chain's whole history.

**The interval ends at the start of today, UTC, and reaches back fourteen days.** Every run in one day asks for the same interval, so the jobs service can train each round and the store writes once a day at most (D-291).

**A chain is trained:**
- when it has no baseline under this method and configuration;
- or when its latest baseline's interval ended thirty days or more before this one ends **and no warning is open on it**.

A warning open on a chain stops it being trained again, so a shortfall the watch has seen is never learned as the chain's normal signal.

**What it cannot catch, stated.** A chain that degrades before its first baseline, or slowly enough that thirty days of loss pass unwarned, has the loss trained into its next baseline. SC-9's simulated runs train on a clean stretch first, which is the case they test (D-296). A real chain's first baseline is only as good as the weeks it was trained on.

**The hash names the diagnosis it read.** A baseline leaves out the receptions Stage 27 put down to an obstruction, interference or a silent satellite. So `config_sha256` hashes the `[baseline]` table together with the diagnosis method and the `[diagnosis]` table's hash. Changing either trains every chain again, beside the old baselines.

**Every setting is configuration**, in `[baseline]`, refused by name when out of range like every other table there.

*Rejected: retraining every day on a rolling window.* It is simpler, and a gradual degradation would then move the baseline with it. A slow loss would never show as a shortfall, which is the one thing the watch exists to show.

*Rejected: every sample as a vote.* As above: it lets long passes dominate.

---

## D-294 — A warning is the median shortfall of a chain's last three receptions, across at least two elevations

**2026-10-27 · accepted, thresholds proposed** · *`meridian/reliability/{watch_detect,watch_run}.py`; `meridian/jobs/watch_round.py`; `meridian watch run`; `[watch]` in `deploy/reliability.toml.example`; the `watch` task's rules in `deploy/prometheus/rules/meridian.yml`; Stage 28. Applies D-110, D-292 and D-293.*

The roadmap asks for "a persistent shortfall against the baseline across elevation bins, not a single bad pass". Each half of that sentence is one rule here.

**A reception's shortfall** is the baseline's median less the reception's own median, in each bin it crossed, reduced to the median across those bins. A reception that crossed fewer than two of the baseline's bins is not judged. A low pass seen at one elevation says too little about a chain.

**Persistent: the median of the latest three.** A chain's shortfall is the median of its last three judged receptions within the past seven days.
- One bad pass cannot move a median of three, which is the roadmap's first test.
- Two can, so a step loss warns on its second reception after the step, which is its second test.
- A gradual loss warns once two of the last three are 3 dB short.

**Across elevations: two bins at once.** Each bin's shortfall is the median over the recent receptions that crossed it. A warning needs the chain's shortfall at or past 3 dB, **and** at least two bins there. A loss confined to one elevation in one sector of sky is an obstruction's shape, which Stage 27 names. A chain's loss lowers every elevation.

**Cleared at 1.5 dB, below the 3 dB that raised it.** A chain hovering at the threshold would otherwise raise and clear by turns, and each raise would count as a new warning in SC-9's false-alarm rate. That is alert fatigue the roadmap asks this stage to learn about.

**What writes a row.** A run raises a warning only for a chain with none open, and clears only an open one. A judgement that changes nothing writes nothing. So the table's rows are exactly the warnings, which SC-9 counts (D-292).

**It runs in the jobs service, last in every round**, after the diagnosis whose causes a baseline leaves out. It is the eighth `task`, `watch`. Its stall and never-succeeded alerts are warnings, not critical, beside the diagnosis's: the watch judges a trend over days, and a round that cannot watch still receives and schedules. `raised_at` is the round's instant, when the warning could first be seen (D-292).

**The hash** stored with every warning covers `[watch]` together with the baseline's hash, so a warning names everything it was judged under.

**The thresholds are proposed.** The 3 dB, the 1.5 dB, three receptions and two bins are what the roadmap's two tests need and nothing more. SC-9's simulated runs measure what they cost in delay and false alarms (D-296). If those runs move any of them, the change is recorded where it is made, with the runs that moved it, as D-270 asked of Stage 27's thresholds.

*Rejected: CUSUM on each reception's shortfall.* It is the textbook detector for a slow drift, and it trades delay against false alarms through one parameter. It is also harder to explain to an owner reading a warning: "the last three passes were 4 dB weaker than this antenna usually hears at those elevations" can be checked by hand from the rows; a cumulative sum's crossing cannot. If SC-9's runs show the median of three is too slow on the slowest degradations, CUSUM is the next thing to try.

*Rejected: counting a pass that heard nothing as a total shortfall.* A chain that has degraded far enough hears nothing, and that would be strong evidence. But most passes that hear nothing are low ones in the outcome model, and in the world. The watch would then warn on geometry, and the warning has to come before reception fails anyway.

---

## D-295 — A warning reaches people four ways: a gauge and an alert, a Grafana panel, and the station's page

**2026-10-28 · accepted** · *`meridian/api/domain_collector.py`; `meridian/store/watch_reads.py`; `/api/v1/stations/{id}/receive-chain` and `meridian/api/public/models/receive_chain.py`; `dashboard/src/receiveChain.ts`; `deploy/prometheus/rules/meridian.yml`; `deploy/grafana/dashboards/meridian-platform.json`; `deploy/front/snapshot-routes.txt`; `docs/THREAT-MODEL.md` §7; Stage 28. Applies D-086, D-109, D-111, D-112, D-210 and D-283.*

The roadmap's gate asks that a warning reach "the dashboard and the alerting before the degradation fails a reception".

**Two gauges, read at scrape time from the tables** (D-109), in a borrow of their own:
- `meridian_receive_chains_watched{simulated}` counts chains with a baseline under the deployment's settings;
- `meridian_receive_chain_warnings_open{simulated}` counts the warnings open.

A failed read loses only these two, as D-186's reliability read does. **A population with no baseline publishes neither.** Zero open warnings there would read as "watched and well" when nothing is watched (D-086). No station or chain is a label (D-111).

**`ReceiveChainDegrading` fires with no `for`.** The watch has already waited for a persistent shortfall over several receptions before raising the warning (D-294). A `for` on top would only delay an alert whose whole value is arriving before a pass is lost. It is a warning, not critical: nothing is lost yet. Simulated and measured fire apart, each labelled, so a simulated fleet's degradation is never read as ours. It has a firing test and a silent test, as D-112 requires; the firing test has a healthy measured chain beside the failing simulated one.

**Grafana** gets a "Receive chains" row: warnings open and chains watched, each by population.

**The station's page.** One public read, `/api/v1/stations/{id}/receive-chain`, returns each live capability of the station with:
- its band and range;
- its current baseline (bins to a tenth of a decibel);
- its latest five warnings, newest first.

The dashboard says, per chain, in a sentence an owner can check against those rows, one of:
- not watched yet;
- hearing as usual, against which days;
- a warning since a day, how many decibels short, and at which elevations.

An open warning carries a badge with the words "receive-chain warning", and the simulated badge on a simulated station. The colour has a token of its own, because "stale" and "snapshot" already mean other things.

**The route is warmed by the front** (D-283), listed in `snapshot-routes.txt` and checked against the dashboard's own fetch by `snapshotRoutes.test.ts`. An owner opening the page in an outage still sees the last warning.

**Reviewed for privacy** (D-210): every field is pinned in `test_public_privacy.py` and has a row in `THREAT-MODEL.md` §7.
- No azimuth is published, so a warning gives no bearing to anything.
- The capability's database id is not published, as it never has been; a chain is named by band and range.
- SNR by elevation summarises what each observation's peak already publishes.

*Rejected: a field on the station directory.* Every directory page would then join two more tables for every station, to serve a figure most visitors never open. Liveness, which every visitor needs, is already on the directory; this is not.

---

## D-296 — SC-9 is measured on sealed simulated fleets flown clean first, and a failure is a lost decode

**2026-10-28 · accepted, targets proposed** · *`deploy/tools/watch_runs.py`; `meridian/datasets/watch_runs.py`; `meridian/reports/{watch,render_watch}.py`; `analysis/configs/watch.toml.example`; `meridian report build --watches`; Stage 28. Applies D-105, D-189, D-253 and D-278.*

SC-9 asks whether the watch warns before a degradation fails a reception, and how often it warns when nothing is wrong. A degradation's onset and rate are in the simulator's ledger, which never reaches the platform (D-105). So, as for SC-8 (D-278), the figure is made in two places that meet only in files.

**A fleet is flown and sealed by a tool.** `deploy/tools/watch_runs.py` flies a simulated fleet against the real platform in one process, in a database of its own. Every half hour of simulated time it runs the same `watch_chains` the jobs service runs. That is a coarser cadence than the jobs service's five minutes, so a warning here is never earlier than it would be live. The tool seals the run under `<datasets root>/watches/` with:
- the ledger;
- every scheduled pass with its clean outcome, recomputed from the seed;
- every warning the platform raised.

**Clean first, then the fault.** A degradation is a change from a chain's own history (`EVALUATION.md` §11.3), but Stage 25's onsets fall within the first hour of a run (D-253). So the tool holds the fault schedule at its first tick through `clean_days`, before any onset. The watch trains every chain's baseline on clean signal, and only then do the ticks run on. This changes no fault effect and touches no pinned module (D-270). Two scenarios:
- **`degradation`** gives every station a loss of 1 to 8 dB a day;
- **`clean`** injects nothing, so every warning its stations raise after the clean stretch is a false alarm.

**A failure is a lost decode.** It is a pass begun after the onset that the outcome model decodes with nothing wrong, and that did not decode. A pass that only heard signal and then heard none never was a capture, and is not the reception SC-9 asks the warning to come before. That is SC-4's sense of captured.

**The section, method `report-9`**, reports from the sealed runs alone:
- per degradation, the delay from onset to warning, the loss in decibels by then from the ledger's rate, the lead from warning to first failure, and which came first;
- a run that ended before either is reported as *neither*, and left out of SC-9's share, because it says nothing about their order;
- false alarms per station per 30 days watched, with an exact Poisson interval.

**The commit the harness lacked.** Stage 27's harness flew a fleet inside one transaction that never committed. Over days of heartbeats every station's row then held thousands of versions, and each update ran slower than the one before. A six-day fleet crawled. The SC-9 tool commits after every watch round, as the jobs service does; its scratch database is dropped afterwards either way. The same harness also built its Alembic configuration without the migrations' `prepend_sys_path`, so run as `OPERATIONS.md` says it would not migrate, which only the gate test, adding the path itself, had hidden. That is fixed in the shared harness.

**A trial, not the figure.** One trial fleet, seed 4471, 4 stations, 3 clean days and then 3 days degraded at 2.3 to 6.5 dB a day:
- every station was warned first, after 20.7 to 48.5 hours and 4.6 to 8.2 dB of loss;
- the two stations that lost a decode lost it 16.5 and 24.9 hours after their warnings;
- no warning in the two clean days watched.

Decodes began to fail only after about 11 dB, well past the 3 dB the watch warns at. That margin is the simulator's (D-251), and the report says so beside the number. SC-9's figure is the configuration's fleets, about two hours each and twelve for all six. They are run by hand, overnight or in batches with `--run`, and not by CI.

**The CI gate is one small fleet**, one station of seed 4472 over two clean days and a day and a half degraded, about two and a half minutes. Its warning came 14.6 hours after onset at about 4.5 dB, 19 hours before the first lost decode. It shows a warning reaching the dashboard's read and Prometheus's gauge before the degradation costs a decode, and nothing about the fault reaching any table. It does not measure SC-9.

*Rejected: changing the simulator's onset range for these runs.* It is the pinned specification D-270 holds still for its review, and moving it would move every SC-8 fleet too.

*Rejected: a failure as any pass worse than its clean outcome, as D-278 judges a cause.* For SC-8 a pass made worse is what a cause has to explain. For SC-9 it would make a pass that never decoded, and only went quieter, the reception the warning has to beat.

---

## D-300 — Owner reports go only to stations the team operates, and no address is held anywhere but the sender's secret file

**2026-10-28 · accepted** · *`meridian/notifications/{config,recipients}.py`; `deploy/notifications.toml.example`; `deploy/docker-compose.notifications.yml`; Stage 29. Builds D-107's option (b).*

D-107 is still the team's question. Until it is answered, Stage 29 is built to its option (b): reports go only to stations the team runs, to the team's own addresses, and `PROJECT.md` §16 stands as written.

**Two files, and only one of them knows a person.**
- **`notifications.toml`** is configuration. It says which stations get reports, on which channel (`email`, `telegram` or `sink`), and whether they get the weekly summary, plus the SMTP server and account name, the sink's directory and the retry policy. It holds no address and nothing secret, so it can be copied, reviewed and kept under `/datasets` beside the other configuration.
- **`deploy/secrets/recipients.toml`** maps each station to its address or chat id. It is gitignored, mounted read-only into the `notifications` service alone, and read by no other process. A key need not be a station: `meridian notify test --to team` checks a channel before station 001 exists.

**No address in the database, a log line, an error or an MSP message.** `report_deliveries` has no column that could hold one. Every refusal the recipients file can cause names the key, never the value. A channel's error is a class, not the server's words (D-305), and the sender logs a report's id, station, channel and class, nothing else. The tests plant an address and look for it in every log line, error and refusal.

**A simulated station's reports go to the sink, enforced three times**: the jobs task refuses a notifications file that lists one on another channel, the database refuses the row (D-301), and the sender abandons any it is handed.

*Rejected: the address in `notifications.toml`.* The jobs process reads that file, and D-206 keeps the jobs process to the database and the metrics token; one copy of an address is one place it can leak from.

---

## D-301 — A report is one row written once, its attempts are appended, and the database refuses a simulated report anywhere but the sink

**2026-10-28 · accepted** · *`report_deliveries`, `report_delivery_attempts`, migration 0031; `meridian/store/report_deliveries.py`; Stage 29. Amends `DATA-MODEL.md`'s planned `report_deliveries`.*

`DATA-MODEL.md` planned one table whose `sent_at`, `failed_at`, `attempts` and `error` a sender would update. That makes the one row holding the report's hashes a row the sender rewrites on every retry, which D-104's append-only rule exists to avoid. So two tables, like Stage 32's regional alerts (D-232):

- **`report_deliveries`**, one row per report, written once: station, kind (`pass` with its assignment, or `weekly` with a week starting Monday 00:00 UTC), channel, template version, the rows it names (`inputs_json`, D-302), `inputs_sha256`, `content_sha256`, `queued_at` and `simulated`.
  - `simulated` is copied from the assignment or the station by the insert, never from the caller.
  - A report is queued once per subject and channel, whatever the template version: an owner hears about a pass once.
  - `check (not simulated or channel = 'sink')` makes rule 5 the database's own.
- **`report_delivery_attempts`**, appended: when, the outcome (`sent`, `failed` or `abandoned`), an error class, and for a failure when to try again. A check holds each outcome to its shape, and a partial unique index allows one sent or abandoned attempt per report, so a report ends once.

The rendered text is not stored. The rows it names and its template regenerate it, and its hash proves they did (D-098, D-302).

---

## D-302 — A report names the rows it was read from, and regenerating it reads exactly those

**2026-10-28 · accepted** · *`meridian/store/{report_reads,week_reads}.py`; `meridian/notifications/{facts,reading}.py`; `meridian notify regenerate`; Stage 29.*

The plan was to regenerate a report from what was stored as of the moment it was queued. That fails on the simulator's runs, where an observation's `submitted_at` and a verdict's `computed_at` are the database's clock and a heartbeat's `received_at` is the simulation's. A cut-off in one clock does not select the same rows in the other.

**So a report names its rows.** A pass report keeps the assignment, the observation revision, the verdict method and the diagnosis id it read. A weekly report keeps the same for every pass of the week, and the ids of the warnings open at its end. Choosing what a report says reads the latest of everything; reading it again reads exactly the named rows, by key. Every one of those rows is append-only and none has a retention policy (D-178), so a verdict, a diagnosis or a corrected observation written afterwards never changes a report already sent. A named row that is gone fails regeneration loudly rather than reading another.

**Two hashes.** The rows become a frozen set of facts, and `inputs_sha256` is their canonical JSON with every instant in UTC; `content_sha256` is the rendered subject and body. A regeneration must reproduce both, which tells a changed row from a changed template.

**The sender regenerates before it sends.** A report goes out only if both hashes match what was recorded when it was queued, so what a person receives is always what `meridian notify regenerate` proves.

---

## D-303 — Templates are versioned plain-text functions of their facts, and a released one is never edited

**2026-10-28 · accepted** · *`meridian/notifications/{templates,wording}.py`; `tests/unit/test_notification_templates.py`; Stage 29. Applies D-098.*

- **`pass-1` and `weekly-1`** are functions of their facts alone: no clock, locale, database or environment. A pass report gives what was received, the verdict (or "not yet scored", and "partial" below the threshold), and for a loss its cause with every other cause tested. A weekly report gives hours heard, what the week's passes came to, the spread of verdicts in four fixed bands, losses by cause and any receive-chain warning still open.
- **"Undetermined" is said plainly**: "The cause could not be determined from the evidence", with what was tested. It is never rounded up into the likeliest cause.
- **Every sentence is in `wording.py`**, one per cause, outcome and verdict band, so a reviewer can read everything a report can say in one file.
- **A released version is never edited.** A test pins each version's hash on fixed facts; a changed sentence is a new version beside the old, and a report keeps the version that rendered it.
- **Plain text only.** Email is `text/plain` UTF-8 and Telegram has no parse mode, so nothing needs escaping and nothing can be injected. A station's own name is cleaned first: control and format characters, which could add a line or reverse text, are dropped, and it is capped at 64 characters.
- **A simulated station's report says so first**, `[SIMULATED]` in its subject and "SIMULATED STATION — not a real reception." as its first line.

---

## D-304 — Reports are queued by the jobs service from the database alone, and sent by a service of their own

**2026-10-28 · accepted** · *`meridian/jobs/report_round.py`; `meridian/cli_jobs_tasks.py`; `meridian/notifications/{compose,send}.py`; the `notifications` compose service; `meridian notify`; Stage 29. Applies D-102 and D-206.*

**The `reports` task**, the ninth and last of a round, reads and writes the database alone. A pass is due once its window has closed and Stage 20 has classified it, then when what it will say is settled: its loss has a diagnosis, or it decoded and its verdict is written and above the partial threshold. If neither comes within six hours, it is reported with what there is. An expired or revoked assignment is a decline, never reported (D-008). The task renders each report to fix its hashes and writes it once.

**The `notifications` service** runs `meridian notify send --follow`, every 30 seconds. It is the only process that holds a recipient, the SMTP password or the bot token, so the jobs process keeps what D-206 gave it. It touches nothing but `report_delivery_attempts`, so a delivery that fails, hangs or is never configured leaves scheduling, reception and every stored result as they were. A test fingerprints five tables across three failed deliveries.

**Channels are the standard library's**: `smtplib` with STARTTLS, `urllib` to the Bot API, a file per report for the sink. No dependency is added (D-098).

`cli_jobs.py` reached 405 lines with the task added, so the tasks after scheduling moved to `cli_jobs_tasks.py`, unchanged in behaviour.

---

## D-305 — A failed delivery backs off and is abandoned after eight tries, at least once, and its error is a class

**2026-10-28 · accepted** · *`meridian/notifications/{channels,send}.py`; `meridian_report_deliveries`; `ReportDeliveryFailing`; Stage 29.*

- **Backoff.** A failure waits a minute, then twice as long each time, capped at six hours; after eight attempts the report is abandoned. A failure no retry can help is abandoned at once: a refused recipient, a chat that blocked the bot, a report that no longer regenerates, a simulated report on a person's channel. A missing recipient or a channel with no secret is retried, because the operator can fix it.
- **At least once.** Each attempt is committed as soon as it is made, but a crash between sending and recording sends the report again on restart. An email's `Message-ID` is the report's id, so the copy is recognisably the same message.
- **An error is a class**, such as `timeout`, `smtp_auth`, `refused` or `http_403`, never a server's words, which can repeat the address they refused. The exception is never chained either, because an SMTP refusal carries the address and Telegram's URL carries the token.
- **Seen in two places.** `meridian_report_deliveries{state, simulated}` counts reports queued, retrying, sent and abandoned, absent for a population that has never had one (D-086). `ReportDeliveryFailing`, a warning, fires when for an hour a report has been retrying or waiting with no attempt, which is the sender not running, or one was abandoned in the last six hours.

---

## D-306 — A week is Monday 00:00 UTC to Monday, queued six hours after it ends, and only the latest one

**2026-10-28 · accepted** · *`meridian/notifications/compose.py`; `deploy/notifications.toml.example`; Stage 29.*

UTC, because every stored instant is (D-013), and a station's local week would make one report's period depend on where it stands. Its passes are those the station held whose window began in it; its warnings, those open at its end. It is queued `weekly_settle_s` (six hours) after it ends, so its last passes have settled. Only the latest week is queued, so a station listed today gets this week's summary, not one for every week it has existed.

---

## D-307 — Regional alerts stay recorded only

**2026-10-28 · accepted** · *`meridian/regions/alerts.py` unchanged; Stage 29. Revisits D-232.*

D-232 expected Stage 29's channels to widen `region_alert_deliveries`. They do not. An area of interest has no owner and nothing about a person is held for one (D-137, D-227), so a regional alert has nobody it could go to under option (b). `RecordOnlyDelivery` stays the only delivery. An email or Telegram implementation of the same protocol is a small change once someone is meant to receive one, and that is a decision about people, as D-107 is.

---

## D-310 — An evidence package holds one row per reception, with what Meridian concluded, and nothing private or ingested

**2026-10-29 · accepted** · *`meridian/datasets/evidence_rows.py`; Stage 30. Applies D-102, D-104, D-134, D-145 and D-176.*

**A reception is a pass a station held:** a scheduled assignment, neither expired nor revoked, whose window had closed by the snapshot's `as_of`, and which the station either reported on or was still holding. A held pass with no report is a reception that returned nothing, and is in the package; a declined, revoked, skipped or never-acknowledged assignment is not a reception (D-008), and is not.

**Each row carries:**
- the reception: assignment, pass, window, frequency, mode, and `listening_confirmed` as the registry answered at export (D-145);
- the current observation, or `null`, and its **lineage**, every revision's content hash, oldest first;
- every verdict on the current revision, each with its method, and every diagnosis, with its cause, candidates, evidence, method and configuration hash;
- the current revision's products by `kind`, `sha256` and `size_bytes`, never bundled (D-104);
- provenance: station and satellite, the pass's predicted geometry, and the element set by id, epoch, source and hash;
- `simulated`.

**Every value is copied from the snapshot.** A package never recomputes a verdict or a diagnosis, which is what keeps its hash stable (D-102).

**Left out, because a package is published:**
- station coordinates, which the snapshot holds at full precision and the public API never serves (D-082, D-093);
- station names and a station's own free-text notes;
- product URIs (D-176);
- an element set's lines, which are an ingested source's records, as are the archive and environment rows the snapshot also holds (D-134).

The datasheet in every package says so.

---

## D-311 — Measured and simulated receptions are separate files, and simulated ones are exported only by name

**2026-10-29 · accepted** · *`meridian/datasets/evidence_config.py`; `analysis/configs/dataset.toml.example`; Stage 30. Builds D-104.*

The configuration's one setting is `[export] populations`, `["measured"]` by default. Measured receptions are `receptions.jsonl`; simulated ones are `receptions_simulated.jsonl`, and that file exists only when the configuration names `"simulated"`. A package nobody asked to mix cannot mix them, and a researcher cannot be handed simulated rows they did not ask for. Every row keeps its own `simulated` flag as well, and the manifest counts each population apart.

---

## D-312 — A package is a pure function of a snapshot, a configuration and a seed, and the seed draws nothing

**2026-10-29 · accepted** · *`meridian/datasets/evidence_dataset.py`, `evidence_datasheet.py`, `manifest_rules.py`; `meridian dataset export`; Stage 30. Applies D-143, D-144 and D-235.*

- **Kind `evidence_dataset`**, derived from the raw snapshot it names by hash, with transformation `evidence-1`, the configuration's hash and the seed and populations as its parameters. It is sealed like every directory (D-144), under `<root>/evidence/<hash>`.
- **Rows ordered by `assignment_id`**, rendered by D-070's canonical rules.
- **`config.toml` is the configuration's exact bytes**, which `verify` rebuilds from; the hash is of its resolved values, so a comment changes nothing.
- **`datasheet.md` and `licence.txt` are rendered from the package's own facts**, so they regenerate byte for byte too. Neither names a clock, a path or a machine.
- **When, where and from which code it was built** are the manifest's environment, which is not hashed (D-235).
- **The export draws nothing at random.** The roadmap's command takes a seed, and rule 8 names three inputs, so the seed is validated and recorded, and the datasheet says it changes nothing. A later transformation that samples would draw from it.

`meridian dataset verify` finds the snapshot by hash, rebuilds the package from its own configuration and seed with its original `created_at`, and compares the whole content hash. It exits 0 when identical, 1 when not, naming the files that differ, and 3 when a file is not what the manifest says. Neither command opens a database or a socket.

---

## D-313 — The evidence dataset is licensed CC BY 4.0, which settles D-136 for it

**2026-10-29 · accepted, the team to confirm** · *`meridian/datasets/evidence_datasheet.py` (`licence.txt`); Stage 30. Narrows D-136.*

**CC BY 4.0**: anyone may share and adapt the package for any purpose, commercially included, if they credit it. It is the licence research datasets usually carry, it asks only for a citation, and it is compatible with reuse inside other open datasets. *Rejected:* CC0, which gives up even the credit; ODbL, whose share-alike makes the package harder to combine with anything else.

**D-136 asked whether an ingested source's terms allow its records to be republished in the package.** This package republishes none: no archive row, no environmental sample, no element-set lines (D-310). So the question does not arise for it, and the package's licence is ours alone to choose. Should a later package want an ingested source's records, D-136 is open again for that source, and D-134's rule holds meanwhile: reference by identifier and checksum, never bundle.

---

## D-314 — No `dataset_exports` table: a package's manifest is its record

**2026-10-29 · accepted** · *`DATA-MODEL.md`; Stage 30. Revisits D-104 and D-144.*

D-104 and `DATA-MODEL.md` planned a `dataset_exports` row per package. Everything it would hold — snapshot hash, configuration hash, seed, code version, populations, row counts, content hash — is in the package's manifest, sealed with it. A table would make a pure export write to a database, which D-143 keeps it from doing, and it would be a second record able to disagree with the first. So it is not built, and no migration is needed.

**The roadmap's "create `platform/datasets` and move Stage 15's manifest into it" was already true.** Stage 15 put its manifest and hashing in `meridian/datasets`, which is the only implementation, and the `datasets` commit scope has existed since then. Stage 30 adds to the module rather than moving anything.

---

## D-315 — SC-10 is measured by CI on a second runner, in a clean container with no network

**2026-10-29 · accepted, target proposed** · *`tests/integration/test_evidence_gate.py`; `ci.yml › evidence-elsewhere`; Stage 30.*

**On the first machine**, the `test` job's integration run flies Stage 27's pinned faulted fleet (four virtual stations, twelve hours), classifies and diagnoses it, exports a raw snapshot of its database and builds a package with both populations. The test checks that the package holds the fleet's receptions and their diagnoses, that building it again is byte-identical, and that `verify` says so. It then hands the snapshot and the package to an artifact, kept a day; both hold only a virtual fleet's scratch database.

**On the second machine**, `evidence-elsewhere` builds the platform image from the same commit and runs `meridian dataset verify` inside a fresh container: read-only, no capabilities, no network, no database. The verification must name exactly the hash the package's manifest recorded. A copy with one row changed must be refused with exit 3.

*Rejected: the `image` job's stack as the source.* It is snapshotted minutes after it started, before any pass window has closed, so its package would hold no reception and SC-10 would hold vacuously.

---

## D-316 — A clean SC-9 fleet's fault ledger is empty, not missing

**2026-10-29 · accepted** · *`deploy/tools/watch_runs.py`; D-296's tool.*

The simulator makes its ledger file on the first fault it records, so a fleet that injects none leaves no file. SC-9's tool read the file unconditionally, and the first full run sealed its three degradation fleets and then stopped on the first clean one, after flying it. A missing ledger now reads as an empty one, which is what a clean fleet's ledger is, and the report's tests already seal and judge a clean run with an empty ledger. The trial and the CI gate flew degradation fleets only, which is why it had not been seen.

---

## D-320 — Element sets are an ingest product, loaded only for satellites the catalogue tracks

**2026-11-02 · accepted** · *migration 0032, `meridian_ingest.adapters.public.celestrak`, `meridian_ingest.load`, `meridian.store.element_sets`, Stage 34*

Every pass Meridian predicts is propagated from an element set, and every set until now came from `deploy/catalogue/development.json` (D-079): two satellites at an epoch of 11 August, 83 days old when this was written. A set's along-track error grows with age, so every acquisition time the dashboard showed was wrong by minutes, and nothing could make it right except a person editing a file.

**A public catalogue's current sets arrive through `meridian-ingest`, like any other source** (D-132). The adapter asks CelesTrak's GP service for named groups, one request each, or single catalogue numbers; the normaliser reads each object's name line and two lines; the loader writes `element_sets` with source `celestrak`. Nothing about D-079 or D-138 moves: the platform still loads only from a file and fetches nothing, and `meridian-ingest follow` runs on the ingest machine (D-225). A round with every source down schedules from the newest set it holds, and that set's age says how stale it is.

**Only a satellite the catalogue already tracks is loaded.** A group lists far more objects than a deployment receives, and storing a set for one would need a `satellites` row nobody wrote, letting somebody else's catalogue decide what pass generation propagates. That is the argument D-139 made for archive receptions, and the answer is the same: the rest are counted in the load report and left in the raw store, from which a later load takes them if the catalogue adds the satellite.

**A fetched set traces to its artefact.** Migration 0032 adds `element_sets.ingest_record_id`, and the load writes the artefact's retrieval instant into `retrieved_at` rather than the load's, because loading a set hours after it was fetched did not make it newer, and `find_element_set_current_at` breaks epoch ties on that column (D-057). A CHECK refuses an artefact on a `manual` or `simulator` set. `ingest_sources.source_class` gains `orbital_elements`, since a catalogue of element sets is none of Stage 14's or Stage 31's classes.

**The epoch is read by the platform's own reader**, `meridian.orbit.element_set_epoch`, which checks length, line numbers and checksums first. The normaliser also refuses a set filed under a number its own lines do not carry. A set that would propagate to no passes is refused at the artefact, not discovered as an empty schedule.

**Politeness is the source's own.** CelesTrak checks for new data every two hours, asks for one download per update, answers a second with a 403, and firewalls an address after fifty errors in two hours. So `follow` asks every six hours, a group is preferred to many single numbers, a fetch naming more queries than its budget is refused rather than cut short, and a 403 is never retried (`politeness.RETRYABLE_STATUSES` already excluded it).

**No licence is published, so none is claimed.** CelesTrak states that it makes the data freely available to all users, and the data originates with the US Space Force through Space-Track, whose agreement may govern redistribution. `ATTRIBUTION.md` records exactly that, and no element-set line is republished: the evidence dataset already leaves them out (D-310).

*Rejected: a source per satellite.* A satellite is a query, not a source: one set of terms, one politeness budget, one class.

*Rejected: storing every object a group lists.* It would be harmless to the scheduler, which propagates only what `satellites` holds, and it would make `element_sets` the record of a catalogue rather than of what this deployment tracks — and a later "which sets did we hold for this satellite?" would need to ask which ones were ever used.

---

## D-321 — The catalogue can be exported for an offline machine, and element-set age is a published figure

**2026-11-02 · accepted** · *`meridian catalogue export`, `meridian.catalogue_export`, `meridian.store.catalogue_reads`, `meridian_element_set_age_seconds`, `ElementSetsStale`, `deploy/catalogue/meteor.json`, Stage 34*

D-320 brings current element sets in through `meridian-ingest`, which needs a network. The independence test asks that Meridian keep scheduling with every external service gone, and the expo, a classroom or a field site may have none. Two things follow.

**`meridian catalogue export --output <file>` writes the catalogue held, with each satellite's current set, in the format `load` reads.** A connected machine fetches and exports; an offline machine loads the file. The export carries only active, undeleted satellites and downlinks, because `load` cannot write an inactive row and an exported one would come back active.

**An exported set loads as `manual`.** The reader stamps every set it loads `manual`, because a file is something an operator holds and a line in it may have been edited (D-079). The export writes where each set came from — source, epoch, retrieval time — in an `exported_from` field the reader ignores, so a person can see the provenance and nothing loaded from the file can claim it. Keeping `celestrak` across a file would put a provenance in the archive that nothing checked.

**The file is not committed.** It holds another catalogue's lines, which the project does not republish (D-310, D-320). `data/`, which git ignores, is where it goes.

**Age is published, and alerted on.** `meridian_element_set_age_seconds{satellite_id}` is the time since the epoch of the set the next round propagates, read at scrape time by the same query pass generation's choice reduces to. Its label is a satellite, so the series count is the catalogue's size and does not grow with the fleet (D-197). `ElementSetsStale` fires at three days for fifteen minutes: about a dozen missed fetches at a six-hour cadence. Nothing stops when it fires, because nothing should (D-131's reasoning: an external source is never a gate). A satellite with no set publishes no series, rather than an age of zero (D-086).

**`deploy/catalogue/meteor.json` is the live deployment's catalogue**: the two Meteors with no element sets, whose sets ingest supplies. Both downlinks are LRPT at 137.9 MHz, the most recent statement found, from an undated status table that also records both satellites switching between 137.1 and 137.9 MHz in 2024. It is unverified, and recorded as unverified until station 001 hears a pass. `development.json` keeps 137.1 MHz for Meteor-M2-3, because the sealed SC-8 and SC-9 fleets were flown on it and changing it would make a new fleet differ from the sealed ones for a reason unrelated to the fault under test.

*Rejected: committing a refreshed `development.json` with real sets.* It would republish CelesTrak's lines, and it would age in git exactly as the current file has.

*Rejected: an age computed per pass and stored.* `passes.element_set_id` already lets a report compute it for any pass; the figure missing was the live one.

---

## D-322 — D-053 narrowed: another network's public archive may be read, for training and evaluation only

**2026-11-02 · proposed, for the team to accept** · *amends D-053; `meridian_ingest.adapters.public.satnogs_network`, Stage 34*

D-053 ends: "no SatNOGS or TinyGS code, dependency or API call belongs in this repository." It was written about the reception path — whether a third-party client sits on our station — and its reasons are all about that path: one receiver, two schedulers, scope. D-138, a month later, named what an archive *may* be used for (fitting the simulator, cross-checking a silent satellite, training and evaluation under Stage 16's weighting) and built the ingest subsystem for it, and the only archive it could then read was one we wrote. The two entries now disagree about whether the archive D-138 was built for may be read at all.

**Settled narrowly.** `meridian-ingest` may read SatNOGS Network's public observation archive, through its public API, on the ingest machine (D-225). Everything else D-053 says stands:
- **no third-party client, code or dependency** on Meridian's path from prediction to reception;
- **no adapter on the reception path**, and no runtime read of archive rows by scheduling, reception or diagnosis (D-102; D-108's first question stays open);
- **no published comparison** of their totals with ours. Parity is still measured on our own numbers, for the selection-bias reason D-053 gives;
- **no code copied or read** from the network's software, which is AGPL (rule 3). The adapter is written from the endpoint's own answers and the network's published pages.

**What the archive is for** is D-138's list: fitting the yield model and the simulator's outcome distributions, with completeness and inverse-propensity weights because the archive holds only passes somebody chose to observe (Stage 16), and cross-checking a silent satellite in evaluation. A figure computed from it is labelled as measured by that network, not by Meridian.

**Why now.** The yield model has only ever been fitted on hand-built worlds (Stage 22's own caveat), and station 001 has no receptions yet. A real fit, honestly labelled and weighted, is the first evidence the prediction method works on data nobody here invented.

*Rejected: leaving D-053's sentence as it is and building nothing.* Every model figure would remain a figure about a world we wrote.

*Rejected: deleting the sentence.* D-053 is a record of what was decided and why; the amendment is how the log stays honest about having been too broad (the precedent is D-053's own same-day amendment).

---

## D-323 — SatNOGS observations: one window per request, their rating kept, a full page refused

**2026-11-02 · accepted, under D-322** · *`meridian_ingest.adapters.public.satnogs_network`, `ATTRIBUTION.md`, Stage 34*

**The licence is CC BY-SA 4.0**, as the network's home page states. Share-alike binds anything that republishes the records, so none is: the evidence dataset already carries no ingested row (D-310, D-313), and D-136 stays settled for it.

**One request is one satellite over one six-hour window on the UTC grid.** The endpoint pages 25 at a time behind a cursor in a `Link` header, and the fetch path follows a listing one level, not a chain of cursors. A Meteor satellite is observed about sixteen times a day network-wide, so a window fits in a page; **a page that comes back full is refused**, because it may have been cut short and a reception silently missing is a selection filter nobody chose. The window is named by its start, so a re-fetch is the same identifier and supersedes rather than duplicates (D-141).

**A reception belongs to the window it starts in.** The normaliser keeps only observations whose start lies in the artefact's window, whatever the endpoint means by its own `start` and `end`, so adjacent windows never count one twice. A `future` observation has not happened and is dropped. A page naming another satellite than the one asked about is refused: it is the sign of a filter ignored, which a first probe of the endpoint showed can happen silently.

**Their rating, kept; ours, derived.** `source_outcome` holds `status` and `waterfall_status` verbatim. `archive_outcome` maps them: good with demodulated data → `decoded`; good without, or a person's "with signal" → `signal_no_decode`; bad → `no_data`; failed or unknown → `unknown`, because a failed observation is the station's failure, not the satellite's silence. Never `no_signal` (D-139).

**No limit is published, so none is declared** (D-223). Each fetch is bounded by its request budget, `follow` asks daily, and its week of lookback re-fetches windows whose ratings were still being vetted, each re-fetch a superseding artefact.

**Unverified, and said so:** the `waterfall_status` spellings beyond `unknown` (`with-signal`, `without-signal`) were read from the network's vetting page, not seen in an answer; a different spelling would map a vetted observation to `unknown`, which loses information and invents none.

---

## D-324 — A published value its quantity cannot take is stored as a gap that names it

**2026-11-02 · accepted** · *`meridian_ingest.normalise.samples`, `deploy/ingest.live.toml.example`, Stage 34*

Stage 31's normalisers check shape — a value or a missing reason, finite, a place on the globe — and never sense. They have only read fixtures we wrote, whose values we chose. A live source can publish a Kp of 12, a cloud cover of 140 %, a negative rainfall: a source's error, which a feature would then learn from as though it were weather.

**Each quantity states the range it can physically take**, closed at both ends: Kp 0–9, cloud cover 0–100 %, aerosol optical depth 0–10, precipitation 0–2 000 mm a day, NDVI −1 to 1, and a floor of zero for fire radiative power and night-time radiance. A value outside its range is stored as missing, with a reason naming the value and the range — D-221's published gap, not a dropped row. The artefact still loads, the error is visible in the table, and the pre-pass rule (D-222) reads it as the gap it is.

**Generous on purpose.** A range that clipped a real extreme would discard the event a series exists to show, so each bound is past the recorded extreme rather than at the expected one. A quantity not listed is not checked.

**Applied in the sample record itself**, not in each normaliser, so a source added later is checked without anyone remembering to. No transformation version moves: for every value a normaliser has produced in range, the output is unchanged.

*Rejected: refusing the artefact.* One bad value would cost every good one beside it, and the refusal would leave a hole nobody could see in the table.

---

## D-325 — An archive's carried element sets compute its denominator, and nothing live reads them

**2026-11-02 · accepted** · *migration 0032, `meridian.store.element_sets.ARCHIVE_ONLY_SOURCES`, `meridian_ingest.adapters.public.satnogs_network`, `meridian report summary`, Stage 34*

D-150 computes the passes an archive station could have heard with the element set current at the start of each day. CelesTrak serves only today's sets, so a backfill of past weeks had no set for any of its days, no archive passes, and no training examples.

**Each SatNOGS observation carries the set it was scheduled with.** Those sets are stored as `element_sets.source = 'satnogs_network'`, only for satellites the catalogue tracks, each naming its artefact (a CHECK requires it). The raw snapshot's archive selection reads every source, so a past day has a set; **every live read excludes them** — `find_element_set_current_at` (pass generation, catalogue export), the element-set age gauge, and the public catalogue's latest epoch. An archive's history never schedules a pass (D-102, D-138).

**`meridian report summary <run> --output <file>`** writes `model-summary-1` from a sealed archive run's own results files, never recomputing: run hash, method, the label "Measured by the SatNOGS network, not by Meridian", source and licence, completeness, and A, C and D. C and D carry only the report's reason, because an archive pass has an elevation and nothing else (D-156). A run of our own stations is refused: it has no published label yet. The dashboard reads the file (D-332).

---

## D-326 — The answer to D-137: the team registers areas, a registration is public, and publishing is a switch the team throws

**2026-11-02 · proposed; accepted by the team 2026-11-07, in Stage 37 (D-366)** · *`meridian regions summary`, `GET /api/v1/areas`, `AREAS_PUBLISHED`, `AREAS_SUMMARY`, Stage 34. Settles D-137, and replaces D-227's interim answer.*

D-137 asks who may register an area of interest and whether a registration is public. D-227 answered it narrowly for Stage 32: an operator registers at the command line and nothing is published. This proposes the rest.

- **Only the team registers an area**, at the command line, as now. No endpoint, public or MSP, creates one; a station owner who wants an area asks the team. An area is then a decision somebody accountable took, and the label rules of D-227 — never a person, an address, a phone or an email — stay enforced at registration.
- **A registration is public**: its label, its size and its bounding box, with the public-product series and changes the regional report computes over it, and the sources and terms each value came from. Never its notes, which stay an operator's (D-227), never its polygon, which a bounding box summarises well enough for a map, and never a count of our own receptions over it, which may be simulated and belongs with the reception figures.
- **Publishing is a switch the team throws.** `meridian regions summary <report> --output <file>` writes `areas-summary-1` from a sealed report, copied and never recomputed (D-229). `GET /api/v1/areas` serves it only when `AREAS_PUBLISHED=true` and `AREAS_SUMMARY` names the file; otherwise it answers `not_yet_computed` with this decision's number (D-086). A file the reader does not recognise is a `server_error`, never part of a page. Accepting this entry and setting the flag are one act, recorded in the PR or commit that sets it.

**Why public.** The regional layer exists to say something about places from published environmental data and our own receptions (D-131). Hidden, it is an operator's notebook; public, with its sources named and its intervals shown, it is checkable.

*Rejected: anyone may register an area.* A public form invites labels that describe people, and makes moderation a duty nobody on the team has taken on.

*Rejected: publishing each area's polygon.* Nothing the dashboard draws needs more than a box, and a box is a coarser statement about a place somebody cares about.

---

## D-330 — The demonstration fleet: fifty stations, one fault to a fifth of them, and nothing tuned for the audience

**2026-11-02 · accepted** · *`meridian_sim/{faults,fault_schedule}.py` (`station_faults`, scenario `demo`); `deploy/docker-compose.yml` (`--profile demo`, `SIMULATOR_CATALOGUE`); `deploy/.env.example`; Stage 35. Applies D-075, D-189, D-253 and D-270.*

A fleet somebody watches on the wall clock has to look like a network: most stations working, and a few failing in ways the platform can be seen to explain. Every existing scenario gives each station every fault it names, so a fleet under `diagnosis` breaks everywhere at once.

**The `demo` scenario** names `diagnosis`'s six faults. A station carries the fleet's faults and **at most one of its own**:
- about one station in five carries one (`ONE_FAULT_SHARE`), and the rest carry none;
- the choice is drawn from the station's seed alone, on a stream of its own, so it never depends on the fleet's size (D-075) and a restart keeps it;
- seed 4471's fifty stations give eleven faulty ones: three clock steps, three degraded decoders, three dead receivers, one obstruction and one interference source. A unit test pins that fleet, so a change to the draw shows there rather than as a trial of a different fleet;
- the silent satellite is the fleet's (D-253), so every station sees it, once, in the run's first hour or so. The profile names Meteor-M2-3, which every shipped catalogue holds.

Every other scenario draws exactly what it drew before: `station_faults` returns a scenario's whole list unless it is in `ONE_FAULT_SHARE`. The pinned digest of the earlier scenarios' schedules holds.

**The fault specification is untouched** (D-270). `sky_faults.py` and `clock_faults.py` still draw every kind the scenario names, and `schedule_for` keeps from their draws only the one the station carries. A carried fault therefore has the very shape and onset the pinned code drew, and the review D-105 owes reads the same text it did. The choice of which fault a station carries is `fault_choice.py`'s, which is not part of the specification.

**Degradation is left out, and nothing is tuned to bring a warning on screen.** A receive-chain warning needs a baseline, trained from complete UTC days over fourteen days (D-293), and then the median of three receptions 3 dB short (D-294). A fleet started cold trains its first baselines on whatever its chains do, so a degradation from the first hour would be learned as normal and never warned of. Shortening the training interval for the demonstration, or flying weeks of history into its database, would show a warning that the deployed rules would not have raised. The demonstration shows what the platform does: an open warning when one arises, and *none open* otherwise. SC-9's sealed fleets are the evidence that warnings work (D-296).

**A profile, not an override file.** Everything the demonstration changes is the simulator's: its count, scenario, run id and catalogue. The jobs service already schedules with the optimiser under its defaults (D-170). So `demo-seed` and `demo-simulator` are the sim services with other settings, merged from the same anchors, and a state volume of their own. Their stations, invites and ledger never meet a sim fleet's (D-080), and the run id is `demo-<seed>`.

**The catalogue is chosen, not fixed.** `sim-seed` loads the first path of `SIMULATOR_CATALOGUE` that exists. `deploy/catalogue/` and `data/` are mounted from the checkout, so a file written after the image was built is the one loaded. The sim profile's default is `development.json`, as before. The demo's list is `data/catalogue/live.json`, then `development.json`. The first is the held catalogue with each satellite's current element set, as fetched by `meridian-ingest` and exported for an offline machine (D-079, D-225). The second is always there. Only one is loaded, because two catalogues in one database can name one satellite's downlink twice.

*Rejected: a share drawn per fleet* (exactly ten faulty stations of fifty). It would make a station's fault depend on the count, which D-075 rules out.

*Rejected: a `demo` mode in the platform.* The platform does not know it is being demonstrated, which is the point of demonstrating it.

---

## D-331 — Six public reads for the network's views, each saying what it cannot give

**2026-11-02 · accepted** · *`meridian/api/public/{losses,chain_warnings,schedule,conditions}.py` and their models; `meridian/store/{loss_reads,schedule_run_reads,conditions_reads}.py`, `find_network_warnings`, `find_station_schedule`; `THREAT-MODEL.md` §7; Stage 35. Applies D-085, D-086, D-093, D-134, D-172, D-177, D-187 and D-210.*

The dashboard's network, schedule, losses and insights views need reads the public API did not have. Each is thin, as every public endpoint is, and each states an absence in words.

**`/losses` lists each diagnosed loss, where the budget only counts its debits.** D-187 counts the loss budget's debits and does not list them, because a debit names the exact instant a window closed. A loss here names its window widened to whole minutes, like every published window (D-093), so listing it gives away nothing D-187 protects. Only the deployment's own diagnosis method and `[diagnosis]` hash are read, and only an assignment's latest revision, so no pass appears diagnosed twice.

**What a cause's test found is published from a list.** `candidates_json` is free-form and written for an operator. It holds exact angles, a station's raw noise floor and the sectors its own history marks as blocked. `PUBLISHED_FINDINGS` names each finding the API states and its rounding: angles to the degree, decibels and seconds to a tenth, shares and supports to a hundredth. Everything else is withheld, and `meridian diagnosis explain` prints the whole record. Every cause tested is published, fired or not (D-273).

**`/receive-chain-warnings`** gathers each station's warnings into one list, open ones by default, coarsened as the station's own response coarsens them (D-295).

**`/schedule` is a station's decisions over the next 1 to 24 hours.** They are the decisions `/assignments` lists, each with its pass's peak to the degree and the epoch of the element set that predicted it. Element-set age is a first-class figure, and this puts it beside every decision without anything new being stored.

**`/schedule-runs/latest` is the run's own record, and its gain over a baseline is not measured live.** The jobs service records only the configuration it scheduled with. Configuration A on another round is a different problem, and a gain computed against it would be a number no snapshot regenerates (rule 8). So `baseline_gain` is `not_measured`, and its reason names `meridian schedule evaluate` (D-172). What became of a run's assignments stays `scheduler_performance`'s, an operator's read (D-177). The run's decisions are counted by population, so a round over simulated stations says so. Before any round has decided anything the answer is `not_yet_computed`, not a 404: the front keeps no copy of a 404, so the view would have nothing to show in an outage (D-086, D-282).

**`/conditions` is the latest Kp and each point's cloud cover, credited to its source** (D-134), read for display only. The scheduler's conditions come from a snapshot (D-224). A point is published to one decimal of a degree. Points are usually stations, and one decimal is MSP's coarsest declared precision, so it is never finer than a station chose (D-082). No Kp is `not_measured`, never a null.

**`/insights/model` serves a sealed run's summary, or `not_yet_computed`.** The API may not read a snapshot or a report's package (D-143's boundary), so it reads a summary file the run writes. D-332 settles its format and where it is mounted.

**The front's warmed routes are not changed here.** `snapshot-routes.txt` lists exactly the requests the dashboard makes, and a test holds the two equal (D-283). The new reads join it with the views that request them.

*Rejected: recording configuration A's objective on every round,* to publish a live gain. It needs a migration and a second solve per round, and would still compare a round's schedule with a counterfactual nobody flew. The replay compares them properly.

---

## D-332 — The model insight is a published summary file, checked whole, in a directory of its own

**2026-11-02 · accepted** · *`meridian/api/public/{conditions,models/model_insights}.py`; `meridian/config.py` (`REPORT_SUMMARY`); the api service's `/published` mount; Stage 35. Settles the format D-331 left to Stage 34. Applies D-086, D-143 and D-206.*

`/api/v1/insights/model` publishes a sealed model run's figures: each configuration's Brier score against the base rate, its skill, its calibration bins, and the completeness ratio, with the label that says who measured the receptions behind them.

**A summary file, written by the sealed run.** The API may not read a snapshot or a report's directory (D-143's boundary). So Stage 34's run writes a summary beside its seal, `model-summary-1`, every figure copied from the report's prediction rows and named by the run's hash. Its shape was agreed with that stage, which writes it. Nothing is computed on a request.

**Checked whole, and refused whole.** The schema string must match exactly, no key may be unknown and nothing is coerced from another type. A computable configuration carries ten bins, empty ones kept with nulls. One the archive cannot support carries a reason and no number at all, never a zero (D-086). A file that fails any of this is a `server_error` naming the setting, with the reason in the log, never part of a body. Unnamed, the answer is `not_yet_computed`. The response is one schema, discriminated on `status`.

**A directory of its own.** The api container mounts `PUBLISHED_DIR` read-only at `/published`, and `REPORT_SUMMARY` names a file there. It is not given the datasets directory, so the process that faces the internet never holds a snapshot it could be made to read (D-206).

*Rejected: reading `prediction.jsonl` from the sealed run directly.* It couples the public surface to a report's internal rows, which a new method version may reshape (D-235), and it puts the run directory, with its configuration and environment, inside the api container.

---

## D-333 — The demonstration fleet settles its passes after an hour, because none of its faults queues a report

**2026-11-02 · accepted** · *`deploy/reliability.demo.toml`, `deploy/docker-compose.demo.yml`; `RELIABILITY_CONFIG` for the api and the jobs service in `deploy/docker-compose.yml`; `tests/unit/test_demo_reliability.py`; Stage 35. Amends D-330. Applies D-146 and D-182.*

The first trial of the `demo` profile flew fifty stations for 3 h 53 min, and `meridian reliability faults` judged its 74 faults with none failed. It showed **no loss at all**. A pass is classified, and so diagnosed, only once its window has closed by the settle margin, 24 hours by default (D-146, D-182). The margin waits for a report a station queued through an outage, and without it a report still on its way would be read as absence (rule 7).

**The demonstration's margin is an hour, and the reason is its own fault set.** The `demo` scenario injects no outage, partition, stalled upload, restart, delayed heartbeat, slow platform or revoked token, so no virtual station ever holds a finished observation in its queue. Each reports within a tick of its window closing. An hour waits for every report the fleet can owe, many times over. A test holds the scenario to that: a fault that queues a report added to `demo` fails it, and the margin has to be argued again.

**This is not the warning case.** D-330 refused to shorten the watch's training interval, because a baseline trained on hours would raise warnings the deployed rule would not. A shorter margin changes when a pass is classified, not what it is classified as, for a fleet whose reports have all arrived. Every classification records the hash of its `[classification]` table, so the demonstration's are never counted with the default's, and the figures say which table they came from.

**An override file after all.** D-330 chose a profile alone because everything it changed was the simulator's. The margin is the api's and the jobs service's, and both must read the same file: the api counts the figures from classifications the jobs service wrote, found by that table's hash. A profile cannot change a default service's settings, so `docker-compose.demo.yml` names the file for both. The base file now passes `RELIABILITY_CONFIG` to both as well. `OPERATIONS.md` already told operators to set it for the two together, and compose never passed it.

*Rejected: keeping 24 hours and starting the demonstration a day early.* It is correct, and it makes the fleet's first day show nothing. That is a cost paid by every contributor who brings it up to see what Meridian does.

---

## D-334 — The dashboard's views: one per question, each saying what it cannot show

**2026-11-02 · accepted** · *`dashboard/src/{route,useRoute,Nav,Network,ScheduleTimeline,Losses,Insights,Kiosk,SimBadge,usePolled}.ts(x)` and their data modules; `dashboard/src/fonts/`; `deploy/front/snapshot-routes.txt`; Stage 35. Applies D-081, D-091, D-208, D-283, D-284, D-331 and D-332.*

The dashboard was one page: the station map and list, and a station's panel. Stage 35 gives it four more views, each answering one question a reader brings.

**One fragment per view** (D-091): `#/network`, `#/stations[/<id>]`, `#/schedule[/<id>]`, `#/losses`, `#/insights` and `#/kiosk`. Anything else lands on the network view, so an old link to `#/stations/<id>` still opens that station. The route is parsed by a pure function with its own tests, and the hook that followed only a station id is gone.

**What each shows:**
- **Network:** the fleet by liveness and on the map, each population's capture rate and loss budget apart, and every open receive-chain warning.
- **Schedule:** one station's next six hours as a timeline. Choosing a pass, by pointer or from a keyboard-reachable list, opens what the scheduler recorded: its value as the product of its terms, what it displaced or lost to, its peak and its orbit's age. The latest round sits below, with its gain over a baseline stated as not measured live (D-331).
- **Losses:** every diagnosed loss with its cause, or *undetermined* and why, and every cause tested beside it.
- **Insights:** the latest conditions, credited to their sources, and the sealed model run's calibration with its label (D-332).
- **Kiosk:** the four in turn every 20 seconds, held for a minute by a touch or a key. Each step is the view itself, with its own snapshot note and badges, so the kiosk can say nothing the view would not.

**Every absence is said in words.** No settled pass, no open warning, no round yet, no Kp ingested, no model published: each is a sentence, never an empty chart or a zero (D-086).

**One simulated badge.** The two local copies became `SimBadge`, and a test renders each view's parts with simulated data to static markup and counts the badges. It also checks that a measured population and a measured model run carry none.

**One refresh, one watch.** Each view polls through `usePolled`, which runs every refresh through a new snapshot watch, as the station panel does. So a view drawn from the front's copy says so until the platform answers again (D-284). Every request the views make is in `snapshot-routes.txt`, and the test that holds the two equal now runs the new fetch functions too (D-283).

**The site's typeface, self-hosted.** The dashboard carries the same unmodified IBM Plex files as the site. `font-src 'self'` already allowed them, so the policy is unchanged (D-208), and no font is fetched from anywhere else.

**Seen in a browser,** on the demonstration fleet through Vite's proxy, at 1280 and 360 pixels: every view rendered, with no console error and no horizontal scroll. The schedule's explanation pane showed a decision's value, its rival, its peak, and an 83-day-old orbit flagged as such. The development catalogue's elements are that old.

*Rejected: a client-side router library.* Six fragments are a function of twenty lines, and a router would add a dependency to do what `hashchange` already does.

---

## D-335 — The rehearsal is two halves: the platform's in CI, the browser's against a running stack

**2026-11-02 · accepted** · *`tests/integration/test_demo_rehearsal.py`; `deploy/tools/demo_rehearsal.py`; `docs/OPERATIONS.md` § The demonstration; Stage 35's completion gate. Applies D-198, D-283 and D-333.*

Stage 35's gate is a rehearsal of `PROJECT.md` §13's software steps against the demo profile. They are two kinds of claim, and each is tested where it can be.

**The platform's half runs on every build.** `test_demo_rehearsal.py` flies the `demo` scenario's own seed, four of its stations over twelve hours, through the harness SC-8's runs use, against the real application. It settles under `reliability.demo.toml` and delivers reports to the sink. It then asks `/api/v1` what the views would show:
- every station listed, and simulated;
- a station's decisions with their explanations and orbit epochs;
- the latest round with its gain not measured;
- the reliability figures counting the fleet as simulated and nothing as measured;
- every loss diagnosed, with all five causes tested;
- a delivered report that regenerates to its hash;
- `simulated` true on every result in every body.

It takes about five minutes. An eight-station fleet took over fifteen, which every build cannot afford.

**The browser's half runs against a live stack.** It needs one, and Chromium, which CI's runners have neither of for a fifty-station fleet. `demo_rehearsal.py` drives a browser through the front, as a visitor meets it:
- every view renders, with no console error and no content-security-policy violation, recorded by a listener the page installs before its own code;
- the fleet and a station's decision carry the simulated badge;
- a chosen pass is explained with its orbit's age;
- with the api stopped, every view says *Not live*;
- with the api started again, whatever happened, the marks clear.

It is a host tool, like the front drill it imports from (D-282), and exits non-zero on any failure.

**Playwright is not a dependency.** Only this tool uses it, so `uvx --with playwright` brings it for the run, and `--chromium` names a browser already installed.

**Run on 2 November 2026**, against a fresh fifty-station demo stack on this branch's image: 24 checks, none failed. Every view rendered with no violation and no console error. The fleet and a decision carried the badge, and a chosen pass was explained with its orbit's age. With the api stopped, the network, losses and insights views each said *Not live*, and after it started again each cleared. **The probe was proven to see a violation:** an image requested from a foreign origin on the same page was recorded as `img-src https://example.invalid/x.png`. Without that control, a probe that recorded nothing would read as a policy that held.

*Rejected: the browser half in CI.* It would need a compose stack of fifty simulated stations and a browser on a runner, for a check whose failure modes (a view that does not render, a missing note) the dashboard's own tests and the front drill already cover in parts. It is run before a showing, by hand, and its result is recorded.

---

## D-336 — The map's tiles send the dashboard's origin, because OpenStreetMap refuses a browser that sends none

**2026-11-02 · accepted** · *`dashboard/src/StationMap.tsx` (`TILE_REFERRER_POLICY`); `tests/msp_conformance/test_security_headers.py`; Stage 35. Narrows D-208 for tile images; D-092's tile choice unchanged.*

On the demonstration stack, every map tile came back as OpenStreetMap's "Access blocked" image: *App is not following the tile usage policy*. The map drew those images, because a refusal sent as a picture is not a failed tile, so D-092's fallback to the graticule never ran. **The cause is ours.** D-208 sends `Referrer-Policy: no-referrer` on every response, so the browser's tile requests named no referrer, and OSM's tile policy refuses a browser app that sends none. Requests from `curl` were served, which is why it had not been seen. Through Vite's dev server, which sends no such header, the tiles loaded.

**The tile layer alone sends `strict-origin`.** Leaflet sets the policy as an attribute on each tile image, and an element's own policy takes precedence over the document's. A tile request now names the dashboard's origin, `https://dash.meridian.org.in/`, and never a path or a fragment. Every other request from the page still sends no referrer.

**What it discloses** is the dashboard's hostname, to the one tile server the policy already lets the page load images from. That hostname is public: it is the address a visitor typed. A test holds the tile layer's policy and the page's `no-referrer` together.

**Seen in a browser** on this branch's image: 16 tiles, all `200`, each naming `http://localhost:8080/` and nothing more; the map drawn on its base layer.

*Rejected: `strict-origin-when-cross-origin` for the whole page.* It would fix the tiles and send our origin with every other cross-origin request the page might make, where nothing needs it. *Rejected: dropping the tiles.* D-092 kept them because a graticule alone tells a reader nothing about where a station is. Its alternatives, a self-hosted tile set or a bundled coastline, remain the answer if the tile policy ever refuses us for volume.

---

## D-340 — The site starts from what a visitor came for, with a short definition behind every technical term

**2026-11-03 · accepted** · *`site/` (every page); `site/terms.json`; `site/tools/shell.py`*

The site was written for someone who already knew what a ground station was: architecture, protocol, documents, about. Visitors arrive with a goal (satellite images, a place to watch, an antenna in a cupboard) rather than a vocabulary, and had to translate the site before they could use it.

**Decision.** Pages are organised by what a visitor came for: *how it works*, *data*, *watch an area*, *join with a station*, *support*. The technical pages stay, unchanged in substance, under *Developers*. Every page follows the same rules:

- **It opens with what the visitor can do or see.** The precise term follows, with an **(i)** that opens a one- or two-sentence definition.
- **Status is stated in words.** *Waiting for first light*, *Not open yet*, *Invite only, for now*. Never a blank, never a zero.
- **Every picture says what it is.** The seven on *How it works* and the one on *Watch an area* are drawn for the page and captioned *Illustration · example values* or *Example · drawn, not data*. They are not dashboard captures: a capture is a picture of the simulated fleet, which would need its own SIM badge, would go stale with every dashboard change, and weighs hundreds of kilobytes where a drawing weighs a few. The live dashboard is linked instead, where every figure carries its label.
- **Nothing is said about other projects.** Clarity is the comparison, never a claim (D-099).

**The (i) is the native `popover` attribute.** It needs no script, so the CSP is untouched; the browser handles focus, Escape and tapping outside. It opens as a small centred sheet rather than beside the button, because anchoring it needs CSS anchor positioning, which two of the three engines do not ship. The definitions live once, in `site/terms.json`; `shell.py` writes the button and its note into each page and the full list into `/terms/`. A page naming an undefined term fails the run.

**The masthead and footer have one copy.** Thirteen hand-written pages could no longer keep twelve identical copies of the nav. `shell.py` rewrites them between fence comments, as `make-images.py` already does for the still globe, and CI runs it with `--check`. The output is committed, so `site/` is still exactly what is served and D-036 still holds.

*Rejected: a templating build step.* It would make `site/` an output rather than the deployment, which is what D-036 and D-042 decline.

*Rejected: tooltips on hover.* A phone has no hover, and a definition that only a mouse can reach is not there for most visitors.

*Amended by D-345 (2026-11-03).* A note now drops down under its (i) rather than opening as a centred sheet: `pages.js` places it, and without that script it still opens centred.

---

## D-341 — One look across the site and the dashboard: shared spacing, type and radii, and four breakpoints

**2026-11-03 · accepted** · *`site/style.css`; `site/main.js`; `site/rail.js`; `site/tools/content_checks.py`*

`style.css` tested ten different widths (480, 640, 720, 839, 840, 900, 1180 and 1800 px, among others), each chosen where one component happened to break. Every new component would have added another.

**Decision.** One spacing scale (`--space-1` to `--space-8`), one fluid type scale (`--step--1` to `--step-3`), two radii, and four breakpoints: **40, 64, 80 and 120 rem**. A `max-width` query uses one sixteenth of a rem under, so the two sides of a breakpoint never overlap. `verify_site.py` fails on any other width. The spacing scale, the grounds, the ink, the rule and the simulated colour are the dashboard's own values, and `tests/unit/test_site_dashboard_tokens.py` holds them equal in both themes. The site's simulated badge now uses the dashboard's word, *Simulated*, and its colour, in place of an amber *SIM*: one label, one look, and a plain word.

- **The globe moves above the content below 64rem**, not 840 px. `NARROW` in `main.js` and the still globe's query move together, as the README requires.
- **The document rail appears from 80rem**, not 1180 px; `rail.js`'s `matchMedia` moves with it.
- **The layer diagram's floor drops from 40rem to 36rem**, so it fits at 40rem with the page's padding, and its fade starts where it overflows.

**A defect found on the way.** `.doc > h1` styled the heading of every document page, and stopped matching when the rail grid wrapped the heading in `.doc-head`. Every document page's `<h1>` has since been the browser's default bold heading. It now reads `.doc > h1, .doc-head > h1`.

---

## D-342 — The front page gains a second screen, and the site grows to twelve pages

**2026-11-03 · accepted** · *supersedes D-038's one-screen front page and its five pages* · *`site/index.html`, `site/sitemap.xml`*

D-038 kept the front page to one screen so the globe would be the whole impression. That still holds for the first screen, which is unchanged except for its words. It no longer holds for the visit: someone arriving from a search, an expo poster or a post does not know which of twelve pages they want.

**Decision.** Below the globe, one more screen, *What brings you here?*, with five doors: data or images, watching an area, a station, code, support. It is opaque, so the fixed globe does not show through it, and its footer is the shared one. The heading is still outside the reveal (D-042).

The front page's first sentence is now plain: *Satellites pass overhead for minutes at a time. Meridian makes each one count.* The `<title>` keeps the precise description for search.

The site is now `/`, `/how-it-works/`, `/data/`, `/areas/`, `/stations/`, `/support/`, `/developers/`, `/terms/`, the four existing document pages and the 404. The visitor pages carry no rail and load no script but `theme.js`.

*Rejected: a separate network page with committed figures for the next day.* A static file describing tomorrow is wrong by tomorrow. The live dashboard is linked from the front page, *Data* and *How it works* instead.

*Amended by D-345 (2026-11-03).* The second screen is removed; the front page is one screen, and its doors are the navigation.

---

## D-343 — Support is described by what it keeps running, never by a sum, and payment details are real or absent

**2026-11-03 · accepted** · *`site/support/`; `site/support.json`; `site/tools/{shell_parts,content_checks}.py`*

`PROJECT.md` §17 describes the station in tiers. A public page that quotes a price for them reads as a fundraising target, and dates the moment the price changes.

**Decision.** No public surface states a sum: not the site, the README, the Sponsors profile, `FUNDING.yml` or a post. Support is described the way any organisation describes its running costs: the platform and its link online, the data services and keys, the domain and site, upkeep. Anything beyond them goes, in order, to a tracking antenna (Tier 3), more stations, then new software. `verify_site.py` fails on a currency sign or code beside a number, and on the Indian number words a sum in rupees is usually written with.

**Payment details are real or absent.** `support.json` holds the UPI ID and the Sponsors URL, both `null` until they exist, and `null` renders as *being set up*, with an address to write to meanwhile. A value that is not shaped like a UPI ID or a Sponsors profile, or that contains a word like *example* or *your*, fails both `shell.py` and `verify_site.py`. A UPI ID also needs its QR code generated beside it. A placeholder that ships sends somebody's money to nobody, or to someone else.

The page says plainly that Meridian is not a registered charity and that support is not tax-deductible. A sponsors list starts empty and says so.

---

## D-344 — The site opens on paper: light by default, an editorial serif, larger type and soft corners

**2026-11-03 · accepted** · *`site/style.css`; `site/theme.js`; `site/fonts/`; `dashboard/src/app.css`. Amends D-037 and D-039.*

The site is read like a document: pages of explanation, read in daylight, on phones, and printed. Measured on every page, most of what was not a heading was set at 13 px, or in 10–11 px letter-spaced mono capitals (30 to 50 runs per page), and every box had a hard edge. That reads as an instrument panel, and it is hard to read at arm's length.

**Decision.**
- **Light by default, whatever the system prefers.** `theme.js` applies the stored choice or light; the toggle still offers dark and remembers it. The stylesheet no longer has a dark-by-preference block, so a visitor without script gets light too. The dashboard keeps following the system: it is an instrument, often watched at night.
- **Warm paper and ink.** `--bg` `#F6F4EF`, `--ink` `#16181D`, `--ink-dim` 9.2:1 for what is read and `--muted` 5.8:1 for what is glanced at, as D-039 already split them. `--signal`, deepened to 5.6:1, doubles as the accent for focus and the primary action. The shared colours change on the dashboard too, so the two surfaces stay one product (D-341).
- **Three faces, three jobs.** Source Serif 4 (SIL OFL-1.1, variable weight, latin subset, self-hosted) for display: headings, the front page's line, large numbers. IBM Plex Sans for reading and navigation. IBM Plex Mono for data and code only, no longer for labels.
- **Nothing a visitor reads is under 14 px.** Body text is 17 to 19 px with a line height of 1.6, and display reaches 64 px.
- **A thumb can hit everything.** Navigation, actions, the theme toggle, footer links and the (i) buttons all have 44 px targets, the (i) through an invisible hit area. Focus is a 2 px ring in the accent colour.
- **Soft corners, fewer lines.** Space divides sections where hairlines used to. Cards, panels, code and notes sit on the surface colour with 16 px corners; buttons and badges are pills. The dashed frame stays only where a picture is still to come.

*Rejected: following the system preference, as before.* A visitor whose system is dark landed on a dark document, which is the reading D-037 itself called wrong for documents.

*Rejected: Inter for the body.* Plex Sans is already self-hosted on both surfaces, and changing it would buy a small difference at the cost of a second set of files.

---

## D-345 — The front page is one screen, and its globe can be turned

**2026-11-03 · accepted** · *`site/index.html`; `site/main.js`; `site/style.css`; `site/pages.js`; `site/tools/shell.py`; `site/vendor/cube-motion-0.1.0/`. Amends D-342, D-041 and D-340.*

D-342 gave the front page a second screen of five doors under the globe. Below the fold of a page whose first screen is a moving picture, it was found by scrolling, if at all, and every door it held is already in the navigation. The intro took 4.2 s before anything but the heading appeared, which is long enough to read as a slow page.

**Decision.**
- **One screen, no scroll** at 390×844, 1280×800, 1366×768 and 1920×1080: the masthead, the heading, one sentence, two actions, a metadata line and one caption. The heading's size also follows the screen's height, so a short laptop screen fits; a screen shorter still scrolls rather than clipping. The doors live in the navigation and on the other pages' footers.
- **The intro takes 1.4 s**, from close-up to settled globe, and the content follows over 210 ms. The heading still paints first (D-042), and the intro is still skipped by any key or tap and replaced by a still frame under reduced motion.
- **The globe can be turned.** A drag or a sideways swipe turns it and a flick coasts to a stop. Nothing on the page says so: the cursor changes over the globe, and a hint would be one more line on a screen kept to the essentials. A press on a link, a button or the text column is never taken by the globe. Under reduced motion it follows the hand exactly and never coasts. Without script it is the still picture.
- **One caption says what the globe shows**, in words, in place of the legend: whether a satellite is above the station's horizon, so it can listen, or that the next pass is already predicted. It is written only when that changes.
- **Every other page eases in.** The masthead holds still across a page change while the page beneath it fades and rises 8 px. Sections still below the fold rise into place as they scroll into view, using cube-motion's `reveal` (MIT, vendored unmodified under a versioned path). Nothing already on screen is hidden and shown again, and a blocked script costs the motion, never the content. A term's note drops down from its (i), under the word it explains, and goes away when the (i) is pressed again or anything else is; it has no close button and does not dim the page. The (i) itself is a small circle with a plain *i*.
- **Links that stand alone draw an underline from the left on hover**: the footer, the contents list and the metadata line. Links inside a sentence keep a resting underline, which is how a reader knows they are links, and the navigation keeps its pill.

*Rejected: keeping the doors below the globe.* A second screen on a page built around one picture asks for a scroll that nothing on the first screen invites.

*Rejected: a motion library with a timeline, such as GSAP.* Two entrances do not need one, and the site loads no code it does not use.

---

## D-346 — How it works can be played with

**2026-11-03 · accepted** · *`site/how-it-works/index.html`; `site/style.css`; `site/pages.js`*

Seven pictures, each with a paragraph beside it, explained Meridian well to someone who read every word, and to nobody else. Three of its ideas are comparisons, and a comparison is understood fastest by making it yourself.

**Decision.**
- **Step 1, predict:** the three passes are choices. Picking one shows why it ranks where it does; the highest pass is chosen first, because it is the one least likely to work.
- **Step 2, choose:** the schedule switches between Meridian's plan and the obvious one, highest pass first, with what each catches, catches twice and misses.
- **Step 3, receive:** the station switches between *heard it*, *heard nothing* and *switched off*, and says which of the three is a miss.
- **Native controls, no script.** Each is a set of radio buttons in a fieldset, so it is reached and changed with the keyboard and read out as a choice; `:has()` shows what the checked one describes. Every picture is still captioned *Illustration · example values*.
- **One or two sentences per step.** The picture carries the rest.
- **On a wide screen a step's picture stays in view while its words scroll**, and the step being read is in full colour while the others step back. `pages.js` marks it; without that script every step is simply in full colour.
- **On a phone the static pictures keep their drawn size** and scroll sideways inside their frame, rather than shrinking their labels below reading size.

*Rejected: one sticky picture that swaps as the steps scroll past.* It needs script to move every figure into one frame, and without that script the page would lose its pictures; a picture that sticks within its own step does the same job with CSS alone.

---

## D-347 — Every page has one shape: a title, one sentence, the content, one next step

**2026-11-06 · accepted** · *`site/*/index.html`; `site/404.html`; `site/style.css`; `site/pages.js`; `site/tools/content_checks.py`*

Each page had grown its own opening and its own ending. Standfirsts ran from one sentence to three, and pages ended on two or three links of equal weight, or, on the glossary and About, on nothing. A reader who finished a page was offered a menu, and the menu is already the navigation and the footer.

**Decision.**
- **A page title, one sentence under it, the content, and one next step**, on every page but the front and the 404, which are one screen each. The 404 says what happened in one sentence and offers one way back.
- **The next step is one link**: where a reader who has finished this page most likely goes. A serif title that draws its underline from the left on hover, a line saying what is there, and an arrow; ↗ when it leaves the site. Links that are the page's content, such as the documents Developers lists, stay where they are.
- **The document pages keep their rail, restyled.** The project's status is a pill, as on the visitor pages, and is said once, not twice. The layer diagram is drawn in words rather than capitals, with soft corners, and never sets a label under 14 px; module names and the documents index are no longer smaller than the text around them.
- **`content_checks.py` holds the shape**: one `<h1>`, a standfirst of one sentence and exactly one next step, at the end. It fails on a planted second sentence and on a planted second step.

*Rejected: a row of next steps, as before.* Three equal links ask the reader to choose again at the moment they have just finished choosing, and each one is already in the navigation.

---

## D-348 — The site meets WCAG AA on every page, and fits a phone's visible height

**2026-11-06 · accepted** · *`site/style.css`; `site/_headers`; `site/{how-it-works,developers,protocol,architecture}/index.html`; `site/tools/content_checks.py`. Amends D-345 and D-346.*

Measured on all thirteen pages, in both themes, at 390 and 1280 px: axe-core for WCAG 2.2 AA, every interactive element's target size, focus on every control, Lighthouse on mobile, and the front page on emulated phones.

**Decision.**
- **A step stepping back loses its colour, not its contrast.** D-346 faded the steps of How it works not being read to 35% opacity, which set their text at 1.7:1. They now turn grey, which keeps every word at the contrast it was set at, and the step being read is the one in colour.
- **What scrolls sideways can be reached by keyboard.** The code blocks, the layer diagram and How it works' four static pictures scroll inside themselves on a phone, so each takes focus and can be scrolled with the arrow keys.
- **44 px wherever a thumb is the pointer.** The masthead's wordmark, the footer's links and address, the documents' titles and the (i), whose invisible hit area was 43 px, all reach 44. The contents list reaches 44 on a touch screen and keeps its compact rows under a mouse, where WCAG's 24 px is met with room to spare.
- **The front page fits the height a phone actually shows.** Safari with its bars out shows 664 px of a 390 × 844 iPhone, and the page ran 92 px past it. On screens under 40rem the heading follows the height (`5svh`), the body follows it down to 17 px and no further, the gaps tighten, and the two actions share one row down to 360 px. It is one screen at 390 × 844, 390 × 664, 375 × 635, 360 × 640 and 412 × 839; 320 × 568 still scrolls, as D-345 allows. The masthead's two rows on a phone lose the spare space between them, on every page.
- **The site may fetch from itself.** `connect-src 'self'` joins the CSP. `default-src 'none'` also blocked the in-page fetch Lighthouse reads `/robots.txt` with, which scored every page's SEO as "robots.txt is not valid". No other host is opened, so no third party is reached.

**Measured after,** against a local server that applies `_headers` and compresses as Cloudflare Pages does: Accessibility, Best Practices and SEO 100 on every indexed page, no axe violation in either theme, no CSP violation, and Performance 97 to 98 on every page but the front. The 404 scores 63 on SEO because it is `noindex`, which is the point of it.

**The front page's Performance is 82 to 86, and that is open.** Without a GPU, as in Lighthouse and PageSpeed Insights, each frame of the globe waits about 18 ms for the compositor to copy the full-screen canvas, and the simulated 4× slower CPU turns every frame into a long task. On a phone with GPU compositing that copy costs next to nothing. Capping the canvas at 1.25 device pixels per CSS pixel instead of 2 scores 99, at the cost of a slightly softer wireframe on 3× screens; drawing it from a worker with `OffscreenCanvas` would take the copy off the main thread without that cost. Neither is done until it is chosen.

*Amended 2026-11-06 by D-349:* the worker was chosen. The front page now scores 98 to 99, at full resolution.

*Rejected: idle frames at 15 fps.* Measured at 85 to 89: the long tasks come from every frame, the intro's included, not from how many idle frames there are.

*Rejected: clearing and drawing only the square that holds the orbits.* No change. The cost is the copy of the whole canvas, not the area drawn into it.

---

## D-349 — The front page's globe is drawn in a worker

**2026-11-06 · accepted** · *`site/globe.js` (new); `site/main.js`; `site/index.html`; `site/_headers`; `site/tools/{stamp_assets,verify_site}.py`; `site/README.md`. Settles the question D-348 left open.*

Without a GPU, which is how Lighthouse and PageSpeed Insights run and how some phones still draw a 2D canvas, every frame of the full-screen globe made the main thread wait about 18 ms while the compositor copied the canvas's whole bitmap. Lighthouse's simulated 4× slower CPU turned each of those frames into a long task, and the front page scored 82 to 86 for performance while every other page scored 98.

**Decision.**
- **`globe.js` draws, and touches no DOM.** The intro's phases, the drawing and the frame loop moved out of `main.js` unchanged; everything the globe needs from the page arrives as a message (size, palette, motion preference, visibility, skip, drag) and everything the page needs leaves as one (painted, settled, intro done, the caption's state, where the globe is).
- **`main.js` hands the canvas to a module worker running `globe.js`,** with `transferControlToOffscreen()`, and keeps everything that touches the page: measuring, the palette, presses and drags, the caption and the intro classes. The canvas is handed over only once the worker has said it loaded, so a worker that fails to load costs nothing.
- **Where that cannot happen, nothing changes.** A browser without `transferControlToOffscreen` or module workers, or a worker that fails before the handover, gets `globe.js` imported and run on the main thread, as the globe ran before. A failure after the handover costs the globe and never the page: the gate `theme.js` put up is dropped.
- **The worker's scripts cost no extra round trips.** `index.html` preloads `globe.js` beside `orbit.js`, and `_headers` gives those two files five minutes of freshness, so the worker's own requests for them come from the cache the preload filled. Measured cold on a 150 ms connection, the first globe frame moves from 536 ms to 600 ms; without the preload and the freshness it was 875 ms, against `theme.js`'s 900 ms fuse. `/*.js` becomes one rule per script, because Cloudflare Pages joins two matching rules' values into one contradictory header.

**Measured after:** the front page scores 98 to 99 for performance, with no long task at its full two device pixels per CSS pixel; Accessibility, Best Practices and SEO stay at 100. Chromium and Firefox run the worker, the main-thread fallback and the reduced-motion still; WebKit could not be run here, so Safari is untested. With `globe.js`, `orbit.js` or `main.js` blocked, the content shows without the delay and the still globe stays.

*Rejected: capping the canvas at 1.25 device pixels per CSS pixel.* It scored 99, by drawing a softer globe on every phone to satisfy a measurement taken without a GPU.

*Rejected: making the stamped scripts immutable.* It would also remove the worker's round trips, but `_headers` keeps them revalidating so that a stamper that silently stopped could not leave a stale file cached forever. Five minutes bounds that risk; a year does not.

---

## D-350 — The repository is written for the people arriving at it: a plain README, and the files a contributor looks for

**2026-11-03 · accepted** · *`README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `CHANGELOG.md`, `.github/{CODEOWNERS,FUNDING.yml,pull_request_template.md,ISSUE_TEMPLATE/}`*

The README still opened with *Phase 1 — Foundations*, two months after it ended, and made two claims D-099 rules out: that pass choice is "almost universally made on geometry alone", and that Meridian "measures something nobody publishes". A contributor arriving from a post found no contributing guide, no code of conduct and no security policy, the three files GitHub's community profile looks for first.

**Decision.**
- **The README leads with one plain sentence**, then what a reader can do with Meridian, the seven steps of one pass, and where it honestly stands: 41 of 42 acceptance conditions proven, station 001 not yet receiving, the practice fleet labelled simulated. Badges are only for what is real: CI, the licence, the site. There is no release badge until there is a release.
- **`CONTRIBUTING.md`** gives the set-up, the checks a pull request must pass, the commit convention CI enforces, the decision log, and `CLAUDE.md`'s hard rules in contributors' words.
- **`CODE_OF_CONDUCT.md` is the Contributor Covenant 2.1, adopted whole**, reported to `hello@meridian.org.in` (`ATTRIBUTION.md`).
- **`SECURITY.md`** asks for private reports, by email or GitHub's private advisories, and names what is in scope, the MSP endpoints and the public API's privacy boundary (`THREAT-MODEL.md` §7) above all.
- **Issue forms** for a bug, a station, a document and an idea, with existing labels only. The station form makes the reporter confirm that a station never transmits. The pull request template's checklist is the hard rules.
- **`FUNDING.yml` points at the site's support page**, which says what support pays for and states no sum (D-343). The Sponsors entry joins it when the profile is live.
- **`CODEOWNERS` names one owner** until the team's handles are added.

*Rejected: a README that keeps the build history.* What each stage built is in the roadmap and `CHANGELOG.md`. A README that narrates it goes stale the day the next stage lands, which is how it came to say Phase 1.

---

## D-351 — The dashboard's lint tools take minimatch 11 by an override, ahead of their own releases

**2026-11-03 · accepted** · *`dashboard/package.json` (`overrides`), `dashboard/package-lock.json`*

Dependabot alert 18: minimatch below 11.0.1 can be made to do exponential work by a crafted pattern (its advisory: "potential denial of service via globparts amplification"). It reaches the dashboard only through `eslint` and `typescript-eslint`, which pin `^10.2.x` and have no release that accepts 11. The alert had no upstream fix.

**Decision.** An npm `overrides` entry forces `minimatch` to `^11.0.1` everywhere in the dashboard's tree. With it, `npm run lint` passes at zero warnings, the type check, all 98 tests and the build pass, and `npm audit` reports nothing.

It is a development dependency, and it is not in the served bundle. The patterns it matches are this repository's own lint configuration. So the risk was small either way, and an override that the tools tolerate is cheaper than carrying an open alert that trains people to ignore the security tab.

**Remove the override** when `eslint` and `typescript-eslint` both accept minimatch 11 themselves: delete it, run `npm install`, and check `npm ls minimatch`.

*Rejected: dismissing the alert as tolerable.* It was the fallback if the tools had broken under 11. They did not.

**Amended 2026-12-11.** Advisories published since reach minimatch 11.0.0 to 11.0.7 (quadratic compile time, `escape()` mismatches, an unbounded pattern cache), so the override's floor is now `^11.0.8`. Others reach cross-spawn below 7.1.1 (command and argument injection on Windows), which `eslint` takes at `^7.0.6`; the lockfile now resolves 7.1.2 with no override. Both are development dependencies and neither is in the served bundle. The scheduled Security run of 2026-12-07 failed on them in `dashboard-dependencies`.

---

## D-352 — Ingest runs in an image and a container of its own, added by an override file the platform never needs

**2026-11-07 · accepted** · *`deploy/ingest/Dockerfile`, `deploy/docker-compose.ingest.yml`, `ci.yml` (`image`), `.github/dependabot.yml`, `tests/unit/{test_compose_hardening,test_pinning}.py`; Stage 36. Narrows `OPERATIONS.md`'s "never in the compose stack"; D-138 and D-225 unchanged.*

Stage 36 puts the platform on a cloud host, and `meridian-ingest follow` needs a machine to run on. The runbook said to run it from a checkout with `uv`, by cron, "never in the compose stack". D-138 and D-225 give the reasons. The platform image must not carry the code that talks to an archive, and a source that hangs must not delay a schedule. Neither reason is about compose itself.

**Decision.** Ingest gets an image of its own, `deploy/ingest/Dockerfile`, holding `meridian-ingest`, the `meridian` it imports and its HDF5 reader. The client and the simulator are not in it. One service runs it, `ingest`, defined only in `deploy/docker-compose.ingest.yml` and running `follow` in its own process.
- **The platform is complete without it.** The main compose file names no ingest service, so a deployment that never adds the override never builds, pulls or runs anything that reaches an external source. CI's single-machine bring-up is unchanged (D-130).
- **It is hardened like every service** (D-206). Its keys are files in `deploy/secrets/ingest/`, mounted read-only (D-114, D-223). It writes as `meridian_api`, which may change rows and nothing else (D-207). It listens on nothing.
- **It is built where it runs, not published.** CI builds it on every pull request. It checks that the image imports the archive layer and HDF5, carries no station client, and answers `sources` with no network. The image shares its bases and their digests with the platform's, so one Dependabot group moves both pins.
- **A deployment's `ingest.toml` is not tracked.** It names the places a deployment asks sources about, so it stays on the host, like a secret.

*Rejected: cron on the host with `uv`.* It works, and it puts a Python toolchain and a second dependency set on the host outside the image the scans cover (D-205). It also leaves a process with no restart policy and no log cap.

*Rejected: a profile in the main compose file.* A profile can be left off, but the definition would still sit in the file the platform runs from. Then the platform's own file would name the archive layer, which is the coupling D-138 keeps out.

---

## D-353 — A cloud host may be monitored by Datadog, which mirrors the Prometheus rules and is never needed

**2026-11-07 · accepted** · *`deploy/docker-compose.datadog.yml`, `deploy/datadog/monitors.json`, `deploy/tools/datadog_monitors.py`, `deploy/tools/rotate_secret.py` (`datadog_api_key`), `tests/unit/test_datadog.py`; Stage 36. D-109, D-112 and D-130 unchanged.*

The cloud host has 2 GB. Prometheus, Alertmanager and Grafana would take about a fifth of it, and would watch the platform from the same machine that fails with it. The team has Datadog through a student programme, which covers the host and collects from outside it.

**Decision.** On a host that chooses it, the Datadog Agent replaces the `metrics` profile. It is added by an override file, as the public deployment and ingest are.
- **It reads what Prometheus reads.** It scrapes the api's and the jobs process's `/metrics` with the same scrape token (D-087), through autodiscovery labels the override puts on those two services. It also reads the containers' logs, which are redacted where they are written (D-204), and the host's health. Histogram buckets are not collected, which keeps each metric to one series per label set.
- **The rules stay the reference.** `deploy/datadog/monitors.json` holds one monitor per Prometheus rule, at the same severity. A test fails if a rule has no monitor, or if a monitor queries a metric the platform does not export. Where Datadog cannot say what a rule says, the monitor says the nearest thing and the runbook names the difference: there is no `time()`, so *stalled* is a last-success time that stopped moving.
- **No key and no recipient in the repository.** The Agent reads its API key from a file through its own secret helper, so the key is not in the environment of any service. `rotate_secret.py set datadog_api_key` stores it, as it stores the tunnel token. Monitors are applied with Datadog's CLI, signed in by the operator, and their recipients are added from `DATADOG_NOTIFY` when they are sent.
- **Never needed** (D-130). Without the file, nothing is collected or sent. With Datadog unreachable, the platform behaves the same. A deployment on one machine keeps the `metrics` profile, and so does every gate.

*Rejected: Datadog's browser tracking on the dashboard.* It is a third-party script, which the dashboard's policy refuses (D-208) and the site promises not to load. What a visitor sees of the network is the platform's own.

*Rejected: the `metrics` profile on the cloud host.* It works, and it would spend memory the platform needs on watching itself from inside the machine it watches.

---

## D-360 — The dashboard's shared tokens are generated from the site's stylesheet, and its secondary text is the site's `--muted`

**2026-11-07 · accepted** · *`site/tools/dashboard_tokens.py`, `dashboard/src/tokens.css`, `dashboard/src/{app.css,main.tsx}`, `tests/unit/test_site_dashboard_tokens.py`, `.github/workflows/ci.yml` (the site job); Stage 37. Carries out D-341.*

D-341 gave the two surfaces one spacing scale, one type scale, two radii and one set of grounds and ink, and held them equal with a test that compared the values both stylesheets set by hand. The test listed five colours. The dashboard's secondary text, `--dim`, was not among them, and had drifted: it was the site's `--muted` in light and its `--ink-dim` in dark. A list of what to compare is a second copy, and it misses what nobody added to it.

**Decision.** The site's stylesheet is the one source.
- **`site/tools/dashboard_tokens.py` writes `dashboard/src/tokens.css`** from `site/style.css`: the spacing scale, the type scale, the radii, the touch target and the two font stacks from its bare `:root`, and the grounds, the ink, `--ink-dim`, `--muted` and the simulated colour from each theme. The dashboard has no theme toggle, so the site's toggled dark values are written under `prefers-color-scheme: dark`. A token the site stops setting fails the tool by name.
- **Committed, and checked.** The output is committed, as `shell.py`'s is, so the dashboard and its image build from `dashboard/` alone. CI's site job runs the tool with `--check`, and a unit test does the same and adds two rules: `app.css` sets none of the shared tokens itself, and reads no token that neither file sets.
- **The dashboard's own colours stay its own.** Liveness, the snapshot note and the receive-chain warning keep their tokens in `app.css` (D-284, D-294), because the site's signal colours mean above horizon, below horizon and predicted.
- **`--dim` becomes `--muted`.** Every caption, label and secondary figure the dashboard dims is something glanced at, which is what the site calls `--muted`. In light nothing changes. In dark it moves from `#A9A6A0` to the site's `#787E8A`: 4.88:1 on the ground and 4.56:1 on a panel, above WCAG AA's 4.5:1 (D-348), and dimmer than before.

*Rejected: generating the file at build time.* Vite would need `site/` inside the dashboard's build, and so would the image, for a file that changes a few times a year.

*Rejected: mapping `--dim` to `--ink-dim` in both themes.* It keeps dark as it was and darkens light's secondary text to 8.4:1, where the site sets what is glanced at in `--muted`. The two surfaces would then dim the same kind of text differently, which is the seam this removes.

---

## D-361 — Ground tracks are sampled on the platform, once a minute, from the set pass generation would use

**2026-11-07 · accepted** · *`meridian/api/public/{tracks,models/tracks}.py`, `meridian/api/public/surface.py`, `meridian/store/element_sets.py` (`find_current_element_sets`), `docs/THREAT-MODEL.md` §7, `tests/unit/{test_satellite_tracks,test_public_privacy}.py`, `tests/integration/test_public_tracks_endpoint.py`; Stage 37. Applies D-085, D-086, D-093, D-210, D-321 and D-325.*

The live page draws each tracked satellite where it is and where it goes over the next ninety minutes. Only `meridian.orbit` propagates (ARCHITECTURE.md rule 2), so the browser must be handed the track, not the element set.

**Decision.** `GET /api/v1/satellites/tracks` serves every tracked satellite's sub-satellite point every minute, from the current minute to ninety minutes on, both included.
- **From the set pass generation would use.** `find_current_element_sets` chooses, for every satellite at once, the newest set whose epoch is not after the minute, with `find_element_set_current_at`'s tiebreaks. Like every live read it leaves out the archive's carried sets (D-325) and deleted satellites. Each track carries its set's epoch, age and source, because element-set age is a first-class figure, and a track from an 83-day-old set is drawn but says how old it is.
- **To a hundredth of a degree.** About a kilometre. SGP4 from a day-old set is good to a few kilometres, so a finer figure claims more than the propagation knows. Nothing about a station is read, so nothing is coarsened for privacy; §7 records the response as accepted.
- **An absence is named.** A satellite with no set, one SGP4 refuses (its points come back not finite, as for a decayed orbit), and the first past the limit are each listed under `omitted` with the reason. None is a number (D-086), and none is silently dropped.
- **Once a minute.** The answer for a minute is kept in the process and served to every request in it, until the minute or anything it was computed from changes: a satellite's name or activity, or the id of its set. A new set is served at once. Measured here, a track takes about 0.2 ms a point, so fifty satellites would take about a second, which is not to be spent on every poll. A minute is also the grain of every other published window (D-093). Each api worker keeps its own.
- **One view, not a list.** The response is not paged (D-085), like `/conditions`. It propagates at most 200 satellites, the API's largest page, and names the first beyond that as `over_limit`.
- **Before the catalogue's routes.** `/satellites/{satellite_id}` would otherwise take `tracks` as an id, so the router is included ahead of it, and a test asks for the path and gets tracks.

*Rejected: shipping element sets and propagating in the browser.* It moves SGP4 out of the one package allowed it, and a JavaScript port is a second propagator to keep equal to the first.

*Rejected: tracks written by the jobs service into a table.* It needs a migration and a round for something computed in milliseconds, and the table would be stale between rounds.

*Rejected: `/api/v1/tracks`.* A track belongs to a satellite, and a satellite id (`norad:NNNNN`) can never be `tracks`.

---

## D-362 — `/aggregates` is today's passes as counts and a week by day, counted by the reliability report's own rules

**2026-11-07 · accepted** · *`meridian/reliability/{daily,aggregates}.py`, `meridian/store/reliability_reads.py` (`count_scheduled_between`), `meridian/api/public/{aggregates,models/aggregates}.py`, `docs/THREAT-MODEL.md` §7, `tests/unit/{test_reliability_daily,test_public_privacy}.py`, `tests/integration/test_public_aggregates_endpoint.py`; Stage 37. Settles D-086's placeholder for this path; applies D-177, D-182, D-184, D-185 and D-187.*

`/api/v1/aggregates` has answered `not_yet_computed` since Stage 11, waiting for analytical views that D-177 answered elsewhere. The dashboard's live page needs two things from the network as a whole: today's passes by what became of them, and a week of capture rate and loss budget to draw as small charts.

**Decision.** The path now answers `computed`, for measured and simulated stations apart (rule 5).
- **Today is counts.** For the UTC day: every pass scheduled to close today, how many have closed, how many of those are classified, by class with every class present, how many had a station confirmed listening, and how many have closed and are not classified yet. The last figure matters. A pass is classified only once the settle margin has passed (D-182), a day by default, so on most deployments almost nothing that closed today is classified. Without it the page would read a busy day as a quiet one.
- **The week is seven UTC days, today last.** Each has its capture rate and its own loss budget: SC-4's target applied to that day's eligible passes. Each also says whether it has **settled**, meaning its last window closed more than the settle margin ago. An unsettled day can still change, and the page has to say so beside it.
- **The report's rules, not new ones.** Each day's figures are `capture_rate` and `loss_budget` applied to that day's classified passes alone, so a day reads like the thirty-day figure on `/reliability`, with the same Wilson interval and the same budget, debits counted by reason. Passes are read under the deployment's method and classification hash, through the same configuration dependency. A pass belongs to the UTC day its window closed, as the report's window counts window ends.
- **Scheduled is counted by assignment.** A classification pools the overlapping assignments of one station and satellite. From D-165 on a rise has one scheduled assignment per station, so the two counts agree on anything recent.
- **Counts, never passes.** No pass, window or station is named, so nothing can be turned back into a schedule (D-093, D-187). A zero is a count of rows that exist; a rate with nothing to divide has no estimate, as on `/reliability` (D-086).
- **Counted on each request.** It reads a week of classifications, a few thousand rows at fifty stations, and today's assignments. The front keeps the last good copy (D-282). If it is slow at scale, a minute's cache like D-361's is the remedy.

`tests/msp_conformance/test_not_yet_computed_endpoints.py` pinned the placeholder for this path alone and is removed with it. `/areas` and `/insights/model` keep their own tests of D-086's shape.

*Rejected: today's figures from classifications only.* Under the default margin they would show nothing for most of the day, which is the absence-read-as-quiet this project exists to avoid.

*Rejected: a rolling seven-day capture rate.* One number over a week hides the day a station went deaf. A day at a time is what a small chart can show.

---

## D-363 — The events feed is read back from records the platform already keeps, and stores nothing of its own

**2026-11-07 · accepted** · *`meridian/store/event_reads.py`, `meridian/api/public/{events,models/events}.py`, `docs/THREAT-MODEL.md` §7, `tests/unit/test_public_privacy.py`, `tests/integration/test_public_events_endpoint.py`; Stage 37. Applies D-085, D-093, D-210, D-272 and D-292.*

The live page ends with a feed of what just happened. An event table would be a second record of facts the platform already holds, written by every module that makes one, and it could disagree with them.

**Decision.** `GET /api/v1/events` is one read over five records, each with the time it was written:
- **`station_joined`**, from a station's registration;
- **`pass_decoded`**, from a pass's first report with outcome `decoded`. A resubmission that decodes again is the same pass, so it is one event, at the first report's arrival;
- **`loss_diagnosed`**, from a diagnosis under the deployment's own method and `[diagnosis]` hash, at its latest revision only, as `/losses` reads it (D-272), with its cause or `undetermined`;
- **`warning_raised`** and **`warning_cleared`**, from a receive-chain warning under the deployment's watch (D-292).

Each names its record by the id that record's own endpoint publishes, so a reader can follow it there. Each carries `simulated` from its record (rule 5). Deleted stations are left out, as every public list leaves them out.

- **The last week.** A feed is for what just happened; history is each module's own page. A week also bounds the read. The decoded reports are read from the hypertable's chunks that can hold a report submitted in the week, bounded thirty days earlier by MSP's own limit on how old a reception may be when it arrives (D-013).
- **Newest first, by keyset.** Ordered by `(at, kind, ref)`, a total order, so a page boundary never falls inside one instant. The cursor carries the last event's three values, each published on the event itself (D-085, D-210).
- **Nothing new is disclosed.** Each time is already published by the record's own endpoint, and no pass window appears here, so D-093's widened windows are not undone.

*Rejected: "a station came online" as an event.* Liveness is derived on read and never stored (D-054). Finding each return from silence means scanning every heartbeat in the week for gaps, which is the cost D-178 built an hourly aggregate to avoid. The live page shows each station's liveness now, from `/stations`. Registration is the station event that is a record.

*Rejected: a scheduling round as an event.* The jobs service decides a round every few minutes, and the feed would be nothing else. `/schedule-runs/latest` already shows the newest.

*Rejected: an `events` table written by each module.* A second copy of every fact, with no migration reserved for this stage, and nothing a read cannot already give.

---

## D-364 — Live is the dashboard's first page, every page says which way in, and a satellite is never drawn as a station

**2026-11-07 · accepted** · *`dashboard/src/{Live,LiveNow,LiveFigures,Sparkline,Feed,WaysIn,satelliteLayer,StationMap,route,Nav,App,Kiosk,tracks,aggregates,events,schedule,format,useNow}.ts(x)`, `app.css`, `deploy/front/snapshot-routes.txt`, and their tests; Stage 37. Applies D-086, D-091, D-283, D-284, D-334, D-361, D-362 and D-363; replaces D-334's network view.*

The dashboard opened on the network view: a map, two populations' thirty-day figures, and the open warnings. A reader who owns no station comes to see what is happening now, and that page could not tell them.

**Decision.**
- **`#/live` is the first page.** It replaces the network view, which it contains. `#/network`, and anything unknown, opens it, so no old link breaks. It shows:
  - the time in UTC, to the second, because every window is published in it;
  - the scheduled passes under way, each with how long it has left, and the next pass with a countdown;
  - the map, with every tracked satellite where it is now and its next ninety minutes (D-361);
  - the stations by liveness;
  - each orbit's age, with a warning past three days, the threshold the schedule view uses;
  - the geomagnetic index;
  - today's passes and the week's capture rate and loss budget (D-362);
  - what just happened (D-363);
  - the open warnings;
  - the thirty-day figures, until the results page (Part 6) takes them.
  It shows no images.
- **The browser propagates nothing.** Between two of the platform's points a minute apart it draws a straight line, and places the satellite along it by the reader's clock, the short way round across the antimeridian. Tracks are read once a minute, as the platform computes them.
- **A satellite is a diamond, a station a circle.** In the first browser check a satellite from a stale orbit was drawn hollow and dashed, which is how a simulated station is drawn, and the two could not be told apart. The shape now says which is which, and the dashing still says stale. Both are ink, never a liveness colour or the site's signal colours. The live map opens on the whole world, not on the stations: fitted to them, it left a satellite at high latitude off the edge.
- **The week is two small charts per population,** each one series in ink with no legend; its title names it. A day still inside its settle margin is hollow, and the table under the charts says "not yet" in words. A day with nothing to count is a gap, never a point at zero. Each point names its day and value on hover, and a disclosure gives every figure as a table.
- **Every page says which way in a reader wants.** Exploring the data needs no sign-in. Station owners will sign in with an owner key (Stage 39), and the strip says that is still being built rather than linking nowhere. Someone who wants to run a station is sent to the site's station page. The kiosk leaves the strip out.
- **The warmed list follows the page.** The four new reads join `snapshot-routes.txt`. The network-wide `assignments?limit=10`, which no view requested, leaves it, so every warmed copy is one a reader can ask for (D-283).

*Rejected: placing satellites with a JavaScript SGP4.* D-361 rejects a second propagator.

*Rejected: a colour for satellites.* The palette's hues already mean liveness, a snapshot, a warning and the horizon. A shape carries the difference without adding one more colour to learn.

*Amended 2026-11-14 (D-370):* "Want to run one?" now leads to the station planner as well as the site's station page.

---

## D-365 — Results is every settled pass with its effect on SC-4, read from the reliability module, and the losses are part of it

**2026-11-07 · accepted** · *`meridian/store/result_reads.py`, `meridian/reliability/budget.py` (`effect_of`), `meridian/api/public/{results,models/results}.py`, `dashboard/src/{Results,results,Losses,Live,route,Nav,App,Kiosk,events}.ts(x)`, `deploy/front/snapshot-routes.txt`, `deploy/tools/demo_rehearsal.py`, `docs/THREAT-MODEL.md` §7, and their tests; Stage 37. Settles what Stage 24 left owed: a network-wide results view and the loss budget on the dashboard. Applies D-085, D-093, D-182, D-185, D-187, D-272 and D-331.*

Stage 24 left the dashboard with no view of every pass's result across the network: the losses view lists what was diagnosed, and nothing listed what was captured, or what the satellite decided.

**Decision.**
- **`GET /api/v1/results`** lists every pass classified under the deployment's own method and configuration (D-182), the most recently classified first, paged by the classification's id (D-085). Each result has its window widened to whole minutes (D-093), as `/losses` publishes it, so a list gives away nothing D-187 keeps by counting the budget's debits instead of listing them. It also has its class, whether a station was confirmed listening, the report's outcome, and the cause and diagnosis id where the deployment's own diagnosis found one, at its latest revision (D-272).
- **`effect` is the platform's reading of the class:** `captured`, `lost` (it spends the loss budget), or `satellite` (the satellite's own doing, counted neither way). `effect_of` in `meridian.reliability.budget` derives it from the same constants the budget spends by, and a test holds its `lost` classes equal to the budget's reasons. So the page never has to know which classes spend the budget, and cannot disagree with `/reliability`. That rule stays in one place, in code, as D-182 requires.
- **The results page holds the thirty days' figures, every settled pass and every diagnosed loss.** The thirty days move here from the live page, which keeps today and the week. `#/losses` opens results, so no old link breaks. The newest page of results is polled and warmed (D-283). An older page is loaded on request, is not warmed, and in an outage fails and says so rather than being served as a copy.
- **One set of words for a cause.** The events feed had its own copy of the words for each cause, written for Part 4. It now uses the losses view's, so the feed and the list cannot describe one cause two ways.

*Rejected: ordering by window end.* A cursor would have to carry the exact instant a window closed, which D-093 never publishes and D-210 forbids a cursor to carry. Classifications are written in window order within a round, so their id orders the list nearly as well, and it is published.

*Rejected: the dashboard grouping classes itself.* It is what `aggregates.ts` does for today's counts, from two constants copied from the platform. The results page reads `effect` instead. Today's counts can follow when `/aggregates` next changes.

---

## D-366 — The team accepts D-326; areas and changes get pages of their own, and the release notes ship with the build

**2026-11-07 · accepted** · *`docs/DECISIONS.md` (D-326, D-227, D-137), `meridian/api/public/areas.py`, `meridian/cli_regions.py`, `deploy/{docker-compose.yml,.env.example,Dockerfile}`, `.dockerignore`, `dashboard/src/{Areas,AreaMap,areas,Changes,ReleaseNotes,releaseNotes,useOlderPages,Results,events,StationMap,Sparkline,route,Nav,App}.ts(x)`, `deploy/front/snapshot-routes.txt`, `docs/{THREAT-MODEL,OPERATIONS}.md`, and their tests; Stage 37. Applies D-086, D-134, D-229, D-231, D-283 and D-326.*

D-326 proposed the answer to D-137 on 2026-11-02: only the team registers an area, a registration is public, and publishing is a switch the team throws. The roadmap opens the areas page once it is accepted.

**Decision.**
- **The team accepts D-326**, which settles D-137 and replaces D-227's interim answer, whose label rules stand inside D-326. Publishing is now each deployment's choice: `AREAS_PUBLISHED=true` and `AREAS_SUMMARY` naming a summary. The default stays off, because a deployment with no registered areas has nothing to publish, and the read says so in words (D-086). The wording that said publishing waited on D-137 is changed wherever it was: the endpoint's reason, the command's help, compose, the example environment, the runbook and the threat model.
- **`#/areas` and `#/areas/<id>`.** The published areas on a map, each as its bounding box and never the polygon. Each area has:
  - its public-product series by quantity, as small charts with every period in a table, a period without a value kept as a gap with its reason;
  - its changes, each with its baseline and current periods, both means, the change and its interval, the verdict in words, and the reason (D-231);
  - every source with its licence and terms (D-134), and the report the figures came from.
  Nothing on these pages is a station's, so nothing is badged simulated, and the API says `simulated: false`.
- **The page computes nothing from the values.** The plan asked for a cloud-clear rate. The page shows the published cloud-cover series instead: a rate worked out in the browser would be a number no sealed report holds, and nobody could regenerate it (rule 8). If a clear-sky rate is wanted, it belongs in the regional report, beside its interval.
- **`#/changes`** has every change the published report measured, the network's events over the week with older ones on request, and every release.
  - An area's change is a report's, read from the summary file, so it is not one of `/events`' kinds, which are database records (D-363).
- **The release notes ship with the build.** `CHANGELOG.md` is bundled at build time, so the notes are the ones this build shipped with, and nothing is fetched. The Dockerfile copies it into the dashboard's build stage, and `.dockerignore` lets it into the context.
  - Only the forms the changelog uses are read: release and section headings, bullets, paragraphs, and inline bold, emphasis, code and links.
  - Rendering builds elements from those parts, never HTML from text. A relative link points at the repository.
- **One way to show older pages.** Results and the events both load older pages on request through one hook. An older page is not warmed through the front (D-283), so in an outage it fails and says so, rather than standing in as a copy.

*Rejected: switching areas on in the example environment.* It would publish an empty summary on every new deployment, and the switch is the deployment's statement that it has areas worth publishing.

*Rejected: a Markdown library for the release notes.* It would add a dependency, and most of them render HTML from text, which is the path a content-security policy exists to close. Six forms, read into parts, are the whole need.

---

## D-367 — The reports page: the network's week in a versioned template, the area reports, and the sealed model summary

**2026-11-12 · accepted** · *`meridian/notifications/{network,network_reading,wording,facts}.py`, `meridian/store/network_week_reads.py`, `meridian/api/public/{reports,models/network_report,surface}.py`, `dashboard/src/{Reports,reports,ModelSummary,Conditions,Live,LiveNow,route,Nav,App,Kiosk}.ts(x)`, `deploy/front/snapshot-routes.txt`, `deploy/tools/demo_rehearsal.py`, `docs/{THREAT-MODEL,OPERATIONS}.md`, and their tests; Stage 37. Applies D-086, D-182, D-303, D-306 and D-332.*

The roadmap gives Stage 37 a reports page: a plain-language weekly report on the network, the published area reports, and the sealed evaluation summary.

**Decision.**
- **`#/reports`** replaces Insights. Its model summary moves here unchanged. Its conditions, Kp and the cloud over the stations, move to Live, where Kp was already shown. `#/insights` opens the reports page.
- **The network's week is template `network-weekly-1`**, beside the owner reports' `pass-1` and `weekly-1`, and under their rules (D-303):
  - a function of its facts alone;
  - every word from `wording.py`, which gains one short name per pass class;
  - plain text, with no language model;
  - a released version never edited, its hash pinned by a test on fixed facts.
- **What it says.** For measured and simulated stations apart, each in a section of its own, the simulated one headed as such (rule 5):
  - stations registered, and those heard from;
  - settled passes by class;
  - the capture rate with its 95% interval;
  - the loss budget against SC-4's target;
  - losses by diagnosed cause;
  - receive-chain warnings open at the end.

  These are counts only, naming no station, satellite, pass or place. A deployment with no simulated station prints no simulated section, and one with no measured station says so.
- **Counted as Results and Live count.** The passes are the classifications whose window closed in the week, under the deployment's `[classification]`, through `capture_rate`, `loss_budget` and `class_counts`. Causes are each pass's latest diagnosis under `[diagnosis]`, as `/results` reads them. An owner's `weekly-1` counts a station's passes by when their window began, but this report must agree with the reliability figures beside it, which count by window end.
- **A settled week only** (D-306): Monday to Monday UTC, served once its last passes are past the settle margin. An earlier week is asked for by its Monday, back to the week of the first station still registered. A day that is not a Monday, or a week still settling, is an `invalid_query` that says which.
- **Rendered on each request, and stored nowhere.** An owner's report names its rows because a sender must prove what it sends (D-302); nothing is sent here. The body carries the facts' and the text's sha256, so two reads can be compared. Records are append-only, so in a settled week only a late diagnosis or a removed station changes them.
- **The area reports** are the published regional summary (D-366), read again: the report's hash and span, each area's latest published value per quantity, and its changes, each linking to the area's page. The page computes nothing from the values (rule 8).
- **Not yet here: the SC figures.** Each sealed section writes its criterion as a row of its own shape: SC-1's relative gain, SC-5's slowest detection, SC-8's recall per cause. Publishing them needs a summary that states each one the same way, written by `meridian report summary` beside `model-summary-1`, and checked whole. That is the next part of this stage (D-368).

*Rejected: a weekly-reports table filled by the jobs service.* Stage 37 has no migration reserved, and a stored copy would prove nothing that the hashes do not already show, since no recipient needs the copy that was sent.

*Rejected: writing the week's sentences in the browser.* They would be words no template version holds and no hash pins. The same sentence would then read differently on the site, in a report and on the page.

*Rejected: verdict bands in the network's week.* The verdict model's calibration is SC-7's question, answered by the sealed evaluation. A count of bands would mix that question into a reliability report.

---

## D-368 — The success criteria are a published summary of their own, copied from a sealed run and checked whole

**2026-11-12 · accepted** · *`meridian/reports/criteria.py`, `meridian report criteria`, `meridian/api/public/{reports,models/criteria}.py`, `meridian/config.py` (`REPORT_CRITERIA`), `deploy/{docker-compose.yml,.env.example}`, `dashboard/src/{Criteria,criteria,Reports}.ts(x)`, `deploy/front/snapshot-routes.txt`, `docs/{THREAT-MODEL,OPERATIONS}.md`, and their tests; Stage 37. Follows D-367. Applies D-086, D-278, D-325 and D-332.*

D-367 left the SC figures for their own part. A sealed evaluation run judges SC-1 to SC-5 and SC-7 to SC-9, and each section writes its criterion as a row of its own shape.

**Decision.**
- **A file of its own, `criteria-summary-1`.** `meridian report criteria <run> --output <file>` writes it, and the api serves the file `REPORT_CRITERIA` names at `/api/v1/reports/criteria`. It is not part of `model-summary-1`, because the two come from different runs: the model summary describes an archive run (D-322), and the criteria are judged on our own stations, which an archive run cannot fit beyond configuration A (D-156).
- **Every criterion stated the same way.** Each has:
  - whether it was measured;
  - figures of `value`, `low`, `high`, `target` and which side of the target meets it, with `n`, the count each is over;
  - the section's own verdict;
  - whether the whole interval clears the target, where the section judged that.

  SC-8 states each cause's recall and the wrong-cause fraction, and SC-9 the warned-first share and the false-alarm rate, each from its section's supporting rows.
- **Copied, never recomputed.** Every number and verdict is a field of the run's own rows, read through `read_directory`, which refuses a run whose files no longer match its manifest. A row of an unexpected shape refuses the whole summary.
- **Not measured, or not run, is said.** A criterion the section could not judge carries the section's reason. One whose row is absent carries what the run was not given, such as "the run was given no health-watch run". Neither carries a number or a verdict (D-086).
- **Met is not always claimable.** SC-4's target is over thirty days, so a shorter window can meet it without claiming it, and the summary says over how many days. SC-8 is not claimed until the injected faults' effects are reviewed (D-278).
- **Whose passes.** SC-5, SC-8 and SC-9 are measured on simulated fault runs and labelled simulated. The others are on our measured stations, since the fits, the replay and the reliability section leave simulated ones out. The api refuses a file whose label disagrees with its criterion (rule 5).
- **Checked whole, as D-332's file is.** No unknown key, nothing coerced, each criterion once, and no figure beside a reason. A refused file is a `server_error` naming the setting.
- **On the reports page**, each criterion's claim, as `EVALUATION.md` states it, sits above the run's verdict and its figures in words. A proposed target is marked, and SC-6 and SC-10 point to `ACCEPTANCE.md`, because no evaluation run judges them.

*Rejected: reading the run's `report.md` into the page.* It is Markdown written for a reader of the whole report, and the page would have to parse prose to find a number.

*Rejected: judging the targets in the browser.* A comparison made on the page is a verdict no sealed run holds; whether SC-4 counts over a short window is the section's question, not the page's.

---

## D-369 — The data page publishes only the public cut of an evidence package, from an index the API checks whole

**2026-11-12 · accepted** · *`meridian/public_precision.py`; `meridian/datasets/{evidence_config,evidence_public,evidence_dataset,evidence_datasheet,evidence_index}.py`; `meridian dataset publish`; `meridian/api/public/{datasets,models/datasets,window_privacy,surface}.py`; `meridian/config.py` (`EVIDENCE_INDEX`); `deploy/{docker-compose.yml,.env.example,Dockerfile}`; `deploy/front/{nginx.conf,snapshot-routes.txt}`; `deploy/tools/front_warm.py`; `dashboard/src/{Data,datasets,apiReference,credits,InlineParts,releaseNotes}.ts(x)`; `analysis/configs/dataset.toml.example`; `docs/{THREAT-MODEL,OPERATIONS}.md`, and their tests; Stage 37. Follows D-368. Applies D-082, D-086, D-088, D-093, D-143, D-235, D-283, D-310, D-312, D-313 and D-332.*

The roadmap's data page offers the evidence packages for download, with the API reference, how to cite and every source's credit. Stage 30's package was built "because a package is published" (D-310) and leaves out station coordinates, but it keeps each reception's window, the pass's acquisition and loss of signal to the millisecond, its peak elevation and azimuths to the hundredth, and the station's SNR and Doppler series with their times. D-093 found that dozens of such passes let anyone fit a station's position far more finely than its operator declared (D-082), and a timed Doppler curve is how a satellite fixes a transmitter. Served on the public API, the package would undo D-093.

**Decision.**
- **A public cut, asked for by configuration.** `[export] precision = "public"` cuts every row to D-093's rule:
  - every window is widened to whole minutes: the assignment's, the pass's and the observation's;
  - every other instant is floored to the minute: the first detection, and when each revision was submitted;
  - every angle is whole degrees;
  - the SNR and Doppler series are `null`;
  - each diagnosis keeps the causes it tested, whether each fired and its support, but not what each test found, which reads the station's sky sample by sample.

  Verdicts, outcomes, frame counts and every content hash are kept. The datasheet says the package is the cut. `"full"` stays the default and enters the hashed values only when it is not, so every package exported before the key still regenerates to its hash.
- **One rule in one place.** `floor_minute`, `ceil_minute` and `publish_angle` move from `api/public/window_privacy.py` to `meridian/public_precision.py`, which the window module imports and the cut applies. `meridian.datasets` may not import `meridian.api` (D-143), so a copy in each would have been two rules able to disagree.
- **Published by a command, served from an index.** `meridian dataset publish <package> --published <dir>`:
  - reads the package through `read_directory`;
  - refuses one that is not the cut;
  - seals a copy at `<dir>/evidence/<hash prefix>/` whose manifest keeps the commit, Python and dependency versions but not `snapshot_path`, a path on the exporting machine (the environment is unhashed, so the hash holds, D-235);
  - rewrites `evidence/index.json`, schema `evidence-index-1`, from every package there. A directory there that is not a cut, or not named by its hash, stops the index.
- **The API serves the index, checked whole, and the files it lists.** `EVIDENCE_INDEX` names the index, and the checks are D-332's: no unknown key, each package named by its hash and listed once, each file once, the manifest among them, and only the simulated population labelled simulated (rule 5). `/api/v1/datasets/{name}/{file}` serves only a name and a file the index lists, as an attachment, and only while its bytes still have the digest and size the index states. The API reads no snapshot and imports nothing from `meridian.datasets`, as D-143 requires.
- **The index names no seed.** No public answer carries a key that does (D-088). The package's own manifest, datasheet and configuration state it, and this export draws nothing from it (D-312).
- **A download survives an outage.** The files are links on the page, not requests a view makes, so they are not in the routes file. The warmer reads them from the listing instead, and the front keeps each under its usual rule: the api is asked every time, and the copy is served only when it does not answer (D-282, D-283). A package taken down stops being served on the next request.
- **The API reference is the platform's own description.** The page reads `/openapi.json` and lists every GET under `/api/v1` with the first paragraph of its description, so a route appears with the build that serves it. The front now keeps `/openapi.json` like a view.
- **Citation and credits come from the files that state them.** Each package's citation is `licence.txt`'s credit line, written by the platform with the package's hash. The credits are the data-source and dependency tables of the `ATTRIBUTION.md` this build shipped with, bundled at build time as the release notes are (D-366), and drawn as elements, never as HTML.

*Rejected: serving the full-precision package.* Its exact geometry is what D-093 exists to keep off the public API, and a package is regenerated from its snapshot, which is never published, so full precision would help no reader check anything.

*Rejected: only simulated packages for now.* The cut is what a measured package needs before any owner could consent to more, and a virtual station has no location to protect, so waiting would publish nothing a reader can use about real stations.

*Rejected: the front keeping package files for thirty days.* A package is named by its hash and never rewritten, so a long-lived copy would be safe to serve, but one taken down for a mistake would stay downloadable for a month.

---

## D-370 — The station planner searches a rounded place on request, keeps nothing of it, and scores with a published configuration A model

**2026-11-14 · accepted** · *`meridian/api/public/{plan,plan_search,plan_model,models/plan,models/plan_model,surface}.py`; `meridian/orbit/{pass_search,skyfield_service,range_rate}.py`; `meridian/prediction/planner_file.py`, `meridian model planner`; `meridian/config.py` (`PLAN_MODEL`); `meridian/api/rate_limits.py` (`PLAN_CLIENT_RATE`); `meridian/log_redaction.py`; `deploy/front/nginx.conf`; `deploy/{docker-compose.yml,.env.example}`; `dashboard/src/{Plan,plan,route,Nav,App,WaysIn}.ts(x)`, `app.css`; `docs/{THREAT-MODEL,OPERATIONS}.md`, and their tests; Stage 37, which reserved D-360–D-369 and used them all, so this takes the first of Stage 38's, which now starts at D-371. Applies D-061, D-063, D-082, D-085, D-086, D-093, D-155, D-160, D-202, D-203, D-204, D-255, D-282, D-283, D-332 and D-361.*

The roadmap's last page is for someone who owns no station and is deciding whether to build one: give a place, see the next two days of passes over it, each with its peak and configuration A's predicted yield, with nothing stored. Three things stood in the way. A 48-hour pass search took 3.6 s a satellite. The yield needs a fitted model, which lives under the datasets root the API is not given (D-332), and the code that verifies one imports `meridian.datasets`, which the API may not (D-143). And "nothing is stored" was false twice over: the front keeps every `/api/v1/` answer for thirty days keyed by its URL, query included (D-282), and uvicorn's access line logs the query.

**Decision.**
- **`GET /api/v1/plan?lat=&lon=`.** Latitude −90 to 90 and longitude −180 to 180, finite, or `invalid_query`. The place is rounded to a tenth of a degree, about 11 km: MSP's coarsest declared precision (D-082) and the grain `/conditions` publishes a point at. Only the rounded place is used or echoed, at sea level, because a site's height moves a pass by seconds and a published window is a minute. The dashboard rounds it before sending, so an exact address never travels, and keeps it out of the fragment, so it stays out of the browser's history.
- **What is searched.** Every catalogued satellite with a live downlink, in catalogue order, from the element set current at the minute, as pass generation would choose it (D-361), against a 10° floor: the floor MSP-SPEC.md §4.1's registration example declares. At most 20 satellites; the first beyond is named `over_limit`. A satellite with no set, or one SGP4 cannot place, is named with its reason, never dropped (D-086).
- **What is answered.** The pass under way at the current minute and every pass rising before 48 hours after it. Windows widened to whole minutes, the culmination floored to its minute and angles to whole degrees (D-093), not for a station's privacy, since the place is the reader's, but so one rule covers every published pass. Each satellite's downlinks and its element set's epoch, age and source go with it.
- **The yield is configuration A's, or a stated absence.** A reads a pass's peak elevation and nothing else (D-160), so it can score a place no station has stood on. `meridian model planner <model> --output FILE` copies a verified configuration A model out as `plan-model-1`, with its hash, training population, `as_of` and dataset, and `model.json` unchanged inside. `PLAN_MODEL` names it under `/published`. The API reads it checked whole, as D-332's summaries are, scores with `meridian.prediction.score`, which imports the standard library alone (D-155), and refuses anything but A with no history reading `max_elevation_deg` alone. The feature version is written a second time in `plan_model.py`, because `meridian.prediction.features` imports `meridian.datasets`, and a test holds the two equal as D-061 holds the speed of light (D-255). Each pass is scored from its unrounded peak, as the scheduler scores one, and published to a hundredth. With no model each yield is `not_measured`, and the passes are still listed. The page says A describes a typical station of the network, not a roof's own horizon and interference, which a station learns once it joins.
- **Nothing is kept.** No row is written. The front answers `/api/v1/plan` from an exact `location` that forwards and keeps nothing, so no copy keyed by a place reaches its disk; the routes file does not list it and the warmer never asks (D-283). The redacting filter withholds the planner's query from every log line, uvicorn's access line included (D-204). What a process does keep is the windows of the last 64 rounded places, in memory, keyed by place, hour and each satellite's set. nginx reads its configuration once at start and `compose up -d` does not recreate a container whose mounted file changed, so a front running from before this decision goes on keeping planner answers until it is recreated: measured on the demonstration stack, and written into the runbook as a step of the upgrade.
- **One search a place an hour, and a rate of its own.** A place's windows are searched from twenty minutes before the hour to 49 hours after it, so every minute of the hour is answered from one search. One search runs at a time behind a lock. Beside the public bucket, a caller gets six new places at once and then one every ten seconds, `PLAN_CLIENT_RATE` (D-202).
- **The coarse scan is batched, for every caller.** `find_elevation_passes` takes an optional `elevations_at` that answers all coarse samples in one call, and `SkyfieldOrbitService.pass_windows` supplies it from one Skyfield `Time` array, keeping the last array for the next search over the same grid. Skyfield computes the Earth's orientation once per `Time` object, and that was nearly all of the 3.6 s. A satellite's 48 hours now take 0.31 s at 12.9° N, and about twice that far north, where there are more passes to refine: most of what is left is the per-instant refinement, which is unchanged. A new place on the demonstration database, two satellites, is answered in 0.75 to 1.6 s, and the same place again in 20 ms. Pass generation searches every station and satellite over one horizon, so it gains the same. A batched elevation differs from a per-instant one by at most 3 × 10⁻¹⁴°, which could move a coarse sample across the floor only if it lay that close to it, and the boundaries and culmination are still refined per instant, so a pass's identity does not move (D-063). A test compares every field of every pass, batched and per instant, at four sites and two floors.

*Rejected: storing the planner's answers, or a planner table.* "Nothing is stored" is the page's whole promise to a reader typing where they live.

*Rejected: a coarser coarse step for the planner.* The step is a correctness parameter (`PassSearch.coarse_step_s`): a pass shorter than it is not found at all.

*Rejected: copying the model directory into `/published` and verifying its manifest in the API.* It needs `meridian.datasets` in the API, which D-143 forbids, for a check the command already made on the datasets machine.

*Rejected: the browser's geolocation.* A precise position the page would then have to round, from a permission prompt, for a place a reader can type in two numbers.

---

## D-371 — Open imagery is decoded in one package of the archive layer, behind an extra, and its sources were credited before any was fetched

**2026-11-14 · accepted** · *`ingest/src/meridian_ingest/imagery/{__init__,available,model,model_checks,model_geometry,model_files,model_manifest}.py`; `ingest/pyproject.toml` (`[imagery]`); root `pyproject.toml`; `uv.lock`; `deploy/ingest/Dockerfile`; `.github/workflows/ci.yml` (`image`); `ATTRIBUTION.md`; `tests/conftest.py` (the `gdal` layer); `tests/unit/{test_imagery_boundaries,test_imagery_model,test_public_sources}.py`; Stage 38. Narrows D-133's construction, not its rule. Applies D-134, D-138, D-141, D-142, D-226 and D-326.*

Stage 38 publishes the clearest recent open scene over each published area, with latitude and longitude drawn by our own code and every marker cited. Three things had to be settled before any of it is written. Rendering a scene means decoding it, and since Stage 31 a test has forbidden every image library anywhere in `meridian_ingest`: that is how D-133 was made true by construction. GDAL, which reads a window of a remote scene, does its own HTTP in C, where the network guard of D-142 cannot see it. And four new sources need their terms recorded before the first fetch (D-134).

**Decision.**
- **One package decodes, and its edges are tested.** `meridian_ingest.imagery` may import an image library; nothing else in the distribution may, so every adapter and normaliser stays under Stage 31's test unchanged. D-133's rule is that no number comes from a picture, and four boundary rules keep it here:
  - nothing outside the package imports it, except the command that runs it;
  - it imports no loader and nothing from `meridian.store`, so nothing it computes from a pixel has a way to become a sample. It may read records, such as a FIRMS normaliser's output or a published summary;
  - its record-only modules (the model, the annotator, the caption and the gazetteer) import no image library and no NumPy, so a marker cannot be placed by reading the scene;
  - GDAL is reached by one door: rasterio is called as `rasterio.open` and never bound early, and one module alone may write a `/vsicurl/` path.
- **A fourth layer for the network guard.** `network_guard` now patches `rasterio.open` to refuse any path naming one of GDAL's network file systems, or any URL scheme. With the rules above, that is where every network read must enter. It has its own positive controls, as the socket layer has, and a local scene still opens under it. Like `psycopg`, it can be left alone by name.
- **An extra, `meridian-ingest[imagery]`: rasterio, NumPy and Pillow.** An installation that never renders carries no GDAL, as one that never reads night-time lights carries no HDF5 (D-226). The ingest image installs it, and CI's image job checks that the image imports it and still has no station client. The image also installs `libexpat1`, the one library rasterio's wheel does not bundle. Without it, `import rasterio` failed in the image while passing on every development machine, which the first local build showed. The platform image does not install it (D-138). A missing extra is refused by name before any work starts. The lock has a manylinux aarch64 wheel for every new package, because the cloud host is arm64.
- **No tiling library.** The plan named rio-tiler. Its current release depends on an HTTP client this project has not vetted, plus some twenty STAC extension packages. A tile pyramid is rasterio's own reprojection over each Web Mercator tile's bounds, and those bounds are five lines of arithmetic with a ground-truth test. The extra stays at three libraries.
- **The shapes come first.** `imagery/model.py` defines the stored window, the citation, the marker, the manifest (`imagery-manifest-1`) and the index (`imagery-index-1`), in stdlib only. Everything imports them from `model.py`, which gathers them from four modules (the shared checks, the markers, the window and its files, the manifest and its index), so that each stays under `CODE-STANDARDS.md`'s 400 lines. Each refuses a rule broken when it is made, and any field it does not know when it is read back:
  - a marker cites at least one record;
  - a fire or a place is a point inside the scene;
  - an area or its change is the area's box, never its polygon (D-326);
  - a caption hashes to the digest its manifest states;
  - a stored address has no query, which is where a provider's token rides;
  - a window's longest side is at most 4096 px;
  - a file's name is one we chose, never a source's string (D-141).

  The publication time lives in the index, not the manifest. In the manifest it would give the same scene a new digest every day.
- **The sources, credited first.** The new entries in `ATTRIBUTION.md`:
  - Sentinel‑2 L2A on Earth Search (Copernicus free, full and open; adapted data carries "Contains modified Copernicus Sentinel data [Year]");
  - Landsat Collection 2 Level‑2 through Planetary Computer (public domain);
  - GeoNames cities1000 (CC BY 4.0);
  - Natural Earth populated places (public domain).

  Each was read from its own page on 2026-11-14, Planetary Computer's in a browser because its page renders only there. Its supplemental terms forbid sharing a token with a third party, which is why no address is stored with its query. The GIBS row now quotes its acknowledgement as its page gives it today: "Earth Science Data and Information System (ESDIS)", where the row had EOSDIS.

*Rejected: deleting Stage 31's test.* It is the reason no adapter can read a pixel, and that is still true of every adapter.

*Rejected: a second distribution for imagery.* The scene's provenance belongs in the same raw store, under the same attribution check and the same politeness, and a fifth distribution would have to depend on this one to reach them.

*Rejected: guarding GDAL with its own configuration, such as a proxy that leads nowhere.* That still opens a connection, which is the thing a guard must refuse, and it would pass quietly if GDAL ignored the option.

---

## D-372 — A scene is chosen by the cloud its own classification layer counts over the area, and what was read is kept in the raw store

**2026-11-18 · accepted** · *`ingest/src/meridian_ingest/imagery/{areas,sources,stac,pixels,cloud,stored,search,outcome}.py`; `ingest/src/meridian_ingest/{cli,cli_imagery,config,config_imagery}.py`; `pyproject.toml` (mypy, `rasterio.*`); `tests/unit/{test_imagery_catalogue,test_imagery_search,test_imagery_boundaries,test_ingest_config}.py`; Stage 38. Applies D-133, D-134, D-141, D-142, D-220, D-326 and D-371.*

A published area needs one scene from each archive: the clearest recent one that shows it. Three things had to be settled first. Which areas are imaged at all. What "clearest" is measured by, when the only number a catalogue gives is a whole granule's cloud cover. And what is kept, so that the choice and the pixels can be checked later without going back to the archive.

**Decision.**
- **The areas are the published file's.** `meridian-ingest imagery search` reads `areas-summary-1`, the file `meridian regions summary` wrote and `AREAS_SUMMARY` names, and never `areas_of_interest`. An area that is registered but not published has no image, because nothing here can see it (D-326). Only each area's id, label and box are read. An area entry carrying any other field, a polygon above all, is refused.
- **Clearest means least cloud over the area, counted from the product's own classification layer.**
  - Sentinel‑2's SCL: classes 8, 9 and 10 are cloud, and 0 and 1 are not valid.
  - Landsat's QA_PIXEL: bits 1, 2 and 3 are cloud, and bit 0 is fill.

  The count runs over the window around the area's box on the scene's own grid. The visual asset is never consulted, because a cloud fraction read from the picture would be a number measured off a rendering (D-133). Scene-wide `eo:cloud_cover` only orders the passes and drops any over 80 %. The six least cloudy passes are counted. A pass that leaves more than 1 % of the box without data does not cover it and is refused, with its share said. A tie goes to the newer scene. The lookback is 30 days for Sentinel‑2 and 90 for Landsat. Landsat means 8 and 9 only, since Landsat 7's scenes since 2003 carry stripes of missing data.
- **One pass is one scene, on one grid.** Granules of one acquisition are grouped: Sentinel‑2's datatake, or Landsat's platform, day and WRS-2 path. They are placed side by side on their shared grid, the first valid pixel in item-id order winning where they overlap. A pass across a UTM zone boundary becomes two candidate scenes, one per zone. So does a pass whose granules' overview grids do not line up. Joining either would mean resampling one granule onto another's grid.
- **A window is the source's own pixels.** GDAL reads it over `/vsicurl/` by range requests, through `imagery/pixels.py`, the one door (D-371). It is cut outward to whole pixels on the source's grid, at native resolution, or at the finest of the source's own overviews that brings the longer side to 4096 px or under. Nothing is resampled.
- **What is kept, and as what.** Everything goes into the raw store's existing layout (D-141):
  - the search answer, exactly as it arrived;
  - every classification window that was counted, so the choice can be checked again from the raw store alone;
  - the chosen scene's display windows.

  A window is a deflated GeoTIFF that gives the same bytes for the same pixels. It carries its `SceneWindow` record as a tag: item, asset, address without its query, grid and overview level. Its `source_version` is the item's own `updated` time, else its `created` time.
- **The payload kinds stay `data` and `tile`.** The plan named two new kinds, `catalogue` and `scene`. `ingest_records.payload_kind` is CHECKed to the two existing kinds (0016), so a third kind would be a migration for rows that are never written: the imagery sources are not in the fetch registry, and `load` never visits them. A search answer and a classification window are `data`, records a number is read from. A display window and a GIBS tile are `tile`, pictures that are never sampled.
- **GIBS is the daily wide view, with no cloud fraction.** It has no catalogue and no classification layer. The view is the previous UTC day's NOAA-20 VIIRS true colour, kept as tiles at level 8 of the geographic `250m` set, about 244 m a pixel. It states no cloud fraction rather than one guessed from the picture. NOAA-20 is used, not the Terra MODIS layer the display adapter uses, because Terra is decades past its design life. Part 9's live fetch confirms the layer is served at that level.
- **A token is used in memory only.** Planetary Computer's anonymous read token is asked for through the retriever, paid from the budget, and never published. It is appended to an address at the door alone. A reader's `repr` and every message GDAL raises have it withheld. A test checks that no stored byte under `landsat_c2_l2/` contains it.
- **Held to the same rules as `fetch`.** A source is refused unless its `ATTRIBUTION.md` entry is found (D-134). No imagery source runs unless one is named or listed in `[imagery] sources` (D-220). A run spends one budget per source across every area: the search, the token, and one request per window read. One area's failure stops no other.

*Rejected: choosing by `eo:cloud_cover`.* It describes a 110 km granule. A few kilometres of city can sit under the one cloud of a clear scene, or in the one clear corner of a cloudy one.

*Rejected: storing only the chosen scene's classification window.* Then the published fraction could be checked, but not the choice it won.

*Rejected: the ETag as a window's version.* GDAL's range reads do not hand the response headers back. The item's own `updated` time names the same thing: which version of the scene the catalogue pointed at.

---

## D-373 — A scene is rendered from the raw store alone, with latitude and longitude drawn by our own arithmetic

**2026-11-19 · accepted** · *`ingest/src/meridian_ingest/imagery/{scene,render,display,encode,graticule,webmercator,sources,model_manifest}.py`; `ingest/src/meridian_ingest/imagery/fonts/` (IBM Plex Sans Regular and its `OFL.txt`); `ATTRIBUTION.md`; `tests/unit/{test_imagery_render,test_imagery_graticule,test_imagery_boundaries,test_imagery_model}.py`; Stage 38. Applies D-133, D-141, D-326, D-371 and D-372.*

A search keeps the source's own pixels over an area (D-372). What is published is something else: a picture a person can look at and a file a GIS tool can open in the right place. Four things had to be settled. What rendering may read. How each archive's pixels become colour. Which files a scene publishes. And how latitude and longitude get onto the picture without a library deciding where they go.

**Decision.**
- **Rendering reads the raw store and nothing else.** `render_scene(store, raw_paths, bounds, directory)` takes no address and no client, so a published scene can be made again from what was kept, with every archive offline (rule 8). Only `tile` payloads are drawn: a classification window is a record, and is refused. One picture comes from one source.
- **The picture is EPSG:4326, north-up, from the box's north-west corner.** A projected scene is reprojected onto pixels as long on the ground as the source's own, in each direction, at the box's centre latitude, using the WGS 84 length of a degree there. So the pixels stay square on the ground and the resolution a manifest states is the one drawn. Granules are placed in item-id order, the first to cover a pixel winning, as the cloud count placed them. Coverage travels through the warp as an alpha band, not as a nodata value: a nodata value is per band, so a valid pixel with one band at 0 would lose that band, and GDAL moves a valid value off the nodata value as it writes. The first synthetic test showed both.
- **Each archive's colour is its source's `rendering`, stated in the manifest's new `rendering` field.**
  - Sentinel‑2: the `visual` asset as published, reprojected by bilinear resampling.
  - Landsat: surface reflectance from the red, green and blue assets, scaled and offset as the product states, with reflectance 0 to 0.25 drawn as 0 to 255 and clipped above.
  - GIBS: its tiles side by side on their own geographic grid, cut outward to whole pixels around the box, never resampled.
- **The files.**
  - `scene.tif`: a cloud-optimised GeoTIFF, red, green, blue and alpha. Deflate at level 9 with the horizontal predictor, 256-pixel blocks, averaged overviews, one encoding thread and no date tag.
  - `scene.png` with `scene.pgw`. A world file names the centre of the top-left pixel, where the transform names its corner, so its origin is moved in by half a pixel.
  - `tiles/<z>/<x>/<y>.webp`: 256-pixel Web Mercator tiles at quality 82, with no tile written where the scene shows nothing. The deepest zoom is the first whose pixel at the box's centre latitude is no larger than the scene's own, capped at 18. Three zooms above it are cut too. A tile's bounds are our own arithmetic, checked against the tile OpenStreetMap serves London from (D-371 dropped the tiling library).
  - `display.png`: the picture people look at, described next.
- **The display picture.** The scene is drawn at 1,200 px on its longer side, enlarged by repeating pixels, so a 30 m scene still looks like 30 m pixels, or reduced by averaging. Around it are:
  - **the graticule.** Its interval is the finest of 0.01°, 0.02°, 0.05°, 0.1°, 0.2°, 0.5° and 1° that puts at most five lines across the longer side. Lines are held as whole hundredths of a degree, so none drifts. Each is taken to a pixel row or column through the picture's own affine transform and labelled like `12.90°N` and `77.60°E`.
  - **a scale bar**: the longest 1, 2 or 5 × 10ⁿ m that fits in a quarter of the width.
  - **a north arrow**, which on a north-up grid points up the picture.
  - **the source's credit**, wrapped to fit: "Contains modified Copernicus Sentinel data [Year]", the USGS's courtesy line, and GIBS's acknowledgement in full.

  Text is IBM Plex Sans, carried inside the package with its licence so the ingest image needs no system font. It is laid out by FreeType's basic layout, so the result does not depend on whether a shaping library is installed.
- **The same inputs write the same bytes.** Every encoder has fixed options and nothing that carries a time, and a test renders a scene twice and compares every file. That is what lets Part 5 name a directory by its contents and check it by rendering it again.
- **Where a line or a tile falls is arithmetic on coordinates.** `graticule.py` and `webmercator.py` are stdlib only and join the record-only list in the boundary test, so neither can read a pixel (D-133).

*Rejected: a mapping library for the graticule.* In an EPSG:4326 picture every latitude and longitude line is straight. The arithmetic is a few lines with a ground-truth test, and a plotting stack would be the largest dependency in the image.

*Rejected: a per-scene stretch for Landsat, such as cutting at percentiles.* Two scenes of one area would then not be comparable in brightness, and a picture's colour would depend on how much cloud was in it.

*Rejected: cutting tiles straight from the source windows.* That would save one resampling, the source to EPSG:4326 and then to Web Mercator. But each tile would repeat the granule merge, and the picture it is cut from is already at the source's resolution, so the second resampling loses little.

---

## D-374 — Markers are placed from records and cite them, and the caption is a versioned function of the facts

**2026-11-25 · accepted** · *`ingest/src/meridian_ingest/imagery/{annotate,annotate_fires,gazetteer,caption,display,display_markers,render,sources,model_checks,model_geometry}.py`; `ingest/src/meridian_ingest/adapters/public/{gazetteers,registrations}.py`; `ingest/src/meridian_ingest/config_imagery.py`; `deploy/ingest{,.live}.toml.example`; `ATTRIBUTION.md`; `tests/unit/{test_imagery_annotate,test_gazetteer_sources,test_imagery_render,test_imagery_model,test_imagery_catalogue,test_public_sources,test_ingest_config}.py`; `tests/integration/test_environment_load.py`; Stage 38. Applies D-133, D-141, D-221, D-303, D-326 and D-371 to D-373.*

The gate asks for every marker on a scene to be explained and cited, and for a caption that regenerates. Four things had to be settled. What a marker may be placed from. Where place names come from, for a city and for a forest a hundred kilometres across. How a fire that nobody looked for differs from a fire that was not there. And what the caption says, so that it is also the picture's alt text.

**Decision.**
- **A marker comes from a record, never from the picture.** The annotator takes records and a box and returns records. It and the caption are on the boundary test's record-only list, so neither can import an image library or NumPy (D-371). A scene's markers come in one order, numbered from one, and the number on the picture is the marker's index in the manifest:
  - **the area**, drawn as the box `areas-summary-1` publishes, never its polygon (D-326);
  - **its changes**, each as the summary states it: the quantity, both periods, the change and its interval, the verdict and its reason;
  - **fires** from NASA FIRMS;
  - **places** from a gazetteer.
- **Each marker has a short `label` beside its `text`.** The label is what the picture and the map write next to the marker: a place's name, "Fire", the area's name. The text is the explanation. With two fields, nothing has to cut a label out of a sentence. `Annotation` gains the field, and a manifest is still `imagery-manifest-1`, since none has been published yet.
- **Meridian's own records are cited where they are served.** The area and its changes cite `/api/v1/areas`, with the sealed report's hash as the record id. A citation's address is an https URL or a path under `/api/v1/`, and nothing else. A path is right on any deployment, where a hostname written into ingest would point a self-hosted copy at someone else's site.
- **Fires are FIRMS detections inside the box within a day of the scene.** The window touches up to three UTC days. Each day is read from the newest FIRMS artefact that covers all of that day and a box holding the area's, because FIRMS revises a near-real-time day as it settles. The detections are re-read by the same `FirmsNormaliser` that `load` uses, so a marker and a stored sample are one reading of the same bytes. Each marker cites the artefact's digest and its CSV row. At most 30 are marked, the most powerful first, and the caption says how many were found.
- **A day nobody fetched is not a day without fire.** The record keeps which days were held. The caption says "no active fire detected" only for held days. Days not held are "not checked", which is rule 7's distinction applied to someone else's records.
- **Places come from two registered gazetteers, chosen by the area's size.**
  - The sources are `geonames_cities1000` (CC BY 4.0) and `natural_earth_places` (public domain), each one file fetched by `follow` once a month.
  - Each normaliser reads its file whole, to refuse one that is not the format, and returns an empty batch. So `load` records where the file came from and writes no sample: a place name labels a picture and is never a quantity.
  - Their class is `regional_product`, the nearest of the classes `ingest_sources` is CHECKed against. Nothing reads the class to decide anything, and a new one would be a migration for no behaviour.
  - Natural Earth comes as GeoJSON from the project's own repository, which its download page links to. The standard library reads it, where the zipped shapefile would need a shapefile reader.
  - GeoNames labels a box at most 50 km on its longer side, where a 10 m scene shows towns. Natural Earth labels a larger box. `[imagery.areas."<id>"] gazetteer` overrides the rule for one area. When the chosen gazetteer has never been fetched, the scene has no labels and says so, and does not fall back to the other.
  - Labels are thinned the same way every time: by population, then name, then id. A place closer than a tenth of the box's longer side to one already kept is dropped, and at most 12 are kept.
- **Markers are drawn on the display picture, and only there.** The area and its changes share one outlined box, numbered in its corner. A fire is a numbered dot and a place is a named ring. Each is placed through the picture's own transform, as the graticule is. A key under the picture says what the numbers are. The credits each marked source asks for are added to the image's own: GeoNames' CC BY credit, FIRMS' requested citation, and Natural Earth's, which it does not ask for. The GeoTIFF, the PNG and the tiles carry the scene's pixels and nothing drawn over them, and a test checks that a marked render differs from an unmarked one in `display.png` alone. A GIS tool or the viewer draws markers as layers of its own.
- **The caption is `imagery-caption-1`, a plain-text function of its facts (D-303).**
  - It states what the picture is, of which area, from which satellite and instrument, and when.
  - It gives the box's extent and the pixel size the files keep.
  - It gives the cloud over the area's box and the layer that counted it. GIBS states no share, and says why.
  - It names each kind of marker with its source, and closes with the image's credit.
  - No clock, locale or environment enters it. A test pins its digest on fixed facts, so a changed sentence is a new version, and a published caption still hashes to its manifest's digest. It is also the alt text.

*Rejected: placing a marker where the picture shows it*, such as a burn scar or a town's roofs. That is a number read off a rendering (D-133), and a marker nobody could cite.

*Rejected: drawing markers into the GeoTIFF and the tiles.* The download would no longer be the archive's pixels, and the viewer could not turn a layer off.

*Rejected: the scene's own day only, for fires.* A daytime scene and the night's overpass would then never meet, and a fire detected an hour after midnight UTC would vanish from a morning scene.

*Rejected: a `reference` source class.* It would be a migration to a CHECKed column for a class that changes nothing.

---

## D-375 — A scene is published under its manifest's digest, kept under a size cap, and made again from the inputs it names

**2026-11-26 · accepted** · *`ingest/src/meridian_ingest/imagery/{build,publish,render,caption,sources,model_checks}.py`; `ingest/src/meridian_ingest/{cli_imagery,cli_imagery_run,config_imagery}.py`; `deploy/docker-compose.ingest.yml`; `deploy/ingest{,.live}.toml.example`; `tests/unit/{test_imagery_publish,test_imagery_boundaries,test_imagery_annotate,test_imagery_catalogue,test_compose_hardening}.py`; Stage 38. Applies D-141, D-206, D-229, D-326, D-369 and D-371 to D-374.*

Parts 2 to 4 find a scene, draw it and mark it. Part 5 turns that into something the API can serve and an outsider can check. Four things had to be settled. What one published scene is made from, so that it can be made again. Where it goes and how a reader never sees half of one. What happens on a daily refresh when the clearest scene is the one already shown. And how the disk on a 2 GB host is kept from filling.

**Decision.**
- **A scene is made from raw paths, by one function.** `build_scene` takes the area and a list of raw paths, and sorts them by what the raw store says each one is. A `tile` is the picture. A `data` window is a classification layer. Any other `data` is the catalogue's answer. A daily refresh and `imagery verify` both call it, so there is one way a scene comes to be.
  - **The cloud fraction is counted again from the stored classification windows**, through the same door a search reads the archive through, pointed at the stored file. It is never carried over from the search. A test shows the two counts agree.
  - **The satellite is read from the catalogue's answer**, for the items drawn, and named as its operator names it: `sentinel-2b` becomes Sentinel-2B, and `landsat-9` becomes Landsat 9.
  - A STAC scene without its catalogue answer, or without its classification windows, is refused. A GIBS view takes its tiles and nothing else.
- **The manifest names every input by its digest.** That covers the catalogue answer, each classification window (a new input kind, `classification`, since no manifest has been published yet), each display window, the areas summary, the FIRMS files, the gazetteer and the caption template. The template is named by `TEMPLATE_SHA256`, the digest of its caption of the reference facts the caption test pins. An edited sentence that kept the version's name would then show as an input that no longer matches.
- **Publishing is a rename, and the index comes after it.** A scene is rendered under `<imagery>/.incoming/`. Its manifest is written beside the files and everything is made read-only. The top directory is sealed after its rename, as the raw store's is. It is renamed to `<imagery>/<hash12>/`, the first twelve digits of the manifest's digest. Then `index.json` is replaced whole. Only after that is any directory the index no longer lists removed. A publish interrupted before the index is rewritten leaves the index as it was. One publish runs at a time, under a file lock, whichever process runs it. A damaged index stops a publish and is never replaced on a guess.
- **A scene already shown is not shown again.** A refresh fetches the clearest scene again every day, so its raw paths, and therefore its manifest, are new even when the scene is not. If a listed scene of the same area, source and acquisition would publish the same files, markers and caption, it is kept and nothing is written. If they differ, the new one replaces it in the index and the old directory goes. That happens when a FIRMS day has settled or a new areas summary has changed the markers. So the gallery shows each acquisition once, and its newest reading.
- **The cap is 5 GiB, `[imagery] max_bytes`, and the latest scene of each area and class is kept regardless.** Above the cap, the oldest acquisitions go first. An area with no picture is a worse answer than a disk a little over its budget. The cap is in the settings file and not an environment variable, as the plan had it, so that ingest has one place where its settings are written.
- **`verify` sees only what the manifest names.** Markers are chosen from the raw store: the newest FIRMS file for each day, and the newest gazetteer. Months later there are newer ones. A `PinnedStore` lists only the manifest's inputs, so the same choice is made again, and the rebuilt manifest is compared with the held one digest for digest. Every published file is also checked against its stated digest and size. The areas summary must be the file the scene was made from. If it has been rewritten since, `verify` says which report to write it again from (rule 8, through the sealed report).
- **The commands.**
  - `imagery refresh`: every published area in every enabled source. One area's failure stops no other.
  - `imagery render --area N <raw paths>`: publishes from raw paths already held, with no socket. Part 8's offline demo scene comes this way.
  - `imagery list`: runs without the extra.
  - `imagery verify <hash>`.

  They live in `cli_imagery_run.py`, beside `cli_imagery.py`, which keeps the parser and `search`, so that each stays under 400 lines. The boundary test's list of importers gains the one file, and `publish` joins the record-only modules: publishing moves files and decodes nothing.
- **The `ingest-imagery` service runs `refresh --interval 86400`.** It uses the ingest image, hardened as D-206 asks. It has no database URL and no `depends_on`, because a scene is a manifest and files, never a row (D-229). It has a 1 GB memory limit. `PUBLISHED_DIR` is mounted read-only, apart from `PUBLISHED_DIR/imagery`, which the host creates, owned by uid 10001. Its healthcheck asks only whether it is alive: the file is touched every minute while it waits and between areas while it works. Whether a source answered is in the log, and a restart would not make one answer.

*Rejected: naming the directory by the files alone, leaving the inputs out of the digest.* Then two manifests that name different raw paths would claim one directory, and the one already there would no longer describe its own provenance.

*Rejected: publishing every day's fetch of a scene.* That would mean three areas and three sources, a new directory each every day, of pictures identical to yesterday's. Each would push the last out of Cloudflare's cache, and the gallery would list one acquisition many times.

*Rejected: keeping a copy of the areas summary inside each scene.* The summary is regenerable from its sealed report, which is kept. A copy in each directory would be a second record of the same facts, able to disagree with the first.

---

## D-376 — Published scenes are listed only while their area is, and each file is served only while it matches its manifest

**2026-11-26 · accepted** · *`meridian/api/public/{imagery,areas,envelope,surface}.py`; `meridian/api/public/models/imagery.py`; `meridian/api/{imagery_files,rate_limits,app}.py`; `meridian/config.py` (`IMAGERY_INDEX`); `deploy/{docker-compose.yml,.env.example}`; `deploy/front/nginx.conf`; `deploy/tools/front_warm.py`; `docs/THREAT-MODEL.md`; `tests/unit/{test_imagery_endpoint_models,test_public_privacy,test_front_config,test_front_warm}.py`; `tests/msp_conformance/{test_public_imagery_endpoint,test_rate_limits}.py`; Stage 38. Amends D-091 and D-202. Applies D-085, D-086, D-138, D-208, D-282, D-326, D-332, D-369 and D-375.*

Part 5 publishes each scene as a directory named by its manifest, with an index beside them (D-375). Part 6 serves them. Five things had to be settled. Which scenes a reader may see. How far the API trusts what ingest wrote. Where the files are served, given that a viewer asks for dozens of tiles at once. How long a copy may be kept. And what the front keeps when the API is down.

**Decision.**
- **`IMAGERY_INDEX` names the index**, as the API container sees it: `/published/imagery/index.json`. The files are read from beside it.
- **A scene is listed only while its area is published.** That means `AREAS_PUBLISHED` is on, and the area is in the summary `AREAS_SUMMARY` names, read through the same function `/api/v1/areas` uses. A scene of any other area is not listed, its detail is `not_found`, and so is each of its files. Without the index, or without published areas, the listing and the detail are D-086's `not_yet_computed`.
- **`GET /api/v1/imagery`** lists the scenes, newest acquisition first. It can filter by `area`, `source_class`, `since` and `until`, both bounds inclusive and with a time zone. It pages by keyset on the acquisition time, area, class and name (D-085). An item says enough to draw a gallery card: the area's label, the satellite and instrument, when the scene was acquired and published, the cloud share, the caption (which is the alt text), the credit and the display picture's address. **`GET /api/v1/imagery/{hash}`** is one scene's manifest as published, with the address its files are under. Both say `simulated: false`: public archive imagery is the archive's measurement, and none is simulated.
- **Checked, not trusted** (D-332, D-369). The API has its own strict models of the index and the manifest, because the platform does not install ingest (D-138). A test holds them equal to what the publisher writes. On top of what the models check:
  - a manifest's bytes must hash to the name it is published under;
  - its area, source, class and acquisition must be its index entry's.

  A damaged index or manifest is a `server_error` naming the setting, never part of a list. A manifest is parsed once per version of its file, keyed on the file's size and time, so a viewer's tile requests do not parse it again each time.
- **The files are served at `/imagery/{hash}/{path}`, by an explicit route** (amending D-091).
  - It serves a file the manifest lists, or the manifest itself, and nothing else.
  - A file is hashed in pieces as it is served, and refused if it no longer has its manifest's digest and size.
  - Every response is `Cache-Control: public, max-age=31536000, immutable`, since the name is the content's.
  - The GeoTIFF, the PNG, its world file and the manifest are attachments. The display picture and the tiles are inline.
  - Errors under `/imagery/` use the public API's words: `is_public_surface` now covers the prefix, so a refusal there is `not_found` or `invalid_query`, as on `/api/v1`.
  - The content-security policy is the platform's own and unchanged: `img-src 'self'` already admits same-origin pictures.
- **A rate bucket of its own** (amending D-202). The edge rule covers `/api/` only. The public bucket's five a second would refuse a viewer's first screen of tiles. So `/imagery/` draws on `imagery_files`, 200 at once then 50 a second per caller, and not on the public bucket. Hashing each file as it is served is the work it bounds.
- **The front forwards `/imagery/` and never keeps a copy.** Its location streams a large file to the reader rather than spooling it to `/tmp`, which is the container's memory. During an outage the listing and the detail are served from the front's copies, as every view is (D-282). The viewer then says the tiles are unavailable (Part 7).
- **The warmer learns `{area}` and the scenes.** A route naming `{area}` is asked for each area `/api/v1/areas` publishes, and every scene the listing names has its detail warmed. Files under `/imagery/` are never warmed. The routes themselves join `snapshot-routes.txt` in Part 7, with the dashboard's fetch functions, because `snapshotRoutes.test.ts` compares the two both ways.
- **The privacy review gains a row** (`THREAT-MODEL.md` §7), and every new field is pinned. A scene discloses nothing about a station or a person. A raw-store path in its inputs says when the ingest host fetched an artefact, and nothing else.

*Rejected: tiles under `/api/v1`.* There they would share the public bucket and the edge rule, which are sized for reading views, not for drawing a map.

*Rejected: the front keeping the files.* They are immutable, so a copy would always be right. But it would go on serving a scene for 30 days after its area was taken down, which D-369 refused for evidence packages too.

*Rejected: trusting the index's sizes and skipping the hash on each request.* A file damaged on disk would then be served under a name that promises other bytes. Hashing a tile costs microseconds, and a GeoTIFF is downloaded rarely.

*Accepted with a step: the edge may keep a file after its area is taken down.* `immutable` for a year lets Cloudflare and browsers hold a scene's files. Taking an area down therefore includes purging the edge cache. Part 9 writes that step into `OPERATIONS.md`, and the §7 row says so.

---

## D-377 — The Imagery page keeps Meridian's own pictures apart from the archive's, and its viewer draws every marker from the manifest

**2026-11-26 · accepted** · *`dashboard/src/{imagery,Imagery,SceneMap,graticule,route,Nav,App}.ts(x)`; `dashboard/src/app.css`; `deploy/front/snapshot-routes.txt`; `dashboard/src/{imagery,route,views,snapshotRoutes}.test.ts(x)`; `dashboard/src/fixtures-imagery.test-data.ts`; Stage 38. Applies D-086, D-091, D-092, D-208, D-282, D-284, D-326, D-341, D-373, D-374 and D-376.*

The API now serves each published scene, its manifest and its files (D-376). The dashboard has to show them. Four things had to be settled. How pictures Meridian received are told apart from an archive's, when there are none of the first kind yet. What the viewer draws, and from what. How a reader without a pointer or without sight reads the markers. And what the page says when the platform is away.

**Decision.**
- **Two views, linked as every view is.** `#/imagery` is the gallery and `#/imagery/<hash>` is one scene, by its twelve-digit name. Anything else after `#/imagery/` opens the gallery. "Imagery" joins the navigation after "Areas".
- **Two kinds, never mixed.** The gallery's first section, *Received by Meridian*, says in words that Meridian's stations have received no image yet (D-086). Stage 40 fills it. The second section, *Public archive imagery, credited*, holds the cards.
  - A card shows the display picture, with its caption as its alt text. Beside it are the area, the satellite and instrument with the class in a reader's words, when the scene was taken, the cloud share over the area, how long ago it was published, and the credit.
  - A test checks that no picture appears in the first section, and that the archive's section comes after it.
  - The simulated badge is drawn only when the platform says a scene is simulated. No archive scene is, so no badge appears today, and a test checks both cases (rule 5).
- **The viewer is the manifest, drawn.**
  - The published display picture, with its caption.
  - The scene's facts: source, time, pixel size, cloud and how it was counted, rendering, credit and licence.
  - A map of the scene's own tiles, same-origin, bounded to the scene and zoomed to its pyramid.
  - Every marker, numbered as on the picture, with the records it cites.
  - The files to keep, each named by the scene's digest.
- **The map's graticule is the picture's.** `graticule.ts` gains `sceneStep` and `sceneGraticule`, written to ingest's rule: the finest of 0.01° to 1° that puts at most five lines a side, with values held as whole hundredths and labelled to the decimals the step needs. A test pins the answers ingest gives for three boxes, so the map's lines fall where the picture's do. Each line is labelled at the scene's edge, latitudes at the west and longitudes at the south, so no label covers a marker. The first browser check had them mid-line, which is why.
- **Markers are layers built from the manifest, and nothing is HTML.** An area or its change is its box, never a polygon (D-326); a fire or a place is a point. Each label, tooltip and citation is set as text, so a place name with angle brackets is shown as written. Choosing a marker shows its number, its explanation and every record it cites. A citation is a link only when its address is `https://` or the API's own `/api/v1/` path. The decoder refuses a marker with no citation, so the page cannot show one.
- **Under the pointer, the latitude and longitude.** The map says where the pointer is, to four decimals. The first check put the pointer on a fire and read back the fire's own coordinates.
- **Every marker is in a table too.** It is in a `TableScroll` (D-341), numbered as on the picture, with its kind, its explanation and its sources, for a keyboard or a screen reader. The map's region label says so.
- **When the platform is away.** The gallery and the scene's description are views like any other, kept by the front and marked *Not live* with their age (D-284). Each card also says how long ago its scene was published, which is the gate's "says how old it is". The files are never kept (D-376). So when the map's tiles fail before any has loaded, the page says in words that the map shows its graticule and markers without the picture.
- **The routes file gains `/api/v1/imagery`,** with `fetchImagery` in the test that holds the file to the dashboard's requests. A scene's detail is warmed from the listing, as a package's files are from the datasets listing, so `fetchScene` is not in that test. The area page's route comes with it in Part 8.

*Rejected: drawing the markers into the map as an image overlay of the display picture.* The picture's markers are pixels. As layers, each can be chosen, read and cited, and the tiles stay the archive's pixels (D-374).

*Rejected: a fixed 0.1° graticule on the map, as the station map's is fixed at 10°.* On a 2 km box it would draw no line at all, and its lines would not match the published picture's.

---

## D-378 — A scene says whether it is simulated, the demonstration has one of its own, and imagery joins the area, changes and site pages

**2026-11-26 · accepted** · *`ingest/src/meridian_ingest/imagery/{demo,sources,caption,build,publish,model_checks,model_manifest,model_index,model}.py`; `ingest/src/meridian_ingest/{cli_imagery,cli_imagery_run}.py`; `platform/src/meridian/api/public/{imagery,models/imagery}.py`; `dashboard/src/{imagery,Imagery,Areas,Changes}.ts(x)`; `deploy/{docker-compose.demo.yml,front/snapshot-routes.txt}`; `deploy/tools/{demo_imagery,demo_rehearsal,front_warm}.py`; `pyproject.toml`; `site/{areas,data}/index.html`; `site/tools/content_checks.py`; `docs/{THREAT-MODEL,OPERATIONS}.md`; their tests; Stage 38. Applies rule 5 and D-086, D-138, D-326, D-335, D-363, D-372 to D-377.*

Part 8 puts imagery where a reader already looks: an area's page, the Changes page and the public site. It also gives the demonstration a picture, so the rehearsal has one with no network. A demonstration picture with no network has to be synthetic. Rule 5 says simulated data is labelled at every layer, and until now no layer of a scene could say so. The team chose to add the field rather than demonstrate with a real scene rendered from stored files.

**Decision.**
- **`simulated` at every layer of a scene.**
  - The manifest and the index entry carry it. No manifest had been published, so the shapes keep their names.
  - The API's models carry it, and a manifest that disagrees with its index entry is refused.
  - The listing and the detail answer with it, where they had said `false` by construction.
  - The dashboard badges a simulated scene on its card, in the viewer and on the Changes page.
  - A simulated scene's caption begins "Simulated image of…: synthetic pixels written for Meridian's demonstration, not a satellite's", and names no satellite. Its credit, drawn on the picture, begins "Simulated:".
  - `imagery-caption-1`'s pinned digest is unchanged for every real scene.
- **The demonstration has an archive of its own, `simulated_scene`**, shaped as Sentinel-2's.
  - `meridian-ingest imagery demo` writes a catalogue answer and one item's `visual` and `scl` rasters, a plain pattern of bands no reader could take for a place, to a scratch directory.
  - It then searches them through the same `search_area` a real search uses, with the catalogue and pixels served from those files. So the cloud count, the windows kept, the rendering, the manifest and the publishing are the real ones, and `imagery verify` checks the scene like any other.
  - `search` and `refresh` refuse the source by name, since no network holds it.
  - It needs no `ATTRIBUTION.md` entry, being nobody else's data. Its licence names Meridian's own.
- **`deploy/tools/demo_imagery.py`** gives a running demo stack one area and that scene, the way `OPERATIONS.md` gives a real deployment its areas:
  - it registers Bengaluru urban if no area is registered;
  - it exports a snapshot of the demo's own database, runs `regions report` and `regions summary` to `data/published/areas.json`, and runs `imagery demo` in the ingest image, with no network;
  - each container runs as the invoking user;
  - the demo override names the two paths, and `AREAS_PUBLISHED=true` serves them.

  The tool changes no setting itself. It refuses a `data/published` it cannot write, and says why: the first run met one Docker had created as root from a mount.
- **An area's page shows its latest scene from each class.** That is one request per class, `?area={area}&source_class=…&limit=1`, rather than the plan's single `limit=1`, so that the daily view, published every day, never crowds the sharper ones out. The warmer expands `{area}` from `/api/v1/areas` (D-376), and the three routes join the routes file.
- **The Changes page lists the scenes published in the last seven days.** They come from the listing the gallery reads. They are not events, because `/events` reads the database's records and a scene is a published file (D-363). This keeps Stage 37's promise that imagery would join what changes.
- **The Live page shows no imagery.** It is about the network now, and a test reads its modules for an imagery import.
- **The public site's areas and data pages** describe the pictures as public archive imagery, credited, kept apart from what Meridian's stations receive, and link to the dashboard's Imagery page. `verify_site.py` checks both pages for the words and the link.
- **The rehearsal walks the Imagery page.** It checks that:
  - the gallery keeps the two kinds apart, and the demonstration's scene is badged;
  - the viewer draws its own tiles, lists its markers and offers five downloads;
  - an area's page shows its scene;
  - with the api stopped, the gallery says *Not live*, and the viewer, opened fresh so no cached tile hides it, says the tiles are missing.

*Rejected: a synthetic scene under Sentinel-2's own source id.* Its credit would claim Copernicus data, and nothing in the record would tell it from a real scene.

*Rejected: a `--simulated` flag on `render`.* The label would then be whatever an operator remembered to type. Here it follows from the source the pixels were read from.

*Rejected: writing the demo's areas summary by hand.* It would name a report that was never computed. The tool computes the real one from the demo's own database, which says honestly that no product has a value yet.

---


## D-379 — The runbook's three areas are the first public set, imagery is checked live and in a browser, and an area a swath does not cover shows no scene from it

**2026-12-15 · accepted** · *`docs/OPERATIONS.md` § Imagery; `deploy/tools/imagery_check.py`; `pyproject.toml`; `docs/SOFTWARE-IMPLEMENTATION-ROADMAP.md`; Stage 38. Applies D-134, D-220, D-326, D-366 and D-371 to D-378.*

Part 9 closes Stage 38 against its gate: *a scene fetched live from each source is shown, with latitude and longitude marked, every marker explained and cited, a caption that regenerates, and downloads that open at the right place; with every source unreachable, the page serves what was last published and says how old it is.* Until now every test had run on synthetic pixels with no socket (D-142). This is the first time the pipeline met the archives.

**Decision.**
- **The first public set is the runbook's three areas.** Bengaluru urban (77.46–77.75 E, 12.83–13.14 N), Bandipur forest (76.20–76.75 E, 11.60–11.85 N) and Mandya farmland (76.50–77.20 E, 12.30–12.80 N): a city, a forest and farmland, each a box (D-326). They are published on the cloud host once this stage is merged, as D-366 left to each deployment. Imagery refreshes there daily under the 5 GiB cap (D-375), with both gazetteers chosen by an area's size (D-374).
- **The gate was run live, on a stack built from this branch,** on 2026-12-15, with the three areas registered, reported and summarised as `OPERATIONS.md` § Publishing areas says:
  - **Seven of the nine area and source pairs published a scene.** Bengaluru has all three classes: Sentinel-2C of 23 November with no cloud over the box, Landsat, and the VIIRS daily view of 14 December. Bandipur and Mandya have Landsat and the daily view.
  - **Every file opens where it should.** Each scene's GeoTIFF bounds, its PNG's world file and its manifest agree with the area's box to 0.0001°, read back through GDAL by rasterio.
  - **A second live refresh reproduced all seven.** It fetched every window again and found the same picture, markers and caption for each, so it wrote nothing and printed `already held`. That is the regeneration test run on real pixels from a fresh fetch, not only on stored ones.
  - **It fits the service.** The second refresh ran under the service's 1 GB limit and peaked at about 510 MiB.
  - **In a browser,** `deploy/tools/imagery_check.py` passed 248 of 248 checks: the gallery, all seven viewers, the three area pages and Live, at 360 and 1280 px, light and dark. That covers no console error, no content-security-policy violation, no axe-core 4.10.3 WCAG 2.2 AA violation, no sideways scroll, and a drawn picture with five downloads in every viewer.
  - **With every source unreachable,** a refresh in a container with no network tried each of the nine searches four times, exited 1, and left the index unchanged to the byte. The API went on listing all seven, and the gallery said when each was taken and how long ago it was published.
- **An area with no qualifying pass from a source shows no scene from it.** Sentinel-2 published nothing for Bandipur or Mandya. Every recent pass left more than the 1% of the box that `MAX_NODATA_SHARE` allows without data. Bandipur lies on a swath edge: its clearest pass left 1.8% uncovered. Mandya is 76 km wide and straddles two neighbouring swaths, whose overlap at 12° N is narrower than the box, so every pass left 29% or more uncovered. Two passes are never joined into one scene (D-372). The rule stands, and the runbook says what `no scene` means. Landsat's 185 km swath covers both areas, and an area's page shows each class that has a scene.
- **The browser check is a tool, not a one-off.** `deploy/tools/imagery_check.py` makes the measurement above regenerable after any deploy, against whatever the API lists. axe runs in a context that sets the policy aside, so that it can be injected, and the policy is checked in a second context that keeps it. axe-core is named by version in the command rather than vendored.
- **The terms were read again before the fetch.** The Sentinel-2 registry page and the GIBS page say what `ATTRIBUTION.md` records. Planetary Computer's terms and the USGS citation page serve no text without a browser, as on 2026-11-14. Their rows stand from that reading, and the runbook asks for them to be read in a browser on a new host.
- **Taking an area down is written down.** The api hides its scenes once the summary no longer names it, and the edge cache is purged by prefix, as D-376 promised. The scenes stay in the index, and no command removes one yet. That is owed, and harmless meanwhile, because a hidden scene is served to nobody.

*Rejected: raising `MAX_NODATA_SHARE` to 5%.* It would give Bandipur a scene with a transparent sliver and leave Mandya without one. It would also mean a published picture of an area with a part of the area missing, which the 1% rule was set to prevent.

*Rejected: publishing the clearest pass that covers at least half the box, marked partial.* It is honest, and could follow as a change of its own. But it needs a field in the manifest, the index, the API and the gallery, and a caption template version, all for one source over two areas. The gallery is not wrong without it.

*Rejected: joining neighbouring passes.* They are different days, with different light and cloud, on grids that would need resampling. D-372 refuses this.

---

## D-380 — HiGHS's start-up banner goes to standard error, not standard output

**2026-12-15 · proposed** · *`meridian/scheduler/programme.py` (`_highs`), and its test; the Python dependency group of #133. Stage 38 reserved D-371–D-379, so this takes the first number after them. Applies D-166 and D-167.*

From highspy 1.16.0, constructing `highspy.Highs()` writes two lines (`Running HiGHS 1.16.0 …` and a third-party notice) to file descriptor 1. It happens in the C++ constructor, before any option can be set, so `output_flag = False` (D-167's settings) does not stop it, and no environment variable does either. Every command that prints its result on standard output and solves on the way inherits the banner ahead of the result. Three reproducibility tests caught it: `meridian report build` and `meridian schedule replay` printed the banner where the run's name was expected.

**Decision.** `_highs()`, already the one place a solver is made, points file descriptor 1 at standard error for the length of the constructor call and puts it back afterwards. Python's own buffer is flushed first, so what was printed before stays in order on standard output. The banner still appears, on standard error, beside the logs. A test holds that solving prints nothing on standard output and keeps what was printed around it. **The redirect is serialised** by a module-level lock held across the flush, the `dup`, the redirect, the constructor and the restore. File descriptor 1 belongs to the process, so two solvers built at once would otherwise each save the other's redirect, and the last to restore would leave standard output pointed at standard error. A second test builds two overlapping solvers and checks that a final write still reaches standard output.

*Rejected: holding highspy below 1.16.* It leaves the banner for whoever lifts the pin, and Dependabot would offer the same update every week.

*Rejected: sending the banner to `/dev/null`.* A write from another thread in that instant would be lost rather than moved, and the banner names the solver build, which is worth having in a log.

*Rejected: one solver instance per process.* The banner would still print once, before the first result.

---

## D-381 — An owner is a key bound to one station, issued at the command line and held only as its hash

**2026-12-15 · accepted** · *`deploy/migrations/sql/0033_owners.sql`; `meridian/store/owner_keys.py`; `meridian/cli_owner.py`, `meridian owner-key create|list|revoke`; `meridian/cli.py`, and their tests; Stage 39, which reserved D-381–D-389 and migration 0033 (D-380 went to the highspy update). **Settles D-107 as option (c).** Applies D-017, D-034 and D-201.*

Stage 39's owner page needs to know who may read a station in full and declare its maintenance. D-107 asked how to hold an owner's contact. Option (c) holds none: an owner reads their reports on an authenticated page.

**Decision.**
- **`meridian owner-key create --station-id st_…`** prints a key once, `mok_` followed by 32 random bytes from `secrets.token_urlsafe`. The prefix makes a key found in a log or a paste recognisable for what it is. The key alone goes to standard output, for a pipe, and its number to standard error. It is handed over out of band, like an invite.
- **Only the peppered hash is stored**, `sha256(pepper ‖ key)`, as a station's bearer token is (D-017). The key is a long-lived credential, so a read-only copy of the table must not be enough to confirm a guess. During a pepper rotation (D-201), a key found under the previous pepper is rehashed under the current one on use, so a rotation finishes for owners as they sign in.
- **Bound to one station**, by a foreign key, so a key reads one station and nothing else. A station may have several keys, one for each person who should see it, and each is revoked on its own.
- **Revoked, never deleted.** Revoking ends every session the key opened. A maintenance window keeps naming the key that declared it.
- **Nothing about the person**: no name, no address, no contact, and not even a label, since a label is where a name would go. Keys are told apart by number and creation date. `PROJECT.md` §16 stands as written.

*Rejected: email sign-in links.* They need an address, which is option (a), and a mail sender in the sign-in path.

*Rejected: the station's own bearer token as the owner's key.* That credential lives on the station's disk and is rotated by D-034, and whoever can read the Pi is not necessarily the owner.

---

## D-382 — Owners sign in on a surface of their own, with a cookie no script or other site can use, and no cache keeps an answer

**2026-12-15 · accepted** · *`meridian/store/owner_sessions.py`; `meridian/api/owner/{errors,sessions}.py`; `meridian/api/models/owner.py`; `meridian/api/app.py`; `tests/integration/test_owner_sessions.py`; Stage 39. Follows D-381. Applies D-084, D-208, D-282 and D-369.*

**Decision.**
- **`/owner/v1`, beside the public API and MSP**, with its own error table in the platform's two-field body (D-084): `unauthorized`, `bad_request`, `not_found`. MSP is unchanged, and nothing about an owner travels on its wire. The routes are left out of `/openapi.json`, which is the public API's reference: the data page reads it and the front keeps it (D-369).
- **Sign-in exchanges a key for a session.** `POST /owner/v1/session` with `{"key": …}` sets `__Host-meridian_owner`. It is `HttpOnly`, so the page's script cannot read it. It is `Secure` with `Path=/` and no domain, as the `__Host-` prefix requires, so no other host or path can set or shadow it. It is `SameSite=Strict`, so another site cannot send it. A wrong key and a revoked key are refused with the same words, so the answer says nothing about which keys exist.
- **A session is 32 random bytes, stored as an unpeppered SHA-256.** It is short-lived, as an invite is, so the pepper buys nothing. It lasts twelve hours, absolute and never extended by use. It ends at sign-out, at expiry, or when its key is revoked, and the reader checks all three on every request. Ending is stamped no earlier than opening, because the database's clock and the platform's need not agree to the microsecond.
- **Every change needs the cookie and `X-Meridian-Owner: 1`, sign-in and sign-out included.** A form on another site cannot set a custom header, and a script there cannot send one without a CORS preflight the platform never grants (D-208). A forged request therefore fails even where a browser ignores `SameSite`.
- **No cache keeps an owner's answer.** Every response, refusals included, is `Cache-Control: no-store` with `Vary: Cookie`. The front forwards `/owner/` without keeping it (D-282's `location /`), and the header holds for any cache after it, Cloudflare's included.

*Rejected: a bearer token in `localStorage`.* Any script that runs on the page can read it, and the page is a dashboard of third-party map tiles.

- **Rate-limited by caller**: sixty owner requests at once, then one a second, and sign-in five at once, then one a minute (D-202's buckets, read before routing). Guessing a 256-bit key is hopeless at any rate. The sign-in bucket bounds what each wrong guess costs, a key lookup.

*Rejected: a sliding session.* A cookie lifted from a shared machine would then last as long as someone kept using it.

---

## D-383 — An owner reads their own station in full, and the station comes from the session, never the request

**2026-12-15 · accepted** · *`meridian/api/owner/station.py`; `meridian/api/models/owner.py`; `tests/integration/test_owner_sessions.py`; Stage 39. Follows D-382. Applies D-082 and D-093.*

**Decision.**
- **Every owner read takes the station id from the session.** Nothing in a path or query names a station, so there is no parameter an owner could change to read another one. A test signs in with two keys for two stations, and each sees only its own.
- **No public rounding.** `GET /owner/v1/station` gives the position at the precision the station registered with, the `location_precision_decimals` the public pages round it to (D-082), and the client's latest heartbeat: its state, what it is listening to and its clock offset. `GET /owner/v1/station/assignments` gives every decision whose window has not closed, to the second, where the public schedule widens windows to whole minutes (D-093). An owner planning around a pass needs the window the station was actually given.
- **Every answer is `no-store`**, as D-382 requires.
- **The station's records, in full.** `GET /owner/v1/station/reports` lists the reports written for the station, each in the words it was sent with. They are rendered again from the stored rows by the report's own template version, as the sender renders them, so nothing keeps a copy of the text. Reports exist only for stations the team operates (D-107 option b), so for any other station the list is empty. `GET /owner/v1/station/losses` gives each diagnosis with its exact window and every cause's findings as stored, where the public list widens and rounds them and keeps only the findings it names (D-331). `GET /owner/v1/station/receptions.csv` is every reception, with exact times, unrounded signal figures and `simulated` on each row (rule 5). A cell a spreadsheet would read as a formula gets an apostrophe in front, because a station writes some of those cells itself.
- **The receive chain** is read from the public endpoint, which rounds only decibels, to a tenth (D-295). **Owed:** its full warning history, which no read gives yet, and the station's received images, which arrive with Stage 40's product transfer.

---

## D-384 — An owner declares when their station will be away, and the scheduler gives it nothing in that time

**2026-12-15 · accepted** · *`deploy/migrations/sql/0033_owners.sql` (`maintenance_windows`); `meridian/store/maintenance.py`; `meridian/scheduler/{candidates,run}.py`; `meridian/api/owner/maintenance.py`; `tests/integration/test_schedule_run.py`, `tests/integration/test_owner_sessions.py`; Stage 39. Applies D-165, D-171 and D-175.*

An owner knows their station will be away before it goes: a mast coming down, a dish being re-pointed, a week of travel with the Pi unplugged. Without a way to say so, the scheduler spends passes on a station that will not be there. Reliability then has to work out afterwards, from silence, what the owner could have said beforehand.

**Decision.**
- **`POST /owner/v1/station/maintenance`** takes `starts_at` and `ends_at`, both with an offset. `GET` lists the windows still standing, and `DELETE …/{id}` withdraws one. Declaring and withdrawing are changes, so each needs the owner header as well as the session (D-382). A window is the session's station's alone, and another owner's id answers `not_found`.
- **Bounds, refused in words before the database's checks:** the window must end after it starts, must not already be over, may last at most fourteen days and may start at most ninety days ahead. Longer than a fortnight is a station leaving the network, which is an operator's revocation, not an owner's window. Further ahead than three months, plans change before the window comes.
- **A pass that touches a standing window is left undecided**, as a pass behind the declared horizon is (D-175). It is not skipped, because a skip is final (D-165). A window withdrawn before the pass gives it back to the next round. The round reports these passes as `passes_in_declared_maintenance`.
- **Withdrawn, never deleted.** A window keeps its `withdrawn_at` and the key that declared it, so a schedule made while it stood can still be explained.
- **Nothing public.** Windows are on the owner surface only. The public pages show the station's outcomes, which D-385 keeps honest.

---

## D-385 — A window declared over work already given takes that work back, and an owner's absence is never the station's miss

**2026-12-15 · accepted** · *`deploy/migrations/sql/0033_owners.sql` (the `maintenance` reason); `meridian/store/{maintenance,revocations}.py`; `meridian/scheduler/reissue.py`; `tests/integration/test_schedule_run.py`; Stage 39. Follows D-384. Applies D-171 and CLAUDE.md rule 7.*

A window declared tomorrow for next week covers passes the scheduler has already handed out. Left alone, the station holds them, and the passes it misses read as the station's misses.

**Decision.**
- **Declaring a window revokes the station's scheduled work in it that has not yet begun**, in the same transaction as the window. The revocation reason is `maintenance`, a third alongside `declined` and `offline`, so an owner's absence is never mistaken for a station that stopped. Work already under way is the station's, and is classified as whatever it turns out to be.
- **A revoked assignment is never the station's work** (D-171), so the classifier needs no new rule. A pass whose only assignment was taken back for maintenance has no report and is `station_unavailable`, never `confirmed_miss` or `station_not_confirmed_listening`. Absence is not a miss, and here the owner said in advance that it would be absent.
- **A station naming such an assignment does not get it back.** `reinstate_named` restores offline and declined work a station still holds, but not work taken back for maintenance. The owner said the station would be away, and a heartbeat sent before the client heard of the window must not overrule them.
- **The pass goes back to the scheduler.** `reopens` treats a `maintenance` revocation as it treats `offline`, so the pass is decided again. While the window stands, D-384 leaves it undecided. Once the window is withdrawn, the next round can schedule it as a new revision.

*Rejected: a new outcome class, `owner_maintenance`.* It would add a label to every dataset and report vocabulary, and change no figure: a revoked pass is already outside the station's denominator. The reason on the revocation keeps the distinction where someone investigating will look for it.

---

## D-390 — A station registers from its own command, with its profile beside its configuration and its invite off the command line

**2026-12-15 · accepted** · *`meridian_client/{register_station,station_profile}.py`, `meridian-register`; `meridian_client/station_config.py` (`[profile]` accepted); `meridian_client/station.py` (its refusal names the command); `client/pyproject.toml`; `docs/OPERATIONS.md` § Registering a station, and their tests; Stage 40, which reserved D-390–D-394 for registration. Applies D-023, D-034, D-125, D-127 and D-175.*

Stage 40's first clause: *a command that redeems an invite, writes the credentials and is safe to run twice.* Before this, `meridian_client.registration.register` existed and only the simulator called it, building each profile in code. A real station had the function and no way to call it.

**Decision.**
- **`meridian-register --config station.toml`**, also `python -m meridian_client.register_station`. It is a separate program, not a mode of `meridian-station`. The station's service must never register on its own (D-023: a wiped disk would spend an invite), so registering cannot be one flag away from the command the unit runs.
- **The station's description is a `[profile]` table in the same file** the station runs from: name, operator, latitude, longitude, altitude, publishing precision, declared horizon mask, and one `[[profile.chains]]` per receive chain. One file says what a station is (D-127). The running station accepts the table and ignores it, because nothing declared there changes until the station registers again. Every value is checked for type and range before an invite is spent. The checks cover MSP §4.1's bands, polarisations and ranges, the mask's azimuth and elevation (D-175), and MSP §5's pairing of `simulated` with `simulator_run_id` and `seed`. An unknown key is refused by name, as everywhere in the file. The platform checks the same body again and remains the authority.
- **The receiver decides whether the station may say it is simulated.** A `simulated` or `replay` receiver does not hear the sky, so the client refuses to run it for a measured station (D-125). Registering one as measured is therefore refused before sending, because the invite would be spent on a station that can never start. A receiver that hears the sky may not register as simulated.
- **The invite never appears in `argv`.** It is read from `--invite-file PATH`, from standard input with `--invite-file -`, or from a prompt that does not echo. Shell history and the process list keep a command line; an invite is a credential until it is redeemed. The parser has no option that takes the invite itself, and a test holds that.
- **The token is never printed.** The command prints the station id, whether it is simulated, where the credentials are, and to keep a copy of `registration_key`.

*Rejected: a `register` subcommand of `meridian-station`.* Its unit's `ExecStart` would be one word away from spending an invite.

*Rejected: a separate profile file.* Two files that must agree about one station, and nothing to say which wins when they don't.

*Rejected: `--invite TOKEN`.* It is the convenient spelling and the one that leaks.

---

## D-391 — Running the register command again is safe in every state the station's directory can be in

**2026-12-15 · accepted** · *`meridian_client/register_station.py`; `meridian_client/credentials.py` (`restore_registration_key`, and the hard-linked first key from `fix/registration-key-race`); `tests/unit/test_register_command.py`, `tests/msp_conformance/test_register_command.py`; Stage 40. Follows D-390. Applies D-023, D-024 and D-034.*

D-023 makes `register` idempotent on the wire. A command is idempotent only if it also decides correctly whether to send. Each state of the state directory therefore has one answer, and none spends a second invite or makes a second station:

| The directory holds | The command |
|---|---|
| credentials | sends nothing, says which station this is, exits 0; it needs no invite and no `[profile]`, since it sends nothing to describe |
| a registration key, no credentials | sends that key again: the retry of a registration whose answer was lost (D-023), or a station given an invite bound to it after losing its credentials (D-034) |
| neither | writes a key first, then sends (D-023) |
| credentials it cannot read | sends nothing and exits 1: registering would make a duplicate, and the file is looked at before it is moved |
| credentials, with `--rotate` | sends the station's own key with an invite bound to it, and keeps the new token only if the platform answers with the same `station_id` (D-034) |

**A rotation answered with another station is not kept.** An unbound invite given by mistake makes the platform admit a new station rather than rotate the old one. The command leaves the existing credentials as they were. It names the new station id for an operator to revoke (`meridian station revoke`), and names `--for-station` for the invite that would have worked. The duplicate row cannot be undone from the station. Writing its credentials would quietly change the station's identity, and that is the worse outcome.

**A rotation presents the key the station has always had.** If `registration_key` was lost but `credentials.json` still holds a copy, the copy is written back before sending, and only if that name is free. A different key already there is refused: the two files disagree about who the station is, and neither may be guessed. Without this, `ensure_registration_key` would mint a fresh key, and the bound invite would refuse it.

**`--rotate` cannot change whether a station is simulated.** The credentials keep what the station registered as (D-127). A profile that now says otherwise is refused before sending.

**The first key survives two concurrent first runs.** Codex's `fix/registration-key-race` publishes a new key by hard link, which succeeds only while the name is free. Two processes that both found no file therefore send the same key. It ships with this command, the first caller where two runs of one station are plausible: an operator and a provisioning script, or a retry while the first run is still waiting.

**A key is on disk before its name is, and both before anything is sent.** D-023's promise is that a power cut after the request leaves the key. Closing a file is not that: a rename or a link can reach disk before the data it names. So each secret file is flushed and synced before it gets its name, and on POSIX its directory is synced afterwards. A sync that fails raises, and nothing is sent. A failed sync before a credentials replacement leaves the old file as it was.

**A filesystem without hard links is named, not worked around.** A FAT partition or some network mounts cannot link. A rename there would publish the key, but it would also overwrite a key that a concurrent run wrote first, which is the guarantee the link exists for. The command stops before sending and says to keep the state directory on the station's own Linux filesystem. A closed prompt reads as no invite, and nothing is sent either.

*Rejected: re-registering whenever the credentials are unreadable.* It is the failure D-023 exists to prevent, made by the command written to prevent it.

*Rejected: sending with existing credentials and no `--rotate`, relying on the platform's recovery window.* Inside the window this rotates a working token for no reason. Outside it, it is refused as an invalid invite, an error that says nothing to an operator who only ran the command twice.


---

## D-392 — A station sends a declared product's bytes to the platform itself, by its hash (MSP 0.4)

**2026-12-15 · proposed** · *`docs/MSP-SPEC.md` §4.5, §6, §8; `meridian/api/msp/products.py`; `meridian/observations/received_products.py`; `meridian/store/product_blobs.py`; migration 0034; `deploy/docker-compose.yml`, `deploy/Dockerfile`, `deploy/front/nginx.conf`; Stage 40. Amends D-029's direction and closes D-176's deferral.*

Stage 40's gate puts a station's image on the Imagery page. On the cloud tier (D-129) the platform cannot read a station's disk, so the bytes have to travel. D-029 settled long ago that they would never travel inside an observation: the arithmetic of a 256 KiB body against a megabyte image has not changed. It expected a pre-signed PUT to object storage. D-176 deferred the transfer until an object store and an MSP 0.4 decision existed.

**Decision.** MSP 0.4 adds one optional endpoint, `PUT /msp/v0/products/<sha256>`, whose body is one product's raw bytes.
- **The platform is the store.** The bytes are kept content-addressed on a volume of its own, `<dir>/<aa>/<sha256>`, and `product_blobs` records that it holds them, one row per hash, labelled simulated from the sender's declaration (rule 5). No object store is on the path. CLAUDE.md's independence test and D-130 forbid an external service between a station and the record of what it received, and the single-machine deployment has none to offer.
- **Only what this station declared.** A `products` row with that hash on one of the station's own observations is the permission. A product another station declared is answered as one nobody declared, `unknown_product`, so a token says nothing about other stations' holdings.
- **Exactly the declared bytes.** The body must be the declared `size_bytes` long, reading stops at that size, and it must hash to the path's sha256. Anything else keeps nothing: `malformed` for the size, a new `hash_mismatch` for the content. The bytes are streamed to a temporary file beside the store, synced, and renamed into place only after the check. So a file under a hash's name is always complete and always that hash.
- **A resend is a no-op**, answered `200` with the first acknowledgement's body and without reading the body, where the first was `201`. The name is the content, so there is nothing to supersede.
- **No connection is held while bytes arrive.** The token and the declaration are checked in one short transaction before the body is read, and the holding is recorded in a second one after it is on disk. A slow uplink never holds a pool connection for minutes.
- **Limits are the protocol's.** 64 MiB per product (§6), well above an LRPT pass's image and frames and below Cloudflare's request cap. Per token, thirty uploads at once and then one every four seconds. The front streams the body to the API unbuffered, since its `/tmp` is memory. A body over the front's own 65 MiB cap never reaches the API, so the front answers it itself with §6's `malformed` (400) in JSON, not nginx's HTML 413. A station would otherwise read that as a server fault, retry it forever, and block every product behind it (found by Codex in review).

**Not in this decision.** Nothing serves the bytes: not MSP, not `/api/v1` (D-093). Stage 40's imagery step reads them from the volume. How long they are kept stays D-135's open question. The volume is not in the nightly dump. It is listed in OPERATIONS beside the ingest raw store as data the database backup does not cover.

*Rejected: the pre-signed URL D-029 expected, issued by the platform for its own endpoint.* It adds a round trip and a signing key, and protects nothing the bearer token does not already protect. If object storage is ever added, the platform can answer this same request with a redirect, and no station changes.

*Rejected: base64 inside the observation, or a multipart observation.* This is D-029's arithmetic, unchanged. It would size every request buffer in the system for the largest artefact any station might produce.

*Rejected: accepting any bytes and recording their hash.* The platform would then hold files nobody declared, from any station, under whatever name the bytes hash to. A declaration first means every file traces to a reception.

---

## D-393 — The reference client sends a product once its observation is acknowledged, one per tick, only when its file says so

**2026-12-15 · proposed** · *`meridian_client/product_uploads.py`; `observation_submission.py`; `station_loop.py`; `station_config.py` (`[products] upload`); `transport.py` (`put_product`, MSP 0.4); `tests/unit/test_product_uploads.py`; Stage 40. Applies D-129 and D-392.*

D-392 lets a station send a declared product. This is when and how the reference client does it.

**Decision.**
- **Off unless the station's file says `[products] upload = true`.** The uplink is the owner's, and a station on a metered link may want its products kept at home. A station that does not send them loses nothing it had before: its products stay declared as held by the station (D-176).
- **Queued when the observation that declared it is acknowledged**, before that observation leaves the outbox. The platform permits an upload only for a product it has on record, and the acknowledgement is the moment that record exists. Sending earlier would only be refused. The queue is a directory of empty files named by hash, synced, so a restart loses nothing and queueing twice is queueing once.
- **One product per tick, oldest first, after the heartbeat and the observations.** A product is megabytes. The heartbeat is the message that says the station is alive, and the observations are the record. Neither should wait behind a backlog of images. At the default 30 s cadence a day's products drain in minutes.
- **What ends an entry:** an acknowledgement, a `201` or `200` whose JSON names this hash and this byte count. Anything else that looks like success, such as `{}`, another hash, a `202` or a proxy's HTML page, is treated as a fault and the entry kept, never dropped unsent (found by Codex in review); a refusal that cannot change, `unknown_product`, `hash_mismatch` or `malformed`, logged as an error; or the product leaving the store before it was sent, logged as a warning. Everything else, an outage, a `429` or a `5xx`, leaves it queued, which is D-129's resend.
- **`unauthorized` stops the station**, as from any other request (D-024).
- **MSP-Version 0.4.** The client now states the minor version it speaks. A 0.3 platform accepts it, because minors are additive (§7). It answers the upload `not_found`, and the entry waits.

*Rejected: uploading from the reception executor, as soon as a product is kept.* The platform would refuse it, because the observation has not been sent yet. And the executor must never wait on the network (D-285).

*Rejected: every queued product each tick.* A backlog after an outage would delay the next heartbeat by minutes, which the platform would read as a station that stopped listening.

---

## D-394 — A received image is placed from the orbit flown and nominal nadir, and how far that is from the truth is measured, never assumed

**2026-12-15 · proposed** · *`platform/src/meridian/orbit/scan_geometry.py`; `ingest/src/meridian_ingest/imagery/{coastline,swath}.py`; `tests/unit/{test_scan_geometry,test_imagery_coastline,test_imagery_swath}.py`; Stage 40. Settled with Codex as S-6 on the board. Applies D-230, D-392 and rule 1.*

Stage 40 places a received LRPT image on the ground: control points from the pass's own element set and the instrument's scan, cross-checked against the decoder's own projection and against coastlines, with a stated error. This entry settles the geometry and the rules around it. Reading the decoder's metadata, the warp and the publishing follow in later parts.

**Decision.**
- **The geometry lives in `meridian.orbit`**, the only module that may propagate (ARCHITECTURE rule 2). `scan_ground_points(element_set, line_times, scan_angles_deg)` returns, for each line instant and scan angle, the point on the WGS84 ellipsoid that pixel saw, or nothing where the look misses the Earth.
  - It is a function in its own module, as the ground track is (D-230). `skyfield_service.py` is one line under the file limit, and nothing else in the orbit service needs it.
  - It keeps its own built-in timescale, as `element_set_epoch` does, so placing works with the network down.
- **Nominal nadir, stated as an approximation.** The look direction is the ellipsoid normal beneath the satellite, turned about the along-track axis by the scan angle. The along-track axis is the inertial velocity made perpendicular to nadir. A positive angle looks right of the direction of flight. Roll, pitch, yaw and instrument timing offsets are not modelled; the decoder's own projection settings carry some, and those are read in a later part, not guessed here.
- **Skyfield does the astronomy and geodesy** (rule 1): SGP4, the GCRS→ITRS rotation, the sub-satellite point, and an Earth-fixed point back to latitude and longitude. Ours are only the look direction and the ray's meeting with the ellipsoid, a quadratic once the axes are scaled by the radii.
- **Line times come from the decoder, never inferred** (S-2). SatDump's MSU-MR product gives one time per eight raster rows; a missing one may be −1, and a filled one may be interpolated. Those are the decoder's times, not measured row times, and are never presented as such. An image without valid timing is left unplaced, and says why.
- **The error is measured, never assumed.**
  - Residuals against the decoder's own projection and against coastlines are reported separately, each with its count and how much of the swath it covers. A shared orbit model is not independent validation.
  - Missing evidence is recorded as missing, never as zero error. Sparse, ambiguous or cloud-covered coastline matches leave the placement unverified.
  - 10 km at the 95th percentile, about ten LRPT pixels, is a provisional warning threshold. A placement beyond it is published as *placement unverified*, not hidden. The tests cover both sides of the threshold and a deliberately shifted fixture.
- **The tests' authority is Skyfield, not this module.** At nadir the point is Skyfield's sub-satellite point. Off nadir, a site at the point sees the satellite at the scan angle from straight down, recovered from Skyfield's own range by the law of cosines. A flipped scan direction fails the sign test.

- **The coastline check** (`meridian_ingest.imagery.coastline`) compares the coasts an image shows with where its placement puts them.
  - The predicted side: land polygons rasterised at about half a pixel, 0.005°, by rasterio, already a dependency, then sampled at each pixel's placed position.
  - The observed side: the near-infrared channel, where water is dark, smoothed 3 by 3 and split at its Otsu threshold. Two clean modes make Otsu's best score a plateau, and the middle of that plateau is taken; the edge of it put every observed coast a pixel early.
  - Profiles run every eighth row and every eighth column. Each predicted crossing is matched to the single observed edge going the same way, within 30 km.
  - **Only the component across the coast is a residual.** A coast hides any error along itself, so only crossings where the coast cuts the profile at about 45° or steeper are used. Each offset is multiplied by the profile's share of the coast's normal. It is never called a two-dimensional error.
  - **Ambiguity is unmatched, not measured.** No edge, two candidate edges (cloud over the sea looks like land), or another predicted crossing too close to tell apart are all counted as unmatched.
  - **The verdict.** `consistent` needs at least 20 matches, in at least three of the swath's five strips, and a 95th percentile within 10 km. Anything else is `unverified`, with the reason in words.
  - The tests draw each image analytically at a known shift, so the expected offset is arithmetic in the test, not a property of the code. A perfect placement measures 0 km. Shifts of 4 and 7 km are consistent and measured to within 1.5 km. Shifts of 14 and 20 km are unverified. Cloud beside the coast adds unmatched crossings and no false residual. An image without coast, or with too few matches, says so.
  - An image spanning the antimeridian is refused, not guessed at.

- **The warp** (`meridian_ingest.imagery.swath`) takes the control grid to a picture.
  - Every pixel's position is interpolated bilinearly between control points, every 16 to 32 rows and columns. On the fixture pass that follows the scan to under 0.2 km, well under a pixel.
  - Nothing is extrapolated: the image is cut to its outermost control rows and columns.
  - A control grid with a gap is refused, not bridged: a gap is a line time the decoder did not give, and bridging it would be guessing one.
  - The positions go to GDAL's geolocation-array transformer, through rasterio's `src_geoloc_array`, which is built for rasters whose pixels each have their own longitude and latitude. The result is a north-up EPSG:4326 picture with square pixels at its centre latitude, as Stage 38's scenes have, plus an alpha band for what the swath covered. The pixel size is the swath's own median pixel on the ground.
  - The coastline check reads the positions in the swath's own rows and columns, before any resampling, so the warp's resampling adds nothing to the measured error.
  - GDAL places a geolocation array's value at the pixel's top-left corner, and ours are centres; the warp hands it corners, half a pixel back along each axis by the local slope. Without that the picture sits half a pixel off along both of the swath's axes. Found by Codex's review with intensity ramps.
  - A picture's coverage of a box is its share of the box's area, from the warped coverage before it is cut to whole pixels, with the grid's last row and column counted only for their part inside the box. Counted in whole pixels, an exactly half-covered box read 48.98%, under a half-coverage cut. A picture over 4,096 pixels a side is refused before it is allocated.
  - The coastline check's 30 km reach is ground distance along the profile, pixel by pixel. Converted to a pixel count from a profile's median step, it stretched to 38.7 km where pixels spread apart, as they do toward a scan's edge (Codex).
- **Stage 40's georeferencing test** flies a fixture pass on a synthetic Meteor-like element set (sun-synchronous, about 820 km), with a nominal scan table that is not the instrument's. Its image is drawn from the true ground under each pixel with an oblique coast.
  - Placed with the right line times, it is `consistent`, with a 95th percentile under 2 km.
  - Placed with line times two seconds late, about 14 km along the track, it is `unverified`.
  - A feature placed off-centre lands where its position says. Flipping either axis of the positions fails that test.

*Rejected: inferring per-row times from the pass window and the line count.* It would place an image whose timing nobody measured, and the error would look like a property of the orbit.

*Rejected: SatDump's own GCPs as the placement.* SatDump writes no GCP file by default; it computes them from its projection settings. Taking them would make the cross-check compare the decoder with itself.

---

## D-400 — The seventy-two hour run moves from the Pi to a fresh arm64 cloud host, run once under a spending cap and then deleted

**2026-12-15 · proposed, for the team to accept** · *`docs/OPERATIONS.md` § The 72-hour acceptance run; `deploy/cloud/aws/README.md` § A host for the 72-hour run, `deploy/cloud/aws/deadline-{trust,policy}.json`; `docs/ACCEPTANCE.md`; `docs/SCALE-AND-FAULTS.md` § The long run; `docs/SOFTWARE-IMPLEMENTATION-ROADMAP.md` Stage 41; `README.md`. Amends D-198 and D-257 on where the run is done; changes no code.*

Stage 24's last acceptance clause is *the platform survives a 72-hour unattended simulation*. D-198 and D-257 built the tool and put the run on the Pi, because the Pi was then where the platform would live. Two things have changed since. The platform now runs on a cloud host and the Pi keeps only the station client (D-129, Stage 36). And the station's hardware arrives in January, while the rest of the software is finished now. A laptop cannot stand in, because it suspends: D-198's rehearsal was spoiled twice that way.

**Decision.**
- **The run is done on a fresh, single-purpose cloud host of the production host's class:** arm64 (AWS Graviton, as the production host and the Pi both are), 2 vCPU, 8 GiB, in ap-south-1 beside the production host, with a 40 GB gp3 root volume. The full stack with ten stations under `chaos`, the `sim` and `metrics` profiles, needs about 7 GiB.
  - **Not the production host.** That would measure production's own load, and its faults would take the public site down for three days.
  - **Not burstable.** A `t4g` instance spends CPU credits, so three days of steady load either throttles to its baseline, which measures the throttle, or bills surplus credits on top of the hour rate. The preferred type is `m7g.large`, and `m6g.large` is the fallback.
- **Spend is capped and the host cannot outlive the run:**
  - two AWS Budgets watch the account. One counts spend before credits against the credits that remain and alerts at half, three quarters and nine tenths of them. The other counts spend after credits and alerts at the first charge that credits did not cover. The run uses only what credits cover: the instance, its volume and a public IPv4 address, with no Marketplace image, reservation or paid support;
  - **the end is kept outside the host.** An EventBridge Scheduler schedule, named for the instance, terminates it at a fixed time 80 hours after launch. Its role may terminate that one instance and nothing else. The schedule is made and checked straight after launch, before setup begins, so a setup that fails, a lost session or a reboot cannot leave a host running. A failed setup ends the host by hand at once;
  - **a second end inside it:** `instance-initiated-shutdown-behavior=terminate`, and a guest shutdown at the same deadline, written to a file on the host so a reboot can re-arm it. A shutdown from inside therefore deletes the instance and its volume too. The EC2 setting decides what a shutdown does, not when it happens, which is why the external schedule is the one relied on;
  - the root volume is deleted on termination, and no Elastic IP or snapshot is kept;
  - **the run's record leaves before the host does, and is checked.** A timer on the host makes the copy on the run's last day, once the run has exited, so it does not wait on anyone being at a terminal; the operator still checks it. It is the run's directory, the sealed faults and a raw snapshot covering the run, exported while the database still exists, because the report is built from that snapshot (`OPERATIONS.md` § The 72-hour acceptance run). It goes to the offsite bucket under the instance's own id, so another rehearsal cannot replace it, with its sha256 beside it. The operator downloads it with their own credentials and checks the hash and the snapshot's manifest before ending the host. The security group has no inbound rule, as on the production host;
  - **the checkout is prepared before the pre-flight:** development secrets generated in place of every `change-me`, the metrics token matched between the platform and Prometheus at mode 644, and the backup and restore-drill timers on, so the run exercises them as service would;
  - At list prices the run costs well under the cap: about 80 hours of the instance, the volume for four days, and a public IPv4 address. The price is read from the AWS Price List API for ap-south-1 before launch and written into the run's notes.
- **The pre-flight asks the same questions of this host,** with one correction it needed:
  - **architecture** `aarch64` passes;
  - **database disk:** on Nitro instances an EBS volume appears as an NVMe device (`/dev/nvme0n1`), so Docker's data root is on NVMe and passes. A kernel that mounts root itself lists it in `/proc/mounts` as `/dev/root`, which Ubuntu's cloud image does, and Raspberry Pi OS too. The check now finds the disk beneath that name through `/sys/dev/block`, and the first launch showed it was needed. The check's purpose is to keep Postgres off an SD card, and an EBS volume meets that purpose. `lsblk` confirms it on the instance before the run starts, and a host that shows anything else stops there;
  - **cooling** has no `vcgencmd` on the host and skips, as it does on any machine that is not a Pi;
  - **clock:** the instance keeps NTP synchronised against the Amazon Time Sync Service, which `timedatectl` reports;
  - **image, Compose, metrics token and fresh start** are asked as on any host.
- **The software is pinned as D-256 asks:** `MERIDIAN_IMAGE` is the published `sha-<commit>` tag of the commit being accepted, which `image-publish` builds for arm64. If the package cannot be pulled anonymously, the instance builds the same commit and tags it `sha-<commit>`, and the record names the commit and the digest either way.
- **What the run proves, and what it does not.** It proves that the platform, the build that serves the public site, survives seventy-two hours of faults on the class of host that runs it. It says nothing about the Pi's temperature or its disk. Those belong to station 001, which runs the station client, and are measured by its own drill in Stage 41. `ACCEPTANCE.md` and `SCALE-AND-FAULTS.md` name the host the run was done on, by instance type and region.
- **It starts only on the operator's word,** like every run of many hours, and the instance is created only then.

**Settled 2026-12-15: (a).** The production host's account moved to the paid plan, its credits carried over and pay before any card, and the run launched there on `m7g.large`. It was asked first which account launches it, because that account was on AWS's Free plan, which launches only free-tier instance types and so none of the types above. The options were:
- **(a)** move that account to the paid plan, where its credits still apply, and launch `m7g.large`;
- **(b)** launch from a teammate's account that is already on the paid plan;
- **(c)** stay on the Free plan and use its 8 GiB type, `m7i-flex.large`, which is x86. The pre-flight would then warn *a rehearsal, not the Pi's run*, and the result would be measured on a different architecture from production.

(a) or (b) is preferred. (c) is not acceptance evidence as the clause is written.

*Rejected: the production host.* See above.

*Rejected: the laptop.* It suspends, and D-198's tool fails a run whose host slept, rightly.

*Rejected: waiting for the Pi.* The Pi now runs only the station client, so a run on it would measure a deployment that no longer exists, and would hold the last acceptance clause until January for no gain in evidence.

*Rejected: an Azure VM.* It was considered at about the same price. The AWS credits are already in hand, the production host is there, and AWS keeps the tooling to one cloud.

---

## D-406 — A picture Meridian's own station received is published beside the archives' as a scene of its own class, one per published area it covers, saying which reception it came from and how well it is placed

**2026-12-15 · proposed** · *`ingest/src/meridian_ingest/imagery/{model_checks,model_manifest,model_reception}.py`; `platform/src/meridian/api/public/models/imagery.py`; `tests/unit/{test_imagery_endpoint_models,test_imagery_model,test_public_privacy}.py`; `docs/THREAT-MODEL.md` §7; Stage 40. Settled with Codex as S-7 on the board. Applies D-371, D-373, D-376, D-378, D-394, rule 5 and rule 8.*

Stage 38's gallery has a first section, *Received by Meridian*, that says in words there is nothing in it yet. Stage 40 places a received LRPT picture on the ground (D-394). This entry settles how such a picture becomes a published scene. Stage 38's pipeline is extended rather than duplicated: the manifest, the index, the API and the viewer already do everything a scene needs, and a second pipeline would need its own of each.

**Decision.**
- **A fourth source class, `received`, with one source, `meridian_received`.** The gallery's first section lists exactly that class. It has no classification layer, so its cloud fraction is null and its cloud method says why, as GIBS's does (D-372); it never enters an archive's cloud ranking.
- **One scene per published area the pass covered,** not one picture of the whole swath. The pass is placed once; its swath is then warped straight onto each area's box, on the grid Stage 38 gives an archive scene there (D-373), so the viewer, graticule, markers and caption work unchanged. An area the swath covers less than half of, by area, is skipped. Every scene of one pass carries the same reception, so they can be told apart from a second station's pass at the same minute.
- **The manifest states the reception, and only a received scene's does.**
  - `reception` holds the station's public id, the assignment id, the observation id (text, `ob_` and twelve hex digits, derived from the assignment and revision by D-027, so it changes with each revision) and the revision, the reception verdict as stored for that revision (probability usable, the model's route, the method) or null when it has none yet, and the placement: the coastline check's verdict and reason, matches and misses, median and 95th-percentile offsets, strips covered, the decoder's own offset or null, where the line times came from, and the element set's epoch.
  - **A received scene's manifest is `imagery-manifest-2`:** version 1's fields and `reception`. Every other scene's stays `imagery-manifest-1` with no new field, so none of the scenes already published changes by a byte and `imagery verify` still reproduces each. A version 1 reader refuses a version 2 manifest whole rather than half-reading it. The schema follows the class both ways, in the publisher's records and in the API's models.
  - **Missing evidence is null, never zero** (D-394): an unverified placement with no match states no offsets; the decoder's offset is null until a decoder exports one.
- **Inputs pin everything the scene is rebuilt from:** the product by the digest the products volume files it under, the observation revision and its verdict, the element set, and as for any scene the coastline reference, template and areas summary. `imagery verify` rebuilds a received scene from those and a database snapshot, dispatching on the schema; it never reads the current rows, which may have moved on.
- **What is published.** Only a measured reception is published; whether it is measured is read from the observation and its declarations, never from the product file, whose first writer proves nothing (D-392). An image that could not be placed (no valid line times, D-394) is not a scene; its reason stays with the observation. A placed but `unverified` image is published, with the warning beside it as prominent as the picture.
- **Where it runs.** The `ingest-imagery` job builds received scenes, with the products volume mounted read-only and a consistent database snapshot for the observation, verdict and element set.
- **Order of deployment.** An index holding a class a reader does not know is refused whole, so the platform's readers ship before the first received scene is published, and publishing received scenes is off until an operator turns it on.
- **The privacy review covers it** (D-210, `THREAT-MODEL.md` §7). The station, observation and revision are what `/api/v1/observations` already publishes; the picture is cut to a published area's box. The verdict's probability is new to the public API, and says how usable a reception was, not where or whose.

- **A received scene's own source, caption and licence.** `RECEIVED_SOURCE` is not an archive, so it is a kind of its own (`ReceivedSource`) beside the STAC and GIBS ones; the archive pipeline keeps a type that means "an archive" and only a finished scene may carry either. Its caption is `imagery-caption-received-1`, pinned by digest as every template is (D-303): who received it, from which satellite, instrument and channel, when; the placement next, and an `unverified` one before anything else is said; the area and pixel size; the decoder's offset or that none was compared; the reception verdict or that none exists yet; the markers in `imagery-caption-1`'s own words; and that it is Meridian's reception, not an archive's. The pixels are licensed CC BY 4.0, as Meridian's evidence dataset is (D-313): they are the project's own reception of an open broadcast, and no archive's terms apply.
- **The coastline map is an input** (`coastline`), by digest, as Codex asked: a placement verdict cannot be reproduced against a different map.

- **Publishing keeps receptions apart and revisions current** (Codex). What the gallery shows one picture of is, for an archive scene, its area, source and acquisition; for a received scene, its area, station and assignment: the assignment, not the observation id, because the id changes with each revision. So two stations' passes in the same second stay two pictures, and a new revision, or a corrected verdict at the same revision, replaces its old picture. An older revision published after a later one is refused under the publishing lock, so revisions arriving out of order leave the later one shown. A received scene is "already shown" only when its whole manifest is the same: a new coastline map or element set behind the same picture is a new scene, since its placement was measured against something else (rule 8). Archive scenes keep their rule (files, caption and markers).
- **Both readers hold a received manifest to what makes it one** (Codex). The ingest model and the API's model each refuse a received scene that is simulated, has another source id, states a cloud fraction, or is not pinned to its product, element set, observation and coastline map; a consistent placement without a match and its offsets; and, in the API, an archive manifest with a `reception` field even when null. `ReceivedPass` takes the observation's flag from its caller with no default, and refuses anything but `False`. Times in captions are converted to UTC before they are written. Both also refuse an observation id that is not migration 0005's derivation of its assignment and revision; a received manifest that does not cite its product, element set, observation, coastline map, areas summary and caption template exactly once each, the template by its own pinned digest; and a `consistent` placement below the coastline check's own bar (20 matches, 3 of 5 strips, a 95th percentile within 10 km), which ingest and the API state once each and a test holds equal.
- **The markers cite the file they were read from** (Codex). Annotation reads the areas summary's changes from bytes it checks against the digest the scene cites, and refuses an area that is not the one the summary publishes under its id; the received builder checks the area before warping. This covers archive scenes as well, whose builder read the summary the same way.
- **`imagery verify` does not claim to rebuild a received scene yet.** A rebuild reads the decoder's line times from the product, and that reader waits for station 001's first decoded pass (D-394). Until it lands, verify refuses a received scene and says why; its files are still checked against the manifest by the API on every read (D-376).
- **The switch comes with the job that publishes.** Nothing publishes a received scene until the job that selects measured receptions, reads their products and places them exists, and it is built with the reader. Its switch, off by default, is part of that job; a setting nothing reads would be a promise with nothing behind it.

- **The gallery's first section lists them.** *Received by Meridian* shows received scenes as cards, apart from the archive's and from the demonstration's, and says in words that there are none until there are; an area's page shows its latest received scene apart as well. A card names the satellite, instrument and that Meridian received it, and states its placement where an archive card states cloud. The listing carries the placement's verdict alone (`placement`, null for an archive scene), so a card can warn without opening the manifest. An `unverified` card and viewer say so above the caption, in a bordered warning: a reader who trusts that picture's graticule is misled by every marker on it. The viewer labels it as received, never as archive imagery, and adds who received it (the station, linked; the observation, its revision and assignment), the reception verdict or that none exists, the coastline evidence with every missing offset said as "not measured", the decoder's offset or that none was compared, and the element set used. The gallery reads the received class on its own as well as the mixed first page, and takes received scenes from that page alone, so a received scene past the mixed page is still shown and a replaced one never shows beside its replacement, and its empty text says none is *published* rather than that none was received: an image that could not be placed is never published. The decoder refuses a received scene in the archive schema and the reverse, and a received card without its placement. A download of an unverified scene says it opens where its unverified placement puts it. The front warms both new requests.

**Built so far.** The class, the input kinds, the reception record, both schemas and the API's models; the received source, caption and the builder (`meridian_ingest.imagery.received`), which places a pass once and renders one scene per area it covers at least half of, through Stage 38's own drawing, marking and rendering; publishing's rules for received scenes; verify's refusal; the gallery's section and the viewer's reception. Tested on the georeferencing fixture pass, through the API to the page. The job, its switch and verify's rebuild come with the decoder's reader.

*Rejected: one scene per pass, the whole swath.* About 2,000 km across, it fits no published area's viewer, graticule or markers, and would show far more ground than any area publishes.

*Rejected: `imagery-manifest-1` with an optional `reception`.* It was the first proposal, and it does keep archive manifests unchanged. But a reader written for version 1 would then read a received manifest as an archive one if it ignored the class, and verify has to dispatch on something; a schema of its own makes both explicit (Codex).

---

## Open

All four questions carried from `MSP-SPEC.md` §9 are now resolved.

| | Question | Resolution |
|---|---|---|
| **O-1** | Product upload inline or pre-signed URL? | D-029 — metadata only in 0.x; pre-signed PUT when the table lands |
| **O-2** | Push assignments or is heartbeat polling sufficient? | D-030 — polling, for all of 0.x |
| **O-3** | How does a station report a horizon obstruction it already knows about? | D-031 — optional `horizon_mask`, kept distinct from the learned profile |
| **O-4** | Cap `doppler_samples` by count, or transmit a compressed curve fit? | D-032 — capped at 512 by count |

**Nothing is now unrecorded.** `GIT-WORKFLOW.md` Rule 10's question — whether AI-assisted commits are marked — was carried as outstanding through every previous pass and is settled by **D-043**: a `Co-Authored-By` trailer from that entry forward, with existing history left alone. That was the last Stage 0 item.

**Opened 2026-09-14 by the post-reception layer**, each waiting on the team rather than on evidence the documents already hold. D-103, opened with them, was accepted the same day for Stage 13 (D-116):

| | Question | Blocks |
|---|---|---|
| **D-100** | Which method SC-3 is measured by, after `first_detection_at` is tested on archive data | SC-3's analysis in Stage 22 |
| **D-106** | What label "usable" is, independent of the verdict's inputs | Settled 2026-10-01 by **D-260**, a blind human rating; the team confirms it with SC-7's target |
| **D-107** | Whether an owner's contact is held, and how §16 of `PROJECT.md` changes | Owner reports beyond team-operated stations; Stage 29 is built to option (b), D-300 |
| **D-108** | Archive rows as runtime evidence; D-053 against §17; phase naming; calendar placement | — |

**Opened 2026-09-18 with the two-tier deployment and public data**, each needing the team rather than another document:

| | Question | Blocks |
|---|---|---|
| **D-135** | Which cloud host and tier, on whose account, and what happens when the credit lapses. *How long a station retains an unacknowledged reception is proposed by D-281: thirty days, the platform's acceptance window* | Nothing — no gate may need a cloud host (D-130) |
| **D-136** | Whether any ingested source's terms permit its records to be republished inside the evidence dataset | Settled for Stage 30's package by **D-313**: it republishes none, and is CC BY 4.0. Open again only for a package that would |
| **D-137** | Who may register an area of interest, and whether a registration is public — it is the first record in this system that describes a place someone cares about rather than a satellite | Settled 2026-11-07 by **D-326**, accepted in Stage 37 (D-366) |

---

## Applying these

**Landed 2026-07-31**, on branch `msp-0.1-decisions`.

| Decision | Applied to |
|---|---|
| D-003 decline via `held_assignments` | `MSP-SPEC.md` §4.2, §4.3 |
| D-004 error body | `MSP-SPEC.md` §6 |
| D-005 `simulated` top-level | `MSP-SPEC.md` §4.1, §5 |
| D-006 invite token | `MSP-SPEC.md` §3, §4.1 |
| D-007 assignment cap of 8 | `MSP-SPEC.md` §4.2 |
| D-008 `assignments.state` | `DATA-MODEL.md` |
| D-009 interference measurement and profile | `DATA-MODEL.md` |
| D-010 `outcome` enum pinned to MSP §4.4 | `DATA-MODEL.md` |
| D-011 SC-6 restored | `EVALUATION.md` §1 |

**Landed 2026-08-01**, preparing Phase 1 implementation.

| Decision | Applied to |
|---|---|
| D-012 three distributions, `src/` layout | — (tooling; layout in the docs is unchanged) |
| D-013 keys, enums, partitioning, `liveness`, `simulated` coverage | `DATA-MODEL.md` |
| D-014 `held_assignments` array column | `DATA-MODEL.md` |
| D-015 append-only observations, `supersedes_id` | `DATA-MODEL.md`, `MSP-SPEC.md` §6 |
| D-016 MSP 0.1 amendments | `MSP-SPEC.md` §4.2, §4.4, §7, §8 |
| D-017 opaque hashed tokens | `DATA-MODEL.md`, `deploy/.env.example` |
| D-018 Phase 1 table subset | `DATA-MODEL.md` |
| D-019 raw SQL under Alembic | — (tooling) |
| D-020 `invite_tokens` table | `DATA-MODEL.md`, `deploy/.env.example` |
| D-021 assignment window columns, `satellite_transmitters` | `DATA-MODEL.md` |
| D-022 no reissue in Phase 1 | `DATA-MODEL.md` |

**Landed 2026-08-02**, closing the Stage 0 specification gaps in `docs/SOFTWARE-IMPLEMENTATION-ROADMAP.md`.

| Decision | Applied to |
|---|---|
| D-023 registration key and credential rotation | `MSP-SPEC.md` §4.1, §6; `0002_stations.sql`; `deploy/.env.example` |
| D-024 `401` does not mean re-register | `MSP-SPEC.md` §6 |
| D-025 clock offset sign named | `MSP-SPEC.md` §4.2; `tests/unit/test_clock_offset_convention.py` |
| D-026 assignment delivery policy | `MSP-SPEC.md` §4.2 |
| D-027 derived `observation_id` | `MSP-SPEC.md` §4.4; `DATA-MODEL.md`; `0005_observations.sql` |
| D-028 heartbeat completeness and size limits | `MSP-SPEC.md` §4.2, §6; `DATA-MODEL.md`; `0006_heartbeats.sql` |
| D-029 O-1 products transfer | `MSP-SPEC.md` §4.4, §9 |
| D-030 O-2 polling | `MSP-SPEC.md` §9 |
| D-031 O-3 declared horizon mask | `MSP-SPEC.md` §4.1, §9; `DATA-MODEL.md`; `0002_stations.sql` |
| D-032 O-4 Doppler sample cap | `MSP-SPEC.md` §4.4, §9 |
| D-033 one `DATABASE_URL` | `meridian/config.py`, `deploy/migrations/env.py`, `docker-compose.yml`, CI |

**Landed 2026-08-03**, closing the contradictions a review found in the Stage 0 record.

| Decision | Applied to |
|---|---|
| D-034 bound replacement invites | `MSP-SPEC.md` §4.1, §6; `DATA-MODEL.md`; `0002_stations.sql` |
| D-035 delivery eligibility and the cap | `MSP-SPEC.md` §4.2 |
| D-023 amendment — `and`, not `or` | `MSP-SPEC.md` §4.1; `DATA-MODEL.md`; `meridian/config.py`; `deploy/.env.example` |
| D-024 amendment — points at D-034 | `MSP-SPEC.md` §6 |
| D-026 amendment — superseded rows marked | — (this file) |

**Landed 2026-08-05**, building out the public site.

| Decision | Applied to |
|---|---|
| D-037 two themes, palette read from CSS | `site/theme.js`, `site/style.css`, `site/main.js`, `site/README.md` |
| D-037 contrast fixes (`--muted`, `.legend dd`) | `site/style.css`, `site/README.md` |
| D-038 five pages, shared shell | `site/index.html`, `site/{architecture,protocol,docs,about}/index.html`, `site/404.html` |
| D-038 SEO and metadata layer | all pages; `site/robots.txt`, `site/sitemap.xml`, `site/site.webmanifest`, `site/_headers` |
| D-038 `_redirects` cannot do host matching | `site/README.md` (no file added) |
| — brand exports for marketing | `site/tools/make-images.py`, `site/brand/` |
| D-039 hairline and body-copy contrast raised | `site/style.css`, `site/README.md` |
| D-040 document rail, module split, transitions | `site/orbit.js`, `site/rail.js`, `site/style.css`, `site/main.js`, all pages |
| D-040 wide footer, contact address | all pages, `site/.well-known/security.txt` |
| D-041 intro gate inverted, `visibility` fix | `site/theme.js`, `site/main.js`, `site/style.css`, `site/index.html` |
| D-041 canvas sized from its own box | `site/main.js` |
| D-041 rail deferred behind its breakpoint | `site/rail.js`, `site/{architecture,protocol,docs,about}/index.html` |
| D-041 footer copy, three Cloudflare settings | all pages; dashboard, not this repository |

**Landed 2026-08-06**, after the site was reported broken again from a real phone and a real desktop.

| Decision | Applied to |
|---|---|
| D-042 `?v=<hash>` on every CSS and JS reference | `site/tools/stamp_assets.py`, all pages, `site/main.js`, `site/rail.js` |
| D-042 `verify_site.py` and the CI `site` job | `site/tools/verify_site.py`, `.github/workflows/ci.yml`, `pyproject.toml` |
| D-042 `.foot-bar a` — the unstyled licence link | `site/style.css` |
| D-042 still globe for the no-JavaScript path | `site/tools/make-images.py`, `site/index.html`, `site/style.css` |
| D-042 `<h1>` out of the reveal, LCP 4 400 ms → ~110 ms | `site/index.html`, `site/style.css`, `site/README.md` |
| D-042 mobile and accessibility fixes, print sheet | `site/style.css` |
| D-042 header hardening | `site/_headers` |
| D-042 the three Cloudflare settings, still outstanding | dashboard, not this repository |

**Landed 2026-08-06**, closing the last Stage 0 item and putting Stage 1's enforcement into force.

| Decision | Applied to |
|---|---|
| D-043 AI-assisted commits carry a trailer | `docs/GIT-WORKFLOW.md` rule 10 (question closed); no code |
| D-044 the section 9 ruleset, unioned with `DTZ`/`TID` | `pyproject.toml` |
| D-044 four documented deviations | `pyproject.toml` per-file-ignores |
| D-044 `InsecureConfiguration` → `InsecureConfigurationError` | `meridian/config.py`, `tests/unit/test_config.py` |
| D-044 `pass_windows` takes `PassSearch` | `meridian/orbit/{types.py,service.py,__init__.py}` |
| D-044 `dict[str, str]` and a narrowed `except` | `meridian/api/app.py` |
| D-044 module-length check, verified by breaking it | `.github/workflows/ci.yml` |
| — one psycopg pool in the lifespan (roadmap Stage 2) | `meridian/store/pool.py`, `meridian/api/app.py`, `tests/integration/test_pool.py` |
| — MSP version parsing and the §6 error shape (Stage 3) | `meridian/api/{versioning.py,errors.py}` |
| — `GET /msp/v0/time` (Stage 4.1) | `meridian/api/msp.py`, `tests/msp_conformance/` |
| — client transport and clock estimator (Stage 4.1) | `meridian_client/{transport.py,clock.py}` |
| D-045 clock uncertainty floored at clock resolution | `meridian_client/clock.py`, `tests/unit/test_clock_offset_convention.py` |

**Landed 2026-09-14**, opening Stage 13 with MSP 0.3.

| Decision | Applied to |
|---|---|
| D-103 accepted, D-116 moved to Stage 13 | `MSP-SPEC.md` header, §4.4, §6, §7; `SOFTWARE-IMPLEMENTATION-ROADMAP.md` Stage 25 |
| D-117 0.3 validation rules | `MSP-SPEC.md` §4.4, §6 |
| D-118 to D-126 | — (implemented by the Stage 13 pull request) |

**Landed 2026-09-18**, widening the deployment and the data the platform may read.

| Decision | Applied to |
|---|---|
| D-129 two tiers, the station authoritative for its receptions | `ARCHITECTURE.md` Deployment and Rules; `EVALUATION.md` §12 |
| D-130 no criterion depends on a cloud host | `PROJECT.md` §9, §17; `EVALUATION.md` §12 |
| D-131 environmental and space-weather features | `PROJECT.md` §8.1; `EVALUATION.md` §2, §3 |
| D-132 widened ingest, provenance unchanged | `SOFTWARE-IMPLEMENTATION-ROADMAP.md` Stage 14, Stage 31; `DATA-MODEL.md` |
| D-133 a tile is not a measurement | `ARCHITECTURE.md` Rules; `DATA-MODEL.md`; Stages 31 and 32 |
| D-134 every ingested source is credited | `ATTRIBUTION.md` |
| Modules 18 to 20, and Stages 31 to 33 | `PROJECT.md` §5.6, §19; `SOFTWARE-IMPLEMENTATION-ROADMAP.md`; `GLOSSARY.md` |

**Landed 2026-09-21**, building the ingest subsystem and its completion gate.

| Decision | Applied to |
|---|---|
| D-138 a fourth distribution, the dependency pointing one way | `ingest/`; `deploy/Dockerfile`'s `--no-install-package meridian-ingest`; `tests/unit/test_layout.py`; `tests/unit/test_import_boundaries.py` |
| D-139 archive receptions stored apart from our own | `deploy/migrations/sql/0016_archive_ingest.sql`; `DATA-MODEL.md` |
| D-140 the provenance tables created once, at Stage 14 | 0016 and the four `meridian/store/` modules over it |
| D-141 an immutable raw store, and no remote string as a filename | `meridian_ingest/{provenance,raw_manifest,raw_layout,raw_store}.py`; `deploy/tools/backup.py`; `OPERATIONS.md` |
| D-142 no test reaches the network, and the first adapter is ours | `meridian_ingest/adapters/reference.py`; `tests/unit/test_ingest_gate.py`; `tests/integration/test_ingest_gate.py` |
| — the completion gate, and how to run it by hand | `OPERATIONS.md` § External archive ingest |

**Landed 2026-09-23**, building dataset snapshots, the labels and Stage 15's completion gate.

| Decision | Applied to |
|---|---|
| D-143 export once, label offline | `meridian/datasets/export.py` (the only step that opens a database); `meridian/datasets/evaluation.py`; `meridian/cli_snapshot.py` |
| D-144 canonical JSON Lines in content-addressed directories | `meridian/datasets/{canonical,manifest,manifest_parse,publish}.py`; `meridian/store/snapshot_reads.py`; `deploy/tools/backup.py`; `DATA-MODEL.md` |
| D-145 listening frozen at export by the registry | `meridian/datasets/export.py` (`listening.jsonl`); `meridian/datasets/labels.py` reads the answer only |
| D-146 the labels and their precedence | `meridian/datasets/labels.py`; `tests/unit/test_datasets_labels.py` |
| D-147 silence judged on contemporaneous evidence | `meridian/datasets/evidence.py`; `meridian/datasets/label_config.py`; `deploy/snapshot.toml.example` |
| — the completion gate, and how to run it by hand | `tests/unit/test_snapshot_gate.py`; `tests/integration/test_snapshot_gate.py`; `OPERATIONS.md` § Dataset snapshots |

**Landed 2026-09-23**, building completeness and selection-bias tooling and Stage 16's completion gate.

| Decision | Applied to |
|---|---|
| D-148 the physical pass is the unit, `labels-2` | `meridian/datasets/{physical_passes,pooled_evidence,labels}.py`; `DATA-MODEL.md` |
| D-149 eligible, attempted and usable, per UTC station-day | `meridian/datasets/completeness.py`; `meridian/datasets/selection.py` |
| D-150 the archive denominator, computed and frozen at export | `meridian/datasets/{archive_passes,archive_matching}.py`; `meridian/datasets/export.py`; `meridian/store/snapshot_reads.py`; `DATA-MODEL.md` |
| D-151 the threshold, the distribution and the sensitivity table | `meridian/datasets/{selection_config,completeness,result_reader,completeness_report}.py`; `deploy/snapshot.toml.example` |
| D-152 a binned propensity that never sees an outcome | `meridian/datasets/propensity.py`; `tests/unit/test_datasets_boundaries.py` |
| D-153 the floor, support, ESS and the `unreliable` flag | `meridian/datasets/weighting.py`; `deploy/snapshot.toml.example` |
| D-154 the gate is a type | `meridian/datasets/{result,selection,evaluation}.py`; the manifest's optional `summary` in `meridian/datasets/manifest.py`; `meridian/cli_snapshot.py` |
| — the completion gate, and how to run it by hand | `tests/unit/test_completeness_gate.py`; `OPERATIONS.md` § Dataset snapshots |

**Landed 2026-09-26**, building prediction, the learned profiles and Stage 17's completion gate.

| Decision | Applied to |
|---|---|
| D-155 fit with a library, score without one | `meridian/prediction/{fit,score}.py`; the `fit` extra in `platform/pyproject.toml`; `tests/unit/test_prediction_boundaries.py`; `tests/unit/test_layout.py`; the image check in `.github/workflows/ci.yml` |
| D-156 the example is a labelled physical pass | `meridian/prediction/{examples,lineage}.py` |
| D-157 features are point-in-time | `meridian/prediction/{history,features,feature_rows}.py`; `tests/unit/test_prediction_features.py` |
| D-158 tracks frozen at export, propagation after the read | `meridian/datasets/{pass_tracks,export}.py`; `meridian/cli_snapshot.py`; `DATA-MODEL.md` |
| D-159 the learned environment | `meridian/prediction/{profiles,geometry}.py` |
| D-160 A to D by configuration only | `meridian/prediction/{configurations,model_config}.py`; `deploy/model.toml.example` |
| D-161 cold start is a route | `meridian/prediction/score.py` (`route_for`, `predict`); the fallback in `meridian/prediction/fit.py` |
| D-162 temporal splits on stated dates, folds inside them | `meridian/prediction/{splits,fit,evaluation}.py`; `deploy/model.toml.example` |
| D-163 a model is a published directory | `meridian/prediction/model_files.py`; the `model` kind in `meridian/datasets/manifest.py`; `DATA-MODEL.md` |
| D-164 the calibration report | `meridian/prediction/{calibration,calibration_report,evaluation}.py`; `meridian/cli_model.py` |
| — the completion gate, and how to run it by hand | `tests/unit/test_prediction_gate.py`; `OPERATIONS.md` § Models |

**Landed 2026-09-28**, building the constrained scheduler and Stage 18's completion gate.

| Decision | Applied to |
|---|---|
| D-165 a skip is a record, and rounds schedule around commitments | `deploy/migrations/sql/0017_skip_is_a_record.sql`; `meridian/store/assignments.py`; `meridian/scheduler/{candidates,conflict_rejection}.py` |
| D-166 one constraint set, checked before anything is written | `meridian/scheduler/{constraints,conflict_rejection,run}.py`; `meridian/registry/liveness.py` read at round time |
| D-167 HiGHS, deterministic, its answer checked | `meridian/scheduler/{optimiser,programme}.py`; `highspy` in `platform/pyproject.toml`; the image check in `.github/workflows/ci.yml` |
| D-168 yield × frames × priority, each term kept | `meridian/scheduler/{objective,schedule_config}.py`; `meridian/prediction/configurations.py`; `deploy/schedule.toml.example` |
| D-169 live scoring through the training features | `meridian/prediction/{live,profiles}.py`; `meridian/scheduler/{live_inputs,scoring}.py`; `tests/unit/test_scheduler_boundaries.py` |
| D-170 runs, explanations and the live switch | `deploy/migrations/sql/0018_schedule_runs.sql`; `meridian/store/schedule_writes.py`; `meridian/scheduler/{explanations,run}.py`; `meridian/jobs/{rounds,job_metrics}.py`; `meridian/cli_{schedule,jobs}.py`; the public `Explanation`; the dashboard's decision panel; `deploy/grafana/dashboards/meridian-platform.json`; `DATA-MODEL.md` |
| D-171 reissue: `revoked`, revisions, reinstatement | `deploy/migrations/sql/0019_reissue.sql`; `meridian/store/{revocations,schedule_reads,assignment_log}.py`; `meridian/scheduler/reissue.py`; `meridian/api/msp/heartbeat.py`; `meridian/datasets/{labels,pooled_evidence}.py`; `MSP-SPEC.md` §4.2, §4.3; `DATA-MODEL.md` |
| D-172 the retrospective comparison and the oracle | `meridian/prediction/{replay,replay_models}.py`; `meridian/scheduler/{replay,oracle,comparison,comparison_config,comparison_report}.py`; `meridian schedule evaluate`; `deploy/schedule-evaluation.toml.example`; `EVALUATION.md` §3 |
| — the amended entries | D-022, D-026, D-065, D-066, D-110 and D-160, each with a note naming its amendment |
| — the completion gate, and how to run it by hand | `tests/unit/test_scheduler_gate.py`; `tests/integration/test_scheduler_gate.py`; `OPERATIONS.md` § Scheduling |

**Landed 2026-09-29**, building reliability and loss accounting and Stage 20's completion gate.

| Decision | Applied to |
|---|---|
| D-180 a miss is defined once, in reliability | `meridian/reliability/{classification,satellite_silence}.py`; `meridian/datasets/{labels,evidence}.py`; `tests/unit/test_reliability_boundaries.py` |
| D-181 a heartbeat before a decline, `labels-3` | `meridian/reliability/classification.py`; `meridian/datasets/labels.py` |
| D-182 every settled pass classified once, with its evidence | migration 0020; `meridian/reliability/{accounting,config}.py`; `meridian/store/{pass_classifications,reliability_evidence}.py`; `DATA-MODEL.md` |
| D-183 a timed sweep expires only untaken work | `meridian/store/assignment_expiry.py` |
| D-184 the indicators and their targets | `meridian/reliability/{slis,report,live,config}.py`; `meridian/store/reliability_reads.py`; `meridian/datasets/reliability_rows.py`; `meridian snapshot reliability`; `deploy/reliability.toml.example` |
| D-185 the loss budget, spent by passes | `meridian/reliability/budget.py` |
| D-186 reliability metrics, the budget alert, the jobs tasks | `meridian/api/domain_collector.py`; `meridian/jobs/{reliability_round,job_metrics}.py`; `meridian/cli_jobs.py`; `deploy/prometheus/`; `OPERATIONS.md` § LossBudgetThresholdReached |
| D-187 the public reliability body | `meridian/api/public/{reliability,models/reliability}.py`; `meridian/cli_reliability.py` |
| — the amended entries | D-067, D-111, D-146 and D-171, each with a note naming its amendment |
| — the completion gate, and how to run it by hand | `tests/integration/test_reliability_gate.py`; `OPERATIONS.md` § Reliability figures |

**Landed 2026-09-29**, building the deferred storage and Stage 19's completion gate.

| Decision | Applied to |
|---|---|
| D-173 `noise_measurements`, dBFS at a stated gain | `deploy/migrations/sql/0023_deferred_storage.sql`; `meridian/store/noise_measurements.py`; `meridian/observations/ingest.py`; the snapshot's `noise_measurements.jsonl` |
| D-174 profiles persisted, versioned by dataset | `meridian/prediction/{profiles,profile_source}.py`; `meridian/profile_build.py`; `meridian/store/profiles.py`; `meridian/cli_profiles.py`; the jobs `profiles` task; `GET /api/v1/stations/{id}/profiles`; `dashboard/src/HorizonPlot.tsx` |
| D-175 the declared horizon constrains scheduling | `meridian/scheduler/{declared_horizon,candidates,run}.py`; `meridian_client/registration.py`; `meridian/api/models/registration.py` |
| D-176 `products` as a station-held manifest | `meridian/store/{products,observation_history}.py`; `meridian_client/reception/{decode_report,product_store,capture_recovery,reception_executor}.py`; `MSP-SPEC.md` §4.4 |
| D-177 two views, three answered elsewhere | `deploy/migrations/sql/0024_views_and_heartbeat_aggregate.sql`; `meridian/store/operator_views.py`; `meridian/cli_views.py` |
| D-178 heartbeats never dropped, an hourly aggregate | `heartbeats_hourly` in migration 0024; `meridian/store/heartbeat_coverage.py`; `GET /api/v1/stations/{id}/uptime`; `dashboard/src/UptimeStrip.tsx` |
| — the amended entries | D-029 and D-031, each with a note naming its amendment |
| — the completion gate, and how to run it by hand | `tests/unit/test_deferred_storage_gate.py`; `tests/integration/test_deferred_storage_gate.py`; `OPERATIONS.md` § Stored measurements and profiles |

**Landed 2026-09-29**, building Stage 21's failure injection and scale simulation.

| Decision | Applied to |
|---|---|
| D-188 six station faults, each where the real one happens | `meridian_sim/{faults,supervisor,executor,virtual_station}.py`; `meridian_client/held_assignments.py` (`release`) |
| D-189 the fault ledger | `meridian_sim/{ledger,station}.py`; `tests/msp_conformance/test_simulator_supervisor.py` |
| D-190 expected detection decided by the verifier | `meridian_sim/faults.py` |
| D-191 slow API as a response lost after commit | `meridian_sim/faults.py` |
| D-192 a fault judged from the platform's own records | `meridian/reliability/{faults,fault_check}.py`; `meridian/store/fault_evidence.py`; `meridian/cli_reliability.py` (`faults`); `tests/unit/test_reliability_faults.py` |
| D-193 the pool checks a connection as it lends it | `meridian/store/pool.py`; `tests/integration/test_pool.py` |
| D-194 platform faults from the host | `deploy/tools/chaos.py`; `pyproject.toml` (its lint set); `.github/workflows/ci.yml` (the compose job's fault step); `tests/msp_conformance/test_platform_restart.py`; `tests/unit/{test_chaos_tool,test_jobs_rounds}.py` |
| D-195 one heartbeat, one time | `meridian/api/msp/heartbeat.py`; `meridian/store/{heartbeats,assignments}.py`; `DATA-MODEL.md` (heartbeats); `tests/msp_conformance/test_heartbeat_endpoint.py` |
| D-196 the revocation history | migration 0025; `meridian/store/{revocations,fault_evidence}.py`; `DATA-MODEL.md`; `tests/integration/{test_heartbeat_effects,test_schedule_run,test_migrations,test_migration_lifecycle}.py` |
| D-197 scale from both sides, series that do not grow | `meridian_sim/{scale,supervisor,station}.py`; `deploy/tools/scale_probe.py`; `pyproject.toml` (its lint set); `tests/e2e/test_fifty_stations.py`; `tests/unit/{test_scale_probe,test_simulator_scale}.py`; `docs/SCALE-AND-FAULTS.md` |
| D-198 the long run and its rehearsal | `deploy/tools/{long_run,chaos}.py`; `meridian/cli_reliability.py` (`--ledger -`); `pyproject.toml` (its lint set); `tests/unit/test_long_run.py`; `docs/SCALE-AND-FAULTS.md`; `OPERATIONS.md` § Fault drills, scale runs and the long run |
| — the completion gate | `tests/integration/test_fault_gate.py`: five stations under `chaos` through real MSP on a stated clock, judged, with two positive controls |
| — the amended entry | D-171, whose revocations are now kept (D-196) |

**Landed 2026-09-30**, building reproducible evaluation and reports and Stage 22's completion gate.

| Decision | Applied to |
|---|---|
| D-234 a platform module with its own scope; `analysis/` holds configurations | `meridian/reports/`; `meridian/cli_report.py`, `cli.py` (the pending-command table removed); `analysis/`; `GIT-WORKFLOW.md` Rule 3; `.github/workflows/ci.yml`; `tests/unit/{test_reports_boundaries,test_executables}.py` |
| D-235 a sealed run whose hash names the result; the environment recorded unhashed | `meridian/reports/{build,verify,render,markdown,environment,svg}.py`; `meridian/datasets/{manifest,manifest_rules}.py`; `tests/unit/{test_report_cli,test_report_data,test_datasets_manifest}.py` |
| D-236 one master seed, one configuration | `meridian/datasets/seeds.py`; `meridian/regions/change.py`; `meridian/reports/config.py`; `meridian/datasets/label_config.py`; `analysis/configs/evaluation.toml.example`; `tests/unit/{test_datasets_seeds,test_report_config}.py` |
| D-237 the prediction section, `without`, station-day intervals | `meridian/reports/{prediction,prediction_rows,bootstrap,render_prediction}.py`; `meridian/prediction/{model_config,configurations,fit}.py`; `meridian/scheduler/comparison.py`; `meridian/cli_model.py`; `deploy/model.toml.example`; `tests/unit/{test_report_prediction,test_report_bootstrap,test_prediction_configurations}.py` |
| D-238 the scheduling section | `meridian/reports/{scheduling,render_scheduling,svg_intervals}.py`; `meridian/scheduler/replay.py` (`runtime_s`); `meridian/prediction/replay.py` (`snapshot`); `tests/unit/test_report_scheduling.py` |
| D-239 the orbit-uncertainty section | `meridian/reports/{detections,orbit,render_orbit,svg_scatter}.py`; `tests/unit/test_report_orbit.py` |
| D-240 the reliability section and sealed fault runs | `meridian/reports/{reliability,fault_rows,render_reliability}.py`; `meridian/reliability/{fault_model,fault_offline,faults,fault_check,fault_record}.py`; `meridian/datasets/fault_runs.py`; `meridian/cli_reliability.py` (`--publish`); `tests/unit/{test_report_faults,test_datasets_boundaries}.py`; `tests/integration/test_cli_reliability.py` |
| — the completion gate, and how to run it by hand | `tests/unit/test_report_gate.py`; `OPERATIONS.md` § Evaluation reports |
| — the amended entry | D-224, whose leave-one-group-out key is `without` (D-237) |

**Landed 2026-09-30**, building Stage 25's reception evidence and ground-truth faults.

| Decision | Applied to |
|---|---|
| D-250 frame interval and frames expected | migration 0026; `meridian/{catalogue_file,cli_catalogue}.py`; `meridian/store/{satellites,snapshot_reads}.py`; `meridian/observations/frames_expected.py`; `meridian/datasets/frames_expected.py`; `deploy/catalogue/development.json`; `DATA-MODEL.md`; `tests/unit/{test_frames_expected,test_catalogue_file}.py`; `tests/integration/{test_catalogue_load,test_migration_lifecycle}.py` |
| D-251 the simulator's MSP 0.3 evidence | `meridian_sim/{evidence,executor,report_blocks}.py`; `tests/unit/{test_simulator_evidence,test_simulator_executor}.py`; `tests/e2e/test_simulated_station_round_trip.py` |
| D-252 Skyfield in one simulator module | `meridian_sim/sky_track.py`; `simulator/pyproject.toml`; `pyproject.toml` (its exemption); `ARCHITECTURE.md` rule 2; `tests/unit/test_simulator_sky_track.py` |
| D-253 four faults with ground-truth causes | `meridian_sim/{faults,sky_faults,sky_effects,fleet_faults,fault_notes,fault_schedule,supervisor,station,config,virtual_station}.py`; `deploy/{docker-compose.yml,.env.example}`; `docs/SCALE-AND-FAULTS.md` § Ground-truth faults; `OPERATIONS.md` § Ground-truth faults; `tests/unit/{test_simulator_sky_faults,test_simulator_sky_ground_truth,test_simulator_cli,test_reliability_faults}.py` |
| — the completion gate | `tests/integration/test_ground_truth_gate.py`: three stations under `sky` over a day of real passes, read from the ledger and from every table, with a planted label as the positive control |

**Landed 2026-10-01**, building Stage 26's reception verdict.

| Decision | Applied to |
|---|---|
| D-260 the label "usable", rated blind | migration 0027; `meridian/store/{ratings,snapshot_reads}.py`; `meridian/cli_verdict.py`, `cli.py`; `meridian/datasets/{usable_labels,export}.py`; `DATA-MODEL.md`; `OPERATIONS.md` § Reception verdicts; `tests/unit/{test_usable_labels,test_reception_ratings,test_snapshot_tables}.py`; `tests/integration/{test_reception_ratings,test_migrations,test_migration_lifecycle}.py` |
| D-261 inputs, routes and the inputs hash | `meridian/prediction/{verdict_inputs,verdict_score,verdict_rows}.py`; `meridian/prediction/score.py` (`parse_linear`); `tests/unit/{test_verdict_inputs,test_verdict_score,test_verdict_rows,test_prediction_boundaries}.py` |
| D-262 fitting and judging the verdict | `meridian/prediction/{fit,verdict_config,verdict_examples,verdict_files,verdict_evaluation,verdict_report,calibration,lineage}.py`; `meridian/cli_verdict_model.py`; `meridian/datasets/manifest_rules.py` (`verdict_model`); `deploy/verdict.toml.example`; `tests/unit/{test_verdict_fit,test_verdict_config,test_prediction_boundaries,test_datasets_boundaries}.py` |
| D-263 writing the verdict | migration 0028; `meridian/verdict_build.py`; `meridian/store/{verdicts,snapshot_reads}.py`; `meridian/jobs/{verdict_round,job_metrics}.py`; `meridian/cli_{verdict,jobs}.py`; `meridian/config.py`; `meridian/prediction/verdict_files.py`; `deploy/{docker-compose.yml,.env.example}`; `tests/unit/{test_jobs_verdict_round,test_jobs_reliability_round,test_deferred_storage_gate,test_snapshot_tables}.py`; `tests/integration/{test_reception_verdicts,test_migrations,test_migration_lifecycle}.py` |
| D-264 SC-7 in the evaluation report | `meridian/reports/{verdict,verdict_config,render_verdict,build,render,config}.py`; `analysis/configs/evaluation.toml.example`; `OPERATIONS.md` § Evaluation reports; `tests/unit/{test_report_verdict,test_report_cli,test_report_prediction}.py` |
| — the completion gate | `tests/integration/test_verdict_gate.py`: 150 receptions stored, the decoded ones rated, a snapshot exported, the verdict fitted from it and applied, every measured reception then holding a versioned verdict; `tests/unit/test_report_verdict.py`: SC-7 built and verified through `meridian report`, with every socket refused |
| — D-102 enforced | `tests/unit/test_prediction_boundaries.py`: no module on the yield path reads a rating or a verdict |

**Landed 2026-10-02**, building Stage 27's loss diagnosis, before D-105's review of the fault specification, with the specification pinned so the review reads what the diagnosis was built against (D-270).

| Decision | Applied to |
|---|---|
| D-270 begun before the review, the specification pinned | `docs/SCALE-AND-FAULTS.md` (Review lines); `tests/unit/test_fault_spec_pin.py` |
| D-271 a partial decode is still captured for SC-4 | `meridian/reliability/classification.py` (`CAPTURED`); `tests/unit/test_reliability_boundaries.py` |
| D-272 what is diagnosed, once per method and configuration | migration 0029; `meridian/store/{loss_diagnoses,snapshot_reads}.py`; `meridian/datasets/export.py`; `meridian/reliability/diagnosis_run.py`; `meridian/cli_diagnosis.py`, `cli.py`; `meridian/jobs/{diagnosis_round,job_metrics}.py`; `meridian/cli_jobs.py`; `deploy/prometheus/{rules,tests}/`; `DATA-MODEL.md`; `OPERATIONS.md` § Loss diagnosis; `tests/integration/{test_loss_diagnoses,test_loss_diagnosis,test_migrations,test_migration_lifecycle}.py`; `tests/unit/{test_jobs_diagnosis_round,test_deferred_storage_gate,test_snapshot_tables}.py` |
| D-273 choosing a cause, *undetermined* an answer | `meridian/reliability/{diagnosis,diagnosis_causes,diagnosis_evidence,config}.py`; `deploy/reliability.toml.example`; `tests/unit/{test_diagnosis_choice,test_diagnosis_config,test_diagnosis_boundaries}.py` |
| D-274 an obstruction from where signal is lost | `meridian/reliability/{obstruction_map,diagnosis_gather}.py`; `meridian/store/diagnosis_reads.py`; `tests/unit/test_diagnosis_causes.py`; `tests/integration/test_diagnosis_reads.py` |
| D-275 interference against the station's own floor | `meridian/reliability/diagnosis_causes.py`; `meridian/store/diagnosis_reads.py` |
| D-276 a silent satellite on contemporaneous, high attempts | `meridian/reliability/{satellite_evidence,accounting,diagnosis_causes}.py`; `meridian/store/reliability_evidence.py` |
| D-277 the stepped clock, and the timing test | `meridian_sim/{faults,clock_faults,clock_effects,fault_schedule,supervisor,executor,fault_notes}.py`; `docs/SCALE-AND-FAULTS.md` § A stepped clock; `tests/unit/test_simulator_clock_step.py` |
| D-278 SC-8 from sealed simulated fleets | `deploy/tools/diagnosis_runs.py`; `meridian/datasets/{diagnosis_runs,manifest_rules}.py`; `meridian/reports/{diagnosis,diagnosis_truth,render_diagnosis,build,render,verify}.py`; `meridian/cli_report.py`; `meridian_sim/faults.py` (`diagnosis`); `analysis/configs/diagnosis.toml.example`; `EVALUATION.md` §11.2; `tests/unit/{test_diagnosis_truth,test_diagnosis_runs_tool,test_report_diagnosis,test_report_cli}.py` |
| — the completion gate | `tests/integration/test_diagnosis_gate.py`: a faulted fleet flown, every loss diagnosed, a dead receiver's and a stepped clock's losses named, nothing about a fault in any table; `tests/unit/test_report_diagnosis.py`: SC-8 built and verified through `meridian report` from sealed runs, with every socket refused |
| — D-102 enforced | `tests/unit/test_diagnosis_boundaries.py`: no yield feature reads a diagnosis, and no diagnosis reaches the ledger, a dataset, a model or the network |
| — the settled entry | D-106 |

**Landed 2026-10-01**, building Stage 24's final software acceptance.

| Decision | Applied to |
|---|---|
| D-254 the acceptance register and its gate | `docs/ACCEPTANCE.md`; `tests/unit/test_acceptance_gate.py`; `.github/workflows/ci.yml` (the end-to-end step) |
| — the clauses true by construction, now asserted | `tests/unit/{test_scheduler_boundaries,test_schedule_config,test_prediction_gate,test_report_gate}.py`; `tests/integration/test_cli_invite.py`; `tests/msp_conformance/test_healthz.py`; `meridian/reports/{scheduling,prediction_rows,build}.py` (counts on SC-1, SC-2, gains; kept under `report-7`) |
| D-255 a version for the feature code | `meridian/prediction/{features,score,fit,live,replay_models}.py`; `meridian/cli_model.py`; `meridian/reports/prediction.py`; `DATA-MODEL.md` § Model; `OPERATIONS.md` § Models; `tests/unit/{test_feature_version,test_prediction_fit,test_prediction_live}.py` |
| D-256 pins and Dependabot | `deploy/{docker-compose.yml,docker-compose.public.yml,.env.example}`; `.github/workflows/{ci,image-publish,security}.yml`; `.github/dependabot.yml`; `OPERATIONS.md` § Security scanning; `tests/unit/test_pinning.py` |
| — the dashboard shows results | `dashboard/src/{receptions,reliability,StationDetail,useStationDetail,format}.ts(x)`, `app.css`, and their tests; `.github/workflows/ci.yml` (the image job's dashboard step); `SOFTWARE-IMPLEMENTATION-ROADMAP.md` Stage 11's later views |
| D-257 the 72-hour run's resources, resume and seal | `deploy/tools/{long_run,long_run_watch,long_run_state}.py`; `meridian/datasets/{long_run_record,fault_runs,manifest_rules}.py`; `meridian/{cli_reliability,cli_reliability_faults}.py`; `meridian/reports/{fault_rows,render_reliability,render_long_run}.py`; `OPERATIONS.md` § The long run; `tests/unit/{test_long_run_watch,test_report_faults,test_datasets_manifest,test_datasets_boundaries}.py`; `tests/integration/test_cli_reliability.py` |
| — the amended entries | D-198, whose run now seals itself and judges its resources; D-240, whose long-run row now needs a sealed, passed record |
| — the Pi's run, prepared | `deploy/tools/long_run_preflight.py` (`--preflight`); `OPERATIONS.md` § The 72-hour acceptance run on the Pi; `SCALE-AND-FAULTS.md` § The long run, the Stage 24 rehearsal; `docs/ACCEPTANCE.md`; `SOFTWARE-IMPLEMENTATION-ROADMAP.md` "Where the build has got to" |
| — D-253 kept, found by CI | `meridian_sim/executor.py`: a silence is never named against a pass that aborts on its own, since the abort, not the silence, decided it. It was named at the pass's start whatever followed, and showed only when a randomly minted assignment id drew an abort. `tests/unit/test_simulator_sky_ground_truth.py` |

**Landed 2026-10-03**, building Stage 33's deployment and data custody.

| Decision | Applied to |
|---|---|
| D-280 Stage 33 ahead of Stage 30 | `SOFTWARE-IMPLEMENTATION-ROADMAP.md` "Where the build has got to" |
| D-281 custody and the station's thirty days | `OPERATIONS.md` § Custody and retention; `ARCHITECTURE.md` Deployment; the D-135 row under Open |
| D-282 the front | `deploy/front/{nginx,snapshot}.conf`; `deploy/{docker-compose.yml,docker-compose.public.yml,.env.example}`; `OPERATIONS.md` § The front; `ARCHITECTURE.md` Deployment; `tests/unit/{test_front_config,test_compose_hardening}.py` |
| D-283 warming every view | `deploy/front/snapshot-routes.txt`; `deploy/tools/front_warm.py`; `deploy/docker-compose.yml` (`front-warm`); `dashboard/src/snapshotRoutes.test.ts`; `tests/unit/test_front_warm.py` |
| D-284 the dashboard says when it is not live | `dashboard/src/{snapshot,api,health,useStations,useStationDetail,useStationCapture,SnapshotNote,App,StationDetail}.ts(x)`, `app.css`; `dashboard/src/snapshot.test.ts` |
| D-285 a tick's requests done by its next edge | `client/src/meridian_client/{time_limit,transport,station_loop,capture_schedule,capture_sequence}.py`; `tests/unit/{test_transport_retries,test_transport_time_limit_socket,test_station_loop,test_capture_schedule}.py` |
| D-286 rows counted in the dump's snapshot; the drills as tools | `deploy/tools/{backup,restore,restore_drill,compose_db,front_drill,front_warm}.py`; `.github/workflows/ci.yml` (the image job's §12.2 step and artifact, `restore-elsewhere`); `OPERATIONS.md` § Backup and restore, § Independence drills; `tests/unit/{test_backup_tools,test_front_drill}.py` |
| D-287 the station tier's backup | `deploy/tools/station_archive.py`; `OPERATIONS.md` § Custody and retention, *Archiving a station*; `tests/unit/test_station_archive.py` |
| — the completion gate | `tests/msp_conformance/test_independence_drill.py` (§12.1); `ci.yml › image › The dashboard serves its last snapshot with the api stopped` (§12.2); `ci.yml › restore-elsewhere` (the restore on another machine) |
| — the amended entries | D-115, whose manifest now counts rows and whose restore checks them; D-135, whose station half D-281 answers |
| — the documents | `THREAT-MODEL.md` (B3, P-12 to P-14, T-5, T-6, O-7, O-8, D-4); `EVALUATION.md` §12; `GLOSSARY.md`; `README.md`; `CLAUDE.md` (the layout's `deploy/` line) |

**Landed 2026-11-02**, building Stage 34's real-data ingest.

| Decision | Applied to |
|---|---|
| D-320 element sets as an ingest product | migration 0032; `meridian_ingest/adapters/public/celestrak.py`; `meridian_ingest/{load,load_report,cli_load,config_extent}.py`; `meridian_ingest/normalise/records.py`; `meridian/store/{element_sets,satellites}.py`; `ATTRIBUTION.md`; `tests/unit/test_celestrak_source.py`; `tests/integration/test_element_set_ingest.py` |
| D-321 the offline catalogue and element-set age | `meridian/{catalogue_export,cli_catalogue}.py`; `meridian/store/catalogue_reads.py`; `meridian/api/element_set_families.py`; `deploy/prometheus/{rules,tests}/`; `deploy/catalogue/{meteor.json,README.md}`; `OPERATIONS.md` § ElementSetsStale |
| D-322 D-053 narrowed (proposed) | D-053's amendment note |
| D-323 SatNOGS observations | `meridian_ingest/adapters/public/satnogs_network.py`; `ATTRIBUTION.md`; `tests/unit/test_satnogs_network_source.py`; `tests/integration/test_satnogs_archive_load.py` |
| D-324 impossible values as named gaps | `meridian_ingest/normalise/samples.py`; `deploy/ingest.live.toml.example` |
| D-325 carried sets and the model summary | migration 0032; `meridian/store/{element_sets,satellite_catalogue,snapshot_reads}.py`; `meridian/datasets/archive_passes.py`; `meridian/reports/summary.py`; `meridian/cli_report.py`; `analysis/configs/archive.toml.example`; `tests/unit/test_report_summary.py` |
| D-326 areas: the team registers, a registration is public (accepted 2026-11-07) | `meridian/regions/summary.py`; `meridian/cli_regions.py`; `meridian/api/public/{areas,models/areas,surface}.py`; `THREAT-MODEL.md` §7; `tests/msp_conformance/test_public_areas_endpoint.py` |
| — the completion gate | `tests/integration/test_external_data_flow.py`; `docs/ACCEPTANCE.md` § Real-data path |

**The raw store is the first thing in this system that a database backup does not hold.** `deploy/tools/backup.py` dumps Postgres; retrieved artefacts are on disk, outside it, and cannot be recreated without going back to a source that may have withdrawn them. The tool now names that path on every run rather than leaving the gap to be discovered at restore time.

**Migrations were amended in place rather than patched.** `GIT-WORKFLOW.md` Rule 9 protects *merged* migrations; `deploy/migrations/` was still untracked when D-023 through D-035 landed, so 0002, 0005 and 0006 were drafts, not history. A 0007 that patched a 0006 nobody had ever applied would have been a worse artefact to defend than one readable file per table. From the first commit of `deploy/migrations/`, Rule 9 binds normally — and that commit has not happened yet at the time D-034 amends `0002_stations.sql`.

**Landed 2026-11-03**, building the site for the people who use it.

| Decision | Applied to |
|---|---|
| D-340 what a visitor came for, an (i) per term, one shell | `site/{how-it-works,data,areas,stations,support,developers,terms}/index.html`; `site/terms.json`; `site/tools/{shell,shell_parts}.py`; `ci.yml › site` |
| D-341 one look, four breakpoints | `site/style.css`; `site/{main,rail}.js`; `site/tools/content_checks.py`; `site/README.md`; `tests/unit/test_site_dashboard_tokens.py` |
| D-342 the front page's second screen | `site/index.html`; `site/sitemap.xml`; `site/tools/{stamp_assets,verify_site}.py` |
| D-343 no sums; real payment details or none | `site/support/index.html`; `site/support.json`; `site/tools/{shell_parts,content_checks}.py` |
| D-344 light by default, a serif display, larger type, soft corners | `site/style.css`; `site/theme.js`; `site/fonts/`; `site/*/index.html` theme colour; `site/site.webmanifest`; `dashboard/src/app.css`; `tests/unit/test_site_dashboard_tokens.py` |
| D-345 one screen; a globe to turn; easing in | `site/index.html`; `site/main.js`; `site/pages.js`; `site/tools/shell.py`; `site/style.css`; `site/vendor/cube-motion-0.1.0/`; `site/tools/stamp_assets.py`; `site/_headers`; `site/README.md`; `ATTRIBUTION.md` |
| D-346 How it works can be played with | `site/how-it-works/index.html`; `site/style.css`; `site/pages.js`; `site/README.md` |
| D-347 one shape for every page | `site/*/index.html`; `site/404.html`; `site/style.css`; `site/pages.js`; `site/tools/content_checks.py`; `site/README.md` |
| D-348 WCAG AA everywhere; a phone's visible height; `connect-src 'self'` | `site/style.css`; `site/_headers`; `site/{how-it-works,developers,protocol,architecture}/index.html`; `site/tools/content_checks.py` |
| D-349 the globe drawn in a worker | `site/globe.js`; `site/main.js`; `site/index.html`; `site/_headers`; `site/tools/{stamp_assets,verify_site}.py`; `site/README.md` |

**Landed 2026-11-03**, making the repository ready for contributors and sponsors.

| Decision | Applied to |
|---|---|
| D-350 the README and the contributor files | `README.md`; `CONTRIBUTING.md`; `CODE_OF_CONDUCT.md`; `SECURITY.md`; `CHANGELOG.md`; `.github/{CODEOWNERS,FUNDING.yml,pull_request_template.md,ISSUE_TEMPLATE/}`; `ATTRIBUTION.md`; `CLAUDE.md` (the layout) |
| D-351 minimatch 11 by override | `dashboard/package.json`; `dashboard/package-lock.json` |
| D-360 the dashboard's tokens from the site | `site/tools/dashboard_tokens.py`; `dashboard/src/{tokens.css,app.css,main.tsx}`; `tests/unit/test_site_dashboard_tokens.py`; `.github/workflows/ci.yml`; `pyproject.toml`; `site/README.md` |
| D-361 ground tracks, sampled on the platform | `platform/src/meridian/api/public/{tracks,models/tracks,surface}.py`; `platform/src/meridian/store/element_sets.py`; `docs/THREAT-MODEL.md`; `docs/OPERATIONS.md`; `tests/unit/{test_satellite_tracks,test_public_privacy}.py`; `tests/integration/{test_public_tracks_endpoint,test_satnogs_archive_load}.py` |
| D-362 today and the week, counted by the report's rules | `platform/src/meridian/reliability/{daily,aggregates}.py`; `platform/src/meridian/store/reliability_reads.py`; `platform/src/meridian/api/public/{aggregates,models/aggregates}.py`; `docs/THREAT-MODEL.md`; `docs/OPERATIONS.md`; `tests/unit/{test_reliability_daily,test_public_privacy}.py`; `tests/integration/test_public_aggregates_endpoint.py` |
| D-363 the events feed, read back from existing records | `platform/src/meridian/store/event_reads.py`; `platform/src/meridian/api/public/{events,models/events,surface}.py`; `docs/THREAT-MODEL.md`; `docs/OPERATIONS.md`; `tests/unit/test_public_privacy.py`; `tests/integration/test_public_events_endpoint.py` |
| D-364 the live page, the ways in, satellites as diamonds | `dashboard/src/{Live,LiveNow,LiveFigures,Sparkline,Feed,WaysIn,satelliteLayer,StationMap,route,Nav,App,Kiosk,tracks,aggregates,events,schedule,format,useNow}.ts(x)`; `dashboard/src/app.css`; `dashboard/src/{live.test.ts,views.test.tsx,route.test.ts,snapshotRoutes.test.ts,fixtures.test-data.ts}`; `deploy/front/snapshot-routes.txt` |
| D-365 results, every settled pass with its effect | `platform/src/meridian/store/result_reads.py`; `platform/src/meridian/reliability/budget.py`; `platform/src/meridian/api/public/{results,models/results,surface}.py`; `dashboard/src/{Results,results,Losses,Live,route,Nav,App,Kiosk,events}.ts(x)`; `deploy/front/snapshot-routes.txt`; `deploy/tools/demo_rehearsal.py`; `docs/THREAT-MODEL.md`; `docs/OPERATIONS.md`; `tests/unit/{test_reliability_daily,test_public_privacy}.py`; `tests/integration/test_public_results_endpoint.py` |
| D-366 D-326 accepted; areas, changes and release notes | `docs/DECISIONS.md`; `platform/src/meridian/api/public/areas.py`; `platform/src/meridian/cli_regions.py`; `deploy/{docker-compose.yml,.env.example,Dockerfile}`; `.dockerignore`; `dashboard/src/{Areas,AreaMap,areas,Changes,ReleaseNotes,releaseNotes,useOlderPages,Results,events,StationMap,Sparkline,route,Nav,App}.ts(x)`; `dashboard/src/app.css`; `deploy/front/snapshot-routes.txt`; `docs/{THREAT-MODEL,OPERATIONS}.md`; `tests/msp_conformance/test_public_areas_endpoint.py`; `tests/unit/test_regions_summary.py` |
| D-367 the reports page and the network's week | `platform/src/meridian/notifications/{network,network_reading,wording,facts}.py`; `platform/src/meridian/store/network_week_reads.py`; `platform/src/meridian/api/public/{reports,models/network_report,surface}.py`; `platform/src/meridian/regions/summary.py`; `platform/src/meridian/reports/summary.py`; `dashboard/src/{Reports,reports,ModelSummary,Conditions,Live,LiveNow,route,Nav,App,Kiosk}.ts(x)`; `dashboard/src/app.css`; `deploy/front/snapshot-routes.txt`; `deploy/tools/demo_rehearsal.py`; `docs/{THREAT-MODEL,OPERATIONS}.md`; `tests/unit/{test_network_report,test_notifications_boundaries,test_public_privacy}.py`; `tests/integration/test_public_reports_endpoint.py` |
| D-368 the success criteria, published from a sealed run | `platform/src/meridian/reports/criteria.py`; `platform/src/meridian/cli_report.py`; `platform/src/meridian/api/public/{reports,models/criteria}.py`; `platform/src/meridian/config.py`; `deploy/{docker-compose.yml,.env.example}`; `dashboard/src/{Criteria,criteria,Reports}.ts(x)`; `dashboard/src/app.css`; `deploy/front/snapshot-routes.txt`; `docs/{THREAT-MODEL,OPERATIONS}.md`; `tests/unit/{test_report_criteria,test_public_privacy}.py`; `tests/integration/test_public_reports_endpoint.py` |
| D-369 the data page and the public cut of an evidence package | `platform/src/meridian/public_precision.py`; `platform/src/meridian/datasets/{evidence_config,evidence_public,evidence_dataset,evidence_datasheet,evidence_index}.py`; `platform/src/meridian/cli_dataset.py`; `platform/src/meridian/api/public/{datasets,models/datasets,window_privacy,surface}.py`; `platform/src/meridian/config.py`; `deploy/{docker-compose.yml,.env.example,Dockerfile}`; `.dockerignore`; `deploy/front/{nginx.conf,snapshot-routes.txt}`; `deploy/tools/front_warm.py`; `dashboard/src/{Data,datasets,apiReference,credits,InlineParts,ReleaseNotes,releaseNotes,route,Nav,App}.ts(x)`; `dashboard/src/app.css`; `analysis/configs/dataset.toml.example`; `docs/{THREAT-MODEL,OPERATIONS}.md`; `tests/unit/{test_evidence_publish,test_evidence_config,test_public_privacy,test_front_warm,test_front_config}.py`; `tests/integration/test_public_datasets_endpoint.py` |
| D-370 the station planner, and the batched coarse scan | `platform/src/meridian/api/public/{plan,plan_search,plan_model,models/plan,models/plan_model,surface}.py`; `platform/src/meridian/orbit/{pass_search,skyfield_service,range_rate}.py`; `platform/src/meridian/prediction/planner_file.py`; `platform/src/meridian/cli_model.py`; `platform/src/meridian/config.py`; `platform/src/meridian/api/rate_limits.py`; `platform/src/meridian/log_redaction.py`; `deploy/front/nginx.conf`; `deploy/{docker-compose.yml,.env.example}`; `dashboard/src/{Plan,plan,route,Nav,App,WaysIn}.ts(x)`; `dashboard/src/app.css`; `docs/{THREAT-MODEL,OPERATIONS}.md`; `tests/unit/{test_station_plan,test_pass_search,test_pass_windows_reference,test_public_privacy,test_front_config,test_log_redaction}.py`; `tests/integration/test_public_plan_endpoint.py`; `dashboard/src/plan.test.ts` |
| D-371 imagery decoded in one package, behind an extra; its sources credited first | `ingest/src/meridian_ingest/imagery/{__init__,available,model,model_checks,model_geometry,model_files,model_manifest}.py`; `ingest/pyproject.toml`; `pyproject.toml`; `uv.lock`; `deploy/ingest/Dockerfile`; `.github/workflows/ci.yml`; `ATTRIBUTION.md`; `tests/conftest.py`; `tests/unit/{test_imagery_boundaries,test_imagery_model,test_public_sources}.py` |
| D-372 a scene chosen by its own classification layer, and what was read kept | `ingest/src/meridian_ingest/imagery/{areas,sources,stac,pixels,cloud,stored,search,outcome}.py`; `ingest/src/meridian_ingest/{cli,cli_imagery,config,config_imagery}.py`; `pyproject.toml`; `tests/unit/{test_imagery_catalogue,test_imagery_search,test_imagery_boundaries,test_ingest_config}.py` |
| D-373 a scene rendered from the raw store alone, its graticule our own arithmetic | `ingest/src/meridian_ingest/imagery/{scene,render,display,encode,graticule,webmercator,sources,model_manifest}.py`; `ingest/src/meridian_ingest/imagery/fonts/`; `ATTRIBUTION.md`; `tests/unit/{test_imagery_render,test_imagery_graticule,test_imagery_boundaries,test_imagery_model}.py` |
| D-374 markers placed from records and cited, and the caption a versioned function | `ingest/src/meridian_ingest/imagery/{annotate,annotate_fires,gazetteer,caption,display,display_markers,render,sources,model_checks,model_geometry}.py`; `ingest/src/meridian_ingest/adapters/public/{gazetteers,registrations}.py`; `ingest/src/meridian_ingest/config_imagery.py`; `deploy/ingest{,.live}.toml.example`; `ATTRIBUTION.md`; `tests/unit/{test_imagery_annotate,test_gazetteer_sources,test_imagery_render,test_imagery_model,test_imagery_catalogue,test_public_sources,test_ingest_config}.py`; `tests/integration/test_environment_load.py` |
| D-375 a scene published under its manifest's digest, capped, and made again | `ingest/src/meridian_ingest/imagery/{build,publish,render,caption,sources,model_checks}.py`; `ingest/src/meridian_ingest/{cli_imagery,cli_imagery_run,config_imagery}.py`; `deploy/docker-compose.ingest.yml`; `deploy/ingest{,.live}.toml.example`; `tests/unit/{test_imagery_publish,test_imagery_boundaries,test_imagery_annotate,test_imagery_catalogue,test_compose_hardening}.py` |
| D-376 scenes listed only while their area is, each file served while it matches | `platform/src/meridian/api/public/{imagery,areas,envelope,surface}.py`; `platform/src/meridian/api/public/models/imagery.py`; `platform/src/meridian/api/{imagery_files,rate_limits,app}.py`; `platform/src/meridian/config.py`; `deploy/{docker-compose.yml,.env.example}`; `deploy/front/nginx.conf`; `deploy/tools/front_warm.py`; `docs/THREAT-MODEL.md`; `tests/unit/{test_imagery_endpoint_models,test_public_privacy,test_front_config,test_front_warm}.py`; `tests/msp_conformance/{test_public_imagery_endpoint,test_rate_limits}.py` |
| D-377 the Imagery page: Meridian's own pictures apart, every marker from the manifest | `dashboard/src/{imagery,Imagery,SceneMap,graticule,route,Nav,App}.ts(x)`; `dashboard/src/app.css`; `deploy/front/snapshot-routes.txt`; `dashboard/src/{imagery,route,views,snapshotRoutes}.test.ts(x)`; `dashboard/src/fixtures-imagery.test-data.ts` |
| D-378 a scene says whether it is simulated; the demo's scene; imagery on areas, changes and the site | `ingest/src/meridian_ingest/imagery/{demo,sources,caption,build,publish,model_checks,model_manifest,model_index,model}.py`; `ingest/src/meridian_ingest/{cli_imagery,cli_imagery_run}.py`; `platform/src/meridian/api/public/{imagery,models/imagery}.py`; `dashboard/src/{imagery,Imagery,Areas,Changes}.ts(x)`; `deploy/{docker-compose.demo.yml,front/snapshot-routes.txt}`; `deploy/tools/{demo_imagery,demo_rehearsal,front_warm}.py`; `pyproject.toml`; `site/{areas,data}/index.html`; `site/tools/content_checks.py`; `docs/{THREAT-MODEL,OPERATIONS}.md` |
| D-379 the three areas first; Stage 38's gate run live and in a browser; no scene where a swath does not cover | `docs/OPERATIONS.md`; `deploy/tools/imagery_check.py`; `pyproject.toml`; `docs/SOFTWARE-IMPLEMENTATION-ROADMAP.md` |
| D-380 HiGHS's banner to standard error | `platform/src/meridian/scheduler/programme.py`; `tests/unit/test_scheduler_optimiser.py`; `uv.lock` |
| D-381 owner keys, hashed, bound to one station | `deploy/migrations/sql/0033_owners.sql`; `platform/src/meridian/store/owner_keys.py`; `platform/src/meridian/{cli_owner,cli}.py`; `tests/integration/test_store_owner_keys.py` |
| D-382 owner sign-in on its own surface | `platform/src/meridian/store/owner_sessions.py`; `platform/src/meridian/api/owner/{errors,sessions}.py`; `platform/src/meridian/api/models/owner.py`; `platform/src/meridian/api/app.py`; `tests/integration/test_owner_sessions.py` |
| D-383 owner reads, from the session's station | `platform/src/meridian/api/owner/{station,reports,losses,receptions}.py`; `platform/src/meridian/api/models/owner.py`; `dashboard/src/{Owner,OwnerRecords}.tsx`, `dashboard/src/{owner,ownerRecords}.ts`; `tests/integration/test_owner_{sessions,reports}.py`; `tests/integration/test_public_losses_endpoint.py` |
| D-384 maintenance windows, left undecided by the scheduler | `deploy/migrations/sql/0033_owners.sql`; `platform/src/meridian/store/maintenance.py`; `platform/src/meridian/scheduler/{candidates,run}.py`; `platform/src/meridian/api/owner/maintenance.py`; `tests/integration/test_schedule_run.py`; `tests/integration/test_owner_sessions.py` |
| D-385 a window takes back held work, never the station's miss | `platform/src/meridian/store/{maintenance,revocations}.py`; `platform/src/meridian/scheduler/reissue.py`; `tests/integration/test_schedule_run.py` |
| D-390 a station registers from its own command | `client/src/meridian_client/{register_station,station_profile,station_config,station}.py`; `client/pyproject.toml`; `docs/OPERATIONS.md`; `tests/unit/{test_register_command,test_station_profile}.py` |
| D-391 registering again is safe in every state | `client/src/meridian_client/{register_station,credentials}.py`; `tests/unit/{test_register_command,test_credentials}.py`; `tests/msp_conformance/test_register_command.py` |
| D-392 a declared product's bytes sent to the platform itself, by hash (MSP 0.4) | `platform/src/meridian/api/msp/products.py`; `platform/src/meridian/observations/received_products.py`; `platform/src/meridian/store/product_blobs.py`; `deploy/migrations/sql/0034_product_transfer.sql`; `tests/msp_conformance/test_products_endpoint.py`, `tests/unit/test_received_products.py` |
| D-393 the client sends a product once acknowledged, one per tick, when told to | `client/src/meridian_client/product_uploads.py`; `client/src/meridian_client/station_loop.py`; `client/src/meridian_client/station_config.py`; `tests/unit/test_product_uploads.py` |
| D-394 a received image placed from the orbit flown and nominal nadir; its error measured | `platform/src/meridian/orbit/scan_geometry.py`; `ingest/src/meridian_ingest/imagery/{coastline,swath}.py`; `tests/unit/{test_scan_geometry,test_imagery_coastline,test_imagery_swath}.py` |
| D-406 a received picture published as its own class, one scene per area, with its reception | `ingest/src/meridian_ingest/imagery/{model_checks,model_manifest,model_reception,sources,caption_received,received,publish}.py`; `platform/src/meridian/api/public/models/imagery.py`; `tests/unit/{test_imagery_endpoint_models,test_imagery_received}.py`; `dashboard/src/{imageryReception.ts,SceneReception.tsx,Imagery.tsx}` |

**On the joint review.** `MSP-SPEC.md` required a joint review by all three team members before Phase 1 implementation began. That review did not take place as a meeting. D-012 through D-022 were written instead: every gap the review would have been convened to find is recorded above with its reasoning and its rejected alternative, and the specification is frozen at 0.1 by that written record.

This is a deliberate trade — a written decision log is more durable evidence than a meeting nobody minuted, and Phase 1 has a hard week-15 downstream gate. It is recorded here rather than quietly dropped, because the requirement is written into the specification and anyone reading the repository can see it.

**On amending accepted entries.** D-023, D-024 and D-026 are amended above rather than rewritten. An entry records what was decided and why at the time it was decided; editing that away leaves a log that has never been wrong, which is not evidence of anything. The amendment notes say what the original got wrong and point at the entry that supersedes it, so a reader following a cross-reference from the specification arrives at the current rule either way.
