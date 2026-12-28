"""Exercise the offline adapter without filesystem or process access."""

from hashlib import sha256
from pathlib import PurePosixPath
import subprocess
import unittest
from unittest.mock import patch

import photoflow.geocoder as geocoder


class OfflineGeocoderTests(unittest.TestCase):
    # @spec SPEC-009#REQ-001 @adr ADR-009#DEC-001
    def setUp(self):
        self.payloads = {"Geolocation.dat": b"data", "Geolocation.pm": b"module"}
        self.explicit_payloads = {"Geolocation.dat": b"local", "Geolocation.pm": b"adapter"}
        self.geocoder = geocoder
        self.exe = "/mock/bin/exiftool"
        self.dataset_reads = []

        class FakePath(PurePosixPath):
            def resolve(path):
                return path

            def exists(path):
                files = self.explicit_payloads if str(path.parent) == "/mock/geo" else self.payloads
                return path.name in files

            def read_bytes(path):
                self.dataset_reads.append(str(path))
                files = self.explicit_payloads if str(path.parent) == "/mock/geo" else self.payloads
                return files[path.name]

        self.enterContext(patch.object(geocoder, "Path", FakePath))
        self.search = self.enterContext(patch.object(geocoder.shutil, "which", return_value=self.exe))
        self.run_tool = self.enterContext(patch.object(geocoder.subprocess, "run"))

    # @spec SPEC-009#REQ-001 @adr ADR-009#DEC-001
    def test_provider_identity_depends_on_both_dataset_files(self):
        provider = self.geocoder.ExifToolGeocoder()
        self.search.assert_called_once_with("exiftool")
        self.assertEqual(provider.executable, self.exe)
        self.assertEqual(str(provider.database), "/mock/bin/lib/Image/ExifTool")
        prefix = "exiftool-offline-v1-max100km:"
        self.assertEqual(provider.version, prefix + sha256(b"datamodule").hexdigest())
        self.dataset_reads.clear()
        explicit = self.geocoder.ExifToolGeocoder(database="/mock/geo")
        self.assertEqual(explicit.version, prefix + sha256(b"localadapter").hexdigest())
        self.assertEqual(self.dataset_reads, ["/mock/geo/Geolocation.dat", "/mock/geo/Geolocation.pm"])
        for name in ("Geolocation.dat", "Geolocation.pm"):
            original = self.payloads[name]
            self.payloads[name] = b"replacement"
            self.assertNotEqual(self.geocoder.ExifToolGeocoder().version, provider.version)
            self.payloads[name] = original
        del self.explicit_payloads["Geolocation.pm"]
        self.search.return_value = None
        provider = self.geocoder.ExifToolGeocoder("explicit", "/mock/geo")
        self.assertEqual(provider.executable, "explicit")
        self.assertEqual(str(provider.database), "/mock/geo")
        self.assertEqual(provider.version, prefix + sha256(b"local").hexdigest())
        del self.explicit_payloads["Geolocation.dat"]
        with self.assertRaisesRegex(ValueError, "database missing"):
            self.geocoder.ExifToolGeocoder(database="/mock/geo")
        self.run_tool.assert_not_called()

    # @spec SPEC-009#REQ-002 @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
    def test_batch_has_one_coordinate_only_process_and_preserves_input_order(self):
        provider = self.geocoder.ExifToolGeocoder(database="/mock/geo")
        self.run_tool.return_value = subprocess.CompletedProcess([], 1, '''
          [{"GeolocationCity":"Stockholm","GeolocationSubregion":"Municipality",
            "GeolocationRegion":"County","GeolocationCountryCode":"SE",
            "GeolocationCountry":"Sweden","GeolocationDistance":2,"Ignored":1}]
          [{}]
        ''', "")
        result = provider.lookup_many([
            {"latitude": 59.3, "longitude": 18},
            {"latitude": -11, "longitude": -10.5},
        ])
        self.assertEqual(result, [{"city": "Stockholm", "subregion": "Municipality",
                                  "region": "County", "country_code": "SE",
                                  "country": "Sweden", "distance_km": 2}, {}])
        self.run_tool.assert_called_once_with(
            [self.exe, "-@", "-"],
            input=("-api\nGeoDir=/mock/geo\n-api\nGeolocMaxDist=100\n-api\n"
                   "geolocation=59.3,18\n-j\n-n\n-execute\n"
                   "-api\nGeoDir=/mock/geo\n-api\nGeolocMaxDist=100\n-api\n"
                   "geolocation=-11,-10.5\n-j\n-n\n-execute\n"),
            capture_output=True, text=True, timeout=120,
        )

    # @spec SPEC-009#REQ-002 @adr ADR-009#DEC-002
    def test_line_breaks_do_not_reach_the_process_argument_stream(self):
        for delimiter in ('\r', '\n'):
            for directory, latitude, longitude in (
                ("/mock/geo" + delimiter + "extra", 59.3, 18),
                ("/mock/geo", "59.3" + delimiter + "extra", 18),
                ("/mock/geo", 59.3, "18" + delimiter + "extra"),
            ):
                with self.subTest(directory=directory, latitude=latitude, longitude=longitude):
                    # @spec SPEC-009#REQ-002 @adr ADR-009#DEC-002
                    with self.assertRaises(ValueError) as error:
                        provider = self.geocoder.ExifToolGeocoder(database=directory)
                        provider.lookup_many([{"latitude": latitude, "longitude": longitude}])
                    self.assertIn("line break", str(error.exception))
                    self.run_tool.assert_not_called()

    # @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
    def test_batch_raises_after_first_valid_observation_if_later_output_is_missing_or_invalid(self):
        provider = self.geocoder.ExifToolGeocoder(database="/mock/geo")
        locations = [{"latitude": 59.3, "longitude": 18},
                     {"latitude": -11, "longitude": -10.5}]
        for later, error in (("", "result count"), (" [null]", "Unexpected geolocation output")):
            with self.subTest(later=later):
                stdout = '[{"GeolocationCity":"Stockholm"}]' + later
                self.run_tool.return_value = subprocess.CompletedProcess([], 0, stdout, "")
                with self.assertRaisesRegex(ValueError, error):
                    provider.lookup_many(locations)

    # @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
    def test_rejects_process_errors_and_incomplete_batches(self):
        provider = self.geocoder.ExifToolGeocoder(database="/mock/geo")
        locations = [{"latitude": 59.3, "longitude": 18}]
        failures = (
            (2, "[{}]", "Offline geolocation failed"),
            (0, "{", "Expecting"),
            (0, "{}", "Unexpected geolocation output"),
            (0, "[]", "Unexpected geolocation output"),
            (0, "[null]", "Unexpected geolocation output"),
            (0, "[42]", "Unexpected geolocation output"),
            (0, "[[\"GeolocationCity\"]]", "Unexpected geolocation output"),
            (0, "", "result count"),
            (1, "", "result count"),
            (0, "[{}] [{}]", "result count"),
        )
        for status, output, message in failures:
            with self.subTest(status=status, output=output):
                self.run_tool.return_value = subprocess.CompletedProcess([], status, output, "error")
                with self.assertRaisesRegex(ValueError, message):
                    provider.lookup_many(locations)
        for fault in (subprocess.TimeoutExpired([self.exe], 120),
                      subprocess.CalledProcessError(2, [self.exe])):
            self.run_tool.side_effect = fault
            with self.assertRaisesRegex(ValueError, "process failed") as caught:
                provider.lookup_many(locations)
            self.assertIs(caught.exception.__cause__, fault)
