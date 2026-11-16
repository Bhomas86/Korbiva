#!/usr/bin/env python3
"""Verify the existing two S10 folders using fresh native and occ requests.

Never creates folders, sets ACLs, writes original SQLite or starts a worker.
Optional acceptance archives the known interrupted attempt in the LOCAL journal.
"""
import argparse
import copy
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap11_lab_prepare as prep
from tools import ap12_single_device_cloud as cloud
from tools import ap12_single_device_diagnose as diagnosis
from tools import ap12_single_device_provision as provision
from tools import model_lab_service_credential as credential
from tools import nextcloud_worker_inbox_probe as probe
from worker import engine

# Reviewed source after NC34 bootstrap correction, run reported at a076da8.
KNOWN_INTERRUPTED_SOURCE_HASH = 'db5f7f19415f60e2e8303c02088684ef234b8faa04fe00555c8115fb7bf9327a'


def checked_targets(detail):
    targets = detail.get('new_targets', {})
    prep.require(detail.get('passed') is True and detail.get('cloud_writes') == 0
                 and set(targets) == {'inbox', 'receipts'}, 'native-two-folder-inspection-required')
    ids = {}
    for area, row in targets.items():
        prep.require(row.get('exists') is True and row.get('is_directory') is True and row.get('empty') is True
                     and type(row.get('cache_id')) is int and row['cache_id'] > 0,
                     'existing-empty-cached-phone-folders-required')
        ids[area] = row['cache_id']
    prep.require(ids['inbox'] != ids['receipts'], 'distinct-phone-directory-ids-required')
    return ids


def verify(directory, accept_verified=False, use_sudo=False, factory=None, inspector=None, checker=None,
           remote_check=None):
    directory, original, plan, cfg = cloud.load_plan(directory)
    _, cloud_record = prep.private_json(directory / 'cloud-check/run.json')
    prep.require(cloud_record.get('plan_binding') == prep.digest(prep.json_bytes(plan))
                 and cloud_record.get('result', {}).get('passed') is True, 'bound-cloud-report-required')
    folder_id = cloud_record['result']['verified_groupfolder_id']
    owner, worker, admin, users = provision.expected_accounts(original, plan)
    old_binding = prep.digest(prep.json_bytes([plan, folder_id, KNOWN_INTERRUPTED_SOURCE_HASH]))
    current_hash = prep.digest(b''.join((REPO / p).read_bytes() for p in provision.NATIVE_FILES)
                               + Path(provision.__file__).read_bytes())
    current_binding = prep.digest(prep.json_bytes([plan, folder_id, current_hash]))
    with probe.Ledger(directory / 'provision') as record, cloud.baseline_guard(plan, cfg) as db:
        prior = record.load()
        prep.require(isinstance(prior, dict), 'existing-provision-attempt-required')
        if prior.get('phase') == 'calling-native':
            prep.require(prior.get('binding') == old_binding, 'reviewed-interrupted-source-required')
            proof = prior.get('bootstrap_recovery_proof', {})
            targets = proof.get('new_targets', {})
            prep.require(proof.get('passed') is True and proof.get('cloud_writes') == 0
                         and set(targets) == {'inbox', 'receipts'}
                         and all(row.get('exists') is False for row in targets.values()),
                         'recorded-absence-before-known-attempt-required')
        else:
            prep.require(prior.get('phase') == 'verified' and prior.get('binding') == current_binding
                         and prior.get('accepted_existing_verified_folders') is True, 'verified-local-acceptance-required')
        selected = copy.deepcopy(original); selected['config'] = cfg
        client = factory(selected) if factory else credential.worker_client(selected, use_sudo, credential.source_path())
        prep.require(client.uid == worker, 'worker-ocs-identity-mismatch')
        baseline = engine.state(db)
        validate = remote_check or provision.verify_remote
        validate(client, plan, baseline, folder_id)
        payload = dict(apply=False, folder_id=folder_id, mount=cfg['nextcloud']['mount'],
                       device=next(iter(plan['proposed_phone'])), owner=owner, worker=worker, admin=admin,
                       users=users, expected_projection=baseline, completed_ids={})
        first = (inspector or diagnosis.call_native)(payload)
        if first.get('passed') is not True:
            public = {k: first[k] for k in ('error_class', 'failed_stage', 'call_functions', 'expected_type', 'actual_type') if k in first}
            raise prep.PreparationError('native-read-inspection-failed', diagnosis=public)
        ids = checked_targets(first)
        if prior.get('accepted_existing_verified_folders'):
            prep.require(ids == prior['native']['directory_ids'], 'accepted-directory-ids-changed')
        checks = (checker or provision.effective_checks)(original, plan, folder_id)
        prep.require(bool(checks), 'separate-effective-acl-checks-required')
        # A separate native process too: no ACL manager from the writer request is reused.
        second = (inspector or diagnosis.call_native)(payload)
        prep.require(checked_targets(second) == ids, 'phone-folder-identity-changed-during-verification')
        digest = first.get('unrelated_acls_digest')
        prep.require(isinstance(digest, str) and digest == second.get('unrelated_acls_digest'),
                     'unrelated-acls-changed-during-verification')
        validate(client, plan, baseline, folder_id)
        device = next(iter(plan['proposed_phone']))
        prep.require(cloud.folder_present(client.dav, 'inbox', device)
                     and cloud.folder_present(client.dav, 'receipts', device), 'worker-cannot-read-new-phone-folders')
        admin_ok = all(detail.get('admin_all_directories_readable') is True
                       and detail.get('admin_directories_missing_read') == 0
                       and type(detail.get('admin_directories_checked')) is int
                       and 0 < detail['admin_directories_checked'] <= 512 for detail in (first, second))
        parents_ok = first.get('unsafe_parent_permission_rows') == second.get('unsafe_parent_permission_rows') == 0
        passed = all(row['passed'] for row in checks) and admin_ok and parents_ok
        report = dict(test='ap12-single-device-fresh-acl-verification', passed=passed,
                      state_version=baseline['state_version'], groupfolder_id=folder_id,
                      new_folders_ready=True, checked_resources=len(checks),
                      passed_resources=sum(row['passed'] for row in checks),
                      checks=[row for row in checks if not row['passed']],
                      admin_all_directories_readable=admin_ok,
                      admin_directories_checked=second.get('admin_directories_checked'),
                      admin_directories_missing_read=second.get('admin_directories_missing_read'),
                      parent_permissions_safe=parents_ok, cloud_snapshot_matches=True,
                      verification_scope='separate-read-only-occ-processes-and-native-inspection',
                      phone_acl_verified=passed, negative_http_write_probes_performed=False,
                      cloud_writes=0, original_database_changed=False, old_service_changed=False,
                      local_provision_record_accepted=bool(accept_verified and passed),
                      deployment_performed=False, app_write_ready=False)
        code_hash = prep.digest(Path(__file__).read_bytes())
        with probe.Ledger(directory / 'fresh-acl-verification') as verification:
            verification.save(dict(plan_binding=prep.digest(prep.json_bytes(plan)), verifier_code_hash=code_hash,
                                   prior_record=prior, native_before=first, native_after=second,
                                   checks=checks, result=report))
        if accept_verified and passed and prior.get('phase') != 'verified':
            record.save(dict(binding=current_binding, phase='verified', previous_attempt=prior,
                             native=dict(passed=True, action='existing-folders-verified-no-cloud-writes', directory_ids=ids),
                             checks=checks, phone_acl_verified=True, accepted_existing_verified_folders=True,
                             verifier_code_hash=code_hash, negative_http_write_probes_performed=False))
        return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', default='~/.local/state/korbiva/ap12-s10-preparation-01')
    p.add_argument('--use-sudo', action='store_true')
    p.add_argument('--accept-verified', action='store_true', help='Only if every read check passes, archive interrupted LOCAL record')
    args = p.parse_args(argv)
    try: result = verify(args.plan, args.accept_verified, args.use_sudo)
    except (Exception, KeyboardInterrupt) as exc:
        result = dict(test='ap12-single-device-fresh-acl-verification', passed=False,
                      error_code=str(exc) if isinstance(exc, (prep.PreparationError, probe.ProbeError)) else type(exc).__name__,
                      cloud_writes=0, phone_acl_verified=False, deployment_performed=False, app_write_ready=False)
        if isinstance(exc, prep.PreparationError): result.update(exc.details)
        if isinstance(exc, probe.DiagnosticFailure): result.update(failed_stage=exc.stage, error_code=exc.error_code)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__': raise SystemExit(main())
