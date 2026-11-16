#!/usr/bin/env python3
"""Preview/provision only two new phone folders using native Groupfolders 22.0.6.

No worker start, original SQLite writes, parent ACL changes or deletion.
"""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap11_lab_prepare as prep
from tools import ap12_single_device_cloud as cloud
from tools import model_lab_service_credential as credential
from tools import nextcloud_worker_inbox_probe as probe
from tools import nextcloud_t09 as t09
from tools import nextcloud_acl_audit as policy
from worker import engine

NATIVE_FILES = ('tools/nextcloud_single_device_core.php', 'tools/nextcloud_single_device.php')
# Reviewed native/driver bytes of the first attempt (ad046c5); only this failed
# source is eligible for empty-target bootstrap recovery, never arbitrary plans.
FAILED_BOOTSTRAP_SOURCE_HASH = 'b86d669dca8d9209e182e3cb207ae4c6a9bedf9a7e80ead742f576868281cd9b'


def native_call(payload, runner=subprocess.run):
    sources = [(REPO / p).read_text().replace('<?php', '', 1).replace('declare(strict_types=1);', '', 1)
               for p in NATIVE_FILES]
    wrapper = r'''
$baseLevel = ob_get_level(); ob_start();
try {
    $raw = stream_get_contents(STDIN, 4194305);
    korbivaRequire(strlen($raw) <= 4194304, 'native-input-too-large');
    $value = json_decode($raw, false, 512, JSON_THROW_ON_ERROR);
    $input = json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
    $input['expected_projection'] = $value->expected_projection;
    $result = korbivaNative($input);
} catch (Throwable $error) {
    $message = $error->getMessage();
    $result = ['passed' => false, 'error_code' =>
        preg_match('/^[a-z][a-z0-9-]{0,100}$/D', $message) ? $message : 'native-' . get_class($error)];
}
while (ob_get_level() > $baseLevel) { ob_end_clean(); }
echo json_encode($result, JSON_THROW_ON_ERROR);
exit($result['passed'] ? 0 : 2);
'''
    code = 'declare(strict_types=1);\n' + '\n'.join(sources) + wrapper
    # Source only in argv; private account/plan data travels solely on stdin.
    result = runner(['sudo', '-n', '-u', 'www-data', '--', '/usr/bin/php', '-r', code],
                    input=prep.json_bytes(payload), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=120, check=False)
    prep.require(len(result.stdout) <= 65536, 'native-response-too-large')
    try: value = probe.strict(result.stdout)
    except (ValueError, UnicodeError): raise prep.PreparationError('native-response-not-json') from None
    prep.require(isinstance(value, dict) and value.get('passed') is True and result.returncode == 0,
                 'native-' + (value.get('error_code', 'operation-not-confirmed')
                              if isinstance(value, dict) and isinstance(value.get('error_code'), str) else 'operation-not-confirmed'))
    return value


def expected_accounts(original, plan):
    owner = next(iter(plan['proposed_phone'].values()))
    worker = original['worker_uid']
    admin = original['config']['worker']['device_owners'][original['config']['worker']['devices'][0]]
    users = sorted(set(plan['existing_owners'].values()) | {worker, owner})
    prep.require(len(users) <= 20 and worker not in plan['existing_owners'].values(), 'invalid-account-separation')
    return owner, worker, admin, users


def effective_checks(original, plan, folder_id, runner=subprocess.run):
    owner, worker, admin, users = expected_accounts(original, plan)
    device = next(iter(plan['proposed_phone']))
    checks = []
    for index, uid in enumerate(users):
        role = 'phone' if uid == owner else 'worker' if uid == worker else 'other-' + str(index)
        targets = []
        if uid in (owner, worker):
            for label, path in [('lab_root', '/'), ('inbox', 'inbox'), ('receipts', 'receipts'),
                                ('state', 'state'), ('snapshot', 'state/current.json')]:
                wanted, _ = policy.policy('worker' if uid == worker else ('A' if uid == admin else 'B'), label)
                if label == 'lab_root': expected = dict(read=True)
                else:
                    expected = dict(read=wanted['read'], write=wanted['update'], create=wanted['create_files'],
                                    delete=wanted['delete'], share=wanted['share'])
                    if label == 'snapshot': expected.pop('create')
                targets.append((label, path, expected))
        for area in ('inbox', 'receipts'):
            mask = (5 if area == 'inbox' else 1) if uid == owner else (
                   (9 if area == 'inbox' else 5) if uid == worker else (1 if uid == admin else 0))
            expected = {name: bool(mask & bit) for name, bit in t09.BITS.items()}
            targets.append(('new_' + area, area + '/' + device, expected))
        for label, path, expected in targets:
            command = ['sudo', '-n', '-u', 'www-data', '--', '/usr/bin/php', '/var/www/nextcloud/occ',
                       'groupfolders:permissions', str(folder_id), '--user', uid, path, '--test']
            response = runner(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False)
            prep.require(response.returncode == 0, 'effective-single-phone-acl-read-failed')
            actual = t09.parse_permissions(response.stdout)
            checks.append(dict(account=role, target=label, passed=all(actual[k] == v for k, v in expected.items()),
                               effective_permissions=actual, expected_permissions=expected))
    return checks


def verify_remote(client, plan, baseline, folder_id):
    prep.require(client.uid is not None, 'worker-identity-unconfirmed')
    prep.require(prep.json_bytes(client.snapshot()) == prep.json_bytes(baseline), 'cloud-snapshot-database-mismatch')
    prep.require(t09.group_folder(client) == folder_id, 'verified-groupfolder-changed')
    visible = client.dav.list_devices()
    prep.require(len(visible) == len(set(visible))
                 and set(visible) <= set(plan['existing_owners']) | set(plan['proposed_phone']),
                 'unknown-visible-device-inbox')
    prep.require(all(not client.dav.list_operations(d) for d in visible), 'cloud-inbox-not-empty-do-not-reset')


def run(directory, apply=False, use_sudo=False, factory=None, native=None, checker=None, remote_check=None,
        resume_bootstrap=False, inspector=None):
    prep.require(not resume_bootstrap or apply, 'bootstrap-resume-requires-apply')
    directory, original, plan, cfg = cloud.load_plan(directory)
    _, report = prep.private_json(directory / 'cloud-check/run.json')
    prep.require(report.get('plan_binding') == prep.digest(prep.json_bytes(plan))
                 and report.get('checker_code_hash') == prep.digest(Path(cloud.__file__).read_bytes())
                 and report.get('result', {}).get('passed') is True
                 and report['result'].get('cloud_snapshot_matches') is True,
                 'bound-successful-cloud-report-required')
    folder_id = report['result']['verified_groupfolder_id']
    prep.require(type(folder_id) is int and 0 < folder_id < 2**31, 'invalid-verified-groupfolder-id')
    owner, worker, admin, users = expected_accounts(original, plan)
    source_hash = prep.digest(b''.join((REPO / p).read_bytes() for p in NATIVE_FILES)
                              + Path(__file__).read_bytes())
    binding = prep.digest(prep.json_bytes([plan, folder_id, source_hash]))
    with probe.Ledger(directory / 'provision') as ledger, cloud.baseline_guard(plan, cfg) as db:
        prior = ledger.load()
        if resume_bootstrap:
            old_binding = prep.digest(prep.json_bytes([plan, folder_id, FAILED_BOOTSTRAP_SOURCE_HASH]))
            prep.require(prior is not None and prior.get('binding') == old_binding
                         and prior.get('phase') == 'calling-native', 'reviewed-bootstrap-failure-required')
        else:
            prep.require(prior is None or prior.get('binding') == binding, 'provision-code-or-plan-changed')
            if apply and prior is not None:
                prep.require(prior.get('phase') in ('provisioned', 'verified'), 'incomplete-provisioning-requires-inspection')
        selected = copy.deepcopy(original); selected['config'] = cfg
        client = factory(selected) if factory else credential.worker_client(selected, use_sudo, credential.source_path())
        prep.require(client.uid == worker, 'worker-ocs-identity-mismatch')
        baseline = engine.state(db)
        validate = remote_check or verify_remote
        validate(client, plan, baseline, folder_id)
        payload = dict(apply=apply, folder_id=folder_id, mount=cfg['nextcloud']['mount'],
                       device=next(iter(plan['proposed_phone'])), owner=owner, worker=worker, admin=admin,
                       users=users, expected_projection=baseline,
                       completed_ids=prior.get('native', {}).get('directory_ids', {}) if prior else {})
        history = {k: prior[k] for k in ('previous_attempt', 'bootstrap_recovery_proof')
                   if prior is not None and k in prior}
        if resume_bootstrap:
            from tools import ap12_single_device_diagnose as diagnosis
            proof = (inspector or diagnosis.call_native)(dict(payload, apply=False))
            if proof.get('passed') is not True:
                public = {k: proof[k] for k in ('error_class', 'failed_stage', 'native_line', 'call_functions',
                          'expected_type', 'actual_type', 'partial_new_targets') if k in proof}
                raise prep.PreparationError('bootstrap-inspection-not-confirmed', diagnosis=public)
            targets = proof.get('new_targets', {})
            prep.require(proof.get('passed') is True and proof.get('cloud_writes') == 0
                         and set(targets) == {'inbox', 'receipts'}
                         and all(row.get('exists') is False for row in targets.values()),
                         'fresh-native-proof-of-absent-targets-required')
            prep.require(proof.get('unsafe_parent_permission_rows') == 0
                         and proof.get('admin_all_directories_readable') is True
                         and proof.get('admin_directories_missing_read') == 0
                         and type(proof.get('admin_directories_checked')) is int
                         and 0 < proof['admin_directories_checked'] <= 512,
                         'safe-parents-and-admin-read-required')
            validate(client, plan, baseline, folder_id)
            history = dict(previous_attempt=prior, bootstrap_recovery_proof=proof)
        if apply and (prior is None or resume_bootstrap):
            ledger.save(dict(binding=binding, phase='calling-native', **history))  # Before any mkdir/ACL write.
        outcome = (native or native_call)(payload)
        prep.require(outcome.get('passed') is True, 'native-provision-not-confirmed')
        if not apply:
            return dict(test='ap12-single-device-provision', passed=True, action='preview',
                        groupfolder_id=folder_id, new_directories=2, parent_acl_changes=0,
                        native_interface='groupfolders-22.0.6', cloud_writes=0,
                        deployment_performed=False, phone_acl_verified=False, app_write_ready=False)
        ids = outcome.get('directory_ids', {})
        prep.require(set(ids) == {'inbox', 'receipts'} and all(type(v) is int and v > 0 for v in ids.values())
                     and ids['inbox'] != ids['receipts'], 'native-directory-ids-not-confirmed')
        saved = dict(binding=binding, phase='provisioned', native=outcome, **history)
        ledger.save(saved)
        checks = (checker or effective_checks)(original, plan, folder_id)
        prep.require(bool(checks), 'effective-acl-checks-required')
        validate(client, plan, baseline, folder_id)
        device = next(iter(plan['proposed_phone']))
        prep.require(cloud.folder_present(client.dav, 'inbox', device)
                     and cloud.folder_present(client.dav, 'receipts', device), 'new-folders-not-visible-after-provisioning')
        passed = all(row['passed'] for row in checks)
        saved.update(phase='verified' if passed else 'provisioned', checks=checks, phone_acl_verified=passed,
                     negative_http_write_probes_performed=False)
        ledger.save(saved)
        return dict(test='ap12-single-device-provision', passed=passed, action='provision', groupfolder_id=folder_id,
                    new_folders_ready=True, checked_resources=len(checks),
                    passed_resources=sum(row['passed'] for row in checks),
                    checks=[row for row in checks if not row['passed']],
                    verification_scope='native-folder-creation-and-effective-server-acl-metadata',
                    phone_acl_verified=passed, negative_http_write_probes_performed=False,
                    parent_acl_changes=0, original_database_changed=False, old_service_changed=False,
                    deployment_performed=False, app_write_ready=False)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', default='~/.local/state/korbiva/ap12-s10-preparation-01')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--use-sudo', action='store_true')
    p.add_argument('--resume-bootstrap', action='store_true', help='Only reviewed failed source; fresh read-only proof, archive old attempt')
    args = p.parse_args(argv)
    try: result = run(args.plan, args.apply, args.use_sudo, resume_bootstrap=args.resume_bootstrap)
    except (Exception, KeyboardInterrupt) as exc:
        result = dict(test='ap12-single-device-provision', passed=False,
                      error_code=str(exc) if isinstance(exc, (prep.PreparationError, probe.ProbeError)) else type(exc).__name__,
                      cloud_changes_possible=args.apply, deployment_performed=False, phone_acl_verified=False,
                      app_write_ready=False)
        if isinstance(exc, prep.PreparationError): result.update(exc.details)
        if isinstance(exc, probe.DiagnosticFailure): result.update(failed_stage=exc.stage, error_code=exc.error_code)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__': raise SystemExit(main())
