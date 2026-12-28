# Recover media placement from a persisted intent

PhotoFlow journals each media move and sidecar relink, so another run can
finish the same operation after interruption. The journal helper runs under
the calling library's existing writer coordination.

The old-sidecar path is the occurrence already associated by discovery. It
can differ from the adjacent source sidecar after external relocation. The
journal validates an existing old sidecar against the intended record ID
and leaves foreign sidecars intact. The journal does not re-run discovery.

### Functional Requirements

- **FR-001**: Before a move or relink, the helper MUST validate the source and destination media paths and reject an occupied different destination or a foreign source or target sidecar. Before writing the intent, validate its old-sidecar path and suffix, library identity, planned record path and expected digest. Before persisting a new intent, require a stable source read matching that expected digest. If that read fails or disagrees, leave the pending directory unchanged. Persist an exclusive per-operation intent with schema, library, source, target, old sidecar, expected digest and intended record before moving media.
- **FR-002**: Recovery MUST require an integer journal schema version of 1, validate journal and record identity, paths, planned destination and digest, and MUST refuse a foreign sidecar. If the destination already exists, verify its bytes and remove a lingering source only if both paths name the same inode on the same device and both bytes match. If only the source exists, verify it, move without overwrite and verify the destination. If neither exists or proof fails, raise and retain the intent.
- **FR-003**: After verifying destination media, the helper MUST store its current signature in the destination sidecar, publish that sidecar, remove a distinct obsolete sidecar when present, then remove the completed intent. Replay the intended record history without adding another move event. Recovery processes JSON intent files, counts successful completions and stops on a conflict.

## Acceptance examples

- A legacy link/unlink interruption left two names for one inode. Recovery
  verifies each and removes the old name before publishing the sidecar.
- Two independent files with equal bytes present an ambiguous collision.
  Keep both files and the journal.
- A clean replay after a crash finishes the same record and retains one
  move event, as verified by counting the events in the published history.
  Running recovery again finds no completed intent to replay.
- A valid source-only intent uses a no-overwrite move and verifies the
  destination. If the bytes change during the move, keep the intent and
  leave the old sidecar intact.
- Same inode numbers on different devices do not establish a shared file.
- Two independent valid intents both complete, and recovery returns two.
- A conflicting first intent leaves the next valid intent pending. Remove
  the conflict and restore the original state of the first target. The
  pending intents can then both finish.

An existing intent file must survive a journal-name collision. If replay encounters a conflicting first intent, it must retain both intents byte-for-byte and end the pass before reading a later valid intent. Exercise failures before publishing the sidecar, removing the old sidecar and removing the journal.

## Source

The [ingestion recovery guide](../../apps/photoflow/README.md#recovery-and-supported-storage)
at `0e8d3a9` lines 261–275 specifies journal order, legacy replay and conflict
handling. The [storage specification](../../apps/web/spec/03-storage.md#one-owner-of-writes)
at that revision describes the shared write order. The original implementation
and runner recovery tests supply the exact media and sidecar preconditions.
