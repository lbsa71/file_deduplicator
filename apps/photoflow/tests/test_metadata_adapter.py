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
    # @spec SPEC-010#REQ-001 @adr ADR-010#DEC-001
    @patch('photoflow.adapters.subprocess.run')
    def test_individual_exit_zero_with_row_error_still_fails(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, '[{"ExifTool:Error":"corrupt file"}]')]
        reader = ExifToolReader(FakePaths())
        with self.assertRaisesRegex(ValueError, 'corrupt file'):
            reader.read('a.jpg')
        self.assertEqual(run.call_count, 2)

    # @spec SPEC-010#REQ-001 @spec SPEC-010#REQ-002 @adr ADR-010#DEC-001 @adr ADR-010#DEC-002
    @patch('photoflow.adapters.subprocess.run')
    def test_unrequested_batch_row_is_ignored_and_individual_row_error_surfaces(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, '[{"SourceFile":"/another/a.jpg","Value":1}]'),
            subprocess.CompletedProcess([], 0, '[{"ExifTool:Error":"individual read failed"}]')]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['a.jpg'])
        with self.assertRaisesRegex(ValueError, 'individual read failed'):
            reader.read('a.jpg')
        self.assertEqual(run.call_count, 3)
        self.assertEqual(run.call_args.args[0][-1], '/library/a.jpg')

    # @spec SPEC-010#REQ-001 @adr ADR-010#DEC-001
    @patch('photoflow.adapters.subprocess.run')
    def test_individual_read_rejects_object_and_wrong_cardinality(self, run):
        for output in ('{"unexpected":true}', '[]', '[{},{}]', '[null]'):
            with self.subTest(output=output):
                run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
                                   subprocess.CompletedProcess([], 0, output)]
                reader = ExifToolReader(FakePaths())
                with self.assertRaisesRegex(ValueError, 'exactly one metadata object'):
                    reader.read('album/a.jpg')
                self.assertEqual(run.call_args.args[0][-1], '/library/album/a.jpg')

    # @spec SPEC-010#REQ-001 @spec SPEC-010#REQ-002 @adr ADR-010#DEC-001 @adr ADR-010#DEC-002
    @patch('photoflow.adapters.subprocess.run')
    def test_prepared_row_is_consumed_and_missing_row_is_read_individually(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, '[{"SourceFile":"/library/a.jpg","Value":1}]'),
            subprocess.CompletedProcess([], 0, '[{"Value":2}]'),
            subprocess.CompletedProcess([], 0, '[{"ExifTool:Error":"corrupt media"}]')]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['a.jpg', 'missing.jpg'])
        self.assertEqual(reader.read('a.jpg'), {'Value': 1})
        self.assertEqual(run.call_count, 2)
        self.assertEqual(reader.read('a.jpg'), {'Value': 2})
        self.assertEqual(run.call_args.args[0][-1], '/library/a.jpg')
        with self.assertRaisesRegex(ValueError, 'corrupt media'):
            reader.read('missing.jpg')
        self.assertEqual(run.call_args.args[0][-1], '/library/missing.jpg')
        self.assertEqual(run.call_count, 4)

    # @spec SPEC-010#REQ-002 @adr ADR-010#DEC-002
    @patch('photoflow.adapters.subprocess.run')
    def test_non_array_batch_result_falls_back_to_an_individual_read(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, '{"SourceFile":"/library/a.jpg","Value":1}'),
            subprocess.CompletedProcess([], 0, '[{"Value":2}]')]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['a.jpg'])
        self.assertEqual(reader.read('a.jpg'), {'Value': 2})
        self.assertEqual(run.call_count, 3)
        self.assertEqual(run.call_args.args[0][-1], '/library/a.jpg')

    # @spec SPEC-010#REQ-002 @adr ADR-010#DEC-002
    @patch('photoflow.adapters.subprocess.run')
    def test_prepared_batch_reuses_one_tool_process_for_multiple_reads(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, json.dumps([
                {'SourceFile': '/library/Alma/a.jpg', 'Unknown:Field': 1},
                {'SourceFile': '/library/Alma/b.jpg', 'Unknown:Field': 2}])),
            subprocess.CompletedProcess([], 0, '[{"Unknown:Field":3}]')]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['Alma/a.jpg', 'Alma/b.jpg'])
        self.assertEqual(reader.read('Alma/a.jpg'), {'Unknown:Field': 1})
        self.assertEqual(reader.read('Alma/b.jpg'), {'Unknown:Field': 2})
        self.assertEqual(run.call_count, 2)
        self.assertIn('/library/Alma/a.jpg', run.call_args.kwargs['input'])
        self.assertEqual(reader.read('Alma/a.jpg'), {'Unknown:Field': 3})
        self.assertEqual(run.call_count, 3)

    # @spec SPEC-010#REQ-002 @adr ADR-010#DEC-002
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

    # @spec SPEC-010#REQ-002 @adr ADR-010#DEC-002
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

    # @spec SPEC-010#REQ-002 @adr ADR-010#DEC-002
    @patch('photoflow.adapters.subprocess.run')
    def test_batch_failure_falls_back_to_individual_read(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.TimeoutExpired(['exiftool'], 60),
            subprocess.CompletedProcess([], 0, '[{"SourceFile":"/library/a.jpg","Value":1}]')]
        reader = ExifToolReader(FakePaths())
        reader.prepare(['a.jpg'])
        self.assertEqual(reader.read('a.jpg'), {'Value': 1})

    # @spec SPEC-010#REQ-002 @adr ADR-010#DEC-002
    @patch('photoflow.adapters.subprocess.run')
    def test_filename_newline_is_never_interpreted_as_batch_arguments(self, run):
        path = 'odd\n-execute.jpg'
        native_path = '/library/' + path
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
            subprocess.CompletedProcess([], 0, json.dumps([{'SourceFile': native_path, 'Value': 1}]))]
        reader = ExifToolReader(FakePaths())
        reader.prepare([path])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(reader.read(path), {'Value': 1})
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[0][-1], native_path)
        self.assertNotIn('-@', run.call_args.args[0])

    # @spec SPEC-010#REQ-001 @adr ADR-010#DEC-001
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

    # @spec SPEC-010#REQ-001 @adr ADR-010#DEC-001
    @patch('photoflow.adapters.subprocess.run')
    def test_subprocess_failures_are_application_level_metadata_errors(self, run):
        run.side_effect = [subprocess.CompletedProcess([], 0, '13.0\n'),
                           subprocess.CalledProcessError(1, ['exiftool'])]
        reader = ExifToolReader(FakePaths())
        with self.assertRaises(ValueError):
            reader.read('corrupt.jpg')
