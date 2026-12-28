"""One journal per move/relink; replay finishes the same intended record."""

import copy
import json

from .content import fingerprint, stable
from .model import PENDING, SIDECAR, Record, encoded, relative_path


class MoveJournal:
    # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
    def __init__(self, fs, ids, library_id):
        self.fs, self.ids, self.library_id = fs, ids, library_id

    # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001
    def _check_sidecar(self, path, record_id):
        if self.fs.exists(path):
            record = Record.parse(self.fs.read_bytes(path), self.library_id)
            if record.id != record_id:
                raise ValueError(f'sidecar collision at {path}')

    # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002
    def _verify(self, path, expected_sha):
        signature = self.fs.stat(path)
        if fingerprint(self.fs, path, signature)[0] != expected_sha:
            raise ValueError(f'content conflict at {path}')
        return signature

    # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
    def prepare(self, record, source, target, old_sidecar):
        intent = {'schema_version': 1, 'library_id': self.library_id,
                  'source': source, 'target': target, 'old_sidecar': old_sidecar,
                  'sha256': record.sha, 'record': copy.deepcopy(record.data)}
        # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
        self._validated_intent(intent, "new move")
        if source != target and self.fs.exists(target):
            raise FileExistsError(f'destination already exists: {target}')
        # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
        self._check_sidecar(source + SIDECAR, record.id)
        self._check_sidecar(target + SIDECAR, record.id)
        self._check_sidecar(old_sidecar, record.id)
        # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
        source_signature = self._verify(source, record.sha)
        journal_path = PENDING + '/' + self.ids.new() + '.json'
        self.fs.atomic_write(journal_path, encoded(intent), replace=False)
        return self.finish(journal_path, intent, source_signature=source_signature)

    # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001
    def _validated_intent(self, intent, label):
        if (not isinstance(intent, dict)
                or type(intent.get('schema_version')) is not int
                or intent['schema_version'] != 1
                or intent.get('library_id') != self.library_id):
            raise ValueError(f'invalid journal: {label}')
        record = Record.parse(encoded(intent['record']), self.library_id)
        source = relative_path(intent['source'], media=True)
        target = relative_path(intent['target'], media=True)
        old_sidecar = relative_path(intent['old_sidecar'])
        # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001
        if not old_sidecar.endswith(SIDECAR) or intent['sha256'] != record.sha or record.path != target or not record.sha:
            raise ValueError(f'inconsistent journal: {label}')
        return record, source, target, old_sidecar

    # @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
    def finish(self, journal_path, intent, *, source_signature=None):
        record, source, target, old_sidecar = self._validated_intent(intent, journal_path)
        new_sidecar = target + SIDECAR
        # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001
        self._check_sidecar(source + SIDECAR, record.id)
        self._check_sidecar(old_sidecar, record.id)
        self._check_sidecar(new_sidecar, record.id)
        # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
        if source_signature is not None:
            stable(self.fs, source, source_signature)
        # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-002
        if self.fs.exists(target):
            # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002
            if source != target or source_signature is None:
                self._verify(target, record.sha)
            # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-002
            if source != target and self.fs.exists(source):
                self._verify(source, record.sha)
                a, b = self.fs.stat(source), self.fs.stat(target)
                # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-002
                if (a.device, a.inode) != (b.device, b.inode):
                    raise ValueError(f'ambiguous destination collision at {target}')
                # Interrupted link/unlink: both paths name the very same inode.
                # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-002
                self.fs.remove(source)
        # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-002
        else:
            # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-002
            if not self.fs.exists(source):
                raise ValueError(f'both media paths missing for {journal_path}')
            # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002
            if source_signature is None:
                self._verify(source, record.sha)
            self.fs.move_no_replace(source, target)
            self._verify(target, record.sha)
        # @spec SPEC-006#REQ-003 @adr ADR-006#DEC-003
        record.file['fingerprint'] = self.fs.stat(target).to_dict()
        self.fs.atomic_write(new_sidecar, record.to_bytes(), replace=self.fs.exists(new_sidecar))
        # @spec SPEC-006#REQ-003 @adr ADR-006#DEC-003
        if old_sidecar != new_sidecar and self.fs.exists(old_sidecar):
            self.fs.remove(old_sidecar)
        self.fs.remove(journal_path)
        return record

    # @spec SPEC-006#REQ-003 @adr ADR-006#DEC-003
    def recover(self):
        recovered = 0
        for path in self.fs.list_files(PENDING):
            # @spec SPEC-006#REQ-003 @adr ADR-006#DEC-003
            if path.endswith('.json'):
                self.finish(path, json.loads(self.fs.read_bytes(path)))
                recovered += 1
        return recovered
