# Open saved views and prepare batch edits

Opening a saved view restores a query, including combined collection scopes.
A batch edit describes a change for the selected photos. These requirements
cover the web client's conversion of saved queries and form input. The batch
server owns operation validation, target selection and revision checks.

The form supplies the action, label field, mode and favourite choice. Its
label fields are Tags, People, Albums and Place hierarchy. The Place
hierarchy control offers Replace and Reset. The serializer assumes that form vocabulary for FR-001 and FR-002.
It also receives the form's initial blank value for a move or a date. The
serializer is not a request validator. Its generic action and mode branches
pass through the identifiers to the server's validation, and the favourite
branch treats any non-reset value other than `yes` as false. The empty-value rule applies before dispatch for every label mode except
Reset and Replace. For nonempty labels, the serializer sets the computed
property named by the mode. If an unsupported mode equals `action`, that
computed property replaces the discriminator. A draft for tags in mode
`action` with value `Trip` serializes as `{"action":{"tags":["Trip"]}}`.
The server rejects this operation. An unsupported mode with no labels
reports the same missing-label error as Add and Remove. The form only offers
the supported actions and modes.

### Functional Requirements

- **FR-001**: A batch edit MUST encode Add, Remove, Replace and Reset as distinct label operations. Split on newlines, trim entries, drop blanks and keep unique labels in first-seen order. A comma inside a label stays part of that label. Reject an empty Add or Remove. An empty Replace clears the field. Reset removes the override for the selected label field. For an unsupported mode, reject empty labels and otherwise preserve the computed mode key, including a key that collides with the action field, for server validation.
- **FR-002**: For a supported draft, the client MUST encode favourite Yes and No as explicit boolean values and Reset as removal of the favourite override. A date correction carries the entered value, uses null for an empty value and can reset the override. Move requires a destination folder ID. Trash and Restore carry only their action. An unrecognized action is forwarded as an action-only draft for server validation. A non-reset favourite value other than Yes encodes false.
- **FR-003**: Opening a saved view MUST restore its query, filters and full collection scope and reset pagination and the photo, sign-in and return route state. Replace all previous route filters with the saved filters or an empty filter set when none are saved. Use Trash, Folders, Favorites, Duplicates and Photos in priority order when selecting the main view. Store the folder, duplicate, favourite and Trash scope predicates that differ from that view's defaults so navigation and photo links preserve those constraints.

## Acceptance examples

- Adding `Doe, Jane` on its own line adds one label. A blank Replace and a Reset
  have different payloads.
- Selecting favourite No sets false explicitly. Reset removes the override.
  The operation builder raises for a missing destination instead of returning
  a move payload.
- A saved view for a folder, Trash and favourite photos opens on Trash, retains
  the two remaining scope constraints and starts on the first page. A saved
  view with no filters opens with an empty filter set, even from a page that
  currently has filters. Its decoded route retains the original saved
  search and filters when they are present. Query
  filter values remain identical when that saved view or a photo link is parsed.

A saved view produces a new collection URL. It clears a previous photo
selection as well as a sign-in URL and its return destination. It keeps both the explicit filter values and the ordinary collection scope, including a favourite filter that conflicts with the favourite collection.

## Source

The accepted [visual query and batch decision](../../apps/web/spec/adr/0001-visual-querying-and-saved-views.md)
at `0e8d3a9` lines 51–96 and the [web guide](../../apps/web/README.md)
lines 257–274 describe persistence, separate operations and batch preview.
The existing batch route tests exercise scope round trips. The implementation and
form supply the payload shapes and defaults for those documented operations.
