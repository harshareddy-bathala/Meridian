# Operations

How to run a Meridian deployment: bring it up, admit stations, keep it scheduling, back it up, and read what it says when something goes wrong.

Every command runs from the repository root. `compose` below is shorthand for:

```bash
docker compose -f deploy/docker-compose.yml
```

Decisions this page puts into practice: D-109 to D-115, D-120 to D-128 for station reception, D-138 to D-142 for external archive ingest, D-143 to D-154 for dataset snapshots, D-155 to D-164 for models, D-165 to D-172 for scheduling, D-200 to D-211 for Stage 23's hardening, and D-280 to D-287 for Stage 33's custody, front and drills. The staged build order is in `SOFTWARE-IMPLEMENTATION-ROADMAP.md`.

---

## Bring-up

### First time

```bash
cp deploy/.env.example deploy/.env
cp deploy/prometheus/metrics_token.example deploy/prometheus/metrics_token
```

**The env file goes in `deploy/`, beside the compose file.** Compose reads `.env` from there, whatever directory the command runs in. A copy at the repository root is ignored unless every command passes `--env-file .env` (D-114).

**Before anything is public, replace every `change-me`:**
- `POSTGRES_PASSWORD`, `TOKEN_HASH_PEPPER`, `REGISTRATION_INVITE_TOKEN`, `METRICS_TOKEN` and `GRAFANA_ADMIN_PASSWORD` in `deploy/.env`;
- the same `METRICS_TOKEN` value in `deploy/prometheus/metrics_token`.

The platform refuses to start in public mode while any of them is still `change-me`. Running with `deploy/docker-compose.public.yml`, setting `TUNNEL_HOSTNAME`, or a non-loopback `PUBLIC_BASE_URL` puts it in public mode.

**On a real deployment, keep the secrets in files instead** (D-201). `deploy/tools/rotate_secret.py init` writes them into `deploy/secrets/`, carrying over any value already set in `deploy/.env`, and `deploy/docker-compose.secrets.yml` mounts them. Add that file to every command:

```bash
python deploy/tools/rotate_secret.py init
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.secrets.yml up -d
```

§ Rotating secrets below is how each one is replaced.

### Pull or build

| Host | Command |
|---|---|
| Raspberry Pi | `compose pull`, then `compose up -d` |
| Laptop, from this checkout | `compose up -d --build` |

The platform image is `ghcr.io/harshareddy-bathala/meridian:main`, published for amd64 and arm64 once CI passes on `main` (D-113). `MERIDIAN_IMAGE` in `deploy/.env` pins another tag, such as `sha-<commit>`.

**One-time step: the package starts private.** On GitHub, open the repository's *Packages* → *meridian* → *Package settings* → *Change visibility* → *Public*. Alternatively, on the Pi, run `docker login ghcr.io` with a token that has `read:packages`.

### Profiles

| Profile | Adds | Needs |
|---|---|---|
| *(default)* | `db`, `migrate`, `api` on `:8000`, `jobs` | `deploy/.env` |
| `metrics` | Prometheus, Alertmanager, Grafana on `:3001` | `deploy/prometheus/metrics_token` |
| `sim` | catalogue and invite seeding, a simulated fleet | nothing more |
| `demo` | the same two services for a fifty-station fleet under the `demo` scenario, in a state volume of its own (D-330) | `-f deploy/docker-compose.demo.yml`, which gives the api and jobs the demonstration's one-hour settle margin (D-333); not together with `sim` |

```bash
compose --profile metrics up -d
compose ps                      # every service with a healthcheck says (healthy)
curl http://localhost:8000/healthz
```

### Going public

The public deployment is an override file, `deploy/docker-compose.public.yml`, not a profile (D-206). It adds the Cloudflare tunnel, removes the front's host port, tells the API to trust the edge's `CF-Connecting-IP` for rate limits, and **removes the API's port from the host**, because a profile can add a service but cannot take a port away. It needs Docker Compose 2.24.4 or later.

```bash
python deploy/tools/rotate_secret.py init                    # once, § Rotating secrets
python deploy/tools/rotate_secret.py set tunnel_token < token.txt
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.secrets.yml \
  -f deploy/docker-compose.public.yml --profile metrics up -d
```

With it, `curl http://localhost:8000` on the host is refused, as intended. Reach the API through the hostname, or inside the network:

```bash
compose exec api python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/healthz').read())"
```

`compose` in the commands elsewhere on this page then means all three files.

**Keep Cloudflare's Rocket Loader, e-mail obfuscation and Web Analytics off for the tunnel hostname.** Each injects a script, and the dashboard's content-security policy refuses anything not served by the platform itself (D-208), so the page would load without them and log a violation in the browser's console.

### The front

`front` is nginx before the api (D-282). It forwards every request, and keeps the last good copy of the dashboard and the public read API. **A visitor gets the api's answer whenever the api gives one**; a kept copy is served only when the api does not answer, marked `Meridian-Cache: STALE` and carrying the time the api made it. MSP, `/metrics`, `/healthz` and the station planner's `/api/v1/plan` are never kept (D-370).

- **A change to `deploy/front/` reaches a running front only when it is recreated.** `nginx.conf` and `snapshot.conf` are bind-mounted, nginx reads them once at start, and `compose up -d` does not recreate a container whose mounted file changed. After an upgrade that touches them, `compose up -d --force-recreate front`. Measured on Stage 37: a front left running from before D-370 went on keeping planner answers until it was recreated. To check one, `curl -sI 'http://localhost:8080/api/v1/plan?lat=0&lon=0'` carries no `Meridian-Cache` header.
- **On a laptop or in CI** the dashboard is on `http://localhost:8080` through the front, and on `:8000` straight from the api. Set `FRONT_PORT` in `deploy/.env` to move it.
- **A recreated api is unseen for up to twenty seconds.** `compose up` recreates the api when its configuration changes, and secret rotation does it on purpose; the new container has a new address, and the front looks the name up every ten seconds and holds a failed lookup as long. Until it finds the api, views are served as copies, marked `STALE`, and MSP requests fail and are retried by the stations. `front_drill.py` gives the front half a minute before it judges.
- **On the public deployment** the front has no host port, like the api. **Set the tunnel's origin to `http://front:8080`** in Cloudflare's dashboard, under the tunnel's public hostname; the token carries it, not this repository. An origin left at `http://api:8000` still works, but bypasses the front, so the dashboard goes down with the api.

See what it would serve with the api down:

```bash
curl -sI http://localhost:8080/api/v1/reliability | grep -i -e meridian-cache -e '^date'
compose stop api        # then the same curl: STALE, and the Date the api gave it
compose start api
```

**The dashboard says when it is showing a copy** (D-284): each view drawn from one carries a "Not live" line with the time the platform made it and its age, and clears it on the first refresh after the platform answers. A view nobody warmed says the platform did not answer and no copy was kept.

**`front-warm` keeps a copy of every view**, not only of the views someone opened (D-283). Every `FRONT_WARM_INTERVAL_S`, five minutes by default, it asks the front for the page, its assets and each route in `deploy/front/snapshot-routes.txt` for every station, and prints one line:

```bash
compose logs --tail 3 front-warm
# warmed 21 views for 3 stations: 0 failed, 0 stale
```

`N stale` means the api did not answer during that round and the front served its copies; nothing was refreshed. A failed view is named with its status. To warm once by hand on a laptop, `python deploy/tools/front_warm.py`, against `:8080`.

**A new view in the dashboard needs a route in that file.** `npm test` fails until the file and the dashboard's requests agree.

The copies are on the `front-cache` volume and survive a restart. To drop them, `compose stop front && docker volume rm meridian_front-cache && compose up -d front`.

### The map's basemap

The dashboard's map draws the Earth from tiles it ships with, and over it country and region borders and place names from an OpenStreetMap extract the platform serves at `/basemap/` (D-408). The extract and its fonts are about 63 MB, so they are not in the repository or the image: install them once on each host, and the map uses them from then on with every network down.

```bash
python deploy/tools/fetch_basemap.py            # into data/basemap/, about a minute
python deploy/tools/fetch_basemap.py --check    # offline: the installed files are the pinned ones
compose up -d api                               # an api started before the install serves it after this
```

- **Every input is pinned by SHA-256**: the pmtiles tool that cuts the extract (x86_64 or arm64, downloaded into a temporary cache and installed nowhere), the extract of Protomaps' daily build to zoom 6, and the Noto Sans fonts at a fixed commit. A download that does not match is refused before anything is written.
- **The api serves `/basemap/` only once `manifest.json` is there**, and the tool writes it last. Until then the map draws the Earth and the graticule alone and says nothing is missing; that is the map D-092 designed to stand on its own.
- **Protomaps keeps about two months of daily builds.** After the pinned one is gone, a fresh install fails at the download. Copy `data/basemap/world.pmtiles` from a host that has it and install with `--world <file>`, which checks it against the same hash; or move the three pins in the tool to a newer build in a change of its own.
- **`BASEMAP_HOST_DIR`** in `deploy/.env` moves it from `../data/basemap`. The api mounts it read-only at `/basemap`.
- **The front forwards it and keeps no copy** (`/basemap/` in `nginx.conf`): the map reads one file by byte ranges, which only the api answers. With the api down, the map loses the names and keeps the Earth.
- **Credit.** The map shows "© OpenStreetMap contributors, Protomaps" whenever the basemap is drawn, which the data's licence (ODbL) asks for. `ATTRIBUTION.md` lists the rest.

### Database roles

The API, the jobs process and the CLI inside them connect as `meridian_api`, which may read and write rows and cannot change the schema; `meridian_reader` may only read; only `migrate` uses the owner (D-207). `migrate` runs `meridian db roles` after every migration, so the roles, their grants and their passwords are put right by every `up`.

- **A query by hand, read-only:** `compose exec db psql -U meridian_reader -d meridian`. Inside the database container the local socket needs no password; from another container, use `READER_DATABASE_PASSWORD`.
- **"permission denied" from the API after a manual schema change:** a table created other than by `migrate` has no grants yet. `compose run --rm migrate` grants it.

### Container hardening

Every service drops all Linux capabilities, runs with `no-new-privileges`, and has a read-only root filesystem (D-206). What each writes is a named volume or a tmpfs listed beside it in the compose file. The database runs as its own user, uid 70, from the start.

- **A service that fails with "Read-only file system"** is writing somewhere new. Give it a tmpfs, or a volume if the data must survive a restart, in the compose file, and say why beside it.
- **`compose run` for a command that writes files,** such as `meridian snapshot export`, needs a volume for its output, which § Dataset snapshots already mounts.

Bringing the whole stack up on a clean machine takes under ten minutes. CI measures it on every pull request, for the default and `metrics` profiles together.

---

## Everyday commands

The platform's CLI is in the image, so `compose exec api meridian …` runs it against the deployment's own database.

| Task | Command |
|---|---|
| Admit a station | `compose exec api meridian invite create --label <who>` — prints the invite once |
| Admit several | `compose exec api meridian invite create --label <who> --count 5 > invites.txt` |
| Register a station with its invite | on the station: `meridian-register --config station.toml`, which prompts for it; safe to run again (D-390, D-391) |
| List invites | `compose exec api meridian invite list` |
| Recover a station that got 401 | `compose exec api meridian invite create --label <who> --for-station <station_id>`, then `meridian-register --config … --rotate` on the station (D-034, D-391) |
| Shut a station out | `compose exec api meridian station revoke --station-id <station_id>` |
| Give a station's owner a key | `compose exec -T api meridian owner-key create --station-id <station_id>` — prints the key once; § Station owners |
| List or revoke owner keys | `compose exec api meridian owner-key list [--station-id <id>]`, `… owner-key revoke --key-id <n>` |
| Rotate a platform secret | `python deploy/tools/rotate_secret.py rotate <name>` — § Rotating secrets |
| Load satellites | `compose exec api meridian catalogue load --file deploy/catalogue/development.json` |
| Migration status | `compose exec api meridian db status` — exit 0 only when at head |
| Apply migrations, and re-grant the database roles | `compose run --rm migrate` |
| Check that the newest backup restores | `python deploy/tools/restore_drill.py --latest backups` |
| Generate passes now | `compose exec api meridian passes generate --from <ISO-8601 Z> --to <ISO-8601 Z>` |
| Schedule now | `compose exec jobs meridian schedule --from <ISO-8601 Z> --to <ISO-8601 Z> [--config /datasets/schedule.toml]` — A on the elevation proxy without `--config` (D-168) |
| One scheduling round now | `compose exec jobs meridian jobs run --once` |
| How recent schedule runs fared | `compose exec api meridian schedule runs [--limit 20]` — § Stored measurements and profiles |
| Pass timing error, clock-corrected | `compose exec api meridian passes timing [--station <id>]` — § Stored measurements and profiles |
| Build the horizon and interference profiles now | `compose exec jobs meridian profiles build` — the jobs service does it each round |
| Run the simulator | `compose --profile sim up -d` — `SIMULATOR_*` in `deploy/.env` set count, seed, scenario and catalogue |
| Run the demonstration fleet | `docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.demo.yml --profile demo up -d` — fifty stations, about one in five with one fault, losses diagnosed an hour after each pass; `DEMO_*` in `deploy/.env` (D-330, D-333) |
| Judge the demonstration fleet's faults | `compose exec -T demo-simulator cat /var/lib/meridian-sim/faults.jsonl \| compose exec -T api meridian reliability faults --ledger -` |
| Check the public surface | `python deploy/tools/verify_public_surface.py https://<hostname>` |
| Fetch and load an external archive | `uv run meridian-ingest …` — its own binary, not in the image; § External archive ingest |
| Freeze the database into a raw snapshot | `compose run --rm --no-deps … api meridian snapshot export --since <ISO-8601 Z>` — § Dataset snapshots |
| Label a raw snapshot | `uv run meridian snapshot label <dir>` — needs no database; § Dataset snapshots |
| Read a dataset's completeness and weights | `uv run meridian snapshot completeness <dataset dir>` — § Completeness and weights |
| Fit a model on a dataset | `uv run meridian model fit <dataset dir> --config model.toml` — needs the `fit` extra; § Models |
| Judge a model | `uv run meridian model evaluate <model dir>` — § Models |
| Compare the schedulers and the oracle | `uv run meridian schedule evaluate <dataset dir> --config schedule-evaluation.toml` — needs no database; prints frames per station-hour and SC-1 (D-172); see `deploy/schedule-evaluation.toml.example` |
| Reliability now | `compose exec api meridian reliability report` — § Reliability figures |
| Why a pass counted as it did | `compose exec api meridian reliability explain <assignment id>` |
| Classify settled passes now | `compose exec api meridian reliability classify` — the `jobs` service does this every round |
| Reliability from a dataset | `uv run meridian snapshot reliability <dataset dir>` — needs no database |
| Build an evaluation report | `uv run meridian report build --snapshot <raw snapshot> --config analysis/configs/evaluation.toml.example --seed <n>` — needs no database; § Evaluation reports |
| Check a report regenerates | `uv run meridian report verify <run dir>` — § Evaluation reports |

**Scheduling needs no command.** The `jobs` service generates passes, schedules them, and builds the profiles under `SCHEDULE_CONFIG` (configuration A on the elevation proxy when it is unset, D-170) every `SCHEDULE_INTERVAL_S` (default 300), over the next `SCHEDULE_HORIZON_S` (default 21600), in every deployment (D-110). Each round then expires work nobody took and classifies every pass that has settled (D-182, D-183). The commands above are for filling a horizon by hand. Every task is idempotent, so running them beside the service writes nothing twice.

---

## Station reception

The station can simulate a pass, replay a file or capture from an RTL-SDR
(D-120 to D-128, D-395 and D-396). **The hardware path has only been tested
with simulated samples and stand-in executables.** Commission it on the station
before drawing any conclusions about actual reception.

### Configuring a station

One TOML file says what a station is (D-127). Every table is optional, and what
is left out takes the default below. **An unknown table or key is refused by
name** rather than ignored, so a typo stops the station at start-up instead of
at the end of a pass.

```toml
[station]
base_url = "https://dash.meridian.org.in"   # default http://localhost:8000
state_dir = "/var/lib/meridian-station"     # default: "state" beside this file

[receiver]
kind = "simulated"        # also "replay" or "rtl_sdr"
sample_rate_hz = 1000     # the simulated receiver's rate

[decoders.lrpt]           # one table per mode; a mode with none is not attempted
argv = [
  "meridian-satdump", "{recording}", "{report_path}",
  "--output-dir", "{output_dir}", "--sample-rate-hz", "{sample_rate_hz}",
  "--sample-format", "{sample_format}", "--product", "dataset", "dataset.json",
]
timeout_s = 900.0

[policy]
snr_threshold_db = 3.0    # what counts as a detection
minimum_coverage = 0.8    # how much of the window a capture must span

[disk]
bytes_per_second = 2048000   # the receiver's write rate, for the disk guard
margin = 1.25
reserve_bytes = 1073741824

[retention]
keep_recordings = false   # true keeps each recording after its result is sent
products_max_bytes = 2147483648   # the product store's cap; oldest evicted first

[products]
upload = false   # true sends each declared product's bytes to the platform (D-393)
```

To replay recordings instead of receiving, name one per assignment:

```toml
[receiver]
kind = "replay"

[receiver.recordings.as_44b2]
path = "recordings/pass.cf32"     # relative to this file
sample_rate_hz = 1000
sample_format = "cf32"            # u8, s8, s16 or cf32
centre_freq_hz = 137900000        # must be within Doppler of the assignment's
gain_db = 32.8
```

**Whether the station is simulated is not in this file.** It is written into the
credentials when the station registers, and read back from there, so no edit here
can make a simulated receiver report for a station the platform records as
measuring the real sky (D-125, D-127). A station whose credentials predate that
field counts as measured, which refuses a synthetic receiver rather than
admitting one.

The state directory holds everything the station owns: `credentials.json`,
`registration_key`, `held.json`, `outbox/`, `captures/` and `products/`.

### Registering a station

A station registers once, from its own command, with an invite an operator
issues on the platform (D-390). Say what the station is in a `[profile]` table of
the same file. Only `meridian-register` reads it; the running station ignores it.

```toml
[profile]
name = "station-001"
operator = "meridian"
lat_deg = 12.9716
lon_deg = 77.5946
alt_m = 920.0                       # above the ellipsoid; required
location_precision_decimals = 2     # how precisely it is published, 1 to 6
horizon_mask = [[0.0, 5.0], [90.0, 12.0]]   # [azimuth_deg, min_elevation_deg]
# simulated = true                  # only with a simulated or replay receiver,
# simulator_run_id = "…"            # and then with both of these (MSP §5)
# seed = 7

[[profile.chains]]                  # one table per receive chain
band = "vhf"                        # vhf, uhf, l, s or other
freq_min_hz = 136000000
freq_max_hz = 138000000
modes = ["lrpt"]
polarisation = "rhcp"               # rhcp, lhcp, linear_v, linear_h, linear or none
tracking = false
min_elevation_deg = 10.0
```

On the platform, issue the invite and hand it over out of band:

```bash
docker compose -f deploy/docker-compose.yml exec api meridian invite create --label station-001
```

On the station, as the account that runs it, register:

```bash
meridian-register --config /etc/meridian/station.toml            # prompts for the invite
meridian-register --config /etc/meridian/station.toml --invite-file invite.txt
```

**The invite is never an argument**, because shell history and the process list
keep one: it comes from a prompt that does not echo, a file, or standard input
with `--invite-file -`. Delete the file afterwards. The command prints the station
id and where the credentials are, never the token.

**Running it again is safe** (D-391). A registered station sends nothing and
needs no invite. A run that failed, because the platform was unreachable or the
answer was lost, is repeated with the same invite: the key written before the
first attempt makes the platform recognise it, for up to an hour and until the
station's first heartbeat (D-023). Unreadable credentials stop the command
before it sends anything.

**A revoked token** (the station stopped with exit 1 and said so, D-024): issue
an invite bound to the station, `meridian invite create --label <who>
--for-station <id>`, and run `meridian-register --config … --rotate`. The station keeps its id and gets
a new token. If the platform answers with a different station, the invite was
not bound. The command then keeps the old credentials and names the new station
for you to revoke.

A `simulated` or `replay` receiver can only register a simulated station, and
a receiver that hears the sky only a measured one (D-125). The command refuses the
other pairing before spending the invite.

### Running a station

```bash
meridian-station --config /etc/meridian/station.toml
```

The equivalent module command is `python -m meridian_client.station --config …`. `--ticks N` stops after N ticks, for a commissioning run.

**It does not register.** Registration consumes an invite and mints the only copy
of a bearer token (D-023), so a station with no credentials says so and stops
rather than quietly burning an invite. Register it first, as above.

A revoked token stops the station with the sentence that says what to do, and
exit code 1 (D-024).

### Commissioning the RTL-SDR station

Run the following from the repository root on the **station host**. Install
Python 3.11 with venv support, `rtl_sdr` and SatDump 2 separately. Use a system
Python accessible outside home directories.

On a dedicated RTL-SDR station, keep the kernel's DVB-T driver from claiming
the dongle. The blacklist affects other TV receivers using the same modules.
If the driver is already in use, stop its consumer or reboot after installing
the blacklist. Check that the host's udev rules give the device to `plugdev`.
The group must exist for the service to start.

Wait for clock synchronisation before the first capture. A [Pi 5 real-time
clock](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#real-time-clock-rtc)
can keep time across power loss with a backup battery. Verify the network time
service on the host as well. The example uses systemd-timesyncd. On a chrony
host use its wait service instead.

```bash
sudo install -m 0644 deploy/station/blacklist-rtlsdr.conf /etc/modprobe.d/
sudo modprobe -r dvb_usb_rtl28xxu   # if loaded and idle
getent group plugdev || sudo groupadd --system plugdev
sudo systemctl enable --now systemd-time-wait-sync.service
timedatectl show --property=NTPSynchronized
```

```bash
sudo useradd --system --user-group --groups plugdev --home-dir /var/lib/meridian-station --shell /usr/sbin/nologin meridian-station
sudo install -d -m 0700 -o meridian-station -g meridian-station /var/lib/meridian-station
sudo python3.11 -m venv /opt/meridian-station
sudo /opt/meridian-station/bin/python -m pip install ./client
sudo install -d /etc/meridian
sudo install -m 0640 -g meridian-station deploy/station/station.toml.example /etc/meridian/station.toml
sudo install -m 0644 deploy/station/meridian-station.service /etc/systemd/system/
sudo systemd-analyze verify /etc/systemd/system/meridian-station.service
sudo systemctl daemon-reload
```

These are first-install commands. Preserve existing configuration on upgrades.
Set `station.base_url` to the platform, and replace every value under
`[profile]` with this station's own. Register once, as § Registering a station
describes, before enabling the unit. Check the unit's `PATH` for both
external programs. For an existing account, run
`sudo usermod -aG plugdev meridian-station` so manual checks and the unit have
the same device access. Keep credentials under the service account's state
directory.

With the service stopped, check USB access and sample flow as the service
account. Stop the test with Ctrl+C after a few seconds. Investigate any
`usb_claim_interface error` or sustained sample loss before enabling the unit.

```bash
sudo -u meridian-station rtl_test -s 1024000
```

The [`rtl_test -t` benchmark](https://manpages.debian.org/testing/rtl-sdr/rtl_test.1.en.html)
is specific to Elonics E4000 tuners. Use the sample stream check above for
other tuners.

Before commissioning, check the installed SatDump pipeline's help for
`meteor_m2-x_lrpt`, `baseband`, `--samplerate` and `--baseband_format cu8`.
Run the offline replay below as the service account. Inspect the spectrum of a
recorded pass for a spike at the centre frequency. Compare the same recording
with and without DC blocking if the installed offline pipeline supports it.
Record the result in `docs/DECISIONS.md` before changing the decoder defaults.
The receiver tunes to the assignment frequency and applies no offset.

The example uses automatic gain. The assignment supplies the frequency.
At 1,024,000 complex samples/s a 900-second capture writes 1,843,200,000 bytes
before any timing margin. The disk guard uses two bytes per sample plus the
configured margin and reserve. Allow space for decoder output too. The example
keeps recordings for inspection. Set `keep_recordings = false` after validation.
The product cap applies only to the content-addressed copies.

The receiver waits up to three seconds for samples and for the exact frequency
and rate on stderr. A refusal is `not_attempted`. Check `receiver.stderr.log`
for device access, rate and tuning. A child exit or a recording that stops
growing ends listening. An interrupted capture is `aborted`.

After registration, enable the service and follow the log.

```bash
sudo systemctl enable --now meridian-station.service
sudo journalctl -u meridian-station.service -f
```

A configuration, credential or argument error (exit 1 or 2) leaves the unit
stopped. Fix the cause and run `sudo systemctl restart meridian-station`.
Stopping the unit stops the receiver and decoder children as well. Leave the
capture folders in place for restart recovery.

### Replaying a recording offline

```bash
meridian-replay --config station.toml \
    --assignment as_44b2.json --recording pass.cf32 --sample-rate-hz 1000
```

Puts one recording through the real pipeline — the same executor, capture folder,
decoder program and outcome rules — and writes the MSP 0.3 body a station would
have queued to stdout, or to `--out`. This is how a decoder wrapper and a
threshold are checked against a pass you already have.

**It cannot submit.** The runner has no transport at all, so nothing it produces
reaches the platform (D-128); the body names the recording it replayed. It leaves
the station's own state directory alone, and a pass it has to refuse — a
recording tuned to another satellite, say — still prints the `not_attempted`
observation the station would have sent.

`--assignment` takes one MSP §4.3 assignment as JSON, as a heartbeat response
delivered it.

For the RTL-SDR example, run in a writable directory with a recorded pass
and its matching assignment. Use a fresh work directory outside station state.

```bash
/opt/meridian-station/bin/meridian-replay --config /etc/meridian/station.toml \
    --station-id st_7fa3c1 --assignment assignment.json --recording pass.u8 \
    --sample-rate-hz 1024000 --sample-format u8 --work-dir replay-check
```

The station ID here is an example for offline use. Check
`replay-check/captures/<assignment_id>/decoder.stderr.log`, the report and
`replay-check/products/`. Without `--work-dir` these files are temporary.
The saved replay cannot evict products from the live station.

### The capture folder

Each assignment the station works gets `<state>/captures/<assignment_id>/`, beside `held.json` and `outbox/`:

| File | What it is |
|---|---|
| `manifest.json` | The assignment, what was tuned and recorded, and the phase reached |
| `recording.u8` | The recording, when the station made it; a replayed file stays where the operator put it |
| `receiver.stderr.log` | Device startup, rate and tuning from rtl_sdr |
| `decoder_output/` | Whatever the decoder writes; emptied before every decode |
| `decode_report.json` | The decoder's report, read by the client |
| `decoder.stdout.log`, `decoder.stderr.log` | The decoder's own output |

The phases are `refused`, `capturing`, `captured`, `decoding`, `reported` and `handed_over`. **A restart resumes every folder from its phase**: an interrupted capture is decoded and reported `aborted`, a decode is run again, and a result not yet marked handed over is handed over again. Rebuilt from the same files, it is byte-identical, so the platform stores it once (D-123).

- **Recordings** are deleted once their result is handed over, unless the station keeps them. A replayed file is never deleted.
- **Folders** are pruned thirty days after hand-over.
- **An unreadable manifest** is logged and left alone for an operator. Nothing overwrites it.
- **Recordings never belong in git.** `*.u8`, `*.cf32`, `*.iq` and `captures/` are ignored.

### Decoders

Each mode maps to one command. The command is an argv, never a shell line, and may use only these placeholders:

`{recording}` `{output_dir}` `{report_path}` `{sample_rate_hz}` `{sample_format}` `{centre_freq_hz}` `{mode}`

An unknown placeholder, a format spec, or a placeholder in the program name is refused when the command is built. The decoder runs in its own session at a lower CPU priority, one decode at a time, oldest first. When its timeout expires, its whole process group is sent SIGTERM, then SIGKILL five seconds later (D-124).

**A mode with no decoder is refused before capture**, and the pass is reported `not_attempted`.

**The supplied `meridian-satdump` wrapper** runs the [offline SatDump CLI](https://docs.satdump.org/)
inside this timeout. The example selects `meteor_m2-x_lrpt` (72k).
Select `meteor_m2-x_lrpt_80k` for the 80k [pipeline](https://github.com/SatDump/SatDump.Docs/blob/master/pipelines.rst).
Each `--product KIND RELATIVE_PATH` names a required, nonempty file under
`decoder_output/`. Check the installed pipeline's output on replay and repeat
this option for each image to keep. The example names only `dataset.json`.
A catalogue cannot establish frame counts or a detection time. The station
retains the declared files by hash and reports `aborted` until a validated
reader supplies measurements. There is no product upload in MSP 0.3.

**Every decoder must write Meridian's report** to `{report_path}`. The following
illustrates the optional measurements using simulated values.

```json
{
  "format": 1,
  "decoder": "satdump",
  "decoder_version": "1.2.2",
  "frames_decoded": 412,
  "frames_failed": 37,
  "first_frame_offset_s": 35.2,
  "snr": [{"offset_s": 35.0, "snr_db": 3.1}, {"offset_s": 326.0, "snr_db": 11.4}],
  "noise_floor_dbfs": -52.3
}
```

Only `format` and `decoder` are required. Offsets are seconds into the recording. Leave out anything the decoder did not measure: zero is a measurement.

The reader is strict. A report is refused, and the pass is `aborted`, if it:
- has an unknown key;
- gives a boolean or negative number as a count;
- has a number that is not finite;
- has an offset outside the recording;
- lists SNR points out of time order;
- gives a first-frame offset without at least one decoded frame.

The decoder's stderr log says why.

### What each pass is reported as

The first matching row wins (D-122):

| What happened | Reported as |
|---|---|
| The pass never started: no decoder, not enough disk, the receiver refused, or the window closed before capture | `not_attempted`, with the reason |
| The decoder failed, timed out, or wrote a report that was refused | `aborted`, with the reason |
| Capture was interrupted, or covered less than 80% of the window | `aborted`, with whatever evidence there is |
| Frames were decoded, with a detection time | `decoded` |
| Frames were decoded, with no detection time | `aborted` — no time is ever guessed |
| No frames, but SNR reached the threshold (3 dB) | `signal_no_decode` |
| Zero frames counted and nothing reached the threshold | `no_signal` |
| Anything else | `aborted` |

**The detection time** is the first decoded frame or the first SNR sample at or above the threshold, whichever came first. It is counted from the recording's first sample, and `client_notes` says which method found it. A noise floor is sent only with the receiver gain it was measured at.

### Before each capture

- **A disk check:** the estimated recording times 1.25, plus a reserve of 1 GiB, must be free, or the pass is `not_attempted`.
- **An honesty check:** the simulated and file-replay receivers do not hear the sky, and the client refuses to start with one for a station that did not register as simulated (D-125). A replay names the file it replayed in `client_notes`.

While a pass is open, the heartbeat says `listening` only while the receiver is alive. It says `degraded` if the receiver died or the pass could not be captured, and `processing` while a decode waits or runs (D-121).

---

## External archive ingest

Somebody else's observation archive, retrieved once and then read locally for good. **Nothing in the deployment depends on it.** The platform schedules, receives, decodes, monitors and reports with this subsystem uninstalled and every archive unreachable; what it produces is training input for Stage 15's snapshots and Stage 16's completeness figures, and nothing at runtime reads it (D-138).

Decisions this section puts into practice: D-133, D-134, and D-138 to D-142.

### It is not in the deployment image, deliberately

`deploy/Dockerfile` excludes `meridian-ingest` by name. Its metadata is copied in, because uv reads every workspace member to resolve the lockfile, but the package itself is never installed — so the machine that has to keep receiving when every archive is unreachable does not carry the code that talks to one (D-138). `tests/unit/test_layout.py` checks that absence, which makes putting it in the image a decision rather than a default. Run it from a checkout instead:

```bash
uv sync
uv run meridian-ingest sources
```

**There is no `meridian ingest` subcommand.** `meridian/cli.py` imports every `cli_*` module at start-up, so a subcommand would put the archive layer one import away from the scheduling path. A separate binary also means an operator who never installs this still has a complete Meridian, which is the independence test at a shell prompt.

### Settings

```bash
cp deploy/ingest.toml.example ingest.toml
```

With no settings file at all, the defaults fetch the reference archive into `data/ingest/raw` and the gate below runs. The file is looked for at `$MERIDIAN_INGEST_CONFIG`, then `./ingest.toml`, then nowhere — and a path in that variable which does not exist is an error rather than a fall-back, because running on defaults an operator believes they replaced is the failure worth avoiding.

- **`raw_root` is relative to the settings file**, not to the working directory. The example's value assumes the file stays in `deploy/`; copied to the repository root and left alone, it puts the tree *beside* the repository instead of inside it, so change it to `data/ingest/raw` there.
- **Unknown keys are refused**, so a typo is a message rather than a setting that quietly did nothing.
- **No credential belongs in the file.** A source needing a key names the environment variable that holds one (`api_key_env`), and `<NAME>_FILE` takes precedence for a secret mounted as a file. A key pasted in as a value is refused by name.

### The commands

| Task | Command |
|---|---|
| What may be fetched, and under what terms | `uv run meridian-ingest sources` |
| Retrieve artefacts | `uv run meridian-ingest fetch [--since <ISO-8601 Z>] [--until <ISO-8601 Z>] [--limit N]` |
| Normalise, writing nothing | `uv run meridian-ingest normalise` |
| Re-hash the raw store | `uv run meridian-ingest verify` |
| Load into the archive tables | `uv run meridian-ingest load` — reads `DATABASE_URL` |

Every verb takes `--source <id>`; without it, each acts on every enabled source. A named source is used whether or not the settings file disabled it, because naming it is an operator overriding their own default.

**`fetch` is the only command that opens a socket.** The other four read the raw store and have no way to reach an archive — normalisation is typed to take bytes and a manifest, with no client, no URL and no clock anywhere in its signature (D-142).

**A timestamp must carry its offset.** `--since 2026-08-01T00:00:00` is refused; write `2026-08-01T00:00:00Z`. An operator outside UTC would otherwise fetch a different month, quietly, with every retrieved file looking exactly as legitimate as the right one. Bounds are half-open, `[since, until)`.

**`fetch` checks `ATTRIBUTION.md` before opening a socket** (D-134). It refuses when that file is found and the source's attribution entry is missing from it. When no such file is found above the working directory — an installation outside a checkout — it says so and continues: the obligation is enforced by a test over every registered source, and a runtime check that silently passed would be worse than one which admits it could not run.

### Exit codes

| | Means |
|---|---|
| 0 | It ran and succeeded |
| 1 | It ran and failed |
| 2 | The command line was wrong |
| **3** | **`verify` found a stored artefact that no longer matches its manifest** |

Three is its own code so that a monitoring script can tell *"verify could not run"* from *"the raw store is damaged"*. Those call for different people.

### The completion gate, at a prompt

Stage 14's gate is that **an archive snapshot can be downloaded once, then repeatedly normalised and evaluated without network access.** Demonstrate it:

```bash
uv run meridian-ingest fetch
uv run meridian-ingest normalise > first.txt
uv run meridian-ingest normalise > second.txt
diff first.txt second.txt          # empty
```

`normalise` prints a digest per reception, so the comparison is over what would be *stored* rather than over a count that two different transformations could share. To take the network away rather than trust that it went unused:

```bash
unshare -rn uv run meridian-ingest normalise
```

That runs in a network namespace with no interfaces at all, and prints the same thing.

> The reference archive's artefacts ship inside the distribution, so its `fetch` needs no network either. A real source's would — which is exactly why the gate is about every command *after* the fetch.

The same gate is asserted in `tests/unit/test_ingest_gate.py`, which publishes a snapshot, **deletes the fixtures it came from**, and then normalises three times under a guard that fails the test if anything in Python opens a connection. Both the guard and the deletion have positive controls, because a gate passing with an inert guard is the one failure that looks done.

### When `verify` exits 3

```text
meridian-ingest verify: reference_archive/20260921T041950Z-e9b998767990 is 1555 bytes hashing to 0471a8620429, but its manifest records 1554 bytes hashing to e9b998767990
1 of 3 artefacts do not match their manifests. The raw store is not in the database backup — restore it from your own copy (docs/OPERATIONS.md).
```

The bytes on disk are no longer the bytes that arrived, so anything derived from them from now on would be derived from something nobody retrieved.

1. **Restore the raw store** from your own copy — see below.
2. **If you have none, re-fetch that source.** The digest of what arrived is in `ingest_records.sha256`, so a re-fetch returning the same bytes is recognised as the same record and writes nothing new; one returning different bytes becomes a new record and supersedes the old, in a single transaction.
3. **Rows already loaded from that artefact are not wrong.** They were derived before the damage. `archive_observations.content_sha256` is what says whether a re-normalisation agrees with them.

### The raw store is not in the database backup

`deploy/tools/backup.py` dumps Postgres and takes none of `raw_root`. It prints the path it did not take on every run, so the gap is read at backup time rather than discovered at restore time.

**That tree is the one thing here which cannot be recreated without going back to the source** — and a source may have withdrawn the artefact, changed its terms, or stopped existing. Copy it yourself, on the same schedule as the dump:

```bash
tar -C data/ingest -czf backups/raw-$(date -u +%F).tar.gz raw
```

The tree is read-only by construction: a record's directory is sealed after publication, so `rm -rf` on it fails until you `chmod -R u+w` first. That is immutability working, not a permissions fault.

---

### Public environmental and space-weather sources

Stage 31's nine sources — one per class, listed with their terms by `meridian-ingest sources` and in `ATTRIBUTION.md` — arrive through the same four verbs, into `environment_samples` instead of the archive tables (D-220, D-221). **Every one is off until you enable or name it**, so a fresh install still fetches only the reference archive. Re-read a source's terms page, named in `ATTRIBUTION.md`, before its first live fetch.

A source asked about places reads them from its table in `ingest.toml`:

```toml
[sources.open_meteo_cloud]
enabled = true
points = [[12.97, 77.59]]            # [latitude, longitude]; sent rounded to 0.01°

[sources.nasa_firms]
enabled = true
bbox = [74.0, 11.5, 78.6, 18.5]      # west, south, east, north
# key from $FIRMS_MAP_KEY (or $FIRMS_MAP_KEY_FILE)

[sources.isro_bhuvan]
bbox = [74.0, 11.5, 78.6, 18.5]
layers = ["<a Bhuvan layer name>"]   # display only; no default
```

| Source | Needs | Key variable |
|---|---|---|
| `noaa_swpc_kp` | nothing | — |
| `open_meteo_cloud`, `open_meteo_aerosol` | `points` | — |
| `nasa_gibs` | `bbox`, optionally `layers` | — |
| `nasa_firms` | `bbox` | `FIRMS_MAP_KEY` |
| `ornl_modis_ndvi`, `nasa_power_precipitation` | `points`, and `--since`/`--until` | — |
| `nasa_black_marble` | `bbox`, `--since`/`--until`, the `hdf5` extra | `EARTHDATA_TOKEN` |
| `isro_bhuvan` | `bbox`, `layers` | — |

- **Keys never appear in anything printed.** A source that takes its key in the URL is planned with a placeholder, substituted at the request, and redacted from every error (D-223).
- **Published limits are honoured before they are reached.** Each source's own limits are counted in `<raw_root>/.ledger/`, which survives between runs; a fetch waits for a slot that reopens soon and otherwise stops and says when to come back. `sources` prints what is left of each window.
- **Tiles are recorded and never read for a number** — `load` reports them as skipped (D-133). Bhuvan's map images are display only because its terms say so (D-220).
- **Night-time lights need `uv sync --extra hdf5`** (or `pip install 'meridian-ingest[hdf5]'`); without it `normalise` refuses that source by name (D-226).

**Near real time is `follow`, run where `meridian-ingest` is installed, never in the platform image or the jobs service** (D-225). On a deployment host, that is the `ingest` container (§ Ingest as a container); from a checkout, it is:

```bash
uv run meridian-ingest follow --once        # one round: each due source fetched, then loaded
uv run meridian-ingest follow --interval 300 # rounds until interrupted
```

A source is due when its newest retrieval is older than its cadence (Kp and cloud hourly, fires three-hourly, the rest daily or slower). A round loads only artefacts not yet recorded, so its cost is what arrived, not everything ever held; after a normaliser changes, run `meridian-ingest load` once to re-apply it to what is held. `--no-load` fetches only. A cron line for the machine holding the raw store:

```cron
*/15 * * * *  cd /srv/meridian && DATABASE_URL=... uv run meridian-ingest follow --once >> /var/log/meridian-ingest.log 2>&1
```

**A value is a feature only for passes after it was published**, and "published" is our own fetch unless the artefact states an earlier production time (D-222). So a backfill never supplies features for passes already flown: the conditions group fills in from when `follow` starts running. Features are read from a snapshot's `environment_samples.jsonl`, never from the table while scheduling (D-224).

### Ingest as a container

`deploy/docker-compose.ingest.yml` adds one service, `ingest`, which runs `meridian-ingest follow --interval 300` in an image of its own (D-352). The main compose file knows nothing of it. Add the file to every command on the host that runs ingest:

```bash
cp deploy/ingest.live.toml.example deploy/ingest.toml   # then: raw_root = "/var/lib/meridian-ingest/raw"
install -d -m 700 deploy/secrets/ingest                 # keys go here, one file each
compose -f deploy/docker-compose.ingest.yml build ingest
compose -f deploy/docker-compose.ingest.yml up -d ingest
compose -f deploy/docker-compose.ingest.yml logs -f ingest
```

- **`deploy/ingest.toml` is the deployment's own** and is not tracked: it names the places sources are asked about.
- **Keys** are `deploy/secrets/ingest/firms_map_key` and `deploy/secrets/ingest/earthdata_token`, read only by the source that needs one. Leave a source commented out in the settings until its key file exists.
- **The raw store is the `ingest-raw` volume.** It is not in the database dump, so copy it on the dump's schedule (§ The raw store is not in the database backup):
  ```bash
  sudo tar -C "$(docker volume inspect -f '{{.Mountpoint}}' meridian_ingest-raw)" -czf backups/raw-$(date -u +%F).tar.gz .
  ```
- **One-off commands** run in the same image: `compose -f deploy/docker-compose.ingest.yml run --rm ingest meridian-ingest fetch --source celestrak_gp`.

### Element sets and the archive, and every source live

Stage 34 adds two sources to the nine above (D-320 to D-324): `celestrak_gp`, current element sets for the satellites the catalogue holds, and `satnogs_network`, another network's receptions for training and evaluation only (D-322). `deploy/ingest.live.toml.example` enables every source that needs no key. Bringing a deployment onto live data, in order:

1. **On the platform**, load the live catalogue, which names the satellites and leaves their element sets to ingest:
   ```bash
   docker compose exec api meridian catalogue load --file deploy/catalogue/meteor.json
   ```
   Load it into a database that does not already hold `development.json`; the two disagree about Meteor-M2-3's downlink.
2. **On the ingest machine**, copy the settings and re-read each source's terms page in `ATTRIBUTION.md` (D-220):
   ```bash
   cp deploy/ingest.live.toml.example ingest.toml     # then set raw_root to data/ingest/raw
   export DATABASE_URL=postgresql://...               # the platform's database
   ```
3. **Element sets first**, and check them:
   ```bash
   uv run meridian-ingest fetch --source celestrak_gp
   uv run meridian-ingest load --source celestrak_gp  # "2 element sets written, …, N for satellites the catalogue does not track"
   ```
   The next round of `jobs` generates passes from them. Compare the dashboard's next Meteor pass over station 001 with an independent tracker (Heavens-Above or N2YO, from the same position): acquisition within a minute, peak elevation within a degree. A larger difference is a wrong set or a wrong place, not rounding.
4. **The archive, backfilled once by hand** (224 requests for four weeks of both Meteors):
   ```bash
   uv run meridian-ingest fetch --source satnogs_network --since 2026-10-05T00:00:00Z --until 2026-11-02T00:00:00Z
   uv run meridian-ingest load --source satnogs_network
   ```
   A window refused as a *full page* may have been cut short; it is left out rather than stored as complete (D-323). Nothing at runtime reads these rows.
5. **The other sources, once each**, then `load`: `noaa_swpc_kp`, `open_meteo_cloud`, `open_meteo_aerosol`, and `nasa_power_precipitation` and `ornl_modis_ndvi` with `--since`/`--until`. A value outside what its quantity can be — a Kp of 12, cloud cover of 140 % — loads as a gap whose reason names it (D-324).
6. **Then `follow`**, by the cron line above. `ElementSetsStale` is the alert that says it stopped.
7. **Before going offline** — a demonstration, a field site — export the catalogue the platform now holds, on a connected machine, and load that file on the offline one (D-321):
   ```bash
   docker compose exec -T api sh -c 'meridian catalogue export --output /tmp/live.json >&2 && cat /tmp/live.json' > data/catalogue/live.json
   ```

**Record each first live fetch** in the table below: the date, what came back and anything refused. Until a row is filled, that source has only ever been run against fixtures.

| Source | First live fetch | Result |
|---|---|---|
| `celestrak_gp` | 2026-11-07, cloud host | 73 sets in the `weather` group; 2 loaded, 0.4 days old; the rest kept in the raw store. The first attempts were refused until the retriever held a gzip body to the bytes on the wire. |
| `satnogs_network` | — | — off on the cloud host until the team accepts D-322 |
| `noaa_swpc_kp` | 2026-11-07, cloud host, by `follow` | 57 values; the latest Kp 3.0 |
| `open_meteo_cloud` | 2026-11-07, cloud host, by `follow` | 96 hourly values at one point |
| `open_meteo_aerosol` | 2026-11-07, cloud host, by `follow` | 96 hourly values at one point |
| `nasa_power_precipitation` | 2026-11-07, cloud host, by `follow` | 15 daily values at one point |
| `ornl_modis_ndvi` | 2026-11-07, cloud host, by `follow` | 162 values around one point |
| `nasa_gibs` | 2026-11-07, cloud host, by `follow` | 2 tiles over the configured box, recorded and never read for a value |
| `nasa_firms` | — | — needs `FIRMS_MAP_KEY` |
| `nasa_black_marble` | — | — needs `EARTHDATA_TOKEN` |

## Dataset snapshots

Prediction and evaluation never read the live tables. They read an **immutable snapshot**, so every number in a report can be regenerated from a snapshot, a configuration and a seed (rule 8). There are two steps, and only the first one needs the database (D-143):

1. **`export`** freezes the database into a **raw snapshot**: every table the labels need, read at a single instant, plus the registry's answer to "was this station listening", stored next to each closed assignment.
2. **`label`** turns a raw snapshot and a labelling configuration into an **evaluation dataset**: one label per physical pass (D-146 to D-148), the archive's receptions in the archive's own vocabulary, and how both populations were selected — completeness per station-day and a propensity per eligible pass (D-149 to D-153). It opens files and nothing else.

Decisions this section puts into practice: D-143 to D-154.

### Where they go

Everything goes under one **datasets root**: `--root`, else `$MERIDIAN_DATASETS_ROOT`, else `data/datasets`. The `data/` directory is gitignored.

```text
data/datasets/
├── snapshots/<as_of>-<hash12>/    raw snapshots: one .jsonl per table, listening.jsonl, manifest.json
└── evaluation/<hash12>/           evaluation datasets: labels.jsonl, archive_receptions.jsonl,
                                   station_days.jsonl, propensities.jsonl, manifest.json
```

- **Names come from content.** A directory is named after the sha256 of its manifest. That manifest lists every file's digest and row count, and the hash leaves out only `created_at`. So the name *is* the check, and two runs that produce the same content land in the same directory. The second run writes nothing and says `already held, identically`.
- **Directories are read-only.** Each directory is sealed when it is published, so `rm -rf` fails until you `chmod -R u+w`. As with the raw store, that is immutability working, not a permissions fault.

### The commands

| Task | Command |
|---|---|
| Freeze the database from a start time to now | `meridian snapshot export --since <ISO-8601 Z>` — reads `DATABASE_URL` |
| Label a raw snapshot | `meridian snapshot label <raw snapshot dir> [--config snapshot.toml]` |
| Print a dataset's completeness and weights | `meridian snapshot completeness <dataset dir> [--threshold 0.7]` |
| Check a snapshot or dataset against its manifest | `meridian snapshot verify <dir>` |

- **There is no `--until`.** A raw snapshot ends at its export transaction's own `now()`. Several tables hold current state rather than history, so a snapshot can only describe *now*.
- **`--since` must carry its offset**, for the same reason as in `meridian-ingest`.
- **Labelling settings:** copy `deploy/snapshot.toml.example`. Its values are the defaults, and unknown keys are refused. The settings are hashed by value into the dataset's manifest, so a changed setting gives a different dataset rather than an overwritten one.
- **What `label` prints:**
  - every non-zero count by name, with measured and simulated always kept apart;
  - how many confirmed-listening silences it could not judge (`satellite_state_indeterminate`). EVALUATION.md §5 asks for that share to be stated beside any figure that depends on it.
- **`export` also computes the archive's denominator** (D-150): for each located archive station, the passes of every satellite it was seen receiving, propagated with our element sets. What it could not compute — a station with no location, a satellite not in our catalogue or with no element set — is counted in the manifest under `archive_denominator.*`, never dropped.

### Completeness and weights

Every evaluation dataset says how its passes were selected (D-154), and `completeness` prints it for both populations — our stations and the archive's, never summed:

```bash
uv run meridian snapshot completeness data/datasets/evaluation/<hash12>
uv run meridian snapshot completeness data/datasets/evaluation/<hash12> --threshold 0.7
```

- **Station-days** by status. `retained` and `below_threshold` are judged against the threshold; `empty` had nothing eligible; `inactive` is an archive station's day, inside its span of receptions, on which it received nothing — not scored 0, because with no heartbeat an off station and an idle one look the same (D-150).
- **Eligible, attempted, usable.** Attempted is the policy's choice; usable is whether the outcome can be scored. They are never folded together (D-149).
- **The distribution and the sensitivity table**: deciles, a histogram in tenths, and retained and excluded days at each of `[completeness] sensitivity` (D-151).
- **The weights** (D-153): unweighted and weighted success rates with Wilson intervals, the effective sample size, and how many passes were `unsupported` (propensity 0), `certain` (propensity 1) and `floored`. A weighted rate whose effective sample size is below max(30, 0.1 n) ends in **`UNRELIABLE`**: `EVALUATION.md` §4.2 says to label it, not quote it.

**`--threshold` re-judges the station-days without labelling again.** The station-days are in the dataset, so any threshold can be read off them; the weights cover every eligible pass whatever the threshold, so they do not change. To make another threshold *the* dataset's, set `[completeness] threshold` and label again — it is hashed, so that is a new dataset.

**Expect our own station's weights to be `UNRELIABLE`, and most passes `certain` or `unsupported`.** The baseline scheduler is deterministic: within a cell of similar passes it takes all or none, so there is no counterfactual to weight toward. That is a positivity finding to report, not a fault (D-152); prospective randomisation (`EVALUATION.md` §4.3) is its remedy.

The settings are `[completeness]` and `[propensity]` in `deploy/snapshot.toml.example`.

### Exporting from the deployment

The deployment does not publish the database port, so `export` runs inside the compose network. Mount a host directory as the datasets root so the snapshot outlives the container:

```bash
mkdir -p data/datasets
compose run --rm --no-deps --user "$(id -u):$(id -g)" \
  -v "$PWD/data/datasets:/datasets" -e MERIDIAN_DATASETS_ROOT=/datasets \
  api meridian snapshot export --since 2026-08-01T00:00:00Z
```

**`export` only reads.** Its transaction is `REPEATABLE READ, READ ONLY`, so the scheduler and the API carry on while it runs, and every table is read at the same instant.

**Labelling needs no deployment at all.** Run it from a checkout, on any machine that holds the raw snapshot:

```bash
uv run meridian snapshot label data/datasets/snapshots/<as_of>-<hash12>
```

### Exit codes

| | Means |
|---|---|
| 0 | It ran and succeeded |
| 1 | It ran and failed: the database was unreachable, `--since` was unreadable, the settings or `--threshold` were refused, or it was pointed at the wrong kind of directory — `label` at a dataset, `completeness` at a raw snapshot or a dataset labelled before Stage 16 |
| 2 | The command line was wrong |
| **3** | **The snapshot or dataset no longer matches its manifest** |

Code 3 means the same here as it does in `meridian-ingest verify`. `label` and `completeness` return it too: a directory that fails its own check is refused, not read.

### The completion gate, at a prompt

Stage 15's gate is that **the same raw snapshot and the same configuration always produce the same evaluation dataset hash.** To demonstrate it:

```bash
uv run meridian snapshot label data/datasets/snapshots/<dir>      # (written)
uv run meridian snapshot label data/datasets/snapshots/<dir>      # already held, identically
unshare -rn uv run meridian snapshot --root /tmp/elsewhere label data/datasets/snapshots/<dir>
```

All three print the same hash. The last one runs with no network interfaces at all, into a root that has never seen the dataset.

Stage 16's gate is that **every archive-derived result carries its completeness automatically**. To see it, label any raw snapshot — even one with no archive rows — and run `completeness` on the result: both populations print, and a population with nothing to weight says why rather than printing nothing.

Test files assert both:
- `tests/unit/test_completeness_gate.py` labels an empty snapshot, one of our stations only and one with an archive station, and finds the selection in each. It checks that one archive reception fewer lowers completeness, that a deterministic policy is reported as certain and unsupported, and that changing every outcome leaves `propensities.jsonl` byte-identical.
- `tests/unit/test_snapshot_gate.py` labels one snapshot three ways, under a guard that refuses `psycopg.connect` and every Python socket. A positive control shows the guard firing. It also labels in two processes with different hash seeds.
- `tests/integration/test_snapshot_gate.py` exports from a database, **deletes every source row**, and labels again.

### When `verify` exits 3

The directory's bytes are no longer the bytes that were written. Anything computed from them now would be computed from something no export produced.

- **A raw snapshot:** restore it from your copy, then run `verify` again. With no copy, a new `export` gives a *new* snapshot with a new name. That is not a repair: the rows may have changed since.
- **An evaluation dataset:** delete it (`chmod -R u+w` first) and run `label` again from its raw snapshot. Its manifest's `derived_from` names which raw snapshot that is.

### Snapshots are not in the database backup

`deploy/tools/backup.py` names the datasets root it did not take on every run (D-144). **A raw snapshot cannot be recreated.** It is the database as it stood at one instant, and a later export describes a later instant. Any figure computed from a snapshot needs that snapshot kept, so copy the snapshots yourself:

```bash
tar -C data -czf backups/datasets-$(date -u +%F).tar.gz datasets
```

Evaluation datasets can always be regenerated from their raw snapshot and settings, so the raw snapshots are the part that matters.

---

## Models

A model gives each candidate pass `P(decode | station, pass)`, the number the scheduler of Stage 18 will multiply by a pass's value. It is **fitted from an evaluation dataset**, never from the live tables, so it can be regenerated from a snapshot, a configuration file and a seed (rule 8). It is **scored from a file**, with plain Python and no numerical libraries, so the machine that schedules never needs them (D-155).

Decisions this section puts into practice: D-155 to D-164.

**Expect `fit` to refuse today.** A fit needs at least 20 training and 10 validation examples with both outcomes, and every usable example is a measured pass of one of our stations: simulated ones are never fitted on (D-078). Until a station has reported for a few weeks, `fit` says how many it found and exits 1. That refusal is the designed behaviour, not a fault.

### It needs the `fit` extra, which the image does not have

scikit-learn is the platform's `fit` extra, installed for fitting on a workstation and deliberately left out of the deployment image (D-155):

```bash
uv sync --extra fit
```

Without it, `meridian model fit` and `evaluate` say what to install and exit 1. `meridian model show`, and every other command, works without it. CI loads `meridian model` in the built image, and checks that `fit` there asks for the extra.

### Where they go

Models sit under the same datasets root as snapshots, named from their content in the same way:

```text
data/datasets/
├── snapshots/<as_of>-<hash12>/    raw snapshots
├── evaluation/<hash12>/           evaluation datasets
└── models/<hash12>/               models: model.json, manifest.json
```

A model's manifest names the dataset it was fitted on, and that dataset's manifest names its raw snapshot. `fit` and `evaluate` follow those names under the root, check each hash, and refuse a directory that is not the one named. If you moved one, name it with `--dataset` or `--snapshot`.

### Settings

Copy `deploy/model.toml.example`. Its values are the defaults, and unknown keys are refused.

- `configuration` — `A`, `B`, `C` or `D` (D-160). B's model is A's: priority weights the objective, not the model. D's objective is weighted by priority too (D-168).
- `population` — `own`, or `archive` under A only. The two are never pooled (D-156).
- `train_until` and `validate_until` — **there are no defaults, and a fit without them is refused.** A pass rising before `train_until` trains the model, one before `validate_until` calibrates it, and the rest, up to the dataset's `as_of`, is the test span (D-162).
- `min_station_history` — below this many settled outcomes, a station is scored by the geometry-only model (D-161).
- `inverse_regularisation`, `weighting` (`none` or `ipw`), `seed` and `folds` — see the file.

**Choose the dates before you look at any result, and do not move them to improve one.** Look at the dataset's span (`since … as_of`, which `label` prints). Leave the test span long enough to judge on, and keep training and validation in time order, as the scheduler will meet them. The settings are hashed into the model, so changed dates give a new model rather than an overwritten one, and the report prints the dates beside every figure.

### The commands

| Task | Command |
|---|---|
| Fit and publish a model | `uv run meridian model fit <dataset dir> --config model.toml` |
| Print its calibration report | `uv run meridian model evaluate <model dir>` |
| Print what it is | `uv run meridian model show <model dir>` |
| Check a model against its manifest | `uv run meridian snapshot verify <model dir>` |

- **`fit` prints** where the model landed, marked `(written)` or `already held, identically`. It also prints the model's hash, and the size and decodes of each span.
- **`evaluate` takes no `--config`.** It reads the configuration the model was fitted under from the model's manifest, checks its hash, and rebuilds the examples from the dataset.
- **`show` reads the file alone.** It prints the features, the standardisation, the coefficients and the calibration map of both models, and the library versions that fitted them.

### Reading the report

`meridian model evaluate` prints, top to bottom (D-164):

- **Provenance:** the model's, dataset's and configuration's hashes, the three dates, the seed and the regularisation.
- **The examples:** how many trained, calibrated and were judged, and how many simulated passes were left out.
- **The Brier score against a base rate.** The base rate is the training span's decode rate, given to every test pass. The skill is 1 − Brier ÷ base-rate Brier: above 0 the model beats knowing only how often passes decode; at or below 0 it does not, and that is the finding to report.
- **The routes.** How many test passes each model scored, `configured` or `geometry_fallback`, and how well.
- **The reliability diagram.** Ten bins of predicted probability. Each shows its count, its mean prediction and the observed decode frequency with a Wilson 95% interval. Empty bins are printed as dashes, not left out.
- **Calibration by segment.** By station, band and element-set age, each with n and an interval. With a handful of passes in a segment, the interval says more than the point.
- **Rolling-origin folds.** Each is refitted inside the span before the test span, with its Brier score. Then comes the spread across folds, which is the variance of the figures above. A fold with too little data says why.
- **The dataset's completeness**, as `meridian snapshot completeness` prints it (D-154).

The figures are unweighted even after an `ipw` fit, and the report says so: weighting changes what the model learned, not what happened.

### Exit codes

| | Means |
|---|---|
| 0 | It ran and succeeded |
| 1 | It ran and refused. Possible reasons:<br>• too few examples, or one outcome only;<br>• no split dates;<br>• a setting refused;<br>• the `fit` extra missing;<br>• a dataset, snapshot or model that is not the one named;<br>• a model fitted on another version of the feature code: fit it again (D-255);<br>• an empty test span |
| 2 | The command line was wrong |
| **3** | **A dataset, snapshot or model no longer matches its manifest** |

### The completion gate, at a prompt

Stage 17's gate is that **configurations A–D run from one config interface, use temporal splits, handle cold start, and produce reproducible calibrated probabilities.** On a dataset with enough measured passes:

```bash
uv run meridian model fit <dataset> --config model.toml     # (written)
uv run meridian model fit <dataset> --config model.toml     # already held, identically
sed -i 's/^configuration = .*/configuration = "A"/' model.toml
uv run meridian model fit <dataset> --config model.toml     # another model, one line changed
uv run meridian model evaluate <model>                      # dates, Brier, bins, segments, routes
```

`tests/unit/test_prediction_gate.py` asserts each clause through these commands. It builds a 21-day snapshot in which a third station joins inside the test span, and gives every claim a positive control that must fail:
- A to D are fitted from four files that differ in one line.
- Every outcome after `train_until` is reversed in the raw snapshot, and the scaler and coefficients are unmoved.
- No prediction module can shuffle.
- The late station is scored by the geometry-only model until it has history, and says why.
- Two fits under the network guard, and two in separate processes with different hash seeds, name one model.
- Every probability is in [0, 1].

### When `verify` exits 3

The model's bytes are no longer the bytes that were fitted. Delete it (`chmod -R u+w` first) and fit again from its dataset and configuration. The manifest's `derived_from` and `parameters` say which. In one environment the refit names the same directory. With other numpy or scikit-learn versions the name may differ, though its predictions agree within 1e-9 (D-163).

### Models are not in the database backup

Models, like datasets, are regenerable from what they were made from, so the raw snapshots are what needs keeping (§ Snapshots are not in the database backup). To reproduce a model's exact bytes, also keep the library versions `show` prints.

---

## Reception verdicts

The reception verdict is a calibrated probability that a reception is usable (Stage 26). The label it learns is a person's rating of the decoded product, made without seeing the verdict or anything it reads (D-260). Rating is the only part of the verdict that needs a person, and the verdict cannot be fitted without it.

### Rating receptions

```sh
meridian verdict queue
meridian verdict rate as_8f2c41d07e 1 --usable --rater hr
meridian verdict rate as_8f2c41d07e 1 --unusable --rater hr
```

`queue` lists measured receptions that declared a product and have no rating yet, oldest first. For each reception it shows the assignment, revision, station, satellite and time, and under it each product's kind, sha256 and place on the station. It shows nothing else, on purpose: do not look the reception up on the dashboard or in the logs before rating it. A rating made with the outcome, the SNR or a verdict in view is not blind, and it would teach the verdict to agree with itself.

Open each product where the station keeps it, judge it by the rubric below, and record one answer. A second rating of the same reception is kept beside the first, and the latest is the label. `--rater` is a short tag that tells raters apart, such as initials. It is not a name, and the database refuses spaces and capitals. A simulated reception, or one that declared no product, is refused: the first is never training input (D-078), and the second is unusable without being rated.

### Rubric `usable-1`

A reception is **usable** if someone who wanted this satellite's data from this pass would keep the product and use it:
- **an image** (Meteor LRPT): at least one channel shows recognisable ground, cloud or coastline over a continuous stretch of the pass. Short dropouts, a noisy edge and a missing channel do not make it unusable;
- **telemetry**: at least one frame decodes to plausible values.

It is **unusable** if it is mostly noise, mostly missing, or decoded but shows nothing, such as a black or uniform image or a corrupt file.

Rate what the product shows, not what you expected from the pass. A good image from a low pass is usable, and a broken one from a high pass is not. If a reception is genuinely ambiguous, rate it unusable and move on: a rubric that needs a judgement call on every product is a different rubric, and a change of rubric is a new name such as `usable-2`.


### Fitting and judging the verdict

```sh
meridian snapshot export
meridian verdict fit "$MERIDIAN_DATASETS_ROOT"/snapshots/<snapshot> --config verdict.toml
meridian verdict evaluate "$MERIDIAN_DATASETS_ROOT"/verdicts/<model>
```

Copy `deploy/verdict.toml.example`, set `train_until` and `validate_until`, and fit from a raw snapshot exported after the ratings were made. `fit` needs the `fit` extra; `evaluate` does not. The verdict is fitted on measured receptions only, and the fit says how many simulated, unrated and other-rubric receptions it left out.

**"route full: validation holds 6 receptions…"** means too few rated receptions fall in that span for that route's model. Rate more, or move the dates. Never lower the minimums to get a number.

`evaluate` judges the test span twice: every labelled reception, and rated ones only (D-260). SC-7 is the second, skill against the base rate, with its proposed target of +0.40. It also prints how many decoded *validation* receptions fall either side of `partial_below`, and how many of each were usable. Choose the threshold from those lines, write it into the configuration and fit again (D-262). Never choose it from the test span.

### Writing verdicts

```sh
meridian verdict apply --model "$MERIDIAN_DATASETS_ROOT"/verdicts/<model>
```

`apply` writes a verdict for every observation whose assignment window has closed and which has none by this model. That includes simulated ones, labelled so, and ones that received nothing. Run it again and it writes nothing. A refitted model is a new method, so its verdicts sit beside the old ones (D-263).

To have the jobs service do this every round, set `VERDICT_MODEL` in `deploy/.env` to the model's directory as the container sees it, such as `/datasets/verdicts/<model>`, and restart `jobs`. It scores at most 500 receptions a round, oldest first, under the task label `verdicts`. A model that cannot be read stops `jobs` at start with the reason. Unset `VERDICT_MODEL` to stop writing verdicts; the ones written stay.

---

## Loss diagnosis

Why each lost reception was lost: a satellite that was silent, a station that was not listening, an obstruction, interference, or a timing fault — or *undetermined*, which is a correct answer whenever the evidence does not show one (D-273). Every failed reception is diagnosed, and every window a station held with nothing reported. So is every decode the verdict model puts below its partial threshold, when one is deployed. Expired and revoked assignments are not: an expiry is a decline (D-008, D-272).

Decisions this section puts into practice: D-270 to D-277.

### Running it

```sh
compose exec api meridian diagnosis run
compose exec api meridian diagnosis explain <assignment_id>
```

The `jobs` service runs the same diagnosis every round, last, under the task label `diagnosis`, at most 500 losses a round and oldest first. A loss waits until its pass is classified (§ Reliability), because "not listening" is read from that classification and never asked again. So a loss is diagnosed about a day after its window, the classification's settle margin.

`run` names any loss it could not read, with why, under `unreadable`. Such a loss has no row and is tried again next time, and the others are diagnosed regardless.

`explain` prints each diagnosis with **every cause tested**, whether it fired, its support and what its test found. That is where to look before believing a cause, and where an *undetermined* says what was missing.

- **A partial decode needs a verdict model.** `run` reads decodes against `VERDICT_MODEL`'s model, or the one `--verdict-method` names. With neither it says no decode was diagnosed as partial.
- **Thresholds are configuration.** They are the `[diagnosis]` table of the reliability file (`deploy/reliability.toml.example`). Each row records the table's hash, so a changed threshold diagnoses every loss again beside the old rows, and a run under the same thresholds writes nothing.
- **What each cause rests on** is listed in `DATA-MODEL.md` § `loss_diagnoses`. Briefly:
  - an obstruction is read from where the station's own earlier passes lost signal, and from its declared horizon;
  - interference is a floor raised against the station's own at the same gain;
  - a timing fault comes from the station's heartbeats and recording;
  - a silent satellite means other stations listened within 45 minutes and none heard it.

**Only Meridian's own records are read.** No archive, and never the simulator's fault ledger (D-102, D-105). A simulated station's evidence is never read about a measured one.

**The simulated fault effects these rules are scored against have not been independently reviewed** (D-270). Until `docs/SCALE-AND-FAULTS.md` records a reviewer, SC-8 is reported as unreviewed.

### Measuring SC-8

SC-8 is measured on simulated fleets, never on a deployment: the injected cause is the answer key, and it lives only in the simulator's ledger (D-105, D-278).

```sh
uv run python deploy/tools/diagnosis_runs.py \
    --config analysis/configs/diagnosis.toml.example \
    --database-url postgresql://meridian:…@localhost:5432/meridian \
    --root "$MERIDIAN_DATASETS_ROOT"
```

- **It needs the workspace**, `uv sync`, unlike the other tools here. It runs the platform and the simulator in one process.
- **It needs a PostgreSQL server it may create databases on.** Each fleet gets a fresh database, migrated and dropped afterwards, so a run made again from its seed is the same run.
- **Each fleet is sealed** under `diagnoses/` with its ledger, its cases and its diagnoses. `meridian report build --diagnoses <run> …` judges the sealed runs.
- **It is slow by design**, because every heartbeat goes through the real platform. A fleet of 6 stations over 24 h takes from 2 to 30 minutes, depending on how many passes it holds. The configuration's twelve fleets take hours, so run them on a machine that can be left alone.
- **The rarer causes need their own fleets.** In the combined `diagnosis` scenario an obstruction, an interference source or a silence seldom loses a whole pass. A decoded pass stays decoded while one frame survives, and a silence needs another station listening high in the sky within 45 minutes. So each also runs alone. Even then, a few cases a seed is normal, and the report prints how many beside every recall.

The CI gate runs one small fleet of the combined scenario (`tests/integration/test_diagnosis_gate.py`). It shows that every loss is diagnosed, that the causes the fleet lost passes to are named, and that nothing about a fault reaches the platform. It does not measure SC-8.

## The receive-chain watch

Whether a station's receive chain (antenna, cable, LNA) is hearing less than it usually does, before a reception fails. Each chain, a station capability, has a baseline: its own median signal at each 10° of elevation, from its own heard receptions. A warning is raised when its last three receptions are 3 dB short of that across at least two elevations, and cleared when they recover to within 1.5 dB (D-290 to D-295).

Decisions this section puts into practice: D-290 to D-296.

### Running it

```sh
compose exec api meridian watch run
compose exec api meridian watch warnings <station_id>
compose exec api meridian watch baseline --station <station_id>
```

The `jobs` service does the same as `watch run` every round, last, under the task label `watch`: it trains the baselines that are due, then judges every chain.

- **A baseline needs history.** It is trained over the fourteen days up to the start of today, UTC. Each bin needs five receptions, and a baseline needs two bins. A new station is "not watched yet" until then, which `run` prints as `no baseline yet` and the dashboard says in words.
- **It is not retrained while a warning is open**, so a fault is never learned as normal. Otherwise it is retrained after thirty days.
- **Losses another cause explains are left out.** A reception Stage 27 diagnosed as an obstruction, interference or a silent satellite is not the chain's.
- **A reception two capabilities could have made belongs to neither.** `baseline` counts these as `left out`. Give two antennas distinct frequency ranges to have both watched.
- **Settings are configuration**, the `[baseline]` and `[watch]` tables of the reliability file (`deploy/reliability.toml.example`). Each row records their hash. Changing one trains and judges every chain afresh beside the old rows; nothing is deleted.

**Where a warning shows.** Four places:
- `meridian watch warnings`;
- the station's page on the dashboard;
- `/api/v1/stations/{id}/receive-chain`;
- Prometheus's `meridian_receive_chain_warnings_open`, which fires `ReceiveChainDegrading` (§ Alerts).

**Simulated warnings are the simulator's.** A virtual station never has a real chain, and its warnings are labelled simulated everywhere.

### Measuring SC-9

SC-9 is measured on simulated fleets, never on a deployment: each degradation's onset and rate are the answer key, and live only in the simulator's ledger (D-105, D-296). Each fleet flies clean first, so its chains have baselines, then degrades (or stays clean, for false alarms), and the watch runs every half hour as the jobs service would.

```sh
uv run python deploy/tools/watch_runs.py \
    --config analysis/configs/watch.toml.example \
    --database-url postgresql://meridian:…@localhost:5432/meridian \
    --root "$MERIDIAN_DATASETS_ROOT" [--run watch-degradation-4471 …]
```

- **It takes hours.** Each of the configuration's six fleets takes about two hours, about twelve in all. Run it overnight, or a few fleets a night with `--run`; a fleet already sealed is skipped, so a stopped batch is started again as it was.
- **It needs the workspace and a PostgreSQL server it may create databases on**, as `diagnosis_runs.py` does. Each fleet gets a fresh database, and commits after every watch round.
- **Each fleet is sealed** under `watches/` with its ledger, its passes and its warnings. `meridian report build --watches <run> …` judges them: per degradation the delay, the loss by then and the lead, and false alarms per station per 30 days.
- **A failure is a lost decode**: a pass the clean outcome decodes that did not. A pass that only heard signal and then heard none is not one.

The CI gate flies one station of seed 4472 over two clean days and a day and a half degraded (`tests/integration/test_watch_gate.py`). It shows the warning coming before the first lost decode, reaching the dashboard's read and the scrape's gauge, and nothing about the fault reaching the platform. It does not measure SC-9.
---

## Owner reports

A plain-language message to a station's owner after each pass, and a summary each week, from versioned templates with no language model (D-098). Reports go only to stations the team operates (D-107 option b), and a simulated station's go only to the sink.

Decisions this section puts into practice: D-300 to D-307.

**Two processes.** The `jobs` service's `reports` task queues every report now due, from the database alone. The `notifications` service sends them, and is the only process that holds an address, the SMTP password or the bot token (D-304). A delivery that fails changes nothing else: scheduling, reception and every stored result go on without it.

### Setting it up

1. **Say which stations get reports.** Copy `deploy/notifications.toml.example` to the datasets directory, as `notifications.toml`, and set `NOTIFICATIONS_CONFIG=/datasets/notifications.toml` in `deploy/.env`. List each team-operated station with its channel (`email`, `telegram` or `sink`) and whether it gets the weekly summary. For email, fill in `[email]`: the SMTP host, port, account name and From address. **This file holds no address and nothing secret.** A simulated station on any channel but `sink` stops the `reports` task with the reason, and so does a station that is not registered.
2. **Give the sender its secrets**, in `deploy/secrets/`, which is gitignored. Make all three files, leaving a channel's empty to turn it off. Write them in your own terminal, never pasted into a chat or a ticket:
   ```sh
   mkdir -p -m 700 deploy/secrets && cd deploy/secrets
   printf '%s' '<SMTP password or key>' > smtp_password      # or:  : > smtp_password
   printf '%s' '<bot token>' > telegram_bot_token             # or:  : > telegram_bot_token
   printf '[recipients]\n<station_id> = "<address or chat id>"\nteam = "<address or chat id>"\n' > recipients.toml
   chmod 444 smtp_password telegram_bot_token recipients.toml
   ```
3. **Start it with its secrets:**
   ```sh
   docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.secrets.yml \
     -f deploy/docker-compose.notifications.yml up -d
   ```
4. **Check a channel** before any report is due. `test` sends one fixed message, which says it is a test, to a key of the recipients file:
   ```sh
   compose run --rm notifications meridian notify test --channel email --to team
   ```

**An email sender for `hello@meridian.org.in`.** Cloudflare Email Routing only receives. To send, use a free SMTP relay such as Brevo:
- add and authenticate the domain there;
- add the DKIM, DMARC and verification records it gives you in Cloudflare DNS, as DNS only. If it asks for SPF, add its `include:` to the existing SPF record rather than making a second one;
- add `hello@meridian.org.in` as a sender, and generate an SMTP key, which goes in `smtp_password`.

**A Telegram bot** needs no DNS. Make one with @BotFather (`/newbot`), whose token goes in `telegram_bot_token`. Send the bot `/start` from your account. Your chat id is `"chat":{"id":…}` in `https://api.telegram.org/bot<token>/getUpdates`.

### What is sent, and when

- **After a pass**, once its window has closed and it is classified. A decoded pass waits for its verdict, if a verdict model is configured; a lost or partial one for its diagnosis. One that gets neither within `wait_s`, six hours by default, is reported with what there is. An expired or revoked assignment is never reported.
- **Each week**, Monday 00:00 UTC to Monday, six hours after it ends: hours heard, what the week's passes came to, the spread of verdicts, losses by cause, and any receive-chain warning still open. Only the latest week is queued.
- **"Undetermined" is said plainly**, with the causes that were tested. A simulated station's report says so in its subject and first line.

### Watching it

```sh
compose exec api meridian notify list [--station <station_id>]
compose exec api meridian notify regenerate <id> [--print]
compose exec api meridian notify queue
compose run --rm notifications meridian notify send
```

`list` prints each report's state — queued, retrying, sent or abandoned — its attempts and its last error class. `regenerate` reads the rows the report names again, renders it by its own template version, and says whether both its hashes match what was recorded (D-302); it exits non-zero if not. `queue` and `send` do once what the two services do continuously.

- **A failure is retried**, after a minute, then twice as long each time up to six hours, and abandoned after eight attempts. One no retry can help is abandoned at once: a refused address, a chat that blocked the bot, a report that no longer regenerates (D-305).
- **An error is a class**, such as `timeout`, `smtp_auth`, `refused` or `http_403`, never the server's words.
- **Delivery is at least once.** A crash between sending and recording sends the report again on restart, with the same email `Message-ID`.
- **`meridian_report_deliveries`** counts reports by state and population, and `ReportDeliveryFailing` (§ Alerts) fires when they stop going out.

### Rehearsing it

`tests/integration/test_report_gate.py` is the rehearsal, and Stage 29's gate. It flies a faulted simulated fleet, classifies and diagnoses it, sends every report to the sink, and checks that each delivered file hashes to its recorded content hash and that `meridian notify regenerate` says so. To rehearse on a running deployment, list a simulated station for the sink, wait for a pass, and read the sink:

```sh
compose exec notifications ls /var/lib/meridian/report-sink
compose exec notifications cat /var/lib/meridian/report-sink/<id>.txt
compose exec api meridian notify regenerate <id>
```

---

## Station owners

An owner reads their own station in full and declares when it will be away, at `#/owner` on the dashboard. The page shows the position as registered, not rounded, the latest heartbeat, each coming window to the second, and the maintenance windows. Nothing about the owner is held: a key is bound to a station, not to a person, and carries no name, address or note.

Decisions this section puts into practice: D-381 to D-385.

### Giving an owner a key

```sh
compose exec -T api meridian owner-key create --station-id st_… > owner-key.txt
```

The key, beginning `mok_`, is the file's only line. The command prints the key's number to the terminal. Hand the key over the way an invite is handed over, never in a chat, ticket or commit, and delete the file once it has been received. A station may have several keys, one for each person who should see it. Each is revoked on its own.

### When a key leaks, or someone should no longer see the station

```sh
compose exec api meridian owner-key list --station-id st_…
compose exec api meridian owner-key revoke --key-id <n>
```

Revoking ends every session the key opened at once. A maintenance window it declared stays, naming the key. Issue a new key if the owner should keep access.

### What maintenance does

- A pass that touches a standing window is not scheduled. It is left undecided, so withdrawing the window gives it back to the next round (D-384).
- Declaring a window takes back the station's scheduled work in it that has not begun, with reason `maintenance` (D-385). A station that still names such work in its heartbeat does not get it back. `meridian reliability explain <assignment id>` shows the revocation.
- None of it counts against the station. A pass whose work was taken back is `station_unavailable`, never a miss.
- Windows last at most fourteen days and start within ninety. A station leaving for longer is the operator's matter: `meridian station revoke`.

### Signing in

The page asks for the key once and sets a cookie that lasts twelve hours at most. It is readable only by the platform and sent only to this site. Signing out ends the session on the platform as well. If the page answers "Too many requests", wait the minute it names: sign-in allows five tries, then one a minute.

---

## Scheduling

The `jobs` service decides, every `SCHEDULE_INTERVAL_S`, which of the next `SCHEDULE_HORIZON_S` of passes each station receives. It maximises the summed value of what it takes: **yield × frames × priority**, the last under B and D only (D-168). A mixed-integer programme solved by HiGHS finds that maximum, under one set of constraints, and the result is checked against those constraints before anything is written (D-166, D-167). Every run is a row in `schedule_runs`, and every decision carries an explanation (D-170).

Decisions this section puts into practice: D-165 to D-172.

### Settings

`SCHEDULE_CONFIG` in `deploy/.env` names a `schedule.toml` inside the `jobs` container. The datasets directory (`DATASETS_DIR`) is mounted read-only at `/datasets`, so a file kept there is `/datasets/schedule.toml`. Copy `deploy/schedule.toml.example`. Its values are the defaults, and unknown keys are refused.

- `configuration` — `A` to `D`. Unset, the service runs A on the **elevation proxy**: peak elevation over 90°, labelled as such on every decision, and allowed for A and B only.
- `model` — a model directory under the datasets root, as `meridian model fit` printed it. Required for C and D. It must be its configuration's model: A's model for A or B.
- `frames`, `time_limit_s`, `turnaround_s`, `seed` — see the file.

**A configuration the service cannot obey stops it at start, by name.** That covers a learned configuration without a model, another configuration's model, or a model or history that cannot be read. A schedule made some other way than configured must not look like the configured one. After changing the file or its model, run `compose up -d jobs`.

**A model that reads history (C, D) reads the newest labelled dataset under the datasets root.** Every decision states that history's `as_of`, and `meridian_scheduler_history_age_seconds` is its age. Refreshing it means exporting a snapshot and labelling it (§ Dataset snapshots). The service notices the new dataset on its next round, and nothing needs restarting.

### Reading a decision

`GET /api/v1/assignments/{id}`, and a station's page on the dashboard, show each decision's explanation:
- **`terms`** — the value, and the yield, frames and priority it is the product of. The yield's source is `model`, with its route, or `elevation_proxy`.
- **`weighed_against`** — every pass it could not share the antenna with, best first.
- **`rule`** — for a skip, `overlap` or `eligible_cap`.
- **`alternative`** — for a skip, the pass that took its slot; for a selection, the best pass it displaced.
- **`run`** — the solver's status, and the history's `as_of`.

`schedule_runs` holds each run itself: the configuration's hash, the model's hash, the solver's version, status, objective, bound and runtime, and the counts.

- **`optimal`** means proven best.
- **`time_limit`** means the best found when time ran out.
- **`fallback`** means the solver gave no usable answer, and greedy under the same constraints decided instead. `detail` says why.

### Passes behind a declared horizon

A station's capability may declare a horizon mask: a building, a ridge. A pass whose track clears the declared floor nowhere is **not scheduled and not skipped**. It is left undecided, so correcting the mask gives it back on the next round, and the run's report counts it (`below the declared horizon, left undecided`). Only the declared mask does this; the learned horizon informs the yield prediction instead (D-175). A mask is re-sent by registering again, and an entry outside `[0, 360]` for azimuth or `[-90, 90]` for elevation is refused as `malformed`.

### Declined and offline work

A station that stops naming a `held` assignment before its window has declined it. The assignment becomes `revoked` with reason `declined`, and the next round gives its time to another of that station's passes. When a round finds a station `offline`, its work not yet begun becomes `revoked` with reason `offline`. If the station returns still holding such an assignment, it goes back to `held`, because MSP has no message that takes work back. If it returns without it, the pass is decided again (D-171). A revoked assignment is never delivered and never counted as a miss. The public lists show each pass's latest decision.

### Comparing the schedulers

`meridian schedule evaluate` replays a dataset's test span under every scheduler and prints SC-1. It needs no database, and needs the `fit` extra only to have fitted the models:

```bash
uv run meridian model fit <dataset> --config model-a.toml    # and C, and D, with one pair of dates
uv run meridian schedule evaluate <dataset> --config schedule-evaluation.toml
```

Copy `deploy/schedule-evaluation.toml.example`, and name the A, C and D models in it. All three must be fitted on this dataset, with the same split dates, or the command refuses (D-172). It prints, top to bottom:

- **Provenance:** the dataset's, raw snapshot's, models' and configuration's hashes; the objective, the constraints, the solver's version and time limit, and the seed.
- **What was replayed:** the test span's station-days at or above the completeness threshold, the ones left out, the candidates, and how many of them have a known outcome.
- **One row per scheduler:** greedy A and greedy B (existing practice), the optimiser under A to D, and the oracle, which knows every outcome.
  - Each row gives the passes taken, the frames decoded, frames per station-hour, the **unknown share**, the fraction of the oracle's frames, and how each day was solved.
  - The unknown share is the part of the schedule nobody attempted, so it adds no frames. A scheduler that departs from what was actually attempted is judged low by exactly that share.
- **SC-1, D − B**, and **D − greedy B**, each per station-hour and relative, with 95% paired-bootstrap intervals over station-days.

Run it twice and diff: the same dataset, file and seed print the same bytes. `threshold` in the file reads the comparison at another completeness threshold (D-151).

Exit codes are the models' (§ Models): 0 printed, 1 refused, **3 a directory that no longer matches its manifest**.

### Watching it

The dashboard's Scheduling row shows three panels:
- **solver outcomes per hour**, by status: a rising `fallback` line means the solver's answers are missing or being refused;
- **solver time**, against the configured limit;
- **model history age**, absent while no model reads history.

### The completion gate, at a prompt

Stage 18's gate is that **the optimised scheduler always emits a constraint-valid schedule, records its reasoning, and can be compared reproducibly against baselines and an oracle.**

```bash
compose exec jobs meridian schedule --from <ISO-8601 Z> --to <ISO-8601 Z> --config /datasets/schedule.toml
curl -s localhost:8000/api/v1/assignments?limit=5 | python -m json.tool     # each with its explanation
uv run meridian schedule evaluate <dataset> --config schedule-evaluation.toml > one.txt
uv run meridian schedule evaluate <dataset> --config schedule-evaluation.toml > two.txt
diff one.txt two.txt                                                          # nothing
```

`tests/unit/test_scheduler_gate.py` asserts each clause through the commands. It uses a 22-day snapshot in which a second satellite clashes with the first once a day, and each claim has a positive control:
- Every schedule of every scheduler is valid, including when the solver gives no answer or a wrong one. The wrong answer is shown to be wrong.
- Every decision under D explains itself from the model's yield.
- The report is the same twice and in processes with different hash seeds, and it moves with its seed and its data.
- The oracle takes at least every scheduler's frames on every day.

`tests/integration/test_scheduler_gate.py` asserts the database half: every decision a round stores, under A to D and with the solver failing, names a recorded run and explains itself, and no antenna is given two passes at once.

---

## The network's public views

Stage 35 adds six reads to the public API for the dashboard's network, schedule, losses and insights views (D-331), and Stage 37 adds the reads its pages need, from D-361 on. Each follows the surface's rules: windows to whole minutes and angles to whole degrees (D-093), keyset cursors (D-085), `simulated` on every body that has results, and a stated absence rather than a zero (D-086).

| Read | What it answers |
|---|---|
| `GET /api/v1/losses[?station_id=]` | every diagnosed loss under the deployment's `[diagnosis]`, newest first: its cause or *undetermined*, and every cause tested with its support and a listed set of findings |
| `GET /api/v1/receive-chain-warnings[?state=open\|all]` | every station's receive-chain warnings, open ones by default |
| `GET /api/v1/schedule?station_id=<id>[&hours=6]` | a station's decisions over the next 1 to 24 hours, scheduled and skipped, each with its explanation, its pass's peak and its element set's epoch |
| `GET /api/v1/schedule-runs/latest` | the newest round's record; its gain over a baseline is `not_measured` live, and is `meridian schedule evaluate`'s (D-172) |
| `GET /api/v1/conditions` | the newest Kp and each point's cloud cover for this hour, credited to its source; Kp is `not_measured` until `meridian-ingest follow` has run. Also where the Sun is overhead this minute, computed here (D-411) |
| `GET /api/v1/insights/model` | a sealed model run's summary, the file `REPORT_SUMMARY` names under `PUBLISHED_DIR` (`/published` in the container); `not_yet_computed` while it is unset, and `server_error` if the file is refused (D-332) |
| `GET /api/v1/satellites/tracks` | every tracked satellite's ground track, a point a minute from the current minute with its height, for ninety minutes, sampled by the orbit service from the element set pass generation would use, with that set's epoch, age and source; each satellite without one is listed with why. Computed once a minute per api worker (D-361) |
| `GET /api/v1/aggregates` | for measured and simulated stations apart, today's passes as counts (scheduled, closed, classified by class, confirmed listening, and closed but not yet classified) and seven UTC days of capture rate and loss budget, each day marked settled once its last window is past the settle margin; counted from `pass_classifications` under the deployment's `[classification]`, as `/reliability` is (D-362) |
| `GET /api/v1/events` | the last week's events, newest first and paged: a station registered, a pass first reported decoded, a loss diagnosed under the deployment's `[diagnosis]`, a receive-chain warning raised or cleared under its watch; each names the record it came from (D-363) |
| `GET /api/v1/live/stream` | server-sent events naming the views above that have changed, for a page that would otherwise poll them; it carries no figure. `unavailable` (503) when the database does not answer or every place is taken (D-410) |
| `GET /api/v1/results[?station_id=]` | every pass classified under the deployment's `[classification]`, the most recently classified first: its window to whole minutes, its class, its `effect` on SC-4 (`captured`, `lost` or `satellite`), whether a station was confirmed listening, the report's outcome, and its diagnosed cause where the deployment's `[diagnosis]` made one (D-365) |
| `GET /api/v1/reports/weekly[?week=]` | the network's latest settled week, or the week from a given Monday, as plain text from template `network-weekly-1`: measured and simulated stations apart, settled passes by class, the capture rate with its interval, the loss budget, losses by cause and warnings open, all counted under the deployment's `[classification]` and `[diagnosis]`; with the facts' and text's sha256 and the previous week's Monday. A day that is not a Monday, or a week whose last passes are still inside the settle margin, is `invalid_query` (D-367) |
| `GET /api/v1/datasets` | the published evidence packages, every one the public cut, from the index `EVIDENCE_INDEX` names under `PUBLISHED_DIR`, written by `meridian dataset publish`; `not_yet_computed` while it is unset, and `server_error` if the index is refused (D-369) |
| `GET /api/v1/datasets/{name}/{file}` | one file the index lists, as an attachment, only while it has the digest and size the index states; `not_found` for anything the index does not list (D-369) |
| `GET /api/v1/reports/criteria` | a sealed run's success criteria, the file `REPORT_CRITERIA` names under `PUBLISHED_DIR`, written by `meridian report criteria`; `not_yet_computed` while it is unset, and `server_error` if the file is refused (D-368) |
| `GET /api/v1/plan?lat=&lon=` | the station planner: every satellite with a live downlink, searched over the place rounded to 0.1° at sea level against a 10° floor, for the passes under way now or rising in the next 48 hours, each window to whole minutes with its peak and, when `PLAN_MODEL` names a model, configuration A's predicted yield. Nothing is stored: the front forwards it without a copy, the log withholds the query, and the planner has its own rate of six places then one every ten seconds per caller. A place off the globe is `invalid_query`; a refused model is `server_error` (D-370) |

```bash
curl -s localhost:8000/api/v1/losses?limit=5 | python -m json.tool
curl -s "localhost:8000/api/v1/schedule?station_id=<id>&hours=6" | python -m json.tool
curl -s localhost:8000/api/v1/schedule-runs/latest | python -m json.tool
```

**The dashboard's views read them** (D-334), each at its own address: `/#/live` (D-364; `/#/network` opens it too), `/#/stations/<id>`, `/#/schedule/<id>`, `/#/results` (D-365; `/#/losses` opens it), `/#/areas[/<id>]` and `/#/changes` (D-366), `/#/reports` (D-367; `/#/insights` opens it), and `/#/kiosk`, which shows live, schedule, results and reports in turn every 20 seconds for a screen nobody touches and holds still for a minute after a touch. Every request the views make is warmed through the front (`deploy/front/snapshot-routes.txt`), so each is served marked *not live* when the api is down.

**The globe on Live and the kiosk** (D-409) draws predictions: amber for where a satellite goes next and where it is above the horizon, green for a pass predicted to be under way. *Track expired* means the page has not had a new track for ninety minutes: check the api and the orbits' age first. Land, borders and names need the basemap (§ The map's basemap); without one the globe draws NASA's imagery alone. **Put a kiosk on a machine with a graphics card.** Without one its turning globe is drawn about once a second; setting the system to reduce motion stops the turning.

**A loss's findings are a reviewed subset.** The full record of what each cause's test read is the operator's, through `meridian diagnosis explain`; the public list withholds the obstruction sectors, the raw noise levels and every internal id (`THREAT-MODEL.md` §7).

## The demonstration

The demonstration fleet is fifty simulated stations under the `demo` scenario. About one in five carries a single fault, and losses are diagnosed an hour after each pass (D-330, D-333):

```bash
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.demo.yml --profile demo up -d
```

**Give a second checkout its own project name** with `-p`, such as `-p meridian-demo`, on every command. Without it, compose takes the default project, `meridian`, and attaches to whatever database volume that project already holds.

Open `http://localhost:8080/#/kiosk` on the screen it is shown on. The kiosk cycles live, a station's schedule, the results and the reports every 20 seconds, its globe turning slowly, and holds both for a minute after a touch.

**What a cold start shows, and when.**
- **At once:** the fleet, its schedule and each decision's explanation.
- **About an hour after the first passes:** the first diagnosed losses.
- **Never, from a cold start:** a receive-chain warning, because a chain needs two weeks of its own history first (D-293). The view says *No receive-chain warning is open*, and that is true. SC-9's sealed fleets are the evidence that warnings work.

**Give it an area and a picture of it, offline** (D-378). The demonstration has no network, so its one picture is simulated: a synthetic archive, searched, counted, drawn and published by the same code a real scene goes through, and labelled *Simulated* in its credit, its caption, its manifest, the API and the dashboard. With the stack up:

```bash
python deploy/tools/demo_imagery.py -p meridian-demo --env-file <the env file the stack uses>
AREAS_PUBLISHED=true docker compose -p meridian-demo -f deploy/docker-compose.yml -f deploy/docker-compose.demo.yml --profile demo up -d api
```

The tool registers Bengaluru urban if no area is, writes the area's regional summary from a snapshot of the demo's own database to `data/published/areas.json`, and publishes the simulated scene under `data/published/imagery/`. With no public product loaded, each of the area's series says why it has no value. If `data/published` belongs to root, Docker made it from a mount that found it missing. Remove it while it is empty, and run the tool again.

**Rehearse it in a browser** before it is shown, against the running stack. The tool walks every view and fails on a content-security-policy violation or a console error. It checks that simulated figures carry the badge and that a chosen pass is explained. It checks the Imagery page: the gallery keeps Meridian's own pictures apart, the simulated scene is badged, the viewer draws its tiles, markers and downloads, and the area's page shows the scene. Then it stops the api for about a minute, checks that every view says *Not live* and that the viewer says its tiles are missing, and starts the api again (D-335, D-378):

```bash
uvx --with playwright python deploy/tools/demo_rehearsal.py --base http://localhost:8080
```

Add `--skip-outage` to leave the api running, and `--chromium PATH` to use a browser already installed. Exit status 0 means every check passed. The platform's half of the gate, every step of `PROJECT.md` §13 in what `/api/v1` answers, is `tests/integration/test_demo_rehearsal.py`, which CI runs.

**Offline.** With Wi-Fi off, the stack still comes up and the map draws its own graticule, without tiles (D-092). Before going offline, run `meridian catalogue export --output data/catalogue/live.json` so the fleet flies current element sets. Without it, the development catalogue's orbits are months old, and the schedule view says so beside every pass.

## The evidence dataset

A package of Meridian's own receptions — each with its current observation and lineage, its verdicts and diagnoses, and its provenance — that someone who was not in the room can regenerate to the same hash (SC-10). It is built from a raw snapshot (§ Dataset snapshots), a configuration and a seed, and nothing else: neither command opens a database or a socket.

Decisions this section puts into practice: D-310 to D-316, and D-369 for the data page.

### Exporting a package

```sh
uv run meridian snapshot export                       # if there is no recent snapshot
uv run meridian dataset export \
    --snapshot "$MERIDIAN_DATASETS_ROOT/snapshots/<as_of>-<hash>" \
    --config analysis/configs/dataset.toml.example \
    --seed 4471 [--output <directory>]
```

It is sealed under `<datasets root>/evidence/<hash prefix>/`, or at `--output`, and printed with its hash, the snapshot's, the configuration's, the seed and its counts. Exporting again from the same three names the same directory and writes nothing.

- **Measured only, unless asked.** `populations = ["measured"]` is the default. Name `"simulated"` to add `receptions_simulated.jsonl`, a file of its own (D-311).
- **What it holds** is in its `datasheet.md`: one row per reception a station held, a miss with no report included; and what was left out — station coordinates, names and notes, product locations and element-set lines (D-310).
- **Its licence is CC BY 4.0**, in `licence.txt` (D-313).
- **The seed changes nothing today.** The export draws nothing at random; the seed is recorded so a package names all three of its inputs (D-312).
- **Full precision, unless asked.** `precision = "full"` is the default and keeps every value as the snapshot holds it. `precision = "public"` is the cut the data page serves: every window widened to whole minutes, every angle to whole degrees, the SNR and Doppler series left out, and only which causes each diagnosis tested, not what it found (D-093, D-369). Its datasheet says so.

### Verifying one

```sh
uv run meridian dataset verify <package> [--snapshot <raw snapshot>]
```

It finds the snapshot by hash — `--snapshot`, then the path recorded when it was built, then the datasets root — rebuilds the package from its own `config.toml` and seed, and compares the whole content hash. **0** means it regenerated identically; **1** that it did not, naming the files that differ, or that the snapshot could not be found; **3** that a file is not what the manifest says.

### Publishing one

Publish the package directory together with the raw snapshot it names, or the package alone with a note that the snapshot is held privately: **a raw snapshot holds every station's coordinates at full precision** and is not for publication. Without its snapshot a package can still be read, and its manifest checked, but not regenerated. Keep the snapshot: it cannot be retaken (D-144), and a package is lost for good only with it.

CI regenerates a simulated package on a second runner on every change (`ci.yml › evidence-elsewhere`, D-315).

### Putting one on the data page

The dashboard's data page lists the packages in `PUBLISHED_DIR/evidence/`, with every file to download and its digest (D-369). Only a public cut goes there: a full-precision package times each pass and its Doppler curve finely enough to locate a station better than it declared (D-093), and is refused.

```sh
uv run meridian dataset export --snapshot <raw snapshot> \
    --config <a copy of dataset.toml.example with precision = "public"> --seed 4471
uv run meridian dataset publish <the package it printed> --published data/published
```

`publish` checks the package against its manifest, seals a copy at `data/published/evidence/<hash prefix>/` without the path it was built from, and rewrites `data/published/evidence/index.json` from every package there. Then set `EVIDENCE_INDEX=/published/evidence/index.json` on the api. Unset, `/api/v1/datasets` answers `not_yet_computed`; named and refused, `server_error` naming the setting. A file changed after it was published is refused rather than served, and the front keeps a copy of every listed file, warmed from the listing, so a download survives the api being down.

To take a package down, remove its directory and run `publish` again on any package still published, which rewrites the index without it; delete `index.json` if none is left. The api stops serving it on the next request.

---

### Giving the station planner a model

The planner on the dashboard's `#/plan` lists each pass's peak with or without a model; with one, each pass also carries configuration A's predicted yield. The api is not given the datasets root (D-332), so a configuration A model is copied out to `PUBLISHED_DIR`:

```bash
meridian model planner data/datasets/models/<hash prefix> \
  --output data/published/plan-model.json
```

It refuses anything but configuration A reading `max_elevation_deg` alone, fitted on the feature code this checkout runs. Then set `PLAN_MODEL=/published/plan-model.json` on the api. Unset, every pass's yield is `not_measured` and the page says why; named and refused, `/api/v1/plan` answers `server_error` naming the setting, and the log says why. Write the file again after fitting a newer model, and after any change to `FEATURE_VERSION`, which refuses the old one.

## Evaluation reports

Every number in a report is regenerable from a raw snapshot, one configuration and one seed (rule 8, `EVALUATION.md` §9). `meridian report build` computes a report from those three and nothing else, and `meridian report verify` proves a report regenerates. Neither opens a database or a socket.

Decisions this section puts into practice: D-234 to D-240.

### Building a run

```sh
uv run meridian report build \
  --snapshot data/datasets/snapshots/<raw snapshot> \
  --config analysis/configs/evaluation.toml.example \
  --seed 4471
```

- **It fits models, so it needs the `fit` extra** (`uv sync --extra fit`), as `meridian model fit` does. Without it, it says so and exits 1.
- **The configuration** is one file, one table per section. Copy `analysis/configs/evaluation.toml.example`, whose values are the defaults. An unknown table or key is refused, and so is a `seed`. **Set `train_until` and `validate_until` under `[prediction]`** for the snapshot you are reporting. Without them no model is fitted, and the prediction section says so. The same goes for `[verdict]`, which fits the reception verdict and reports SC-7 (D-264).
- **The seed** is the master seed. Every component that draws a random number draws from a seed derived from it by name, and the run lists each one (D-236).
- **The run** goes under `<datasets root>/reports/<hash12>/`, or where `--output` says. Building the same inputs twice names the same directory, and the second build says `already held, identically`. An `--output` that already holds a different run is refused, never overwritten.

### What a run holds

```text
reports/<hash12>/
├── report.md       the report, rendered from the results files beside it
├── run.jsonl       the run record: method, snapshot, configuration, seeds
├── data.jsonl      the data section's results
├── prediction.jsonl                the prediction section's results
├── reliability_<model>.svg         one reliability diagram per fitted model
├── scheduling.jsonl                the scheduling section's results
├── scheduling_gains.svg            D − B and D − greedy B against the SC-1 target
├── scheduling_regret.svg           each scheduler's shortfall from the oracle
├── orbit.jsonl                     the orbit-uncertainty section's results, a row per detection
├── orbit_timing_<population>.svg   |timing error| against element-set age, by regime
├── reliability.jsonl               the reliability section's results
├── capture_history.svg             capture over each window of the loss-budget history
├── fault_detection.svg             seconds from each fault to offline, by kind, when a fault run was given
├── verdict.jsonl                   the reception verdict's results: SC-7, routes, segments, the threshold
├── verdict_reliability_<subset>.svg  the verdict's reliability diagram, every labelled and rated only
├── config.toml     the configuration, byte for byte as it was given
└── manifest.json   every file's digest, the inputs, the seeds, and the environment
```

- **The data section** states:
  - provenance, and the snapshot's sources with their licences;
  - every outcome label and exclusion reason, with measured and simulated kept apart;
  - completeness and weighting for our stations and the archive's;
  - silent-satellite exclusions and the indeterminate share, each with its interval (`EVALUATION.md` §4, §5).
- **The prediction section** covers A, C, D and D∖conditions (B's model is A's):
  - it fits each under the `[prediction]` settings with a seed derived from the master, publishes it under `models/`, and judges it on the test span;
  - it reports the Brier score, the skill against the training base rate, the reliability diagram, calibration by station, band and element-set age, the cold-start routes and the rolling-origin folds;
  - it compares D against D∖conditions, C against A, and D against A on the same passes;
  - it reads SC-2 from D;
  - it counts disturbed passes, and says Kp is **untested** below `min_disturbed`.

  Every interval is a 95% bootstrap that resamples whole station-days (D-237). A model that could not be fitted is a row that says why, and the report is still built.
- **The scheduling section** replays the seven schedulers of `meridian schedule evaluate` on the fitted A, C and D models, over every retained station-day of the test span. The seven are greedy A and B, the optimiser under A to D, and the oracle. It reports:
  - frames, passes taken, frames per station-hour and the unknown share for each scheduler;
  - SC-1 as D − B, with D − greedy B beside it;
  - each scheduler's regret against the oracle, with paired intervals;
  - how many schedules were checked. A schedule that breaks a constraint stops the build, and nothing is published (D-238).

  Settings are under `[scheduling]`, and the solver's seed is derived. Solver runtimes and HiGHS's version are written to the environment block, never to a hashed file. A day the time limit cut short shows in the `Solved` column: only such a day can make a figure depend on the machine.
- **The orbit-uncertainty section** computes timing error from the snapshot: `first_detection_at + clock_offset_s − aos`, using the offset from the station's latest heartbeat between 30 minutes before the detection and 5 minutes after (D-025). This is the rule the live `timing_error` view uses, and `meridian passes timing` reads that view. For measured and simulated passes apart, it gives:
  - the slope of |timing error| against element-set age, for each orbital regime, with a station-day interval;
  - the share inside the stated 1σ, which is SC-3, read from measured passes only. It is given twice: with §6.1's exclusions, and with only the unknown offsets left out;
  - the exclusions, counted;
  - §6.3's spread test on element sets under a day old: `fit`, `not fit as written`, or `not tested` below `min_young`.

  A snapshot holds only the heartbeats received inside some assignment's window, so an offset reported before a window opened is not seen (D-239).
- **The reliability section** counts from the labels, as `meridian snapshot reliability` does:
  - every indicator, with its interval, by population and station, each judged against its target from `[reliability]`;
  - SC-4, measured capture over the window against 90%;
  - the loss-budget history: the same window ending every `history_step_days` back to the snapshot's start, a window reaching before the start marked partial.

  With `--faults DIR` (repeatable), it also judges each sealed fault run again from its files. It says whether the same verdicts were reached, and reports the seconds to detection, to replanning and to the alert, by fault kind. It reads SC-5 from the detections (all simulated, and labelled so), counts the platform faults apart, and includes the 72-hour run when a fault run spans 72 hours; until then it says "not run". `verify` finds each fault run by hash, as it finds the snapshot, or takes `--faults DIR`.
- **The reception verdict section** fits the verdict from the snapshot's rated receptions under `[verdict]`, with a derived seed, and publishes it under `verdicts/` (D-264). It judges the test span on every labelled reception and on rated receptions only, and reads SC-7 from the second, with a station-day interval. It gives a reliability diagram for each, calibration by segment, and the decoded validation receptions either side of `partial_below`. With too few rated receptions it says *not measured* and why, which is what it says until station 001's receptions are rated (D-260).
- **The environment block** in `manifest.json` records the commit (and whether the tree had uncommitted changes), the Python and dependency versions, where the snapshot was read from, and how long the build took. It is **not part of the hash** (D-235), so the hash names the numbers, not the machine. There is one exception: each fitted model names the numpy and scikit-learn that fitted it (D-163), and the run names its models by hash. So a different fitting library changes the run, and `verify` shows that library among the environment changes. A run built from uncommitted code says so when it is built. Build reported figures from a clean tree.
- The evaluation dataset the run labelled is published under `evaluation/` as `meridian snapshot label` would publish it, and the run names it by hash.

### Verifying a run

```sh
uv run meridian report verify data/datasets/reports/<hash12>
```

`verify` reads the run's configuration and seed. It finds the raw snapshot by its hash, in this order:
1. the path given with `--snapshot`;
2. the path the run recorded;
3. any snapshot under the datasets root with that hash prefix.

It then builds the run again and compares hashes. It prints any difference between this machine's environment and the recorded one, whether or not the hashes match.

| Exit | Meaning |
|---|---|
| 0 | The run regenerated identically |
| 1 | It did not, and the files that differ are named; or the snapshot could not be found, or the directory is not a run |
| 3 | The run or the snapshot does not match its own manifest: it was edited after it was written |

A run edited *and resealed* passes its own manifest check but fails verification, because only regeneration can tell a forged number from a computed one.

### The real-data model run, from the SatNOGS archive

The first model fitted on receptions nobody here invented (D-322, D-325). The figures are another network's, and every published copy says so.

1. **Backfill the archive**, as § Element sets and the archive, and every source live says: `meridian-ingest fetch --source satnogs_network --since … --until …`, then `load`. Each page's carried element sets load beside its receptions, for satellites the catalogue tracks; live pass generation never reads them.
2. **Export a raw snapshot covering the backfill:**
   ```bash
   meridian snapshot export --since 2026-10-05T00:00:00Z
   ```
   Its manifest's `archive_denominator.*` counts say how many satellite-days had no set current at their start. Near zero is expected; a large count means the backfill's pages carried no sets.
3. **Copy `analysis/configs/archive.toml.example`**, set `train_until` and `validate_until` for the snapshot's span (two weeks to train, one to choose, one to test, for four weeks), then build, verify and summarise:
   ```bash
   meridian report build --snapshot <snapshot> --config archive.toml --seed 4471
   meridian report verify <run>
   meridian report summary <run> --output data/published/model-summary.json
   ```
   `build` and `verify` need the `fit` extra (D-155); `summary` does not.
4. **Publish** by setting `REPORT_SUMMARY=/published/model-summary.json` on the api (D-332). The dashboard's reports view reads the file and nothing else; a file it refuses is a `server_error` naming the setting, never a partial page.

**What it is and is not.** Only configuration A, elevation, can be fitted on an archive: C and D appear as not computable, with the reason (D-156). The completeness ratio and the weighting are in the run's data section, because the archive holds only passes its stations chose to observe. **Never compare its totals with ours**, on the site, a slide or a poster (D-053).

### Publishing the success criteria

The reports page states each success criterion a sealed run judged, SC-1 to SC-5 and SC-7 to SC-9, from a file of its own (D-368). It comes from a run on our own stations, not the archive run above, because only our own run measures them:

```bash
meridian report verify <run>
meridian report criteria <run> --output data/published/criteria.json
```

Then set `REPORT_CRITERIA=/published/criteria.json` on the api. Every figure is copied from the run's own rows, and each verdict is the run's own. A criterion the run could not judge is published with its reason, and one measured on simulated fault runs is labelled so. Unset, `/api/v1/reports/criteria` answers `not_yet_computed`. Named and refused, it answers `server_error` naming the setting, as `REPORT_SUMMARY` does.

### The completion gate, at a prompt

Stage 22's gate is that every number and figure can be regenerated from a snapshot, a configuration, a seed and a code version. `tests/unit/test_report_gate.py` asserts it clause by clause, with every socket and database refused. To see it by hand:

```sh
uv run meridian report build --snapshot <raw snapshot> --config analysis/configs/evaluation.toml.example --seed 4471
uv run meridian report build --snapshot <raw snapshot> --config analysis/configs/evaluation.toml.example --seed 4471
```

The second build says `already held, identically`. Then run `uv run meridian report verify <run>`, which exits 0.

Build again with `--seed 4472`. Every interval moves, and no Brier score, frame count, slope or capture rate does.

---

## Rate limits

The API limits request rates itself (D-202), beside the edge rule on the tunnel hostname (D-088). A refused request gets `429` with `rate_limited` and a `Retry-After` header.

| Bucket | Keyed by | Burst | Refill |
|---|---|---|---|
| MSP heartbeat | the station's bearer token | 6 | 1 per 10 s |
| MSP observations | the station's bearer token | 20 | 1 per 6 s |
| every MSP request | the caller's address | 300 | 10 per s |
| `/api/v1` | the caller's address | 50 | 5 per s |

- **Per worker.** Each API worker keeps its own buckets, and a restart refills them, so with `API_WORKERS=2` a caller can get up to twice these figures.
- **A limited station loses nothing.** The reference client retries a 429 with backoff and keeps an unsent observation queued.
- **Many stations behind one address** share only the per-address bucket, which a 50-station simulated fleet on one host does not reach.
- **Live streams are counted, not metered:** 200 open at once on each worker and 10 from one address (D-410). One more gets `503`, and the page polls.
- **Seeing it:** the MSP error panel counts `rate_limited`, and the API panels count 4xx by route.
- **Turning it off:** `RATE_LIMITS=off` in `deploy/.env`, for accelerated simulations on a laptop. The platform refuses to start with it on a public deployment.

The public API also takes no request body and caps its query string at 2 KiB (D-203).

---

## Rotating secrets

Each platform secret is read once, when its process starts (D-201). Rotating one means writing a new file and recreating the services that read it. `deploy/tools/rotate_secret.py` does the first and prints the second. With the secrets override, `compose` in this section means:

```bash
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.secrets.yml
```

On a public deployment, add `-f deploy/docker-compose.public.yml` to it as well. If you leave it out, the recreated `api` publishes its port on the host and loses `MERIDIAN_PUBLIC` and `CLIENT_ADDRESS_HEADER`, while the tunnel keeps forwarding to it (D-206). The tool adds the file to the command it prints whenever `deploy/secrets/tunnel_token` exists.

**Why the tool and not an editor.** It writes each file `0444` inside a `0700` directory, which is the combination a container's uid can read and another user on the host cannot. It replaces a file by renaming a new one into place, which a bind mount does not follow, so the change reaches a container only when that container is recreated. That is why every step below ends with `--force-recreate`.

### The pepper

**Never replace `TOKEN_HASH_PEPPER` outright.** Every bearer token and every registration key stops matching, so every station gets 401 and none can be recovered through a bound invite, which needs its registration key. Rotate it instead:

```bash
python deploy/tools/rotate_secret.py rotate token_hash_pepper
compose up -d --force-recreate api
```

The old pepper moves to `token_hash_pepper_previous`. The platform accepts it for verification only, and re-hashes each credential under the new pepper as it is used:
- **bearer tokens** move on the station's next heartbeat, so every online station has moved within 30 s. Each move is logged once: `bearer token re-hashed under the new pepper`;
- **registration keys** move only when a station next recovers.

**When to retire the old pepper.** Once every station you expect back has heartbeated since the restart (the dashboard shows each station's last heartbeat), tokens are done:

```bash
python deploy/tools/rotate_secret.py retire token_hash_pepper
compose up -d --force-recreate api
```

Retiring also ends recovery through a bound invite for every station that has not recovered since the rotation, because its registration key is still under the old pepper. There is no hurry to retire: both secrets are 256-bit random values, so keeping an old pepper for verification exposes nothing (`THREAT-MODEL.md` §6). A second pepper rotation is refused until the first is retired.

**Checked on a local stack, 2026-09-28**, with one simulated station: after `rotate` and the recreate, the station's stored token hash changed on its next heartbeat and it stayed online; after `retire` and another recreate it kept heartbeating, and its log held no 401.

### The metrics token

```bash
python deploy/tools/rotate_secret.py rotate metrics_token
compose --profile metrics up -d --force-recreate api jobs prometheus
```

The API, the jobs process and Prometheus read the same file, so they cannot disagree. Scrapes fail for the seconds the API takes to restart; `ApiUnavailable` waits a minute before firing.

Without the secrets override, set the same new value in `METRICS_TOKEN` in `deploy/.env` and in `deploy/prometheus/metrics_token`, then run the same `up` command.

### The bootstrap invite

`REGISTRATION_INVITE_TOKEN` seeds one invite into an empty database and does nothing afterwards (D-020). If it leaked before a station used it, withdraw it:

```bash
compose exec api meridian invite revoke --label "environment bootstrap"
```

`rotate registration_invite_token` changes the file for the next empty database, such as a fresh deployment. It has no effect on this one.

### The tunnel token

Rotate it in the Cloudflare dashboard (*Zero Trust* → *Networks* → *Tunnels* → the tunnel → *Refresh token*), which ends the old token's connections. Store the new value with `python deploy/tools/rotate_secret.py set tunnel_token < token.txt`, then run the command it prints, which recreates the tunnel with the public file. The dashboard is unreachable from outside between the two steps; stations queue their reports and send them when it returns.

### Database passwords

`API_DATABASE_PASSWORD` and `READER_DATABASE_PASSWORD` in `deploy/.env` are set on the roles by `migrate` (D-207). Change one, then:

```bash
compose up -d
```

`migrate` runs again and sets the new password, and compose recreates every service whose `DATABASE_URL` changed. Connections open with the old password stay open until those services restart, which the same command does.

The owner's `POSTGRES_PASSWORD` is set once, when the database volume is created. To change it: `compose exec db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "alter role meridian password '<new>'"`, then put the same value in `deploy/.env` and `compose up -d migrate`.

### Station tokens

A station's own token is rotated through a bound invite, and withdrawn with `meridian station revoke` (§ Everyday commands, D-034).

---

## Security scanning

`.github/workflows/security.yml` scans the Python lock, the dashboard lock and the built image on every pull request, on `main`, and every Monday (D-205). Each run keeps three CycloneDX SBOMs as artefacts: `sbom-python`, `sbom-dashboard` and `sbom-image`.

**When the Monday run fails** with no code changed, an advisory was published against something already pinned:
- **Python or npm:** raise the pin in `uv.lock` (`uv lock --upgrade-package <name>`) or `package-lock.json`, and let CI prove the rest still works.
- **The image:** a Debian package is fixed by rebuilding, since the runtime stage applies Debian's updates; a base image is fixed by moving its digest in `deploy/Dockerfile`.
- **Nothing can be done yet:** add the advisory to `.trivyignore` at the repository root, with a comment giving the reason and an `exp:YYYY-MM-DD` after which it fails again.

**Every pin, and who moves it** (D-256). Each of these is pinned, and `tests/unit/test_pinning.py` refuses an unpinned one:
- Python and the dashboard, by their lockfiles;
- every image compose or a workflow runs, and every base in `deploy/Dockerfile`, by digest;
- every Action, by commit, with its release as a trailing comment;
- the uv that reads `uv.lock`, the Dockerfile's version, everywhere.

Dependabot proposes moving each pin once a week (`.github/dependabot.yml`), one grouped pull request per ecosystem, and CI judges it like any other change. To move one by hand:
- **an image:** `docker buildx imagetools inspect <image>:<tag>` and take its top-level `Digest`. That is the index, so the same pin serves the Pi's arm64 and a laptop's amd64.
- **an Action:** `gh api repos/<owner>/<repo>/commits/<tag> --jq .sha`.

The platform's own image is the exception. It is `MERIDIAN_IMAGE`, the deployment's choice, and an acceptance run pins it to a `sha-<commit>` tag.

To scan a local build the same way:

```bash
docker build -f deploy/Dockerfile -t meridian:scan .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.74.0 \
  image --severity HIGH,CRITICAL --ignore-unfixed meridian:scan
```

---

## Regional monitoring

Stage 32 watches places, not Meridian. Its decisions are D-227 to D-233. **It is not the platform's monitoring**: nothing here is a Prometheus metric, an alert rule or an Alertmanager route, and nothing on the scheduling or reception path reads it (D-228).

### Areas of interest

An area is a place and a label, registered by an operator — there is no endpoint that creates one, and an area is published only once a deployment publishes its regional summary (D-326, accepted 2026-11-07).

| Task | Command |
|---|---|
| Register a rectangle | `meridian regions add --label "Bengaluru urban" --bbox 77.45,12.85,77.75,13.10` |
| Register a polygon | `meridian regions add --label "…" --geojson area.geojson` — one Polygon, one ring |
| List areas | `meridian regions list` |
| Stop watching one | `meridian regions retire <area id>` — kept, never deleted |

A label or note that looks like an email address, a phone number or a street address is refused: an area describes ground, never a person. The same shape registered twice is the same area.

### Reports

```bash
meridian snapshot export --since 2026-06-01T00:00:00Z   # far enough back for the baseline
cp deploy/regions.toml.example regions.toml             # set [baseline] and [current]
meridian regions report --snapshot data/datasets/snapshots/<dir> --config regions.toml
```

The report is computed from the snapshot alone and published under `data/datasets/regions/<hash>/`. Run it twice and the second run prints `already held, identically`. It prints, per active area:

- each series — points, how many are missing, and the latest value with the product it came from;
- each change against the baseline: `ALERT`, `WITHIN` or `insufficient`, with the change, its interval and both periods' counts. An alert needs the whole interval past the threshold (D-231);
- how many of our measured decoded receptions covered the area — simulated ones only if `include_simulated = true`, and then printed apart;
- the two cross-checks (D-233). An **ingest gap** lists the days we imaged the area and a public product had no value: check that `meridian-ingest follow` ran and the source's box covers the area. A chain check that **differs** means decode rates on wet and dry days disagree beyond their intervals: at 137 MHz that is the station, not the sky — look at connectors and feedline weatherproofing;
- how many tiles are held for the area, always called imagery.

A baseline outside the snapshot's scope gives `insufficient`, never a zero: export with an earlier `--since`.

### Alerts

```bash
meridian regions record-alerts --report data/datasets/regions/<dir>
```

Each alert is recorded in `region_alerts` once — recording the same report again writes nothing — and handed to the delivery interface, which **records only** until Stage 29 builds notifications: each attempt is a `region_alert_deliveries` row with channel `record_only` saying so (D-232). An alert recorded by a run that stopped before its delivery was recorded is delivered by the next run, not passed by. Nothing is emailed or messaged.

---


### Publishing areas

Nothing about an area is public until the team accepts D-326 (D-227). Until then `/api/v1/areas` answers `not_yet_computed`. To prepare, and later to publish:

1. **Register the areas**, as the team decides. Three proposed for the first public set:
   ```bash
   meridian regions add --label "Bengaluru urban"   --bbox 77.46,12.83,77.75,13.14
   meridian regions add --label "Bandipur forest"   --bbox 76.20,11.60,76.75,11.85
   meridian regions add --label "Mandya farmland"   --bbox 76.50,12.30,77.20,12.80
   ```
   Give FIRMS, NDVI, POWER and Black Marble boxes and points that cover them (§ Element sets and the archive, and every source live).
2. **Report and summarise** from a snapshot:
   ```bash
   meridian regions report --snapshot <raw snapshot>
   meridian regions summary <report directory> --output data/published/areas.json
   ```
   The summary holds each active area's label, size and box, its series and changes, and the sources behind them: no note, no polygon, no reception count.
3. **Publish**: set `AREAS_PUBLISHED=true` and `AREAS_SUMMARY=/published/areas.json` on the api. The team accepted D-326 on 2026-11-07 (D-366), so publishing is now each deployment's choice; the dashboard's areas and changes pages read what this serves.

## Imagery

The clearest recent scene over each published area, from three open archives, rendered with latitude and longitude drawn by our own code, every marker cited, and a caption that is also its alternative text (Stage 38, D-371 to D-379). Nothing here touches the database. A scene is a manifest and files under `PUBLISHED_DIR/imagery`, and the API serves what the index names.

| Source | Class | What it gives | Credit |
|---|---|---|---|
| `sentinel2_l2a` | sharpest recent view, 10 m | Sentinel-2 L2A from Earth Search, no key | Copernicus, as its notice asks |
| `landsat_c2_l2` | older record, 30 m | Landsat Collection 2 Level-2 from Planetary Computer, with an anonymous token per refresh, used in memory only | USGS, public domain |
| `nasa_gibs` | daily wide view | the VIIRS true-colour mosaic, 250 m | GIBS's acknowledgement, word for word |

Place names come from GeoNames `cities1000` for a box up to 50 km across, and Natural Earth above that, unless `[imagery.areas."<id>"] gazetteer` says otherwise. `meridian-ingest follow` keeps both files fresh in the raw store the two services share.

### Setting it up on a host

Imagery shows only published areas, so § Publishing areas comes first.

1. **Re-read each source's terms page** before its first fetch on a new host (D-134, D-220). The pages are linked from `ATTRIBUTION.md`. Planetary Computer's renders only in a browser.
2. **Settings.** Copy `[imagery]` and the two gazetteer sources from `deploy/ingest.live.toml.example` into `deploy/ingest.toml`. The `[imagery]` paths are as the container sees them. `max_bytes` defaults to 5 GiB, and each area's latest scene from each class is kept even above it (D-375).
3. **The directory.** `PUBLISHED_DIR/imagery` must exist, owned by uid 10001. The rest of `PUBLISHED_DIR` is read-only to the service:
   ```bash
   sudo install -d -o 10001 -g 10001 "${PUBLISHED_DIR:-data/published}/imagery"
   ```
4. **The first refresh, by hand,** so that its log can be read before the timer takes over:
   ```bash
   compose -f deploy/docker-compose.ingest.yml build ingest-imagery
   compose -f deploy/docker-compose.ingest.yml run --rm ingest-imagery meridian-ingest fetch --source geonames_cities1000
   compose -f deploy/docker-compose.ingest.yml run --rm ingest-imagery meridian-ingest fetch --source natural_earth_places
   compose -f deploy/docker-compose.ingest.yml run --rm ingest-imagery meridian-ingest imagery refresh
   ```
   For each area and source it prints the passes it read with their cloud over the area, and marks the chosen one with `*`. Each ends `published: …`, `already held as …`, or `no scene: …` with the reason.
5. **The timer:** `compose -f deploy/docker-compose.ingest.yml up -d ingest-imagery` refreshes once a day. Its memory limit is 1 GB. A live refresh of three areas peaked at about 510 MiB (D-379).
6. **Serve it:** set `IMAGERY_INDEX=/published/imagery/index.json` on the api, then run `compose up -d api`. With no index named, or no area published, `/api/v1/imagery` answers `not_yet_computed`.

### Reading and checking

| Task | Command |
|---|---|
| What is published | `meridian-ingest imagery list` |
| Make a scene again from its inputs, offline | `meridian-ingest imagery verify <hash>` |
| One area and one source, now | `meridian-ingest imagery refresh --area <id> --source <id>` |

A refresh that finds the same picture, markers and caption as a listed scene writes nothing and prints `already held`. Two refreshes of an unchanged archive therefore show the rendering is reproducible from a fresh fetch.

**Check it in a browser** after a deploy, through the front. The tool walks the Imagery page, every scene's viewer, every imaged area's page and Live, at 360 and 1280 px in both themes. It fails on a console error, a content-security-policy violation, an axe WCAG 2.2 AA violation, a sideways scroll, or a viewer without its picture and five downloads:

```bash
npm pack axe-core@4.10.3 && tar xzf axe-core-4.10.3.tgz package/axe.min.js
uvx --with playwright python deploy/tools/imagery_check.py --base http://localhost:8080 --axe package/axe.min.js
```

**In GIS software,** the GeoTIFF opens in the right place, and so does the PNG beside its `.pgw` world file. Both are in WGS 84 (EPSG:4326).

### When a source is down

A source that cannot be reached is tried four times, logged as `could not be fetched`, and passed over. A refresh with every source down exits 1 and changes nothing. The index and every published scene stay as they were, the API serves them, and the gallery says when each was taken and how long ago it was published. The next day's refresh tries again, and nothing needs doing by hand.

### When an area has no scene from a source

`no scene: no pass read covers the box with valid pixels` means every recent pass left more than 1% of the box without data. A scene is one pass, and two passes are never joined (D-372). A box on the edge of a satellite's swath, or wider than the overlap of two neighbouring swaths, can have no Sentinel-2 scene while Landsat's wider swath covers it. The area's page shows each class that has a scene. A class with none is absent, never filled with a partial picture (D-379).

### Taking an area down

1. Publish a summary without the area, or stop publishing areas (§ Publishing areas). Once the api serves that, the area's scenes leave `/api/v1/imagery` and their files answer 404 (D-376).
2. **Purge the edge cache.** Scene files are `immutable` for a year, so Cloudflare can go on serving them. Purge each of the area's scenes by prefix, `https://<host>/imagery/<hash>/`, in the Cloudflare dashboard, or purge everything.
3. The scenes stay on disk and in the index, hidden by the api. Refreshes stop adding to them, because they image only published areas. The cap keeps each area's latest scene from each class whatever its size, so the last ones are not removed on their own. No command removes a scene from the index yet (D-379).

## Stored measurements and profiles

What Stage 19 keeps, where each comes from, and how to read it (D-173 to D-178). Nothing here is dropped on a timer: raw heartbeats and observations are compressed after 7 days and kept (D-178).

### Noise floors

Every observation revision reporting a noise floor also writes a `noise_measurements` row in the same transaction: dBFS at the stated receiver gain, at the assignment's frequency, with no azimuth. They travel in every raw snapshot as `noise_measurements.jsonl`. Nothing writes a survey row yet.

### Products

A decoder names its products in its report, as `{kind, path}` relative to `{output_dir}`. The station keeps each one in `<state_dir>/products/<sha256>` and declares it as `station:products/<sha256>` (D-176):

```toml
[retention]
products_max_bytes = 2147483648   # the store's cap; the oldest products go first
```

The platform records each declared product as a `products` row. `/api/v1/observations` publishes kind, sha256 and size, never the uri. **By default no product is uploaded**: the bytes stay on the station, and one evicted there is not reported.

**To send them to the platform** (MSP §4.5, D-392, D-393), set it in the station's file and restart the client:

```toml
[products]
upload = true
```

- **What is sent:** each product an acknowledged observation declared, one per tick, oldest first. Each upload is a `PUT /msp/v0/products/<sha256>` of up to 64 MiB, over the station's own uplink.
- **The queue:** `<state_dir>/uploads/`, one empty file per hash still to send. It survives a restart. A product evicted from the store before it was sent is dropped from the queue, with a warning in the log.
- **A refusal that cannot change** (`unknown_product`, `hash_mismatch`, `malformed`) drops the entry and logs an error. A `hash_mismatch` means the station's copy no longer matches its declaration, so check the disk.
- **On the platform**, the bytes land on the `products` volume, named by hash, and `product_blobs` records each one. `meridian_msp_product_uploads_total` counts uploads by result. Nothing serves them publicly.

### Horizon and interference profiles

The `jobs` service builds them each round, and `meridian profiles build` does the same now:

- **Declared** — each capability's mask, written when it changes. The earlier one is kept.
- **Learned** — built once from the newest labelled dataset, by the functions the model's features use: 36 horizon sectors and 48 interference cells a station. A second build from the same dataset prints `already held, identically`. A simulated station's profile is built from its own reports and says so.

`GET /api/v1/stations/{id}/profiles` serves the newest of each, and a station's dashboard page draws the declared horizon dashed and the learned one shaded. **Nothing here feeds prediction**: live scoring reads the dataset itself (D-174). New learned profiles need a new labelled dataset (§ Dataset snapshots).

A failing `profiles` task raises `ScheduledTaskNeverSucceeded` or `ScheduledTaskStalled` at warning, not critical: receiving and scheduling do not wait on it.

### Reading the views

```bash
compose exec api meridian schedule runs --limit 10
compose exec api meridian passes timing --station <station_id>
```

- `schedule runs` reads `scheduler_performance`: each run's solver status (`*` marks a fallback to greedy) and what became of its assignments, including those still owed.
- `passes timing` reads `timing_error`: first detection against predicted rise, raw and **corrected by the station's clock offset** (`EVALUATION.md` §6.1), with element-set age. The `excluded` column names what §6.1 would drop: `clock_offset_unknown` or `within_clock_uncertainty`.

These are for an operator at a prompt. **A reported figure comes from a snapshot**, never from these views (rule 8, D-177).

### Uptime

`GET /api/v1/stations/{id}/uptime?hours=48` gives heartbeats per hour, 1 to 168 whole hours, from the `heartbeats_hourly` continuous aggregate; the dashboard draws it as a strip. It is coverage, not evidence: whether a station was listening for a pass is decided from raw heartbeats.

The aggregate refreshes every 30 minutes and reads raw rows for anything newer. A heartbeat restored into an hour it has already refreshed is counted at the next refresh, not before (D-178).

### The completion gate, at a prompt

Stage 19's gate is that **every deferred table has an active producer, consumer, provenance policy, migration test, and retention decision.**

```bash
compose exec api meridian db status                          # at 0024
compose exec jobs meridian profiles build                    # declared masks, and the newest dataset
compose exec jobs meridian profiles build                    # already held, identically
curl -s localhost:8000/api/v1/stations/<id>/profiles | python -m json.tool
curl -s localhost:8000/api/v1/stations/<id>/uptime | python -m json.tool
```

`tests/unit/test_deferred_storage_gate.py` asserts each clause for each table from the source and the documents, with positive controls. `tests/integration/test_deferred_storage_gate.py` runs a simulated and a measured station through ingest, export, labelling and a build, and finds every row labelled as its station is.

---

## Custody and retention

Who holds each record, for how long, and what loses it (D-129, D-281). Every figure here is a constant in the code or a default of a tool; change the code, and this table with it.

**Two rules decide the rest.** The station is authoritative for what it received, and the platform for what it assigned; neither overwrites the other. Reconciling after an outage is resend, not merge: the station sends again what was never acknowledged, and the platform stores it once (D-027, D-015).

### The station tier: its state directory

| Record | Authoritative | Kept | Lost when |
|---|---|---|---|
| `outbox/` — a report not yet acknowledged | the station | until acknowledged; moved to `outbox/failed/` once its `started_at` is older than thirty days, the platform's acceptance window (D-013, D-074) | the station's disk is lost before the platform acknowledged it |
| `outbox/failed/` — a report the platform refused, or one too old to send | the station | until a person deletes it | the station's disk is lost |
| `captures/<folder>/` recording | the station | until its result is handed to the outbox; for ever with `keep_recordings = true` (D-123) | the result is handed over, by design |
| `captures/<folder>/` manifest, decoder report, logs | the station | thirty days after hand-over (D-123) | pruned, by design |
| `products/<sha256>` — decoded products | **the station**; the platform also holds the bytes once the station has sent them with `[products] upload = true` (D-392, D-393), and otherwise the hash and size only (D-176) | under `products_max_bytes`, 2 GiB by default; oldest evicted first | evicted, or the station's disk is lost, unless archived (§ Archiving a station) |
| `held.json` — the assignments the station holds | the platform, for the assignment; the station, for what it holds | until the work is handed over | a damaged file stops the client rather than being read as empty (§ Failure recovery) |
| `credentials.json`, `registration_key` | the station | for the station's life; never copied by any tool here | § Failure recovery says what to do |

### Archiving a station

The database backup takes nothing from a station. `station_archive.py` is the station tier's own (D-287), run on the station's host:

```bash
python deploy/tools/station_archive.py create --state state --out archives/station-$(date -u +%F).tar
python deploy/tools/station_archive.py verify archives/station-2026-10-03.tar
python deploy/tools/station_archive.py restore archives/station-2026-10-03.tar --state state
```

- **`create`** takes `held.json`, `outbox/`, each capture's manifest, decoder output and logs, and `products/`. It prints what it left out: always `credentials.json` and `registration_key`, and each recording unless `--recordings` is given. `--no-products` leaves the products out. The station may be running.
- **`verify`** checks the archive and every file in it against the manifest beside it.
- **`restore`** verifies first, then writes only the files the state does not have. **It never replaces a file a station already holds**, and lists each one it left alone.

**Copy the archive and its manifest off the station**, as with a database dump: one on the disk it describes does not survive that disk. An archive holds no credential, but it does hold every queued report.

**An archive restores a station's record, not the station.** It holds no identity, on purpose, so what happens to the restored reports depends on what else was kept:

| The station still has | Then |
|---|---|
| `credentials.json` | Nothing more to do: it sends the restored reports on its next heartbeat. |
| only `registration_key` | Give it a bound invite (§ Failure recovery, *A station lost `credentials.json`*). Same `station_id`, new token, and the restored reports are delivered. |
| neither | It is a new station. Its restored reports name assignments issued to the old one, are refused as `not_owner`, and are moved to `outbox/failed/`. The products and capture records are still worth having. |

**To make a lost disk cost nothing, keep `registration_key` yourself**, somewhere an archive is not: it is a secret, and the one file that lets an operator prove a station is the same station.

### The platform tier

| Record | Authoritative | Kept | Lost when |
|---|---|---|---|
| The database: assignments, passes, schedules | the platform | indefinitely | the database is lost: restore a dump (§ Backup and restore) |
| The database: observations | the station; this is a copy of what it reported | indefinitely | the database is lost; a station resends only what it still holds unacknowledged |
| Database dumps, `backups/` | — | the last 7 days, the newest of each of 4 weeks and of 6 months; the newest always | the host's disk is lost, unless copied off it |
| Ingest raw store, `data/ingest/raw` | the source, as retrieved (D-141) | until a person deletes it; not in a dump | the host's disk is lost, unless copied; it cannot be fetched again if the source withdrew it |
| Raw dataset snapshots, `data/datasets/snapshots` | — | until a person deletes them; not in a dump (D-144) | the host's disk is lost; **cannot be recreated** |
| Evaluation datasets, models, report runs, under the datasets root | — | until a person deletes them | regenerable from a raw snapshot, a configuration and a seed |
| Evidence packages, `<datasets root>/evidence` | — | until a person deletes them; not in a dump | regenerable with `meridian dataset verify` from the raw snapshot each names; lost for good only with that snapshot (D-312) |
| Prometheus series | — | Prometheus's default, fifteen days | by design |
| The front's kept copies, `front-cache` | the api; a copy of its last answers (D-282) | thirty days unread, 256 MiB at most | dropped by design; refilled by the next visitor or warm |

---

## Backup and restore

Host tools, standard library only (D-115). They reach the database through `compose exec db`, so no password appears on the host's command line.

> **They address the compose project named in the compose file, `meridian`.** A second stack on the same host, started with `-p <name>`, is reached only with `--project-name <name>`. Without it, both tools act on `meridian`.

### Back up

```bash
python deploy/tools/backup.py --out backups/meridian-$(date -u +%F).dump
```

- **What it writes:** the dump, and beside it `<dump>.manifest.json` with the sha256, TimescaleDB version, migration revision, time, and every table's row count. The rows are counted in the same snapshot the dump is taken from, so they are exact however much is written meanwhile (D-286).
- **While it runs:** the API keeps running.
- **Existing files:** it never replaces one.
- **If interrupted:** it leaves only `<dump>.partial`.
- **Harmless warning:** `pg_dump` warns about circular foreign keys on `continuous_agg`. That is TimescaleDB's own catalogue, and it does not affect a full dump.

**A dump is a secret.** It holds every station's token hash and every invite. `backups/` and `*.dump` are gitignored; keep them off shared drives.

**A dump is not the whole deployment.** It takes nothing from the ingest raw store, which holds external artefacts exactly as they were retrieved and cannot be recreated without going back to a source that may no longer serve them (D-141). `backup.py` names that path on every run; copying it is § External archive ingest above. Nor does it take the dataset snapshots (D-144); § Dataset snapshots above. Nor the products stations have sent, which are files on the `products` volume, named by hash (D-392). A station keeps its own copy only until its store's cap evicts it, so copy the volume on the dump's schedule if those products matter: `docker run --rm -v meridian_products:/p:ro -v "$PWD/backups:/out" alpine tar -C /p -czf /out/products-$(date -u +%F).tgz .`

### Restore

```bash
python deploy/tools/restore.py backups/meridian-2026-09-14.dump
```

**This replaces the deployment's database.** Everything written since the backup is lost. It asks you to type `restore`, unless `--yes` is given.

It refuses before changing anything when:
- the manifest is missing;
- the dump's sha256 differs from the manifest's;
- the database image would install a different TimescaleDB version than the dump came from.

It then:
1. stops `api` and `jobs`;
2. recreates the database;
3. runs TimescaleDB's pre-restore step, `pg_restore`, then the post-restore step;
4. counts every table and compares with the manifest (D-286). A table holding other rows is named and the restore stops. A manifest from before row counts restores, and says its rows were not checked;
5. runs `migrate`, so a dump from an older release reaches this code's head and the roles' grants, which `pg_restore --no-acl` left out, are applied again (D-207);
6. starts whichever of `api` and `jobs` was running, and waits for `/healthz`.

If a step after the database is dropped fails, `api` and `jobs` stay stopped on purpose. Fix the cause and run the restore again.

Afterwards, check with `compose exec api meridian db status`.

### Every night, automatically

`deploy/systemd/` holds two timers for the host that runs the stack (D-209):

| Unit | When | Does |
|---|---|---|
| `meridian-backup.timer` | nightly, 02:47 | `scheduled_backup.py`: a dump named for its UTC time, checked against its manifest, then retention |
| `meridian-restore-drill.timer` | Sundays, 03:47 | `restore_drill.py --latest backups`: the newest dump restored into a scratch database and checked |

Install them once. Edit `WorkingDirectory` to the checkout's path and `User` to the account that runs `docker compose` in both `.service` files, then:

```bash
sudo cp deploy/systemd/meridian-* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now meridian-backup.timer meridian-restore-drill.timer
systemctl list-timers 'meridian-*'
```

**Retention** keeps every dump from the last 7 days, the newest of each of the last 4 weeks, and the newest of each of the last 6 months: 17 at most. The newest is never deleted. A dump you took by hand under another name, such as `backups/meridian-before-upgrade.dump`, is never deleted either. Change the policy with `--keep-daily`, `--keep-weekly` and `--keep-monthly` in the service's `ExecStart`.

**Copy `backups/` off the host.** A dump on the disk that holds the database does not survive that disk. The timers do not do this for you:

```bash
rsync -a --chmod=F600 backups/ you@elsewhere:meridian-backups/
```

### The restore drill

```bash
python deploy/tools/restore_drill.py --latest backups       # or a named dump
```

It restores into `meridian_restore_drill` beside the live database, never into it, checks the migration and reads every table, prints each table's row count, and drops the scratch database whatever happened. It needs free disk for one more copy of the database while it runs. Exit 0 means the dump would restore. **When it fails:** `journalctl -u meridian-restore-drill` says which step; a checksum failure means the file changed after it was written, so take a fresh backup now and check the disk.

CI also performs the full round trip, back up, restore and compare row counts, on every pull request, and `tests/integration/test_restore_drill.py` runs the drill against the test database.

### Restoring on another machine

The dump and its manifest are all it takes; the machine need never have seen the database (D-286). CI's `restore-elsewhere` job does exactly this on a second runner, on every pull request.

```bash
cp deploy/.env.example deploy/.env          # then set the secrets, § Rotating secrets
docker compose -f deploy/docker-compose.yml pull        # or build
docker compose -f deploy/docker-compose.yml up -d --wait db
python deploy/tools/restore.py backups/meridian-2026-10-03T0247Z.dump
docker compose -f deploy/docker-compose.yml up -d
```

Look for `N rows in M tables, as backed up` in the restore's output. Then read § After a restore: stations registered or rotated since the dump need a fresh invite, and the token pepper must be the one the dump's hashes were made with, or every station's token is refused.

---

## Independence drills

`EVALUATION.md` §12's two drills, each run as a test on every pull request and runnable against a deployment. **Run both before the demonstration, and after any change to how the tiers are deployed.** Neither needs a cloud host (D-130).

### The station receives with the platform unreachable (§12.1)

**As a test:** `tests/msp_conformance/test_independence_drill.py` blackholes the route across a whole pass, at ten alignments, and checks both capture edges are met within a second and the platform ends with exactly one observation (D-285).

**On station 001**, with a pass scheduled and held (`held.json` names it):

1. Five minutes before the pass, break the route: `compose stop tunnel` on the platform's host, or pull the station's network.
2. Leave it broken until after the pass ends. The station's log shows `heartbeat could not reach the platform` and the capture starting and stopping on its window.
3. Restore the route. The next heartbeat is followed by the report.

**It passed if** the capture folder's manifest shows the recording covering the whole window, `outbox/` held the report during the outage and is empty afterwards, and the platform holds one observation for the assignment, at revision 1:

```bash
compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
  "select revision, observation_id from observations where assignment_id = '"'"'as_…'"'"'"'
```

### The dashboard serves its last snapshot (§12.2)

```bash
python deploy/tools/front_drill.py          # add the compose options the stack was started with
```

It stops the api for about a minute, and starts it again whatever happens. Stations keep receiving and queue their reports meanwhile. It prints `passed`, or each view that failed and why:

| It says | It means |
|---|---|
| `the page errors: no copy was served` | the front kept no copy of a view it should have: is `front-warm` running, and is the tunnel's origin the front? |
| `a copy served without saying it is one` | a stale figure would be shown as current: `deploy/front/snapshot.conf` no longer labels what it serves |
| `took over 5s: the page hangs` | the front waited on the dead api: its timeouts in `deploy/front/nginx.conf` |
| `still a copy after the api came back` | the front has not found the api again: `compose logs front` |
| `the drill could not start` | the api was not answering before the drill began; fix that first |

Then load the dashboard in a browser with the api stopped (`compose stop api`), once, by eye: each view carries a "Not live" line with the snapshot's time and age (D-284). `compose start api` afterwards.

---

## Failure recovery

What happens by itself when each part fails, what to do, and the test that proves the recovery works (D-211). A station's own state lives in its state directory: `credentials.json`, `registration_key`, `held.json`, `outbox/`, `captures/` and `products/`.

| Failure | What happens by itself | What to do | Proven by |
|---|---|---|---|
| **The database is lost or damaged** | The API answers 503 on `/healthz`; `DatabaseUnavailable` fires. Stations keep executing what they hold and queue their reports. | Restore the newest dump that passed the drill, below. | CI's backup-and-restore round trip; `test_restore_drill.py`; `test_backup_tools.py` |
| **A station lost `credentials.json`**, and kept `registration_key` | It stops and says so; it does not re-register on its own (D-024). | Within an hour of registering and before its first heartbeat, run `meridian-register` with the same invite again. Otherwise `meridian invite create --for-station <id>` and run `meridian-register` with that invite: same `station_id`, new token (D-034, D-391). | `test_psycopg_registry.py` recovery rows; `test_client_registration.py`; `test_a_revoked_station_is_readmitted_by_a_bound_invite` |
| **A station lost `registration_key` too** | Nothing can prove it is the same station. | `meridian station revoke --station-id <old>`, then register it with a fresh invite. Its history stays under the old id. | — by design; nothing may mint a token for a station without its key |
| **A damaged file in a station's state** | A damaged `credentials.json` or `held.json` stops the client rather than being read as empty; a damaged queued observation is moved to `outbox/failed/` and the rest still send (D-073). | Look at the file the log names. A damaged observation in `outbox/failed/` is lost; it is kept for inspection. | `test_credentials.py`, `test_held_assignments.py`, `test_observation_queue.py`, `test_capture_folder.py` |
| **An observation upload interrupted** | The report stays queued until acknowledged and is sent again. The platform keys it on the assignment, so a second copy of the same report is answered as the first was and stored once (D-015, D-071). | Nothing. | `test_a_lost_acknowledgement_does_not_produce_a_second_observation`; `test_an_identical_resubmission_returns_the_identical_acknowledgement` |
| **A migration fails** | The upgrade is one transaction, so the database stays at the revision it had; `migrate` exits non-zero and `api` and `jobs` do not start. | `compose logs migrate`. Run the previous image (`MERIDIAN_IMAGE=…:sha-<previous>`) while the migration is fixed, then `compose up -d`. | `test_failure_recovery.py`, with a revision that fails half way |
| **The jobs process dies mid-round** | Compose restarts it. Each task commits only when it finishes, so nothing half-written survives, and the next round schedules what the lost one would have. Assignments already delivered stand. | Nothing, unless `ScheduledTaskStalled` fires; then § Alerts. | `test_failure_recovery.py`, dying after the scheduler wrote; `test_jobs_rounds.py` |
| **The platform restarts during a pass, or the route to it goes dead** | The station keeps executing what it holds, on time: a request waiting on a dead route is cut off by the next capture edge (D-285). It records, queues the result, and sends it when the platform is back. Its heartbeats fail meanwhile, so it may read `stale` for a minute; a missing heartbeat is not a miss (rule 7). | Nothing. | `test_reception_continues_while_the_platform_is_unreachable`; `test_a_station_receives_holds_executes_and_survives_an_outage`; `test_a_station_restarted_before_delivery_still_delivers`; `test_a_pass_is_received_on_time_through_an_outage_and_stored_once` |

### After a restore

A restore returns the database to the moment of the dump. What happened after it is gone, and the network notices in three ways:

- **A station registered since the dump** is unknown. Its token is refused with 401 and it stops. Issue it a fresh invite; a bound invite cannot name a station the database does not have.
- **A station whose token was rotated since the dump** holds a token the restored database has never seen. It gets 401 and stops. Issue a bound invite, and it recovers onto the same `station_id` with its `registration_key`.
- **Reports for assignments issued since the dump** are refused as `unknown_assignment` and set aside in the station's `outbox/failed/`. The observations are lost to the record; the files remain.

Run the restore drill first if there is time, so you restore a dump that is known to restore.

---

## Fault drills, scale runs and the long run

Stage 21's tools. Every result they produce is **simulated** and is labelled so; `docs/SCALE-AND-FAULTS.md` holds the recorded ones. D-188 to D-198 say why each is built the way it is.

### Station faults

The simulator breaks its own stations, from its seed, under a named scenario, and writes every fault to a ledger in its state directory (`faults.jsonl`, or `--ledger PATH`):

```sh
python -m meridian_sim.station --scenario chaos --count 10 --ledger faults.jsonl
```

| Scenario | What breaks |
|---|---|
| `network`, `upload`, `restart`, `receiver`, `revoked` | Stage 10's five, one at a time |
| `heartbeat`, `partition`, `slow`, `drift`, `decoder`, `declines` | Stage 21's six, one at a time (D-188) |
| `faulty` | Stage 10's four recurring faults together |
| `chaos` | every recurring fault together; never a revoked token |

The ledger is ground truth and stays on the simulator's side: it is never sent over MSP and never stored in the database (D-189).

### Platform faults

`deploy/tools/chaos.py` breaks the platform from the host, as an operator would, and writes to the same ledger format (D-194):

```sh
python deploy/tools/chaos.py inject database_restart --ledger faults.jsonl
python deploy/tools/chaos.py inject scheduler_down --duration 300 --ledger faults.jsonl
python deploy/tools/chaos.py run --seed 4471 --hours 72 --ledger faults.jsonl --plan
```

`platform_restart` and `database_restart` restart the service; `scheduler_down` stops the jobs process and starts it again; `api_paused` pauses the API past a station's timeout. The mend always runs, even when the break failed. `--plan` prints a seeded schedule and does nothing.

### Judging a run

```sh
meridian reliability faults --ledger faults.jsonl [--prometheus http://prometheus:9090] [--json verdict.json]
```

For every fault in the ledger it prints each question, answered from what the platform stored:
- `held` — was the silence real?
- `detected` — offline within ninety seconds, or correctly never?
- `no_new_work` — was nothing decided for the station while it was offline?
- `replanned` — was its unbegun work revoked inside the outage?
- `no_false_miss` — is no confirmed miss one the station did not miss?
- `declines_honoured` — was every decline revoked?
- `recovered` — was the station heard again afterwards?
- `alerted` — when did `StationOffline` fire? Only with `--prometheus`.

A dash is a question that did not apply. It exits 1 if any check failed. Inside a container, whose filesystem is read-only, pipe the ledger in:

```sh
docker compose exec -T api meridian reliability faults --ledger - < faults.jsonl
```

**Keeping a run for a report** (D-240). Add `--publish` to seal what was judged:
- the ledger;
- the evidence the platform held about every fault;
- the verdicts, each check with the seconds it timed.

The run goes under `<datasets root>/faults/<hash12>` (`--root`, else `$MERIDIAN_DATASETS_ROOT`). Evidence read later can differ, because assignments are decided again and heartbeats age out of reach. So a figure that must be regenerable comes from the sealed run, never from judging the ledger a second time:

```sh
meridian reliability faults --ledger faults.jsonl --prometheus http://prometheus:9090 --publish
uv run meridian report build --snapshot <raw snapshot> --config <file> --seed 4471 \
  --faults data/datasets/faults/<hash12>
```

**When a check fails.** The detail names the assignments or instants.
- A `held` failure means the fault did not stop the station's heartbeats, which is a broken injection, not a broken platform.
- A `replanned` failure lists work a round left to a station that was offline. `meridian reliability explain` and `assignment_revocations` show what happened to it (D-196).
- A `no_false_miss` failure is a reliability figure counting a miss that did not happen, and is the one to look at first.

### Scale runs

The fleet's side and the platform's, side by side (D-197):

```sh
python deploy/tools/scale_probe.py --api http://127.0.0.1:8000 --jobs http://127.0.0.1:9464 \
    --seconds 360 --out probe-50.json &
python -m meridian_sim.station --count 50 --rounds 12 --scale-report sim-50.json
```

The probe needs `METRICS_TOKEN`. The jobs process's metrics are on `JOBS_METRICS_PORT`, inside the compose network unless published. `docs/SCALE-AND-FAULTS.md` has the whole procedure and the last results.

**Pass generation is the cost that grows** with stations × satellites: about 16 s per round at fifty stations and two satellites. Check it in the probe's `job_tasks` before adding satellites to the catalogue.

### The long run

`deploy/tools/long_run.py` runs the whole stack for hours. Stations run under `chaos`, platform faults come from `chaos.py`'s seeded plan, and the stack is sampled every `--sample-every-minutes` (fifteen by default). It then stops the stations' own faults, settles, judges, and **seals the run** (D-198, D-257):

```sh
python deploy/tools/long_run.py --hours 72 --seed 4471 --out runs/long-72h --up --stations 10
```

`--up` brings the stack up with the `sim` and `metrics` profiles. Run it under its own `--project-name`, with `API_PORT` and `GRAFANA_PORT` set, to keep it away from a stack already running. Pin `MERIDIAN_IMAGE` to a `sha-<commit>` tag, so the record names the software that ran (D-256). The acceptance run's own procedure is § The 72-hour acceptance run, below.

**A run starts fresh.** An `--out` that holds a run is refused, and so is a project whose simulator volume already holds a ledger. Either would be judged as part of this run. Use a new `--out` and `--project-name`, or `docker compose down -v`.

**What each sample reads:**
- every container's state, restart count and healthcheck;
- CPU and memory;
- the alerts firing;
- the upload queues;
- the database's size and Prometheus's;
- free space on Docker's data root;
- the host's free memory, swap and temperature;
- on a Raspberry Pi, whether it throttled.

**It fails, and exits 1, on any of these:**
- the host slept;
- an alert fired with no fault able to cause it. The grace after a fault is ten minutes, or the alert's own `for:` and five more;
- a platform fault outlasted an alert's `for:` and the alert never fired, such as `SchedulerUnavailable` for a five-minute `scheduler_down`;
- a container restarted on its own, or is not running, or is unhealthy after settling;
- observations still queued after settling. The stations' faults were stopped first, by restarting the simulator under `clean`, so what is queued is what the platform did not take;
- memory growing faster than `--memory-slope-bound` (4 MiB/h) over the run's second half, judged once that half holds eight samples;
- free disk under `--disk-floor-gib` (5 GiB);
- the host throttling;
- a failed verdict, or a run it could not seal.

**Sealed.** The tool's own judgement is written as `long_run.json`. Then `meridian reliability faults --publish --run-record long_run.json` runs in a one-off API container, judges every fault and seals the ledger, the evidence, the verdicts and that record under `--datasets` (default `data/datasets`) as one fault run. `report.json` names its hash, and `logs/compose.log` keeps every service's log. `meridian report build --faults <it>` counts it as the seventy-two hour run only if all of these hold:
- the record spans seventy-two hours;
- its judgement passed;
- every fault passes when judged again.

Otherwise the report says *too short* or *failed*, and why.

**When the tool stops early.** Under SIGTERM or SIGHUP it mends the fault it was injecting before it exits.
- `--resume`, with the same `--out` and compose options, carries the run on from `run.json`. It mends and closes any platform fault left open, and records the gap. **The run's clock stops for the gap** (D-414): what was due after the tool's last act is done after it, shifted by the gap, so the run still watches its full hours and ends that much later. It prints the new end. The report shows the gap and leaves it out of the run's length.
- `--judge-only` judges a finished run again from the `report.json` it kept before judging, for a judgement lost to anything but the run.

`--fault-gap-minutes` shortens the mean time between platform faults for a rehearsal: an hour is right for three days and too rare for two hours. On a laptop, keep the host awake with the lid closed and idle sleep inhibited, or the run fails as not unattended.

### The 72-hour acceptance run

Stage 24's last acceptance item: *the platform survives a 72-hour unattended simulation* (`docs/ACCEPTANCE.md`). It runs on a fresh arm64 cloud host of the class that runs the platform, by an operator, never from a test or a chat (D-400). `deploy/cloud/aws/README.md` § A host for the 72-hour run creates that host, deletes it afterwards, and copies the record off. Budget three days and a quarter, and a host doing nothing else. The steps below hold on any arm64 host, a Pi included. The cooling check applies only on a Pi, and skips elsewhere.

**1. Pin the software and check the host.** In the checkout at `/opt/meridian`, on the commit you mean to accept:

```sh
export MERIDIAN_IMAGE=ghcr.io/harshareddy-bathala/meridian:sha-$(git rev-parse --short=7 HEAD)
docker compose -f deploy/docker-compose.yml --profile sim --profile metrics pull
python3 deploy/tools/long_run.py --hours 72 --out runs/long-72h --preflight
```

The pre-flight starts nothing. It must print no `fail`:
- **architecture:** arm64;
- **database disk:** Docker's data root on the NVMe, looked for beneath an encrypted volume too;
- **clock:** synchronised by NTP. A Pi has no real-time clock, and a step mid-run reads as a host that slept;
- **free disk:** at least 20 GiB;
- **image:** pinned to a commit, and present;
- **compose:** 2.24.4 or later;
- **cooling:** not throttled and under 70 °C at idle;
- **metrics token:** `deploy/prometheus/metrics_token` readable by the Prometheus container, which runs as `nobody`. At mode 600 every scrape fails, and every platform alert fires for the whole run. Stage 24's first rehearsal found exactly that, so `chmod 644` it;
- **automatic upgrades:** off. On Ubuntu, `apt-daily.timer` and `apt-daily-upgrade.timer` disabled. The first cloud run lost its last hours when the daily upgrade's `needrestart` restarted the tool (D-414). A host without them skips;
- **fresh start:** an empty `--out`.

Fix what fails before starting. A run that fails on the host's account proves nothing about the platform.

**2. Start it so it outlives the session.** Use the deployment's own project name, so the nightly backup and the weekly restore drill run against it as they would in service:

```sh
loginctl enable-linger "$USER"         # once: user units survive logout
systemd-run --user --unit meridian-long-run --same-dir --collect \
  --setenv=MERIDIAN_IMAGE="$MERIDIAN_IMAGE" -p TimeoutStopSec=600 \
  systemd-inhibit --what=sleep:idle --who=meridian --why="72-hour run" \
  python3 deploy/tools/long_run.py --hours 72 --seed 4471 --out runs/long-72h \
    --up --stations 10
```

The user needs to be in the `docker` group. `systemd-inhibit` keeps an idle Pi from suspending, which a Pi rarely does anyway. If it refuses for want of a login session, drop it and the run is no less unattended.

**3. Watch it, do not touch it.**
- `journalctl --user -u meridian-long-run -f` shows the faults as they are injected.
- Grafana on `GRAFANA_PORT` shows the stack.
- `runs/long-72h/samples.json` grows every fifteen minutes.

Changing anything on the host, including the stack, during the run makes the run measure the change.

**4. If it stops early.**
- `systemctl --user stop meridian-long-run`, a lost session or a crash: the tool mends the fault it was injecting as it leaves.
- To carry on, start the same unit with the same arguments and `--resume` in place of `--up`. A failed transient unit keeps its name until it is cleared, so run `systemctl reset-failed meridian-long-run` first (with `--user` if it was a user unit). The gap is recorded, shown in the report, and added to the run's end.
- A host that rebooted resumes the same way. Its containers' restarts will be judged, as they should be. On a cloud host a reboot also clears the guest shutdown: re-arm it from the deadline written at setup, which the external schedule still holds (`deploy/cloud/aws/README.md` § A host for the 72-hour run):
  ```sh
  sudo shutdown -h +$(( ($(date -u -d "$(cat /etc/meridian-long-run-deadline)Z" +%s) - $(date +%s)) / 60 ))
  ```
- A run that finished but whose judgement failed for the tool's own reasons: `--judge-only` again from `runs/long-72h`.

**5. Afterwards.** The tool exits 0 only if the run passed and was sealed. `runs/long-72h/report.json` says why it did not, if it did not, and names the sealed fault run. Bring them to the machine that builds reports with a raw snapshot that covers the run. On a cloud host, the snapshot is exported before the host ends and travels in the same archive. Then build:

```sh
# from the cloud host's upload, already checked (deploy/cloud/aws/README.md), or by rsync from a Pi
cd long-run-<instance id>      # holds runs/long-72h, data/datasets/faults and the raw snapshot
uv run meridian report build --snapshot <raw snapshot> --config analysis/configs/evaluation.toml.example \
  --seed 4471 --faults data/datasets/faults/<hash12>
```

`report.md` then says *included*, with the hash, the hours, the architecture and the image. Add the run to `docs/SCALE-AND-FAULTS.md` § The long run, and in `docs/ACCEPTANCE.md` move the clause from `pending` to `run`, citing that section.

### Ground-truth faults

Stage 25's four faults change what a station *measures*, not whether it can reach the platform. They are the ground truth Stage 27's diagnosis and Stage 28's health watch will be scored against (D-253). Their effects are specified in `docs/SCALE-AND-FAULTS.md` § Ground-truth faults.

```sh
python -m meridian_sim.station --scenario sky --count 5 --silent-satellite norad:57166 --ledger faults.jsonl
```

| Scenario | What breaks |
|---|---|
| `degradation` | the receive chain loses signal at 1 to 8 dB a day from an onset |
| `obstruction` | a sector of sky below an elevation is blocked, and never declared in `horizon_mask` |
| `interference` | the noise floor rises in a sector for a few hours each day |
| `silent` | the named satellite stops transmitting, at every station, for a while |
| `sky` | all four together |
| `clock` | Stage 27's stepped clock: the station's clock is 15 to 25 minutes off for a while, so it records the wrong stretch of time (D-277, § A stepped clock) |

`clock` is kept out of `sky`, so `sky`'s seeds give the runs they always gave; it is a timing fault, not one in the sky. `silent` and `sky` need the satellite named, as the catalogue names it, with `--silent-satellite` or `SIMULATOR_SILENT_SATELLITE`. The simulator never sees the catalogue, and a run that names none is refused before any station registers.

The ledger records each fault with the parameters it was drawn with, and every pass it changed. None of it reaches MSP or the database (D-105). `meridian reliability faults` reads such a ledger without complaint, and answers each question with a dash, since none of these faults silences a station. Scoring them is Stage 27's job.

**The effects need the element set, and the site the station registered with.** The simulator computes where in its sky each pass is with Skyfield, the only simulator module allowed to (D-252). The development catalogue carries the frame interval, 0.113778 s, from which the platform computes frames expected (D-250). A deployment whose catalogue was loaded before migration 0026 gets the interval by running `meridian catalogue load` again, which fills an interval that is unknown and never replaces one that is set.

---

## Monitoring

### Where to look

| What | Where |
|---|---|
| Dashboard *Meridian platform* | Grafana, `http://<host>:3001`, folder *Meridian* |
| Firing alerts | the table at the bottom of that dashboard |
| Alertmanager's view, silences | `compose exec alertmanager amtool alert query --alertmanager.url=http://127.0.0.1:9093` |
| Prometheus targets | `compose exec prometheus wget -qO- http://127.0.0.1:9090/api/v1/targets` |
| Logs | `compose logs --since 30m <service>` — each service keeps three 10 MB files (D-114), and the platform's lines are redacted before they are written (D-204) |
| Raw metrics | `curl -H "Authorization: Bearer $METRICS_TOKEN" http://localhost:8000/metrics` |

Prometheus and Alertmanager are not published on the host. Grafana is, so its admin password must not be `change-me` on a network you share.

**`[redacted]` in a log line** is the platform removing a secret before writing it (D-204): a bearer token, a value whose field names it as a token, key, password, pepper or secret, a password inside a URL, or any secret it loaded at start-up. A malformed request's log line still names the field that failed and why.

**Reading the numbers:**
- **`simulated`:** every station series carries it. Measured and simulated stations are never summed into one figure.
- **API panels:** `meridian_http_*` comes from every API worker.
- **Pool panel:** reflects whichever worker answered the scrape.
- **Scheduling panels:** `meridian_job_*`, `meridian_passes_computed`, `meridian_scheduler_candidates`, `meridian_scheduler_runs_total{status}`, `meridian_scheduler_solver_seconds` and `meridian_scheduler_history_age_seconds` come from the jobs process alone. A rising `status="fallback"` count means the schedule is greedy's; the history age is how long the model's history has gone unrefreshed (D-170).
- **Element-set age (no Grafana panel yet):** `meridian_element_set_age_seconds{satellite_id}` is the time since the epoch of the set the next round propagates, read by the API at scrape time. A satellite with no set publishes nothing. `ElementSetsStale` fires at three days (D-321).
- **Reliability series (no Grafana panel yet):** `meridian_passes_classified` (by class, so confirmed misses and indeterminate satellites are two of its series) and `meridian_loss_budget_remaining_ratio`, read by the API from `pass_classifications` over the SLO window (D-186). A population with nothing classified yet publishes neither, rather than zeros that would mean "not measured" (D-086). Passes settle a day after their window, so a fresh deployment shows nothing here for its first day.

### Delivering alerts

By default every alert goes to a receiver that sends nothing. Alerts remain visible in Grafana and Alertmanager. To deliver them:

1. Copy `deploy/alertmanager/alertmanager.example.yml` to `deploy/alertmanager/alertmanager.local.yml`, and edit it.
2. Put a webhook URL in `deploy/alertmanager/webhook_url` and an SMTP password in `deploy/alertmanager/smtp_password`. All three files are gitignored.
3. Set `ALERTMANAGER_CONFIG_FILE=alertmanager.local.yml` in `deploy/.env`, then `compose --profile metrics up -d alertmanager`.

The rules are `deploy/prometheus/rules/meridian.yml`, and each one's tests are in `deploy/prometheus/tests/meridian.test.yml`. Change a rule and its test together.

### Datadog, instead of the metrics profile

A host may be monitored by Datadog rather than by the `metrics` profile (D-353). The cloud host is: Prometheus, Alertmanager and Grafana would take a fifth of its memory. Nothing depends on it. With Datadog unreachable or its key lapsed, the platform schedules, receives and reports exactly as before, and the Prometheus rules stay the reference.

1. **The key.** In Datadog, *Organization Settings → API Keys → New Key*, named after the host. Store it on the host, pasting at the prompt:
   ```bash
   python3 deploy/tools/rotate_secret.py set datadog_api_key
   ```
2. **The site and the host's name**, in `deploy/.env`: `DD_SITE` is the host of your Datadog address (`us5.datadoghq.com` for this project's organisation) and `DD_HOSTNAME` the name the host reports under.
3. **The Agent**, by adding `-f deploy/docker-compose.datadog.yml` to every compose command. It also labels the api and the jobs process so the Agent scrapes their `/metrics` with the scrape token, which recreates both once.
4. **The monitors**, from a machine with Datadog's CLI, [`pup`](https://docs.datadoghq.com/cli/), signed in with `pup auth login --site <DD_SITE>`:
   ```bash
   python deploy/tools/datadog_monitors.py                      # what would change
   DATADOG_NOTIFY="@you@example.org" python deploy/tools/datadog_monitors.py --apply
   ```
   `deploy/datadog/monitors.json` holds one monitor per Prometheus rule, and `tests/unit/test_datadog.py` keeps the two in step: change a rule and its monitor together. Recipients are never in the file; `DATADOG_NOTIFY` adds them as the monitors are sent. A monitor grouped by `simulated` emails them only for measured stations: the demonstration fleet's injected faults (D-330) are recorded in Datadog, as Prometheus records them, and email nobody.

**In Datadog**, every Meridian metric is `meridian.<name>`, a counter is `meridian.<name>.count`, and the `simulated` tag keeps measured and simulated apart as it does in Prometheus. Histogram buckets are not collected, so each metric costs one series per label set. The `ScheduledTask*` monitors are worded differently from their rules, because Datadog has no `time()`: *stalled* is a task's last-success time not moving for 15 minutes, and *never succeeded* is a task with no such time at all for 20.

**Some thresholds follow settings.** `ScheduledTaskStalled`'s 900 s is three rounds at the default interval, and the liveness thresholds follow the 30 s heartbeat. The rule files do not read `.env`, so changing `SCHEDULE_INTERVAL_S` or `HEARTBEAT_INTERVAL_S` means editing the numbers there too.

---

## Alerts

One section per alert: what it means, and the first thing to check. Each rule's `runbook` annotation links here.

### ApiUnavailable

**Critical.** Prometheus has not reached `api:8000/metrics` for a minute. Station alerts go quiet at the same time, because station counts come from the API's scrape.

1. `compose ps api`, then `compose logs --since 10m api`. A restart loop names its reason. A placeholder secret in public mode is refused at start-up with the variable's name.
2. **If the container is healthy,** compare `deploy/prometheus/metrics_token` with `METRICS_TOKEN`. A wrong token is answered with the same 404 as a wrong URL, so it reads as a target that is down (D-087).

### DatabaseUnavailable

**Critical.** The API is running but its scrape could not read the database. Heartbeats and observations are refused while this fires. Stations keep their reports queued and send them on recovery.

1. `compose ps db`, then `compose logs --since 10m db`.
2. Check free disk space on the host. The database and every container's logs share it.

### SchemaMigrationMismatch

**Critical.** The database is not at the migration this code expects. A migration that fails outright stops the API from starting and fires `ApiUnavailable` instead. This alert is the database that is up at another revision: restored from an older backup, or left behind by an image rolled back.

`compose exec api meridian db status` says which case it is:
- **Behind the code:** run `compose run --rm migrate`.
- **At a revision this code does not define:** a newer image migrated it. Run that image; migrating from this one cannot help.

### StationStale

**Warning.** A station has missed two heartbeats; its last one is over 60 s old. This is SC-5's detection signal. It fires with no delay and has been measured firing 59 s after a station was stopped.

1. The dashboard's station list shows which station, and whether it is simulated.
2. A station that recovers within a minute was a network blip. One that goes on to `StationOffline` is down.

### StationOffline

**Warning.** A station has sent no heartbeat for over 90 s.

1. Check the station's power and network, and the station client's logs on it.
2. **If the station is retired rather than broken,** withdraw its token with `meridian station revoke`. It still counts as offline, and this alert keeps firing: no command removes a station yet. Silence the alert in Alertmanager rather than leaving it firing unread.
3. **For a simulated station:** fault-injection scenarios take stations offline on purpose. Check `SIMULATOR_SCENARIO`.

### HeartbeatIngestionStopped

**Critical.** No heartbeat from any station has reached the platform for five minutes, while stations that have heartbeated before exist. One station down is `StationOffline`; every station at once points at the path between them and the platform.

1. `compose logs --since 10m tunnel`, and whether the tunnel service is healthy.
2. Run `python deploy/tools/verify_public_surface.py https://<hostname>` from outside the network.
3. Check the MSP error panel for a spike of one error code.

If every station was switched off on purpose, this is expected.

### ObservationsOverdue

**Warning.** Assignments are still held or in progress 45 minutes after their window ended, with no report. The overdue count starts 15 minutes after the window, and the alert waits 30 minutes more. This is not a miss, and nothing is classified from it (D-111).

1. Is the station online? An online station holding reports points at its upload path: check the client's logs and the MSP error panel.
2. An offline station reports when it returns; its outbox survives restarts.

### SchedulerUnavailable

**Critical.** Prometheus has not reached the jobs process for a minute, so nothing is being scheduled.

1. `compose ps jobs`, then `compose logs --since 10m jobs`.
2. It refuses to start on an invalid `SCHEDULE_INTERVAL_S`, `SCHEDULE_HORIZON_S` or `API_LOG_LEVEL`, and the log says which.
3. A token mismatch reads as down here too; see `ApiUnavailable`.

### ScheduledTaskStalled

**Critical** for every task but `profiles` and `diagnosis`, which are **warnings**. A task (`task` label: `pass_generation`, `schedule`, `profiles`, `expiry_sweep`, `reliability`, `verdicts` or `diagnosis`) has not completed in over 15 minutes, which is three rounds at the default interval. One failed round is logged and retried; three in a row is a problem.

1. `compose logs --since 30m jobs`. Each failed round logs `<task> failed; the next round will try again` with the exception.
2. The *Task failures per hour* panel shows whether it fails every round or only some.
3. Scheduling keeps working from stored passes while `pass_generation` fails, until the horizon runs out.

### ScheduledTaskNeverSucceeded

**Critical** for every task but `profiles` and `diagnosis`, which are **warnings**. The jobs process has been up for 15 minutes and the named task has not completed once. After a restart there is no earlier success to measure a stall from, so this alert covers that case.

The first checks are the same as `ScheduledTaskStalled`. A failure on every round from start-up usually means a database the jobs process cannot reach, or one at a migration it does not expect (`meridian db status`).

An empty catalogue is not a failure: rounds complete with zero passes, and `meridian_passes_computed` reads 0. Nor is having no labelled dataset: `profiles` completes having written only the declared masks. A `profiles` task that fails every round usually means a newest dataset that no longer matches its manifest; `uv run meridian snapshot verify <dir>` says which.

A failing `reliability` task stops new passes being classified, and so freezes every reliability figure where it was. It reads the file `MERIDIAN_RELIABILITY_CONFIG` names, and refuses to start on one it cannot obey; the log says which setting.

A failing `diagnosis` task leaves losses undiagnosed and receiving untouched. `meridian diagnosis run` shows the error at a prompt.

### LossBudgetThresholdReached

**Warning.** Less than a quarter of a population's loss budget is left, and has been for an hour. SC-4's capture target of 90% allows a tenth of the passes a station could have captured to be lost inside the 30-day window (D-185), and three quarters of that is gone. The `simulated` label says which population; the two are never pooled.

A lost pass is not the same as a miss. Every debit carries its reason, and only `confirmed_miss` means the station was confirmed listening and heard nothing (CLAUDE.md rule 7).

1. `meridian reliability report` prints the budget, its debits by reason, and each station's share. The reason says where to look:
   - `station_unavailable`: the station was off or not heartbeating during its passes. Check `StationOffline`'s history and the host.
   - `station_not_confirmed_listening`: it heartbeated but never confirmed it was tuned to the pass. Check its client log and its declared capabilities.
   - `assignment_declined`: it was up and did not take the work. Check the client's queue and clock.
   - `signal_no_decode` or `confirmed_miss`: it listened. The receive chain, the antenna or the decoder is the suspect.
2. `meridian reliability explain <assignment id>` prints one debit's evidence: the assignment's state, the report, the heartbeats and the registry's listening answer.
3. Nothing is retried. A lost pass stays lost, and the budget recovers only as the window moves past it.

### ReceiveChainDegrading

**Warning.** A station's receive chain (antenna, cable, LNA) is hearing less than it usually does, across elevations, over its last few passes: at least 3 dB short across two of its last three judged receptions, in at least two elevation bins (D-294). Nothing has been lost yet; the warning exists to come before that. The `simulated` label says which population; a simulated fleet's warning is the simulator's injected degradation, never a fault of ours.

1. `meridian watch warnings <station id>` prints the station's warnings: when each was raised, how far short, at which elevations, and the baseline it was judged against. The dashboard's station page says the same in a sentence.
2. Look at the chain, in this order: the LNA's power (a bias-tee switched off, a supply gone), the cable and its connectors (water, a loose N-type), then the antenna itself. A loss at every elevation is the chain; a loss at one elevation in one direction is an obstruction, which loss diagnosis names instead.
3. Check that the station's gain did not change. The baseline compares SNR, and a lower gain setting reads as a weaker chain.
4. The warning clears on its own once the chain's last three receptions are back within 1.5 dB of its baseline. It is never deleted: a false alarm stays a row, because SC-9's false-alarm rate is counted from them (D-292). The chain is not retrained while a warning is open, so a fault is never learned as normal (D-293).

### ReportDeliveryFailing

**Warning.** Owner reports are not reaching anyone. For an hour, a report has been retried, or has waited with no attempt at all, or one was given up on in the last six hours (D-305). Nothing else is affected: a report is a notification, and scheduling, reception and every stored result go on without it (D-304). The `simulated` label says which population. A simulated report only ever goes to the sink.

1. `meridian notify list` prints recent reports, each with its state, its attempts and its last error class. The error is a short code such as `timeout`, `smtp_auth` or `refused`, never the server's own words.
2. A report waiting with no attempt means the `notifications` service is not running: `docker compose ps notifications`, then its logs.
3. `smtp_auth` or `http_4xx`: the channel's secret is wrong or expired. Replace the file in `deploy/secrets/` and restart the service. `timeout` or `refused`: the mail server or Telegram is unreachable from the host.
4. `meridian notify test --channel <channel> --station <id>` sends one fixed message, which shows whether a channel works before the next real report.

### ElementSetsStale

**Warning.** The element set the next round propagates for one satellite is more than three days past its epoch, so its predicted acquisition times are drifting by minutes (D-321). Scheduling carries on from that set; nothing stops, it only gets less accurate. CelesTrak publishes every two hours and `meridian-ingest follow` asks every six, so this is about a dozen missed fetches.

1. On the ingest machine, `ls <raw root>/celestrak_gp/` lists every retrieval, each directory named by when it was fetched (D-141). If the newest is old, `follow` is not running: start it. `meridian-ingest fetch --source celestrak_gp`, then `load`, refreshes by hand.
2. A 403 from CelesTrak means a second download of one update, or an address CelesTrak has blocked after too many errors. Do not retry in a loop: its usage policy asks a program to stop on any non-200 and tell a person (`https://celestrak.org/usage-policy.php`).
3. If the load reports the sets as *for satellites the catalogue does not track*, the group fetched does not hold this satellite. Add its number to `[sources.celestrak_gp] catalog_numbers`.
4. **Offline on purpose,** for a demonstration with no network: the alert is the honest state of the predictions. Refresh `data/catalogue/live.json` (`meridian catalogue export`) on a connected machine just before going offline, and load it.

### Reliability figures

`meridian reliability report` prints each figure as a count over a count, with its 95% interval, for measured and simulated stations apart:
- pass capture rate (SC-4);
- confirmed miss rate;
- station availability;
- assignment completion and execution rates;
- report delay;
- the loss budget.

Each target is marked as SC-4's, SC-5's, or proposed (D-184). `GET /api/v1/reliability` serves the same report.

`meridian snapshot reliability <dataset>` counts the same figures from an evaluation dataset. It cannot give availability or report delay, and says why rather than printing a number.

The settings are `deploy/reliability.toml.example`. Point `MERIDIAN_RELIABILITY_CONFIG` at a copy to change them, for the jobs service and the API alike: the API finds the classifications the jobs service wrote by the hash of the `[classification]` table.
