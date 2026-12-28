# Preserve local photo decisions by content

The library records dated local Trash, Restore and favourite decisions by
the media's full content digest so an import of the same bytes can recover
the owner's decisions. These requirements cover reading decisions and
recovering them from older sidecar histories. Applying decisions to an
ingestion pass belongs to the calling stages.

### Functional Requirements

- **FR-001**: The decision path MUST accept only a 64-digit lowercase hexadecimal SHA-256 string and resolve to its JSON file under the library's photo-decision directory. An absent file returns an empty mapping. Reject a decision file with unknown decision kinds, invalid values or timestamps that lack an offset. Trash uses a boolean value. Favourite accepts a boolean or null for a reset. Preserve additional properties on an individual decision such as its provenance record ID.
- **FR-002**: The photo Trash manifest MUST retain the original relative path and identify the media and record under the Trash directory for the occurrence ID. Preserve the media's final suffix. Treat an occurrence as new only when it has no last-processed stamp and its lifecycle is not active.
- **FR-003**: The loader MUST prefer an existing decision file for the same digest and field. For missing fields, inspect unblocked records and trashed record manifests. Reject a selected historical decision whose timestamp cannot be parsed or lacks an offset before persisting any migration. Use the latest relevant event within each record's current content history and the latest timestamp across occurrences of the same digest. Within one content era, a later Restore supersedes an earlier Trash for the same record. Stop looking backward at a content change even if the new era has no event of a particular type. On an exact timestamp tie between occurrences, preserve the first encountered value. Recognize local Trash, Restore, setting a boolean favourite, and resetting a favourite. Use the digest already saved in a valid Trash sidecar. When an older sidecar lacks one, determine it from a stable read of the Trash bytes. Return the combined decisions and persist recovered fields only in a writable pass.

## Acceptance examples

- A saved local favourite survives a newer favourite event in a legacy
  sidecar. A missing Trash field can still be recovered from that sidecar.
- A valid Trash value with a syntactically valid but offset-free timestamp
  is rejected as a stored decision. A legacy Trash manifest with neither a
  digest nor readable media cannot supply a decision or cause a write.
- A favourite recovered from an active occurrence and a Trash choice
  recovered from another occurrence in Trash can appear in the same
  decision file for the shared digest.
- A Restore supersedes an earlier Trash event for the same current bytes.
  A decision made before a content change is excluded.
- Reconstructing decisions during a preview returns the same choices as a
  writable load from the same starting state and leaves all files intact.

## Source

The [storage specification](../../apps/web/spec/03-storage.md#trash-and-duplicates)
at `5fc2bde` lines 128–142 defines dated content-keyed decisions, recoverable
Trash and precedence over imported values. The previous PhotoFlow
implementation and tests provide the working data format.
