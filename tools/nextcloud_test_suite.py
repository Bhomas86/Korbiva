#!/usr/bin/env python3
"""Ordered Korbiva test entrypoint. Offline by explicit choice; never deploys."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
CATALOG = REPO / 'docs/tests/catalog.json'
GROUPS = {
    'worker-core': ['worker.tests.test_engine', 'worker.tests.test_domain', 'worker.tests.test_processor',
                    'worker.tests.test_webdav', 'worker.tests.test_service'],
    'process-crash': ['worker.tests.test_process_crash'],
    'load-backup-restore': ['worker.tests.test_qualification'],
    'contract': ['tools.tests.test_sync_api_contract'],
    'diagnostics': ['tools.tests.test_worker_readiness', 'tools.tests.test_worker_candidate',
                    'tools.tests.test_worker_inbox_probe', 'tools.tests.test_test_suite', 'tools.tests.test_model_lab',
                    'tools.tests.test_service_credential', 'tools.tests.test_parallel_lab',
                    'tools.tests.test_acl_audit', 'tools.tests.test_t09', 'tools.tests.test_t09_resume'],
}
MANUAL = {
    'isolated-live': {'isolated-live'},
    'android': {'android-read', 'android-ui', 'android-write'},
    'operations': {'operations'},
    'release': {'release'},
}


def catalog():
    value = json.loads(CATALOG.read_text())
    if value['schema_version'] != 1 or len({c['id'] for c in value['cases']}) != len(value['cases']):
        raise ValueError('catalog-schema')
    for case in value['cases']:
        if not all(case.get(k) for k in ['id', 'title', 'stage', 'model', 'steps', 'expected', 'evidence_required']):
            raise ValueError('catalog-incomplete')
    return value


def run_unit_group(names):
    # Unit tests use synthetic fixtures only. Never print exception payloads/paths.
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        suite = unittest.TestLoader().loadTestsFromNames(names)
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    return dict(status='passed' if result.wasSuccessful() and result.testsRun and not result.skipped else 'not-passed',
                tests=result.testsRun, failures=[test.id() for test, _ in result.failures],
                errors=[test.id() for test, _ in result.errors], skipped=[test.id() for test, _ in result.skipped])


def offline():
    groups = {}
    for name, modules in GROUPS.items():
        groups[name] = run_unit_group(modules)
        if groups[name]['status'] != 'passed':
            break
    return dict(phase='offline', status='passed' if len(groups) == len(GROUPS) and all(
        g['status'] == 'passed' for g in groups.values()) else 'not-passed',
        groups=groups, tests=sum(g['tests'] for g in groups.values()),
        live_requests=0, service_actions=[], app_write_ready=False,
        scope='Temporary SQLite, disk-only fake DAV, synthetic HTTP fixtures and SIGKILL children; no live evidence')


def current(args):
    from tools import nextcloud_worker_inbox_probe as inbox
    arguments = ['--config', args.config, '--run-dir', args.run_dir, '--timeout', str(args.timeout),
                 '--user-a', args.user_a, '--user-b', args.user_b]
    if args.verify_local_db:
        arguments.append('--verify-local-db')
    for name in ['password_file_a', 'password_file_b']:
        value = getattr(args, name)
        if value:
            arguments.extend(['--' + name.replace('_', '-'), value])
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = inbox.main(arguments)
    result = json.loads(output.getvalue())
    return dict(phase='current', status='passed' if code == 0 else 'not-passed',
                result=result, app_write_ready=False,
                prior_checks='Readiness and copy-test reports are retained; not rerun automatically')


def available(args):
    local = offline()
    if local['status'] != 'passed':
        return dict(status='not-passed', offline=local, current_executed=False, app_write_ready=False)
    live = current(args)
    return dict(status='passed' if live['status'] == 'passed' else 'not-passed',
                offline=local, current=live, all_acceptance_passed=False, app_write_ready=False,
                pending='Isolated live-model, operator, Android and release cases remain separate')


def template(value):
    return dict(schema_version=1, suite='Korbiva v1', preparation_only=True,
                cases=[dict(id=c['id'], status='not_run', date='', tested_commit='',
                            device_android='', evidence='', observed='', notes='') for c in value['cases']])


def validate_report(report, value):
    required_ids = {c['id'] for c in value['cases']}
    cases = report.get('cases', [])
    if report.get('schema_version') != 1 or not isinstance(cases, list):
        raise ValueError('report-schema')
    if len(cases) != len(required_ids) or {c.get('id') for c in cases} != required_ids:
        raise ValueError('report-case-ids')
    counts = dict(not_run=0, passed=0, failed=0, blocked=0)
    for case in cases:
        status = case.get('status')
        if status not in counts:
            raise ValueError('report-status')
        if status in ('passed', 'failed') and not all(
                isinstance(case.get(k), str) and case[k].strip() for k in ['date', 'tested_commit', 'evidence', 'observed']):
            raise ValueError('result-needs-evidence')
        if status == 'blocked' and not case.get('notes', '').strip():
            raise ValueError('blocked-needs-reason')
        counts[status] += 1
    # Validation checks completeness; a human result is never independently certified.
    return dict(status='valid-report', counts=counts, all_cases_reported_passed=counts['passed'] == len(cases),
                independently_verified=False, app_write_ready=False)


def create_json(path, value):
    """Create only: never overwrite a previous evidence file, even through symlinks."""
    fd = os.open(Path(path).expanduser(), os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--list', action='store_true')
    action.add_argument('--phase', choices=['offline', 'current', 'available', *MANUAL])
    action.add_argument('--make-report', metavar='NEW_FILE')
    action.add_argument('--validate-report', metavar='FILE')
    parser.add_argument('--report-file', help='Neue private Ergebnisdatei; nie eine vorhandene Datei überschreiben')
    parser.add_argument('--config', default='/etc/korbiva/worker-run.toml')
    parser.add_argument('--run-dir', default='~/.local/state/korbiva/live-inbox-probe')
    parser.add_argument('--user-a', default='Thomas'); parser.add_argument('--user-b', default='Test-User')
    parser.add_argument('--password-file-a'); parser.add_argument('--password-file-b')
    parser.add_argument('--timeout', type=int, default=90)
    parser.add_argument('--verify-local-db', action='store_true', help='Optionaler lokaler SQLite-/Journalvergleich zusätzlich zur normalen Nextcloud-Prüfung')
    args = parser.parse_args(argv)
    try:
        value = catalog()
        # Check output destination BEFORE a live test; an existing report is not replaced.
        if args.report_file and (Path(args.report_file).expanduser().exists() or Path(args.report_file).expanduser().is_symlink()):
            raise FileExistsError('report-exists')
        if args.make_report:
            create_json(args.make_report, template(value))
            result = dict(status='template-created', cases=len(value['cases']), executed=False)
        elif args.validate_report:
            result = validate_report(json.loads(Path(args.validate_report).expanduser().read_text()), value)
        elif args.phase == 'offline':
            result = offline()
        elif args.phase == 'current':
            result = current(args)
        elif args.phase == 'available':
            result = available(args)
        elif args.phase in MANUAL:
            cases = [c for c in value['cases'] if c['stage'] in MANUAL[args.phase]]
            result = dict(phase=args.phase, status='prepared-manual', executed=False, app_write_ready=False,
                          cases=cases, guide='docs/tests/TESTPLAN.md',
                          note='Operator/device steps only after the listed prerequisites; no automatic deployment or live disruption')
        else:
            result = dict(status='prepared-catalog', executed=False, cases=value['cases'],
                          guide='docs/tests/TESTPLAN.md')
        if args.report_file:
            create_json(args.report_file, result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2 if result.get('status') == 'not-passed' else 0
    except (Exception, KeyboardInterrupt) as error:
        print(json.dumps(dict(status='not-confirmed', error_type=type(error).__name__,
                              app_write_ready=False, note='Keep any existing live-inbox run record for resume')))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
