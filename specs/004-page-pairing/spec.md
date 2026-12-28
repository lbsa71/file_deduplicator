# Bind page pairing to PhotoFlow and the selected Google account

This contract covers the background extension helper for page-based pairing.
It uses supplied browser and pairing adapters. The pairing exchange and the
web page's response to the user sit outside this helper.

Rejecting either sender metadata or input must leave tab listing, identity
lookup and pairing untouched. Tests record each adapter call independently.

### Functional Requirements

- **FR-001**: Before accessing Google tabs, the helper MUST require a parsed HTTPS sender URL with no username or password, production origin `https://photos.lbsa71.net` or hostname `localhost`, frame ID zero and an integer sender tab ID. A URL that parses successfully but fails one of the sender checks MUST produce `PAIR_ENDPOINT`. If the URL parser throws, the helper MUST propagate that parser error before calling any adapter.
- **FR-002**: Before accessing Google tabs, the helper MUST require a 43-character base64url code and a nonempty string account identifier of at most 4,096 JavaScript string units. Reject each invalid code or account independently when the other field and sender are valid. Require an ordinary record with Object.prototype or a null prototype. Apply the same field checks to both forms. A missing envelope, array, non-record envelope or invalid field MUST produce `PAIR_CODE`.
- **FR-003**: The helper MUST inspect candidate tabs in the order supplied by the adapter, regardless of tab ID and pair exactly once with the first observed account that equals the requested account. Use the exact account and code values that passed validation, even if either property on the original envelope changes during enumeration. Derive the normalized origin from the parsed sender through the shared origin validator specified in SPEC-001#REQ-001. Pass only that origin, supplied code and the same tab ID used for the successful identity lookup to the pairing adapter. Return the adapter result. If no tab matches, fail with `PAIR_SESSION`. A tab or pairing adapter rejection MUST propagate without trying another pairing. Explicit validation diagnostics use the message `Page pairing stopped` and the indicated code.

## Acceptance examples

- A top-level page at `https://localhost:8099/photos` supplies the origin
  `https://localhost:8099`. A claimed origin in the message is ignored. A sender at `https://localhost:10443/photos` supplies origin
  `https://localhost:10443` by the same rule. The explicit default HTTPS port on the production URL has the same origin.
  `https://photos.lbsa71.net:444/` yields `PAIR_ENDPOINT` with no adapter calls.
- Reject an untrusted sender or malformed code before listing tabs. Missing
  frame or tab metadata gives the endpoint diagnostic. Account length is
  measured in UTF-16 code units, including both units of an emoji. Pairing
  input tests use a valid sender and independently record all three adapters.
  Account identifiers are opaque and match exactly. A whitespace-only
  value passes the shape gate and still requires a matching observed account.
  Verify that tab listing starts for this shape-valid account. Record
  both the error and zero calls to the tab, identity and pair adapters when
  the sender URL cannot be parsed. Exercise a malformed HTTPS host with the
  platform parser, which throws `TypeError` for malformed HTTPS hosts.
  A deterministic parser failure fixture can
  prove error identity as well as adapter isolation.
- When the first tab is signed in to a different account and the second matches,
  pair with the second. If all accounts differ, issue no pairing request.

A skipped candidate before the match and a second matching tab after it distinguish ordered lookup from looking up all tabs first.

## Source

The [extension guide](../../packages/google-photos/README.md) at `0e8d3a9`
lines 357–363 describes sender binding, the matching account and refusal of
subframes and other origins. The [contribution rules](../../CONTRIBUTING.md)
require validation and propagation of failed lookups. The existing extension
helper and its callers supply the precise input shape and diagnostics.
