"""Exercise journal order and conflict handling with in-memory storage."""

from dataclasses import replace
from hashlib import sha256
import json
import unittest
from unittest.mock import call, patch

from photoflow.model import PENDING, SIDECAR, Record, encoded
from photoflow.moves import MoveJournal
from tests.fakes import FakeIds, MemoryFS


class MoveJournalTests(unittest.TestCase):
    # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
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

    # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
    def prepare(self):
        return self.journal.prepare(self.record, self.source, self.target, self.old)

    # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001 @adr ADR-006#DEC-002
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
        self.assertEqual(published["file"]["relative_path"], self.target)
        self.assertEqual(published["file"]["fingerprint"], self.fs.stat(self.target).to_dict())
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
            {"schema_version": 2}, {"schema_version": True},
            {"schema_version": 1.0}, {"library_id": "foreign"},
            {"record": {**intent["record"], "library_id": "foreign"}},
            {"target": "undated/wrong.jpg"}, {"source": "../outside.jpg"},
            {"old_sidecar": self.source}, {"sha256": "0" * 64},
        ):
            with self.subTest(patch=patch_fields):
                self.fs.put(journal, encoded({**intent, **patch_fields}))
                before = dict(self.fs.data)
                with self.assertRaises(ValueError):
                    self.journal.recover()
                self.assertEqual(self.fs.read_bytes(journal), before[journal])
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
        def observe_relink(operation, destination):
            if operation == "write" and destination == self.old:
                intent, = self.fs.list_files(PENDING)
                payload = json.loads(self.fs.data[intent])
                self.assertEqual(payload["source"], self.source)
                self.assertEqual(payload["target"], self.source)

        self.fs.fail_on = observe_relink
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
        other_record = Record.create("00000000-0000-0000-0000-000000000003", self.library, other_target)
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
                with patch.object(self.fs, "read_bytes", wraps=self.fs.read_bytes) as reads:
                    with self.assertRaises(ValueError):
                        self.journal.recover()
                self.assertIn(call(journal), reads.call_args_list)
                self.assertNotIn(call(other_journal), reads.call_args_list)
                self.assertEqual(self.fs.read_bytes(journal), intent)
                self.assertEqual(self.fs.read_bytes(other_journal), before[other_journal])
                self.assertEqual(self.fs.data, before)
                self.assertFalse(self.fs.exists(other_target))
                if prior is None:
                    self.fs.remove(path)
                else:
                    self.fs.put(path, prior)
        self.assertEqual(self.journal.recover(), 2)
        self.assertEqual(self.fs.data[self.target], b"photo")
        self.assertEqual(self.fs.data[other_target], b"photo")
        self.assertEqual(self.fs.list_files(PENDING), ())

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

    # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
    def test_invalid_source_or_destination_path_prevents_any_write(self):
        for source, target in (
            ("../outside.jpg", self.target),
            (self.source, "../outside.jpg"),
        ):
            with self.subTest(source=source, target=target):
                with patch.object(self.fs, "atomic_write", wraps=self.fs.atomic_write) as write:
                    with self.assertRaises(ValueError):
                        self.journal.prepare(self.record, source, target, self.old)
                write.assert_not_called()
                self.assertEqual(self.fs.list_files(PENDING), ())

    # @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
    def test_source_only_replay_calls_no_replace_move_and_publishes_current_signature(self):
        journal = self.interrupt()
        self.assertTrue(self.fs.exists(self.source))
        self.assertFalse(self.fs.exists(self.target))
        with patch.object(self.fs, "move_no_replace", wraps=self.fs.move_no_replace) as move:
            self.assertEqual(self.journal.recover(), 1)
        move.assert_called_once_with(self.source, self.target)
        self.assertFalse(self.fs.exists(journal))
        published = Record.parse(self.fs.data[self.new], self.library)
        self.assertEqual(published.path, self.target)
        self.assertEqual(published.file["fingerprint"], self.fs.stat(self.target).to_dict())

    # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-002
    def test_destination_bytes_changed_by_adapter_are_detected_before_sidecar_write(self):
        journal = self.interrupt()
        old_sidecar = self.fs.data[self.old]
        move = self.fs.move_no_replace

        def changed_after_move(source, target):
            move(source, target)
            self.fs.put(target, b"wrong bytes")

        with patch.object(self.fs, "move_no_replace", side_effect=changed_after_move):
            with self.assertRaisesRegex(ValueError, "content conflict"):
                self.journal.recover()
        self.assertTrue(self.fs.exists(journal))
        self.assertFalse(self.fs.exists(self.new))
        self.assertEqual(self.fs.data[self.old], old_sidecar)

    # @spec SPEC-006#REQ-002 @adr ADR-006#DEC-002
    def test_equal_inode_and_bytes_on_distinct_devices_retain_both_paths(self):
        journal = self.interrupt()
        self.fs.put(self.target, b"photo")
        source_stat = self.fs.stat(self.source)
        self.fs.signatures[self.target] = replace(source_stat, device=source_stat.device + 1)
        before = dict(self.fs.data)
        with self.assertRaisesRegex(ValueError, "ambiguous destination"):
            self.journal.recover()
        self.assertEqual(self.fs.data, before)
        self.assertIn(journal, self.fs.data)

    # @spec SPEC-006#REQ-002 @spec SPEC-006#REQ-003 @adr ADR-006#DEC-002 @adr ADR-006#DEC-003
    def test_recovery_counts_two_intents_and_uses_atomic_sidecar_publication(self):
        first = self.interrupt()
        second_source, second_target = "inbox/b.jpg", "undated/b.jpg"
        second = Record.create(self.foreign_id, self.library, second_target)
        second.file["sha256"] = self.record.sha
        self.fs.put(second_source, b"photo")
        second_journal = PENDING + "/second.json"
        intent = {
            **json.loads(self.fs.data[first]),
            "source": second_source,
            "target": second_target,
            "old_sidecar": second_source + SIDECAR,
            "record": second.data,
        }
        self.fs.put(second_journal, encoded(intent))
        # A previous attempt already published the first sidecar.
        self.fs.put(self.new, self.record.to_bytes())

        with patch.object(self.fs, "atomic_write", wraps=self.fs.atomic_write) as write:
            self.assertEqual(self.journal.recover(), 2)
        publications = [(call.args[0], call.kwargs["replace"]) for call in write.call_args_list]
        self.assertEqual(publications, [(self.new, True), (second_target + SIDECAR, False)])
        for target in (self.target, second_target):
            with self.subTest(target=target):
                published = Record.parse(self.fs.data[target + SIDECAR], self.library)
                self.assertEqual(published.path, target)
                self.assertEqual(published.file["fingerprint"], self.fs.stat(target).to_dict())
        self.assertEqual(self.journal.recover(), 0)

    # @spec SPEC-006#REQ-001 @spec SPEC-006#REQ-002 @adr ADR-006#DEC-001
    def test_foreign_adjacent_source_sidecar_cannot_be_bypassed_by_old_sidecar_path(self):
        journal = self.interrupt()
        intent = json.loads(self.fs.data[journal])
        old_sidecar = "reconciled/record.jpg" + SIDECAR
        self.fs.put(old_sidecar, self.before.to_bytes())
        self.fs.put(self.old, Record.create(self.foreign_id, self.library, self.source).to_bytes())
        self.fs.put(journal, encoded({**intent, "old_sidecar": old_sidecar}))
        before = dict(self.fs.data)

        with self.assertRaisesRegex(ValueError, "sidecar collision"):
            self.journal.prepare(self.record, self.source, self.target, old_sidecar)
        self.assertEqual(self.fs.data, before)
        with self.assertRaisesRegex(ValueError, "sidecar collision"):
            self.journal.recover()
        self.assertEqual(self.fs.data, before)

    # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
    def test_prepare_leaves_no_intent_if_source_bytes_disagree(self):
        self.fs.put(self.source, b"other bytes")
        before = dict(self.fs.data)
        with self.assertRaisesRegex(ValueError, "content conflict"):
            self.prepare()
        self.assertEqual(self.fs.list_files(PENDING), ())
        self.assertEqual(self.fs.data, before)

    # @spec SPEC-006#REQ-001 @adr ADR-006#DEC-001
    def test_bad_record_or_sidecar_path_never_writes_a_pending_intent(self):
        for target, old_sidecar in (
            ("undated/different.jpg", self.old),
            (self.target, "inbox/a.jpg"),
            (self.target, "../outside.jpg.photo.json"),
        ):
            with self.subTest(target=target, old_sidecar=old_sidecar):
                baseline = dict(self.fs.data)
                with patch.object(self.fs, "atomic_write", wraps=self.fs.atomic_write) as write:
                    with self.assertRaises(ValueError):
                        self.journal.prepare(self.record, self.source, target, old_sidecar)
                write.assert_not_called()
                self.assertEqual(self.fs.data, baseline)
