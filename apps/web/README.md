# PhotoFlow Web

React photo browser and Python API backed by the existing PhotoFlow library.
The public installation is served at **https://photos.lbsa71.net/** through the
existing Cloudflare Tunnel, with a publicly trusted HTTPS certificate. Sign in
with an allowed Linux account's local password.

The direct LAN address **https://192.168.1.4:8443/** remains available with its
self-signed certificate. The public hostname does not require trusting that LAN
certificate.

## Direct URLs

Views are addressable and survive refresh, browser Back/Forward, and opening a
copied link in another tab. Sign-in preserves the requested destination.

| URL | View |
| --- | --- |
| `/photos` | Timeline |
| `/studio` | Review undated photos and videos, add people and manage the local archive |
| `/photos/<record-id>` | A photo or video's viewer; the ID survives filesystem moves |
| `/folders/photos/2000/09` | An editable root-relative folder path in the URL |
| `/folders?path=photos%2F2000%2F09` | Supported query-form folder link |
| `/favorites`, `/duplicates`, `/trash`, `/activity` | Main views |
| `/photos?q=00010005`, `/favorites?q=Alma` | Search within a view |
| `/photos?offset=100` | A later page of results |
| `/login?next=%2Ffavorites` | Sign in and return to an internal destination |

Photo links also retain collection context in `view`, `path`, `q`, and `offset`
parameters when needed. Folder paths follow the current filesystem layout; photo
IDs provide stable links across moves. Navigation/photo/folder links support
native copy-link and open-in-new-tab behavior. The server serves the UI shell for
known routes; missing API endpoints and assets retain their 404 responses.

The current application provides timeline/search/favorites/duplicate browsing,
real folder navigation, multi-file uploads with resumable chunks, original and
metadata downloads, selected-original ZIP exports, editable sourced metadata,
manual moves, persistent user-folder creation/rename, photo/folder trash and
restore, reconciliation jobs, five thumbnail levels, and native video playback.
Unplayable codecs retain their original download and a poster where supported.

Takeout's `favorited` flag is imported into Favorites, while explicit user choices
take precedence. The viewer displays a cached grid preview immediately and keeps
it if the larger preview fails. JPEG/PNG/etc. previews use libvips; HEIC/HEIF uses
the bounded, single-threaded `pillow-heif` worker to avoid the system decoder's
HEIC stalls. All delivered still-image previews are WebP, so browser HEIC support
is not required. Decoder stability checks ignore normal access-time changes and
still reject content/identity changes during rendering and export.

Login uses the separate PAM broker; the HTTP process is unprivileged. Linux groups
`photoflow-readers`, `photoflow-editors`, and `photoflow-admins` grant increasing
roles. `stefan` is an administrator on the installed server. Restart invalidates
browser sessions. Credentials and session cookies are never stored in records.
Web sessions persist across service restarts in the private state directory
`auth-sessions/` (directory mode 0700, database mode 0600). Only hashed session
tokens are stored, never passwords. The existing 30-minute idle and 12-hour total
limits still apply. Each process rechecks an existing session's account with the
authentication broker before accepting it; logout revocation survives restarts.
The first upgrade from RAM-only sessions requires signing in again once.

## Operator commands

```bash
sudo systemctl status photoflow-web photoflow-auth
sudo journalctl -u photoflow-web -u photoflow-auth -n 100
sudo systemctl restart photoflow-web
```

The UI/API listens on loopback port 8090 behind the existing nginx HTTPS proxy on
8443. Systemd enables both services at boot. Configuration templates are under
[deploy/](deploy/); passwords/certificate keys do not belong in the repository.
Library: `/mnt/usb/PhotoLibrary`. Catalog/cache: `/var/lib/photoflow-web`.
Executable environment: `/opt/photoflow-web-venv`. Pinned ExifTool 13.59:
`/opt/photoflow-exiftool`. Installed packages and the privileged broker are root-owned.

The writer marker is now format 2. The original marker is preserved under
`.photoflow/preparation/pre-web-library-v1.json`. Use the updated CLI from this
checkout or `/opt/photoflow-web-venv/bin/photoflow`; older binaries refuse format 2.
The migration itself does not reorganize media. Do not downgrade the marker after
using manual placement/trash. Recover web intents with the updated writer.

## Public Cloudflare route

`cloudflared.service` uses `/etc/cloudflared/config.yml`. The existing `home-media`
tunnel also serves `photos.lbsa71.net` using `http://127.0.0.1:8091` as the origin.
The nginx origin template is [deploy/nginx-cloudflared.conf](deploy/nginx-cloudflared.conf).
It is bound only to loopback, sets the public Host/HTTPS scheme for CSRF checks,
and accepts Cloudflare's client IP only from the local tunnel connector. Login
throttling uses that client IP, with an additional nginx rate limit. Public
responses are marked private/no-store, including authentication failures and
protected media.

The Cloudflare DNS route points at the existing tunnel. The added ingress rule
precedes its final catch-all; the existing media/home-media routes are retained.
The pre-change configuration is backed up at `/etc/cloudflared/config.yml.pre-photos`.
Tunnel credentials and the account certificate remain outside this repository.
The routing pattern follows Cloudflare's [local tunnel configuration](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/configuration-file/)
and [DNS route documentation](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/routing-to-tunnel/dns/).

To remove public serving, remove the photos ingress and its DNS record, validate
the config with `cloudflared tunnel ingress validate`, and restart cloudflared.
Do not blindly restore the backup if other tunnel routes have changed since.

## Build, test, and update

### Local extension debugging on macOS

Install the dependencies and build the UI using the commands below, then run:

```sh
.venv/bin/python apps/web/dev.py
npm run build:capture --prefix packages/google-photos
```

Open `https://localhost:8099` in Chrome. The development runner creates a
self-signed localhost server certificate (`CA:FALSE`). Background HTTPS/WSS needs
a trusted certificate even when a page exception allows the app to load. On macOS,
explicitly trust this certificate for SSL in your user keychain (this changes local
certificate trust):

```sh
security add-trusted-cert -r trustRoot -p ssl -k "$HOME/Library/Keychains/login.keychain-db" .local/web/cert.pem
```

The certificate name is only `localhost`. Do not use `-s localhost`: Chrome ignores
macOS trust entries with that extra policy constraint. The certificate expires in
30 days; replacing it requires explicitly trusting its replacement. Keys and
certificates remain under `.local/`, outside Git.

Sign in as `dev` with password `local-development-only`. The server listens only
on loopback and uses a persistent, initially empty library and state under the
gitignored `.local/web/`. It uses development authentication instead of Linux PAM
and disables Google mutation pilot configuration. No real photo library is needed.

Load `packages/google-photos/dist/capture-extension/` as an unpacked extension,
or reload that same extension after each rebuild. Open PhotoFlow and a signed-in
Google Photos tab in the same Chrome profile. Allow extension access to localhost
if Chrome requests it. Expand **Connect Google Photos**, enter the Google account,
and click **Connect through installed extension**. The app creates and redeems the
code automatically using its current address and the matching Google account.
The in-app browser cannot use Chrome's installed extension.

macOS previews require `brew install vips` (and `ffmpeg` for video posters).
The decoder wrapper retains CPU, file-size and descriptor limits. Linux also
uses a 512 MiB address-space limit; macOS rejects that limit, so its supervisor
samples the decoder process tree's resident memory and terminates the group above
512 MiB or the wall deadline. Memory sampling is periodic, not a kernel allocation
limit. Imported originals now publish the final verified filesystem signature so
thumbnails can render immediately; an interrupted finalization replays its local
receipt without downloading again. Darwin file and directory publication uses
atomic `renamex_np(RENAME_EXCL)` and rejects occupied destinations.

The popup remains available for manual pairing with other HTTPS endpoints. Its
endpoint preference survives failed pairing and reopening. Existing pairings
remain bound to their original server until re-paired.

Restart the Python process after backend edits; rebuild the UI after frontend
edits. Rebuild and reload the extension after its code changes. Local runtime data
survives restarts. `download-link` probes availability; `download-original` imports
one JPEG, PNG or WebP original up to 16 MiB. Select **Download one original into
this library** in the operation workbench and supply a library photo URL.
The extension obtains a short-lived reference and sends it over authenticated
HTTPS; the server downloads without Google cookies. Signed references are never
stored in jobs, sidecars or logs. A single-member Google ZIP is read in memory,
with exact filename/size checks and no filesystem extraction. Motion photos with
companions, multi-file archives, redirects and unsupported formats stop the import.
Original bytes are validated and SHA-256 checked against local originals before
committing. Repeating a job returns its durable receipt; a new job rechecks bytes
and reports `already-present` without creating another original. Google observations
are preserved in the sidecar's `google_originals` field; this is not Takeout metadata
round-trip qualification. The transfer requires a current worker token, account,
running job, matching target and lease. A local import never authorizes cloud deletion.

In the same workbench, enter a library photo URL and click **Check local original**.
The check uses the currently paired account and the sidecar's explicit
`google_originals` associations. It rehashes mapped active originals and returns
links to verified local records. Unmapped IDs, trash, stale sidecars, changed bytes,
unavailable files and conflicting associations have distinct outcomes. Unmapped
does not prove absence: legacy Takeout URLs without account attribution are not
automatically associated. The disposable identity index is rebuilt from sidecars
with the catalog. Checks accept at most 100 explicit library-media targets, inspect
at most 100 candidate mappings per target, and hash at most 256 MiB per request;
larger checks remain deferred or ambiguous. The UI checks one selected photo.
This makes no Google requests and never treats a saved Google ID as proof of current
remote byte equality, complete backup, or cloud retention eligibility.

The worker smoke test covers rejected-code diagnostics, endpoint persistence,
page-based pairing, WSS, all typed jobs, and account-bound local verification using
synthetic Google responses.
It uses port 8100 alongside development on 8099. Set
`PHOTOFLOW_TEST_PAGE_TLS_ONLY=1` only to reproduce background TLS failures with its
untrusted disposable certificate; that diagnostic negative test is expected to fail.

### Standard build

Use Python 3.11+ and Node 22 for development/browser tests. Install system ExifTool,
libvips, ffmpeg, and PAM runtime libraries. Preserve the configured ExifTool version
when upgrading. From repository root:

```bash
python3 -m venv .venv
.venv/bin/pip install -r apps/web/requirements.lock
.venv/bin/pip install -e apps/photoflow -e apps/web
(cd apps/web/ui && npm ci && npm run build -- --outDir ../photoflow_web/static --emptyOutDir)
PYTHONPATH=apps/web:apps/photoflow .venv/bin/python -m unittest discover -s apps/web/tests
python3 -m unittest discover -s apps/photoflow -t apps/photoflow
(cd apps/web/ui && npm test)
```

For the installed host, rebuild the UI, then install the two packages non-editably:

```bash
sudo /opt/photoflow-web-venv/bin/pip install --no-deps --force-reinstall ./apps/photoflow ./apps/web
sudo systemctl restart photoflow-web
```

Keep this environment root-owned: the PAM broker imports code from it. Updating
unit/proxy templates requires copying the changed files, `systemctl daemon-reload`,
`nginx -t`, and reloading/restarting the relevant services. First installation also
requires explicit account/group setup, PAM configuration, certificate provisioning,
and `photoflow-web-migrate ROOT`; review the templates for host-specific paths.

Browser smoke test: install Playwright's Chromium, then set
`PHOTOFLOW_TEST_USER`, `PHOTOFLOW_TEST_PASSWORD`, and optionally `PHOTOFLOW_TEST_URL`
in the process environment and run `node apps/web/ui/browser-smoke.mjs`. Use a
scratch/test account; screenshots are written to `/tmp`, never committed.
For direct-LAN tests only, set `PHOTOFLOW_TEST_INSECURE=1` for the self-signed
certificate. Public-host tests validate certificates normally. The optional
`PHOTOFLOW_TEST_RESOLVE` passes a Chromium host-resolution rule for testing a new
DNS record before local negative caches expire; it does not disable TLS validation.
`node apps/web/ui/routing-smoke.mjs` uses the same test credentials/environment to
check direct links, login return, refresh, new tabs, Back/Forward, folder paths,
search persistence, redirect safety, and missing-resource responses.

## Visual queries and batch maintenance

Place is an ordered hierarchy in each sidecar (`resolved.place`), for example
`["Stockholm", "Stockholms Kommun", "Sweden", "Europe"]`. The Place selector
matches any selected city, region, country or continent: `/photos?place=Stockholm&place=Norway`.
Counts include all hierarchy levels and overlap. Viewer details show the hierarchy,
approximate locality distance and GeoNames attribution. Manual place edits/reset
use the existing metadata and reviewed batch forms. Unchanged fields in the editor
do not become manual overrides.

Coordinates are reconciled from preserved embedded GPS and Takeout observations.
Disagreements over 250 metres are flagged for review; manual coordinates take
precedence. Missing coordinates, missing place names and conflicts are maintenance
filters. Offline ExifTool enrichment uses the expanded GeoNames database configured
by `PHOTOFLOW_GEODIR`; install the pinned database from
[ADR 0002](spec/adr/0002-place-hierarchies-and-offline-geocoding.md).
No external geocoding API receives photo locations. Nearest-settlement labels are
approximate and do not establish administrative boundary containment.

Backfill with `photoflow run ROOT --exiftool --places --geodir DIRECTORY --no-move`.
Place results persist in sidecars; `.photoflow/place-cache.json` is rebuildable.

The [accepted design](spec/adr/0001-visual-querying-and-saved-views.md) uses coordinated
People, Time, Favourite, Albums, Tags, media-type and missing-metadata filters.
People supports Any/All; dates have a histogram, keyboard range slider and exact
inputs. Facet values show contextual counts. Filter chips, browser Back/Forward,
photo links, refresh and login return all preserve queries.

Example: `/photos?person=Ellen&person=Viktor&people_mode=all&from=2009-01-01&to=2009-12-31`.
Save view creates a private Linux-account shortcut; Manage renames, replaces its
query, or deletes the shortcut. Saved views are live queries, independently of
Google album labels. Back up `.photoflow/views/` alongside the other library intent.

Select page retains explicit IDs and revisions across pages. Select all matching
captures the whole query for 30 minutes, including unloaded results. Changing the
query clears selection. Batch actions previews up to five before/after examples
and the full target count before applying add/remove/replace/reset labels,
favourites, capture dates, folder moves, trash or restore. Revision conflicts are
skipped and reported; the original source documents remain preserved. Batch plans
are single-use; an interrupted run requires a fresh reviewed selection. Admin
maintenance modes operate on the whole library and are separate from selection.

Rebuildable SQLite label/property indexes serve filtering without sidecar or
original reads. A scratch benchmark copied from 24,283 live catalog rows measured
warm medians of 10.4 ms for listing, 99.4 ms for facets, and 40.7 ms for a full ID
snapshot on this server; these are local measurements, not network latency promises.
Catalog rebuilds commit coherent batches of 64 records using a rollback journal,
allowing reads between batches. During a scan, results reflect the latest committed
incremental catalog rather than one whole-scan snapshot; a current batch may briefly
delay a read. The installed SQLite runtime predates the WAL-reset fix, so WAL is
deferred pending a patched runtime. Query measurements above were taken outside a
running scan.

Browser acceptance uses a disposable HTTPS fixture (never the real library):

```sh
make build-web
PYTHONPATH=apps/web:apps/photoflow .venv/bin/python apps/web/tests/query_fixture.py
# In another terminal, with Playwright Chromium installed and Node 20+:
node apps/web/ui/query-smoke.mjs
```

The fixture creates 108 distinct photos and checks original hashes on shutdown.
The browser exercises Any/All, date/favourite filters, query history, saved-view
CRUD and a reviewed batch across pagination.

## Review studio

Open **Studio** at `/studio` with an editor or administrator account. The shared
queue contains undated, indexed photos and videos with a recorded content hash
and file signature. It excludes Trash and retained duplicates. Scans, catalog
rebuilds and file notifications ignore temporary extraction directories named
`.takeout-YYYYMMDDThhmmssZ-partial-*` at the library root. A rebuild drops stale
catalog entries from those directories without removing any files.

1. Start with **Date clues**. Select a clue to copy it into the date field.
   **Check suggested dates** lists individual proposals on the current page or
   selection. Uncheck any that look wrong before saving. Only items with one
   local clue precise to at least a day qualify. Other items remain available
   for individual review. Camera, GPS, XMP, folder and filename clues can all be
   wrong. Import and filesystem times are ignored.
2. Enter a date like `2017-06-05` or `2017-06-05T14:30`. A year or month such
   as `2017` or `2017-06` is saved as an estimate. It sorts in the timeline and
   matches date ranges that contain the whole period. It leaves the exact
   capture time empty. Use **Reviewed** to refine it later.
3. Add people and tags. Names come from your library or your typing. Select
   several thumbnails to apply the same edits to a group. Existing labels are
   preserved. **Save & next** marks the item reviewed even if its date remains
   unknown. **Skip** leaves it in the queue.
4. Use **Possible junk** to check screenshots, saved web assets and AI
   suggestions. Administrators can archive matching saved-page graphics up to
   256 × 256 pixels together after checking the list. **Archive** hides items
   from the timeline. They remain in their folders and can be restored in
   **Studio → Archive**. Studio never invokes Trash or changes Google Photos.

Use the left and right arrows to browse, **D** for date, **P** for people,
**K** to save and **A** to archive. Shortcuts stay off while typing.
PhotoFlow records decisions in portable sidecars. It checks each revision and
original file signature before saving. An interrupted group keeps completed
edits and stops at the first failure. Refresh to see what remains.

### Optional OpenAI preview analysis

Studio works without a key. An administrator can enable the separate
[vision helper](deploy/photoflow-studio.service) on the Linux host after
installing both updated packages. Keep the web service's network restrictions.
The helper uses a private Unix socket and has no access to the production
library path or catalog. Put one `OPENAI_API_KEY=...` line in a root-owned
`/etc/photoflow-studio.env` file with mode 0600. Keep the key out of the web
service, browser, repository and shell history.

```sh
sudo install -m 0644 apps/web/deploy/photoflow-studio.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now photoflow-studio
```

Open **Analyze with OpenAI** on one disposable image first. Confirm the
selection and check the returned classification. Each new analysis costs API
usage. The helper sends a metadata-free JPEG preview up to 512 pixels on the
long edge, or one video frame, to the OpenAI Responses API with `store=false`.
Visible content can still be sensitive. The [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
describe provider retention. Filenames, saved names and original files stay local.
The helper requests generic scene tags, visible date stamps, people presence
and a category. People are named by the reviewer.

Keep the tab open during a batch of up to 16. **Stop** allows the current request
to finish and prevents further requests. Successful results are cached by file
hash, rotation and model recipe in the local catalog. Recreating the SQLite
database discards these suggestions. Confirmed edits survive.

Automatic archiving is opt-in for each analysis. Only high-confidence blank
frames or screenshots with no detected people or date qualify. Both automatic
rules protect videos, existing decisions, favorites, album members, labels,
titles, descriptions and date clues. AI can miss details. Check **Archive**
for mistakes. Stop the helper with `sudo systemctl disable --now photoflow-studio`
to disable new analysis.

For a disposable browser check, run `make build-web`, start
`.venv/bin/python apps/web/tests/query_fixture.py --studio --port 18096`, then
run `node apps/web/ui/studio-smoke.mjs` in another terminal. This uses synthetic
media and simulated AI responses. Stop the fixture to verify original hashes.

## Current limits and remaining specification work

The [complete specification](spec/README.md) remains the target. This deployment is
an initial implementation, not certification of every acceptance gate:

- Timeline pages use bounded offset pagination. Select-all and batch operations
  freeze their own IDs/revisions; normal page navigation is not a frozen snapshot.
- Job statuses persist, but interrupted queued jobs are marked failed for explicit
  resubmission; full automatic job replay, cancel/retry UI, and SSE remain work.
- Folder subtree trash preserves unknown files and can be restored as a whole;
  it processes media occurrences in recoverable steps rather than one atomic
  multi-record transaction. Permanent purge is deliberately not exposed yet.
- Linux login/group authorization, same-origin CSRF, secure cookies and decoder
  limits are present. Full session-administration UI and the entire authentication
  fault matrix still need coverage.
- Watch notifications debounce for 60 seconds with daily reconciliation. They
  currently trigger full batch passes; targeted dependency processing, robust
  remount/overflow recovery and watcher-specific failure tests remain work.
- Thumbnails are generated on demand. Full LRU eviction (basic capacity eviction is present), persisted failure status,
  fully prioritized warming and the complete format/performance matrix remain
  work. The UI uses React JavaScript rather than the proposed TypeScript baseline.
- Capture-date editing uses ISO strings; explicit precision objects, richer
  location editing, virtualized timelines, and full
  keyboard/touch/accessibility coverage remain work.
- Date-offset correction, targeted thumbnail repair, failed-thumbnail filtering,
  and automatic expired selection/plan file cleanup remain work. Whole-library
  maintenance and missing-date/people/album filters are available now.

Back up originals, sidecars, folder intent, relocation mappings and trash manifests.
The SQLite catalog and thumbnail cache are disposable. Do not remove source JSON
merely because its associated image has moved.

## Google Photos desktop worker

Administrators have a Google Photos connection control in the header. Install
[the companion ZIP](https://photos.lbsa71.net/tools/google-photos-worker-0.4.1.zip)
as an unpacked Chrome/Edge extension. Existing installations should rebuild and
reload the same extension, preserving its pairing and browser journal. Version
0.4.1 continues to use job protocol 2 and the configurable HTTPS endpoint.

Open a signed-in Google Photos tab in the same Chrome profile. In PhotoFlow's
Google panel, enter the Google account and choose **Connect Google Photos**.
Then choose **Prepare sync**, review the keep/Trash counts, and choose **Move …
photos to Trash**. Inventory and local Takeout proof checks run automatically;
preparation makes no Google changes. Keep the Mac awake, online and Chrome open.
**Pause sync** stops subsequent removals; **Prepare fresh pass** builds a current
review after an interruption. Already trashed photos are excluded, while remaining
photos are reevaluated. Stars, every album member, and photos without a verified
local original stay in Google. This workflow does not permanently delete photos.

Manual pairing, raw jobs, diagnostics and step-by-step reconciliation are grouped
below the divider in **Advanced & troubleshooting**. They are unnecessary for
routine sync. See the [production runbook](../../packages/google-photos/docs/qualification/production-sweep-resume.md).

The desktop initiates WSS over the existing HTTPS hostname, so it needs no inbound
network access. Google authentication stays in the desktop profile. Counts and
job states persist independently of photo scans. A closed browser leaves reads
queued; expired Google login needs attention in that browser. Pairing credentials
expire after 14 days. Connecting does not start a removal pass; a current review must be approved.

For troubleshooting, download a job's server diagnostics in PhotoFlow and the
latest worker diagnostics from the extension. Correlate job ID/attempt/phase;
review sanitized data before sharing. These diagnostics do not prove remote
absence or authorize removal. See [ADR 0004](spec/adr/0004-desktop-google-worker.md)
for the protocol, storage, bounds and procedure for adding job types.

The operation workbench offers a prepared finite read suite, account-authorized write pilot
suite, individual typed jobs and private result inspection. Pilot writes require an
explicitly configured account and confirmation. Fixture policy is the default;
[ADR 0006](spec/adr/0006-account-authorized-google-pilots.md) documents the owner's
personal-account authorization and selected-target opt-in. See
[ADR 0005](spec/adr/0005-google-job-qualification.md) for the full catalogue, fixture
conventions and recovery procedure. Review the finite suite: it changes selected
metadata and does not restore every previous value. Optional timestamp and location
writes require explicit inputs; the default metadata input is empty.
Production retention mutations and image-upload jobs remain gated. The
`download-original` read job supports the bounded single-image transfer described
above.

Developer verification (Node 22, Python web dependencies, OpenSSL and Chromium):

```sh
make build-web
npm run build:capture --prefix packages/google-photos
PHOTOFLOW_TEST_PYTHON=/path/to/web-venv/bin/python npm run test:worker --prefix packages/google-photos
```

The test launches a disposable HTTPS/WSS app on loopback port 8100 and a temporary
extension profile, using the configurable localhost endpoint. Set
`PHOTOFLOW_TEST_PILOT_POLICY=selected` to test the selected-target policy against
synthetic personal-style fixtures. All Google responses are synthetic. It neither
opens nor modifies the real library.

## Reconciliation preparation and commit

In the Google connection panel, open **Prepare and commit reconciliation**. Leave
photo URLs empty for a complete read-only inventory/manifest, or select up to 100
explicit URLs for a bounded preservation/qualification plan. Preparation is durable
and may remain queued while the paired desktop is offline.

When ready, inspect/download the private manifest. It lists ordered operations,
local revisions, read-evidence digests, reasons and held items. Select the review
confirmation and **Commit reviewed manifest** to execute exactly its hash-bound
sequence. Existing capacity is immediately usable after cleanup; insufficient
quota produces deferrals for a later run, without actively waiting for space.

The non-vital checkbox permits a finite exact-target Trash pilot under the account
allowlist from ADR 0006. Preparation itself does not trash/import/change photos.
Commit can verify/import selected originals and reuse existing identical bytes.
Production retention candidates and unproved publication remain held. The deployed
application has no qualified image publisher; upload scheduling is tested through
an injected port, not presented as working live uploads. See
[ADR 0008](spec/adr/0008-reconciliation-manifests.md) for the API, recovery contract
and full limits.

State is private under `PHOTOFLOW_STATE/google-reconciliation/`: immutable JSON
manifests plus `operations.sqlite`. Preserve it and the Google worker/browser
journals when backing up or migrating. These files contain private identifiers.
Extension 0.4.0 is the coherent release for the expanded 23-operation worker and
page pairing; manually reload the built extension after updating.
