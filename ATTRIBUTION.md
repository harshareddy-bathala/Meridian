# Attribution

Every idea, algorithm or approach in this repository that was learned by reading another project's source or documentation is recorded here, in the same commit as the work it describes.

## Why this file exists

Three separate reasons, all of them serious:

1. **Licence.** The open ground station projects we learn from are licensed under GPL-3.0 and AGPL-3.0. Copying their source into this repository would impose those terms on us and require preserving their notices. We do not copy source. This file records that we read and reimplemented.
2. **Integrity.** Unacknowledged reuse is plagiarism, and it costs an open project more trust than any technical shortfall.
3. **Defence.** For any open project, "did you copy this?" is a fair question. This file turns an accusation into a demonstration of professional practice. Its absence is what looks bad.

## Rules

- One entry per instance, added in the **same commit** as the work — never retrospectively.
- Record: date, what was read, its licence, what we wrote, and an explicit statement about whether any code was copied.
- Reading source to understand an approach and then writing our own implementation is normal engineering and is what this file documents.
- If code *is* ever copied, it must be recorded here, the licence obligations met, and the team lead informed before the commit lands.

## Format

```
YYYY-MM-DD  <topic>
            Read: <project / file / doc> (<licence>)
            Wrote: <what we implemented, and how it differs>
            Copied: none
```

## Dependencies

Libraries used as dependencies rather than reimplemented. Not attribution in the same sense, but recorded for completeness.

| Library | Licence | Used for |
|---|---|---|
| `sgp4` | MIT | Orbit propagation |
| `skyfield` | MIT | Coordinate frames, look angles |
| `highspy` (HiGHS) | MIT; bundled parts BSD-3, Apache-2.0, zlib, MIT | The scheduler's mixed-integer solver (D-167) |
| `h5py` | BSD-3-Clause | Reading HDF5 night-time lights granules, the `meridian-ingest[hdf5]` extra only (D-226) |
| `rasterio` (with the GDAL it bundles) | BSD-3-Clause; GDAL MIT | Reading a window of an open scene, reprojecting it and writing GeoTIFFs, the `meridian-ingest[imagery]` extra only (D-371) |
| Pillow | MIT-CMU (HPND) | Drawing the graticule, scale bar and credit on published imagery, and encoding its PNG and WebP files, the same extra only (D-371) |
| Hamlib | LGPL-2.1 | Rotator control protocol |
| GNU Radio | GPL-3.0 | Demodulation (invoked as a separate process) |
| SatDump | GPL-3.0 | Decoding (invoked as a separate process) |
| FastAPI, SQLAlchemy, scikit-learn, NumPy, SciPy | MIT / BSD | Platform and modelling |
| Prometheus, Grafana | Apache-2.0 / AGPL-3.0 | Metrics and dashboards |
| IBM Plex Sans, IBM Plex Mono | SIL OFL-1.1 | Typography on the public site and the dashboard, and the labels drawn on published imagery (D-373) |
| Source Serif 4 | SIL OFL-1.1 | Display type on the public site and the dashboard |
| cube-motion 0.1.0 | MIT | Sections rising into view on the public site, vendored unmodified in `site/vendor/cube-motion-0.1.0/` with its licence |
| MapLibre GL JS 6.22 | BSD-3-Clause; its dependencies ISC, MIT, BSD-2-Clause, BSD-3-Clause | The dashboard's globe and flat map, drawing only what the platform serves (D-408) |
| NASA Blue Marble (2002) and Earth at Night (2012) | Public domain (NASA) | The Earth under the dashboard's map: tiles cut by `deploy/tools/make_earth_tiles.py` into `dashboard/public/assets/earth/` and `earth-night/` (D-408) |
| `pmtiles` 4.5.0 (the dashboard's reader) and go-pmtiles 1.31.2 (the tool that cuts the extract) | BSD-3-Clause | Reading the basemap out of one file by byte ranges, and cutting it; the tool is downloaded by `deploy/tools/fetch_basemap.py`, pinned, and installed nowhere (D-408) |
| `@protomaps/basemaps` 5.7.2 | BSD-3-Clause | The basemap's border and name layers, repainted to read over imagery (D-408) |
| Protomaps basemap of OpenStreetMap, build 20261215, to zoom 6 | ODbL-1.0 (© OpenStreetMap contributors) | Borders and place names on the dashboard's map, installed by `fetch_basemap.py` into `data/basemap/`, never into the repository; credited on the map whenever drawn (D-408) |
| Noto Sans glyphs (Regular, Medium, Italic, Devanagari) from `protomaps/basemaps-assets` | SIL OFL-1.1 | The basemap's labels, installed beside the extract with the licence as `fonts/OFL.txt` (D-408) |

**Note on the fonts.** IBM Plex is the one dependency **vendored into this repository** rather than installed: three latin-subset `.woff2` files in `site/fonts/`, unmodified, taken from the `@ibm/plex-sans` and `@ibm/plex-mono` distributions on 2026-08-04. The site self-hosts them because it makes no third-party requests at runtime — a property its `Content-Security-Policy` enforces rather than asserts, and one a font CDN would break. OFL-1.1 permits redistribution provided the licence travels with the files and the Reserved Font Name is not applied to modified versions; `site/fonts/OFL.txt` ships alongside them and the files are bit-identical to upstream. No font was renamed, subsetted further or otherwise altered by us. The dashboard carries the same three files and `OFL.txt`, bit-identical, in `dashboard/src/fonts/` (2026-11-02, Stage 35), so its build self-hosts them too. The imagery renderer carries one of them, `IBMPlexSans-Regular.woff2`, bit-identical, with `OFL.txt` beside it, in `ingest/src/meridian_ingest/imagery/fonts/` (2026-11-19, Stage 38, D-373), so the labels on a published picture are drawn in the same face and the ingest image needs no system font. **Source Serif 4** joined them on 2026-11-03 (D-344): one variable-weight latin `.woff2`, `site/fonts/SourceSerif4-Variable.woff2`, unmodified, from the `@fontsource-variable/source-serif-4` 5.3.1 distribution, with its licence as `site/fonts/SourceSerif4-OFL.txt`, and carried bit-identical with that licence in `dashboard/src/fonts/` since 2027-01-01 (D-409); the Reserved Font Name is not applied to anything we changed, because nothing was changed.

**Note on the Earth tiles.** The second thing vendored as files rather than installed, for the same reason as the fonts: the map asks no other server for anything. The sources are NASA Earth Observatory's *Blue Marble: Land Surface, Shallow Water, and Shaded Topography* (2002) and *Earth at Night* (2012, Suomi NPP VIIRS), both public domain, fetched on 2026-12-16 from Wikimedia Commons' copies (`Whole_world_-_land_and_oceans.jpg`, `The_earth_at_night.jpg`) because NASA's own image server did not answer. Each is pinned by SHA-256 in the tool, which reprojects it to Web Mercator and cuts zooms 0 to 4; `--check` regenerates them and compares byte for byte. NASA asks to be credited, not paid or asked: the map's credit line names the Blue Marble.

**Note on the basemap.** Installed per host, not vendored: about 63 MB is more than this repository should carry. `deploy/tools/fetch_basemap.py` (2026-12-16) pins the extract and the fonts by SHA-256, so every host serves the same bytes. The extract is an unmodified cut of Protomaps' build of OpenStreetMap, a database under ODbL-1.0: the map credits "© OpenStreetMap contributors" with a link to the copyright page whenever it draws from it, and the extract is served whole at `/basemap/world.pmtiles` to anyone who reads the map, as the licence's share-alike terms allow. The fonts are bit-identical to the `basemaps-assets` commit the tool names; where that repository links one stack's file to another's, the tool writes a copy.

**Note on process boundaries.** GPL-licensed decoders are invoked as separate processes over defined interfaces, not linked into our code. This keeps our licensing decision independent.

**Licence decision, 2026-07-31.** Apache-2.0, recorded in `docs/DECISIONS.md`. Chosen deliberately, not inherited: permissive terms plus an explicit patent grant suit a published protocol and a reference client intended for third-party implementation. The process boundary above is what makes this available to us, and it must be maintained — linking a GPL decoder into our code would change the answer.

## Ingested data sources

Data we take rather than code we read, recorded here for the same reasons (D-134). An entry lands **before the first retrieval** from a source, not after it — the same rule the log below follows, applied to data.

**Licence and terms are recorded separately.** A licence says what the data is; terms of use often constrain redistribution independently of it, and that constraint is what decides whether the evidence dataset may republish a record or must reference it by identifier and checksum (D-104, D-136).

**Nothing has been retrieved yet.** Stage 14 built the ingest subsystem against a reference adapter of our own (D-142), and Stage 31 added an adapter per source class below, each exercised only against synthetic fixtures we wrote in the provider's documented format. No row below has been fetched from; each entry lands before the first retrieval, as D-134 requires.

**How the terms were read.** On 2026-09-29, while writing the adapters, from the provider's published statements as quoted by a search index: the build environment's network policy refused direct requests to every provider's host, so no page was fetched from its own server. Each entry names the page it summarises, and **an operator re-reads that page before the first live `meridian-ingest fetch` of the source** — a licence recorded from a quotation is a claim to verify, not a fact to rely on (D-220).

**Stage 38's four sources were read from their own pages,** on 2026-11-14, before any was fetched (D-371). The Copernicus notice is a PDF, read as text. Planetary Computer's terms render only in a browser, and were read in one. Each row says what its page states, and the GIBS row now quotes its acknowledgement as its page gives it today.

**Stage 34's two sources were read from their own pages,** on 2026-11-02. CelesTrak's GP data formats page and usage policy publish no licence or redistribution clause, and the entry says exactly that rather than supplying one. SatNOGS Network's home page states its data licence; its observations endpoint has no documentation beyond the browsable page, so the parameters its adapter uses are the ones the endpoint's own answers showed to work.

| Source class | Adopted source (entry name) | Used for | Access | Licence and terms |
|---|---|---|---|---|
| A **catalogue of orbital element sets** | CelesTrak GP element sets | Every predicted pass: current sets for the satellites the catalogue tracks (D-320) | none; data checked every 2 hours, one download per update, 50 HTTP errors in 2 hours firewalls the address | **No licence published.** CelesTrak states that it "makes these resources freely available to all users"; the GP data originates with the US Space Force's 18 SDS, published through Space-Track, whose own user agreement may govern redistribution. So element-set lines are never republished: the evidence dataset leaves them out (D-310) and the offline catalogue file is not committed (D-321). Terms: https://celestrak.org/usage-policy.php; format: https://celestrak.org/NORAD/documentation/gp-data-formats.php |
| An **archive of amateur ground-station receptions** | SatNOGS Network observations | Training and evaluation input, simulator outcome distributions, Stage 16's observed count, and cross-checking a satellite our own station heard nothing from (D-138, D-322). **Never** a runtime input, and never a published comparison of their totals with ours (D-053) | none; no rate limit is published, so each fetch is bounded by its own request budget | **CC BY-SA 4.0.** The network states that "all data are distributed freely under the Creative Commons Attribution-ShareAlike license", linking 4.0. Share-alike binds anything that republishes the records, so none is republished: the evidence dataset carries no ingested row (D-310, D-313), and a figure computed from them names the network as its source. Read from the network's own home page and API answers on 2026-11-02; the endpoint is otherwise undocumented. The network's software is AGPL and none of it was read (rule 3). Terms: https://network.satnogs.org/ |
| Published **geomagnetic and solar activity indices** | NOAA SWPC planetary K index | The disturbance feature (D-131) | none | US Government work. SWPC states its products carry no copyright or other restrictions; NOAA asks that unaltered data be attributed and that no endorsement be implied. Terms: https://www.swpc.noaa.gov/disclaimer |
| A **local atmospheric conditions** service | Open-Meteo cloud cover | Cloud cover, a candidate feature and a verdict input (D-131) | none; 600 a minute, 5 000 an hour, 10 000 a day per client | CC BY 4.0, with a link beside anything displayed. The free API is for non-commercial use only — public research at a public institution is named as such. Terms: https://open-meteo.com/en/terms |
| **Near-real-time global imagery tiles** | NASA GIBS imagery tiles | Display only — never sampled for a value (D-133). Since Stage 38 also mosaicked into the daily wide view of a published area, credited on every file (D-371) | none | NASA open data. GIBS asks for the acknowledgement, which its page gave on 2026-11-14 as: "We acknowledge the use of imagery provided by services from NASA's Global Imagery Browse Services (GIBS), part of NASA's Earth Science Data and Information System (ESDIS)." It states no further condition on derived images. Terms: https://nasa-gibs.github.io/gibs-api-docs/ |
| **Active fire detections** | NASA FIRMS active fire detections | Regional monitoring (Stage 32) | free `MAP_KEY`, 5 000 transactions per ten minutes | NASA open data: no restrictions on use; NASA asks to be cited and acknowledged as the source. Terms: https://www.earthdata.nasa.gov/engage/open-data-services-software-policies/data-use-guidance |
| **Vegetation index composites** | ORNL DAAC MODIS NDVI subsets | Regional monitoring | none | NASA open data through the ORNL DAAC, citation requested ("ORNL DAAC. MODIS Collection 6 Land Product Subsets Web Service. ORNL DAAC, Oak Ridge, Tennessee, USA"). Terms: https://daac.ornl.gov/LAND_VAL/guides/MODIS_Web_Service_C6_V2.html |
| **Precipitation** products | NASA POWER precipitation | Regional monitoring | none | No restrictions on use; the POWER Project asks for the acknowledgement: "The data was obtained from the National Aeronautics and Space Administration (NASA) Langley Research Center (LaRC) Prediction of Worldwide Energy Resource (POWER) Project funded through the NASA Earth Science/Applied Science Program." Terms: https://power.larc.nasa.gov/docs/services/api/ |
| **Aerosol** products | Open-Meteo aerosol optical depth (CAMS) | Regional monitoring, candidate context | none; the Open-Meteo limits above, shared with cloud cover | CC BY 4.0 from Open-Meteo, non-commercial free tier as above; the values are Copernicus Atmosphere Monitoring Service forecasts, credited to CAMS. Terms: https://open-meteo.com/en/terms |
| **Night-time lights** composites | NASA Black Marble night-time lights | Regional monitoring | registration: an Earthdata Login token | NASA open data: no restrictions on use, citation requested. Terms: https://www.earthdata.nasa.gov/engage/open-data-services-software-policies/data-use-guidance |
| **High-resolution optical scenes** | Copernicus Sentinel-2 L2A on Earth Search | The clearest recent 10 m scene over each published area, rendered into imagery we publish (Stage 38). Its scene classification layer gives the area's cloud fraction; the visual image gives no number (D-133) | none: Earth Search's STAC API by Element 84, and the `sentinel-cogs` bucket in AWS `us-west-2`, read by range requests | The European Commission's legal notice grants free, full and open access for "reproduction", "distribution", "communication to the public" and "adaptation, modification and combination with other data". Adapted data must carry "Contains modified Copernicus Sentinel data [Year]", which every file we render from it does. The AWS registry entry links the same notice as its licence. Read from the notice itself on 2026-11-14. Terms: https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice; registry: https://registry.opendata.aws/sentinel-2-l2a-cogs/ |
| **Older and longer optical record** | USGS Landsat Collection 2 Level-2 via Microsoft Planetary Computer | The clearest recent 30 m scene over each published area, rendered into imagery we publish (Stage 38). Its `qa_pixel` layer gives the area's cloud fraction | none: Planetary Computer's STAC API, with an anonymous token requested per refresh | **Public domain** (USGS), as the collection's own record states, citing the Landsat 8–9 OLI/TIRS Collection 2 Level-2 DOI https://doi.org/10.5066/P9OGBGM6. Planetary Computer's supplemental terms add that a token "may not be sublicensed to, distributed to, or shared with third parties" and expires; so a token is used in memory only and never written, logged or published (D-372). Read from the collection record and the terms page, rendered in a browser, on 2026-11-14. Terms: https://planetarycomputer.microsoft.com/terms |
| **Place names for small areas** | GeoNames cities1000 | Place labels on imagery of an area at most 50 km across (D-374). Labels only, never a number | none: `cities1000.zip` from download.geonames.org, fetched monthly | **CC BY 4.0**: "This work is licensed under a Creative Commons Attribution 4.0 License". The data is "provided 'as is' without warranty". Every image carrying a GeoNames label credits GeoNames. Read from the dump's own readme on 2026-11-14. Terms: https://download.geonames.org/export/dump/readme.txt |
| **Place names for large areas** | Natural Earth populated places | Place labels on imagery of an area more than 50 km across (D-374). Labels only, never a number | none: `ne_10m_populated_places_simple.geojson` from the project's own repository (github.com/nvkelso/natural-earth-vector), which its download page links to, fetched monthly | **Public domain**: "You may use the maps in any manner, including modifying the content and design"; crediting is "unnecessary", and we credit it anyway as "Made with Natural Earth". Read from the terms page on 2026-11-14. Terms: https://www.naturalearthdata.com/about/terms-of-use/ |
| A **national geoportal for India** | ISRO Bhuvan geoportal | **Display only**: map images behind Indian areas | none for viewing; registration for downloads | DOS/ISRO/NRSC grant a non-exclusive, non-transferable licence to access the portal; its image and map data are "provided for viewing purposes only", with no other use unless NRSC permits it. So no number is derived from it (D-220). Terms: https://bhuvan.nrsc.gov.in/wiki/index.php/Information_for_Users |

**What may be republished.** Nothing here is bundled into the repository: every fixture is synthetic. Whether any source's records may be republished inside the evidence dataset is D-136, still open; Open-Meteo's non-commercial condition and Bhuvan's viewing-only terms are the two that most constrain it.

**The reference adapter's fixtures are ours.** Stage 14's first adapter reads synthetic artefacts written by us for the purpose, not a recording of any real source, so nothing in this repository redistributes anyone's data and D-136 stays open until a real source is adopted (D-142).

**Keys and registration credentials are secrets** and appear nowhere in this repository, per `GIT-WORKFLOW.md` Rule 4. A source listed here and later dropped is removed rather than left implying a relationship we do not have.

## Log

**2026-08-08 — a note on how this log starts.** The four entries below were added
in one commit, retrospectively, which breaks the first rule above. They are
recorded rather than quietly skipped because the alternative is worse: an empty
log sitting beside `platform/src/meridian/store/pool.py`, whose module docstring
names the page it was written from. The lapse is the honest thing to defend — the
rule was written in Stage 0 and not carried into the habit of committing, and it
was an audit rather than review that noticed. From this entry forward the rule
binds normally: same commit, no exceptions. Nothing in the four was copied; each
was read, understood and written independently, which is exactly the case this
file exists to document.

```
2026-08-01  Foreign keys and unique indexes against a TimescaleDB hypertable
            Read: TimescaleDB 2.29 documentation and behaviour, verified by
                  running it (Apache-2.0 / Timescale License, mixed)
            Wrote: docs/DECISIONS.md D-015's correction note, and
                  docs/DATA-MODEL.md's natural-key rule. An earlier draft
                  rejected a supersedes_id pointer on the grounds that nothing
                  can hold a foreign key onto a hypertable. That was true
                  before 2.11 and is false on 2.29, which both creates and
                  enforces such a key. The decision did not change; the stated
                  reasoning did, from a false technical claim to the real
                  modelling argument. The companion finding — that a unique
                  index still requires the partitioning column, error quoted
                  verbatim in DATA-MODEL.md — is what forced the natural keys.
            Copied: none

2026-08-06  psycopg 3 connection pooling
            Read: psycopg 3 documentation, "Connection pools"
                  https://www.psycopg.org/psycopg3/docs/advanced/pool.html
                  (LGPL-3.0 project; documentation read, no source copied)
            Wrote: platform/src/meridian/store/pool.py — one pool opened in the
                  FastAPI lifespan, with min/max sizes derived from D-030's poll
                  interval and fifty stations rather than taken from any example,
                  and a `configure` hook setting the session time zone to UTC,
                  which the documentation does not suggest and DATA-MODEL.md
                  requires. The module docstring carries this citation inline.
            Copied: none

2026-08-06  Exponential backoff with full jitter
            Read: AWS Architecture Blog, "Exponential Backoff And Jitter"
                  (article, no licence attached to the prose; no code taken)
            Wrote: client/src/meridian_client/transport.py RetryPolicy —
                  `random.uniform(0, min(cap, base * 2**(n-1)))`. Full jitter
                  rather than backoff-plus-a-small-random-term, chosen because
                  it is the variant that decorrelates a fleet, which is the
                  property that matters at Phase 3's fifty simulated stations
                  and not the property the article was optimising for.
            Copied: none

2026-08-08  Reference values for topocentric look angles
            Read: Skyfield documentation, "Earth Satellites"
                  https://rhodesmill.org/skyfield/earth-satellites.html
                  (MIT)
            Wrote: tests/unit/test_look_angles_reference.py — the ISS element
                  set, the Bluffton ground site, the instant and the three
                  printed values (altitude, azimuth, distance) are transcribed
                  verbatim from that page's worked example and used as the
                  expected values our implementation is checked against. This is
                  a deliberate use of someone else's answer as the authority: a
                  propagator tested only against its own output is tested
                  against nothing. The implementation in
                  platform/src/meridian/orbit/skyfield_service.py is our own —
                  the sampler, the half-open window, the range-rate projection
                  and the sign convention appear nowhere in the source. The test
                  file states in its own docstring what this does not prove,
                  namely that a frame error inside Skyfield would be invisible
                  to a fixture derived from Skyfield.
            Copied: none — the TLE and the site are public data, and the printed
                  numbers are facts about them rather than expression.

2026-08-09  Cross-check for our own pass search
            Read: Skyfield API, `EarthSatellite.find_events` — its signature,
                  its `altitude_degrees` argument and its rise/culminate/set
                  event codes (MIT)
            Wrote: tests/unit/test_pass_windows_reference.py calls it and
                  compares its answer with ours, pass for pass. Only the calling
                  convention was read; the algorithm was not. Ours is a coarse
                  scan, bisection on elevation-minus-floor, and a ternary search
                  for the culmination, in platform/src/meridian/orbit/
                  pass_search.py and bracket_refinement.py — written before the
                  reference was consulted, which is why agreement between them
                  is evidence rather than a restatement. The test file records
                  that both sides share a propagator and what that costs.
            Copied: none

2026-08-09  SGP4 accuracy figures behind the timing-uncertainty prior
            Read: Vallado, Crawford, Hujsak & Kelso, "Revisiting Spacetrack
                  Report #3", AIAA 2006-6753 — the reported accuracy of SGP4
                  against precision ephemerides for low Earth orbit: about 1 km
                  near epoch, degrading by 1–3 km per day (paper, no licence
                  attached to the prose; no code taken)
            Wrote: platform/src/meridian/orbit/uncertainty.py turns those two
                  figures into a 1-sigma timing figure by dividing along-track
                  position error by orbital speed. The model, the choice to take
                  the top of the published growth range, and the decision to
                  report an along-track floor rather than an inflated guess are
                  ours and are recorded as D-060. No SGP4 implementation was
                  read or written — propagation is the sgp4/skyfield libraries'.
            Copied: none — two published measurements, cited

2026-11-03  The Code of Conduct
            Read: Contributor Covenant 2.1, from its canonical source
                  repository, EthicalSource/contributor_covenant (CC BY 4.0)
            Wrote: nothing of our own; CODE_OF_CONDUCT.md adopts it whole, as
                  the Covenant intends, with its reporting placeholder filled in
                  with hello@meridian.org.in
            Copied: the Covenant's text, verbatim apart from that contact. CC BY
                  4.0 permits it with credit, which the file's own Attribution
                  section gives, linking the original

2026-12-15  Read yapiolibs/hamlib-rotctl-easycomm-parser at e9d0ef3c (Apache-2.0), its tokenizer, command parser and response formatters. Wrote the simulated position handler, sketch and host checks independently. Linked the upstream library without copying its source into this tree.
2026-12-15  Read Raspberry Pi Ltd's Pi 5 and Active Cooler mechanical drawings (open mechanical drawings under raspberrypi.com/licensing/) and M.2 HAT+ product brief (CC BY-ND 4.0). Designed the tray, mounting posts, lid and checks independently from reference dimensions. No drawing or CAD file copied.
```

```
2026-12-15  Receive-only RTL-SDR capture
            Read: Debian rtl_sdr(1), https://manpages.debian.org/testing/rtl-sdr/rtl_sdr.1.en.html
                  (rtl-sdr, GPL-2.0). Console output example in SDR Setup,
                  https://gnss-learning.org/wp-content/uploads/2022/08/05_SDR_Setup.pdf
                  (no separate licence identified).
            Wrote: Meridian's receiver supervision, tuning checks and tests.
            Copied: none
```

```
2026-12-15  Offline SatDump wrapper
            Read: SatDump CLI usage at https://docs.satdump.org/ and Meteor M
                  pipeline names at https://github.com/SatDump/SatDump.Docs/blob/master/pipelines.rst,
                  plus SatDump's sample format settings in satdump_cfg.json.
                  SatDump and SatDump.Docs are GPL-3.0.
            Wrote: Meridian's independent command wrapper, product checks and tests.
            Copied: none
```
