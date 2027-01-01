# Complete software implementation roadmap

This plan covers the complete software system, including items currently marked as Phase 2, Phase 3, deferred, or absent. It excludes:

- firmware;
- antennas, rotators, SDR wiring, and physical construction;
- RF hardware calibration;
- physical deployment work.

The station client software, receiver/decoder interfaces, simulator, platform, dashboard, data analysis, and deployment automation remain included.

---

# Guiding implementation strategy

Build Meridian in **vertical, demonstrable increments**:

1. Make the database and CI reliable.
2. Implement one protocol operation end to end.
3. Add orbit and pass generation.
4. Deliver assignments through MSP.
5. Accept observations.
6. Make one simulated station visible publicly.
7. Add prediction and optimized scheduling.
8. Add reliability and failure handling.
9. Add reproducible evaluation and reporting.
10. Harden the complete system.

Do not start prediction, optimization, or reliability until the operational data path works:

```mermaid
flowchart TD
    A[Schema and store] --> B[Registry and MSP]
    B --> C[Orbit and pass generation]
    C --> D[Baseline scheduling]
    D --> E[Station client]
    E --> F[Simulator]
    F --> G[Observation history]
    G --> H[Prediction]
    H --> I[Optimized scheduler]
    I --> J[Reliability]
    J --> K[Evaluation and reports]
```

---

# Where the build has got to

*Snapshot taken 2027-01-01. The stages below are written as instructions and stay in that tense once built, so this is the one place that says which of them are behind you. If this note looks old, trust `git log` over it.*

**Stages 36 to 41 were added on 2026-11-07, after every earlier stage was built**: the platform in a cloud, monitored (36); the dashboard for readers who own no station (37); open imagery, placed and explained (38); the station owner's page (39); a real station joining (40); and first light and completion (41).

**The dashboard and site redesign is under way, beside the stages** (2027-01-01). It adds no stage and no migration. Parts 1 to 4 are built: grouped navigation (D-407), the map's engine and its Earth (D-408), the Live globe with one theme across the site and the dashboard (D-409), and the live stream with each satellite's height and the Sun's position (D-410, D-411). Two parts remain: the other maps, after which Leaflet goes (D-412), and the site (D-413).
- **Owed, not done:** trying the live stream through the public tunnel, which needs the cloud host updated.

**Stage 39's software is built** (2026-12-15). Its decisions are D-381 through D-385, and D-107 is settled as option (c). `docs/OPERATIONS.md` § Station owners is its runbook, and its migration is 0033. Stage 40 is next.
- **The completion gate passes, on a local platform serving the built dashboard.** *An owner signs in with a key, sees their station in full and their reports, declares a maintenance window that changes the next schedule, and nothing about them is stored but the key's hash.*
  - A key printed once by `meridian owner-key create` signed in. The page showed the position as registered, 12.971234, 77.591234, where the public record says 13.0, 77.6.
  - A declared window left its passes undecided and took back held work. Withdrawing it gave the passes back to the next round (`test_schedule_run.py`).
  - The owner tables hold a key hash, a session hash and window times. No column could hold a name or an address.
  - The sign-in flow in Chromium raised no content-security-policy violation, and the page's script could not see the cookie.
- **Owed, not done:** the receive chain's full warning history, and received images, which arrive with Stage 40's product transfer.

**Stage 38's software is built** (2026-12-15). Its decisions are D-371 through D-379, `docs/OPERATIONS.md` § Imagery is its runbook, and it added no migration. Stage 39 is next. Its range starts at D-381, because D-380 went to a dependency fix.
- **The completion gate passes, run live on a stack built from this branch.** *For a published area, a scene fetched live from each source is shown with latitude and longitude marked, every marker explained and cited, a caption that regenerates, and downloads that open at the right place in a GIS tool; with every source unreachable, the page serves what was last published and says how old it is.*
  - Bengaluru urban has a scene from all three sources. Bandipur forest and Mandya farmland have Landsat and the daily view. No Sentinel-2 pass covered either of them, and D-379 says why.
  - Every GeoTIFF and world file reads back to its area's box. A second live refresh reproduced all seven scenes to the byte.
  - `deploy/tools/imagery_check.py`: 248 of 248 checks in a browser, with axe WCAG 2.2 AA in both themes at 360 and 1280 px.
  - With every source unreachable, the refresh changed nothing, and the gallery said how old each scene was.
- **Owed, not done:**
  - publishing the three areas and turning on `ingest-imagery` on the cloud host (D-379), which needs the host's operator;
  - a command that removes a scene from the index once its area is taken down. The api already hides such scenes.
- **Known limit:** an area a Sentinel-2 swath does not cover has no 10 m scene. Landsat's 30 m scene stands in.

**Stage 37's software is built** (2026-11-14). Its decisions are D-360 through D-370, D-370 taking the first of Stage 38's range, which now starts at D-371. `docs/OPERATIONS.md` § Publishing areas, § Publishing the success criteria, § Putting one on the data page and § Giving the station planner a model are its runbook, and it added no migration.
- **The completion gate passes, rehearsed on the demonstration stack.** *A reader with no station, in a browser, finds what is happening now, every pass's result, an area's changes, a plain report and a downloadable dataset, each on its own page, each labelled simulated or measured, and each served as a stale copy with the api stopped.*
  - `demo_rehearsal.py`, extended to every view, the planner and a 360 px screen: 52 checks passed and none failed, through the front of a stack built from this branch. With the api stopped, all six of the gate's pages were served as copies marked Not live, and each was live again once the api was back. The planner said no copy was kept.
  - The area shown was a stand-in summary. The dataset was a real public cut of the simulated fleet. Production publishes no area yet: that is the team's switch (D-366).
- **Ten pages, each on its own route:** Live (the new first page), Stations, Schedule, Results, Areas, Changes, Reports, Data, Plan and the kiosk. Every page names the way in a reader wants.
- **WCAG 2.2 AA on every view**, measured with axe-core 4.10.3 in both themes at 360 and 1280 px, with an area published. The first run found two failures, both fixed: the maps hid their own controls behind `role="img"`, and a table frame that scrolls sideways could not be reached by keyboard.
- **The site links to the live pages:** `/data/` to Results and Data, `/areas/` to Areas, with its status now that D-326 is accepted, and `/stations/` to the planner.
- **Found on the way, fixed:**
  - the restore drill needed client tools at the server's major version;
  - an evidence package kept a station's exact pass geometry, so only its public cut is published (D-369);
  - a 48-hour pass search took 3.6 s a satellite, now 0.31 s, with every pass unchanged (D-370);
  - the front would have kept every planner answer, and the access log would have recorded every place asked about (D-370);
  - a running front does not pick up a changed `nginx.conf` until it is recreated. The runbook now says so.
- **Owed, not done:**
  - deploying this to the cloud host: recreate the front, as the runbook says, so it stops keeping planner answers;
  - a configuration A model for `PLAN_MODEL`, fitted on measured or archive receptions. Until one is published, each pass is listed without a yield, and says why.
- **Known limits:**
  - the planner's yield is configuration A's, a typical station of the network, not a roof's own horizon and interference;
  - `test_ground_truth_gate.py` failed twice locally while this stage was built and could not be reproduced: nine passes since, on this branch and on the commit before it, and green in CI.

**Stage 36's software is built and running** (2026-11-07). Its decisions are D-352 and D-353, `deploy/cloud/aws/README.md` and `docs/OPERATIONS.md` § Ingest as a container and § Datadog, instead of the metrics profile are its runbook, and it added no migration. Stage 37 is next.
- **The completion gate passes, on the cloud host.** *The public hostname serves the dashboard from the cloud host through the tunnel alone; `verify_public_surface.py` passes against it with the edge's rate limit; the front drill shows every view as Not live with the api stopped; a restore drill passes on the host; stopping the api fires a monitor.*
  - `verify_public_surface.py https://dash.meridian.org.in --burst 300`: all five checks passed, 250 of 300 refused at the edge and none by the platform. No script was injected, and the policy and HSTS reached the browser.
  - The front drill passed with 364 views for 50 stations. Each was served from its copy in 2.0 s, labelled and dated, and from the api again once it was back. `ApiUnavailable` fired two minutes into the stop and cleared after it.
  - The restore drill runs weekly from the host's timer, after the nightly backup; the first is 2026-11-08.
- **The host** (D-129): AWS EC2 `t4g.small` in `ap-south-1`, created from `cloud-init.yaml` and the runbook's commands. It has no inbound rule, and its shell is Session Manager. The 50-station demonstration fleet runs on live element sets, which clears Stage 35's owed trial.
- **Ingest in its own image and file** (D-352). The first live fetch of seven sources is recorded in the runbook. SatNOGS stays off until D-322 is accepted.
- **Datadog, mirroring the Prometheus rules** (D-353): 23 monitors for 22 rules, held in step by a test. The Agent is hardened like every service, and only measured stations' alerts email anyone.
- **Offsite copies:** the nightly dumps and the ingest raw store go to a versioned bucket the host may write and never read or delete.
- **Found on the way, fixed:**
  - the retriever refused every gzip-compressed answer, CelesTrak's first among them, by holding `Content-Length` against the unpacked body;
  - the ingest build could not read `ATTRIBUTION.md`;
  - Docker created `data/` as root;
  - the runbook's catalogue export used `compose cp`, which cannot read a tmpfs;
  - grouping a health monitor by every tag would have left a silent group after each restart.
- **Owed, not done:**
  - the weekly copy of the backups on the station tier, once the Pi runs as station 001;
  - the team's acceptance of D-135's cloud half as recorded here.
- **Known limits:**
  - the host has 2 GB, enough with 4 GB of swap for now, and moves to `t4g.medium` when the station hardware arrives;
  - the account's free plan ends on 2027-02-28, so the platform moves by backup and restore before then;
  - in an outage each request waits the front's 2 s connect timeout, so the front drill takes about fourteen minutes at fifty stations.

**Stage 35's software is built** (2026-11-02), after Stage 34 merged. Its decisions are D-330 through D-335, `docs/OPERATIONS.md` § The demonstration and § The network's public views are its runbook, `docs/SCALE-AND-FAULTS.md` § The demonstration fleet records its trials, and it added no migration.
- **The completion gate passes, in two halves** (D-335). *A rehearsal against the `demo` profile steps through `PROJECT.md` §13's software steps.*
  - **The platform's**, `tests/integration/test_demo_rehearsal.py`, on every build: the `demo` fleet flown and settled; the fleet visible and simulated; a pass explained with its orbit; every loss diagnosed with every cause tested; a report that regenerates; every result simulated.
  - **The browser's**, `deploy/tools/demo_rehearsal.py`, by hand against a live stack: 24 checks passed. Every view rendered under the real policy with no violation, the probe was shown to catch one, and with the api stopped every view said *Not live*.
- **A demonstration fleet** (D-330): fifty stations, a fifth of them with one fault each, from the station's seed alone; the pinned fault specification untouched (D-270).
- **Losses settle in an hour on the demonstration** (D-333), because its scenario injects nothing that queues a report. The first trial, under the default day, showed no loss at all. Warnings are not brought forward: a cold fleet has no baseline to warn against (D-293), and the view says so.
- **Six public reads** (D-331, D-332): losses with every cause tested and a reviewed set of findings; the network's warnings; a station's schedule with each decision's orbit; the latest round, its gain over a baseline *not measured* live; credited conditions; and a sealed model run's summary.
- **Four dashboard views and a kiosk** (D-334), every simulated figure badged and every absence said in words, warmed through the front.
- **Found on the way, fixed:**
  - compose never passed `MERIDIAN_RELIABILITY_CONFIG` to the api or the jobs service, though `OPERATIONS.md` said to set it for both (D-333);
  - two integration tests read SQL `now()`, the start of a transaction an earlier test can leave open, against the wall clock. Both are fixed; others in the suite still do, unflaked so far.
- **Offline from cold, with Wi-Fi off:** the demo profile came up in 23 s from images already on the machine, and the dashboard loaded (`docs/SCALE-AND-FAULTS.md` § The demonstration fleet).
- **Owed, not done:**
  - a demonstration trial on `meridian catalogue export`'s live element sets. The two trials flew the development catalogue, 83 days old, and the schedule view says so beside every pass.
- **Known limits:**
  - a silence shorter than D-276's ±45 minutes can be left *undetermined* when a pass after it hears the satellite. The second trial met it twice;
  - two hours settle only the first hour's passes, so a fault's own losses seldom reach the losses view in that time.

**Stage 34's software is built** (2026-11-02), beside Stage 35. Its decisions are D-320 through D-326, its migration is `0032`, and `docs/OPERATIONS.md` § Element sets and the archive, and every source live, § The real-data model run, from the SatNOGS archive, and § Publishing areas are its runbook. External data had only ever reached Meridian as fixtures; now it can arrive for real.
- **The completion gate passes.** *External data reaches every module that reads it, through `meridian-ingest` alone and labelled with its source, and the platform keeps scheduling from what it last stored when every source is unreachable.* `tests/integration/test_external_data_flow.py` loads `deploy/catalogue/meteor.json`, then a CelesTrak fetch through the raw store, and generates passes on the real propagator. It asserts:
  - every pass names a fetched set and its artefact;
  - a culmination matches the simulator's own propagation of the same lines to 0.01°;
  - with every socket refused, a later day still generates, and the age the scrape reports grows;
  - nothing live imports `meridian_ingest` or reads an archive table.
- **Element sets are an ingest product** (D-320): CelesTrak's GP sets for satellites the catalogue tracks, traced to their artefact; the platform still loads only from a file.
- **An offline catalogue and a published age** (D-321): `meridian catalogue export`, `meridian_element_set_age_seconds` and `ElementSetsStale`; `meteor.json`, its LRPT frequency recorded as unverified.
- **SatNOGS Network's archive, under D-322's narrowing of D-053**, for training and evaluation only (D-323): one six-hour window per request, a full page refused, the network's rating kept verbatim.
- **An impossible published value is a named gap** (D-324).
- **Carried element sets and the model summary** (D-325): the set each archived observation was scheduled with computes the archive's denominator and nothing live; `meridian report summary` writes `model-summary-1` for the dashboard (D-332).
- **Areas, built and closed** (D-326, proposed): `meridian regions summary` and `GET /api/v1/areas`, served only once the team accepts D-326 and sets `AREAS_PUBLISHED`.
- **Owed, not done:**
  - **the first live fetch of each source**, by hand on the ingest machine, recorded in the runbook's table;
  - **the real-data model run**, once the SatNOGS backfill is loaded;
  - the team's acceptance of D-322 and D-326;
  - the LRPT frequency confirmed on station 001.
- **Known limits:**
  - only configuration A can be fitted on an archive: its passes carry an elevation and nothing else we compute (D-156);
  - SatNOGS's endpoint is undocumented beyond its browsable page, so its adapter relies on what its answers showed.

**Stage 30's software is built** (2026-10-29). Its decisions are D-310 through D-316, `docs/OPERATIONS.md` § The evidence dataset is its runbook, and it has no migration. **With it, every stage of the roadmap's software is built.** What remains is Stage 24's seventy-two hour run on the Pi, the one acceptance clause still pending.
- **The completion gate passes, across two machines.** *SC-10: regenerating the package from the same snapshot, configuration and seed, on a machine other than the one that produced it, gives the identical content hash.*
  - `tests/integration/test_evidence_gate.py` flies Stage 27's pinned faulted fleet, exports a raw snapshot of its database and builds a package. It asserts the package holds the fleet's receptions and their diagnoses, that building it again is byte-identical, and that `meridian dataset verify` says so; in CI it hands both to an artifact.
  - `ci.yml › evidence-elsewhere` rebuilds the package on a fresh runner, inside the platform image in a container with no network, to the hash its manifest recorded, and refuses a copy with one row changed.
- **One row per held reception** (D-310): the current observation and its lineage, every verdict and diagnosis with its method, products by hash, provenance. No coordinates, names, notes, product locations or element-set lines.
- **Measured and simulated apart, simulated only by name** (D-311).
- **A pure function, sealed** (D-312): kind `evidence_dataset`, canonical rows in key order, the configuration's bytes, a datasheet and a licence rendered from its own facts; the environment unhashed; the seed recorded and drawing nothing.
- **CC BY 4.0** (D-313), which settles D-136 for this package: it republishes no ingested source's records.
- **No `dataset_exports` table** (D-314): the manifest is the record, and Stage 15's module was already the one implementation.
- **Found on the way, fixed** (D-316): SC-9's tool stopped on its first clean fleet, whose fault ledger the simulator never creates.
- **Owed, not done:**
  - the first measured package, once station 001 has receptions;
  - SC-9's three clean fleets, about four to six hours by hand;
  - the team's confirmation of CC BY 4.0 and of SC-10's target.

**Stage 29's software is built** (2026-10-28). Its decisions are D-300 through D-307, `docs/OPERATIONS.md` § Owner reports is its runbook, and its migration is `0031`. Stage 30 was next.
- **The completion gate passes.** *In a rehearsal of the demonstration, a decoded pass and a diagnosed loss each produce a delivered report whose text regenerates to its recorded content hash.* `tests/integration/test_report_gate.py` flies Stage 27's pinned faulted fleet, classifies and diagnoses it, then queues and sends every report to the sink. It asserts:
  - a decoded pass and a diagnosed loss each delivered a report;
  - each delivered file hashes to its recorded content hash, and `meridian notify regenerate` says so from the database alone;
  - a changed hash is caught, the positive control;
  - every report is simulated, says so first, and went to the sink only; queuing and sending again do nothing.
- **Team-operated stations only** (D-300, D-107 option b). `notifications.toml` says which stations and which channel and holds no address; `deploy/secrets/recipients.toml` holds them, read by the sender alone.
- **Two tables** (D-301): a report written once, its attempts appended. The database refuses a simulated report anywhere but the sink.
- **A report names its rows** (D-302), and regenerating reads exactly those; two hashes, of the facts and of the text. The sender regenerates before it sends.
- **Versioned plain-text templates** (D-303), `pass-1` and `weekly-1`, each pinned to its hash; every sentence is in `wording.py`, and "undetermined" is said plainly.
- **Queued by the jobs service, sent by its own** (D-304): the `reports` task reads and writes the database alone; the `notifications` service holds every recipient and secret. Email, Telegram and the sink, from the standard library.
- **Backoff, at least once, errors as classes** (D-305), with `meridian_report_deliveries` and `ReportDeliveryFailing`.
- **Owed, not done:**
  - one real delivery by email or Telegram, once the team sets up the SMTP sender or the bot (`OPERATIONS.md` § Owner reports);
  - a real owner report from station 001, once it is registered;
  - D-107 itself, which decides whether reports ever reach anyone outside the team.
- **Known limits:** delivery is at least once, so a crash between sending and recording sends a report twice; regional alerts still record only (D-307).

**Stage 28's software is built** (2026-10-28). Its decisions are D-290 through D-296, `docs/OPERATIONS.md` § The receive-chain watch is its runbook, and its migration is `0030`. Stage 29 was next in order, then Stage 30.
- **The completion gate passes, in two halves.** *SC-9's detection delay, lead and false-alarm rate regenerate from seeded runs, and on an injected degradation a warning reaches the dashboard and the alerting before the degradation fails a reception.*
  - `tests/integration/test_watch_gate.py` flies one station of a pinned seed for two clean days and a day and a half degrading at 7.3 dB a day, through the harness SC-9's runs are made with. It asserts:
    - the warning comes before the first lost decode (here 14.6 h after onset, 19 h before it);
    - it shows open on the station's public read and in the scrape's gauge, labelled simulated;
    - nothing about the fault reaches any table, with a planted positive control.
  - `tests/unit/test_report_watch.py` builds SC-9 from sealed runs through `meridian report build --watches` and `verify`, with every socket refused.
- **A receive chain is a capability** (D-290): the one whose range holds the assignment's frequency. A reception two could have made belongs to neither.
- **A baseline is the chain's own signal by elevation** (D-291, D-293). It takes one vote per reception per 10° bin, trained over fourteen days and written once. It is never retrained while a warning is open, and losses Stage 27 put down to another cause are left out.
- **A warning is a persistent shortfall** (D-294): the median of the last three receptions 3 dB short across two elevations. It clears at 1.5 dB, is raised and cleared once, and is never deleted (D-292).
- **It reaches people four ways** (D-295): two scrape-time gauges and `ReceiveChainDegrading`, a Grafana row, `/api/v1/stations/{id}/receive-chain`, and a sentence on the dashboard's station page.
- **SC-9 from sealed simulated fleets** (D-296): `deploy/tools/watch_runs.py` flies each fleet clean first, then degraded or clean, and seals it. The report judges them in its eighth section, method `report-9`.
- **Found on the way, each fixed** (D-296): Stage 27's run harness could not migrate when run on its own, and held a whole fleet in one transaction that slowed every heartbeat more than the last.
- **Owed, not done:**
  - **SC-9's measured figure.** The configuration's six fleets take about twelve hours and are run by hand; a trial fleet of four stations warned every station before its first lost decode;
  - the team's confirmation of D-294's thresholds and SC-9's proposed targets;
  - the measured case on station 001 (`EVALUATION.md` §11.3), once it is built.
- **Known limits:**
  - a chain that degrades before its first baseline, or slowly enough that thirty days pass unwarned, has the loss trained in;
  - the simulated decode fails only after about 11 dB of loss, which is the simulator's margin, not a real chain's.

**Stage 27's software is built** (2026-10-02), **before D-105's review of the fault specification** (D-270). The specification is pinned so the review can still read exactly what the diagnosis was built against. Its decisions are D-270 through D-278, `docs/OPERATIONS.md` § Loss diagnosis is its runbook, and its migration is `0029`. Stage 24 merged before it, and its seventy-two hour run on the Pi is still owed. Stage 28 was next in order; Stages 29, 30 and 33 now wait only on stages after this one.
- **The completion gate passes, in two halves.** *SC-8's confusion matrix, per-cause recall, wrong-cause fraction and undetermined fraction regenerate from the simulator's seeds, labelled as simulated and reported apart from any real labelled cases.*
  - `tests/integration/test_diagnosis_gate.py` flies a faulted fleet of four stations for twelve hours through the harness SC-8's runs are made with. It asserts:
    - every loss is diagnosed;
    - a dead receiver's losses are named "not listening", and a stepped clock's losses a timing fault;
    - a loss several faults acted on is given one of their causes or none;
    - nothing about a fault reaches any table, with a planted positive control;
    - every row is simulated, and a rerun writes nothing.
  - `tests/unit/test_report_diagnosis.py` builds SC-8 from sealed runs through `meridian report build --diagnoses` and `verify` with every socket refused, and regenerates `report.md` from the results.
- **Every loss is diagnosed** (D-272): a failed reception, a decode below the verdict's partial threshold, and a window held with nothing reported. Never an expired or revoked assignment. This happens once per method and thresholds, by `meridian diagnosis run` and by the jobs service.
- **Five causes, each from Meridian's own records, or *undetermined*** (D-273 to D-277). Every cause tested is recorded with what it found:
  - an obstruction is read from where the station's own passes lose signal;
  - interference is a floor raised against the station's own;
  - a silent satellite means other high passes heard nothing within 45 minutes;
  - a timing fault comes from the station's heartbeats and recording.
- **A decode below the partial threshold still counts as captured for SC-4** (D-271), for the team to confirm.
- **A stepped clock is timing's ground truth** (D-277). Stage 21's drifting clock loses no pass.
- **SC-8 from sealed simulated fleets** (D-278): `deploy/tools/diagnosis_runs.py` seals them, and the report judges them in the seventh section, method `report-8`.
- **D-102 is enforced:** no yield feature reads a diagnosis, and no diagnosis reaches the simulator's ledger.
- **Owed, not done:**
  - **the review of the fault specification**, of the pinned text, by a team member other than this stage's author. Until it is recorded, SC-8 is not claimed;
  - **SC-8's measured figure.** The configuration's twelve fleets take hours, and have not been run;
  - the team's confirmation of D-271 and of SC-8's proposed targets.
- **Known limits:**
  - in the simulator, an obstruction, interference or silence seldom loses a whole pass. Their recalls rest on few cases, even in fleets of their own, and the report prints the counts;
  - the CI gate's fleet is too small to show those three, and measures no figure;
  - every threshold was set with the simulated fault effects in view, as D-270 lists.

**Stage 33's software is built** (2026-10-03), ahead of Stage 30 (D-280) and beside Stage 27, whose modules it does not touch. Its decisions are D-280 through D-287, `docs/OPERATIONS.md` § Custody and retention, § The front and § Independence drills are its runbook, and it added no migration.
- **The completion gate passes, as three checks.** *Both independence drills pass, a station's reception survives a full outage and reconciles to exactly one stored observation, and a restore is proven on another machine — all of it without a cloud host being reachable.*
  - **§12.1:** `tests/msp_conformance/test_independence_drill.py` blackholes the station's route across a whole pass, at ten alignments. Both capture edges are met within a second, the result is queued, and after reconnection the platform holds one observation at revision 1; a replay writes nothing.
  - **§12.2:** `deploy/tools/front_drill.py`, which CI's image job runs, stops the api of a real stack. Every view comes back from its copy, marked `STALE` and dated before the stop, within five seconds; nothing is a copy once the api is back.
  - **The restore:** CI's `restore-elsewhere` job restores the image job's dump on a second runner, given only the dump and its manifest, and checks every table's rows against the manifest's counts.
- **The front** (D-282): nginx before the api. It forwards everything and keeps the last good copy of the dashboard and the public read API, served only when the api does not answer. `front-warm` asks for every view every five minutes, from one list the dashboard's own requests are tested against (D-283).
- **The dashboard says when it is not live** (D-284): each view drawn from a copy carries the time the platform made it and its age, and clears it on the first refresh after the platform answers.
- **Custody is one table** (D-281), and the station tier has a backup of its own, `station_archive.py`, which never holds the station's identity (D-287).
- **A backup counts its rows in the dump's own snapshot** (D-286), so a restore can be checked on a machine that never saw the source.
- **Found on the way, each fixed** (D-285):
  - a heartbeat waiting on a dead route held the single-threaded loop off a capture edge, by 17 to 56 seconds in the drill. A tick's requests are now done by its next edge;
  - an edge the loop reached, or that fell on a tick's own instant, was slept over until the next heartbeat.
- **Owed, not done:**
  - the team's confirmation of D-281, that thirty days is the station's figure; the cloud-host half of D-135 stays open and blocks nothing (D-130);
  - **the tunnel's origin set to `http://front:8080`** in Cloudflare, on the public deployment. Until then the dashboard bypasses the front;
  - §12.1 run on station 001 itself, by the procedure in `OPERATIONS.md`, once the station exists;
  - Stage 30's row in the custody table.
- **Known limits:**
  - a view outside the warmed list has a copy only if somebody opened it;
  - an archive restores a station's record, not the station: without its `registration_key`, the restored reports are refused;
  - on a laptop, every browser behind the front shares one address in the api's rate limits. The public deployment keys on Cloudflare's header as before;
  - `station_archive.py` is tested against the client's layout, and has not yet been run on a real station's state.

**Stage 24's software is built** (2026-10-01): everything but the run it ends with. **The seventy-two hour run is next, on the Pi**, by an operator, from `docs/OPERATIONS.md` § The 72-hour acceptance run on the Pi. Stage 26 merged first; Stages 27 to 30 are the rest of the post-reception path, and Stage 27 waits on the review of the fault specification that D-105 requires. Its decisions are D-254 through D-257, and it added no migration.
- **Software-complete is a register.** `docs/ACCEPTANCE.md` quotes all forty clauses with each one's status and evidence. `tests/unit/test_acceptance_gate.py` fails on a clause missing, reworded or repeated, on a cited test, CI step or section that does not exist, and on a status its evidence does not support (D-254). It is the first thing to read for "is it done":
  - 35 clauses are proven, Stage 26's verdict among them, though SC-7 is *not measured* until receptions are rated;
  - the 72-hour run is pending on the Pi;
  - four post-reception clauses are pending on Stages 27 to 30.
- **What was true only by construction is now asserted** (D-254, D-255):
  - the oracle cannot be reached from the live path;
  - the shuffle ban covers the whole platform;
  - feature code has a version, `features-1`, written into every model, and a model is scored only by the code it was fitted on;
  - `invite revoke` and `/healthz` are tested;
  - every estimate in a report carries its interval and its count.
- **Every image is pinned by digest and every Action by commit,** with Dependabot to move them and a test that refuses a tag (D-256).
- **The dashboard shows results:** a station's recent receptions and its capture rate with interval and count, simulated ones badged.
- **The 72-hour run judges its resources, survives its own tool and seals itself** (D-257):
  - memory growth, disk, health, throttling, and alerts owed by long platform faults;
  - the stations' faults stopped before settling;
  - `run.json`, `--resume` and a mend on SIGTERM;
  - `--preflight` for the Pi;
  - a fault run carrying the run's own record, which `report build` counts only if it spans seventy-two hours and passed.
- **Found on the way, each fixed:**
  - SC-1, SC-2 and the scheduling gains stated intervals without their counts;
  - the long-run tool crashed on a command the host lacked;
  - `report build` counted any fault run spanning seventy-two hours as the long run, passed or not;
  - CI's end-to-end step accepted an empty selection.
- **Not built, or not yet shown:**
  - **the seventy-two hour run itself;**
  - `report-7` names both this stage's counts and Stage 26's SC-7, one method, as D-264 asks;
  - a network-wide results view and the loss budget on the dashboard.

**Stage 26's software is built** (2026-10-01). It settles D-106: "usable" is a person's rating of the decoded product, made blind to the verdict (D-260). Its decisions are D-260 through D-264, `docs/OPERATIONS.md` § Reception verdicts is its runbook, and its migrations are `0027` and `0028`. Stage 24 is being built beside it; Stage 27 now waits on the review of Stage 25's fault specification (D-105), not on this stage.
- **The completion gate passes, in two halves.** *Every measured reception carries a versioned verdict, and SC-7's report — Brier score against the base rate, reliability diagram and segment calibration — regenerates from a snapshot, a configuration and a seed.*
  - `tests/integration/test_verdict_gate.py` stores 150 receptions and rates the decoded ones. It exports a snapshot, fits the verdict from it and applies it. Every closed, scheduled measured reception then has a verdict with the model's method. A simulated one has one too, labelled, and never reached the fit. A removed verdict is the positive control.
  - `tests/unit/test_report_verdict.py` builds SC-7 through `meridian report build` and `verify` with every socket refused. It regenerates `report.md` and both figures from the results files. Another seed moves only the interval, and a report without split dates says *not measured*.
- **The label** (D-260): `reception_ratings`, written by `meridian verdict rate`, listed blind by `meridian verdict queue`. Its query reads no column the verdict reads, and a test pins that. A reception with no product is unusable without a rating, so SC-7 is read from rated receptions only.
- **Three routes by the evidence a reception has** (D-261). A reception without an SNR or decoder statistics is scored by a model fitted without them, never with a zero. Every verdict carries the hash of the nine inputs it read, the same whether computed live or from a snapshot.
- **Fit and judge** (D-262): `meridian verdict fit` from a raw snapshot and `meridian verdict evaluate`, with a temporal split by stated dates. The partial threshold is read on validation, never on test.
- **Written for every closed reception** (D-263): `reception_verdicts`, by `meridian verdict apply` and by the jobs service each round when `VERDICT_MODEL` names a model. A refit appends beside the old verdicts.
- **SC-7 in the evaluation report** (D-264): a `[verdict]` table and a sixth section, method `report-7`.
- **D-102 is enforced:** no module on the yield-prediction path reads a rating or a verdict.
- **Owed, not done:**
  - **ratings of station 001's real receptions.** Until enough are rated in each span, `fit` refuses with the counts and SC-7 says *not measured*;
  - the team's confirmation of D-260 and of SC-7's proposed 40%.
- **Known limits:**
  - a route with too few rated receptions refuses the whole fit rather than falling back. A deployment with no frame interval for its downlinks cannot fit the `full` route until one is stated;
  - decoder name and version are calibration segments, not features (D-261).

**Stage 25's software is built** (2026-09-30), beside Stage 22, which it does not need and which merged first. **Stage 24 is still next in order**, and its seventy-two hour run is done on the Pi. Stage 26 now waits only on D-106, what "usable" means. Its decisions are D-250 through D-253, `docs/OPERATIONS.md` § Ground-truth faults is its runbook, and `docs/SCALE-AND-FAULTS.md` § Ground-truth faults is the specification of its faults' effects. Its migration is `0026`.
- **The completion gate passes.** *A simulated fleet running each of the four new faults produces observations carrying the evidence that fault changes, and a run record naming every injected cause, while nothing the platform holds reveals the cause.*
  - `tests/integration/test_ground_truth_gate.py` runs three stations under `sky` over a day of real passes, on a stated clock.
  - It checks every cause in the ledger, with its parameters, and on every station for a silence.
  - It compares each acted-on pass's stored evidence with the clean evidence recomputed from its seed, and checks untouched passes match exactly.
  - It finds no cause label in any text or JSON value of any table, with a planted label as the positive control.
  - It checks that every derived row is simulated.
- **Frames expected** (D-250): `satellite_transmitters.frame_interval_s`, loaded by `meridian catalogue load`, which fills an unknown interval and never replaces a known one; computed from acquisition to loss by one function, and read per assignment from a raw snapshot for Stage 26. Meteor LRPT's 0.113778 s is derived, not measured, and is to be checked against SatDump's counts on station 001.
- **Virtual stations report MSP 0.3's evidence** (D-251): a noise floor at a fixed gain, SNR across the window and the decoder's frame counts, derived from the unchanged outcome model on a stream of its own, so no seed's outcome moved.
- **Four faults with ground-truth causes** (D-252, D-253): gradual degradation, a new obstruction, interference and a silent satellite. They act on the evidence, and the outcome follows. They are written to the run's ledger with their parameters and the passes they changed, and never to MSP or the database. The simulator places a pass in its sky with Skyfield, in one exempted module, checked against the platform's prediction to 0.01°.
- **Owed, not done:**
  - the review of the fault specification by a team member other than Stage 27's author, which D-105 requires before Stage 27 begins;
  - a check of the LRPT frame interval on station 001.
- **Known limits:**
  - the fault effects are shapes, not a link budget;
  - a station process that restarts reopens its sky faults at the restart, so a degradation's loss starts again from there, as the ledger then says.

**Stage 22's software is built** (2026-09-30). Its decisions are D-234 through D-240, and `docs/OPERATIONS.md` § Evaluation reports is its runbook. It added no migration. **Stage 24 is next in order.** Its seventy-two hour run is done on the Pi; Stage 25 is unblocked beside it.
- **The completion gate passes, and is demonstrable at a prompt.** `meridian report build --snapshot … --config … --seed …` writes a sealed run, and `meridian report verify <run>` regenerates it and compares hashes. `tests/unit/test_report_gate.py` builds one run in which every section measures its claim, with every socket and database refused. It asserts:
  - the same run twice, and in a fresh interpreter on another root;
  - `verify` passing;
  - a seed that moves every interval and no fitted figure;
  - one changed row that changes the run;
  - `report.md` and every figure regenerated byte for byte from the results files.

  Its positive controls are a resealed number, a resealed setting and a missing fault run: each fails.
- **`platform/src/meridian/reports/`**, with its own commit scope, imported by `cli_report` alone and reaching no database or socket (D-234). `analysis/configs/` holds the experiment configuration, one table per section.
- **A run is a sealed directory** (D-235):
  - results as JSON Lines, `report.md` rendered from them, the configuration byte for byte, hand-drawn SVG figures, and a manifest;
  - the code commit, dependency versions and runtimes recorded in an `environment` block that is not hashed, so the hash names the result. `verify` shows how the environment differs.
- **One master seed** (D-236). Every component's seed is derived from it by name and listed in the run.
- **The sections:**
  - **data**: provenance, labels, exclusions, completeness and silences;
  - **prediction**: A, C, D and D∖conditions fitted, with station-day bootstrap intervals and SC-2 (D-237);
  - **scheduling**: seven schedulers replayed, SC-1, oracle regret, runtime (D-238);
  - **orbit uncertainty**: timing error from the snapshot, 1σ coverage for SC-3, and §6.3's spread test (D-239);
  - **reliability**: indicators, SC-4, the loss-budget history, and fault runs sealed by `meridian reliability faults --publish` and judged again for SC-5 (D-240).
- **Found on the way, each fixed:**
  - the data section failed when one population was weighted and the other not;
  - a `|` in a table header broke the report's tables;
  - the hand-built heartbeat in the unit fixtures lacked the clock columns every export writes.
- **Not built, or not yet shown:**
  - **every figure here is from hand-built worlds.** No report of real data exists until a measured snapshot with split dates does;
  - **the seventy-two hour run**, reported as "not run" until its fault run is given (Stage 24);
  - a leave-one-feature-out run for Kp and cloud cover apart (D-237);
  - §6.3's answer on archive data, which the test now gives whenever a snapshot has young element sets (D-239).

**Stage 21's software is built** (2026-09-30). Its decisions are D-188 through D-198, `docs/OPERATIONS.md` § Fault drills, scale runs and the long run is its runbook, and `docs/SCALE-AND-FAULTS.md` holds its results, all simulated. Its migration is `0025`. Stage 22 followed it.
- **The completion gate passes.** *Fifty deterministic stations operate through real MSP, and injected failures are detected and handled without corrupting reliability metrics.*
  - `tests/e2e/test_fifty_stations.py` runs fifty stations through the application and requires every one heard every round and scheduled.
  - `tests/integration/test_fault_gate.py` runs every station fault at once and judges the result from the platform's own records, with two positive controls.
- **Every fault the roadmap names can be injected.** Station faults come from the simulator, now eleven kinds (D-188); platform faults are injected from the host by `deploy/tools/chaos.py` (D-194). What was injected goes to a ledger the platform never sees (D-189).
- **`meridian reliability faults` judges a run** from stored heartbeats, decisions, revocations and classifications (D-192):
  - detection within ninety seconds;
  - no new work to a station while it is offline;
  - replanning;
  - no false confirmed misses;
  - recovery;
  - and, with Prometheus, when `StationOffline` fired.
- **Scale is measured from both sides** (D-197). At 1, 5, 10 and 50 stations every heartbeat was answered, p95 latency stayed at or under 50 ms, and the series count did not grow with the fleet. Pass generation, about 16 s a round at fifty stations, is the cost that grows.
- **The long run is a tool that judges itself** (D-198). Its two-hour rehearsal on the real stack judged 414 faults with none failed, raised no false alert, and measured `StationOffline` at 20 to 80 s after each attributable fault.
- **Found on the way, each fixed:**
  - after a database restart, every stale pooled connection failed a request (D-193);
  - a heartbeat was judged at one clock and stored, expired and delivered at another (D-195);
  - a reinstatement erased the only record of a revocation, so the migration keeps them (D-196);
  - the simulator "declined" work the platform had never seen it hold (D-188);
  - three questions the checker asked wrongly, found only against the real stack (D-192).
- **Not built, or not yet shown:**
  - **the seventy-two hour run**, which is Stage 24's acceptance item; the tool and a clean two-hour rehearsal are here;
  - **SC-5 in the public reliability body**, which still says `not_measured`. Detection is judged per run, from a ledger the platform never holds, so it is not a live figure (D-189);
  - **a cache for `/api/v1/reliability`**, which the scale runs did not load, so whether it is needed at fifty stations is still open.

**Stage 19's software is built.** Its decisions are D-173 through D-178, and `docs/OPERATIONS.md` § Stored measurements and profiles is its runbook. Its migrations are `0023` and `0024`, after Stage 32's `0022`. Stages 20, 23, 31 and 32 are merged; Stage 21 followed it.
- **The completion gate passes, and is asserted both ways.** `tests/unit/test_deferred_storage_gate.py` reads the source and the documents and finds, for each deferred table, a producer that writes it and is called at runtime, a consumer that reads it and is called at runtime, `simulated` and the columns naming what made each row, a migration test that writes rows into it, and a stated retention. Each clause has a positive control on a table the roadmap plans and nobody builds. `tests/integration/test_deferred_storage_gate.py` runs a simulated and a measured station through ingest, export, labelling and a build, and finds every row labelled as its station is.
- **The four tables, each with both ends** (D-173 to D-176):
  - `noise_measurements` — dBFS at a stated gain, never dBm; one row per reception revision, written by ingest in the observation's transaction and backfilled by the same query; exported in every raw snapshot. Stage 25's observation-sourced rows came forward to give it a producer.
  - `products` — a manifest of what a station holds, by hash. A decoder names its products in its report; the reference client keeps them in a store addressed by hash, under a cap, and declares only what it holds; the platform records a row per valid element and publishes kind, hash and size, never the station-local uri. **No transfer**: MSP 0.x has none (D-029).
  - `horizon_profiles` and `interference_profiles` — the Stage 17 profiles persisted, by the functions the features call, once per labelled dataset; declared masks written when they change. `meridian profiles build`, a jobs task, `GET /api/v1/stations/{id}/profiles` and a sky plot on the dashboard. Nothing reads them back into a prediction.
- **The declared horizon now constrains scheduling; the learned one does not** (D-175). A pass whose track clears the declared mask nowhere is left undecided, not skipped, so a corrected mask gives it back. The learned floor stays a feature, because as a constraint it could never come down.
- **Two views and an aggregate** (D-177, D-178): `timing_error`, corrected by the station's clock offset as `EVALUATION.md` §6.1 requires, with its exclusions named and not applied; `scheduler_performance`; and `heartbeats_hourly`, a real-time continuous aggregate behind `GET /api/v1/stations/{id}/uptime`. `meridian passes timing` and `meridian schedule runs` read the views. The roadmap's other three views are answered elsewhere: completeness by snapshot, divergence by the orbit service, and the indicators by Stage 20.
- **Retention was decided by writing the queries down first, and the answer is none** (D-178). `was_listening`, the snapshot export and Stage 20's reclassification read raw heartbeats for any window a pass can be asked about, so nothing is dropped on a timer; the aggregate serves coverage. A test compared the aggregate with raw counts before anything relied on it.
- **Found on the way, each fixed:**
  - every declared horizon mask had been lost: the reference client sent it where the platform ignored it, and both packages' tests passed because each agreed with itself. A conformance test now reads it back from the table (D-175);
  - a mask entry could be any number; it is now a direction in the sky, or `malformed`;
  - five hand-built test snapshots carried a noise floor without its gain, which no export writes;
  - the migration lifecycle test's scratch database could fail to drop while TimescaleDB's worker reconnected, which had failed three runs.
- **Not built:**
  - product transfer, which needs an object store and an MSP 0.4 decision (D-029, D-176);
  - survey sweeps, which the `source` column admits and nothing produces;
  - the retrospective comparison does not apply declared masks, because no live run did before this stage (D-175).
- **Known limits, each stated rather than hidden:**
  - an observation's noise floor covers a whole pass, so it has no azimuth; the sector is the pass's peak, assigned when a profile is derived (D-173);
  - a product evicted from a station's store is not reported, so a row says where a product was declared held, not that it is still there (D-176);
  - a heartbeat restored into an hour the aggregate has already refreshed is counted at its next refresh, within 30 minutes (D-178);
  - the views answer differently each time they are read, which is why no reported figure comes from them (D-177).
  - at a station that declares a mask, each candidate's track is propagated once for the mask and again for scoring; one computation could serve both, and at this network's size the second costs little (found in review).

**Stage 32's software is built** (2026-09-29), on top of Stage 31 and in the same change. Its decisions are D-227 through D-233, and `docs/OPERATIONS.md` § Regional monitoring is its runbook.
- **The completion gate passes, and is demonstrable at a prompt.** `meridian regions add` registers an area; `meridian regions report --snapshot …` computes its record and coverage from the snapshot alone and publishes them, naming the same directory when run again. `tests/unit/test_regions_gate.py` builds a snapshot by hand — an area over Bengaluru and a retired one, a vegetation index that falls, rain that does not, fires that appear, a tile, and decoded, far-away, undecoded and simulated receptions — and asserts each clause of the stage's test list with the network refused.
- **`platform/src/meridian/regions/`** with its own commit scope (D-228), sharing no name with Prometheus or Grafana, imported by nothing on the scheduling path.
- **Areas** (migration 0022, D-227): a place and a label, operator-registered, unpublished until D-137 is settled; a label that looks like a person's contact is refused.
- **Series as files, not rows** (D-229): pixels inside, cells inside or nearest, detections on covered days — each point citing its sources, products, records and retrieval time. `area_series` is not built.
- **Coverage** (D-230): decoded receptions whose ground track, frozen at export by the new `OrbitService.ground_track`, came within half a swath; simulated only when asked for by name.
- **Change and alerts** (D-231, D-232): baseline against current with a seeded bootstrap interval; an alert only when the whole interval is past the threshold; recorded in `region_alerts` behind a delivery interface that records only until Stage 29.
- **Cross-checks** (D-233): public-product gaps on the days we imaged an area, and decode rates on wet and dry days at a station inside it.
- **Not built:** any presentation outside the operator's report — no endpoint or dashboard view shows an area until D-137 is settled; notification channels (Stage 29).
- **Known limits:** distances and areas use a local equirectangular projection, under a percent off at the scale an area is registered at; the swath is one number for every satellite.

**Stage 31's software is built** (2026-09-29), ahead of its place in the sequence, because it depends only on Stages 14 and 15. Its decisions are D-220 through D-226, and `docs/OPERATIONS.md` § External archive ingest, *Public environmental and space-weather sources*, is its runbook.
- **The completion gate passes, and is demonstrable at a prompt.** `tests/unit/test_conditions_gate.py` publishes synthetic artefacts in the providers' formats as a fetch would, deletes them, and then — with every socket and database connection refused — normalises, freezes a raw snapshot and reads the features three times, identically. The Kp product is fetched twice a day apart with one interval revised: a pass between the fetches reads the first value, a pass after reads the revision, and every value names the artefact it came from.
- **Nine sources, one per class** (D-220): Kp from NOAA SWPC, cloud cover and aerosol from Open-Meteo (CAMS), fires from NASA FIRMS, NDVI from the ORNL DAAC subsets, precipitation from NASA POWER, night-time lights from NASA Black Marble, and display-only imagery from NASA GIBS and ISRO Bhuvan — Bhuvan display-only because its terms say so. Each is registered off, asks about places from the settings file, and rounds a point before sending it.
- **`environment_samples`** (migration 0021, D-221): one row per published value, append-only and content-hashed; a missing value is a row with a reason, never a zero; a tile is never a row.
- **Published before the pass** (D-222): `published_at` is the artefact's declared production time where that precedes our fetch, otherwise our fetch. A revision is a new row, and `value_before` reads only rows published before the pass.
- **Keys and limits** (D-223): a key is a placeholder until the socket and is redacted from every error; each source's published limits are honoured at 90% by a ledger that survives between runs.
- **The `conditions` feature group** (D-224): Kp and cloud cover with their indicators, read by configuration D only, from snapshots only.
- **Near real time** is `meridian-ingest follow` on the ingest machine (D-225); HDF5 is the `hdf5` extra (D-226).
- **Not built:**
  - any live retrieval: every adapter is exercised against synthetic fixtures, and each source's terms page is re-read before its first real fetch (D-220);
  - D-131's leave-one-group-out run, which waits on a model of real data (D-224);
  - the minimum count of disturbed passes `EVALUATION.md` §3 asks to be stated in advance;
  - a GFZ definitive Kp as the reanalysis column, which D-131 keeps apart from the feature and which nothing yet reads.
- **Known limits, each stated rather than hidden:**
  - a backfill never supplies features for passes already flown, because a value we fetched after a pass cannot be shown to have existed before it;
  - the terms in `ATTRIBUTION.md` were read from quotations of the providers' pages, because the build environment could not reach them.

**Stage 23's software is built, ahead of its turn; Stage 19 is still next.** It was built beside Stages 18 and 20, both merged first, and touches none of their files. Its decisions are D-200 through D-211, `docs/THREAT-MODEL.md` is its threat model, and `docs/OPERATIONS.md` § Rate limits, § Rotating secrets, § Security scanning, § Backup and restore and § Failure recovery are its runbook. It added no migration.
- **The completion gate passes, clause by clause:**
  - **A documented threat model.** Assets, actors, five trust boundaries and the supply chain, one row per threat naming the code or decision behind its mitigation, and a public API privacy review whose fields a test pins (D-200, D-210).
  - **A tested restore procedure.** A weekly drill restores the newest nightly dump into a scratch database and checks it, and `tests/integration/test_restore_drill.py` runs that drill against the test database, requiring every table's row count to match (D-209). CI's round trip still runs.
  - **A safe credential lifecycle.** Station tokens, invites and now the platform's secrets can each be replaced without stranding anything: the pepper overlaps with its predecessor and re-hashes credentials as they are used, shown on a live stack with a simulated station that never saw a 401 (D-201).
  - **Bounded inputs.** Rate limits in the process, by station token for MSP and by client for everything, answering `rate_limited`; the public API takes no body and caps its query; the request head is bounded by h11 (D-202, D-203).
  - **No secret leakage.** A redacting filter on every log line, with a test that drives the platform and searches what it wrote, and a control that finds the leak without the filter (D-204). No secret reaches an image layer (D-201), a log or an error body.
- **The deployment is hardened** (D-205 to D-208):
  - every container drops all capabilities, runs with `no-new-privileges` and a read-only root; the database runs as its own uid;
  - the public deployment is an override file that takes the API's port off the host, which is what makes `CF-Connecting-IP` trustworthy;
  - the API connects as `meridian_api`, which cannot change the schema; only `migrate` holds the owner;
  - a strict content-security policy and no CORS, checked in Chromium;
  - dependencies and the image are scanned on every change and weekly, with three SBOMs.
- **Found on the way, each fixed:**
  - every image built with `up --build` carried `deploy/.env` and the metrics token in a layer (D-201);
  - replacing the pepper could not be recovered from, because the registration key is peppered too, which `.env.example` said the opposite of (D-201);
  - the jobs process refused every public start, asking for secrets compose never gave it (D-206);
  - uvicorn's default HTTP parser accepted a 1 MB header (D-203);
  - D-088's burst check would have passed on the platform's own 429 with no edge rule at all (D-202);
  - `pg_restore --exit-on-error` would have stopped on the first grant naming a role a fresh server lacks (D-207).
- **Not built, or not yet shown:**
  - the Debian security updates the image now applies were not checked here, because `deb.debian.org` is not reachable from where this was written; the first run of `security.yml` is their test;
  - copying backups off the host, which is the operator's step until Stage 33;
  - the platform's database passwords from files, which need a change to how `DATABASE_URL` is read (D-207);
  - the altitude a station publishes is to the metre, which the privacy review leaves open for the team (D-210), and MSP §4.1 owes a sentence saying `name` and `operator` are public;
  - the database owner remains a superuser, which TimescaleDB requires.

**Stage 20's software is built** (2026-09-28), ahead of Stage 19, which it does not need: it classifies whatever was scheduled. **Stage 19 is next.** Its decisions are D-180 through D-187, and `docs/OPERATIONS.md` § Alerts, *LossBudgetThresholdReached* and *Reliability figures*, is its runbook.
- **The completion gate passes, and is demonstrable at a prompt.** Every reliability number can be traced back to assignments, observations and heartbeat evidence:
  - `meridian reliability classify`, then `report`, then `explain <assignment id>` prints the evidence behind any pass a figure counted;
  - `tests/integration/test_reliability_gate.py` checks every stored evidence against the source tables, recounts every figure in SQL, compares the public body, and removes one listening heartbeat as its positive control.
- **A miss is defined once** (D-180, D-181). `reliability/classification.py`, imported by nothing outside the standard library, holds the rules that `datasets/labels.py` used to hold, and both the labeller and the live accounting call it. A heartbeat is now looked for before a decline is read, so a pass given to an absent station is `station_unavailable`, not `assignment_declined`; labels are `labels-3`. Stage 18's revocations (D-171) are rules of the same classification, so a revoked assignment is never a miss in a report either.
- **Every settled pass is classified once, with its evidence** (D-182). Migration 0020 adds `pass_classifications`, append-only and keyed by method and configuration hash. A pass settles a day after its window. The jobs service classifies every round, and D-067's owed sweep now expires untaken work on a timer (D-183).
- **The indicators and the budget are counts over counts** (D-184, D-185):
  - capture rate (SC-4), confirmed miss rate, availability, completion, execution and report delay;
  - the loss budget SC-4 sets, spent one pass per debit with the pass's class as its reason. An outage spends it; only `confirmed_miss` is a miss;
  - targets in `deploy/reliability.toml.example`. SC-4's and SC-5's are the claims, and the rest are proposed, to agree with the team.

  `meridian snapshot reliability` counts the same figures from a dataset, and says which two a snapshot cannot give.
- **Where they are seen** (D-186, D-187):
  - `meridian_passes_classified` and `meridian_loss_budget_remaining_ratio`, absent until something has settled;
  - `LossBudgetThresholdReached`, with its promtool tests and runbook;
  - `/api/v1/reliability`, now `computed`, with debits counted by reason and never listed.
- **Not built:**
  - failure detection latency (SC-5), defined and printed as not measured until Stage 21 records injected failures;
  - Grafana panels for the two new series;
  - the capture rule for a decode below the partial threshold, which is Stage 27's;
  - a cache for `/api/v1/reliability`, owed if Stage 21 finds it slow at fifty stations.
- **Known limits, each stated rather than hidden:**
  - the live record judges a satellite on our own receptions only, so it can call a measured silence indeterminate where a snapshot, which also reads archives, calls it a miss (D-182);
  - a snapshot cannot give availability or report delay, because the export keeps heartbeats only inside assignment windows and does not keep arrival times.

**Stage 18's software is built.** Its decisions are D-165 through D-172, and `docs/OPERATIONS.md` § Scheduling is its runbook.
- **The completion gate passes, and is demonstrable at a prompt.** Every schedule is checked against the constraints before it is written, including when the solver fails or gives a wrong answer. Every stored decision names its run and explains itself. `meridian schedule evaluate`, run twice, prints the same bytes.

  `tests/unit/test_scheduler_gate.py` asserts each clause through the commands. `tests/integration/test_scheduler_gate.py` asserts the database half. Every claim has a positive control.
- **Two defects were found and fixed first:**
  - skipped decisions were being delivered to stations, and expired as declines;
  - rolling rounds could schedule a new pass on top of one already assigned.

  A skip is now a record that never moves, and each round schedules around what earlier rounds assigned (D-165).
- **One set of constraints for every scheduler** (D-166):
  - windows widened by timing uncertainty, plus turnaround;
  - D-035's cap of eight eligible assignments, now enforced;
  - the downlink;
  - availability;
  - commitments.

  `violations` checks every schedule, the Stage 7 baselines included, before anything is written.
- **The optimiser is a mixed-integer programme solved by HiGHS** (`highspy`, MIT, D-167). It runs on one thread with a fixed seed and zero gap, so identical input gives an identical schedule. Its answer is a claim: one that breaks a rule, or no answer within the time limit, falls back to greedy under the same constraints, and the run says so.
- **A pass is worth yield × frames × priority**, the last under B and D only (D-168). D is weighted as B is, amending D-160, so D − B is the model alone. With no model, A and B use a labelled elevation proxy; C and D refuse to run without one.
- **Live passes are scored by the same feature code as training examples** (D-169). A model that reads history reads it from the newest labelled dataset, and every decision states that dataset's `as_of`.
- **Every run is a `schedule_runs` row, and every decision stores its explanation** (D-170): its terms, what it was weighed against, the deciding rule and the alternative. The jobs service schedules with the optimiser under `SCHEDULE_CONFIG`, amending D-110. The public API and the dashboard show the explanation. Three metrics and three Grafana panels watch the solver and the history's age.
- **Reissue** (D-171). A held assignment dropped before its window is `revoked` as declined, and its time goes to another of that station's passes. An offline station's work not yet begun is `revoked` as offline. A revoked assignment the station still names is reinstated while nothing newer claims its window, since MSP cannot take work back. Decisions carry a `revision`, and a revoked assignment is never counted as a miss.
- **SC-1 is measured by replay** (D-172). `meridian schedule evaluate` runs seven schedulers over the models' test span, on the station-days at or above the completeness threshold:
  - greedy A and greedy B;
  - the optimiser under A to D;
  - an oracle valued by the frames each pass actually decoded.

  It reports frames per station-hour, each schedule's unknown-outcome share, and D − B with a paired-bootstrap interval. An unattempted pass is never imputed.
- **Not built:**
  - an SC-1 figure on real data, which waits on the same measured passes the model does;
  - fairness and coverage terms in the objective, which are optional in the roadmap and have nothing to act on at one station (D-168);
  - cross-station reissue: a pass belongs to one station, and there is no coverage term to reward moving it (D-171).
- **Known limits, each stated rather than hidden:**
  - the replay solves each station-day on its own, so two passes either side of midnight can both be taken; every scheduler, the oracle included, gets the same leeway;
  - turnaround is one number for every station, as `stations` holds none.

**Stage 17's software is built.** Its decisions are D-155 through D-164, and `docs/OPERATIONS.md` § Models is its runbook.
- **The completion gate passes, and is demonstrable at a prompt:**
  - **One interface.** Configurations A–D are one key in `model.toml`.
  - **Temporal splits.** Splits are on dates the configuration states.
  - **Cold start.** A station short of history is scored by a geometry-only model, and says so.
  - **Reproducible.** `meridian model fit` run twice reports `already held, identically`.

  `tests/unit/test_prediction_gate.py` asserts each clause through the commands, on a 21-day snapshot where a station joins inside the test span, and every claim has a positive control.
- **There is no model of real data yet, and that is expected.** Every usable example is a measured pass of one of our stations, since simulated rows are never fitted on (D-078). Until one has reported for a few weeks, `fit` refuses with the counts. Every model so far has been fitted in tests on examples built for them.
- **Fit with a library, score without one** (D-155):
  - scikit-learn is the `meridian[fit]` extra, which the image does not carry. CI checks that the image's `meridian model` still loads, and that its `fit` asks for the extra.
  - A model is `model.json`: an L2 logistic regression and a Platt map, every number rounded to 12 significant figures (D-163).
  - `meridian.prediction.score` scores it with the standard library alone, matching scikit-learn within 1e-9. That is what the Stage 18 scheduler imports.
- **Features are point-in-time** (D-157, D-159):
  - geometry;
  - element-set age and divergence;
  - the station's decode rate and availability, by station, satellite and band;
  - a learned horizon from first detections;
  - interference by sky sector and hour;
  - timing error.

  Each reads only outcomes settled before the pass. A test reverses every later outcome and finds the features byte-identical, and the gate does the same through the raw snapshot.
- **Tracks are frozen at export, and propagation left the transaction** (D-158). Export writes `pass_tracks.jsonl`, and both it and the archive denominator are computed after the `REPEATABLE READ` snapshot has closed. This settles the item Stage 16 left owed.
- **The report is `EVALUATION.md` §7** (D-164). `meridian model evaluate` prints:
  - the Brier score against the training base rate;
  - a ten-bin reliability diagram that keeps its empty bins;
  - calibration by station, band and element-set age, with n and Wilson intervals;
  - counts by route;
  - rolling-origin folds refitted inside the pre-test span (D-162);
  - the dataset's completeness.
- **Not built:**
  - SC-1 (D − B), which is Stage 18's, measured on the schedule rather than the probability;
  - a fitted propensity model; weights are still the counted cells of D-152;
  - the public-conditions feature group, named and empty until Stage 31 (D-160);
  - the reception verdict of D-102, which is a later stage.
- **Known limits, each stated rather than hidden:**
  - each pass reads its station's whole settled history, so building features grows with the square of a station's passes;
  - heartbeats are exported only inside assignment windows, so station health is read as the share of scheduled passes taken up;
  - the geometry-only model is fitted on every training example, not only those the fallback would score.

**Stage 16's software is built.** Its decisions are D-148 through D-154, and `docs/OPERATIONS.md` § Dataset snapshots, *Completeness and weights*, is its runbook.
- **The completion gate passes, and is demonstrable at a prompt.** Every evaluation dataset carries its selection: `station_days.jsonl`, `propensities.jsonl`, and a manifest `summary` holding each population's completeness and weight diagnostics. `meridian snapshot completeness <dataset>` prints them for any dataset, even one made from a snapshot with nothing in it. A result is an `EvaluationResult`, which cannot be built without its `CompletenessSummary` and carries either `IpwDiagnostics` or a `NotWeighted` reason (D-154).
- **A physical pass is the unit, and fixing that came first** (D-148). Stage 15 labelled each prediction, so a rise predicted by two element sets and scheduled once was also counted as `not_scheduled`, roughly halving completeness. Predictions of one station and satellite whose windows overlap are now one pass, represented by the newest prediction made before it; labels are `labels-2`.
- **Completeness is per UTC station-day, for two populations kept apart** (D-149, D-151). Eligible means measured, settled and not a silent satellite; attempted is the policy's choice, and whether the outcome is usable is counted beside it, never folded in. The threshold (0.8), the deciles, a histogram and the sensitivity table at 0.5–0.9 are all reported, and `--threshold` re-reads the days at any other value.
- **The archive's denominator is ours, computed and frozen at export** (D-150). Export propagates each located archive station for the satellites it was seen receiving, so labelling never propagates and its hash does not rest on bit-identical floats. What cannot be computed is counted, and a day inside a station's span on which it received nothing is `inactive`, not 0.
- **The propensity is counted, not fitted** (D-152): attempted over available within station × satellite × peak-elevation band × local-solar-hour band, falling back to coarser cells below 20 passes, behind a `PropensityModel` protocol Stage 17 can add a fitted model to. Its input type has no field for an outcome, and a test that changes every outcome finds `propensities.jsonl` byte-identical.
- **Weights come with their diagnostics** (D-153): floored at 0.05, `unsupported` and `certain` counted, unweighted and Hájek rates with Wilson intervals (the weighted one at n = ESS), weight quartiles and an overlap histogram. A rate whose ESS is below max(30, 0.1 n) is flagged `unreliable` in the data. At the default floor only the 30 can bind, and D-153 says so.
- **Expect our own station to show a positivity violation.** The baseline scheduler is deterministic, so its passes are nearly all `certain` or `unsupported`, and its weighted rate `UNRELIABLE`. That is the finding the diagnostics exist to report; prospective randomisation (`EVALUATION.md` §4.3) is the remedy, and is not built.
- **The gate is asserted** in `tests/unit/test_completeness_gate.py`: under the network guard, and in two processes with different hash seeds, the selection files are byte-identical; one archive reception fewer lowers completeness; a deterministic policy is reported as certain and unsupported. `tests/unit/test_datasets_boundaries.py` keeps the orbit out of labelling and anything holding an outcome out of the estimator.
- **Not built:**
  - a fitted propensity model, which belongs with Stage 17's numerical dependencies;
  - randomised scheduling, which would give the weights something to work with;
  - *(settled by Stage 17, D-158)* propagation of the archive denominator outside the export's transaction. It runs inside the `REPEATABLE READ` snapshot today, after every row is read. At one reference source that is seconds; with hundreds of archive stations it would hold the snapshot open for minutes, so it is owed before archive ingest grows (found in the Stage 16 review);
  - archive stations' declared capability as a denominator filter. Archives publish none in our vocabulary, so the denominator is the satellites a station demonstrably received, which favours completeness, and D-150 says so.

**Stage 15's software is built.** Its decisions are D-143 through D-147, and `docs/OPERATIONS.md` § Dataset snapshots is its runbook.
- **The completion gate passes, and is demonstrable at a prompt.** The same raw snapshot and the same configuration always produce the same evaluation dataset hash. Run `meridian snapshot label` twice and the second run reports `already held, identically`; run it under `unshare -rn` into a fresh root and it names the same directory.
- **Two steps, and only the first reads the database** (D-143):
  - `meridian snapshot export --since …` reads every table inside one `REPEATABLE READ, READ ONLY` transaction. Its `as_of` is that transaction's own `now()` and is never chosen, because several tables hold current state rather than history.
  - `meridian snapshot label` is a pure function of a raw snapshot and a labelling configuration. It reads no database, no clock and no network.
- **Snapshots are files, not tables** (D-144):
  - canonical JSON Lines, one file per table, rows in primary-key order;
  - each directory is named after its manifest's sha256, which leaves out only `created_at`;
  - directories are published by fsync-and-rename and sealed read-only;
  - `meridian snapshot verify` exits 3 on a damaged snapshot, as `meridian-ingest verify` does.
  - No migration was needed.
- **Listening is asked once, at export, and stored** (D-145). `Registry.was_listening` stays the only definition of "was listening" (rule 7). Its answer for each closed, scheduled assignment is frozen in `listening.jsonl`, and the labeller reads that answer and never re-derives it.
- **Every pass gets one label by a fixed precedence** (D-146):
  - Simulated is a column and an exclusion, never a label, so the two populations are counted apart in every manifest.
  - Windows that have not settled are excluded until they are older than a 24-hour margin, so a late report is not mistaken for absence.
  - Archive receptions keep their own vocabulary and never become a `confirmed_miss`.
- **A satellite is called silent only on evidence from the same period and population** (D-147). `satellite_transmitters.active` is current state, so it cannot say whether a satellite was transmitting in August. A confirmed-listening silence is judged against receptions of that satellite near that time: heard means `confirmed_miss`, repeatedly unheard means `satellite_silent`, and anything else is `satellite_state_indeterminate`, whose share `label` prints.
- **The gate is asserted both ways:**
  - `tests/unit/test_snapshot_gate.py` labels one snapshot three times, the third through `cli.main`, under a guard that refuses `psycopg.connect` and every Python socket, and `export` under the same guard is its positive control. It also labels in two interpreters with different hash seeds.
  - `tests/integration/test_snapshot_gate.py` exports from a database, **deletes every source row**, and labels again to the same hash. A second export after the delete, hashing differently, is its control.
- **Not built:**
  - selection-bias tooling over these datasets, which is Stage 16;
  - a table recording which snapshot a published package came from. That is `dataset_exports` (`DATA-MODEL.md`), which references `snapshot_sha256` without a foreign key;
  - any history of transmitter status. D-147 is how the labels cope with not having one.

**Stage 14's software is built.** Its decisions are D-138 through D-142, and `docs/OPERATIONS.md` § External archive ingest is its runbook.
- **The completion gate passes, and is demonstrable at a prompt.** An archive snapshot is downloaded once and then normalised repeatedly with nothing reachable — `uv run meridian-ingest normalise` twice and `diff`, or `unshare -rn` to take the network away rather than trust that it went unused.
- **`ingest` is a fourth distribution**, `meridian-ingest`, which imports `meridian` and is imported by nothing (D-138). `deploy/Dockerfile` excludes it by name — its metadata has to be present for uv to resolve the workspace, while the package itself must not be installed — so the machine that has to keep receiving when every archive is unreachable does not carry the code that talks to one. Its absence is checked by `tests/unit/test_layout.py`, which makes a fifth distribution in that image a decision rather than a default. `meridian-ingest` is its own binary for the same reason: `meridian/cli.py` imports every `cli_*` module eagerly.
- **Archive receptions are kept apart from our own** (D-139). Migration 0016 adds `ingest_sources`, `ingest_records`, `archive_stations` and `archive_observations`, plus the `ingest_provenance` view that answers "is the provenance complete" in one query. They are plain tables: append-only, read in bulk by Stage 15, and un-hypertabling later is not supported while adding one is.
  - the archive's outcome vocabulary is its own — `no_data`, never `no_signal`, because we hold no heartbeat evidence for somebody else's station (rule 7, D-010);
  - there is no foreign key to `satellites`, so an external archive cannot decide what pass generation propagates, and coverage is reported as a number rather than applied as a filter;
  - `licence`, `terms_url` and `attribution_entry` are `not null` and non-empty, which puts D-134 in the database: no record can exist that arrived under terms nobody recorded.
- **The raw store is immutable, and no remote string becomes a filename** (D-141). Bytes stream into a scratch directory, are hashed on the wire and re-hashed from disk, and the directory is renamed into place — so "written once" is the filesystem's promise, not a check of ours. The directory name is our timestamp and our digest; a source's own identifier lives in the manifest and the database and nowhere else.
- **The separation is enforced by a signature.** A normaliser takes bytes and a manifest — no client, no adapter, no URL, no clock — so there is no argument through which it could reach a network (D-142). That is what makes the gate provable rather than asserted.
- **`meridian_ingest/` holds** the provenance record and its manifest, the raw store and its layout, the adapter and normaliser contract, a fixture-backed reference adapter of our own, full-jitter backoff under a request budget, one strict TOML settings file that refuses a pasted credential, the loader, and the command.
- **The gate is asserted both ways:**
  - `tests/unit/test_ingest_gate.py` publishes a snapshot, **deletes the fixtures it came from**, and normalises three times under a socket guard — the third pass through `cli.main`;
  - `tests/integration/test_ingest_gate.py` loads that snapshot into the archive tables with the same guard installed;
  - both guards have positive controls, because a gate passing with an inert guard is the one failure that looks done.
- **Found on the way:**
  - all six one-shot database connections in the platform's CLI were missing the pool's session parameters, so `meridian passes generate` read timestamps in the server's default zone while the API read UTC. They now share `connect_once`.
  - the reference adapter treated coverage bounds as closed while the catalogue writes them half-open, so `--since 2026-08-01Z` returned July's file as well.
  - `deploy/ingest.toml.example`'s `raw_root` is relative to the settings file, so copying that file to the repository root and leaving the value alone would put the raw store *beside* the repository rather than inside it. Found by following the runbook's own instruction; both now say so.
  - a Python socket guard cannot see `psycopg[binary]`, which reaches the network through libpq in C. The integration gate therefore claims only that nothing *in Python* reached anything, and says so.
  - in review before merge: `meridian-ingest load` committed nothing until the whole run ended. Every artefact's transaction was a savepoint inside one implicit transaction, so a failure on the last artefact rolled back all the others. It now runs in autocommit and commits each artefact as it finishes.
  - also in review: the raw store renamed files into place without an fsync, so a power cut could publish a truncated artefact. It now syncs each file before the rename and the directory after it.
- **Not built:**
  - an adapter against any real archive. The first source is adopted when its licence and terms are recorded (D-134), and D-136 — whether its records may be republished inside the evidence dataset — is still open;
  - any runtime use of archive data. No module in `platform` outside `meridian.store` may import the four archive store modules, and a test with its own positive control says so;
  - environmental and space-weather sources, which are Stage 31 through these same adapters and not a second subsystem (D-132).

**Stage 13's software is built.** Its decisions are D-116 through D-128, and `docs/OPERATIONS.md` § Station reception describes it.
- **MSP 0.3 is live end to end.** The platform validates, hashes and stores the optional reception evidence: noise floor, gain, SNR samples and the `decode` block. The client sends it and refuses, before queueing, anything the platform would refuse. Digests of 0.2 bodies are unchanged (D-118).
- **The loop takes its cues from the executor:**
  - capture opens early by the timing uncertainty, and its tail yields to the next pass;
  - the loop wakes at each capture's start and end;
  - work stays in `held_assignments` until its result is queued;
  - a held pass that never began is reported `not_attempted`, not left to expire as a decline (D-121).
- **`meridian_client/reception/`** holds:
  - simulated and file-replay receivers, and a null rotator;
  - a subprocess decoder that reads Meridian's JSON report;
  - D-122's outcome rules;
  - capture folders that a restart resumes from;
  - `ReceptionExecutor`, which composes them.
- **The gate passes both ways:**
  - `tests/unit/test_reception_gate.py` turns an assignment into a valid observation with no database;
  - `tests/msp_conformance/test_reception_end_to_end.py` stores a simulated station's `decoded` 0.3 observation, with its frame counts, through the real platform.
- **A station is configured and run from one file** (D-127, D-128):
  - `station.toml` names the platform, the state directory, the receiver, a decoder command per mode, the detection threshold, the coverage floor and the disk guard — every table optional, every unknown key refused by name;
  - `meridian-station --config …` runs a registered station, and never registers one itself: an invite is an operator's to spend (D-023);
  - `meridian-replay --config … --recording …` puts one recording through the real pipeline offline and prints the body a station would have queued. It imports no transport, so it cannot submit;
  - **whether a station is simulated comes from its credentials**, written at registration, not from the file — no edit can make a synthetic receiver report as a measured station.
- **Not built:**
  - a physical receiver adapter;
  - a SatDump output reader (D-124);
  - antenna tracking (D-126);
  - registration for the reference client, which is still an operator step through the simulator's path or the tests.

**Stage 12's software is built.** Its decisions are D-109 through D-115, and `docs/OPERATIONS.md` is its runbook.
- **Scheduling runs by itself.** A `jobs` service in the default profile generates passes and schedules them under configuration A every five minutes, so a deployment schedules with no simulator; the simulator's shell loop is gone. `meridian serve` runs the API with its log level and several workers.
- **Metrics:**
  - The API counts requests by route, MSP errors, heartbeats, observations and registrations.
  - Station liveness, assignments by state, overdue reports, the connection pool and schema revision are read from the database at scrape time.
  - The jobs process serves its own task timings and failures.
  - Confirmed misses, indeterminate outcomes and loss budget stay unpublished until Stage 20 (D-111).
- **Alerts:** ten Prometheus rules, each with promtool tests for firing and staying silent. Alertmanager sends nothing until configured, and Grafana is provisioned with a platform dashboard. On a local stack, `StationStale` fired 59 s after a simulated station was stopped, inside SC-5's 90 s.
- **Operations:**
  - `meridian db status`;
  - host `backup.py` and `restore.py`, where restore refuses a wrong checksum or TimescaleDB version;
  - `snapshot` and `report` as placeholders that name Stages 15 and 22.
- **Deployment:**
  - capped logs and healthchecks on every service, and the tunnel token off the command line;
  - base images pinned by digest;
  - amd64 and arm64 images published to GHCR only after CI passes on `main`.
- **Found on the way:**
  - The documented root `.env` was never read by compose, which reads `deploy/.env`; every value had been coming from defaults (D-114).
  - API workers were publishing a jobs-only metric as 0.
- **CI** now brings up the metrics profile inside the ten-minute bring-up check. It checks both scrape targets and every rule, and backs up, restores and compares row counts.
- **Not yet shown:** the publish workflow runs for the first time after merge. The tunnel's healthcheck has not been seen passing against a live tunnel.

**Stage 11's software is built.** Its decisions are D-081 through D-093. The public read API under `/api/v1` serves:
- stations, with their hardware, liveness and heartbeats, located no more precisely than each declared (D-082);
- the satellite catalogue and its transmitters;
- upcoming passes, and scheduling decisions — scheduled and skipped — with their reasons;
- observation history at each report's latest revision, and simulator runs;
- `reliability` and `aggregates`, which answer `not_yet_computed` and publish no number (D-086).

Pass, assignment and observation windows leave widened to whole minutes and their angles as whole degrees, so a public schedule cannot be inverted into a station's exact position (D-093).

The dashboard is served from the platform's own origin (D-081, D-091). It shows:
- a station map that works without tiles (D-092);
- the station list with liveness and a simulated badge;
- for a selected station, what it is listening to and its upcoming assignments with their reasons.

`/metrics` needs a bearer token. `deploy/tools/verify_public_surface.py` checks the exit criterion from outside.

**Rehearsed locally on 2026-09-14.** `docker compose --profile sim up --build` on a laptop registered a virtual station through the reference client, generated and scheduled its passes, and served it on the dashboard. The verifier passed every check that can run against `localhost`; its transcript is in D-088, labelled as the rehearsal it is.

**The Phase 1 exit criterion was met on 2026-09-14.**
- **Deployment:** `dash.meridian.org.in` is routed through a Cloudflare tunnel to `api:8000`, with the edge rate-limit rule on.
- **Check:** `deploy/tools/verify_public_surface.py --burst 150` passed all five checks from a mobile network outside the one the stack ran on. Its transcript is in D-088.
- **Host:** a laptop running `docker compose --profile public --profile sim`, because there is no Pi yet. The dashboard is online only while a host runs that profile; moving it to the station is hardware work.
- **Bug found:** the public run exposed a platform bug. A request's writes were committed only after its response was sent, so a newly registered station's first heartbeat was refused. It is fixed and tested, and the re-run shows that heartbeat accepted.

The rest of this section is the 2026-08-12 snapshot, left as written.

**Stages 0–10 are done.** Stage 0's specification gaps are closed as decisions D-023 through D-032; the store, the shared MSP infrastructure and the registry are in place; orbit propagation and the element-set archive shipped with pass identity; and pass generation now feeds the two baseline schedulers.

**All four MSP endpoints serve.** `/time`, `/register`, `/heartbeat` and `/observations`, one module each under `meridian.api.msp`. A registered station holds assignments across a reboot, executes them, and delivers the result from a durable on-disk queue that survives an outage at any point — D-070 through D-073 record the decisions that took.

**The simulator is real, and something finally produces observations.** A deterministic fleet registers over MSP through the reference client, is scheduled real passes over real orbital geometry, and reports what it heard — with five faults that can be injected as reproducibly as a clean run. D-075 through D-080 record what that took, including the correction to this document's own seed formula: a station's identity comes from its index, not from a `station_id` the platform has not minted yet. `meridian catalogue load` arrived with it, because nothing could put a satellite in the database before.

**Stage 11 is next** — the public read API and the dashboard, and with them the Phase 1 exit criterion: a virtual station visible on the public site from outside the network it runs on. `meridian.prediction` and `meridian.reliability` are still interfaces and nothing else, which is deliberate: `CLAUDE.md` asks that they not be scaffolded ahead of the stage that needs them. The receiver and decoder behind the client's execution seam remain Stage 13 — `execution.NullExecutor` still has no radio and still reports nothing.

---

# Stage 0 — Resolve specification gaps

Before implementing endpoints, close the protocol contradictions that would otherwise cause rewrites.

## Learn

- API contract design;
- protocol versioning;
- idempotency and retry semantics;
- distributed-system failure cases;
- database transactions and concurrency;
- difference between an identifier, revision, hash, and idempotency key.

## Decide and document

### Registration recovery

A registration response contains the only copy of the bearer token. If the database commit succeeds but the response is lost, the invite is consumed and the client has no token.

Choose one recovery mechanism, such as:

- a registration idempotency key and recoverable pending registration;
- or an operator-issued replacement invite;
- or a short-lived registration recovery secret.

Do not implement registration until this is specified.

### Re-registration after `401`

MSP currently suggests re-registering after unauthorized access, but invites are single-use. Specify whether:

- the operator issues another invite;
- the platform supports credential rotation;
- or a separate recovery credential exists.

### Clock-offset sign

Define one convention everywhere:

```text
clock_offset = station clock - platform clock
```

or:

```text
clock_offset = platform clock - station clock
```

Update the formula, client, API documentation, tests, and timing analysis together.

### Assignment delivery policy

Define:

- how far into the future assignments are returned;
- whether held assignments are redelivered;
- how lost heartbeat responses recover;
- how many assignments remain pending after the response limit of eight;
- when assignments are eligible for reissue;
- whether Phase 2 adds a `revoked` state.

### Observation identity

Define a stable public `observation_id`. The database has internal revision information, but the MSP acknowledgement requires an identifier.

### Missing heartbeat fields

Add decisions for:

- storing `listening.mode`;
- propagating `simulated` to heartbeats;
- maximum health-object size;
- request-size limits.

### Open decisions

Resolve the existing open questions:

- product upload inline versus object storage/pre-signed URL;
- heartbeat polling versus pushed assignments;
- how a station declares a known horizon obstruction;
- maximum Doppler sample count versus compressed curve representation.

## Deliverable

A new accepted decision entry for every resolved point, followed by MSP and data-model updates.

## Completion gate

A registration, heartbeat, assignment, and observation lifecycle can be explained without undefined recovery behaviour.

---

# Stage 1 — Repair the development foundation

The current repository has a good skeleton, but the clean-database CI path is incomplete.

## Learn

- `uv` workspaces;
- Python `src/` layouts;
- Hatchling packaging;
- Ruff and strict Mypy;
- Pytest fixtures and markers;
- GitHub Actions service containers;
- Docker Compose dependency and health checks;
- Alembic revision flow.

## Implement

### Fix migration execution in CI

The CI starts TimescaleDB and runs tests, but does not apply migrations first.

Add:

```text
start TimescaleDB
    ↓
alembic upgrade head
    ↓
run integration tests
```

### Add migration lifecycle tests

Test:

- empty database → latest schema;
- applying migrations twice is safe at the Alembic level;
- expected views and constraints exist;
- revisions are in the correct order;
- downgrade behaviour is explicitly unsupported if that remains the policy.

### Fix executable mismatches

Currently declared but absent:

- `meridian.cli:main`;
- `meridian_sim.station`.

The README also contains an obsolete simulator module path.

Initially, add executable shells that fail with clear “not implemented” messages, then replace them in later stages.

### Deployment hygiene

Add:

- `.dockerignore`;
- pinned container versions instead of floating `latest` tags;
- image-build CI;
- dependency lock verification;
- Compose configuration validation;
- a Docker image smoke test.

### Improve test organization

Use:

```text
tests/
├── unit/
├── integration/
├── msp_conformance/
└── e2e/
```

Make commands explicit:

```sh
uv run pytest -m "not integration and not e2e"
uv run pytest -m integration
uv run pytest -m e2e
```

## Completion gate

A clean checkout can:

1. install dependencies;
2. start TimescaleDB;
3. apply all migrations;
4. pass lint, format, types, unit tests, and integration tests;
5. build the API image.

---

# Stage 2 — Implement the SQL access layer

Complete the store before adding business logic to API routes.

## Learn

- PostgreSQL transactions;
- Psycopg 3 connection pools;
- parameterized SQL;
- row locking;
- transaction isolation;
- TimescaleDB hypertables;
- PostgreSQL arrays and JSON;
- frozen dataclasses as persistence results;
- repository/service separation without an ORM.

## Implement

Suggested structure:

```text
platform/src/meridian/store/
├── __init__.py
├── pool.py
├── invites.py
├── stations.py
├── satellites.py
├── passes.py
├── assignments.py
├── observations.py
└── heartbeats.py
```

### Database pool

Create one Psycopg connection pool in the FastAPI lifespan:

```mermaid
sequenceDiagram
    participant U as Uvicorn
    participant A as FastAPI
    participant P as Psycopg pool
    participant D as PostgreSQL

    U->>A: Application startup
    A->>P: Open pool
    P->>D: Establish connections
    A-->>U: Ready
    U->>A: Application shutdown
    A->>P: Close pool
```

Replace per-request direct connections where appropriate, including health checks.

### Store functions

Implement narrow operations, for example:

- lock and consume an invite;
- create a station and capabilities;
- find a station by token hash;
- append a heartbeat;
- update station liveness;
- list assignments due for a station;
- transition assignment state;
- insert or retrieve an observation revision;
- select public station summaries.

Do not place domain decisions in SQL store functions. Store functions should persist and retrieve; registry, observations, orbit, scheduler, and reliability services make decisions.

### Transaction boundaries

Create explicit transactions for:

- registration;
- heartbeat and assignment reconciliation;
- observation revision and assignment completion;
- pass generation;
- schedule publication.

## Tests

Against real PostgreSQL/TimescaleDB:

- transaction rollback;
- concurrent invite consumption;
- concurrent observation revisions;
- connection pool startup/shutdown;
- malformed client timestamps;
- correct simulation provenance;
- no plaintext tokens in storage.

## Completion gate

Every operational table can be read and written through typed store functions without API code containing SQL.

---

# Stage 3 — Implement shared MSP infrastructure

Do this once before writing individual endpoints.

## Learn

- FastAPI routers and dependencies;
- Pydantic v2 models;
- HTTP authentication;
- exception handlers;
- protocol content negotiation/versioning;
- stable machine-readable errors;
- API contract testing;
- rate limiting;
- secret-safe logging.

## Implement

Suggested structure:

```text
platform/src/meridian/api/
├── app.py
├── dependencies.py
├── errors.py
├── versioning.py
├── models/
│   ├── common.py
│   ├── registration.py
│   ├── heartbeat.py
│   ├── assignments.py
│   └── observations.py
├── msp.py
└── public.py
```

### Version parsing

For every `/msp/v0/*` endpoint:

- require `MSP-Version`;
- reject missing or malformed versions;
- reject unsupported major versions;
- accept compatible minor versions under major `0`.

### Fixed errors

All MSP errors must have exactly:

```json
{
  "error": "stable_code",
  "message": "Human-readable explanation"
}
```

Replace FastAPI’s default `422` response with MSP’s `400 malformed`.

Map:

- validation failures;
- malformed JSON;
- authentication failures;
- missing assignments;
- rate limits;
- internal errors.

Do not expose stack traces, SQL, invite tokens, or bearer tokens.

### Request limits

Set bounded sizes for:

- health JSON;
- product metadata;
- Doppler arrays;
- registration fields;
- overall request body.

### Observability

Add low-cardinality metrics:

- request count by endpoint and status;
- request latency;
- stable MSP error code;
- heartbeat ingestion count;
- observation ingestion count;
- registration success/failure count.

Never use station IDs, satellite IDs, or tokens as Prometheus labels unless cardinality is tightly controlled.

## Tests

Create golden protocol fixtures and exact-shape tests.

Every endpoint should be tested for:

- missing version;
- malformed version;
- unsupported major;
- malformed JSON;
- wrong field type;
- unexpected field policy;
- internal failure;
- exact error body;
- no secret leakage.

## Completion gate

A new MSP endpoint can be added without recreating versioning, authentication, validation, error, logging, or metrics behaviour.

---

# Stage 4 — Implement time and registration

These are the first complete MSP operations.

## 4.1 Time endpoint

### Platform

Implement:

```http
GET /msp/v0/time
MSP-Version: 0.1
```

Response:

```json
{
  "server_time": "2026-08-02T12:34:56.123Z"
}
```

It should:

- require protocol version;
- require no authentication;
- access no database;
- return UTC.

### Client

Implement a shared `httpx` transport and clock estimator.

Estimate clock offset using the local send/receive midpoint:

```text
local midpoint = sent_at + RTT / 2
offset = server_time - local midpoint
uncertainty ≥ RTT / 2
```

Use whichever sign convention Stage 0 accepts.

Never represent unknown clock uncertainty as zero.

---

## 4.2 Invite CLI

Implement:

```sh
meridian invite create
meridian invite list
meridian invite revoke
```

Invite requirements:

- generated with `secrets`;
- only hashes stored;
- optional expiry;
- human-readable label;
- one-time consumption;
- plaintext displayed only once.

Implement environment bootstrap so `REGISTRATION_INVITE_TOKEN` seeds one invite in a new database without overwriting or recreating consumed invites.

---

## 4.3 Registration

### Registry service

Implement a concrete registry class behind the existing protocol.

Responsibilities:

- validate invite;
- generate station ID;
- generate opaque bearer token;
- hash bearer token with the selected pepper scheme;
- insert station and capabilities;
- consume invite atomically;
- return plaintext bearer token once.

### API

Implement:

```http
POST /msp/v0/register
```

Validate:

- name and operator;
- latitude, longitude, and required altitude;
- capabilities;
- frequency ranges in integer Hz;
- client implementation and version;
- top-level `simulated`;
- simulator run ID and seed when simulated.

Simulation provenance must come from registration and become authoritative. Later observation payloads must not be allowed to override it.

### Client

Implement:

- registration payload construction;
- atomic credential persistence;
- restricted file permissions where supported;
- safe replacement of old credentials;
- no invite retention after success;
- Stage 0 recovery semantics;
- actionable handling of invalid or expired invites.

## Completion gate

A fresh software client can:

1. query platform time;
2. use a one-time invite;
3. register;
4. restart;
5. reuse its stored station identity and bearer token.

---

# Stage 5 — Implement authentication and registry health

## Learn

- bearer authentication;
- cryptographic random generation;
- secure hashing and peppers;
- constant-time comparison;
- token revocation;
- liveness versus reported state;
- interval-overlap queries.

## Implement

### Authentication

For protected MSP endpoints:

- parse `Authorization: Bearer …`;
- hash the supplied token;
- use constant-time comparison where direct comparison applies;
- reject missing, invalid, revoked, or deleted-station tokens;
- reject using one station’s token with another station ID;
- never reveal whether a particular station exists.

### Registry operations

Implement:

```python
authenticate()
liveness()
was_listening()
```

Liveness:

- `never_seen`: no heartbeat;
- `online`: heartbeat age below stale threshold;
- `stale`: two missed heartbeat intervals;
- `offline`: three missed heartbeat intervals.

`was_listening()` must prove overlap with:

- the pass time;
- the satellite;
- the center frequency;
- a valid station assignment.

This method becomes the only authority reliability uses to classify absence.

### Background liveness process

Choose one:

- derive liveness dynamically when queried;
- or update it through a periodic background job.

Dynamic calculation avoids stale stored values. A periodic job is still useful for alerts and status transitions.

## Completion gate

Token revocation is immediate, liveness is deterministic, and listening evidence can be answered from heartbeat history.

---

# Stage 6 — Implement orbit propagation and archive

This can be developed independently after the store interface stabilizes.

## Learn

- TLE/element-set format;
- SGP4;
- Skyfield;
- UTC and Julian dates;
- TEME, ECEF, and topocentric coordinate frames;
- azimuth, elevation, range, and range rate;
- horizon crossing detection;
- numerical bisection;
- Doppler shift;
- property-based and reference-data testing.

## Implement

Suggested structure:

```text
platform/src/meridian/orbit/
├── types.py
├── service.py
├── skyfield_service.py
├── archive.py
├── sources.py
└── uncertainty.py
```

### Element-set archive

Implement append-only storage:

- satellite ID;
- epoch;
- TLE lines;
- source;
- retrieval time;
- provenance;
- content hash.

Never overwrite old element sets. Historical sets are needed for timing-error analysis.

External retrieval must not become a runtime dependency. The system should continue using the local archive during network outages.

### Orbit service

Implement all current protocol methods:

- `pass_windows()`;
- `look_angles()`;
- `doppler_curve()`;
- `timing_uncertainty()`;
- `element_set_divergence()`.

### Pass search

Use:

1. coarse elevation sampling;
2. crossing detection;
3. bisection refinement;
4. maximum elevation search;
5. explicit elevation floor.

### Azimuth continuity

Unwrap azimuth over a pass so a north crossing does not appear as a full rotation.

### Phase 1 uncertainty

Use a documented, conservative nonzero prior. Store the method name with every result.

### Tests

Use published/reference pass predictions rather than only self-generated values.

Test:

- known satellite and site;
- UTC enforcement;
- horizon crossings;
- short low-elevation passes;
- azimuth north crossing;
- element-set age;
- old versus new element-set divergence;
- Doppler sign;
- frame-conversion sensitivity;
- empty intervals;
- decayed or invalid element sets.

## Completion gate

Given a local element set and ground site, Meridian can independently generate reproducible pass windows, pointing samples, Doppler samples, and uncertainty.

---

# Stage 7 — Generate passes and baseline assignments

## Learn

- job design;
- idempotent batch processing;
- scheduling horizons;
- interval conflicts;
- station capability matching;
- deterministic tie-breaking;
- explainable decisions.

## Implement

### Pass-generation job

For every active station/satellite/transmitter combination:

1. select the appropriate element set;
2. confirm station frequency capability;
3. generate passes for a planning horizon;
4. store the element-set ID and elevation threshold;
5. copy simulation provenance;
6. avoid duplicate windows;
7. record uncertainty.

Expose through CLI:

```sh
meridian passes generate --from ... --to ...
```

Later it can run periodically inside a scheduler worker.

### Baseline scheduler

Implement configuration A first:

- rank by maximum elevation;
- reject overlapping passes;
- respect station frequency capabilities;
- include assignment-window widening;
- include deterministic tie-breaking.

Then implement configuration B:

- elevation plus operator priority.

For every candidate, record:

- selected or skipped;
- reason;
- score;
- conflicting assignment if relevant;
- configuration;
- input prediction version.

The reasoning must be generated during scheduling, not reconstructed later.

### Assignment state

Use:

```mermaid
stateDiagram-v2
    [*] --> issued
    issued --> held
    held --> in_progress
    in_progress --> reported
    issued --> expired
    held --> expired
    in_progress --> reported
```

Do not infer `not_attempted` merely because an assignment disappeared from a heartbeat.

## Completion gate

The platform can generate future passes and issue a valid, explained, non-overlapping assignment schedule without external services.

---

# Stage 8 — Implement heartbeat and assignment delivery

## Learn

- polling protocols;
- reconciliation;
- state machines;
- retries and replay safety;
- race conditions;
- platform-clock versus client-clock timestamps.

## Platform implementation

Implement:

```http
POST /msp/v0/heartbeat
```

In one transaction:

1. authenticate station;
2. validate heartbeat;
3. record `received_at` using platform time;
4. preserve station `sent_at`;
5. copy `simulated` from registry;
6. update station heartbeat information;
7. reconcile held assignments;
8. transition valid assignment states;
9. expire eligible old assignments;
10. return due assignments.

Response requirements:

- sorted by start time;
- maximum eight assignments;
- includes server time;
- includes complete execution information;
- includes the exact element set used;
- includes timing uncertainty;
- includes frequency, mode, priority, and predicted yield.

Unknown or foreign assignment IDs must not affect state.

## Client implementation

Build a reusable heartbeat loop that:

- uses the server-provided interval;
- sends `held_assignments`, including an empty array;
- persists assignments before accepting them;
- deduplicates by assignment ID;
- validates every assignment;
- continues holding work during network loss;
- never overlaps heartbeat requests;
- uses bounded exponential backoff and jitter;
- reports listening only while executing that assignment;
- updates clock estimates from server time.

Keep assignment execution separate from heartbeat networking. A temporary network outage must not cancel already downloaded work.

## Completion gate

A registered software client can receive, persist, hold, execute, and report the listening state of an assignment despite temporary platform unavailability.

---

# Stage 9 — Implement append-only observations

## Learn

- idempotency;
- canonical JSON;
- content hashes;
- append-only revisions;
- concurrent submissions;
- offline queues;
- eventual delivery.

## Platform implementation

Implement:

```http
POST /msp/v0/observations
```

### Validation

Check:

- assignment exists;
- assignment belongs to authenticated station;
- station and assignment agree;
- timestamps are ordered;
- `started_at` is within the accepted historical/future range;
- outcome is valid;
- signal fields are consistent;
- Doppler and products are bounded.

Derive rather than trust:

- satellite ID;
- simulation provenance;
- assignment relationship.

### Revision behaviour

For first submission:

- create revision 1;
- mark assignment reported;
- return `superseded: false`.

For an identical retry:

- return existing acknowledgement;
- insert nothing.

For changed content:

- append revision `n + 1`;
- preserve earlier revisions;
- return `superseded: true`.

Serialize content canonically before hashing. Define handling for:

- key ordering;
- timestamp format;
- numeric values;
- omitted fields versus `null`;
- array ordering.

Use a row or advisory lock to prevent concurrent duplicate revisions.

## Client implementation

Add a durable observation queue:

```text
assignment completes
    ↓
write observation to local queue
    ↓
attempt upload
    ↓
validate acknowledgement
    ↓
remove from queue
```

Requirements:

- persist before upload;
- retain original timestamps;
- survive process restart;
- retry transport, `429`, and `500`;
- stop automatic retries for permanent protocol errors;
- retain failed payloads for diagnosis;
- tolerate lost acknowledgements through platform idempotency.

A declined assignment creates no observation. `not_attempted` means it was held but execution never began.

## Completion gate

Stopping either platform or client at any point cannot create duplicate current observations or lose a completed result.

---

# Stage 10 — Complete the deterministic simulator

The simulator must exercise the real client and protocol, not platform internals.

## Learn

- deterministic pseudo-random generation;
- deriving independent per-station seeds;
- scenario modeling;
- discrete state machines;
- reproducible simulation;
- fault injection.

## Implement

Suggested structure:

```text
simulator/src/meridian_sim/
├── __init__.py
├── station.py
├── scenarios.py
├── outcomes.py
├── faults.py
└── config.py
```

### Reuse the reference client

The simulator should depend on:

```text
meridian-sim → meridian-client → HTTP → platform
```

It must not:

- import `meridian.store`;
- query PostgreSQL;
- call platform service objects;
- use hidden simulator-only endpoints.

### Deterministic behavior

Inputs:

- master seed;
- run ID;
- station count;
- capability profile;
- outcome model;
- fault scenario.

Derive independent streams:

```text
station_seed = deterministic_hash(master_seed, station_id)
```

Increasing station count must not alter station 1’s behavior.

### Simulate

- registration;
- heartbeat states;
- assignment acceptance and decline;
- listening;
- processing;
- successful decode;
- signal without decode;
- no signal;
- abort;
- not attempted;
- network interruption;
- process restart;
- token revocation;
- delayed observation upload.

Always register with:

```json
{
  "simulated": true,
  "simulator_run_id": "...",
  "seed": 4471
}
```

### CLI

Support:

```sh
python -m meridian_sim.station \
  --count 1 \
  --seed 4471 \
  --base-url http://api:8000
```

## Tests

- same seed produces identical canonical observations;
- different seed changes outcomes;
- station 1 remains unchanged when count increases;
- every generated row remains simulated;
- no database dependency;
- restart preserves credentials and queues;
- all MSP operations pass conformance fixtures.

## Completion gate

`docker compose --profile sim up` registers a virtual station, receives an assignment, submits an observation, and keeps simulation provenance at every layer.

---

# Stage 11 — Public API and dashboard

Implement this after there is real data to display.

## Learn

### Backend

- read-only REST API design;
- pagination and filtering;
- response schemas;
- cache headers;
- WebSocket or server-sent event tradeoffs.

### Frontend

No dashboard stack has been accepted yet. Make and document that decision.

A reasonable interactive stack would be:

- TypeScript;
- Vite;
- React;
- Leaflet for the station map;
- a lightweight chart library.

A lower-complexity alternative is FastAPI templates plus HTMX. Choose based on required interactivity and existing team knowledge, not fashion.

## Public API

Implement read endpoints for:

- stations;
- station details and capabilities;
- current liveness;
- recent heartbeats;
- satellites and transmitters;
- upcoming passes;
- assignments and reasons;
- current/recent observations;
- aggregate metrics;
- reliability summaries;
- simulator runs.

Every applicable response must include `simulated`.

Do not expose:

- tokens;
- invite hashes;
- sensitive operator data;
- internal health payloads without filtering;
- unrestricted raw station coordinates if privacy policy later requires approximation.

## Dashboard sequence

### First dashboard

- public station map;
- online/stale/offline status;
- simulated badge;
- last heartbeat;
- upcoming assignments;
- current listening state.

This satisfies the first major demonstrable milestone.

### Later views

- pass queue;
- scheduling reason;
- observation history — *built in Stage 24 as a station's recent receptions, simulated ones badged*;
- predicted versus actual outcomes;
- element-set age and uncertainty;
- reliability — *a station's capture rate with its interval and count, built in Stage 24; the network's figures and the loss budget are not shown*;
- loss budget;
- model calibration;
- simulated-versus-measured filtering.

## Completion gate

A simulated station is visible from outside the local network and clearly labelled simulated.

---

# Stage 12 — Complete deployment and monitoring

## Learn

- Docker Compose profiles;
- multi-stage images;
- multi-architecture builds;
- Prometheus metrics;
- Grafana provisioning;
- alert rules;
- secure tunnels;
- backup and restore;
- log rotation;
- secret management.

## Implement

### Compose stack

Required dependency flow:

```mermaid
flowchart TD
    DB[TimescaleDB] --> M[Migrations]
    M --> API[Platform API]
    API --> S[Simulator profile]
    API --> P[Prometheus]
    P --> G[Grafana]
    API --> T[Optional secure tunnel]
    API --> D[Dashboard]
```

### Prometheus metrics

Add domain metrics:

- station liveness counts;
- heartbeat ingestion delay;
- observation submission delay;
- assignments by state;
- pass-generation duration;
- scheduler runtime;
- scheduler candidate count;
- protocol errors;
- database pool utilization;
- confirmed misses;
- indeterminate outcomes;
- loss-budget remaining.

### Grafana

Provision from version-controlled files:

- data source;
- dashboards;
- alert rules;
- notification configuration templates.

### Alerts

At minimum:

- API unavailable;
- database unavailable;
- station stale/offline;
- heartbeat ingestion stopped;
- migration failure;
- scheduler not running;
- observation queue growing;
- loss-budget threshold reached.

### Operations

Implement documented commands for:

- backup;
- restore;
- invite creation;
- migration status;
- pass generation;
- scheduler execution;
- data snapshot;
- simulator execution;
- report generation.

## Completion gate

A clean machine can bring up the complete software stack within ten minutes, and an operator can understand failures through health checks, metrics, logs, and alerts.

---

# Stage 13 — Software-side receiver and decoder integration

This remains software work even though physical devices are excluded.

## Learn

- process boundaries;
- subprocess supervision;
- IPC;
- GNU Radio/SatDump execution models;
- file and stream lifecycle;
- timeout and cancellation;
- receive-only safety constraints.

## Implement interfaces

Inside the station client, define interfaces such as:

```python
class Receiver(Protocol):
    ...

class Decoder(Protocol):
    ...

class RotatorController(Protocol):
    ...
```

Provide:

- simulated receiver;
- file-replay receiver;
- null rotator;
- subprocess decoder adapter;
- optional standard-protocol rotator adapter.

Do not implement:

- RF transmit paths;
- error-correcting codes;
- demodulators already provided by established tools;
- rotator wire protocols.

GPL tools must run as separate processes. Do not copy or link GPL source into the Apache-2.0 Python distributions.

## Execution pipeline

```mermaid
flowchart TD
    A[Held assignment] --> B[Prepare receiver]
    B --> C[Start capture at widened start time]
    C --> D[Track assignment and listening state]
    D --> E[Stop capture]
    E --> F[Run decoder subprocess]
    F --> G[Extract result metrics]
    G --> H[Create observation]
    H --> I[Durable upload queue]
```

Use simulated and file-replay adapters for automated tests. Physical adapters can remain unvalidated in this software-only plan.

## Completion gate

The station client can execute an assignment through a simulated or recorded-data pipeline and produce a valid observation without knowing anything about PostgreSQL.

---

# Stage 14 — External archive ingest

Only begin after Meridian works independently.

**Scope, from D-132.** This stage builds *the* ingest subsystem, and it is not only for other people's observation archives. Published environmental and space-weather products arrive through the same adapters, under the same provenance rules, for the features D-131 makes candidates. Stage 31 adds those sources; it does not add a second subsystem. Nothing here becomes a runtime dependency of scheduling or reception, whatever the payload.

## Learn

- ETL design;
- source provenance;
- rate limiting;
- resumable downloads;
- immutable raw data;
- schema normalization;
- licensing and attribution;
- selection bias.

## Implement

Create:

```text
ingest/
├── adapters/
├── raw/
├── normalize/
├── manifests/
└── tests/
```

For every source, record:

- source name;
- original identifier;
- retrieval timestamp;
- source version;
- licence;
- checksum;
- transformation version.

The adapter must:

1. download into immutable raw storage;
2. validate and hash;
3. normalize independently;
4. load normalized records;
5. never overwrite original data;
6. never become required by the operational scheduler.

### Access constraints, recorded per source

Sources differ in what they demand before they will answer, and the adapter records which case it is (D-132):

- a **free key**, with requests counted against it — the adapter rate-limits itself and surfaces its remaining budget rather than discovering the limit by being refused;
- **registration** before a download is permitted, with credentials held as secrets;
- **no key at all**.

Keys and credentials are secrets: never committed, per `GIT-WORKFLOW.md` Rule 4, and supplied the way every other secret is.

### Tiles are not measurements

Several sources publish both a data product and pre-rendered map tiles. **No derived number is ever computed by sampling a tile** (D-133): tiles may be stored and displayed, and values come from the data product. An adapter that can only obtain tiles for a quantity has not obtained that quantity.

### Attribution before retrieval

Each source class has an `ATTRIBUTION.md` entry — source, licence, terms of use — **before the first retrieval from it**, not after (D-134). Terms are recorded separately from licence because they decide what the evidence dataset may republish (D-136).

If implementation is informed by another project’s source, update `ATTRIBUTION.md` in the same change. Never copy GPL/AGPL source.

## Completion gate

An archive snapshot can be downloaded once, then repeatedly normalized and evaluated without network access.

---

# Stage 15 — Dataset snapshots and labeling

Prediction work must not begin directly against mutable production tables.

## Learn

- dataset versioning;
- data leakage;
- temporal feature computation;
- outcome taxonomy;
- selection bias;
- content-addressed snapshots;
- reproducible pipelines.

## Implement

Create immutable evaluation snapshots containing:

- observations;
- geometrically available passes;
- element sets and epochs;
- station capabilities effective at the time;
- priorities;
- heartbeats and listening evidence;
- simulation flags;
- outcome labels;
- exclusion reasons.

### Outcome labeling

Distinguish:

- successful reception;
- signal but no decode;
- confirmed miss;
- satellite silent;
- satellite state indeterminate;
- station unavailable;
- station not confirmed listening;
- cancelled/revoked assignment;
- simulated observation.

Only call something a confirmed miss when `Registry.was_listening()` proves it.

Stage 26 adds the reception verdict's label here, as D-106 settles it. Stage 27's diagnosed causes reuse these labels' names where the two overlap rather than coining a second vocabulary, and Stage 30 builds on this manifest rather than defining another.

### Snapshot manifest

Include:

- snapshot ID;
- content hash;
- schema version;
- row counts;
- date range;
- source provenance;
- transformation version;
- simulation status.

## Completion gate

The same raw snapshot and transformation configuration always produce the same evaluation dataset hash.

---

# Stage 16 — Completeness and selection-bias tooling

This must precede model claims.

## Learn

- missing-not-at-random data;
- propensity scores;
- inverse-propensity weighting;
- overlap and positivity;
- effective sample size;
- sensitivity analysis.

## Implement

### Geometric opportunity denominator

Generate all geometrically available passes independently of archive observations.

Compute:

```text
completeness =
    observed eligible passes /
    geometrically available eligible passes
```

Calculate per station-day.

### Near-complete windows

Use a configurable threshold, initially `0.8`, for the primary retrospective evaluation.

Report:

- completeness distribution;
- retained and excluded station-days;
- sensitivity at multiple thresholds.

### Inverse-propensity weighting

Estimate:

```text
P(pass observed | historical policy information)
```

Do not include future outcome information.

Report:

- weighted and unweighted estimates;
- overlap diagnostics;
- weight distribution;
- clipping/floor policy;
- effective sample size:

```text
(Σw)² / Σ(w²)
```

## Completion gate

Every archive-derived result automatically includes completeness information and, where relevant, IPW diagnostics.

---

# Stage 17 — Prediction and learned profiles

## Learn

- feature engineering;
- temporal train/test splits;
- probability models;
- calibration;
- Brier score;
- cold-start handling;
- model artifact versioning;
- rolling-origin evaluation.

Add numerical/ML dependencies only now. A simple interpretable model should be the first choice, such as regularized logistic regression, before complex models.

## Implement features

### Geometry

- maximum elevation;
- pass duration;
- acquisition and loss azimuth;
- azimuth trajectory;
- element-set age.

### Station history

- recent health;
- recent decode rate;
- frequency-band history;
- per-satellite history.

### Learned environment

- horizon profile by azimuth;
- interference/noise profile by azimuth and hour;
- historical timing error;
- element-set divergence.

### Cold start

A new station must explicitly fall back to geometry-only prediction.

Test:

- new station;
- unseen satellite;
- missing interference history;
- missing health history.

## Model configurations

Implement by configuration, not code edits:

| Configuration | Inputs |
|---|---|
| A | Elevation only |
| B | Elevation plus priority |
| C | Project-derived features only |
| D | All combined |

Priority should remain a scheduling/objective weight rather than being misrepresented as a physical reception feature.

## Temporal evaluation

Use:

```text
past → train
later → validation
latest untouched interval → test
```

Never use random shuffled observation splits.

All learned transformations must fit on training data only.

## Calibration

Produce:

- probabilities bounded to `[0, 1]`;
- Brier score;
- training-period base-rate comparison;
- reliability diagram;
- calibration by station;
- calibration by band;
- calibration by element-set age;
- sample sizes and confidence intervals.

## Completion gate

Configurations A–D run from one config interface, use temporal splits, handle cold start, and produce reproducible calibrated probabilities.

---

# Stage 18 — Constrained scheduler

Do this after prediction because the scheduler consumes prediction outputs.

## Learn

- interval scheduling;
- mixed-integer optimization;
- objective functions;
- constraints;
- solver status and time limits;
- deterministic scheduling;
- retrospective oracle evaluation.

Select and document a solver at this stage. Do not build an optimizer manually if a maintained library provides the required model.

## Implement

### Constraints

- one station cannot execute overlapping assignments;
- include antenna slew and settling time;
- station must support frequency/mode;
- assignment must fit operational availability;
- pass must use an active transmitter;
- assignment windows include timing uncertainty;
- failed/offline stations receive no assignments.

### Objective

Combine:

- predicted successful yield;
- decoded frame estimate;
- operator priority;
- optional fairness or coverage terms.

Keep each term visible and configurable.

### Explanations

For selected and rejected candidates, record:

- score;
- prediction;
- priority;
- conflicts;
- active constraints;
- selected alternative;
- configuration and model version.

### Reissue

Implement the Stage 0 lifecycle decision for reassignment when a station declines or goes offline.

### Oracle

Implement a retrospective, nondeployable upper bound using known outcomes. It must obey the same physical and scheduling constraints.

## Evaluation

Give every scheduler:

- the same candidates;
- the same constraints;
- the same horizon;
- the same station state;
- the same runtime limit.

Compare:

- A;
- B;
- C;
- D;
- oracle upper bound.

The primary contribution is:

```text
D − B
```

not D minus the weakest possible baseline.

## Completion gate

The optimized scheduler always emits a constraint-valid schedule, records its reasoning, and can be compared reproducibly against baselines and an oracle.

---

# Stage 19 — Complete deferred storage

Implement tables only when their producers and consumers exist.

## Add

### `noise_measurements`

Raw measurements with:

- station;
- time;
- center frequency;
- bandwidth;
- azimuth;
- value;
- provenance;
- simulated.

Stage 25 adds observation-sourced rows from each reception's noise floor. Settle the unit here: the documented `noise_floor_dbm` presumes a calibration this roadmap excludes (D-104).

### `interference_profiles`

Derived and versioned from noise measurements. Consumed by Stage 27's loss diagnosis as well as by Stage 17, and `horizon_profiles` below likewise.

### `horizon_profiles`

Learned or declared profiles with:

- azimuth bin;
- minimum usable elevation;
- source/method;
- training interval;
- model/version;
- simulated status.

Keep declared obstruction and learned profile distinguishable.

### `products`

After upload semantics are settled:

- observation relationship;
- type;
- checksum;
- size;
- storage location;
- creation time;
- simulated provenance.

### Analytical views

- pass completeness;
- element-set divergence;
- timing error;
- current reliability indicators;
- scheduler performance.

### Retention and aggregates

Before deleting full-resolution heartbeats:

1. define required reliability queries;
2. create downsampled continuous aggregates;
3. verify aggregate completeness;
4. only then introduce retention.

## Completion gate

Every deferred table has an active producer, consumer, provenance policy, migration test, and retention decision.

---

# Stage 20 — Reliability and loss accounting

## Learn

- SLIs and SLOs;
- error/loss budgets;
- event classification;
- reliability windows;
- failure detection;
- false positives;
- incident timelines.

## Implement

### Miss classification

Centralize in `meridian.reliability`.

A pass counts as missed only if:

- it was assigned;
- the assignment was executable;
- registry evidence proves listening;
- satellite silence was not established;
- no successful observation exists.

Do not treat:

- no heartbeat;
- station offline;
- declined assignment;
- absent observation;
- cancelled schedule

as equivalent to a confirmed reception miss.

Stage 27 attributes a cause to each loss on top of this classification. It calls the classification; it never restates it.

### SLIs

Implement:

- pass capture rate;
- confirmed miss rate;
- station availability;
- assignment completion rate;
- observation submission delay;
- schedule execution rate;
- failure detection latency.

### Irrecoverable loss budget

Unlike an HTTP request, a missed satellite pass cannot be retried. Record every debit with:

- pass;
- station;
- reason;
- evidence;
- simulation status;
- timestamp;
- budget impact.

### SLOs

Make thresholds configurable and documented. Keep simulated and measured SLOs separate.

## Completion gate

Every reliability number can be traced back to assignments, observations, and heartbeat evidence.

---

# Stage 21 — Failure injection and scale simulation

## Learn

- chaos testing;
- deterministic fault injection;
- failure detection latency;
- recovery testing;
- load testing;
- long-duration test design.

## Implement faults

Simulate:

- station disconnect;
- heartbeat delay;
- network partition;
- observation upload delay;
- client restart;
- platform restart;
- database restart;
- invalid token;
- clock drift;
- degraded decoder;
- assignment rejection;
- slow API;
- scheduler failure.

Stage 25 adds four faults with ground-truth causes — gradual signal degradation, new obstruction, interference and silent satellite — for the post-reception proofs. **Degraded decoder**, above, is Stage 27's negative control: it has no diagnosis category, so the correct answer to it is undetermined.

Record:

- fault type;
- target;
- seed;
- injection time;
- expected detection;
- alert time;
- replan time;
- recovery time.

Verify:

- offline detection within 90 seconds;
- no new assignments sent to failed station;
- scheduler replans;
- no false confirmed misses;
- recovery restores normal operation.

### Scale

Expand from:

1. one station;
2. five stations;
3. ten stations;
4. fifty stations.

Measure:

- heartbeat throughput;
- API latency;
- database pool pressure;
- assignment response latency;
- scheduler runtime;
- Prometheus cardinality;
- observation queue behavior.

### Long run

Run the complete software stack for 72 hours with simulated stations.

Record:

- crashes;
- restarts;
- alerts;
- false positives;
- data loss;
- queue growth;
- resource use.

## Completion gate

Fifty deterministic stations operate through real MSP, and injected failures are detected and handled without corrupting reliability metrics.

---

# Stage 22 — Reproducible evaluation and reports

## Learn

- experiment configuration;
- deterministic seeds;
- bootstrap confidence intervals;
- clustered data;
- report automation;
- artifact manifests.

## Analysis structure

Create:

```text
analysis/
├── configs/
├── snapshots/
├── features/
├── models/
├── scheduler/
├── reliability/
├── reports/
└── tests/
```

Prefer scripts/packages for final results. Notebooks may explore data, but final figures must be generated through deterministic commands.

## Every run records

- dataset snapshot ID and hash;
- config ID and hash;
- master seed;
- derived component seeds;
- code commit/version;
- dependency versions;
- temporal split;
- model artifact hash;
- solver version;
- sample size;
- exclusions;
- simulation status;
- generation time.

## Required reports

### Data

- provenance;
- snapshot manifest;
- outcome labels;
- exclusion reasons;
- completeness distribution;
- indeterminate fraction;
- silent-satellite exclusions.

### Prediction

- A–D metrics;
- Brier scores;
- base-rate comparison;
- reliability diagrams;
- segment calibration;
- cold-start results.

### Scheduling

- decoded frames;
- station-hours;
- frames per station-hour;
- selected pass counts;
- constraint violations;
- runtime;
- D minus B;
- oracle regret;
- confidence intervals.

### Orbit uncertainty

Calculate:

```text
timing error =
    actual first detection -
    predicted acquisition time
```

Report:

- error versus element-set age;
- error by orbital regime;
- 1σ empirical coverage;
- clock-uncertainty exclusions.

### Reliability

- pass capture rate;
- loss-budget history;
- failure detection distribution;
- scheduler replan time;
- 72-hour run results.

## Reproduction command

Provide one interface such as:

```sh
meridian evaluate \
  --snapshot snapshot-2026-08 \
  --config configs/model-d.toml \
  --seed 4471 \
  --output reports/run-001
```

No report command may silently fetch mutable external data.

## Completion gate

Every number and figure can be regenerated from a snapshot, configuration, seed, and code version.

---

# Stage 23 — Security and operational hardening

## Learn

- threat modeling;
- secret rotation;
- rate limiting;
- dependency and container scanning;
- backup verification;
- privacy;
- denial-of-service controls.

## Implement

### Security

- token revocation and rotation;
- invite expiry and withdrawal;
- per-endpoint rate limits;
- request-size limits;
- log redaction;
- dependency scanning;
- container vulnerability scanning;
- non-root containers;
- read-only filesystems where practical;
- database least-privilege users;
- tunnel authentication;
- CORS policy;
- dashboard content-security policy.

### Data protection

- backup schedule;
- restore drill;
- retention policy;
- public API privacy review;
- operator data minimization;
- immutable raw snapshots;
- checksum verification.

### Failure recovery

Document and test:

- database restore;
- lost client credentials;
- migration failure;
- corrupted client queue;
- interrupted observation upload;
- scheduler crash;
- platform restart during a pass.

## Completion gate

The complete software system has a documented threat model, tested restore procedure, safe credential lifecycle, bounded inputs, and no secret leakage.

---

# Stage 24 — Final software acceptance

The project is software-complete when all of the following are true.

## Operational path

- clean Compose startup under ten minutes;
- migrations complete automatically;
- API and database health are visible;
- invites can be created and revoked;
- stations can register securely;
- heartbeats update liveness;
- local element sets generate passes;
- scheduler creates assignments;
- client persists and executes assignments;
- observations survive retries and restarts;
- public dashboard shows stations and results;
- simulated data is always labelled.

## Intelligent path

- snapshots and feature generation are versioned;
- configurations A–D run without code changes;
- cold start is tested;
- only temporal evaluation is used;
- completeness and IPW are reported;
- calibration and Brier scores are produced;
- scheduler constraints are always validated;
- D is compared primarily against B;
- the oracle is clearly nondeployable.

## Reliability path

- absence is never automatically counted as a miss;
- liveness thresholds are enforced;
- loss-budget debits retain evidence;
- failures are detected within the target window;
- the scheduler avoids failed stations;
- fifty simulated stations work;
- the platform survives a 72-hour unattended simulation.

## Reproducibility path

- all dependencies and images are pinned;
- every dataset has a manifest and hash;
- every experiment has a config and seed;
- every result includes sample size and uncertainty;
- every figure is regenerated by a command;
- measured, archive-derived, and simulated results remain separate.

## Post-reception path

Added with Stages 25–30 (D-095). Those stages follow this one only so that no existing stage number moves; the project is not software-complete until their gates pass too.

- every measured reception carries a versioned, calibrated verdict;
- every loss has a diagnosed cause or says undetermined;
- receive-chain warnings precede failure on injected degradation;
- owner reports are delivered and regenerate to their recorded hash;
- the evidence dataset regenerates to an identical hash;
- simulator ground truth never reaches MSP or the platform database.

## Real-data path

Added with Stage 34, when external data first reached Meridian for real (D-320).

- external data reaches every module that reads it through meridian-ingest alone, and scheduling continues from what is stored when every source is unreachable.

## Demonstration

Added with Stage 35, when the dashboard first showed what the platform decides and why (D-330).

- a rehearsal of the demonstration shows every software step from the platform's own records, with every simulated figure labelled.

---

# Stage 25 — Reception evidence and ground-truth faults

Stages 25–30 add the post-reception layer — modules 13–17 in the submission list — decided on 2026-09-14 in D-094 to D-108. They are numbered after Stage 24 so that no stage other documents reference is renumbered, and they are listed here in dependency order:

```mermaid
flowchart TD
    S13[Stage 13 decoder integration] --> S25
    S19[Stage 19 deferred storage] --> S25
    S21[Stage 21 failure injection] --> S25
    S25[25 Reception evidence and faults] --> S26[26 Reception verdict]
    S15[Stage 15 snapshots] --> S26
    S17[Stage 17 calibration] --> S26
    S26 --> S27[27 Loss diagnosis]
    S20[Stage 20 miss classification] --> S27
    S27 --> S28[28 Station health watch]
    S12[Stage 12 alerts] --> S28
    S26 --> S29[29 Owner reports]
    S27 --> S29
    S28 --> S29
    S26 --> S30[30 Evidence dataset]
    S27 --> S30
    S22[Stage 22 reproducible reports] --> S30
```

This stage gives the later ones their evidence and their ground truth. Depends on Stages 9, 13, 19 and 21. D-103 was accepted, and its MSP 0.3 fields are specified, validated, stored and reported by Stage 13 (D-116).

## Learn

- estimating a noise floor outside a signal's band;
- what each decoder statistic actually measures;
- dBFS, receiver gain, and why a relative figure needs a fixed gain;
- additive protocol versioning;
- fault models with known ground truth;
- keeping a label out of the system it is used to score.

## Implement

### Specification

Already done. MSP 0.3's optional `noise_floor_dbfs`, `receiver_gain_db`, `snr_samples` and `decode` fields merged ahead of Stage 13 (D-116, D-117), and Stage 13 validates and stores them (D-119). Nothing in this stage re-specifies them.

### Platform

- write each reception's noise floor to `noise_measurements` as an observation-sourced row;
- add the nominal frame interval to `satellite_transmitters`, loaded by `meridian catalogue load`;
- compute frames expected from the pass and that interval, leaving it absent where the interval is unknown.

### Station client

Nothing further. Stage 13's pipeline already extracts the noise floor, SNR samples and decoder statistics, and omits any value it cannot produce (D-122).

### Simulator

- produce the new fields consistently with the outcome model;
- add four faults with ground-truth causes:
  - **gradual signal degradation** — a receive-chain loss growing at a configured rate in dB per day;
  - **new obstruction** — an azimuth sector blocked below a given elevation from a given date, and never declared in `horizon_mask`;
  - **interference** — a raised noise floor in an azimuth sector and an hour window;
  - **silent satellite** — a transmitter that stops for an interval at every station, while the catalogue still marks it active;
- write each injected cause, target, onset and parameters to the run record beside the seed — **never into an MSP body and never into a platform table** (D-105);
- specify and review the fault effects before Stage 27 begins, with a reviewer other than the diagnosis author.

## Tests

- every fault is reproducible from its seed;
- no fault label appears in any MSP body or platform table;
- every derived row keeps `simulated`.

## Completion gate

A simulated fleet running each of the four new faults produces observations carrying the evidence that fault changes, and a run record naming every injected cause, while nothing the platform holds reveals the cause.

---

# Stage 26 — Reception verdict

Module 13. Depends on Stages 15, 17 and 25, and on D-106 settling what "usable" means.

## Learn

- calibrating a probability after the event;
- label leakage, where a label is derived from the features;
- Platt scaling and isotonic calibration;
- segment calibration;
- missing-feature fallback;
- model versioning.

## Implement

### Label

Implement D-106's answer in Stage 15's outcome labelling, independent of every verdict input.

### Features

- `outcome` and `signal_detected`;
- `peak_snr_db`;
- frames decoded against frames expected, where both exist;
- decoder name and version;
- listening evidence from `Registry.was_listening()`;
- data type — image or telemetry.

A missing input takes an explicit, tested fallback path, as Stage 17's cold start does — never an imputed zero.

### Model

- a simple interpretable model first, such as regularised logistic regression, then calibration;
- trained and evaluated on measured receptions only (D-078, D-105);
- a versioned `method` string and an `inputs_sha256` on every verdict.

### Output

- a `reception_verdicts` row for every observation revision, including one that received nothing;
- a new method version appends; it never rewrites.

### Partial threshold

Choose the verdict below which a decoded reception counts as partial, from the calibrated verdict, and record it as configuration with every run.

### Boundaries

In `meridian.prediction`. Reads observations and listening evidence through their modules' interfaces, never an MSP body. A pass's own verdict is never a feature of that pass's yield prediction (D-102).

## Tests

- temporal splits only;
- the dataset builders refuse simulated receptions;
- a reception with no signal still gets a verdict;
- missing decoder statistics take the fallback, not zero;
- the same snapshot, configuration and seed produce identical verdicts;
- no pass's verdict appears among its own yield features.

## Completion gate

Every measured reception carries a versioned verdict, and SC-7's report — Brier score against the base rate, reliability diagram and segment calibration — regenerates from a snapshot, a configuration and a seed.

---

# Stage 27 — Loss diagnosis

Module 14. Depends on Stages 19, 20, 25 and 26.

## Learn

- attributing a cause from evidence;
- abstention, where "undetermined" is a correct answer;
- confusion matrices and per-class recall;
- negative controls.

## Implement

### Scope

Diagnose every failed or partial reception, and every held assignment whose window passed with no observation. Never an `expired` assignment — that is a decline (D-008, D-104).

### One evidence test per cause

- **satellite silent** — the catalogue marks the transmitter inactive, or every other station of the same provenance that was confirmed listening also missed it;
- **station not listening** — Stage 20's classification, through `Registry.was_listening()`; called, never restated;
- **obstruction** — the signal was lost or absent while the pass crossed a sector `horizon_profiles` marks obstructed;
- **interference** — the reception's noise floor was raised against the station's `interference_profiles` cell for that azimuth and hour, at the same gain;
- **timing or clock fault** — the reported clock offset, its uncertainty, or the recording window disagrees with the assignment window beyond the stated timing uncertainty.

### Choosing a cause

- the best-supported cause wins;
- **undetermined** when no cause clears its threshold, or two conflict;
- every candidate considered, and the evidence each test found, is recorded;
- thresholds are configuration, recorded with every run.

### Capture rule

Decide in `meridian.reliability` whether a decoded reception below the partial threshold counts as captured for SC-4, and write it into the miss classification. The verdict informs that rule; it does not make it (D-102).

### Evidence boundary

Meridian's own data only at runtime — no archive lookup (D-102, D-108). A simulated reception is never evidence about a measured station.

## Tests

- each of the five causes is named for its injected fault;
- Stage 21's degraded decoder comes back undetermined;
- an `expired` assignment gets no diagnosis;
- simulated evidence never reaches a measured station's diagnosis;
- diagnosis makes no network request;
- re-running an unchanged method writes nothing.

## Completion gate

SC-8's confusion matrix, per-cause recall, wrong-cause fraction and undetermined fraction regenerate from the simulator's seeds, labelled as simulated and reported apart from any real labelled cases.

---

# Stage 28 — Station health watch

Module 15. Depends on Stages 12, 19, 20, 25 and 27.

## Learn

- change detection on noisy series;
- baselines built from a unit's own history;
- the trade between detection delay and false alarms;
- alert fatigue.

## Implement

### Baselines

- `signal_baselines` per station, receive chain and elevation bin, trained over a stated interval and versioned;
- built from `snr_samples` mapped to elevation through the orbit service, or from `peak_snr_db` against maximum elevation where only MSP 0.2 evidence exists.

### Detection

- a persistent shortfall against the baseline across elevation bins, not a single bad pass;
- receptions Stage 27 attributed to obstruction, interference or a silent satellite are excluded, because those losses are not the receive chain's.

### Warnings

- a `receive_chain_warnings` row, cleared once when the shortfall recovers, never deleted;
- a Prometheus metric and a Grafana alert through Stage 12's provisioning;
- named receive-chain warnings, never "health" (D-013).

### To verify on station 001

If the LNA is powered through the SDR's bias-tee, switch the bias-tee off for a recorded interval, and report whether and when a warning was raised as one measured case (`EVALUATION.md` §11.3).

## Tests

- fault-free seeds give the false-alarm count;
- degradation at several rates gives detection delay and lead;
- one bad pass raises nothing;
- a step loss raises a warning;
- a simulated station's baseline is never applied to a measured one.

## Completion gate

SC-9's detection delay, lead and false-alarm rate regenerate from seeded runs, and on an injected degradation a warning reaches the dashboard and the alerting before the degradation fails a reception.

---

# Stage 29 — Owner reports

Module 16. Depends on Stages 26, 27 and 28, and on D-107 — built to its option (b), team-operated stations only, until the team decides.

## Learn

- template rendering and escaping;
- email delivery;
- the Telegram Bot API;
- outbound retry and idempotency;
- personal-data minimisation.

## Implement

Create `platform/notifications`, and add the `notifications` scope to `GIT-WORKFLOW.md` Rule 3 and the CI `conventions` pattern in the same change (D-102).

### Templates

- **after each pass:** what was received and its verdict, or the diagnosed cause of the loss with its evidence in plain words — and "undetermined" said plainly when that is the answer;
- **weekly:** liveness, receptions, the spread of verdicts, diagnosed causes, and any open receive-chain warning;
- versioned; no language model anywhere (D-098);
- a simulated station's report says so in its first line.

### Delivery

- email, and a Telegram bot as an option;
- queued, retried with backoff, and recorded in `report_deliveries`;
- a failure never delays or changes scheduling, reception or a stored result.

### Recipients

As D-107 decides. No address in `report_deliveries`, in logs, or in any MSP message.

### Regeneration

A command re-renders any delivered report from its stored inputs and template version, and checks the result against the recorded hash.

## Tests

- the same stored inputs and template version give an identical hash;
- an undetermined cause is rendered as undetermined;
- a failed delivery leaves assignments and observations untouched;
- a simulated station's report goes only to a test sink;
- no address appears in any log line.

## Completion gate

In a rehearsal of the demonstration, a decoded pass and a diagnosed loss each produce a delivered report whose text regenerates to its recorded content hash.

---

# Stage 30 — Evidence dataset

Module 17. Depends on Stages 15, 22, 26 and 27.

## Learn

- dataset packaging and manifests;
- deterministic serialisation;
- licences for published data;
- documenting a dataset for people who did not build it.

## Implement

Create `platform/datasets`, add the `datasets` scope as Stage 29 did, and move Stage 15's manifest and hashing into it so there is one implementation, not two (D-102).

### Contents

- receptions — the current observation revision and its lineage;
- the verdict, with its method;
- the diagnosis, with its cause, candidates and evidence;
- provenance — station, element set, `simulated`, content hash;
- products referenced by `sha256`, not bundled;
- a manifest: snapshot identifier and hash, configuration hash, seed, code version, schema version, row counts, date range and licence.

### Determinism

- rows ordered by key;
- values rendered as D-070's canonical body is;
- the export's own creation time kept in the manifest, outside the hashed content.

### Separation

Measured and simulated receptions in separate files; simulated ones exported only when requested by name (D-104).

### Commands

`meridian dataset export --snapshot … --config … --seed … --output …`, and `meridian dataset verify` to recompute and check a package's hash.

### Licence

Which licence the published dataset carries is owed by this stage as a `D-` entry, before the first export is published.

## Tests

- two exports from the same inputs are byte-identical;
- an export in a clean container on another machine gives the same hash;
- one changed row changes the hash;
- simulated receptions are absent unless requested;
- `verify` detects a modified file.

## Completion gate

SC-10: regenerating the package from the same snapshot, configuration and seed, on a machine other than the one that produced it, gives the identical content hash.

---

# Stage 31 — Public environmental and space-weather ingest

Module 18. Depends on Stages 14 and 15. Nothing depends on this stage for scheduling or reception, by construction (D-132).

## Learn

- what each index physically measures, and over what cadence;
- ionospheric absorption and scintillation at VHF, well enough to say what a feature can and cannot explain;
- publication latency, revision and reanalysis — which value existed *before* a pass;
- gridded products, projections and resampling;
- rate limits, keys and terms of use.

## Implement

Adapters under Stage 14's `ingest/`, one per source class, each with that stage's provenance record and access constraint. No new subsystem (D-132).

### Source classes, and what each is for

| Class | Used for | Access |
|---|---|---|
| Published **geomagnetic and solar activity indices** | The disturbance feature (D-131); context for a raised noise floor | Typically no key |
| A **local atmospheric conditions** service | Cloud cover, for the verdict's "decoded but unusable" case | Free key, requests counted |
| **Near-real-time global imagery tiles** | Display only — never sampled for a value (D-133) | Typically no key |
| **Active fire detections** | Regional monitoring (Stage 32) | Free key, requests counted |
| **Vegetation index composites**, **precipitation**, **aerosol**, **night-time lights** | Regional monitoring, and candidate context | Registration for downloads |
| A **national geoportal for India** | Regional products for our own region | Registration for downloads |

Named as classes with a candidate provider each, not as a commitment to a vendor. Licence and terms go in `ATTRIBUTION.md` before the first retrieval (D-134).

### Feature discipline

- Values are read from Stage 15 snapshots, never from a live service.
- The value used for a pass is the one **published before that pass**; a later revision or reanalysis is a different column, and never the feature.
- A missing value is missing, not zero, and the model's cold-start path already handles absent features.
- No pass is skipped because of any of these values (D-131).

## Tests

- an adapter's snapshot re-normalises and re-evaluates with the network unplugged;
- provenance is complete for every ingested record, and a record with a missing field is refused;
- a re-fetch of the same identifier produces the same checksum, or a new record — never a silent overwrite;
- the pre-pass value is selected when a later revision exists;
- a rate-limited adapter stops before the limit rather than being refused;
- no code path samples a tile for a number.

## Completion gate

Every feature the prediction module can read from a public source is reproducible from a snapshot on a machine with no network access, with its provenance, and the value for any pass is the one published before that pass.

---

# Stage 32 — Regional monitoring

Module 19. Depends on Stages 11 and 31.

## Learn

- areas of interest: geometry, extent, and how to store one without storing a person;
- time series over an area from gridded products;
- what a composite does and does not say about a single day;
- how to present an area's record without implying a measurement we did not make.

## Implement

Create `platform/regions`, with its own scope in the commit conventions as earlier module stages did.

- **Registration.** An area of interest is a place and a label. What it stores is in `DATA-MODEL.md`; who may register one is open (D-137).
- **Series.** For each registered area, what the ingested products say about it over time, computed from normalised records — never from a rendered tile (D-133) and never at runtime from a source.
- **Coverage.** Which of the network's own receptions cover the area, from passes and station geometry. This is the part that is Meridian's rather than anyone's ingest.
- **Presentation.** Tiles may be shown behind an area for context, labelled as imagery; every number beside them comes from the data product.

**Not the platform's own monitoring.** Prometheus and Grafana watch Meridian; this watches places. The two never share a name in code.

## Tests

- an area's series is reproducible from a snapshot alone;
- a series states its source, product version and retrieval time for every point;
- coverage counts only receptions whose pass geometry actually crosses the area;
- simulated receptions are excluded from coverage unless asked for by name;
- no tile is read for a value.

## Completion gate

An area registered in the demonstration shows its record and its coverage, built entirely from snapshots, with every number traceable to an ingested record and every image labelled as imagery.

---

# Stage 33 — Deployment and data custody

Module 20. Depends on Stages 12, 13 and 30.

## Learn

- what "authoritative" means when two machines hold a copy of the same fact;
- idempotent resend against append-only storage;
- backup, restore and retention across two tiers;
- serving a last known snapshot, and labelling its age honestly.

## Implement

No new package. This stage is deployment, `deploy/` tooling and the record of who holds what (D-129).

### The two tiers

- The **station tier** and the **platform tier** run the same image and the same schema; which machine each sits on is a deployment choice.
- The **single-machine path stays the deployment of record** and stays measured by CI (D-130). A cloud tier is optional, and which host is open (D-135).

### Custody

- The **station is authoritative for its own receptions**; the platform is authoritative for what it assigned. Neither overwrites the other.
- **Reconciliation is resend, not merge.** The station re-sends what was never acknowledged; ingest is idempotent because the identifier is derived (D-027) and revisions are append-only (D-015).
- **Retention** says how long a station keeps an unacknowledged reception, and how long each tier keeps recordings, snapshots and backups. The station figure is open (D-135).
- **Backup and restore** extend Stage 12's host tools to whichever tiers exist, with the manifest restore already checks (D-115).

### The dashboard's last snapshot

Serving the last snapshot with an upstream unreachable, and stating its age on the page, is built here — §12.2 of `EVALUATION.md` requires it and today's dashboard cannot do it.

## Tests

- the two drills of `EVALUATION.md` §12, run as tests and not only as procedures;
- a reception queued during an outage is stored exactly once after reconnection;
- a replayed report writes no second revision;
- a restore from a manifest succeeds on a machine other than the one backed up;
- the compose stack still comes up on a clean single machine inside ten minutes.

## Completion gate

Both independence drills pass, a station's reception survives a full outage and reconciles to exactly one stored observation, and a restore is proven on another machine — all of it without a cloud host being reachable (D-130).

---

# Stage 34 — Real-data ingest

Depends on Stages 14, 15, 16, 17, 31 and 32. Added after every earlier stage was built, because external data had still only ever reached Meridian as fixtures.

## Learn

- the GP element-set formats a public catalogue publishes, and what their epoch and age mean;
- a public observation archive's API, its pagination and its vetting vocabulary;
- what a foreign station's reception can and cannot tell a model trained for our own.

## Implement

All of it in `meridian-ingest` and the platform's offline modules. The platform still fetches nothing (D-079, D-138, D-225).

### Element sets from a public catalogue

- An adapter fetches current element sets for the satellites the catalogue already holds, and the loader writes them to `element_sets` with source `celestrak` and the artefact they came from.
- Ingest never decides what pass generation propagates. A set for a satellite the catalogue does not hold is counted, and not stored.
- A catalogue file written from the newest fetched sets lets a machine with no network bring the stack up with `meridian catalogue load`.
- Element-set age is published as a metric, with an alert when the newest set is stale.

### A public observation archive

- An adapter reads another network's public observation archive into `archive_observations` (D-139), under a decision that narrows D-053: training, evaluation, fitting the simulator and cross-checking a silent satellite only. Never a runtime input, and never a published comparison of totals.
- Its own vetting is kept verbatim beside our label.

### Public sources, live

Stage 31's sources run against their real endpoints, on the ingest machine, by an operator; CI still opens no socket (D-142).

### A model from real data

A snapshot holding archive receptions is weighted for completeness (Stage 16), fitted with configurations A to D on a temporal split (Stage 17), and sealed as a report (Stage 22). Its figures are labelled as measured by the archive's network, not by Meridian.

### Areas of interest

A decision proposes D-137's answer. Areas are registered and reported, and nothing about them is published until the team accepts it (D-227).

## Tests

- every hop from a fixture to the module that reads it: element sets to passes to a schedule to a station; samples to the conditions feature; archive rows to a fitted model;
- with ingest stopped and every socket refused, a round still schedules from the last stored set, and its age rises;
- a predicted pass from fetched elements agrees with an independent propagation of the same lines;
- the platform imports nothing from `meridian_ingest`, and the scheduler reads no archive table.

## Completion gate

External data reaches every module that reads it, through `meridian-ingest` alone and labelled with its source, and the platform keeps scheduling from what it last stored when every source is unreachable.

---

# Stage 35 — Demonstration fleet and dashboard views

Depends on Stages 18, 20, 21, 25, 27, 28 and 33. Uses Stage 34's live element sets when they are loaded, and runs without them.

## Learn

- what a fleet looks like when most of it works, and why a demonstration that breaks everything at once demonstrates the fault injector;
- presenting a decision with its reasons: a schedule that says why a pass was chosen and what it displaced;
- stating an absence plainly: *undetermined*, *not computed* and *none open* are answers, not gaps to fill;
- labelling every simulated figure on a screen people photograph.

## Implement

### A demonstration fleet on the wall clock

- A **`demo` compose profile**: the sim profile's two services with their own state volume, fifty stations, and the freshest catalogue in `deploy/catalogue/` (an exported live one, then a curated one, then the development file).
- A **`demo` scenario**: the faults SC-8 scores a cause against, spread so that most stations are clean and about one in five carries one fault, drawn from the station's seed alone. The fault ledger stays out of the platform (D-189).
- The jobs service runs its usual round. Nothing about the demonstration changes a threshold, a training interval or a decision rule: what it shows is what the platform does. The one setting it changes is the settle margin, which its own faults bound (D-333).
- **A wall-clock trial** of the profile, judged by `meridian reliability faults` against its ledger, with every loss diagnosed and no false confirmed miss, reported as simulated.

### Public endpoints the views need

Under `/api/v1`, following the existing rules (D-082, D-085, D-086, D-093, D-187, D-210, D-283): losses with their diagnoses, open receive-chain warnings, a station's next hours of schedule with each decision's explanation and each candidate's predicted yield and element-set age, the latest scheduling round against configuration A's, the latest published conditions, and a sealed model summary when one is configured.

### Dashboard views

Network, schedule, losses and insights, routed by fragment (D-091), in the site's tokens, with one SIM badge on every figure drawn from simulated rows, and a kiosk mode that cycles them.

## Tests

- each station under `demo` carries at most one fault of its own, from its seed alone, and the ledger a fleet writes is the schedule that was printed;
- every new endpoint's body is pinned by the privacy review, and answers `not_yet_computed` where nothing is computed;
- every view renders its SIM badge with simulated data, and says *not live* when served from the front's copy;
- the content-security policy reports nothing on any view.

## Completion gate

A rehearsal against the `demo` profile, in a browser, steps through `PROJECT.md` §13's software steps: the fleet is visible, a pass is explained, a loss is diagnosed, a report is delivered and regenerates to its hash, every simulated figure carries SIM, and with the api stopped every view is served marked stale.

---

# Stage 36 — The platform in a cloud, monitored

Depends on Stages 12, 23 and 33. Added after every earlier stage was built: the software was complete, and the public dashboard still ran on the machine that must never stop receiving.

## Learn

- running a host that accepts no inbound connection: a tunnel that dials out, and a shell reached through the provider's session service rather than a port;
- moving a deployment between accounts and providers by backup and restore, so a host that runs on credit can be left before the credit runs out;
- collecting a service's own metrics, logs and host health in a hosted monitor, without making the monitor something the service needs.

## Implement

### The host

- A host described by files a newcomer can run again: a cloud-init file that installs Docker and the compose plugin, adds swap, creates the deployment user and installs the backup and drill timers, and a runbook naming every provider command that creates the instance, its role, its security group and its budget alert.
- No inbound rule. The tunnel connects out (D-088, D-206); the shell is the provider's session service; instance metadata requires a token.
- The platform tier only (D-129). The station tier stays on the Pi, which points its client at the public hostname.
- The demonstration fleet runs on the host continuously, so the public views always have a fleet to show, every figure from it badged simulated (D-330).

### Ingest on the host

- `meridian-ingest follow` runs in an image of its own, under a profile of its own. The platform image still does not install ingest (D-138), and the platform still fetches nothing (D-225).
- Keys are secret files, as every other secret is (D-114).

### Monitoring

- A hosted monitor's collector beside the platform, from an override file, reading the platform's `/metrics` with the scrape token (D-087), container logs and host health.
- Every Prometheus alert has a monitor of the same meaning, kept as files in the repository and applied by a tool. A test holds the two lists equal.
- Optional. If the monitor is unreachable or its key lapses, nothing schedules, receives or reports differently. Prometheus, Alertmanager and Grafana stay in the repository for a deployment on one machine.

### Custody

- Nightly dumps also go to object storage in the same account, and a weekly copy is kept on the station tier, so the record outlives the host.
- Moving the platform to another account or another provider is the restore drill run for real (D-286), written as a runbook section.

## Tests

- the monitor list and the alert rules name the same alerts;
- the override file adds the collector and nothing else, pinned by digest and hardened like every service (D-206, D-256);
- the cloud-init file parses, and installs nothing the runbook does not name;
- a deployment on one machine still comes up in CI with no override at all (D-130).

## Completion gate

The public hostname serves the dashboard from the cloud host, through the tunnel alone. `verify_public_surface.py` passes against it with the edge's rate limit, the front drill shows every view as *Not live* with the api stopped, a restore drill passes on the host, and stopping the api fires a monitor. The same commit builds and runs on one machine with no cloud account.

---

# Stage 37 — The dashboard for everyone

Depends on Stages 11, 20, 32, 34 and 35, and on Stage 36 for a public address that stays up.

## Learn

- what a reader who owns no station comes for, and how to answer each question on a page of its own;
- live figures from the platform's own records, with no third-party script on the page;
- a design that is one system across two surfaces built separately.

## Implement

### One page per question

Each is a fragment (D-091), polls through the shared refresh, says when it is a snapshot (D-284), badges every simulated figure, and says every absence in words (D-086).

- **Live**, the first page: what is overhead now, each tracked satellite's position and next ninety minutes of ground track sampled by the orbit service, the next pass, today's counts by outcome with measured and simulated apart, a week's capture rate and loss budget, stations by liveness, element-set age, the geomagnetic index, and a feed of what just happened. No images.
- **Stations, Schedule** as they are.
- **Results**: every settled pass and its outcome across the network, with the loss view inside it. This is the network-wide results view Stage 24 owed, and it fills `/api/v1/aggregates`.
- **Areas**: each published area's series with their intervals, its changes, its fires and its clear-sky rate, with every source and its terms. Open once D-326 is accepted.
- **Changes**: every detected change to an area, with its interval and the report it came from; the network's events; the release notes.
- **Reports**: a plain-language weekly report on the network, the published area reports, and the sealed evaluation summary.
- **Data**: the evidence packages with their manifests and hashes, the API reference, how to cite, and every source's credit and licence.
- **Plan a station**: a place, rounded to a tenth of a degree, and the next two days of passes over it with each one's peak and configuration A's predicted yield. Nothing about the place is stored.

### Ways in

Every page says which way in a reader wants: exploring the data needs nothing; running a station signs in (Stage 39); wanting to run one leads to the station planner and the site's station page.

### One look

The dashboard's tokens are generated from the site's stylesheet and checked equal in CI, where today they are copied by hand.

## Tests

- every new endpoint's body is pinned by the privacy review (D-210), and answers `not_yet_computed` where nothing is computed;
- every request a view makes is in the front's warmed list (D-283);
- every view renders its simulated badge with simulated data and none with measured data;
- the content-security policy reports nothing on any view, at a phone's width and a desktop's.

## Completion gate

A reader with no station, in a browser, finds what is happening now, every pass's result, an area's changes, a plain report and a downloadable dataset, each on its own page, each labelled simulated or measured, and each served as a stale copy with the api stopped.

---

# Stage 38 — Open imagery, placed and explained

Depends on Stages 14, 31, 32 and 34. Uses Stage 40's received images when they exist, and runs without them.

## Learn

- open imagery archives that publish cloud-optimised files behind a catalogue, and reading a window of a scene without downloading all of it;
- georeferencing: a raster's coordinate reference system, its transform, and a world file;
- writing a caption and placing a marker from records, so that every statement on an image cites where it came from.

## Implement

### Sources

One per class, each credited before its first fetch (D-134):

- high-resolution optical scenes, about 10 m, from an open catalogue that needs no key;
- an older and longer optical record, about 30 m, in the public domain;
- the daily wide view the platform already lists (D-220);
- images received by Meridian's own stations, from Stage 40.

A source whose terms permit viewing only is never rendered into a product of ours.

### The pipeline

In `meridian-ingest`, behind an optional extra, never in the platform image (D-138):

- **search** each published area for its clearest recent scene, and fetch the window over it into the raw store, with its provenance;
- **render** a georeferenced GeoTIFF, a PNG with its world file, a tile pyramid for the viewer, and a picture with latitude and longitude lines drawn by our own code, a scale bar and the credit line;
- **annotate** from records only, never from pixels (D-133): fire detections, area outlines, detected changes, place names from a public-domain or attribution-only gazetteer, and for a received image its ground track. Every marker carries its explanation and at least one citation;
- **caption** from a versioned template, hashed, which is also the image's alternative text;
- **publish** a content-addressed directory whose manifest is the record, with a stated retention.

### Serving

- `/api/v1/imagery` lists images by area, source class and date, and the files are served from the platform's own origin, so the content-security policy is unchanged (D-208).
- The front keeps no copy of the image files. They are content-addressed and cached at the edge.
- An **Imagery** page keeps images received by Meridian apart from public archive imagery, never mixed; a viewer draws the tiles under the dashboard's own graticule with the annotations, a coordinate read-out, the caption and the downloads. An area's page shows its latest scene; the Live page shows none.

## Tests

- a synthetic scene renders to the same bytes twice;
- a line of latitude drawn at a known coordinate lands on the expected pixel;
- a world file read back gives the scene's bounds;
- every annotation cites a record, and the caption regenerates to its hash;
- no test opens a socket (D-142).

## Completion gate

For a published area, a scene fetched live from each source is shown with latitude and longitude marked, every marker explained and cited, a caption that regenerates, and downloads that open at the right place in a GIS tool; with every source unreachable, the page serves what was last published and says how old it is.

---

# Stage 39 — The station owner's page

Depends on Stages 23, 27, 28 and 29.

## Learn

- authenticating a person without holding anything about them;
- sessions in a browser under a strict policy: cookies, cross-site requests, and what a cache must never keep;
- declared unavailability, and why it is not a miss.

## Implement

- **An owner key per station**, issued by an operator at the command line and printed once, stored hashed like a station's token (D-017), revocable. No name, address or contact is held, which settles D-107 without changing `PROJECT.md` §16.
- **An owner surface** apart from the public API, which the front never caches. Sign-in sets a cookie the page cannot read and another site cannot send; every change needs the cookie and a header.
- **What an owner sees**: the station's exact position and windows, every diagnosis in full, the receive chain's whole record, the client's health, every owner report written for the station, its received images, and an export of its receptions.
- **What an owner does**: declares a maintenance window, which the scheduler plans around and reliability counts as declared unavailable rather than a miss (rule 7).
- MSP is unchanged. Nothing about an owner travels on the wire.

## Tests

- an owner reads only their own station, and a revoked key or an expired session is refused;
- no public response carries an owner field;
- a pass inside a maintenance window is never assigned and never counted as a miss;
- the sign-in flow raises no policy violation in a browser.

## Completion gate

An owner signs in with a key, sees their station in full and their reports, declares a maintenance window that changes the next schedule, and nothing about them is stored but the key's hash.

---

# Stage 40 — A real station joins

Depends on Stages 13, 19 and 25, and on Stage 38 to show what arrives.

## Learn

- the live LRPT chain: an SDR, a demodulator and a decoder run as one supervised program;
- moving files a station holds to the platform, idempotently, over the same queue that carries its reports;
- the scan geometry of the instrument behind the image, and placing every pixel on the ground from the orbit that was flown.

## Implement

- **Registration from the station client**: a command that redeems an invite, writes the credentials and is safe to run twice (D-023).
- **A physical receiver**: the live pipeline of an existing decoder run as a supervised subprocess, as decoders already are (D-124), stating its capture window and naming its products. Receive only (rule 4).
- **Product transfer, MSP 0.4**: a station uploads a product it declared, by its hash, authenticated by its token; the platform checks the hash and keeps the bytes content-addressed. An upload is resent until acknowledged (D-129), and a station uploads only when its file says so.
- **Placing a received image on the ground**: control points from the pass's own element set and the instrument's scan, through the orbit service, cross-checked against the decoder's own projection and against coastlines with a stated error. The image then enters Stage 38's pipeline as received by Meridian, with its reception verdict beside it.

## Tests

- MSP conformance for 0.4, including a wrong hash, an oversized body and an upload for another station;
- a recorded pass replayed through the live receiver's interface produces the products it names;
- georeferencing a fixture pass agrees with its known coastline to within the stated error.

## Completion gate

Station 001 registers from its own command, receives a Meteor-M pass, and its image appears on the Imagery page with latitude and longitude marked and its verdict, measured, beside the demonstration fleet's simulated passes.

---

# Stage 41 — First light and completion

Depends on every earlier stage.

## Implement

- **Station 001 measured**: its LRPT frequency and frame interval confirmed, the §12.1 drill run on it, a real owner report delivered, and the first measured evidence package published with a persistent identifier.
- **Every owed run**: the first live fetch of every source, a demonstration trial on live element sets, the archive backfill and the real-data model run, the fault-specification review (D-105), and the SC-8 and SC-9 fleets.
- **Every proposed decision accepted or replaced** by the team, each recorded.
- **The seventy-two hour run** on a fresh arm64 cloud host of the platform's class (D-198, D-257, D-400), closing the last acceptance clause.
- **Polish**: tests that read the database's clock against the wall clock rewritten, the platform image public for anyone to pull, an accessibility and policy pass over the site and the dashboard, and every page that says *waiting for first light* changed to what was measured.

## Completion gate

Every clause of `ACCEPTANCE.md` is proven, every figure the site and the dashboard publish is regenerable from a snapshot, a configuration and a seed, and the release is tagged.

---

# Recommended immediate implementation sequence

These are the next concrete batches I would implement:

1. **Fix CI migration execution and executable/documentation mismatches.**
2. **Resolve the MSP recovery and schema decisions from Stage 0.**
3. **Create Psycopg pool and typed SQL store modules.**
4. **Create shared MSP models, versioning, and exact error handling.**
5. **Implement `/msp/v0/time`.**
6. **Implement invite CLI and database invite bootstrap.**
7. **Implement registration and bearer authentication.**
8. **Implement registry liveness and listening queries.**
9. **Implement the Skyfield orbit service and element-set archive.**
10. **Implement pass generation and the elevation baseline scheduler.**
11. **Implement heartbeat reconciliation and assignment delivery.**
12. **Implement append-only observation ingest.**
13. **Implement the reusable station client.**
14. **Implement one deterministic simulated station.**
15. **Implement public station API and the first dashboard.**
16. **Complete Compose end-to-end and public visibility.**
17. **Then begin archive ingest, prediction, optimization, and reliability.**

The most useful first milestone is not “all backend modules exist.” It is:

> A clean deployment starts, one simulated station registers through real MSP, receives a locally generated satellite-pass assignment, reports an observation, and appears publicly with a simulated badge.
