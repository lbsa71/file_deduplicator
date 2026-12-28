"""Exercise meters against the filesystem port without a mounted library."""

from contextlib import contextmanager
from io import BytesIO
import unittest
from unittest.mock import patch

from photoflow.metrics import MeteredFileSystem
from tests.fakes import MemoryFS


class FilesystemMetricsTests(unittest.TestCase):
    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def setUp(self):
        self.fs = MemoryFS()
        self.meter = MeteredFileSystem(self.fs)
        self.assertEqual(self.meter.stats()["operations"], {})
        self.assertEqual(self.meter.stats()["files"], {})

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def test_inventory_lists_paths_once_and_operations_preserve_results(self):
        self.fs.put("inbox/a.jpg", b"photo")
        self.fs.mkdir("empty")
        expected_inventory = self.fs.inventory("inbox")
        self.assertEqual(self.meter.inventory("inbox"), expected_inventory)
        self.assertEqual(self.meter.list_files("inbox"), ("inbox/a.jpg",))
        self.assertEqual(self.meter.list_directories(), self.fs.list_directories())
        self.assertEqual(self.meter.stat("inbox/a.jpg"), self.fs.stat("inbox/a.jpg"))
        self.assertFalse(self.meter.exists("missing"))
        self.assertFalse(self.meter.remove_empty_directory("inbox"))
        self.assertTrue(self.meter.remove_empty_directory("empty"))
        with self.meter.lock():
            self.assertTrue(self.fs.busy)
        self.assertFalse(self.fs.busy)
        self.assertIsNone(self.meter.move_no_replace("inbox/a.jpg", "inbox/b.jpg"))
        self.assertTrue(self.fs.exists("inbox/b.jpg"))
        self.assertIsNone(self.meter.remove("inbox/b.jpg"))
        self.assertFalse(self.fs.exists("inbox/b.jpg"))
        self.assertEqual(self.meter.stats()["operations"], {
            "inventory": 1, "enumerated_files": len(expected_inventory.files),
            "enumerated_directories": len(expected_inventory.directories),
            "list_files": 1, "list_directories": 1, "stat": 1, "exists": 1,
            "remove_empty_directory": 2, "directories_removed": 1,
            "lock": 1, "move_no_replace": 1, "remove": 1,
        })

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def test_unknown_attribute_exposes_the_underlying_value(self):
        self.fs.extra = object()
        self.assertIs(self.meter.extra, self.fs.extra)
        self.assertEqual(self.meter.stats()["operations"], {})

    # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def test_wrapped_stream_counts_successful_reads_and_delegates_other_attributes(self):
        self.fs.put("a.jpg", b"abcdef")
        @contextmanager
        def open_stream(filename):
            self.assertEqual(filename, "a.jpg")
            with BytesIO(self.fs.data[filename]) as data:
                yield data

        with patch.object(self.fs, "open_binary", open_stream):
            with self.meter.open_binary("a.jpg") as stream:
                self.assertEqual(stream.tell(), 0)
                self.assertEqual(stream.read(2), b"ab")
                buffer = bytearray(3)
                self.assertEqual(stream.readinto(buffer), 3)
                self.assertEqual(buffer, b"cde")
                self.assertEqual(stream.read(), b"f")
                self.assertEqual(stream.readinto(buffer), 0)
                self.assertEqual(stream.read(), b"")
        self.assertTrue(stream.closed)
        self.assertEqual(self.meter.stats()["files"]["media"], {
            "read_opens": 1, "read_calls": 5, "read_bytes": 6,
        })

    # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def test_roles_and_payload_counts_use_the_filesystem_port(self):
        for path, role in (
            (".photoflow/state.photo.json", "state"),
            ("photo.jpg.photo.json", "sidecar"),
            ("photo.jpg.json", "source_json"),
            ("photo.jpg", "media"),
        ):
            with self.subTest(role=role):
                self.meter.atomic_write(path, b"sample", replace=False)
                self.assertEqual(self.meter.read_bytes(path), b"sample")
                self.assertTrue(self.meter.exists(path))
                self.assertEqual(self.meter.stat(path).size, 6)
                # The state example also matches both filename suffixes.
                self.assertEqual(self.meter.stats()["files"][role], {
                    "atomic_writes": 1, "written_bytes": 6, "read_opens": 1,
                    "read_calls": 1, "read_bytes": 6, "exists_calls": 1,
                    "stat_calls": 1,
                })
        self.assertEqual(set(self.meter.stats()["files"]), {
            "state", "sidecar", "source_json", "media",
        })

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def test_successful_write_forwards_replace_and_delegate_result(self):
        result = object()
        with patch.object(self.fs, "atomic_write", return_value=result) as write:
            self.assertIs(self.meter.atomic_write("a.jpg", b"media", replace=False), result)
            write.assert_called_once_with("a.jpg", b"media", replace=False)
        self.assertEqual(self.meter.stats()["files"]["media"], {"atomic_writes": 1, "written_bytes": 5})

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def test_failed_calls_propagate_and_do_not_create_completed_payload_counts(self):
        failure = OSError("failure")
        for method, args, kwargs in (
            ("atomic_write", ("photo.jpg", b"sample"), {"replace": False}),
            ("read_bytes", ("photo.jpg",), {}),
            ("open_binary", ("photo.jpg",), {}),
        ):
            with self.subTest(operation=method):
                with patch.object(self.fs, method, side_effect=failure) as call:
                    with self.assertRaises(OSError) as caught:
                        result = getattr(self.meter, method)(*args, **kwargs)
                        if method == "open_binary":
                            with result:
                                self.fail("Failed stream yielded data")
                call.assert_called_once_with(*args, **kwargs)
                self.assertIs(caught.exception, failure)
        self.assertEqual(self.meter.stats()["files"], {})
        self.assertEqual(self.meter.stats()["operations"], {
            "atomic_write": 1, "read_bytes": 1, "open_binary": 1,
        })

    # @spec SPEC-008#REQ-003 @adr ADR-008#DEC-003
    def test_stats_copies_counters_and_states_the_measurement_scope(self):
        self.fs.put("photo.jpg", b"image")
        self.meter.read_bytes("photo.jpg")
        first = self.meter.stats()
        self.meter.read_bytes("photo.jpg")
        current = self.meter.stats()
        for value in (current, current["operations"], current["files"], current["files"]["media"]):
            self.assertIs(type(value), dict)
        self.assertEqual(first["operations"]["read_bytes"], 1)
        self.assertEqual(first["files"]["media"]["read_bytes"], 5)
        self.assertEqual(current["operations"]["read_bytes"], 2)
        self.assertEqual(current["files"]["media"]["read_bytes"], 10)
        for phrase in ("filesystem port calls", "payload bytes", "internal path checks",
                       "ExifTool reads", "kernel syscalls", "physical device I/O"):
            self.assertIn(phrase, current["scope"])
        current["files"]["media"]["read_bytes"] = -1
        current["files"].clear()
        current["operations"]["read_bytes"] = -1
        current.clear()
        self.assertEqual(self.meter.stats()["files"]["media"]["read_bytes"], 10)
        self.assertEqual(self.meter.stats()["operations"]["read_bytes"], 2)

    # @spec SPEC-008#REQ-001 @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def test_failed_non_payload_operations_keep_their_arguments_and_error(self):
        failure = OSError("port failure")
        for method, args in (
            ("inventory", ("folder",)), ("list_files", ("folder",)),
            ("list_directories", ()), ("stat", ("file.jpg",)),
            ("exists", ("file.jpg",)), ("move_no_replace", ("a.jpg", "b.jpg")),
            ("remove", ("file.jpg",)), ("remove_empty_directory", ("folder",)),
            ("lock", ()),
        ):
            with self.subTest(operation=method):
                with patch.object(self.fs, method, side_effect=failure) as call:
                    with self.assertRaises(OSError) as caught:
                        result = getattr(self.meter, method)(*args)
                        if method == "lock":
                            with result:
                                self.fail("Failed lock yielded access")
                    call.assert_called_once_with(*args)
                    self.assertIs(caught.exception, failure)
                self.assertEqual(self.meter.stats()["operations"][method], 1)
        # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-002
        self.assertEqual(self.meter.stats()["files"]["media"], {
            "stat_calls": 1,
            "exists_calls": 1,
        })

    # @spec SPEC-008#REQ-001 @adr ADR-008#DEC-001
    def test_inventory_uses_only_one_underlying_inventory_call(self):
        from photoflow.model import Inventory

        listing = Inventory(("folder/a.jpg",), ("folder",), {})
        with patch.object(self.fs, "inventory", return_value=listing) as inventory, patch.object(
            self.fs, "list_files"
        ) as files, patch.object(self.fs, "list_directories") as dirs, patch.object(
            self.fs, "stat"
        ) as stat:
            self.assertIs(self.meter.inventory("folder"), listing)
        inventory.assert_called_once_with("folder")
        files.assert_not_called()
        dirs.assert_not_called()
        stat.assert_not_called()
        self.assertEqual(self.meter.stats()["operations"], {
            "inventory": 1, "enumerated_files": 1, "enumerated_directories": 1,
        })

    # @spec SPEC-008#REQ-002 @adr ADR-008#DEC-001 @adr ADR-008#DEC-002
    def test_read_and_readinto_failure_contribute_no_completed_transfer(self):
        failure = OSError("stream failure")

        class BrokenStream:
            def read(self, size):
                raise failure

            def readinto(self, buffer):
                raise failure

        @contextmanager
        def open_stream(filename):
            yield BrokenStream()

        with patch.object(self.fs, "open_binary", open_stream):
            with self.meter.open_binary("a.jpg") as stream:
                for method, argument in (("read", 1), ("readinto", bytearray(1))):
                    with self.subTest(method=method):
                        with self.assertRaises(OSError) as caught:
                            getattr(stream, method)(argument)
                        self.assertIs(caught.exception, failure)
        self.assertEqual(self.meter.stats()["files"]["media"], {"read_opens": 1})
