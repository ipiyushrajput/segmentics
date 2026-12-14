# StreamLens

StreamLens is an HLS stream analyzer for live (linear) channels. Package, service, database
and command names use `rba` (Rebuffer Analyzer).

A linear HLS channel whose rebuffering ratio crosses **0.25** (a configurable threshold) is
flagged as a rebuffering channel. RBA takes that channel's playback URL, analyses the master
playlist, every child playlist, cross-variant consistency, the segments and the audio and
video bitstreams, and produces a channel-wise report that names the **exact defect, the
evidence that proves it, the responsible party, and the fix** — ready to forward to the
content provider, packager, CDN, SSAI vendor, or the Player team.

Every finding is a rule that fired on a measurement. There are no hypotheses in the output:
a unit test fails the build if a hedging word enters a rule, a report template, or the
analysis code.

![Realtime tab](docs/screenshots/realtime.png)

## What it does

| Tab | Purpose |
|---|---|
| **Realtime** | Paste a playback URL, analyse live. Player, sixteen live charts, live findings feed, report at any moment. Stopping files the run and clears the tab for the next one. |
| **Analysed channels** | Every finished analysis, with its verdict, findings, incidents and reports. Read back from the database, so a channel analysed before the last restart is still here; delete one and its measurements and report files go with it. |
| **Aging** | Put channels under analysis for 15 min to 24 h, on one or several platforms (User-Agents) at once — one run per platform. Jobs run server-side and survive the browser closing and a backend restart. The stored samples draw the same charts Realtime draws live, over the last day, two days, seven days or the whole run. |
| **Reports** | Every report generated, searchable by channel, date, verdict and owner. |
| **Settings** | Thresholds, the default User-Agent profile, concurrency limits, retention, DRM, alerts, and the full rule catalogue. |

Realtime and Aging accept optional **Origin**, **CDN** and **SSAI (MediaTailor)** URLs
alongside the playback URL. When they are present the same checks run on each layer and a
defect is pinned to the first layer it appears on. Without them, each defect is attributed
from its own layer plus the response headers that prove it — and the report says which.

### How a finding reads

Every finding states the measurement, the root cause, the responsible party and the fix:

> **`HTTP-005` Segment listed in the playlist returns HTTP 404** — CRITICAL, CDN, `v720p@1100k`
>
> Segment `https://cdn.example/live/ch1/mid-seg3.ts` returned HTTP 404.
>
> **Root cause.** The playlist advertises a segment the edge does not hold, so the player has
> nothing to decode for that position on the timeline.
>
> **Fix.** Publish the segment to the edge before it is listed, or remove it from the playlist
> until it is present.

## Analysis in brief

- **Collectors.** Every child playlist is polled in parallel at `TARGETDURATION / 2`. The
  lowest, middle and highest video rung and every audio rendition are sampled in full; other
  rungs every Nth segment. The master is re-polled every 20 s and the ladder swept every
  5 min.
- **185 rules** across DNS, TLS, HTTP, CDN, master playlist, media playlist, sequence
  numbers, segments, video bitstream, audio, A/V sync, subtitles, SSAI and player telemetry.
  See [`docs/RULES.md`](docs/RULES.md). Each rule's severity is declared there and can be
  reassigned per deployment in Settings → Rule catalogue; the declaration is never edited, so
  a report always states both what the rule reports and what the catalogue declares.
- **A boundary is only judged when it was observed.** The timestamp continuity rules compare
  where one segment ends against where the **next** begins, so they run only on a pair whose
  media sequence numbers are adjacent. A rung sampled every Nth segment never produces an
  adjacent pair, and a rung sampled in full misses one whenever a segment rolls out of the
  live window between polls; measured across such a skip, the missing segment's own duration
  reads as a gap of exactly that length. `INFO-005` states each boundary that could not be
  checked and how many segments were skipped, so a polling gap is reported as itself rather
  than as a defect in the stream.
- **A protected channel is analysed like a clear one.** A Widevine playback URL goes into
  Realtime or Aging exactly as a clear one does, and nothing about
  DRM is asked per channel. The backend reads what the ladder declares, takes the key
  identifier from each track's own `tenc` box, obtains the content key from the deployment's
  CPIX key server, and decrypts the CENC sample payloads in process before the bitstream
  rules read them — so the decode-error, SPS-consistency, ADTS and keyframe checks run on the
  packager's own bitstream. The player gets its licence through `POST /api/drm/license`,
  which relays the challenge from this host, because a browser has no route to the licence
  server and it sends no CORS headers. A rendition whose key could not be obtained is
  reported as one through `INFO-001` and in the report's protection table, with the reason —
  never analysed as though the bitstream checks had passed. The deployment is configured once
  in **Settings → DRM**; see [DRM](#drm). The **preview** is the one part that needs the page
  itself to be a secure context, because Encrypted Media Extensions are only available on
  one: `http://localhost`, a Chrome origin-trust flag, or HTTPS. Nothing about the stream or
  the licence server has to be HTTPS, and the analysis is unaffected either way — the
  preview states which origin is the problem rather than failing with a player error nobody
  can read, and the licence lifecycle goes into the run's event log.
- **An evidence bundle carries the stream.** A run recording evidence holds the sampled
  segment bytes and streams them into the archive beside `result.json` and the playlist
  snapshots — `segments/` for a clear rung, `encrypted/` for a protected one as the CDN
  served it, and, where a deployment turns it on in Settings → DRM, `decrypted/` with each
  segment's initialisation segment in front of it and a manifest naming every file's source
  URI, media sequence number and rendition. The window is bounded and the bytes around an
  incident are kept longest; the bundle's `README.txt` states how many segments it holds, how
  many were dropped, and which reason applies when it holds no decrypted media. No content
  key, private key or credential is ever written to one.
- **A demuxed ladder is measured as one.** A CMAF channel usually carries its audio in a
  rendition of its own, and its video segments hold no audio track — which is the format
  working, not a defect. The ladder's packaging is read from the master and carried to every
  check, so `AUD-003` ("Muxed segment carries video and no audio elementary stream") asks
  whether the rung has anywhere else to put its audio before it fires, and still fires on a
  muxed rung that is genuinely silent. A/V skew on such a ladder is measured across the two
  renditions: video and audio segments are paired by absolute media sequence number, verified
  to overlap on the timeline by at least half the video segment's own length, and every skew
  finding names both segments and how they were matched. A video segment whose own audio
  segment was never sampled is paired with nothing rather than with the one beside it. A video segment whose audio is not published yet is held rather than measured
  against the wrong one, and a video range no audio segment covers is `AUD-006`.
- **The analyzer identifies as the platform you choose.** Every manifest and segment request
  carries the selected platform's `User-Agent`, because a CDN and a packager both answer per
  User-Agent and a run made as a desktop browser can measure a different response than a TV
  sees. The profiles are Chrome (desktop, the default), Safari (macOS), Safari (iOS), Tizen
  (smart TV), webOS, Android TV / Google TV, Fire TV, Roku and Apple TV, plus **Custom**, where
  you enter any User-Agent string. The default is set in **Settings → General**; the Realtime
  form picks one platform per run, and the Aging form can tick several, starting one run per
  platform so the results sit side by side in Analysed channels. The preview player is the
  browser's own: playing straight from the CDN it carries the browser's User-Agent, and
  through `/api/proxy` the selected profile; the analysis always goes out as the profile. The
  profile and the full User-Agent are recorded in the job's options, stated in the report
  appendix and written into the evidence bundle's `README.txt`, so a run can be replayed under
  the conditions it was measured under. The licence server keeps its own.
- **The preview plays straight from the CDN.** Only the Realtime preview player ever used
  `/api/proxy`; the analysis is fetched by the backend itself and never crosses the load
  balancer. At session start the backend asks the master, its first rendition and that
  rendition's first segment exactly as a browser on this deployment would (its `Origin`, every
  redirect hop, no `http://` media on an `https://` page), and the player loads every host that
  answers browsers directly. A host that refuses goes through `/api/proxy`: from the first
  request when the start-up check found it, otherwise on its first refusal (an ad server in the
  middle of a break), and each switch appears in the event feed as *Preview delivery*. The line
  under the player says which hosts, if any, came through StreamLens. **Settings → Preferences
  → Preview delivery** chooses `direct-first` (the default), `direct-only` (never the proxy; a
  stream the browser cannot load says why instead) or `proxy` (everything through StreamLens,
  for a network whose browsers cannot reach the CDNs). Every chart is the same in every mode:
  the player's own buffer, stalls and rung are measured by hls.js in the browser wherever the
  bytes came from, and the other fifteen are the backend's measurements.
- **Ladder out of sync, at a glance.** When the renditions of a Realtime run disagree on their
  media sequence (MSN) or discontinuity sequence (DSN) number, a red **"MSN = out of sync
  (7)"** / **"DSN = out of sync (3)"** badge appears beside the evidence tabs (the number is the
  spread), a banner above **Child playlists** lists every rung's number and its difference from
  the rest, and the rung that is off has its `#EXT-X-MEDIA-SEQUENCE` or
  `#EXT-X-DISCONTINUITY-SEQUENCE` line marked in pink. It is the same measurement as the SEQ-008
  and SEQ-009 findings — renditions requested together in one round, confirmed over
  consecutive rounds, the thresholds from Settings (MSN spread ≥ 5, DSN spread > 2 by default)
  — so the badge never shows without the finding behind it.
- **Virtual Player Buffer.** A smart-TV player's buffering configuration modelled against the
  delivery timings actually measured, so Aging produces a rebuffering ratio with no
  player attached, and Realtime shows the model next to the real hls.js buffer. The profile
  comes from the tallest rung the ladder offers: a ladder topping out at 1080p buffers as
  FHD, one reaching 2160p as UHD. Playback starts at the 33% multiqueue watermark, underruns
  at the 1% one, and resumes at 66%. Three sensitivity modes: `STRICT`, `NORMAL`,
  `OUTAGE_ONLY`.
- **Correlation.** Every stall — real or simulated — is matched to the events measured in
  `[stall_start − 2 × TARGETDURATION, stall_end]` on its rung and rendered as one chain:
  `CDN stale playlist 720p 12:03:02–12:03:20 (MED-004) → segment 48213 listed late → player
  stall 12:03:14, 4.1 s`.
- **Incidents** open only after a condition persists `incident_open_s` and close after
  `incident_clear_s` of clean delivery, so reports list the periods a viewer experienced
  rather than raw event spam.
- **Verdict.** One primary root cause ranked by severity × rebuffer impact × occurrence ×
  stall correlation, the contributing defects, and a 0–100 Rebuffer Risk Score whose formula
  is printed in the report appendix.

## Reports

![Report verdict](docs/screenshots/report-verdict.png)

One Jinja2 template renders the HTML that Playwright prints to PDF, so the two never
diverge. The HTML is self-contained — inline CSS, inlined chart library, base64 logo — so it
can be emailed as a single attachment.

Each report carries the executive verdict, a **ready-to-send escalation block per
responsible party**, the findings grouped by owner with expandable evidence, the incident and
stall-correlation timeline, the charts, the ladder audit, the checks that passed, and an
appendix with the full URLs, redirect chains, layer attribution, manifest snapshots around
each incident, the thresholds used, the risk-score formula and a glossary.

![Report findings](docs/screenshots/report-findings.png)

## Quick start

Python 3.12+ and Node 20+ are the only prerequisites. ffmpeg is optional — without it the
decode-error and quality detectors do not run and every other check does. Full instructions,
including the `.env` file and the troubleshooting list, are in
[`docs/SETUP.md`](docs/SETUP.md).

**Ubuntu (and macOS)**

```bash
sudo deploy/prereqs-ubuntu.sh           # Ubuntu only: Python 3.12+, Node 22, nginx 1.30.7, ffmpeg
make install                            # backend venv + frontend node_modules
cp backend/.env.example backend/.env    # fill in DB_*, or set DB_ENGINE=sqlite
make migrate                            # create or upgrade the schema
make dev                                # backend on :8010, UI on http://localhost:5173/streamlens/
```

On Ubuntu 22.04, whose `python3` is 3.10, use `make install PYTHON=python3.12`.

**Windows**

```powershell
.\deploy\windows\setup.cmd -Dev         # venv, backend, Playwright, node_modules, .env
.\deploy\windows\rba.cmd dev            # backend on :8010, UI on http://localhost:5173/streamlens/
```

`rba.cmd` is the Makefile's counterpart, target for target — `dev`, `backend`, `frontend`,
`serve`, `build`, `test`, `lint`, `rules`, `migrate`, `analyse`, `diagnose`, `clean`, `help`. `serve` builds the bundle and serves it on :8080 next to the
backend, which is the Windows stand-in for nginx. Neither script changes the machine's
execution policy.

Headless, without the UI:

```bash
make analyse URL="https://cdn.example/live/ch1/master.m3u8" ARGS="--duration 5m --html out.html --pdf out.pdf"

# or from the venv
cd backend
.venv/bin/python -m app.cli analyse "https://cdn.example/live/ch1/master.m3u8" \
    --duration 5m --html out.html --pdf out.pdf
.venv/bin/python -m app.cli rules --markdown > ../docs/RULES.md   # or: make rules
```

```powershell
.\deploy\windows\rba.cmd analyse "https://cdn.example/live/ch1/master.m3u8" --duration 5m --html out.html
```

When a run measures no segment, `diagnose` says why. It reports the resolved ladder and,
per rendition, the HTTP status, how many segments the playlist listed, how many were
sampled, and any handler failure with its traceback:

```bash
make diagnose URL="https://cdn.example/live/ch1/master.m3u8"
```

```powershell
.\deploy\windows\rba.cmd diagnose "https://cdn.example/live/ch1/master.m3u8"
```

`analyse` exits `0` when no stream-side defect was found and `2` when one was, so it drops
into a monitoring cron — or a Windows scheduled task — without further glue.

With Docker, on either platform:

```bash
make up             # backend :8010, UI at http://localhost:8080/streamlens/
```

## Deployment

One variable in `backend/.env` says where an installation runs, and everything that differs
between environments follows from it:

| `RBA_ENV` | UI |
|---|---|
| `local` (default) | `http://127.0.0.1:5173/streamlens/` (dev), `:8080` (serve) |
| `production` | `RBA_PUBLIC_ORIGIN` + `/streamlens/` |

**StreamLens has no login of its own.** Before exposing a deployment, put it behind your own
authentication: an identity-aware proxy, an nginx `auth_request` to your SSO, or a VPN. Only
`/streamlens/healthz` needs to stay open, for the load balancer.

| Service | Port |
|---|---|
| Backend (uvicorn) | **8010** |
| Frontend (nginx: the UI at `/streamlens/`, reverse-proxies `/streamlens/api` and `/streamlens/ws`) | **8080** |

Check the host before binding:

```bash
ss -ltnp | grep -E ':(8010|8080)\b'
```

If either port is taken, take the next free one and record it here and in `backend/.env`.
`deploy/install.sh` performs this check itself and stops rather than binding over something.

The UI is served **under `/streamlens/`** — `http://<frontend>:8080/streamlens/`, or
`https://example.com/streamlens/` inside an existing site — and never takes `/`. The page calls
`/streamlens/api` and `/streamlens/ws` on whatever address served it. nginx forwards both to the
backend, which serves `/api` and `/ws` unprefixed. Backend health is `…/streamlens/health`;
frontend liveness for a load balancer is `…/streamlens/healthz`.

**On Ubuntu (22.04 / 24.04), without Docker** — the full walk-through, with upgrades,
backups, the firewall and troubleshooting, is in
[`docs/SETUP.md`](docs/SETUP.md#ubuntu--production-server):

```bash
sudo git clone https://github.com/ipiyushrajput/segmentics.git /srv/streamlens
cd /srv/streamlens
sudo deploy/prereqs-ubuntu.sh           # Python 3.12+, Node 22, nginx 1.30.7, ffmpeg, rsync, mysql-client
sudo deploy/install.sh                  # /opt/rba: venv, Chromium, migrations, bundle, systemd, nginx
sudo nano /opt/rba/backend/.env         # DB_*, storage, secrets — then:
sudo deploy/install.sh                  # migrations + restart with the settings

curl -s http://127.0.0.1:8010/api/health
curl -s http://127.0.0.1:8080/streamlens/healthz   # the load balancer's liveness check
sudo systemctl status rba-backend
journalctl -u rba-backend -f
```

Frontend and backend on **separate machines** (TCP 8010 open from the frontend machine to the
backend machine):

```bash
sudo deploy/install.sh --role backend                                   # backend machine
sudo deploy/install.sh --role frontend --backend 10.0.0.5:8010          # frontend machine
sudo deploy/install.sh --role frontend --backend 10.0.0.5:8010 --snippet-only
#   ^ inside a site that already owns `/`: then add
#     `include /etc/nginx/snippets/streamlens.conf;` to that site's server block
```

Upgrading is `git pull && sudo deploy/install.sh`: a re-run keeps `.env`, the venv, the data
and the database, and replaces the code and the bundle.

**On Windows**, `deploy\windows\rba.cmd serve` builds the bundle and serves it at
`http://localhost:8080/streamlens/` next to the backend; register it as a startup task to run it unattended (see
[`docs/SETUP.md`](docs/SETUP.md#running-it-unattended)).

The systemd unit runs a **single worker on purpose**: a realtime run and its WebSocket live
in the process that started it. To run more, add instances behind the load balancer; job
leases keep each job on one of them. It caps memory at 6 GB, which holds the 20 concurrent
aging jobs the analyzer is sized for with room to spare — the figure the load test in
`backend/tests/test_load.py` measures against.

## Database

**Everything RBA records lives in your SQL server** — jobs, findings, incidents, samples,
playlist snapshots, settings, and the rendered reports themselves. The analyzer host keeps
no state of its own, so a second instance serves a report it did not render and nothing is
lost when a container is replaced.

Point it at your server in `backend/.env`:

```
DB_ENGINE=mysql          # mysql | mariadb | postgres | sqlite
DB_HOST=10.0.0.5
DB_PORT=3306
DB_USER=rba
DB_PASSWORD=…
DB_NAME=rba
```

It reports the outcome at `/api/health` without revealing the host or the user, and never
touches another database on the server.

**Before the first `install.sh`.** The installer creates the database named in `DB_NAME`
— that one name, with `CREATE DATABASE IF NOT EXISTS`, and nothing else on the server — then
applies the migrations, and only then starts the backend. If either step fails it stops and
says why; it never starts the backend on a database the migrations did not build. It also
refuses a `DB_NAME` that already holds tables but no `alembic_version`, naming them: that is
another application's database, or one built outside the migrations.

When the account may not create databases (a shared MySQL server usually), have the DBA run
this once before `install.sh`, with the `DB_NAME` and `DB_USER` from `backend/.env`. The grant
covers that one database and nothing else on the server:

```sql
CREATE DATABASE IF NOT EXISTS rba CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'rba'@'%' IDENTIFIED BY '<password>';
GRANT ALL PRIVILEGES ON rba.* TO 'rba'@'%';
```

Check it from the backend machine: `mysql -h <DB_HOST> -u rba -p -e "SHOW DATABASES"` lists
`rba`. The same check the installer makes: `cd /opt/rba/backend && sudo runuser -u rba --
.venv/bin/python -m app.cli create-database`.

`DB_NAME` must be a database nothing else uses: StreamLens's table names (`jobs`, `settings`,
`channels`, …) are generic. `DB_TABLE_PREFIX` is not for a shared database — the migrations
create the unprefixed names — so on a shared server the answer is a database of its own, as
above.

`DB_ENGINE=sqlite` needs nothing else and keeps a single file in `RBA_DATA_DIR` — useful
for a laptop, not for the deployment.

Credentials live only in `backend/.env`, which is git-ignored. `backend/.env.example`
carries the variable names. A `secret-scan` hook aborts any commit that would carry a value
from `.env` into the repository.

**Schema**: `channels`, `jobs`, `findings`, `incidents`, `samples_playlist`,
`samples_segment`, `samples_player`, `virtual_buffer`, `playlist_snapshots`, `reports`,
`settings`, each sample table indexed on `(job_id, variant, ts)` and on `(job_id, ts)`.

Every column a listing orders by is indexed, and no listing sorts the rows themselves. MySQL's
filesort packs each selected column into `sort_buffer_size`, so ordering `jobs` — two JSON
columns and five TEXT ones per row — by `created_at` fails with error 1038, "Out of sort
memory", once a deployment has some history. `app/db/paging.py` sorts a projection of the
primary key and fetches the rows by key, which costs one extra round trip and nothing else.

A retention job purges raw samples past the configured window (30 days by default) while
keeping findings, incidents and reports; snapshots pinned around an incident survive the
purge.

**Reports** are stored as bytes in `reports.content` (`LONGBLOB` on MySQL) and streamed from
there. `RBA_REPORT_STORAGE` decides where they go:

| Value | Behaviour |
|---|---|
| `auto` | **The default.** `storage` outside `RBA_ENV=local`, `database` on a dev machine. |
| `storage` | Object storage (S3 in production, `/var/lib/rba/storage` otherwise); the row is the index. Keeps report bytes out of MySQL. |
| `database` | The bytes go in the table. |
| `both` | The database, plus a mirrored copy in `RBA_REPORTS_DIR`. |
| `disk` | Files only, as builds before this behaved. |

An HTML report is about 1 MB and a PDF about 250 KB. Evidence archives are
built in memory from the stored rows and streamed, never written out.

Applying the schema to an existing database:

```bash
cd backend && .venv/bin/alembic upgrade head
```

## API

```
POST   /api/realtime/sessions              DELETE /api/realtime/sessions/{id}
WS     /ws/realtime/{id}                   server→client analysis, client→server telemetry
GET    /api/realtime/sessions/{id}/result  interim result while the session runs
GET    /api/realtime/sessions/{id}/manifests
GET    /api/realtime/sessions/{id}/snapshots?variant=&at=   time travel with a diff
POST   /api/realtime/sessions/{id}/report?format=html|pdf

POST   /api/aging/jobs      GET /api/aging/jobs      GET|DELETE /api/aging/jobs/{id}
GET    /api/aging/jobs/{id}/result           GET /api/aging/jobs/{id}/report.{html|pdf}
GET    /api/aging/jobs/{id}/samples?from=&to=&max_points=   stored samples for the charts

GET    /api/reports  ·  GET|DELETE /api/reports/{id}  ·  GET /api/reports/{id}/download
GET    /api/jobs/{id}/evidence.zip   ·  GET /api/jobs/{id}/snapshots?variant=&at=
GET    /api/proxy?u=<urlencoded>             the preview player's fallback for hosts that refuse a browser
GET|PUT /api/settings   ·  GET /api/settings/rules   ·  GET /api/health
PUT    /api/settings/rules/{rule_id}         reassign one rule's severity; null restores it
```

Interactive documentation is served at `/api/docs`.

### DRM

Protected channels need no per-channel input. What a deployment configures, once, is in
**Settings → DRM**:

| Setting | What it is |
|---|---|
| Widevine licence URL | The licence server the player acquires its licence from. The browser never reaches it; `POST /api/drm/license` relays the challenge from this host. |
| CPIX endpoint | The key server's getKeys URL content keys are requested from. Required for CPIX; empty leaves key retrieval off. |
| Client certificate | A path on the analyzer host, or an HTTPS URL. The CPIX request is signed with it and the keys come back encrypted to it. |
| Client private key | A path on the analyzer host, or an HTTPS URL. |
| Key server certificate | The key server's own certificate. A response signed with a different key is reported. |
| Content identifier | What a CPIX document names the content as. One value for the deployment. |

The same values can be set in `backend/.env` (`DRM_LICENSE_URL`, `CPIX_*`) to pin them to the
host. **The three CPIX values are a location, never key material**: no certificate, private
key or content key belongs in `.env.example`, in git, or in a log. Keep the private key
behind authentication — whoever can read it can read every content key the deployment
obtains. What the settings endpoint returns is whether each one is set, never what it is.

`cenc` (AES-CTR, `SAMPLE-AES-CTR`) is decrypted. `cbcs` is a different cipher and is named
rather than attempted: a rendition using it is reported as unread with its scheme stated.
A ladder that leaves one rendition in the clear is analysed without a key for that rung.

## Interface

The application follows one design system, **Signal Clarity**, and the report templates
follow it too, so a PDF sent to a vendor looks like the screen the operator read it on.

- **Structure.** A collapsible dark rail carries the sections and the host's health.
  Every screen opens with a page header — what this is, what state it is in, who is
  operating it — then a row of measurements, then the evidence. Opening a finding replaces
  the body with its investigation: the causal chain, the request evidence, the failing
  manifest line, and a decision card naming the root cause, the responsible party and the
  required fix, with the escalation text one click away.
- **Colour.** Blue `#2547D0`, violet `#7B2CBF`, pink `#F0457E`, and one
  green `#12864C` for a clean result, on white. The three-stop gradient is reserved for the
  executive verdict and the report header. Severity runs green → blue → violet → pink, and
  colour is never the only signal — every severity carries its own word, and findings carry
  a coloured rail on the card edge.
- **Type.** Inter → Arial for the interface. JetBrains Mono →
  Roboto Mono for machine evidence only: manifests, URLs, timestamps, HTTP information,
  identifiers and measured numbers.

Tokens live in `frontend/tailwind.config.js`, component classes in `frontend/src/theme/index.css`,
and primitives in `frontend/src/components/ui/`.

## Documentation

- [`docs/SETUP.md`](docs/SETUP.md) — setup and run instructions for Linux, macOS and
  Windows, the `.env` variables, and what to do when something does not start.
- [`docs/RULES.md`](docs/RULES.md) — the full rule catalogue, generated from the registry by
  `make rules`. CI fails if it drifts from the code.
- [`docs/REFERENCE_TOOLS.md`](docs/REFERENCE_TOOLS.md) — coverage matrix against
  HLSAnalyzer, Qosifire, the Dolby Stream Validator, the Akamai Stream Validator and
  THEOplayer Inspect Stream, with out-of-scope rows carrying their reason. A test fails if
  the matrix names a rule that no longer exists.
- [`docs/PRODUCTION_DEPLOYMENT.md`](docs/PRODUCTION_DEPLOYMENT.md) — production: several
  instances behind a load balancer, MySQL, S3 behind CloudFront, operations and verification.
- [`docs/FALSE_POSITIVE_AUDIT.md`](docs/FALSE_POSITIVE_AUDIT.md) — every rule's standing on
  false positives.

## Development

```bash
make test      # pytest + vitest
make lint      # ruff, ruff format, mypy, eslint, tsc
make rules     # regenerate docs/RULES.md
```

```powershell
.\deploy\windows\rba.cmd test
.\deploy\windows\rba.cmd lint
.\deploy\windows\rba.cmd rules
```

Tests run against a **fault-injecting fixture origin**: a pure-Python TS muxer and playlist
renderer that place a chosen fault exactly where a rule expects it — a PTS gap of a given
size, an AAC sample-rate change at a given segment, a segment that starts on a non-IDR slice
— served over an HTTP origin that can add redirects, required query tokens, 404s, delays and
wrong content types. No ffmpeg is needed to run the suite.

Every rule has a positive and a negative case, so a rule that stops firing, or starts firing
on a clean stream, fails the build.

## Notes on measurement

Player metrics shown in the Realtime tab are **measured from the analyzer host**. They
reflect the analyzer's network path, not a TV's; the UI labels them so everywhere they
appear. The Virtual Player Buffer is what produces a rebuffering ratio for Aging.

The Virtual Player Buffer models a typical smart-TV player: 15 s total for both FHD and UHD,
with the multiqueue low watermark at 1%, the startup high watermark at 33% and the
resume/seek high watermark at 66%, which gives a 5 s startup and a 10 s resume. Byte caps
(3 MB for FHD, 60 MB for UHD) are implemented, configurable and **off by default**
(`vpb_apply_byte_caps`): applied literally, the FHD cap holds 3.2 s of 7.5 Mbit/s media, less
than a single 6 s segment. Every figure is editable in Settings, so the model can be set to
the player you target.

TLS verification is disabled on every outbound fetch so a broken chain never blocks analysis.
The certificate chain is still inspected and reported — disabling verification hides nothing.

URLs are used verbatim: every query parameter survives, redirects are followed one hop at a
time so each status, header and timing is recorded, and child URIs resolve against the final
post-redirect URL.
