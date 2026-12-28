# Remember the manual PhotoFlow server

The same extension supports a local server and the production server. A user
can close the popup and try again after a failed pairing without retyping the
server. A change to this preference leaves the connected worker on its paired
server. This contract covers the preference helper. Chrome permissions,
pairing exchanges, page sender authorization and connections belong to their
respective callers.

Only uppercase requirement keywords carry the meanings in
[RFC 8174](https://www.rfc-editor.org/info/rfc8174/).

## Acceptance scenarios

1. A new installation with no preference or caller default shows
   `https://photos.lbsa71.net`. A caller can supply a different fallback.
2. With a production pairing, save `https://localhost:8099/` and reopen
   without completing a new pairing. The preference reads back as
   `https://localhost:8099`. The worker still has its production credentials.
3. An invalid edit leaves the previous preference intact. A malformed stored
   origin or failed storage read surfaces an error even with a usable fallback.
4. Save an undefined endpoint. The single preference update contains the
   production origin. The save returns that same origin after storage succeeds.
5. A null value errors at the type gate. An HTTP URL or an HTTPS URL with a
   non-root path errors at the parsed-component gate.
6. Saving a valid address resolves with its normalized origin only after the
   update succeeds. The test MUST allow any scheduling before the update. That return value is the same address the helper stored.

### Functional Requirements

- **FR-001**: The helper MUST default an omitted or undefined endpoint to `https://photos.lbsa71.net`, accept only nonempty strings that parse as absolute HTTPS URLs with root pathname and empty username, password, search and hash components, and return the parsed origin including any nondefault port. It MUST reject any other value.
- **FR-002**: Reading MUST request only `workerOriginPreference`, choose the stored value unless null or absent, otherwise choose the supplied fallback, and apply FR-001 to that choice. It MUST propagate read and validation failures without writing or switching servers.
- **FR-003**: Saving MUST apply FR-001 before any write, await one update containing only `workerOriginPreference` set to the validated origin, and return that origin on success. It MUST propagate failures, make no write on invalid input, and leave the paired worker and its credentials unchanged regardless of pairing success.

## Edge cases and success criteria

Validation first checks that the supplied value is a nonempty string, then uses the browser URL parser's component values. Host case,
default ports and a trailing root slash normalize. An empty query or fragment
delimiter has an empty parsed component. A path that normalizes to the root
has the root pathname. An explicit null endpoint is invalid while a null
stored preference means no selection.

- **SC-001** Every valid example yields its exact expected origin. Invalid
  inputs fail for each forbidden URL component and for bad types or syntax.
- **SC-002** An in-memory storage log shows only the expected key, no writes
  on reads or invalid saves and no retries. A rejected write fails the save.
- **SC-003** Reopening after a preference change returns the selected origin
  and a byte-for-byte equivalent worker record without any pairing call.

Use an absolute URL with a malformed IPv6 host to exercise parser syntax failure. Reading and saving the preference use only the independent storage key. The helper does not perform pairing; failure in a separate pairing flow cannot alter the save performed by this helper. The unit test covers the storage operations and prior worker credential record.

## Existing authority

At revision `be083a1d0f694e26236bfd7b3022affc860777b8` the
[extension guide](../../packages/google-photos/README.md) lines 347–355
describe the default, allowed origins and independence from pairing.
The [web guide](../../apps/web/README.md) lines 153–155 specify persistence
and the existing worker binding. [Contribution rules](../../CONTRIBUTING.md)
lines 36–56 require validation and stopping on failed lookups. The original
[endpoint tests](../../packages/google-photos/test/worker-origin.test.js)
cover local preference persistence, unchanged credentials and invalid inputs.
The [adoption log](../../docs/specks.md) pins the original evidence.
