"""Disposable, bounded source-JSON cache shards; originals remain authoritative."""

import hashlib
import json

from .model import encoded, input_key


class SourceCache:
    # @spec SPEC-005#REQ-001 @adr ADR-005#DEC-001
    def __init__(self, fs, library_id, summary):
        self.fs, self.library_id, self.summary = fs, library_id, summary
        self.buckets = {}
        # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-003
        self.dirty = set()

    # @spec SPEC-005#REQ-001 @adr ADR-005#DEC-001
    def _bucket(self, path):
        name = hashlib.sha256(path.encode()).hexdigest()[:2]
        if name not in self.buckets:
            entries = {}
            cache_path = f'.photoflow/source-cache/{name}.json'
            try:
                if self.fs.exists(cache_path):
                    value = json.loads(self.fs.read_bytes(cache_path))
                    if (not isinstance(value, dict)
                            or type(value.get('schema_version')) is not int
                            or value['schema_version'] != 1
                            or value.get('library_id') != self.library_id
                            or not isinstance(value.get('entries'), dict)):
                        raise ValueError('invalid cache schema or library identity')
                    entries = value['entries']
            # @spec SPEC-005#REQ-001 @adr ADR-005#DEC-001
            except (OSError, ValueError, RecursionError) as error:
                self.summary.warnings.append(f'source_cache_ignored: {cache_path}: {error}')
            self.buckets[name] = entries
        return name, self.buckets[name]

    # @spec SPEC-005#REQ-002 @adr ADR-005#DEC-002
    def get(self, path, signature):
        _, entries = self._bucket(path)
        value = entries.get(path)
        # @spec SPEC-005#REQ-002 @adr ADR-005#DEC-002
        if not isinstance(value, dict) or value.get('signature') != signature.to_dict():
            return None
        document, sha = value.get('document'), value.get('sha256')
        try:
            valid = (isinstance(document, dict) and isinstance(sha, str) and len(sha) == 64
                     and all(c in '0123456789abcdef' for c in sha)
                     and value.get('key') == input_key([sha, document]))
        except (TypeError, ValueError, RecursionError):
            valid = False
        # @spec SPEC-005#REQ-002 @adr ADR-005#DEC-002
        if not valid:
            self.summary.warnings.append(f'source_cache_ignored: invalid entry for {path}')
            return None
        return {'sha256': sha, 'document': document}

    # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-001 @adr ADR-005#DEC-003
    def put(self, path, signature, document):
        name, entries = self._bucket(path)
        sha, raw = document['sha256'], document['document']
        value = {'signature': signature.to_dict(), 'sha256': sha, 'document': raw,
                 'key': input_key([sha, raw])}
        # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-003
        if entries.get(path) != value:
            entries[path] = value
            self.dirty.add(name)

    # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-003
    def save(self):
        for name in sorted(self.dirty):
            path = f'.photoflow/source-cache/{name}.json'
            # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-003
            try:
                self.fs.atomic_write(path, encoded({'schema_version': 1,
                    'library_id': self.library_id, 'entries': self.buckets[name]}))
                self.summary.source_cache_writes += 1
                # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-003
                self.dirty.remove(name)
            # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-003
            except (OSError, ValueError, RecursionError, OverflowError) as error:
                self.summary.warnings.append(f'source_cache_write_failed: {path}: {error}')
