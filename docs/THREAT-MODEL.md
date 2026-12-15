# Threat model

What Meridian protects, from whom, where the trust boundaries are, and which line of code or which decision answers each threat. Written for Stage 23 (D-200) and kept current by every change that moves a mitigation: a commit that closes, weakens or moves one edits its row in the same commit.

**How to read a row.** Each threat names the boundary it crosses, the mitigation, and where that mitigation lives: a module, a file in `deploy/`, or a `D-` entry in `DECISIONS.md`. Its status is one of:

- **mitigated** — the control exists and a test or a CI step exercises it;
- **partial** — a control exists and leaves a stated gap;
- **accepted** — a known risk left in place, with the reason;
- **open** — not yet addressed; the row says which part of Stage 23 addresses it.

A row with no code or decision behind it is not a mitigation, whatever it says.

---

## 1. Scope

The platform (`platform/`), the reference station client (`client/`), the simulator (`simulator/`), the dashboard (`dashboard/`) and the deployment (`deploy/`). The static site (`site/`) is covered only where it shares a hostname or a decision with the platform. External archive ingest (`ingest/`) is covered as a supply-chain and data-provenance concern; it is not in the deployment image (D-138).

Out of scope: RF-level attacks (jamming, spoofing a satellite downlink), physical access to the station, and Cloudflare's own infrastructure. The station never transmits (`CLAUDE.md` rule 4, D-126), so there is no transmit path to abuse.

## 2. Assets

| ID | Asset | Why it matters |
|---|---|---|
| A1 | **Station credentials:** bearer tokens and registration keys | A token lets its holder report as that station. A registration key lets its holder mint a new token for it (D-023, D-034). The platform stores only peppered hashes (D-017); the plaintext lives on the station, in a `0600` file (`meridian_client.credentials`). |
| A2 | **Invites** | An unconsumed invite admits one new station (D-006, D-020). Stored as a sha256 hash, unpeppered, because it is short-lived and single-use. |
| A3 | **Platform secrets:** `TOKEN_HASH_PEPPER`, `METRICS_TOKEN`, the Cloudflare tunnel token, database passwords, `GRAFANA_ADMIN_PASSWORD`, the SMTP password and the Telegram bot token | Each one opens a surface. The tunnel token lets its holder serve the public hostname. |
| A4 | **The observation store's integrity** | The system of record. Every reliability figure is computed from it, and `simulated` must never be lost or forged on the way in (`CLAUDE.md` rule 5). |
| A5 | **Station locations** | Stored at full precision; published no more precisely than the station declared (D-082, D-093). |
| A6 | **Availability during a pass** | A pass is 8–15 minutes and never repeats. Downtime during one is permanent loss, not delay. |
| A7 | **Backups, snapshots, models and station archives** | A dump holds every token hash and invite hash (§ Backup and restore in `OPERATIONS.md`). Snapshots and models are regenerable from a raw snapshot. A station archive holds a station's queued reports and its products, and by construction neither its token nor its registration key (D-287). |
| A9 | **Owner keys and sessions** | An owner key lets its holder read one station in full and declare its maintenance (D-381). Stored as a peppered hash, like a token; a session as an unpeppered sha256 of 32 random bytes, absolute twelve hours (D-382). The plaintext key is printed once by the CLI and handed over out of band. |
| A8 | **Operator data** | Station name and operator label. No contact address is held in the database (D-107). A team-operated station's report address or chat id is in the sender's secret file alone (D-300). |

## 3. Actors

| Actor | Trusted with | Reaches |
|---|---|---|
| Anonymous internet client | nothing | the tunnel hostname: `/msp/v0/*`, `/api/v1/*`, `/`, `/healthz`, `/metrics` |
| Invite holder | one registration | `POST /msp/v0/register` |
| Station owner | one station's full record and its maintenance windows | `/owner/v1/*`, under a session cookie opened with their key |
| Registered station | its own identity and assignments | every MSP endpoint, under its bearer token |
| Compromised station | the same, used hostilely | as above; it holds a valid token |
| Operator | the deployment | the host, `docker compose`, the CLI inside the image, `deploy/.env` |
| Other user on the host | nothing | the host's process list and filesystem, subject to Unix permissions |
| Cloudflare | TLS termination and the edge rule (D-088) | every public request, in the clear |
| Dependency and image publishers | code that runs in the image | the build (`uv.lock`, `package-lock.json`, base images pinned by digest) |
| A pull request from a fork | nothing | CI, without secrets |

## 4. Trust boundaries

```
 internet ──TLS──▶ Cloudflare edge ──tunnel──▶ cloudflared ──▶ front:8080 ──▶ api:8000 ──▶ db:5432
   │                  (B3)                        (B3)          (B3)        (B1, B2)       (B5)
   └── station client ──────────────── MSP over the same path ────────────────┘
 operator ──▶ host ──▶ docker compose exec ──▶ meridian CLI ──────────────────▶ db   (B4)
 publishers ──▶ uv.lock / npm / base images ──▶ image ──▶ GHCR ──▶ the Pi           (B6)
 notifications ──STARTTLS / HTTPS──▶ SMTP relay or Telegram Bot API, outbound only  (B7)
 owner's browser ──▶ … front ──▶ api:8000 /owner/v1, cookie + header, never cached    (B8)
```

- **B1 — station ↔ MSP.** Untrusted input from the internet, authenticated by bearer token after registration. `meridian.api.msp`.
- **B2 — public API and dashboard.** Unauthenticated reads. `meridian.api.public`, `meridian.api.dashboard`.
- **B3 — the tunnel and the front.** Cloudflare terminates TLS; `cloudflared` carries requests to `front:8080` inside the compose network, and the front, which is nginx, forwards every one to `api:8000` (D-282). The platform sees the front container as the peer of every public request. The front keeps the last good copy of the dashboard and the public read API and nothing else.
- **B4 — operator CLI.** Trusted, and reached only through the host. `meridian …` inside the image.
- **B5 — database.** Reachable only inside the compose network (`expose`, never `ports`, in `deploy/docker-compose.yml`).
- **B6 — supply chain.** Everything that becomes code in the image without being written here.
- **B8 — the owner surface.** Authenticated by a key exchanged for a session cookie, then by that cookie and, for every change, the `X-Meridian-Owner` header. `meridian.api.owner`. The front forwards `/owner/` and keeps nothing of it.
- **B7 — outbound notifications.** The `notifications` service connects out to an SMTP relay or Telegram's Bot API to send owner reports (D-304). Nothing connects in. It is the only process holding a recipient or a channel's secret.

## 5. Threats and mitigations

### B1 — station ↔ MSP

| ID | Threat | Mitigation | Where | Status |
|---|---|---|---|---|
| M-1 | Registration without permission | Registration requires a single-use invite; a racing second use is refused | D-006, D-020, D-047; `registry.psycopg_registry.PsycopgRegistry.register` | mitigated |
| M-2 | A stolen or leaked invite used later | Invites expire and can be withdrawn; expiry binds bound invites too | D-046; `meridian invite revoke`; `store.invites.revoke_invite` | mitigated |
| M-3 | A stolen bearer token used to report as a station | Tokens are revocable at once, and rotatable through an invite bound to the station and its registration key | D-017, D-034, D-058; `meridian station revoke`; `store.station_tokens` | mitigated |
| M-4 | Guessing a token or a registration key | 32 random bytes each; the registration key is compared with `hmac.compare_digest`; the token is found by an index lookup of its hash, so there is no comparison to time | D-017, D-023 | mitigated |
| M-5 | A station reporting for another station's assignment | A token that names another station is `not_owner` | D-055; `meridian.api.msp.heartbeat`, `meridian.api.msp.observations` | mitigated |
| M-6 | A station claiming to be measured when it is simulated, or the reverse | `simulated` is fixed at registration and derived by the platform on every later record; a recovery that claims otherwise is refused | D-048, D-125, D-127 | mitigated |
| M-7 | A station rewriting its own history | Observations are append-only; a resubmission supersedes and the earlier report stays | D-015, D-070, D-071 | mitigated |
| M-8 | Oversized bodies, unbounded `health`, sample arrays, oversized headers | MSP §6's caps, checked from `Content-Length` before the body is read; a body of undeclared length is refused; `health`, Doppler and SNR arrays capped; the request head bounded by h11 | D-028, D-032, D-050, D-055, D-117, D-203; `meridian.api.request_limits` | mitigated |
| M-9 | Request floods against MSP, from one station or from anyone | Token buckets in the process: heartbeats and observations by the station's bearer token, every MSP request by the caller's address, which behind the tunnel is the edge's `CF-Connecting-IP`; `rate_limited` at 429 with `Retry-After` | D-202, D-206; `meridian.api.rate_limits`; `tests/msp_conformance/test_rate_limits.py` | mitigated |
| M-10 | A leaked database learning tokens or registration keys | Stored as `sha256(pepper ‖ secret)`; the pepper can be rotated without stranding a station | D-017, D-201 | mitigated |
| M-11 | Error bodies leaking SQL, connection strings or submitted tokens | One fixed two-field body; an unhandled exception answers `Internal error.` and the detail goes to the log | D-004; `meridian.api.errors` | mitigated |
| M-12 | Error *logs* leaking a token or a secret | A redacting filter on the log handler of `meridian serve` and `meridian jobs run`: bearer tokens, any field named as a secret, URL passwords, and every secret value the process loaded; the reference client logs none it holds | D-204; `meridian.log_redaction`; `tests/integration/test_log_redaction.py` | mitigated |
| M-13 | A write acknowledged before it is committed | The request's transaction commits before the response is sent | `meridian.api.dependencies.get_connection`; D-088's public run | mitigated |

### B2 — public API and dashboard

| ID | Threat | Mitigation | Where | Status |
|---|---|---|---|---|
| P-1 | Publishing a station's exact position | Coordinates rounded to the station's declared precision at serialisation, and only there; windows widened to whole minutes and angles to whole degrees, so a schedule cannot be inverted | D-082, D-093; `api.public.coordinate_privacy`, `api.public.window_privacy`; CI's boundary check in `ci.yml` | mitigated |
| P-2 | Publishing credentials, invite state or station health internals | Public models name their fields; `verify_public_surface.py` asserts no key matching `token\|invite\|health\|seed\|registration_key` | D-088; `deploy/tools/verify_public_surface.py` | mitigated |
| P-3 | Simulated data presented as measured | `simulated` on every item, and a badge in the dashboard | `CLAUDE.md` rule 5; D-086 | mitigated |
| P-4 | Publishing a number nobody computed | Endpoints with no computation answer `not_yet_computed` | D-086 | mitigated |
| P-5 | Scraping or flooding the public API | The edge rule, 50 requests per 10 s per IP on `/api/`, and the same figures per client in the process, keyed on the edge's header | D-088, D-202, D-206; `meridian.api.rate_limits` | mitigated |
| P-6 | Oversized requests to the public API | No body accepted, the query string capped at 2 KiB, and the request head bounded by h11 at 16 KiB | D-203; `meridian.api.request_limits`; `meridian.cli_serve` | mitigated |
| P-7 | Deep pagination as a denial of service | Keyset pagination, never offset | D-085 | mitigated |
| P-8 | Script injection or framing of the dashboard | A strict content-security policy with no inline script or style and one foreign origin for map tiles, `frame-ancestors 'none'` and `X-Frame-Options`, on every response; checked in Chromium with no violation | D-208; `meridian.api.security_headers`; `tests/msp_conformance/test_security_headers.py` | mitigated |
| P-9 | Another origin reading the API with a visitor's browser | No CORS middleware and no `Access-Control-Allow-*` header, pinned by a preflight and a plain request from another origin | D-091, D-208; `tests/msp_conformance/test_security_headers.py` | mitigated |
| P-10 | Process internals exposed through `/metrics` | A bearer token, and a 404 indistinguishable from an unrouted path without it | D-087; `meridian.metrics.access` | mitigated |
| P-11 | The public API publishes more than a visitor needs | Reviewed as a whole, field by field, with every field pinned by a test; one open finding, altitude | D-210; §7 below; `tests/unit/test_public_privacy.py` | partial — altitude to the metre, §7 |
| P-12 | One visitor served a response the front kept from another's request | Only `/`, `/assets/` and `/api/v1/` are kept, each public and the same for every caller; a `200` there carries no per-client header, and a `429`, which does, is never kept. MSP, `/metrics` and `/healthz` are forwarded and never kept. The drill asks an MSP route with the api stopped and fails if it is answered | D-282; `deploy/front/nginx.conf`, `snapshot.conf`; `tests/unit/test_front_config.py`; `deploy/tools/front_drill.py` in `ci.yml › image` | mitigated |
| P-13 | A kept copy presented as current while the platform is down | A copy is served only when the api fails, marked `Meridian-Cache: STALE` with the api's own `Date`; every view drawn from one says "Not live", with the time and its age; a copy is stale a second after it is stored, so a live api always answers for itself | D-282, D-284; `deploy/front/snapshot.conf`; `dashboard/src/snapshot.ts`; `dashboard/src/snapshot.test.ts`; `ci.yml › image › The dashboard serves its last snapshot with the api stopped` | mitigated |
| P-14 | Filling the front's cache with requests nobody needs, to push out the copies an outage would serve | The cache is capped at 256 MiB and drops what was least recently asked for; the views the dashboard shows are asked for again every five minutes by `front-warm`, so they are the last to go; the edge rule and the process limits of P-5 bound how fast it can be filled. A view outside the warmed list can still be pushed out | D-282, D-283; `deploy/front/nginx.conf`; `deploy/front/snapshot-routes.txt` | accepted — the dashboard's own views return within one warm round |
| P-15 | The station planner keeping, or leaking, the places readers ask about | The place is rounded to 0.1° in the browser and again on arrival, and only the rounded place is used or echoed. Nothing is written: no row, no copy at the front, which forwards `/api/v1/plan` by an exact location that keeps nothing, and no log line, where the redacting filter withholds the query. The fragment does not carry it. What one process keeps is the last 64 rounded places' windows, in memory. The edge sees the query in transit, as it sees every request | D-370; `meridian.api.public.plan`, `plan_search`; `deploy/front/nginx.conf`; `meridian.log_redaction`; `tests/unit/test_front_config.py`, `tests/unit/test_log_redaction.py` | mitigated |
| P-16 | Making the planner search orbits to exhaust the host | A search is a satellite at a time behind one lock, at most 20 satellites, each under a second (0.4 s at 13° N, 0.8 s at 64° N, measured); a place is searched once an hour and kept; a caller gets six new places, then one every ten seconds, beside the public bucket of P-5 | D-202, D-370; `meridian.api.rate_limits` (`PLAN_CLIENT_RATE`) | mitigated |

### B3 — the tunnel

| ID | Threat | Mitigation | Where | Status |
|---|---|---|---|---|
| T-1 | Serving the public hostname with a stolen tunnel token | The token is a `0444` file in a `0700` directory, read through `TUNNEL_TOKEN_FILE`, never in `.env`, argv or the environment; rotated from the Cloudflare dashboard | D-114, D-201, D-206; `deploy/docker-compose.public.yml` | mitigated |
| T-2 | Bypassing the edge by reaching the API port on the host | The public deployment publishes no API port, so every outside request crosses Cloudflare, which overwrites `CF-Connecting-IP`; only that file trusts the header | D-051, D-206; `deploy/docker-compose.public.yml`; `tests/unit/test_compose_hardening.py` | mitigated |
| T-3 | Public exposure with development secrets | The platform refuses to start in public mode while any secret is `change-me` | `meridian.config._refuse_placeholder_secrets` | mitigated |
| T-4 | Cloudflare reads traffic in the clear | Accepted: TLS terminates at the edge by design, and MSP carries no secret but the bearer token, which a revocation withdraws | MSP §3 | accepted |
| T-5 | Bypassing the edge by reaching the front's port on the host | The front forwards `CF-Connecting-IP` as it receives it, so the public file removes its host port as it removes the api's; the tunnel is then the only way to either | D-282; `deploy/docker-compose.public.yml`; `tests/unit/test_compose_hardening.py::test_the_public_file_removes_the_front_port_and_points_the_tunnel_at_it` | mitigated |
| T-6 | The front fails, and takes the public path and every station's MSP with it | It is one more process between the tunnel and the api. It is hardened like every service, restarts unless stopped, has its own healthcheck, and starts without the api. A station that cannot reach the platform keeps receiving on schedule and queues its reports, which the §12.1 drill checks | D-282, D-285; `deploy/docker-compose.yml`; `tests/msp_conformance/test_independence_drill.py` | accepted — delay, never loss: a report is deliverable for thirty days (D-281) |

### B4 — operator CLI and host

| ID | Threat | Mitigation | Where | Status |
|---|---|---|---|---|
| O-1 | Secrets visible in `ps` or `docker inspect` | The tunnel token is in the environment, not argv; the platform's secrets can be read from files | D-114 | mitigated |
| O-2 | A leaked platform secret cannot be replaced safely | Each secret is a file written by a tool and read at start; the pepper overlaps with its predecessor, which verifies and re-hashes but never hashes anything new; a runbook per secret | D-201; `meridian.registry.pepper_rotation`; `deploy/tools/rotate_secret.py`; `tests/integration/test_pepper_rotation.py` | mitigated |
| O-3 | Secrets committed to the repository | `.env`, `metrics_token`, `deploy/secrets/` and the Alertmanager secret files are gitignored; `.env.example` holds only `change-me` | `.gitignore`; GIT-WORKFLOW rule 4 | mitigated |
| O-4 | A compromised process escalating inside its container | Every service drops all capabilities, runs with `no-new-privileges` and a read-only root filesystem; the platform runs as uid 10001 and the database as uid 70 | D-206; `deploy/docker-compose.yml`; `tests/unit/test_compose_hardening.py` | mitigated |
| O-5 | A backup file read by someone who should not | Written `0600` by the nightly unit (`UMask=0077`); `backups/` and `*.dump` are gitignored and excluded from the image build | D-201, D-209; `deploy/systemd/meridian-backup.service` | mitigated |
| O-6 | Secrets baked into an image layer by a local build | `.dockerignore` excludes every secret path at any depth, checked by a test against each path the repository uses | D-201; `.dockerignore`; `tests/unit/test_layout.py` | mitigated |
| O-7 | A station archive copied to another disk carrying the station's identity with it | `credentials.json` and `registration_key` are never archived, under any option; a manifest that names either is refused on restore; a restore never replaces a file a station already holds | D-287; `deploy/tools/station_archive.py`; `tests/unit/test_station_archive.py` | mitigated |
| O-8 | A database dump published by CI | The `restore-elsewhere` job needs the image job's dump, so it is uploaded as a workflow artifact. It is the dump of that run's throwaway stack: the example secrets from `.env.example` and one simulated station. It is kept one day. No deployment's dump is ever uploaded by anything in this repository | D-286; `.github/workflows/ci.yml` | accepted |
| O-9 | The monitoring agent, which reads the Docker socket, used to start containers or read the host | Present only on a host that adds `docker-compose.datadog.yml`; the image is pinned by digest; it runs with no capabilities, `no-new-privileges` and a read-only root; every host path it mounts is read-only, though a read-only socket still accepts requests; its key is a `0444` file read by its own helper and in no environment; it listens on nothing. The socket is root-equivalent, so the agent is trusted with the host, which is the same trust the operator gives Docker | D-353; `deploy/docker-compose.datadog.yml`; `tests/unit/test_datadog.py` | accepted |

### B5 — database

| ID | Threat | Mitigation | Where | Status |
|---|---|---|---|---|
| D-1 | The database reachable from outside | `expose`, never `ports` | `deploy/docker-compose.yml` | mitigated |
| D-2 | A compromised API process rewriting the schema or dropping tables | The API, the jobs process and the CLI connect as `meridian_api`, which may change rows and nothing else; only `migrate` holds the owner's password | D-207; `meridian.store.database_roles`; `tests/integration/test_database_roles.py` | partial — the owner is a superuser, which TimescaleDB requires |
| D-3 | SQL injection | Every statement is parameterised through psycopg; no SQL is built from request text | `meridian.store` | mitigated |
| D-4 | Losing the database | Nightly checksummed backups kept by a daily, weekly and monthly policy, each with every table's row count taken in the dump's own snapshot; a weekly drill restores the newest into a scratch database and checks it against those counts; CI restores a dump on a second runner; an off-host copy is the operator's step | D-115, D-209, D-286; `deploy/tools/scheduled_backup.py`, `restore_drill.py`, `restore.py`; `tests/integration/test_restore_drill.py`; `ci.yml › restore-elsewhere` | partial — the off-host copy is not automated |
| D-5 | A migration failing half-way | An upgrade runs in one transaction, so a failure leaves the revision it started from; the API does not start until `migrate` succeeds; the recovery is in the runbook | D-019, D-211; `deploy/migrations/env.py`; `tests/integration/test_failure_recovery.py` | mitigated |

### B6 — supply chain

| ID | Threat | Mitigation | Where | Status |
|---|---|---|---|---|
| S-1 | A moved base image | Every base image pinned by tag and digest | D-113; `deploy/Dockerfile` | mitigated |
| S-2 | A changed dependency | `uv.lock` and `package-lock.json`, installed frozen | `deploy/Dockerfile`; `uv lock --check` in CI | mitigated |
| S-3 | A dependency or image with a known vulnerability | `pip-audit` over the whole lock, `npm audit`, and Trivy over the built image, on every change and weekly; fixable HIGH and CRITICAL fail the run | D-205; `.github/workflows/security.yml`; `deploy/Dockerfile` | mitigated |
| S-4 | Not knowing what an image contains | CycloneDX SBOMs of the Python lock, the dashboard lock and the image, kept with every run | D-205; `.github/workflows/security.yml` | mitigated |
| S-5 | Code copied from a GPL project | Read, never copy; attribution in the same commit | `CLAUDE.md` rules 2 and 3; `ATTRIBUTION.md` | mitigated |
| S-6 | External archives reachable from the deployment | `meridian-ingest` is excluded from the image | D-138; `tests/unit/test_layout.py` | mitigated |

### B7 — outbound notifications

| ID | Threat | Mitigation | Where | Status |
|---|---|---|---|---|
| N-1 | An owner's address leaking into the database, a log line, an error or an MSP message | No column could hold one; the recipients file is mounted into the sender alone; its refusals name the key, never the value; a channel's error is a class, never the server's words, and is never chained; the sender logs id, station, channel and class only. Tests plant an address and look for it in every line | D-300, D-305; `meridian.notifications`; `tests/integration/test_report_send.py::test_no_log_line_names_the_recipient`; `tests/unit/test_notification_recipients.py` | mitigated |
| N-2 | A station's name injecting a line, a header or markup into a report | Plain text only: email as `text/plain`, Telegram with no parse mode. Control and format characters are dropped from station-supplied names, which are capped at 64 characters | D-303; `meridian.notifications.wording.clean`; `tests/unit/test_notification_templates.py` | mitigated |
| N-3 | A channel's secret reaching the jobs process or a log | Mounted into the `notifications` service only, from `deploy/docker-compose.notifications.yml`; registered with the redacting filter as it is read; the Bot API URL, which holds the token, is never in a chained exception | D-204, D-206, D-304; `meridian.notifications.send.channels_from_environment` | mitigated |
| N-4 | A simulated station's report reaching a person | The notifications file is refused, the database check refuses the row, and the sender abandons any it is handed | D-301; `tests/integration/test_report_delivery_store.py`; `tests/integration/test_report_compose.py` | mitigated |
| N-5 | A failing or hanging channel delaying scheduling or changing a result | A process of its own; each attempt times out at 10 s; it writes only its attempts. A test fingerprints five tables across failed deliveries | D-304, D-305; `tests/integration/test_report_send.py::test_a_failed_delivery_leaves_every_stored_result_untouched` | mitigated |
| N-6 | A report read in transit | STARTTLS with the system's verified certificates, unless an operator turns it off in `[email]`; the Bot API over HTTPS | `meridian.notifications.channels` | mitigated |
| N-7 | A report sent twice | Delivery is at least once: a crash between sending and recording repeats it. An email's `Message-ID` is the report's, so the copy is recognisably the same | D-305 | accepted |

### B8 — the owner surface

| ID | Threat | Mitigation | Where | Status |
|---|---|---|---|---|
| W-1 | One owner reading or changing another station | The station comes from the session, never from a path or a query; a window id of another station answers `not_found`. Tests sign in with two keys for two stations | D-383, D-384; `tests/integration/test_owner_sessions.py` | mitigated |
| W-2 | A forged request from another site: signing out, declaring or withdrawing a window | The cookie is `SameSite=Strict`, and every change needs `X-Meridian-Owner: 1`, which a form cannot send and a script on another origin cannot send without a preflight the platform never grants | D-208, D-382; `meridian.api.owner.sessions.require_owner_header` | mitigated |
| W-3 | A script on the page stealing the session | `HttpOnly`; the page's CSP allows scripts from its own origin only and forms nowhere (`form-action 'none'`) | D-382; `meridian.api.security_headers` | mitigated |
| W-4 | A cookie set or shadowed by another host or path | The `__Host-` prefix: `Secure`, `Path=/`, no domain | D-382 | mitigated |
| W-5 | An owner's answer kept by the front or Cloudflare and served to someone else | Every owner response, refusals and rate limits included, is `Cache-Control: no-store` with `Vary: Cookie`; the front's `location /` forwards without keeping | D-282, D-382 | mitigated |
| W-6 | Guessing a key, or loading the database with sign-ins | 256-bit keys; sign-in five at once then one a minute per caller, the owner surface sixty then one a second; a wrong and a revoked key are refused alike | D-202, D-382; `tests/msp_conformance/test_rate_limits.py` | mitigated |
| W-7 | A key leaked from a shared machine or a paste | `mok_` makes it recognisable; `meridian owner-key revoke` ends it and every session it opened at once; a session lasts twelve hours at most, never extended | D-381, D-382 | mitigated |
| W-8 | An owner using maintenance to hide a station's failures | Only work not yet begun is taken back, and only in a window declared before it: a pass already under way, or missed before the declaration, keeps its classification. Every window is kept with when it was declared and withdrawn, and by which key | D-384, D-385 | accepted |
| W-9 | Personal data reaching the database through the owner surface | No column could hold it: keys have no label, windows no note | D-107, D-381 | mitigated |

## 6. Residual risks

Stated so that nobody has to find them.

- **A compromised station can report plausible lies about its own passes.** No protocol can tell a station that heard nothing from one that says so. Stage 25's reception evidence narrows this; it cannot close it.
- **The pepper is defence in depth, not the main defence.** Tokens and registration keys are 256-bit random values, so their hashes cannot be inverted with or without the pepper. What the pepper adds is that a database leak alone does not let an attacker confirm a guessed token offline.
- **Cloudflare is trusted** with every public request in the clear (T-4).
- **The operator is trusted.** Anyone who can run `docker compose` on the host is root there in effect.

## 7. Public API privacy review

Reviewed for Stage 23 (D-210), field by field, against one question: what does a stranger learn about a station, its operator or its site that they did not choose to publish? `tests/unit/test_public_privacy.py` pins every field below, so a field added to a public response fails the suite until this table covers it.

| Response | Discloses | Protection | Verdict |
|---|---|---|---|
| Station | `name` and `operator` verbatim, as the operator typed them at registration | a display label, not a contact; no contact is held (D-107) | accepted — MSP §4.1 does not yet tell an implementer these two are public; a spec note is owed, in its own pull request |
| Station `location` | latitude and longitude | rounded to the station's declared precision, 2 decimal places (about 1.1 km) unless it declared otherwise, at serialisation only | mitigated (D-082) |
| Station `location.alt_m` | altitude to the metre | none beyond rounding to the metre | **open** — with a terrain model, an altitude to the metre narrows a 1.1 km cell to a contour line. Rounding it to 10 m when the declared precision is coarser than 3 decimal places is proposed; it changes D-082, so it is the team's decision |
| Station capabilities | bands, modes, tracking, the declared horizon mask | the mask is what the operator chose to declare | accepted — an obstruction's bearing is a clue to the site, which the operator can see when they declare it |
| Passes, assignments, observations | when a station hears what | windows widened to whole minutes, angles to whole degrees, so a schedule cannot be inverted into an exact position | mitigated (D-093) |
| Assignment `explanation` and run fields | a decision's value and its terms (yield, frames, priority), the model's route and `model_sha256`, the passes it was weighed against, the run's status and `history_as_of`, `schedule_run_id`, `revision`, and a revocation's reason (`declined` or `offline`) | every pass named is one the passes response already publishes, and a model digest identifies a regenerable file, not a person | accepted — added by Stage 18 (D-170, D-171) and reviewed on merging Stage 23; `revoked_reason` says no more than heartbeat liveness already does |
| Reliability (`/api/v1/reliability`) | network and per-station capture rate, availability, completion and execution rates, report delays and the loss budget, as counts with intervals, and the classification's digest | debits are counted by reason and never listed (D-187), so no figure names a pass; every count is over passes and heartbeats the other responses already publish | accepted — added by Stage 20 (D-184 to D-187) and reviewed on merging Stage 23; a station's availability summarises the liveness the dashboard already shows |
| Heartbeats | state, what it holds and is listening to, clock offset, `sent_at` and `received_at` to the microsecond | no position in any field; the `health` object is never published | accepted — liveness is the point of the dashboard |
| Observations | outcome, peak SNR, provenance, `submitted_at` | no position; no raw product | accepted |
| Observation `products` | each product's kind, sha256 and size | never the station-local `uri`; a kind the station wrote is published only as a short lowercase token, else `other` (D-176) | accepted — added by Stage 19; a hash identifies a file the station holds, not a person or a place |
| Station profiles, declared (`/api/v1/stations/{id}/profiles`) | the capability's horizon mask as bins | the same mask the capabilities response publishes as declared | accepted — added by Stage 19 (D-174), and no more than the operator already chose to publish |
| Station profiles, learned | a floor per 10° of sky with the detections behind it, and the dataset and span it came from | floors to whole degrees, as D-093 publishes angles | **open** — added by Stage 19 (D-174). The operator never chose to publish it, and a skyline can in principle be matched against terrain; at 10° and whole degrees it mostly shows near obstructions. Whether a station may withhold it, as it chooses its location's precision, is the team's decision |
| Station profiles, interference | the noise floor over the station's median, by 45° of sky and 4-hour band of local solar hour, with the gains behind each cell | a tenth of a decibel; relative to the station itself, not calibrated | accepted — added by Stage 19 (D-174); a 4-hour band is too coarse to read a household's routine from, and the pattern is what loss diagnosis needs |
| Station receive chains (`/api/v1/stations/{id}/receive-chain`) | each live capability's band and frequency range; its baseline, the median and tenth-percentile SNR per 10° of elevation with the receptions behind each and the span it was trained over; its latest five receive-chain warnings with when they were raised and cleared and by how many decibels | decibels to a tenth; no azimuth, so no bearing to an obstruction or a neighbour; the capability's database id is not published | accepted — added by Stage 28 (D-295). SNR by elevation summarises the peaks every observation already publishes, and a warning says no more about a site than its receptions getting weaker already does |
| Station schedule (`/api/v1/schedule`) | one station's decisions over the next 1 to 24 hours, as the assignments response publishes each, with the pass's peak and its element set's epoch | windows to whole minutes and the peak to the degree (D-093); the epoch is public catalogue data | accepted — added by Stage 35 (D-331); the same decisions the assignments response lists, for one station over a span |
| Latest scheduling round (`/api/v1/schedule-runs/latest`) | the newest run's id, when it decided and over what horizon, its configuration, yield source and model digest, the solver and its status, objective, bound and runtime, its counts, and its decisions counted by population | no station is named; the horizon is the round's own instant, not a pass's | accepted — added by Stage 35 (D-331); the run every assignment's explanation already names |
| Conditions (`/api/v1/conditions`) | the newest planetary K index, and the newest cloud cover covering now at each point an operator asked about, each with its interval, publication time and basis, product, and source's name, licence and terms | a point is published to one decimal of a degree, MSP's coarsest declared precision, so it is never finer than a station chose (D-082, D-220); the values are a public source's | accepted — added by Stage 35 (D-331). A point is usually a station's; at one decimal it says less than the station's own published location |
| Results (`/api/v1/results`) | every settled pass under the deployment's classification: its assignment, station and satellite, its window, its class and effect on SC-4, whether a station was confirmed listening, the report's outcome, and its diagnosed cause and diagnosis id where one was made | windows widened to whole minutes (D-093), as `/losses` publishes them, so a list costs nothing D-187 protects; the evidence beside each classification is not published | accepted — added by Stage 37 (D-365) |
| Events (`/api/v1/events`) | over the last week, each station's registration, each pass's first decoded report, each diagnosed loss with its cause, and each receive-chain warning raised or cleared: its time, kind, the record's id, the station, the satellite and assignment where there is one, and `simulated` | each is a record its own endpoint already publishes, with the same time: `/stations`, `/observations`, `/losses`, `/receive-chain-warnings`. No pass window is published here | accepted — added by Stage 37 (D-363) |
| Network aggregates (`/api/v1/aggregates`) | for measured and simulated stations apart: today's passes as counts (scheduled, closed, classified by class, with a station confirmed listening, and awaiting classification), and for each of seven UTC days its capture rate and loss budget, counts with intervals and debits counted by reason, and whether the day has settled; the classification's method and digest | counts only: no pass, window or station is named, so nothing can be inverted into a schedule or a position (D-093, D-187) | accepted — added by Stage 37 (D-362) |
| Network weekly report (`/api/v1/reports/weekly`) | one settled week of the network as plain text from template `network-weekly-1`: for measured and simulated stations apart, stations registered and heard from, settled passes by class, the capture rate with its interval, the loss budget, losses by diagnosed cause, and receive-chain warnings open at the end, as counts; the week, the previous week's Monday, the template, the read's time and the facts' and text's hashes | counts only: the text names no station, satellite, pass or place, so nothing can be inverted into a schedule or a position (D-093, D-187); the earliest week offered is the first registered station's, which `/stations` already publishes | accepted — added by Stage 37 (D-367) |
| Success criteria (`/api/v1/reports/criteria`) | `not_yet_computed` until `REPORT_CRITERIA` names a summary; then a sealed evaluation run's hash, method and span, and for SC-1 to SC-5 and SC-7 to SC-9 whether each was measured and on whose passes, its figures with intervals, targets and the counts they are over, the section's verdict, whether it may be claimed and why not, or the reason it was not measured | aggregates from a sealed run only: no station, pass or place is named; the file is checked whole against `criteria-summary-1`, including each criterion's simulated label, and refused rather than served in part | accepted — added by Stage 37 (D-368) |
| Satellite tracks (`/api/v1/satellites/tracks`) | each tracked satellite's sub-satellite point every minute for the next ninety minutes, to a hundredth of a degree, with its element set's epoch, age and source; each satellite without a track, and why | nothing about a station is read: a ground track is a property of an orbit and a public element set | accepted — added by Stage 37 (D-361) |
| Station planner (`/api/v1/plan`) | for a place a reader gives, rounded to 0.1° and echoed so, at sea level: each satellite with a live downlink, its downlinks, its element set's epoch, age and source; each pass under way or rising in the next 48 hours against a 10° floor, its window widened to whole minutes, its culmination floored to the minute, its angles to whole degrees, and configuration A's probability to a hundredth or a stated absence; the model's configuration, training population, hash and `as_of`; each satellite not searched, and why | nothing about a station is read. The place is the reader's own: never stored, kept by the front or logged (P-15). Windows and angles follow D-093, for one rule everywhere | accepted — added by Stage 37 (D-370) |
| Evidence packages (`/api/v1/datasets`, `/api/v1/datasets/{name}/{file}`) | `not_yet_computed` until `EVIDENCE_INDEX` names an index; then each package's content, snapshot and configuration hashes, transformation, span, licence and citation, each population's file and reception count with its simulated label, and each file's name, digest and size; and each listed file itself: per reception, its assignment, pass, station and satellite ids, frequency and mode, whether listening was confirmed, its outcome, peak SNR, noise floor, gain and frame counts, its verdicts, the causes each diagnosis tested, its products by hash, and every content hash | **only the public cut is published**: every time widened to the minute and every angle to the degree, no SNR or Doppler series and nothing a diagnosis's tests found, so a station is located no more finely than D-093 allows; no coordinates, names, notes or product locations (D-310); the published manifest drops the path it was built from; the index names no seed, which the package's own files state and which draws nothing (D-312); the index is checked whole, and a file is served only while it has the digest the index states | accepted — added by Stage 37 (D-369) |
| Model insight (`/api/v1/insights/model`) | `not_yet_computed` until `REPORT_SUMMARY` names a summary; then a sealed model run's hash and method, its label, its source's name, licence, terms and retrieval span, its temporal split, its completeness ratio, and per configuration its test counts, Brier score against the base rate, skill, intervals and ten calibration bins, or a reason it is not computable | aggregates over archive receptions only: no station, pass or place is named; the file is checked whole against `model-summary-1` and refused rather than served in part | accepted — added by Stage 35 (D-331, D-332). It republishes no archive record, only figures computed from them, which the source's licence permits with credit (D-134) |
| Losses (`/api/v1/losses`) | each diagnosed loss: its assignment, station and satellite, its window, its class, its cause or *undetermined*, and every cause tested with whether it fired, its support and a listed set of what it found | windows widened to whole minutes (D-093); findings published only from `PUBLISHED_FINDINGS`, angles to the degree, decibels and seconds to a tenth; the obstruction test's marked sectors, the raw noise floor and baseline, and the interference cell are withheld | accepted — added by Stage 35 (D-331). A list, where the budget's debits are only counted (D-187), because a widened window names no exact instant; what a loss says about a site is what its observation's outcome already says |
| Receive-chain warnings (`/api/v1/receive-chain-warnings`) | every station's warnings in one list, open by default: the station, the chain's band and frequency range, and each warning as the station's receive-chain response publishes it | the same coarsening as that response, decibels to a tenth and no azimuth; the warning's own id as the cursor | accepted — added by Stage 35 (D-331); it gathers what each station's response already publishes |
| Station uptime (`/api/v1/stations/{id}/uptime`) | heartbeats and listening heartbeats per hour, and the heartbeat interval | a count per hour; the heartbeats response already lists each one | accepted — added by Stage 19 (D-178) |
| Areas of interest (`/api/v1/areas`) | each published area's label, size and bounding box; its public-product series and changes, with each value's sources and the report's hash | served only while the deployment sets `AREAS_PUBLISHED`; never a note, a polygon, an owner or a reception count; a label that looks like an address, a phone or an email is refused at registration (D-227) | accepted — added by Stage 34 (D-326); the team accepted publishing on 2026-11-07 (D-366). Only the team registers an area, so each published place is one somebody accountable chose |
| Pagination cursors | the sort key of the last row served | every cursor is an id or a value the same response already publishes, never a timestamp the response widens | checked, no leak |
| Satellites, transmitters, simulator runs | public catalogue data; a run's id and station count | nothing about a person or a place | accepted |
| Every response | never a token, a registration key, an invite, `health`, a seed or a client version | the models name their fields, D-088's verifier checks from outside, and the test above checks from inside | mitigated |

**What the platform holds about operators, and for how long.** A station's name, operator label and full-precision location, which scheduling needs; the hashes of its credentials; the opaque `health` object of every heartbeat, capped at 4 KiB (D-055), which a station could fill with anything, including a hostname. Container logs hold the tunnel's address rather than a caller's, and rotate after three 10 MB files (D-114); the rate limiter holds callers' addresses in memory only (D-202). Heartbeats and observations are kept indefinitely: Stage 19 decided that raw rows are the evidence every reliability figure is regenerated from, and are never dropped on a timer (D-178). That is the largest store of operator data; Stage 33 revisits its retention across deployment tiers with measured volume, and the open D-135 covers what a station keeps.
