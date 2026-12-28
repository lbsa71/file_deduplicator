"""Exercise cache persistence and rejection with an in-memory filesystem."""

from dataclasses import replace
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from photoflow.model import Summary, encoded, input_key
from photoflow.source_cache import SourceCache
from tests.fakes import MemoryFS


class SourceCacheTests(unittest.TestCase):
    # @spec SPEC-005#REQ-001 @spec SPEC-005#REQ-002 @adr ADR-005#DEC-001 @adr ADR-005#DEC-002
    def setUp(self):
        self.fs = MemoryFS()
        self.source = "inbox/a.jpg.json"
        self.original = b'{"unknown":[1,2]}'
        self.fs.put(self.source, self.original)
        self.signature = self.fs.stat(self.source)
        self.value = {"sha256": sha256(self.original).hexdigest(),
                      "document": {"unknown": [1, 2]}}
        self.summary = Summary("test-run")
        self.cache = SourceCache(self.fs, "test-library", self.summary)

    # @spec SPEC-005#REQ-001 @adr ADR-005#DEC-001
    def shard(self, name):
        return f".photoflow/source-cache/{sha256(name.encode()).hexdigest()[:2]}.json"

    # @spec SPEC-005#REQ-001 @spec SPEC-005#REQ-002 @adr ADR-005#DEC-001 @adr ADR-005#DEC-002
    def payload(self, changes=None):
        entry = {
            "signature": self.signature.to_dict(), **self.value,
            "key": input_key([self.value["sha256"], self.value["document"]]),
        }
        entry.update(changes or {})
        return {"schema_version": 1, "library_id": "test-library",
                "entries": {self.source: entry}}

    # @spec SPEC-005#REQ-001 @spec SPEC-005#REQ-002 @adr ADR-005#DEC-001 @adr ADR-005#DEC-002
    def test_reads_shard_once_and_requires_whole_signature(self):
        shard = self.shard(self.source)
        self.fs.put(shard, encoded(self.payload()))
        with patch.object(self.fs, "read_bytes", wraps=self.fs.read_bytes) as read:
            self.assertEqual(self.cache.get(self.source, self.signature), self.value)
            self.assertEqual(self.cache.get(self.source, self.signature), self.value)
            read.assert_called_once_with(shard)
        for field in ("size", "mtime_ns", "ctime_ns", "device", "inode"):
            with self.subTest(field=field):
                changed = replace(self.signature, **{field: getattr(self.signature, field) + 1})
                self.assertIsNone(self.cache.get(self.source, changed))
                self.assertEqual(self.summary.warnings, [])

    # @spec SPEC-005#REQ-001 @adr ADR-005#DEC-001
    def test_missing_is_empty_and_invalid_shard_warns_once(self):
        self.assertIsNone(self.cache.get(self.source, self.signature))
        self.assertEqual(self.summary.warnings, [])
        shard = self.shard(self.source)
        payload = self.payload()
        for invalid in (
            b'{broken', b'[]', encoded({**payload, "schema_version": 2}),
            encoded({**payload, "library_id": "foreign"}),
            encoded({**payload, "entries": []}),
        ):
            with self.subTest(data=invalid):
                self.fs.put(shard, invalid)
                self.summary.warnings.clear()
                cache = SourceCache(self.fs, "test-library", self.summary)
                self.assertIsNone(cache.get(self.source, self.signature))
                self.assertIsNone(cache.get(self.source, self.signature))
                self.assertEqual(len(self.summary.warnings), 1)
                self.assertIn(shard, self.summary.warnings[0])

    # @spec SPEC-005#REQ-002 @adr ADR-005#DEC-002
    def test_matching_entry_misses_if_its_payload_cannot_be_verified(self):
        shard = self.shard(self.source)
        for changes in (
            {"sha256": "a" * 63}, {"sha256": "A" * 64}, {"sha256": None},
            {"document": []},
            {"document": {"unknown": float("nan")}}, {"key": "wrong"},
        ):
            with self.subTest(changes=changes):
                self.fs.put(shard, json.dumps(self.payload(changes)).encode())
                self.summary.warnings.clear()
                cache = SourceCache(self.fs, "test-library", self.summary)
                self.assertIsNone(cache.get(self.source, self.signature))
                self.assertEqual(len(self.summary.warnings), 1)
                self.assertIn(self.source, self.summary.warnings[0])

    # @spec SPEC-005#REQ-002 @adr ADR-005#DEC-002
    def test_document_edit_requires_recomputing_checksum(self):
        shard = self.shard(self.source)
        payload = self.payload()
        entry = payload["entries"][self.source]
        original_checksum = entry["key"]
        entry["document"] = {"unknown": 42}
        updated_checksum = input_key([entry["sha256"], entry["document"]])
        self.assertNotEqual(original_checksum, updated_checksum)
        self.fs.put(shard, encoded(payload))
        self.assertIsNone(self.cache.get(self.source, self.signature))
        self.assertEqual(len(self.summary.warnings), 1)

        entry["key"] = updated_checksum
        self.fs.put(shard, encoded(payload))
        fresh = SourceCache(self.fs, "test-library", self.summary)
        self.assertEqual(fresh.get(self.source, self.signature), {
            "sha256": self.value["sha256"], "document": {"unknown": 42},
        })
        self.assertEqual(len(self.summary.warnings), 1)

    # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-001 @adr ADR-005#DEC-003
    def test_unchanged_shard_is_untouched_and_later_write_continues_after_failure(self):
        original_shard = self.shard(self.source)
        original_payload = encoded(self.payload())
        self.fs.put(original_shard, original_payload)
        self.cache.put(self.source, self.signature, self.value)
        with patch.object(self.fs, "atomic_write", wraps=self.fs.atomic_write) as write:
            self.cache.save()
        write.assert_not_called()
        self.assertEqual(self.summary.source_cache_writes, 0)
        names = ["inbox/b.jpg.json", "inbox/c.jpg.json"]
        paths = sorted(self.shard(name) for name in names)
        self.assertEqual(len(set(paths + [original_shard])), 3)
        for name in reversed(names):
            self.cache.put(name, self.signature, self.value)
        writes = []

        def observe_write(operation, destination):
            writes.append((operation, destination))
            if destination == paths[0]:
                raise OSError("no space")

        self.fs.fail_on = observe_write
        self.cache.save()
        self.assertEqual(writes, [("write", path) for path in paths])
        self.assertFalse(self.fs.exists(paths[0]))
        self.assertEqual(self.summary.source_cache_writes, 1)
        self.assertIn("source_cache_write_failed", self.summary.warnings[0])
        saved = json.loads(self.fs.data[paths[1]])
        self.assertEqual(saved["library_id"], "test-library")
        self.assertEqual(saved["schema_version"], 1)
        saved_name = next(name for name in names if self.shard(name) == paths[1])
        # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-003
        persisted_checksum = saved["entries"][saved_name]["key"]
        self.assertEqual(persisted_checksum, input_key([self.value["sha256"], self.value["document"]]))
        self.assertEqual(saved["entries"], {
            saved_name: {
                "signature": self.signature.to_dict(), **self.value,
                "key": input_key([self.value["sha256"], self.value["document"]]),
            },
        })
        self.assertEqual(self.fs.data[original_shard], original_payload)
        self.assertEqual(self.fs.data[self.source], self.original)
        self.fs.fail_on = None
        self.cache.save()
        self.assertTrue(self.fs.exists(paths[0]))
        self.assertEqual(self.summary.source_cache_writes, 2)

    # @spec SPEC-005#REQ-001 @spec SPEC-005#REQ-003 @adr ADR-005#DEC-001 @adr ADR-005#DEC-003
    def test_routing_uses_two_lowercase_hex_digits_across_utf8_paths(self):
        names = [f"inbox/étude/{i}.json" for i in range(1024)]
        expected = {}
        for name in names:
            expected.setdefault(self.shard(name), set()).add(name)
            self.cache.put(name, self.signature, self.value)

        self.cache.save()
        self.assertGreater(len(expected), 200)
        actual = set(self.fs.list_files(".photoflow/source-cache"))
        self.assertEqual(actual, set(expected))
        for filename, names_in_file in expected.items():
            body = json.loads(self.fs.data[filename])
            self.assertEqual(set(body["entries"]), names_in_file)
            self.assertEqual(body["schema_version"], 1)

    # @spec SPEC-005#REQ-001 @spec SPEC-005#REQ-002 @spec SPEC-005#REQ-003 @adr ADR-005#DEC-001 @adr ADR-005#DEC-002 @adr ADR-005#DEC-003
    def test_paths_with_same_shard_keep_independent_entries_and_lookups(self):
        shard = self.shard(self.source)
        collision = next(
            name for i in range(1024)
            if self.shard(name := f"inbox/other-{i}.json") == shard
        )
        other_value = {"sha256": "b" * 64, "document": {"other": True}}
        self.cache.put(self.source, self.signature, self.value)
        self.cache.put(collision, self.signature, other_value)
        self.cache.save()
        self.assertEqual(self.fs.list_files(".photoflow/source-cache"), (shard,))
        stored = json.loads(self.fs.data[shard])["entries"]
        self.assertEqual(set(stored), {self.source, collision})
        fresh = SourceCache(self.fs, "test-library", self.summary)
        self.assertEqual(fresh.get(self.source, self.signature), self.value)
        self.assertEqual(fresh.get(collision, self.signature), other_value)

    # @spec SPEC-005#REQ-001 @adr ADR-005#DEC-001
    def test_unreadable_shard_warns_once_and_is_not_tried_again(self):
        filename = self.shard(self.source)
        self.fs.put(filename, encoded(self.payload()))
        with patch.object(self.fs, "read_bytes", side_effect=OSError("cannot read")) as read:
            self.assertIsNone(self.cache.get(self.source, self.signature))
            self.assertIsNone(self.cache.get(self.source, self.signature))
        read.assert_called_once_with(filename)
        self.assertEqual(len(self.summary.warnings), 1)
        self.assertIn("cannot read", self.summary.warnings[0])

    # @spec SPEC-005#REQ-002 @adr ADR-005#DEC-002
    def test_matching_entry_with_wrong_checksum_is_a_warned_miss(self):
        filename = self.shard(self.source)
        stored_checksum = self.payload()["entries"][self.source]["key"]
        wrong_checksum = ("f" if stored_checksum[0] != "f" else "0") + stored_checksum[1:]
        self.fs.put(filename, encoded(self.payload({"key": wrong_checksum})))
        self.assertIsNone(self.cache.get(self.source, self.signature))
        self.assertEqual(len(self.summary.warnings), 1)
        self.assertIn(self.source, self.summary.warnings[0])

    # @spec SPEC-005#REQ-001 @adr ADR-005#DEC-001
    def test_boolean_or_over_nested_shard_is_ignored(self):
        path = self.shard(self.source)
        for malformed in (
            encoded({**self.payload(), "schema_version": True}),
            b"[" * 10_000,
        ):
            with self.subTest(prefix=malformed[:12]):
                self.fs.put(path, malformed)
                self.summary.warnings.clear()
                self.assertIsNone(SourceCache(self.fs, "test-library", self.summary)
                                  .get(self.source, self.signature))
                self.assertEqual(len(self.summary.warnings), 1)

    # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-001 @adr ADR-005#DEC-003
    def test_repeated_save_retries_only_the_failed_shard(self):
        names = [self.source, "inbox/a-different-source.json"]
        paths = sorted(self.shard(name) for name in names)
        self.assertNotEqual(*paths)
        for name in names:
            self.cache.put(name, self.signature, self.value)
        original = self.fs.atomic_write

        def fail_first(path, *args, **kwargs):
            if path == paths[0]:
                raise OSError("failed shard")
            return original(path, *args, **kwargs)

        with patch.object(self.fs, "atomic_write", side_effect=fail_first) as save:
            self.cache.save()
            self.assertEqual([call.args[0] for call in save.call_args_list], paths)
        self.assertEqual(self.summary.source_cache_writes, 1)
        with patch.object(self.fs, "atomic_write", wraps=original) as retry:
            self.cache.save()
            self.cache.save()
            self.assertEqual([call.args[0] for call in retry.call_args_list], paths[:1])
        self.assertEqual(self.summary.source_cache_writes, 2)

    # @spec SPEC-005#REQ-001 @spec SPEC-005#REQ-002 @adr ADR-005#DEC-001 @adr ADR-005#DEC-002
    def test_loads_each_accessed_shard_once_and_never_opens_unused_shards(self):
        names = [self.source, "inbox/a-different-source.json", "other/unused.json"]
        paths = [self.shard(name) for name in names]
        self.assertEqual(len(set(paths)), len(names))
        for name, path in zip(names, paths):
            payload = self.payload()
            payload["entries"][name] = payload["entries"].pop(self.source)
            self.fs.put(path, encoded(payload))
        with patch.object(self.fs, "read_bytes", wraps=self.fs.read_bytes) as read:
            fresh = SourceCache(self.fs, "test-library", self.summary)
            read.assert_not_called()
            for name in (names[1], names[0], names[1], names[0]):
                self.assertEqual(fresh.get(name, self.signature), self.value)
        self.assertEqual([call.args[0] for call in read.call_args_list], [paths[1], paths[0]])

    # @spec SPEC-005#REQ-002 @adr ADR-005#DEC-002
    def test_matching_checksum_does_not_make_an_invalid_payload_usable(self):
        for digest, document in (("A" * 64, {}), ("a" * 64, [])):
            with self.subTest(digest=digest, document=document):
                key = input_key([digest, document])
                payload = self.payload({"sha256": digest, "document": document, "key": key})
                self.fs.put(self.shard(self.source), encoded(payload))
                self.summary.warnings.clear()
                fresh = SourceCache(self.fs, "test-library", self.summary)
                self.assertIsNone(fresh.get(self.source, self.signature))
                self.assertEqual(len(self.summary.warnings), 1)

    # @spec SPEC-005#REQ-002 @adr ADR-005#DEC-002
    def test_changed_valid_digest_must_match_checksum(self):
        payload = self.payload()
        payload["entries"][self.source]["sha256"] = "b" * 64
        self.fs.put(self.shard(self.source), encoded(payload))
        self.assertIsNone(self.cache.get(self.source, self.signature))
        self.assertEqual(len(self.summary.warnings), 1)

    # @spec SPEC-005#REQ-001 @spec SPEC-005#REQ-002 @adr ADR-005#DEC-001 @adr ADR-005#DEC-002
    def test_missing_and_non_mapping_entries_do_not_discard_valid_sibling(self):
        matches = [
            name for i in range(1024)
            if self.shard(name := f"inbox/other-{i}.json") == self.shard(self.source)
        ]
        invalid, missing, *_ = matches
        payload = self.payload()
        payload["entries"][invalid] = 4
        self.fs.put(self.shard(self.source), encoded(payload))
        self.assertIsNone(self.cache.get(invalid, self.signature))
        self.assertIsNone(self.cache.get(missing, self.signature))
        self.assertEqual(self.cache.get(self.source, self.signature), self.value)

    # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-001 @adr ADR-005#DEC-003
    def test_overflow_saves_later_dirty_shards_and_retries_the_failed_shard(self):
        names = ["inbox/b.jpg.json", "inbox/c.jpg.json"]
        for name in names:
            self.cache.put(name, self.signature, self.value)
        first, second = sorted(self.shard(name) for name in names)
        original = self.fs.atomic_write

        def write(path, data):
            if path == first:
                raise OverflowError("file offset")
            return original(path, data)

        with patch.object(self.fs, "atomic_write", side_effect=write):
            self.cache.save()
        self.assertFalse(self.fs.exists(first))
        self.assertTrue(self.fs.exists(second))
        self.assertIn("source_cache_write_failed", self.summary.warnings[0])
        self.assertEqual(self.summary.source_cache_writes, 1)
        with patch.object(self.fs, "atomic_write", wraps=original) as retry:
            self.cache.save()
            self.assertEqual([item.args[0] for item in retry.call_args_list], [first])

    # @spec SPEC-005#REQ-003 @adr ADR-005#DEC-001 @adr ADR-005#DEC-003
    def test_replacing_entry_persists_complete_changed_signature_and_payload(self):
        shard = self.shard(self.source)
        self.fs.put(shard, encoded(self.payload()))
        new_signature = replace(self.signature, inode=self.signature.inode + 1)
        self.cache.put(self.source, new_signature, self.value)
        self.cache.save()
        self.assertEqual(self.summary.source_cache_writes, 1)
        self.assertEqual(json.loads(self.fs.data[shard]), {
            "schema_version": 1,
            "library_id": "test-library",
            "entries": {self.source: {
                "signature": new_signature.to_dict(), **self.value,
                "key": input_key([self.value["sha256"], self.value["document"]]),
            }},
        })
