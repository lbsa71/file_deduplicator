# Adopting Specks in PhotoFlow

## Work log

- At `be083a1`, `npx @lbsa71/specks@0.11.0 --version` printed `0.11.0`.
  Assessment of the clean checkout found 241 tracked entries, 44,926 text
  lines and 15 unknown file roles.
- Policy commit `422a1a7` classified all paths. The original baseline in
  `6470aa4` recorded 177 files missing citations and 22 missing guides.
  No permanent exemptions were granted. Keep that baseline and its history.
- The first capability is the desktop worker's manual server preference.
  Existing user guides and tests describe the intended behavior. Review
  the preference helper separately from pairing, permissions and transport.

## Checks from the repository root

Use full Git history, Python 3.11+ and Node 22.14+ with the pinned CLI.
Review [the project rules](../CONTRIBUTING.md) and [the Specks workflow](../CONTRIBUTORS.md)
before changing behavior.

```sh
npx @lbsa71/specks@0.11.0 doctor
npx @lbsa71/specks@0.11.0 check
python3 -c 'import json, subprocess; subprocess.run(json.load(open("speck.json"))["test"], check=True)'
npx @lbsa71/specks@0.11.0 retrofit --baseline
```

The unit command uses the Python and Node standard libraries. It needs no
package installation, user account, media, or credentials. The explicit test
list in [speck.json](../speck.json) excludes files that use real resources.
When adding or splitting a suite, check [file roles](../specks-policy.json),
update the list and verify the number of cases collected. A mixed file gets
no unit credit until its isolated cases are separated. Test helpers and
fixtures are imported by their suites.

After `make setup-web`, run `npx @lbsa71/specks@0.11.0 test-non-unit` to run the
full legacy core, web, UI and Google package checks. This includes some of the
same cases as the unit command. Count them only once. The browser, PAM and
live checks in the application guides remain separate operational procedures.

## Continue the retrofit

Use `npx @lbsa71/specks@0.11.0 retrofit --baseline --next` to inspect the next
unreviewed excerpt. Keep original documents and cite the evidence for intent.
Use `Status: implemented` for existing behavior. Record unresolved intent for
operator review. Update the spec and decision before a fix, then plan the
change and start with a failing test. An existing implementation needs
characterization evidence without a behavior change.

When a tracked gap closes, run `npx @lbsa71/specks@0.11.0 baseline --refresh`.
Check and commit the narrowed baseline with the changes. Select review IDs
from the committed revision, commit the claims, and run
`npx @lbsa71/specks@0.11.0 rate ID` from a clean checkout. Inspect and commit
the verdict before the next review. A scoped strict check covers only its
selection. Use unfiltered `retrofit --strict` to measure the whole project.

## Initial evidence for the [manual server preference](../specs/001-worker-origin/spec.md)

All hashes below are SHA-256 over full files at
`be083a1d0f694e26236bfd7b3022affc860777b8`. Line numbers refer to that revision.

| File | Lines | SHA-256 |
| --- | --- | --- |
| `packages/google-photos/README.md` | 347–355 | `f58c682d5afa78d56fcbf4940e7166f774632e2d796c589c5d9e7caf8736743d` |
| `apps/web/README.md` | 153–155 | `c1d97f70b638098929ebd9eb5255d37c3948564819f4d134a15e619735fffa6d` |
| `CONTRIBUTING.md` | 36–56 | `9645448fc17f88a11212332e686061009e574b45ae7922b96fd631eed8daae1f` |
| `packages/google-photos/capture-extension/popup.js` | 12–20, 46–55, 100–103 | `17626d1225b19517f74c93979d2689ce5294fdf8eaccd44d2475171cf3001221` |
| `packages/google-photos/src/worker-origin.js` | 1–31 | `294b5e92d97ff3627eb94d83a9190c6be721040f90abd9c1831d7dae394c614f` |
| `packages/google-photos/test/worker-origin.test.js` | 1–57 | `5a42e8efd4100d6eb917b60b641067114b410d1d1fba40dbb56af1737ad2ab00` |

## Endpoint review correction

The first review in `be165d9` found two missing local decision references.
The clarification in `e094522` records why validation and storage both apply.
The correction is confined to evidence for existing behavior.

1. Cite both decisions alongside the persistence and completion tests.
   Keep the implementation and assertions unchanged.
2. Run the endpoint tests and commit the citations. Their new span ID
   depends on those exact bytes.
3. Replace the stale test claim, review both files as one group and require
   a passing strict check for each file.

## Content, workspace and extension review follow-up

The group reviews following `adf4603` recorded concerns about test evidence
and branch citations. The clarified requirements govern the corrections.

1. Exercise stream failure and cleanup as well as digest and equality results.
2. Assert the exact supported scope object as well as navigation round trips.
3. Count browser calls on URL parse failure and cite both endpoint validation gates.
4. Commit the corrections, repin the affected claims and review each group.
   Retain the previous verdicts in the review history.

For the second correction, demonstrate each fake filesystem signature change
and record the read call. Cite the endpoint checks and fallback decision where
they occur. State the form vocabulary and native parser error boundary in the
review evidence, then rerun the scoped reviews.

The buffered-read boundary follows the filesystem adapter's regular-file
check and binary mode. The endpoint save returns the value just persisted.
To close the remaining review findings, cite that return, assert empty
adapter call logs, and exercise the form serializer's generic branches
as well as its supported input cases.

Review the byte result and the stability veto as separate promises. Verify
that a parser error preserves its identity. Characterize the computed-key
collision as an unsupported input handled by the existing server validator.

## Fingerprint regression

The contract review in `2467f78` identified a mismatch between the starting
signature and the separate caller-signature check.

1. Reproduce the race with a fake stat sequence alternating between two
   filenames' signatures for the same path.
2. Compare the captured initial signature directly with the caller's
   signature. Keep the final stat check against that initial result.
3. Run the core and web suites and refresh the affected review claims.

Use a fake that opens both media snapshots before changing a path. Test each
label edit mode with repeated input, then serialize a saved view and parse the
destination. For the pairing envelope, verify the sender succeeds with valid
input and reset all call logs before trying invalid input.

Close the in-memory file snapshots, test opaque account matching and compare
parsed view and photo filters directly with the supplied filters.

## Ingestion cache and move journal

The baseline inventory remains the source for selecting legacy code. Within
ingestion, the source cache and move journal can be characterized independently.
Reuse the memory filesystem and fake IDs. Cover cache misses, shard writes and
replay preconditions directly, then run the ordinary ingestion suite to verify
the caller continues to compose those operations correctly.

Pin the test boundaries identified by the reviews. Verify identity lookup
stops at the first matching tab, retain explicit route filters, and check
the stored endpoint through a failed pairing. For cache and recovery, use
independent fixtures for shard routing, unreadable entries, intent
collisions and interruption at publication steps.

## Cache regression

The cache review in `ba212ab` exposed permissive schema comparison, a parser
recursion failure that bypassed the cache miss, and duplicate writes after a
successful save. Reproduce all three cases on memory storage, then validate
the parsed version precisely, catch the parser failure, and clear each
successful dirty flag. Verify that a failed shard remains retryable.

Keep the preference suite independent of page pairing. Exercise place
replacement and reset, record tab enumeration for a shape-valid account,
and count move events in recovery fixtures. Cite the file setup and hash
returns where the review identified missing authority.

The helper-level page pairing review in `6e162d1` found that a null message
raised a native type error. Verify that missing and non-object messages
reach the existing `PAIR_CODE` diagnostic with empty adapter logs. Verify
short-circuit reads and lazy shard loading through call logs.

Verify a later-block mismatch, mutations between stream opens, isolated
unchanged-cache puts and each signature field. Exercise default-port
normalization and the tab calls for a successful opaque-account match.

## Current review state

The manual worker endpoint and the web package's descriptive module docstring
have passing reviews. Use the committed ledgers to see the verdict for each
active claim. Stable content checks, saved workspace, page pairing, source
cache, move recovery, local photo decisions, filesystem metrics and both
ExifTool adapters have pinned contracts and passing characterization tests.
Their independent review findings remain open.

Review attempts are preserved in [the ratings ledger](../specks-ratings.jsonl).
For the open groups, compare the pinned packet with the reported excerpt
before changing code or rerunning a rating. In particular, three findings
reported at `98602b9` describe evidence already in the committed tests:

| Claim | Existing evidence |
| --- | --- |
| Later byte differences after a matching block | `test_full_comparison_checks_content_and_unequal_lengths` uses identical 1 MiB blocks followed by differing bytes. |
| A changed cached document with a matching checksum | `test_matching_entry_misses_if_its_payload_cannot_be_verified` builds the checksum from the original entry before replacing the document. |
| A production sender with an explicit HTTPS default port | `production pairing accepts a well-formed maximum-length account identifier` supplies `https://photos.lbsa71.net:443/studio` and asserts the resulting canonical origin. |

Later findings also need to be checked against the exact excerpt. The
geocoder's explicit-directory test uses distinct fixture bytes and verifies
both concrete file reads. The embedded reader test verifies the exact
returned metadata, native path and the absence of a batch call for a
line-breaking filename. Keep these tests and the independent findings intact.

The empty ingestion test package marker also remains pending. Specks 0.11.0
sends an empty file as null text and the reviewers could not determine its
classification. Its Git blob and empty excerpt are pinned in the ledgers.

Move recovery has unit evidence for source-only replay, same-inode paths
on different devices and multiple valid intents. The storage adapter suite
checks atomic file publication. The baseline report lists remaining original
paths and the unfiltered strict report includes paths added during adoption.

## Replay and review evidence

Verify the move journal with explicit port calls for invalid paths, same-path
relinks, source-only recovery, destination changes, device mismatches and
multiple completed intents. The empty test package marker remains a tool
limit while the reviewer treats its pinned text as unavailable. Use the existing storage checks for the real
atomic write adapter. Keep comparison, cache, saved-route and endpoint
fixtures focused on what their helpers return or call.

The move replay contract review in `4d57507` found a coercion bug in the
journal version gate. Prove that boolean and floating-point versions fail
without changing media or the intent. Use an explicit write-free comparison
fixture for each failure and cite the missing-media and recovery file gates.

## Source sidecar guard

The move review in `8cb2a79` found that a foreign sidecar beside the source
was ignored when the intent named another old sidecar. The discovery owner
can supply an associated old sidecar from another directory. Check both
relationships and preserve the existing orphan-relink workflow. A failing
replay keeps the intent and every media and sidecar file.

Verify the preference with a storage call log, and keep pairing checks in
their own helper suite. Confirm both journal fixtures can complete after
the first conflict is removed. Add explicit open-failure, checksum, missing
Trash media and malformed sender examples identified by the reviews.

## Validate before persisting a move intent

Use the same path, library, record and digest validation before writing a
new intent and before replaying one. The review in `52f94c4` identified a
new intent that could be written and then immediately rejected. Prove that
malformed new requests leave the pending directory empty, reuse the
validator and rerun the replay and integration suites.

## Independent review follow-up

Test a saved-view link from a sign-in route and a photo route. Assert both
the generic pairing message and its code, and inspect the call order on
adapter failure. Verify manifest retention by content and prove the later
intent goes unread on a conflict. Characterize Trash sidecar digest selection
and passthrough of unknown filesystem attributes. Cite the source-cache
fixture schema and the content checks at their respective assertions.

## Stream error regression

The behavior review in `422b878` found that a callable iterator treats a
raised `StopIteration` as end of file. Reproduce the false equality result
with one failed read and one empty stream. Use direct bounded reads to keep
zero-byte EOF distinct from a stream exception. Retain the post-close
signature checks and rerun the content tests. The other review follow-ups
exercise unchanged behavior directly in their isolated fixtures.

## Verify the plan before crossing its write boundary

The reviews in `349405a` and `3e9e679` exposed live input changes between
validation and dispatch. For a move, change the source bytes before calling
prepare and assert that no pending manifest is left behind. Verify the source
before journaling and reuse its stat signature only while it stays current.
For page pairing, mutate the original envelope in the tab adapter and check
the exact outgoing request. Retain the validated account and code locally
before the first asynchronous call. Rerun the isolated and legacy suites.

Cite the snapshot at the assignment identified by the contract review.

## Offline geocoder and isolated review boundaries

Trace the offline adapter using the documented ExifTool command contract.
Mock executable search, path access and subprocess output. Keep the existing
disk-backed place smoke test separate. Exercise provider identity, ordered
queries, empty results and rejection of malformed response documents.
Keep the geocoder tests in a separate review span of the existing isolated
metadata-adapter suite to preserve the configured unit command.

For the other review findings, verify the production wrong-port URL with a
named case, the whole persisted shard envelope, extra stored decision
fields, a single occurrence's Restore precedence and overlapping file roles.

## Reject an invalid offline observation

Pass a singleton array containing a scalar, array or null through the fake
ExifTool subprocess. Prove these shapes cannot complete a lookup. Check
member type before mapping its fields, then rerun the adapter suite.
Also change each dataset file independently and compare provider versions.

## Cache overflow, historical timestamps and metric delegation

Inject an overflow for one dirty shard and show that the next shard can
still save. Feed an offset-free historical decision into migration and
require zero output writes. Use the same timestamp validation on stored
and reconstructed decisions. Have a fake atomic-write delegate return an
opaque value and verify that the metrics wrapper forwards it along with
the call's arguments. Run each failing case before correcting the adapters.
Also test the exact pairing order and empty geocoder output on success.

## Keep pairing bound to the identity lookup

The contract review in `8a4efe3` found a mutable tab descriptor could
change IDs during identity lookup. Reproduce the mismatch and use the
same captured tab ID for lookup and pairing. Separate the geocoder unit
file after review raised media extraction concerns outside its span.
That changes the unit command and requires rebuilding the affected ratings.

## Trace the embedded metadata reader separately

Keep the existing isolated metadata tests and trace their version, batch
and fallback evidence to the reader contract. Select the reader class
independently of the filesystem, clock and UUID adapters in its module.

## Validate ExifTool argument and result boundaries

Use the fake subprocess to show that a multiline geocoder argument would
reach the stdin argument file. Reject the argument before dispatch.
For embedded metadata, reject a singleton JSON object outside the required
array. Exercise consumption of a prepared row, individual fallback, and
typed errors through the same mocked process boundary.

Exercise both coordinate fields and both line delimiters. Check an arbitrary
localhost port and retain partial batch rows when ExifTool reports status 1.

Include the shared origin validator in the pairing review's source evidence.
Inspect the geocoder exception explicitly and cover non-array batch output
with an independent individual read.

## Reject non-record pairing envelopes

Reproduce the contract counterexample with a populated Date object. Validate
the envelope before reading its fields or contacting the browser adapters.
Check that a plain null-prototype envelope still reaches pairing. Also
verify late geocoder failure and exact ExifTool input-to-row matching.

Test each invalid account and code independently. Observe which dataset
files the geocoder reads and distinguish an individual row error from a
subprocess error. The latest review packets remain in the ratings ledger.

Wait for the storage fake's write-start signal instead of assuming one
microtask turn. Use distinct database contents, both permitted message
prototypes, and a skipped media path with path-specific metadata.
