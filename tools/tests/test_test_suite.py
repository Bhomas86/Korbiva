import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import nextcloud_test_suite as suite


class TestSuiteTests(unittest.TestCase):
    def invoke(self, arguments):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = suite.main(arguments)
        return code, json.loads(stream.getvalue())

    def test_catalog_covers_every_v1_case_and_declares_model_steps_and_expectations(self):
        catalog = suite.catalog()
        self.assertTrue({f'V1-{i:02}' for i in range(1, 27)} <= {c['id'] for c in catalog['cases']})
        self.assertEqual(len(catalog['cases']), 43)
        for case in catalog['cases']:
            self.assertIn('Sol', case['model']); self.assertTrue(case['steps']); self.assertTrue(case['expected'])

    def test_default_only_lists_and_never_runs_any_test_or_network(self):
        with patch.object(suite, 'current') as live, patch.object(suite, 'offline') as offline:
            code, result = self.invoke([])
        self.assertEqual(code, 0); self.assertFalse(result['executed'])
        live.assert_not_called(); offline.assert_not_called()

    def test_future_phases_do_not_implicitly_run_live_writes_or_deployment(self):
        with patch.object(suite, 'current') as live:
            for phase in suite.MANUAL:
                code, result = self.invoke(['--phase', phase])
                self.assertEqual(code, 0); self.assertEqual(result['status'], 'prepared-manual')
                self.assertFalse(result['executed']); self.assertTrue(result['cases'])
        live.assert_not_called()

    def test_offline_stops_at_failure_and_never_reports_empty_or_skipped_suite_as_passed(self):
        failed = dict(status='not-passed', tests=0, failures=[], errors=[], skipped=[])
        with patch.object(suite, 'run_unit_group', return_value=failed) as group:
            result = suite.offline()
        self.assertEqual(result['status'], 'not-passed'); self.assertEqual(group.call_count, 1)
        result = suite.run_unit_group([])
        self.assertEqual(result['status'], 'not-passed')

    def test_report_template_never_marks_prepared_tests_as_passed(self):
        value = suite.template(suite.catalog())
        result = suite.validate_report(value, suite.catalog())
        self.assertEqual(result['counts']['not_run'], 43)
        self.assertFalse(result['all_cases_reported_passed'])
        value['cases'][0]['status'] = 'passed'
        with self.assertRaises(ValueError):
            suite.validate_report(value, suite.catalog())

    def test_report_rejects_duplicate_ids_missing_cases_and_unexplained_blocks(self):
        catalog = suite.catalog(); report = suite.template(catalog)
        report['cases'][1]['id'] = report['cases'][0]['id']
        with self.assertRaises(ValueError): suite.validate_report(report, catalog)
        report = suite.template(catalog); report['cases'][0]['status'] = 'blocked'
        with self.assertRaises(ValueError): suite.validate_report(report, catalog)

    def test_existing_evidence_file_is_not_overwritten_or_followed_and_blocks_live_before_start(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'evidence.json'; path.write_text('preserve')
            with self.assertRaises(FileExistsError): suite.create_json(path, {})
            link = Path(directory) / 'link.json'; link.symlink_to(path)
            with self.assertRaises(FileExistsError): suite.create_json(link, {})
            with patch.object(suite, 'current') as live:
                code, _ = self.invoke(['--phase', 'current', '--report-file', str(path)])
            self.assertEqual(code, 2); live.assert_not_called(); self.assertEqual(path.read_text(), 'preserve')

    def test_template_round_trip_is_private_and_schema_valid(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'new.json'
            code, result = self.invoke(['--make-report', str(path)])
            self.assertEqual(code, 0); self.assertEqual(result['cases'], 43)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            code, result = self.invoke(['--validate-report', str(path)])
            self.assertEqual(code, 0); self.assertEqual(result['counts']['not_run'], 43)

    def test_current_uses_existing_resumable_probe_and_forwards_private_paths_without_echo(self):
        from tools import nextcloud_worker_inbox_probe as inbox
        def fake(arguments):
            self.assertIn('--run-dir', arguments)
            self.assertIn('/private/same-run', arguments)
            print(json.dumps(dict(passed=False, resume_same_run=True)))
            return 2
        with patch.object(inbox, 'main', side_effect=fake):
            code, result = self.invoke(['--phase', 'current', '--run-dir', '/private/same-run'])
        self.assertEqual(code, 2); self.assertNotIn('/private', json.dumps(result))
        self.assertTrue(result['result']['resume_same_run'])

    def test_available_stops_before_live_on_local_failure(self):
        with patch.object(suite, 'offline', return_value=dict(status='not-passed')), patch.object(suite, 'current') as live:
            code, result = self.invoke(['--phase', 'available'])
        self.assertEqual(code, 2); self.assertFalse(result['current_executed']); live.assert_not_called()

    def test_available_success_never_claims_whole_acceptance_complete(self):
        with patch.object(suite, 'offline', return_value=dict(status='passed')), patch.object(suite, 'current', return_value=dict(status='passed')):
            code, result = self.invoke(['--phase', 'available'])
        self.assertEqual(code, 0); self.assertFalse(result['all_acceptance_passed']); self.assertFalse(result['app_write_ready'])

    def test_local_database_verification_is_explicit_and_forwarded_only_when_requested(self):
        from tools import nextcloud_worker_inbox_probe as inbox
        received = []
        def fake(arguments):
            received.append(arguments)
            print(json.dumps(dict(passed=True)))
            return 0
        with patch.object(inbox, 'main', side_effect=fake):
            self.invoke(['--phase', 'current'])
            self.invoke(['--phase', 'current', '--verify-local-db'])
        self.assertNotIn('--verify-local-db', received[0])
        self.assertIn('--verify-local-db', received[1])
