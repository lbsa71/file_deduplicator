"""Characterize content checks without touching live storage."""

import hashlib
import io
from contextlib import contextmanager
import unittest
from unittest.mock import patch

from photoflow.content import fingerprint, same_bytes, stable
from photoflow.ports import ChangedError
from tests.fakes import MemoryFS


class ContentTests(unittest.TestCase):
    # @spec SPEC-002#REQ-001 @spec SPEC-002#REQ-002 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
    def setUp(self):
        self.fs = MemoryFS()

    # @spec SPEC-002#REQ-001 @adr ADR-002#DEC-001
    def test_equal_signature_passes_and_changed_signature_reports_path(self):
        self.fs.put("a.jpg", b"old")
        before = self.fs.stat("a.jpg")
        stable(self.fs, "a.jpg", before)

        self.fs.put("a.jpg", b"new")
        with self.assertRaisesRegex(ChangedError, "a[.]jpg"):
            stable(self.fs, "a.jpg", before)

    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
    def test_full_and_sample_hashes_cover_empty_short_and_multiblock_files(self):
        for data in (b"", b"small", b"a" * 1024 + b"b" * (2 * 1024**2) + b"end"):
            with self.subTest(size=len(data)):
                self.fs.put("a.jpg", data)
                self.assertEqual(
                    fingerprint(self.fs, "a.jpg", self.fs.stat("a.jpg")),
                    (hashlib.sha256(data).hexdigest(),
                     hashlib.sha256(data[:1024]).hexdigest()),
                )

    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001
    def test_stale_signature_fails_before_the_stream_opens(self):
        self.fs.put("a.jpg", b"old")
        before = self.fs.stat("a.jpg")
        self.fs.put("a.jpg", b"new")
        self.fs.on_read = lambda path: self.fail(f"Opened changed file {path}")

        with self.assertRaisesRegex(ChangedError, "a[.]jpg"):
            fingerprint(self.fs, "a.jpg", before)

    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001
    def test_initial_signature_mismatch_cannot_be_masked_by_another_stat(self):
        self.fs.put("a.jpg", b"expected")
        expected = self.fs.stat("a.jpg")
        self.fs.put("a.jpg", b"current!")
        current = self.fs.stat("a.jpg")
        signatures = iter((current, expected, current))
        self.fs.stat = lambda _: next(signatures)

        with self.assertRaisesRegex(ChangedError, "a[.]jpg"):
            fingerprint(self.fs, "a.jpg", expected)

    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001
    def test_fingerprint_rejects_a_change_after_opening(self):
        self.fs.put("a.jpg", b"old")
        before = self.fs.stat("a.jpg")
        opened = []

        def replace_file(path):
            opened.append(path)
            self.fs.put(path, b"new")

        self.fs.on_read = replace_file
        with self.assertRaisesRegex(ChangedError, "a[.]jpg"):
            fingerprint(self.fs, "a.jpg")
        self.assertEqual(opened, ["a.jpg"])
        self.assertNotEqual(before, self.fs.stat("a.jpg"))

    # @spec SPEC-002#REQ-003 @adr ADR-002#DEC-002
    def test_full_comparison_checks_content_and_unequal_lengths(self):
        prefix = b"a" * (1024**2)
        for left, right, equal in (
            (b"", b"", True),
            (prefix + b"b", prefix + b"b", True),
            (prefix + b"b", prefix + b"c", False),
            (prefix + prefix + b"b", prefix + prefix + b"c", False),
            (prefix, prefix + b"b", False),
            (prefix + b"b", prefix, False),
        ):
            with self.subTest(lengths=(len(left), len(right)), equal=equal):
                self.fs.put("left.jpg", left)
                self.fs.put("right.jpg", right)
                self.assertIs(same_bytes(self.fs, "left.jpg", "right.jpg"), equal)

    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
    def test_change_on_either_side_fails_even_on_a_difference(self):
        for stale in ("left.jpg", "right.jpg"):
            for right in (b"left", b"other"):
                with self.subTest(stale=stale, right=right):
                    self.fs.put("left.jpg", b"left")
                    self.fs.put("right.jpg", right)
                    before = self.fs.stat(stale)
                    opened = []

                    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
                    @contextmanager
                    def open_snapshot(path):
                        snapshot = self.fs.data[path]
                        with io.BytesIO(snapshot) as stream:
                            opened.append(path)
                            # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
                            if path == "right.jpg":
                                self.assertEqual(opened, ["left.jpg", "right.jpg"])
                                self.fs.put(stale, b"changed")
                            yield stream

                    self.fs.open_binary = open_snapshot
                    with self.assertRaisesRegex(ChangedError, stale):
                        same_bytes(self.fs, "left.jpg", "right.jpg")
                    self.assertEqual(opened, ["left.jpg", "right.jpg"])
                    self.assertNotEqual(before, self.fs.stat(stale))

    # @spec SPEC-002#REQ-002 @spec SPEC-002#REQ-003 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
    def test_read_error_propagates_and_closes_open_streams(self):
        calls = []
        failure = OSError("read failed")

        class BrokenStream:
            def read(self, size):
                calls.append(("read", size))
                # @spec SPEC-002#REQ-002 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
                raise failure

        @contextmanager
        def open_binary(path):
            calls.append(("open", path))
            try:
                yield BrokenStream()
            finally:
                calls.append(("close", path))

        for verify, expected in (
            (
                lambda: fingerprint(self.fs, "left.jpg"),
                [("open", "left.jpg"), ("read", 1024), ("close", "left.jpg")],
            ),
            (
                lambda: same_bytes(self.fs, "left.jpg", "right.jpg"),
                [
                    ("open", "left.jpg"), ("open", "right.jpg"),
                    ("read", 1024**2), ("close", "right.jpg"), ("close", "left.jpg"),
                ],
            ),
        ):
            with self.subTest(expected=expected):
                calls.clear()
                self.fs.put("left.jpg", b"left")
                self.fs.put("right.jpg", b"right")
                self.fs.open_binary = open_binary
                with self.assertRaises(OSError) as caught:
                    verify()
                # @spec SPEC-002#REQ-002 @spec SPEC-002#REQ-003 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
                self.assertIs(caught.exception, failure)
                self.assertEqual(calls, expected)

    # @spec SPEC-002#REQ-003 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
    def test_stream_exception_is_not_end_of_file(self):
        failure = StopIteration("stream read failed")
        closed = []
        for path in ("left.jpg", "right.jpg"):
            self.fs.put(path, b"")

        class FailedRead(io.BytesIO):
            def read(self, size):
                # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
                raise failure

        @contextmanager
        def open_stream(path):
            try:
                with (FailedRead() if path == "left.jpg" else io.BytesIO()) as stream:
                    yield stream
            finally:
                closed.append(path)

        with patch.object(self.fs, "open_binary", open_stream):
            with self.assertRaises(StopIteration) as caught:
                same_bytes(self.fs, "left.jpg", "right.jpg")
        self.assertIs(caught.exception, failure)
        self.assertEqual(closed, ["right.jpg", "left.jpg"])

    # @spec SPEC-002#REQ-003 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
    def test_comparison_stops_reading_at_first_mismatch_and_rechecks_both_paths(self):
        fs = self.fs
        reads = []
        checks = []

        def observe_stat(path):
            checks.append(path)
            return fs.signatures[path]

        class Stream(io.BytesIO):
            def __init__(self, path):
                super().__init__(fs.data[path])
                self.path = path

            def read(self, size):
                reads.append((self.path, size))
                return super().read(size)

        @contextmanager
        def open_stream(path):
            with Stream(path) as stream:
                yield stream

        block = 1024**2
        fs.stat = observe_stat
        fs.open_binary = open_stream
        for unequal_block in (0, 1):
            with self.subTest(unequal_block=unequal_block):
                reads.clear()
                checks.clear()
                fs.put("left.jpg", b"a" * (3 * block))
                position = unequal_block * block
                fs.put("right.jpg", b"a" * position + b"b" + b"a" * (3 * block - position - 1))
                # @spec SPEC-002#REQ-003 @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
                self.assertFalse(same_bytes(fs, "left.jpg", "right.jpg"))
                self.assertEqual(
                    reads, [("left.jpg", block), ("right.jpg", block)] * (unequal_block + 1)
                )
                self.assertEqual(checks, ["left.jpg", "right.jpg", "left.jpg", "right.jpg"])

    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
    def test_change_between_stream_opens_rejects_both_equal_and_unequal_matches(self):
        for stale in ("left.jpg", "right.jpg"):
            with self.subTest(stale=stale):
                self.fs.put("left.jpg", b"match")
                self.fs.put("right.jpg", b"match")
                observed = self.fs.stat(stale)
                opened = []
                checked = []
                original_stat = self.fs.stat

                def observe_stat(path):
                    checked.append(path)
                    return original_stat(path)

                @contextmanager
                def open_stream(path):
                    if path == "right.jpg":
                        self.assertEqual(opened, ["left.jpg", "replacement"])
                    with io.BytesIO(self.fs.data[path]) as stream:
                        opened.append(path)
                        if path == "left.jpg":
                            # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
                            self.fs.put(stale, b"other")
                            opened.append("replacement")
                        yield stream

                with patch.object(self.fs, "open_binary", open_stream), patch.object(
                    self.fs, "stat", observe_stat
                ):
                    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
                    with self.assertRaisesRegex(ChangedError, stale):
                        same_bytes(self.fs, "left.jpg", "right.jpg")
                self.assertEqual(opened, ["left.jpg", "replacement", "right.jpg"])
                expected_checks = ["left.jpg", "right.jpg", "left.jpg"]
                if stale == "right.jpg":
                    expected_checks.append("right.jpg")
                self.assertEqual(checked, expected_checks)
                self.assertNotEqual(self.fs.stat(stale), observed)

    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
    def test_unequal_open_streams_still_require_unchanged_signatures(self):
        for stale in ("left.jpg", "right.jpg"):
            with self.subTest(stale=stale):
                self.fs.put("left.jpg", b"left")
                self.fs.put("right.jpg", b"right")
                before = self.fs.stat(stale)
                opened = []

                @contextmanager
                def open_stream(path):
                    with io.BytesIO(self.fs.data[path]) as stream:
                        opened.append(path)
                        if path == "right.jpg":
                            # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
                            self.assertEqual(opened, ["left.jpg", "right.jpg"])
                            self.fs.put(stale, b"changed")
                        yield stream

                with patch.object(self.fs, "open_binary", open_stream):
                    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
                    with self.assertRaisesRegex(ChangedError, stale):
                        same_bytes(self.fs, "left.jpg", "right.jpg")
                self.assertNotEqual(self.fs.stat(stale), before)

    # @spec SPEC-002#REQ-001 @adr ADR-002#DEC-001
    def test_stability_compares_each_field_of_the_signature(self):
        from dataclasses import replace

        self.fs.put("a.jpg", b"photo")
        expected = self.fs.stat("a.jpg")
        for field in ("size", "mtime_ns", "ctime_ns", "device", "inode"):
            with self.subTest(field=field):
                self.fs.signatures["a.jpg"] = replace(
                    expected, **{field: getattr(expected, field) + 1}
                )
                with self.assertRaises(ChangedError):
                    stable(self.fs, "a.jpg", expected)

    # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001 @adr ADR-002#DEC-002
    def test_initially_matching_fingerprint_uses_bounded_reads_and_rechecks_after_close(self):
        data = b"x" * (1024 + 2 * 1024**2)
        self.fs.put("a.jpg", data)
        first = self.fs.stat("a.jpg")
        calls = []

        class Reader(io.BytesIO):
            def read(self, size):
                calls.append(size)
                return super().read(size)

        @contextmanager
        def changing_stream(path):
            with Reader(data) as stream:
                yield stream
            calls.append("closed")
            # @spec SPEC-002#REQ-002 @adr ADR-002#DEC-001
            self.fs.put(path, data)

        with patch.object(self.fs, "open_binary", changing_stream):
            with self.assertRaises(ChangedError):
                fingerprint(self.fs, "a.jpg", first)
        self.assertEqual(calls, [1024, 1024**2, 1024**2, 1024**2, "closed"])

    # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
    def test_right_open_error_closes_the_left_stream(self):
        failure = OSError("right open failed")
        calls = []
        self.fs.put("left.jpg", b"left")
        self.fs.put("right.jpg", b"right")

        @contextmanager
        def open_stream(path):
            calls.append(("open", path))
            if path == "right.jpg":
                # @spec SPEC-002#REQ-004 @adr ADR-002#DEC-001
                raise failure
            try:
                with io.BytesIO(self.fs.data[path]) as stream:
                    yield stream
            finally:
                calls.append(("close", path))

        with patch.object(self.fs, "open_binary", open_stream):
            with self.assertRaises(OSError) as caught:
                same_bytes(self.fs, "left.jpg", "right.jpg")
        self.assertIs(caught.exception, failure)
        self.assertEqual(calls, [
            ("open", "left.jpg"), ("open", "right.jpg"), ("close", "left.jpg"),
        ])
