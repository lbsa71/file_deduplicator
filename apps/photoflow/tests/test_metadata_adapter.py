import subprocess
import json
import unittest
from unittest.mock import patch

from photoflow.adapters import ExifToolReader


class FakePaths:
    def __init__(self):
        self.signatures = {}

    def native_path(self, path):
        return '/library/' + path

    def stat(self, path):
        return self.signatures.get(path, 'unchanged')


class ExifToolTests(unittest.TestCase):
    @patch('photoflow.adapters.subprocess.run')
    def test_prepared_batch_reuses_one_tool_process_for_multiple_reads(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, json.dumps([
                {'SourceFile': '/library/Alma/a.jpg', 'Unknown:Field': 1},
                {'SourceFile': '/library/Alma/b.jpg', 'Unknown:Field': 2}]))]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['Alma/a.jpg', 'Alma/b.jpg'])
        self.assertEqual(reader.read('Alma/a.jpg'), {'Unknown:Field': 1})
        self.assertEqual(reader.read('Alma/b.jpg'), {'Unknown:Field': 2})
        self.assertEqual(run.call_count, 2)
        self.assertIn('/library/Alma/a.jpg', run.call_args.kwargs['input'])

    @patch('photoflow.adapters.subprocess.run')
    def test_bad_file_in_batch_does_not_hide_good_file(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 1, json.dumps([
                {'SourceFile': '/library/good.jpg', 'Unknown:Field': 1},
                {'SourceFile': '/library/bad.jpg', 'ExifTool:Error': 'corrupt media'}]))]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['good.jpg', 'bad.jpg'])
        self.assertEqual(reader.read('good.jpg'), {'Unknown:Field': 1})
        with self.assertRaisesRegex(ValueError, 'corrupt media'):
            reader.read('bad.jpg')

    @patch('photoflow.adapters.subprocess.run')
    def test_changed_file_discards_prepared_metadata(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, '[{"SourceFile":"/library/a.jpg","Value":1}]'),
            subprocess.CompletedProcess([], 0, '[{"SourceFile":"/library/a.jpg","Value":2}]')]
        fs = FakePaths()
        reader = ExifToolReader(fs)
        reader.prepare(['a.jpg'])
        fs.signatures['a.jpg'] = 'changed'
        self.assertEqual(reader.read('a.jpg'), {'Value': 2})
        self.assertEqual(run.call_count, 3)

    @patch('photoflow.adapters.subprocess.run')
    def test_batch_failure_falls_back_to_individual_read(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.TimeoutExpired(['exiftool'], 60),
            subprocess.CompletedProcess([], 0, '[{"SourceFile":"/library/a.jpg","Value":1}]')]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['a.jpg'])
        self.assertEqual(reader.read('a.jpg'), {'Value': 1})

    @patch('photoflow.adapters.subprocess.run')
    def test_filename_newline_is_never_interpreted_as_batch_arguments(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, '[{"Value":1}]')]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['odd\n-execute.jpg'])
        self.assertEqual(reader.read('odd\n-execute.jpg'), {'Value': 1})
        self.assertEqual(run.call_args.args[0][-1], '/library/odd\n-execute.jpg')

    @patch('photoflow.adapters.subprocess.run')
    def test_grouped_output_is_retained_without_machine_specific_source_path(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0,
                '[{"SourceFile":"/library/a.jpg","ExifIFD:DateTimeOriginal":"2018:12:24 12:00:00","Unknown:Field":42}]')]
        reader = ExifToolReader(FakePaths())
        result = reader.read('a.jpg')
        self.assertNotIn('SourceFile', result)
        self.assertEqual(result['Unknown:Field'], 42)
        self.assertEqual(reader.version, 'exiftool-v1:13.0')

    @patch('photoflow.adapters.subprocess.run')
    def test_subprocess_failures_are_application_level_metadata_errors(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
                           subprocess.CalledProcessError(1, ['exiftool'])]
        reader = ExifToolReader(FakePaths())
        with self.assertRaises(ValueError):
            reader.read('corrupt.jpg')


class OfflineGeocoderTests(unittest.TestCase):
    # @spec SPEC-009#REQ-001 @adr ADR-009#DEC-001
    def setUp(self):
        from pathlib import PurePosixPath
        import photoflow.geocoder as geocoder

        self.payloads = {"Geolocation.dat": b"data", "Geolocation.pm": b"module"}
        self.geocoder = geocoder
        self.exe = "/mock/bin/exiftool"

        class FakePath(PurePosixPath):
            def resolve(path):
                return path

            def exists(path):
                return path.name in self.payloads

            def read_bytes(path):
                return self.payloads[path.name]

        self.enterContext(patch.object(geocoder, "Path", FakePath))
        self.search = self.enterContext(patch.object(geocoder.shutil, "which", return_value=self.exe))
        self.run_tool = self.enterContext(patch.object(geocoder.subprocess, "run"))

    # @spec SPEC-009#REQ-001 @adr ADR-009#DEC-001
    def test_provider_identity_depends_on_both_dataset_files(self):
        from hashlib import sha256

        provider = self.geocoder.ExifToolGeocoder()
        self.search.assert_called_once_with("exiftool")
        self.assertEqual(provider.executable, self.exe)
        self.assertEqual(str(provider.database), "/mock/bin/lib/Image/ExifTool")
        prefix = "exiftool-offline-v1-max100km:"
        self.assertEqual(provider.version, prefix + sha256(b"datamodule").hexdigest())
        for name in ("Geolocation.dat", "Geolocation.pm"):
            original = self.payloads[name]
            self.payloads[name] = b"replacement"
            self.assertNotEqual(self.geocoder.ExifToolGeocoder().version, provider.version)
            self.payloads[name] = original
        del self.payloads["Geolocation.pm"]
        self.search.return_value = None
        provider = self.geocoder.ExifToolGeocoder("explicit", "/mock/geo")
        self.assertEqual(provider.executable, "explicit")
        self.assertEqual(str(provider.database), "/mock/geo")
        self.assertEqual(provider.version, prefix + sha256(b"data").hexdigest())
        del self.payloads["Geolocation.dat"]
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
        self.run_tool.side_effect = subprocess.TimeoutExpired([self.exe], 120)
        with self.assertRaisesRegex(ValueError, "process failed"):
            provider.lookup_many(locations)
