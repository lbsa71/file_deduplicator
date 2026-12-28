# Reuse validated source JSON

The source cache stores disposable copies of imported JSON and its digest.
The source file and its preserved observations remain authoritative.
These requirements cover only `SourceCache` and its calls through the
filesystem port. A miss returns no document.

### Functional Requirements

- **FR-001**: The cache MUST route a path to one of 256 shards using the first two lowercase hexadecimal digits of the SHA-256 of its UTF-8 bytes. Load each shard lazily at most once per cache instance. Keep the full source path as the entry key, including when paths share a shard. Use an empty shard for an absent file and warn and ignore an unreadable or malformed shard, a schema version other than the integer 1 or a different library ID. Treat parser recursion failure as malformed data.
- **FR-002**: A cache hit MUST require a mapping entry, the complete matching stat signature, an object document, a lowercase 64-digit SHA-256 string and a matching canonical checksum of the digest and document. A missing or non-object entry or a different signature MUST return a miss without a warning. A matching signature with an invalid document, digest or checksum MUST warn and return a miss. Return only the stored source digest and document for a hit.
- **FR-003**: Putting a source MUST record its complete signature, digest, document and checksum and mark the shard dirty only when the stored entry changes. Saving MUST write only dirty shards in name order, with schema version 1 and library identity, and count successful writes. Clear each successfully written dirty flag. On a shard write or serialization failure reported as OSError, ValueError, RecursionError or OverflowError, warn, preserve the dirty flag for retry and continue with other shards.

## Acceptance examples

- On construction the cache performs no shard read. An interleaved sequence
  of lookups into two shards reads both at most once and leaves an unused
  third shard unread. A change to any one of the five stat-signature
  fields causes a miss.
- A cache for another library does not supply a document. The cache keeps
  an empty in-memory shard and records a warning.
- A timestamp-identical file with a different inode misses the cache.
- A checksum mismatch is a miss even for an otherwise valid document. The
  caller can reread the source. When the document and its checksum are
  both updated consistently and the signature still matches, the cache
  returns the updated document, including fields it does not interpret.
- Updating one path leaves other shard files and the original source bytes alone.
  Replacing an existing entry with a changed signature persists the new
  signature together with the document, digest and checksum inside the
  same schema-versioned, library-bound shard. A new entry
  has the same complete format, including its checksum on first save.

The two hex digits are derived independently for each UTF-8 path. Fixture
construction uses that naming rule and writes the expected schema directly. Existing shard read errors warn once per cache instance. The stored key is the checksum over the source digest and object.

## Source

The [ingestion guide](../../apps/photoflow/README.md#one-pass) at `0e8d3a9`
lines 198–206 describes the cache requirements. The same revision's cache
module records shard names and entry format. The existing runner tests cover
corruption, foreign identities, unchanged passes and original rereads.
