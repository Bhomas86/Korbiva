#!/usr/bin/env python3
"""Resume the pinned T-09 run with explicit, separately recorded denial probes."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import nextcloud_t09 as original
from tools import nextcloud_parallel_lab as parallel
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_worker_inbox_probe as probe
from tools import model_lab_service_credential as credential
from worker import service

require = labtool.require
PINNED = {
    'tools/nextcloud_t09.py': 'd952843cffaf0f6ab10cdce4e4b34f7b95555779a48d8707f61af41f15f26052',
    'tools/nextcloud_acl_audit.py': '9dea6463d8e55ce47a32f9d7a5fbb278c8c09a6b7f3043b685668e5f467289b6',
    'tools/model_lab_service_credential.py': '93f945744187e0c81054c183a43669faf7f25381fbf370090af89b3aae174818',
}
FIXTURES = frozenset(('state', 'receipt_A', 'receipt_B', 'inbox_A', 'inbox_B'))


def pinned_sources():
    require(all(hashlib.sha256((REPO / path).read_bytes()).hexdigest() == sha
                for path, sha in PINNED.items()), 't09-supplement-requires-known-pinned-code')


def proof_binding(record):
    return probe.digest([record['binding'], record['namespace'], probe.digest(record['baseline']),
                         hashlib.sha256(Path(__file__).read_bytes()).hexdigest()])


def supplement(lab, clients, previous, store, proofs, evidence, failure):
    record = store.load()
    require(record is not None and record.get('blocked') is None, 't09-supplement-run-not-resumable')
    require(record['binding'] == original.binding(lab, list(clients.values()), previous), 't09-resume-binding-mismatch')
    index = record['index']
    require(type(index) is int and 0 <= index < len(original.steps())
            and len(record['results']) == index, 't09-supplement-index-invalid')
    step = original.steps()[index]
    expected_stage = 't09.probe.' + step['actor'] + '.' + step['method'].lower() + '.' + step['slot']
    require(failure.error_code == 't09-denial-not-confirmed-http-412' and failure.stage == expected_stage,
            't09-supplement-only-for-observed-conditional-412')
    require(step['effect'] == 'deny' and step['method'] in ('PUT', 'DELETE') and step['slot'] in FIXTURES,
            't09-supplement-not-an-existing-fixture-denial')
    require(record['files'] == original.file_plan(lab, record['baseline'], record['namespace'], record['timestamp']),
            't09-record-changed')
    before = original.inventory(index).get(step['slot'])
    require(type(before) is int, 't09-supplement-never-removes-create-guard')
    pending = record['pending']
    require(pending is not None and pending['step'] == step and pending['attempted'] is True,
            't09-supplement-original-attempt-required')
    original.baseline_guard(record, clients)
    original.step_guard(record, store, clients, step, pending)
    fixture = record['files'][step['slot']]
    version, tag = original.current_file(clients['worker'], fixture)
    require(version == before and pending['headers'] == {'If-Match': tag},
            't09-supplement-original-content-or-etag-changed')
    require(step['method'] != 'PUT' or step['variant'] != before, 't09-supplement-update-must-change-test-bytes')
    body = fixture['bodies'][step['variant']] if step['method'] == 'PUT' else None
    request = dict(step=step, parts=fixture['parts'], original_status=412,
                   original_headers=pending['headers'], alternate_headers={}, body=body,
                   before_variant=before, control_etag=tag)
    key = str(index)
    entry = evidence['probes'].get(key)
    if entry is None:
        entry = dict(request=request, attempted=False, http_status=None, verified=False)
        evidence['probes'][key] = entry
        proofs.save(evidence)
    require(entry['request'] == request, 't09-supplement-saved-request-changed')
    if not entry['verified']:
        entry['attempted'] = True
        proofs.save(evidence)  # Distinct probe BEFORE request; original headers stay intact.
        status, _, _ = original.call(clients[step['actor']], step['method'], fixture['parts'],
                                     None if body is None else body.encode(), {})
        entry['http_status'] = status
        proofs.save(evidence)
        if status in (200, 201, 204):
            original.block(record, store, 't09-supplement-unexpected-access-allowed-stop-before-worker-restart')
        require(status in (403, 404), 't09-supplement-denial-not-confirmed-http-' + str(status))
        after, after_tag = original.current_file(clients['worker'], fixture)
        if after != before or after_tag != tag:
            original.block(record, store, 't09-supplement-denied-request-changed-fixture')
        original.baseline_guard(record, clients)
        entry['verified'] = True
        proofs.save(evidence)
    require(entry['http_status'] in (403, 404) and entry['attempted'] is True,
            't09-supplement-observed-denial-required')
    # Complete exactly the previously blocked logical check. Its negative effect
    # leaves the original inventory unchanged. All prior results are retained.
    record['results'].append(dict(**step, status=entry['http_status'], positive_response_reconciled=False,
                                  original_conditional_status=412,
                                  denial_probe_mode='separate-probe-without-http-precondition'))
    record.update(index=index + 1, pending=None)
    store.save(record)


def resume(lab, clients, predecessor, previous, store, proofs, args, run_original=None, operator=None):
    pinned_sources()
    record = store.load()
    require(record is not None, 't09-supplement-existing-run-required-do-not-prepare-new-run')
    require(record['binding'] == original.binding(lab, list(clients.values()), previous), 't09-resume-binding-mismatch')
    require(record.get('blocked') is None, 't09-blocked-manual-review-required')
    key = proof_binding(record)
    evidence = proofs.load()
    if evidence is None:
        evidence = dict(binding=key, probes={})
        proofs.save(evidence)
    require(evidence['binding'] == key, 't09-supplement-proof-binding-changed')
    run_original = original.run if run_original is None else run_original
    operator = original.operator_checks if operator is None else operator
    for _ in range(len(original.steps()) + 1):
        current = store.load()
        saved = evidence['probes'].get(str(current['index']))
        if saved is not None:
            # A prior process may have lost the alternate response or crashed
            # between proof fsync and advancing the original record. Recheck
            # current ACLs, then continue that exact separately saved probe.
            audit = original.audittool.audit(lab, [clients['A'], clients['B']], clients['worker'], predecessor, previous)
            require(audit['passed'], 't09-visible-rights-preflight-failed')
            require(original.group_folder(clients['A']) == current['group_folder_id'], 't09-groupfolder-changed')
            require(operator(lab, current['baseline'], current['group_folder_id'], args) == current['operator'],
                    't09-operator-permissions-changed')
            step = current['pending']['step']
            stage = 't09.probe.' + step['actor'] + '.' + step['method'].lower() + '.' + step['slot']
            observed = probe.DiagnosticFailure(stage, probe.ProbeError('t09-denial-not-confirmed-http-412'))
            supplement(lab, clients, previous, store, proofs, evidence, observed)
            continue
        try:
            result = run_original(lab, clients, predecessor, previous, store, args)
            break
        except probe.DiagnosticFailure as error:
            if error.error_code != 't09-denial-not-confirmed-http-412':
                raise
            supplement(lab, clients, previous, store, proofs, evidence, error)
    else:
        raise probe.ProbeError('t09-supplement-no-forward-progress')
    completed = store.load()
    extras = []
    for index, entry in sorted(evidence['probes'].items(), key=lambda item: int(item[0])):
        require(entry['verified'] is True and entry['http_status'] in (403, 404), 't09-supplement-incomplete-evidence')
        i = int(index); row = completed['results'][i]; step = original.steps()[i]
        require(entry['request']['step'] == step and row['status'] == entry['http_status']
                and row.get('original_conditional_status') == 412,
                't09-supplement-result-provenance-mismatch')
        extra = dict(account=step['actor'], method=step['method'], target=step['slot'],
                     original_http_status=412, separate_probe_http_status=entry['http_status'],
                     separate_probe_has_http_precondition=False, content_and_etag_preserved=True)
        extras.append(extra)
        result['probe_results'][i].update(original_conditional_status=412,
                                         denial_probe_mode='separate-probe-without-http-precondition')
    result.update(original_t09_source_unchanged=True, original_conditions_preserved=True,
                  additional_denial_probes_completed=len(extras), supplemental_denial_probes=extras)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lab', default=labtool.DEFAULT_LAB)
    parser.add_argument('--use-sudo', action='store_true'); parser.add_argument('--operator-sudo', action='store_true')
    parser.add_argument('--occ', default='/var/www/nextcloud/occ'); parser.add_argument('--php', default='/usr/bin/php')
    parser.add_argument('--occ-user', default='www-data')
    parser.add_argument('--password-file-a'); parser.add_argument('--password-file-b')
    args = parser.parse_args(argv)
    try:
        pinned_sources()
        directory = Path(args.lab).expanduser()
        require(not directory.is_symlink(), 'lab-directory-symlink')
        directory = directory.resolve(); lab = labtool.read_lab(directory)
        database = Path(lab['config']['worker']['database'])
        require(lab['verified'] and lab['started'] and database.is_file() and not database.is_symlink(), 't09-existing-lab-required')
        require(all((directory / name / 'run.json').is_file() for name in ('client', 'parallel', 'acl-live')),
                't09-supplement-existing-run-required-do-not-prepare-new-run')
        with probe.Ledger(directory), service.WriterLock(database), probe.Ledger(directory / 'client') as prior, \
                parallel.ParallelLedger(directory / 'parallel') as old, \
                parallel.ParallelLedger(directory / 'acl-live') as store, \
                parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
            predecessor, previous = prior.load(), old.load()
            path = probe.diagnosed('worker.discover_existing_credential', credential.source_path)
            worker = credential.worker_client(lab, args.use_sudo, path)
            clients = {role: labtool.authenticate(lab, role, password) for role, password in
                       [('A', args.password_file_a), ('B', args.password_file_b)]}
            clients['worker'] = worker
            result = resume(lab, clients, predecessor, previous, store, proofs, args)
    except (Exception, KeyboardInterrupt) as error:
        result = dict(test='korbiva-t09-complete', passed=False, t09_complete=False, resume_same_run=True,
                      error_code=str(error) if isinstance(error, probe.ProbeError) else type(error).__name__,
                      safe_to_restart_lab_worker=False, app_write_ready=False, old_service_actions=[])
        if isinstance(error, probe.DiagnosticFailure):
            result.update(error_code=error.error_code, failed_stage=error.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
