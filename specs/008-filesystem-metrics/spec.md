# Measure application filesystem access

The wrapper starts with empty counters for its supplied filesystem instance.
The optional scan report counts filesystem port calls and payload bytes.
The report describes application activity rather than kernel, storage device
or external decoder activity.

### Functional Requirements

- **FR-001**: The wrapper MUST forward arguments, results and errors of filesystem operations. Count inventory, list, stat, existence, read, open, write, move, remove, empty-directory removal and lock calls, count entries returned by inventory, and report successful directory removals. The wrapper MUST delegate unknown attribute names unchanged to the underlying filesystem.
- **FR-002**: The wrapper MUST group file counters by application state, sidecar, source JSON and media, in that precedence order. Count stat and existence attempts by role even if the delegate raises, successful opens and reads, returned read bytes, completed atomic writes and their input payload bytes. Streaming `read` and `readinto` calls count the number of bytes returned, including zero on an empty read. Preserve the underlying stream's other attributes.
- **FR-003**: The report MUST return a snapshot of operation and file counters in ordinary dictionaries and describe the scope as filesystem port calls and payload bytes. Changing any returned counter dictionary MUST leave subsequent reports unchanged. Exclude adapter-internal checks, tool file access, system call counts and physical device I/O.

## Acceptance examples

- A path under `.photoflow/` with a `.photo.json` suffix counts only as
  application state. Elsewhere, that suffix counts as a sidecar.

- One successful source JSON read contributes one open, one read and the
  JSON payload size. A two-byte read and a zero-byte end-of-file read on an
  open media stream contribute two read calls and two bytes.
- Failed writes count the attempted port call and contribute no successful
  write or payload bytes.
- Count failed delegation attempts for each type of filesystem call, and
  propagate the original exceptions. A failed stream read contributes no
  successful read or bytes.
- Listing operations forward their prefix. Counting inventory entries does
  not add a separate list or stat call.

## Source

The [ingestion reporting guide](../../apps/photoflow/README.md#recovery-and-supported-storage)
at `5fc2bde` lines 285–299 defines report scope and counters. The existing
adapter and tests supply counter keys and the treatment of operation results.
