"""Exercise journal order and conflict handling with in-memory storage."""

from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from photoflow.model import PENDING, SIDECAR, Record, encoded
from photoflow.moves import MoveJournal
from tests.fakes import FakeIds, MemoryFS


class MoveJournalTests(unittest.TestCase):
    def setUp(self):
        self.fs = MemoryFS()
        self.source = "inbox/a.jpg"
        self.target = "undated/a.jpg"
        self.ident = "00000000-0000-0000-0000-000000000001"
        self.foreign_id = "00000000-0000-0000-0000-000000000002"
        self.library = "test-library"
        self.fs.put(self.source, b"photo")
        self.before = Record.create(self.ident, self.library, self.source)
        self.old = self.source + SIDECAR
        self.new = self.target + SIDECAR
        self.fs.put(self.old, self.before.to_bytes())
        self.record = Record.create(self.ident, self.library, self.target)
        self.record.file["sha256"] = sha256(b"photo").hexdigest()
        self.journal = MoveJournal(self.fs, FakeIds(), self.library)

    def prepare(self):
        return self.journal.prepare(self.record, self.source, self.target, self.old)

    def interrupt(self):
        with patch.object(self.fs, "move_no_replace", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.prepare()
        journal, = self.fs.list_files(PENDING)
        return journal

    # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
    def test_conflicting_destination_or_sidecar_fails_before_journaling(self):
        cases = [
            (self.target, b"foreign", FileExistsError),
            (self.new, Record.create(self.foreign_id, self.library, self.target).to_bytes(), ValueError),
            (self.old, Record.create(self.foreign_id, self.library, self.source).to_bytes(), ValueError),
        ]
        for path, data, error in cases:
            with self.subTest(path=path):
                prior = self.fs.data.get(path)
                self.fs.put(path, data)
                before = dict(self.fs.data)
                with self.assertRaises(error):
                    self.prepare()
                self.assertEqual(self.fs.data, before)
                self.assertEqual(self.fs.list_files(PENDING), ())
                if prior is None:
                    self.fs.remove(path)
                else:
                    self.fs.put(path, prior)

    # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
    def test_persist_before_move_then_publish_and_clear_journal(self):
        calls = []
        def observe(action, path):
            calls.append((action, path))
            if action == "move":
                journal, = self.fs.list_files(PENDING)
                intent = json.loads(self.fs.data[journal])
                self.assertEqual(intent, {
                    "schema_version": 1, "library_id": self.library,
                    "source": self.source, "target": self.target,
                    "old_sidecar": self.old, "sha256": self.record.sha,
                    "record": self.record.data,
                })

        self.fs.fail_on = observe
        result = self.prepare()
        self.assertTrue(calls[0][1].startswith(PENDING + "/"))
        self.assertEqual(calls[0][0], "write")
        self.assertEqual(calls[-3:], [("write", self.new), ("remove", self.old),
                                     ("remove", calls[0][1])])
        self.assertEqual(self.fs.data[self.target], b"photo")
        self.assertEqual(result.file["fingerprint"], self.fs.stat(self.target).to_dict())
        self.assertEqual(self.fs.data[self.new], result.to_bytes())
        self.assertFalse(self.fs.exists(self.source))
        self.assertEqual(self.journal.recover(), 0)

    # @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
    def test_legacy_link_replay_retires_source_and_preserves_intended_record(self):
        journal = self.interrupt()
        self.fs.link(self.source, self.target)
        self.fs.put(PENDING + "/note.txt", b"unrelated")
        intended = json.loads(self.fs.data[journal])["record"]
        self.assertEqual(self.journal.recover(), 1)
        self.assertFalse(self.fs.exists(self.source))
        self.assertFalse(self.fs.exists(journal))
        self.assertFalse(self.fs.exists(self.old))
        self.assertEqual(self.fs.data[self.target], b"photo")
        published = json.loads(self.fs.data[self.new])
        self.assertEqual(published["record_id"], intended["record_id"])
        self.assertEqual(published["history"], intended["history"])
        self.assertEqual(sum(event["type"] == "moved" for event in published["history"]),
                         sum(event["type"] == "moved" for event in intended["history"]))
        self.assertEqual(self.fs.data[PENDING + "/note.txt"], b"unrelated")

    # @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
    def test_independent_equal_copy_and_missing_paths_retain_the_intent(self):
        journal = self.interrupt()
        self.fs.put(self.target, b"photo")
        before = dict(self.fs.data)
        with self.assertRaisesRegex(ValueError, "ambiguous destination"):
            self.journal.recover()
        self.assertEqual(self.fs.data, before)

        self.fs.remove(self.target)
        self.fs.remove(self.source)
        before = dict(self.fs.data)
        with self.assertRaisesRegex(ValueError, "both media paths missing"):
            self.journal.recover()
        self.assertEqual(self.fs.data, before)
        self.assertIn(journal, self.fs.data)

    # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002
    def test_replay_rejects_bad_schema_identity_and_digest(self):
        journal = self.interrupt()
        intent = json.loads(self.fs.data[journal])
        for patch_fields in (
            {"schema_version": 2}, {"library_id": "foreign"},
            {"record": {**intent["record"], "library_id": "foreign"}},
            {"target": "undated/wrong.jpg"}, {"source": "../outside.jpg"},
            {"old_sidecar": self.source}, {"sha256": "0" * 64},
        ):
            with self.subTest(patch=patch_fields):
                self.fs.put(journal, encoded({**intent, **patch_fields}))
                before = dict(self.fs.data)
                with self.assertRaises(ValueError):
                    self.journal.recover()
                self.assertEqual(self.fs.data, before)

    # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
    def test_journal_name_collision_leaves_existing_intent_unmodified(self):
        pending = PENDING + "/00000000-0000-0000-0000-000000000001.json"
        self.fs.put(pending, b"existing intent")
        before = dict(self.fs.data)
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertEqual(self.fs.data, before)

    # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
    def test_same_path_relink_checks_existing_sidecar_and_keeps_media(self):
        self.before.file["sha256"] = self.record.sha
        self.fs.put(self.old, encoded({"record_id": self.ident}))
        before = dict(self.fs.data)
        with self.assertRaises(ValueError):
            self.journal.prepare(self.before, self.source, self.source, self.old)
        self.assertEqual(self.fs.data, before)
        self.fs.put(self.old, self.before.to_bytes())
        result = self.journal.prepare(self.before, self.source, self.source, self.old)
        self.assertEqual(self.fs.data[self.source], b"photo")
        self.assertEqual(self.fs.data[self.old], result.to_bytes())
        self.assertEqual(self.journal.recover(), 0)

    # @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
    def test_foreign_sidecar_or_changed_bytes_stop_first_intent(self):
        journal = self.interrupt()
        intent = self.fs.data[journal]
        other_source = "inbox/b.jpg"
        other_target = "undated/b.jpg"
        other_record = Record.create(self.foreign_id, self.library, other_target)
        other_record.file["sha256"] = self.record.sha
        other_journal = PENDING + "/f-later.json"
        self.fs.put(other_source, b"photo")
        self.fs.put(other_journal, encoded({
            **json.loads(intent), "source": other_source, "target": other_target,
            "old_sidecar": other_source + SIDECAR, "record": other_record.data,
        }))
        for path, data in (
            (self.new, Record.create(self.foreign_id, self.library, self.target).to_bytes()),
            (self.old, Record.create(self.foreign_id, self.library, self.source).to_bytes()),
            (self.source, b"wrong source"),
            (self.target, b"wrong target"),
        ):
            with self.subTest(path=path):
                prior = self.fs.data.get(path)
                self.fs.put(path, data)
                before = dict(self.fs.data)
                with self.assertRaises(ValueError):
                    self.journal.recover()
                self.assertEqual(self.fs.data, before)
                self.assertIn(other_journal, self.fs.data)
                self.assertFalse(self.fs.exists(other_target))
                if prior is None:
                    self.fs.remove(path)
                else:
                    self.fs.put(path, prior)

    # @spec SPEC-006#REQ-003 @adr ADR-006#DEC-003
    def test_publish_and_cleanup_can_each_be_replayed(self):
        for action, path in (("write", self.new), ("remove", self.old), ("remove", PENDING)):
            with self.subTest(action=action, path=path):
                self.setUp()

                def interrupt(operation, target):
                    if operation == action and (target == path or target.startswith(path + "/")):
                        raise OSError("interrupted publication")

                self.fs.fail_on = interrupt
                with self.assertRaisesRegex(OSError, "interrupted publication"):
                    self.prepare()
                self.assertEqual(len(self.fs.list_files(PENDING)), 1)
                self.fs.fail_on = None
                self.assertEqual(self.journal.recover(), 1)
                result = Record.parse(self.fs.data[self.new], self.library)
                self.assertEqual(result.data["history"], self.record.data["history"])
                self.assertEqual(self.fs.data[self.target], b"photo")
                self.assertFalse(self.fs.exists(self.old))
                self.assertEqual(self.journal.recover(), 0)
