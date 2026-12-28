"""Optional counters at the filesystem port, rather than kernel/device counters."""

from collections import Counter, defaultdict
from contextlib import contextmanager

from .model import SIDECAR, STATE


class _Reader:
    # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-002
    def __init__(self, stream, counters):
        self.stream, self.counters = stream, counters

    # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-002
    def __getattr__(self, name):
        return getattr(self.stream, name)

    # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-002
    def read(self, size=-1):
        data = self.stream.read(size)
        self.counters['read_calls'] += 1
        self.counters['read_bytes'] += len(data)
        return data

    # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-002
    def readinto(self, buffer):
        count = self.stream.readinto(buffer)
        self.counters['read_calls'] += 1
        self.counters['read_bytes'] += count or 0
        return count


class MeteredFileSystem:
    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def __init__(self, fs):
        self.fs = fs
        self.operations = Counter()
        self.files = defaultdict(Counter)

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def __getattr__(self, name):
        return getattr(self.fs, name)

    # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-002
    def _file(self, path):
        role = ('state' if path.startswith(STATE + '/') else
                'sidecar' if path.endswith(SIDECAR) else
                'source_json' if path.endswith('.json') else 'media')
        return self.files[role]

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def inventory(self, prefix=''):
        self.operations['inventory'] += 1
        result = self.fs.inventory(prefix)
        self.operations['enumerated_files'] += len(result.files)
        self.operations['enumerated_directories'] += len(result.directories)
        return result

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def list_files(self, prefix=''):
        self.operations['list_files'] += 1
        return self.fs.list_files(prefix)

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def list_directories(self):
        self.operations['list_directories'] += 1
        return self.fs.list_directories()

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def stat(self, path):
        self.operations['stat'] += 1
        self._file(path)['stat_calls'] += 1
        return self.fs.stat(path)

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def exists(self, path):
        self.operations['exists'] += 1
        self._file(path)['exists_calls'] += 1
        return self.fs.exists(path)

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def read_bytes(self, path):
        self.operations['read_bytes'] += 1
        data = self.fs.read_bytes(path)
        counters = self._file(path)
        counters['read_opens'] += 1
        counters['read_calls'] += 1
        counters['read_bytes'] += len(data)
        return data

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    @contextmanager
    def open_binary(self, path):
        self.operations['open_binary'] += 1
        with self.fs.open_binary(path) as stream:
            counters = self._file(path)
            counters['read_opens'] += 1
            yield _Reader(stream, counters)

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def atomic_write(self, path, data, *, replace=True):
        self.operations['atomic_write'] += 1
        result = self.fs.atomic_write(path, data, replace=replace)
        self._file(path)['atomic_writes'] += 1
        self._file(path)['written_bytes'] += len(data)
        return result

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def move_no_replace(self, source, target):
        self.operations['move_no_replace'] += 1
        return self.fs.move_no_replace(source, target)

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def remove(self, path):
        self.operations['remove'] += 1
        return self.fs.remove(path)

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def remove_empty_directory(self, path):
        self.operations['remove_empty_directory'] += 1
        removed = self.fs.remove_empty_directory(path)
        self.operations['directories_removed'] += bool(removed)
        return removed

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    @contextmanager
    def lock(self):
        self.operations['lock'] += 1
        with self.fs.lock():
            yield

    # @spec SPEC-008#REQ-003 @adr ADR-008#DEC-003
    def stats(self):
        return {'scope': 'filesystem port calls and payload bytes; excludes internal path checks, '
                         'ExifTool reads, kernel syscalls, and physical device I/O',
                'operations': dict(self.operations),
                'files': {role: dict(counts) for role, counts in self.files.items()}}
