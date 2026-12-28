# Stable content checks

PhotoFlow uses the complete bytes to establish content identity and to verify
potential duplicate matches. The protection also applies when a comparison
finds a difference.

### Filesystem boundary

This module receives blocking, buffered regular-file reads through
`FileSystem.open_binary`. A successful read fills the requested size or
returns the remaining bytes at end of file. PhotoFlow's local adapter opens
a regular file in buffered binary mode. Socket, nonblocking and other
short-read streams are outside this contract.

### Functional Requirements

- **FR-001**: A stability check MUST compare the current complete stat signature with the supplied signature and raise `ChangedError` on a mismatch.
- **FR-002**: Fingerprinting MUST return the lowercase SHA-256 digests of the whole byte stream and its first 1,024 bytes, in that order. If a prior signature is supplied, require the initial stat result to match it before opening the stream. Compare the final stat result with that same initial result before returning the digests.
- **FR-003**: Byte comparison MUST return true only for identical complete media bytes and MUST detect unequal lengths and differing bytes.
- **FR-004**: Byte comparison MUST reject a signature change on either side before returning any result, including after finding unequal bytes.

## Acceptance examples

- Two files that share the first 1,024 bytes and differ later have the same
  sample digest and distinct full digests.
- A mismatch in the first block requires no reads of the second block. Check
  the left signature first and check the right signature if the left is
  stable. A changed signature ends validation immediately. If the first blocks match and later blocks
  differ, the later difference determines the result. A file replaced
  between the two opens also fails the stability check.
- Read the fingerprint sample and subsequent blocks through bounded reads.
  A replacement after an initially matching signature still causes failure.
  A right-stream open error closes the already-open left stream.
- An empty file yields the digest of empty bytes for both values. A shorter
  file uses all its bytes as its sample.
- A file that changes while being read cannot establish a stable fingerprint.
  If either compared file changes, the comparison fails even when the bytes
  already differed. Unit tests change the stat signature through the fake
  filesystem after both streams open. The stream still returns its original
  bytes, and the test checks that the path signature changed. The in-memory
  filesystem closes those snapshots at the end of the read.
  A stale starting signature prevents the file from opening.
- When the opened streams contain different bytes, changing either path
  after both opens still raises a signature error.
- Acquire streams using the filesystem context manager. A stream open or
  read failure, including a stream read raising `StopIteration`, reaches the caller unchanged instead of producing a digest or a
  comparison. The context closes streams that already opened.

Use independent in-memory streams to model both kinds of race. Replacing a
path after both streams open can leave equal bytes in the original streams.
Replacing a path between opens can yield unequal bytes or equal bytes. The
stat signature decides whether either outcome may be returned.

## Source

The [ingestion guide](../../apps/photoflow/README.md) at `0e8d3a9`
lines 72–90, 185–190 and 212–224 defines full and sample digests, source stability
and byte comparison before establishing duplicate relationships. The code at
that revision supplies the comparison and streaming details. The unit test
uses synthetic bytes and an in-memory filesystem.
