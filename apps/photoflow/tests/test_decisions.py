"""Check the portable decision and Trash format on memory storage."""

from hashlib import sha256
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from photoflow.decisions import (
    DECISIONS, decision_path, is_new_occurrence, library_decisions, read_decisions,
    trash_manifest,
)
from photoflow.model import Record, encoded
from tests.fakes import MemoryFS


class LocalDecisionTests(unittest.TestCase):
    # @spec SPEC-007#REQ-001 @spec SPEC-007#REQ-002 @spec SPEC-007#REQ-003 @adr ADR-007#DEC-001 @adr ADR-007#DEC-002 @adr ADR-007#DEC-003
    def setUp(self):
        self.fs = MemoryFS()
        self.digest = sha256(b"photo").hexdigest()
        self.library = "test-library"
        self.path = "inbox/a.jpg"

    # @spec SPEC-007#REQ-002 @spec SPEC-007#REQ-003 @adr ADR-007#DEC-002 @adr ADR-007#DEC-003
    def record(self, number, history=()):
        identifier = f"00000000-0000-0000-0000-{number:012d}"
        record = Record.create(identifier, self.library, self.path)
        record.file["sha256"] = self.digest
        record.data["history"] = [
            {"seq": i, "event_id": f"event-{i}", "run_id": "test-run",
             "at": at, "type": kind, "data": data}
            for i, (kind, at, data) in enumerate(history, 1)
        ]
        return record

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-003
    @staticmethod
    def item(record, blocked=False):
        return SimpleNamespace(record=record, blocked=blocked)

    # @spec SPEC-007#REQ-001 @adr ADR-007#DEC-001
    def test_decision_path_and_valid_optional_fields(self):
        path = f".photoflow/photo-decisions/{self.digest}.json"
        self.assertEqual(decision_path(self.digest), path)
        self.assertEqual(read_decisions(self.fs, self.digest), {})
        for invalid in (None, "ABC" * 21, "0" * 63, "/" + "a" * 63, "g" * 64):
            with self.subTest(digest=invalid):
                with self.assertRaises(ValueError):
                    decision_path(invalid)
        data = {
            "favorite": {"value": None, "at": "2025-01-03T00:00:00+00:00",
                         "record_id": "previous-occurrence"},
            "trashed": {"value": False, "at": "2025-01-03T00:00:00Z"},
        }
        self.fs.put(path, encoded(data))
        self.assertEqual(read_decisions(self.fs, self.digest), data)

    # @spec SPEC-007#REQ-001 @adr ADR-007#DEC-001
    def test_invalid_decision_file_shape_value_and_time_are_rejected(self):
        at = "2025-01-03T00:00:00+00:00"
        for value in (
            [], {"unknown": {}}, {"favorite": 1}, {"favorite": {"at": at}},
            {"favorite": {"value": 1, "at": at}},
            {"trashed": {"value": None, "at": at}},
            {"trashed": {"value": True, "at": "2025-01-03T00:00:00"}},
            {"trashed": {"value": True, "at": 3}},
            {"trashed": {"value": True, "at": "invalid"}},
        ):
            with self.subTest(value=value):
                self.fs.put(decision_path(self.digest), encoded(value))
                with self.assertRaises(ValueError):
                    read_decisions(self.fs, self.digest)

    # @spec SPEC-007#REQ-002 @adr ADR-007#DEC-002
    def test_trash_manifest_preserves_path_and_suffix(self):
        record = self.record(1)
        record.path = "inbox/archive.a.JPG"
        base = f".photoflow/trash/{record.id}"
        self.assertEqual(trash_manifest(record), {
            "original_path": "inbox/archive.a.JPG",
            "media": f"{base}/original.JPG",
            "sidecar": f"{base}/record.json",
        })
        self.assertTrue(is_new_occurrence(record))
        record.data["lifecycle"] = "active"
        self.assertFalse(is_new_occurrence(record))
        record.data.pop("lifecycle")
        record.data["last_processed_at"] = "2025-01-03T00:00:00Z"
        self.assertFalse(is_new_occurrence(record))

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-001 @adr ADR-007#DEC-002 @adr ADR-007#DEC-003
    def test_primary_field_wins_and_newest_missing_field_migrates(self):
        at = "2025-01-01T00:00:00Z"
        primary = {"favorite": {"value": False, "at": at}}
        path = decision_path(self.digest)
        self.fs.put(path, encoded(primary))
        self.fs.put(DECISIONS + "/bad-name.json", b"unrelated")
        older = self.record(1, [
            ("trashed", "2025-01-02T00:00:00Z", {}),
            ("metadata_edited", "2025-01-06T00:00:00Z", {"set": {"favorite": True}}),
        ])
        newer = self.record(2, [
            ("trashed", "2025-01-02T12:00:00Z", {}),
            ("restored", "2025-01-03T01:00:00+01:00", {}),
            ("metadata_edited", "2025-01-05T00:00:00Z", {"set": {"favorite": True}}),
        ])
        blocked = self.record(3, [("trashed", "2025-01-07T00:00:00Z", {})])
        batch = [self.item(older), self.item(newer), self.item(blocked, True)]
        before = dict(self.fs.data)
        migrated = library_decisions(self.fs, self.library, batch, dry_run=True)
        self.assertEqual(self.fs.data, before)
        self.assertEqual(migrated[self.digest], {
            **primary,
            "trashed": {"value": False, "at": "2025-01-03T01:00:00+01:00",
                        "record_id": newer.id},
        })
        self.assertEqual(
            library_decisions(self.fs, self.library, batch, dry_run=False), migrated
        )
        self.assertEqual(read_decisions(self.fs, self.digest), migrated[self.digest])

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-002 @adr ADR-007#DEC-003
    def test_legacy_trash_digest_uses_stored_media(self):
        record = self.record(1, [
            ("metadata_edited", "2025-01-01T00:00:00Z", {"set": {"favorite": True}}),
            ("content_changed", "2025-01-02T00:00:00Z", {}),
            ("metadata_edited", "2025-01-03T00:00:00Z", {"reset": ["favorite"]}),
            ("metadata_edited", "2025-01-04T00:00:00Z", {"set": {"title": "Title"}}),
            ("trashed", "2025-01-05T00:00:00Z", {}),
        ])
        record.file.pop("sha256")
        record.data["lifecycle"] = "trashed"
        manifest = trash_manifest(record)
        self.fs.put(manifest["media"], b"photo")
        self.fs.put(manifest["sidecar"], record.to_bytes())
        decisions = library_decisions(self.fs, self.library, [], dry_run=True)
        self.assertEqual(set(decisions), {self.digest})
        self.assertTrue(decisions[self.digest]["trashed"]["value"])
        self.assertIsNone(decisions[self.digest]["favorite"]["value"])
        self.assertFalse(self.fs.exists(decision_path(self.digest)))

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-002 @adr ADR-007#DEC-003
    def test_recorded_trash_digest_is_used_without_reading_media_again(self):
        record = self.record(1, [("trashed", "2025-01-05T00:00:00Z", {})])
        record.data["lifecycle"] = "trashed"
        manifest = trash_manifest(record)
        self.fs.put(manifest["media"], b"different bytes")
        self.fs.put(manifest["sidecar"], record.to_bytes())
        with patch.object(self.fs, "open_binary", wraps=self.fs.open_binary) as opened:
            decisions = library_decisions(self.fs, self.library, [], dry_run=True)
        opened.assert_not_called()
        self.assertEqual(set(decisions), {self.digest})
        self.assertIs(decisions[self.digest]["trashed"]["value"], True)

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-003
    def test_latest_trash_decision_wins_within_one_occurrence(self):
        record = self.record(1, [
            ("trashed", "2025-01-01T00:00:00Z", {}),
            ("restored", "2025-01-02T00:00:00Z", {}),
        ])
        decisions = library_decisions(self.fs, self.library, [self.item(record)], dry_run=True)
        self.assertEqual(decisions, {self.digest: {
            "trashed": {"value": False, "at": "2025-01-02T00:00:00Z", "record_id": record.id},
        }})

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-003
    def test_exact_timestamp_tie_uses_first_occurrence_after_excluding_prior_era(self):
        at = "2025-01-02T00:00:00Z"
        trashed = self.record(1, [("trashed", at, {})])
        restored = self.record(2, [("restored", at, {})])
        older_era = self.record(3, [
            ("trashed", "2025-01-03T00:00:00Z", {}),
            ("content_changed", "2025-01-04T00:00:00Z", {}),
        ])
        for first, second, expected in ((trashed, restored, True), (restored, trashed, False)):
            with self.subTest(first=first.id):
                result = library_decisions(self.fs, self.library,
                                           [self.item(record) for record in (first, second, older_era)],
                                           dry_run=True)
                self.assertEqual(result[self.digest]["trashed"], {
                    "at": at, "value": expected, "record_id": first.id,
                })

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-003
    def test_selected_historical_timestamp_requires_an_offset_before_migration(self):
        valid = self.record(1, [("restored", "2025-01-03T00:00:00Z", {})])
        for at in ("invalid", "2025-01-04T00:00:00"):
            with self.subTest(at=at):
                invalid = self.record(2, [("metadata_edited", at, {"set": {"favorite": True}})])
                with patch.object(self.fs, "atomic_write", wraps=self.fs.atomic_write) as write:
                    with self.assertRaises(ValueError):
                        library_decisions(self.fs, self.library,
                                          [self.item(valid), self.item(invalid)], dry_run=False)
                    write.assert_not_called()

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-003
    def test_historical_event_before_content_change_does_not_apply(self):
        record = self.record(1, [
            ("trashed", "2025-01-01T00:00:00Z", {}),
            ("content_changed", "2025-01-02T00:00:00Z", {}),
        ])
        self.assertEqual(
            library_decisions(self.fs, self.library, [self.item(record)], dry_run=False),
            {},
        )
        self.assertFalse(self.fs.exists(decision_path(self.digest)))

    # @spec SPEC-007#REQ-001 @adr ADR-007#DEC-001
    def test_otherwise_valid_decision_rejects_an_offset_free_timestamp(self):
        path = decision_path(self.digest)
        self.fs.put(path, encoded({"trashed": {"at": "2025-01-03T00:00:00Z", "value": True}}))
        self.assertIs(read_decisions(self.fs, self.digest)["trashed"]["value"], True)
        self.fs.put(path, encoded({"trashed": {"at": "2025-01-03T00:00:00", "value": True}}))
        with self.assertRaisesRegex(ValueError, "invalid photo decision"):
            read_decisions(self.fs, self.digest)

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-002 @adr ADR-007#DEC-003
    def test_legacy_trash_without_digest_or_media_cannot_create_a_decision(self):
        record = self.record(1, [("trashed", "2025-01-05T00:00:00Z", {})])
        record.file.pop("sha256")
        record.data["lifecycle"] = "trashed"
        manifest = trash_manifest(record)
        self.fs.put(manifest["sidecar"], record.to_bytes())
        before = dict(self.fs.data)

        def missing_stat(_):
            raise FileNotFoundError(manifest["media"])

        self.fs.stat = missing_stat
        with self.assertRaises(FileNotFoundError):
            library_decisions(self.fs, self.library, [], dry_run=False)
        self.assertEqual(self.fs.data, before)

    # @spec SPEC-007#REQ-003 @adr ADR-007#DEC-002 @adr ADR-007#DEC-003
    def test_decisions_from_active_and_trashed_occurrences_are_combined(self):
        active = self.record(1, [
            ("metadata_edited", "2025-01-03T00:00:00Z", {"set": {"favorite": True}}),
        ])
        trashed = self.record(2, [("trashed", "2025-01-05T00:00:00Z", {})])
        trashed.data["lifecycle"] = "trashed"
        self.fs.put(trash_manifest(trashed)["sidecar"], trashed.to_bytes())

        decisions = library_decisions(
            self.fs, self.library, [self.item(active)], dry_run=False
        )
        self.assertEqual(decisions[self.digest], {
            "favorite": {"value": True, "at": "2025-01-03T00:00:00Z", "record_id": active.id},
            "trashed": {"value": True, "at": "2025-01-05T00:00:00Z", "record_id": trashed.id},
        })
        self.assertEqual(read_decisions(self.fs, self.digest), decisions[self.digest])
