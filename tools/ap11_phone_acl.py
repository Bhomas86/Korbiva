#!/usr/bin/env python3
"""Read effective Groupfolders permissions for a private AP11 phone plan."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap11_lab_prepare as prep
from tools import model_lab_service_credential as credential
from tools import nextcloud_acl_audit as acl
from tools import nextcloud_t09 as t09
from tools import nextcloud_worker_inbox_probe as probe
from worker import engine
from worker.service import read_config


def load_plan(directory):
    directory = Path(directory).expanduser()
    prep.require(not directory.is_symlink(), 'phone-plan-symlink')
    info = directory.stat()
    prep.require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
                 and info.st_mode & 0o077 == 0, 'private-phone-plan-required')
    directory = directory.resolve()
    _, ready = prep.private_json(directory / 'READY.json')
    raw, original = prep.private_json(directory / 'run.json')
    _, plan = prep.private_json(directory / 'preparation.json')
    _, candidate = prep.private_json(directory / 'candidate-config.json')
    prep.require(ready.get('complete') is True and ready.get('backup_verified') is True
                 and ready.get('rehearsal_passed') is True, 'complete-phone-plan-required')
    prep.require(plan.get('original_manifest_sha256') == prep.digest(raw)
                 and original.get('code_hash') == prep.LEGACY_CODE_HASH,
                 'phone-plan-source-binding-mismatch')
    prep.require(plan.get('target_code_hash') == prep.digest(b''.join((REPO / p).read_bytes() for p in prep.CODE_FILES)),
                 'phone-plan-worker-code-changed')
    expected = json.loads(json.dumps(original['config']))
    phones = plan.get('proposed_phone_owners')
    prep.require(isinstance(phones, dict) and len(phones) == 2 and len(set(phones.values())) == 2,
                 'two-phone-plan-required')
    expected['worker']['devices'] = sorted(phones)
    expected['worker']['device_owners'] = phones
    expected['safety']['allow_writes'] = False
    prep.require(candidate == expected and read_config(directory / 'worker.toml') == expected,
                 'phone-plan-config-mismatch')
    old_devices = original['config']['worker']['devices']
    admin = original['config']['worker']['device_owners'][old_devices[0]]
    prep.require(admin in phones.values(), 'original-acl-administrator-not-in-phone-plan')
    roles = {('A' if uid == admin else 'B'): (device, uid) for device, uid in phones.items()}
    return directory, original, plan, candidate, roles


def effective_checks(roles, worker_uid, folder_id, runner=subprocess.run):
    prep.require(type(folder_id) is int and 0 < folder_id < 2**31, 'invalid-groupfolder-id')
    prep.require(worker_uid not in {uid for _, uid in roles.values()}, 'three-distinct-identities-required')
    targets = [('lab_root', ()), ('inbox', ('inbox',)), ('receipts', ('receipts',)),
               ('state', ('state',)), ('snapshot', ('state', 'current.json'))]
    for role in ('A', 'B'):
        device = roles[role][0]
        targets += [('inbox_' + role, ('inbox', device)), ('receipts_' + role, ('receipts', device))]
    result = []
    for role, uid in [('A', roles['A'][1]), ('B', roles['B'][1]), ('worker', worker_uid)]:
        for label, parts in targets:
            command = ['sudo', '-n', '-u', 'www-data', '--', '/usr/bin/php',
                       '/var/www/nextcloud/occ', 'groupfolders:permissions', str(folder_id),
                       '--user', uid, '/'.join(parts) or '/', '--test']
            completed = runner(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False)
            prep.require(completed.returncode == 0, 'effective-acl-read-failed-check-sudo-access')
            actual = t09.parse_permissions(completed.stdout)
            wanted, hidden = acl.policy(role, label)
            # occ evaluates inherited effective ACLs even for hidden foreign resources.
            if hidden:
                expected = dict.fromkeys(('read', 'write', 'create', 'delete', 'share'), False)
            elif label == 'lab_root':
                expected = {'read': True}
            else:
                expected = dict(read=wanted['read'], write=wanted['update'],
                                create=wanted['create_files'], delete=wanted['delete'], share=wanted['share'])
            # occ returns the inherited ACL mask without filtering for file type.
            # CREATE has no child-creation meaning on current.json; the state
            # directory is checked separately, while file write/delete/share stay strict.
            if label == 'snapshot':
                expected.pop('create', None)
            result.append(dict(account=role, target=label, effective_permissions=actual,
                               expected_permissions=expected,
                               passed=all(actual[key] == value for key, value in expected.items())))
    return result


def run(directory, use_sudo=False, factory=None, group_folder=t09.group_folder, runner=subprocess.run):
    directory, original, plan, cfg, roles = load_plan(directory)
    database = Path(cfg['worker']['database'])
    lab_dir = database.parent
    with contextlib.ExitStack() as stack:
        stack.enter_context(prep.existing_lock(lab_dir / 'run.lock'))
        stack.enter_context(prep.existing_lock(Path(str(database) + '.worker-lock')))
        current_raw, _ = prep.private_json(lab_dir / 'run.json')
        prep.require(prep.digest(current_raw) == plan['original_manifest_sha256'], 'original-lab-plan-changed')
        for relative in ('client/run.json', 'acl-live/run.json'):
            record = lab_dir / relative
            if record.exists():
                stack.enter_context(prep.existing_lock(record.parent / 'run.lock'))
                _, value = prep.private_json(record)
                prep.require(value.get('pending') is None, 'unresolved-client-operation')
        with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
            prep.require(prep.database_manifest(db) == plan['original'], 'database-changed-after-phone-plan')
            selected = json.loads(json.dumps(original)); selected['config'] = cfg
            client = factory(selected) if factory else credential.worker_client(selected, use_sudo, credential.source_path())
            prep.require(client.uid == original['worker_uid'], 'worker-ocs-identity-mismatch')
            baseline = engine.state(db)
            prep.require(prep.json_bytes(client.snapshot()) == prep.json_bytes(baseline), 'cloud-snapshot-database-mismatch')
            prep.require(sorted(client.dav.list_devices()) == cfg['worker']['devices'], 'cloud-device-folders-changed')
            prep.require(all(not client.dav.list_operations(d) for d in cfg['worker']['devices']), 'cloud-inbox-not-empty')
            checks = effective_checks(roles, client.uid, group_folder(client), runner)
            prep.require(prep.json_bytes(client.snapshot()) == prep.json_bytes(baseline), 'cloud-changed-during-acl-check')
    passed = all(c['passed'] for c in checks)
    result = dict(test='ap11-phone-effective-acl', passed=passed, checks=checks,
                  phone_acl_verified=passed, verification_scope='effective-server-acl-metadata',
                  negative_http_write_probes_performed=False, cloud_writes=0,
                  deployment_performed=False, app_write_ready=False)
    with probe.Ledger(directory / 'acl-check') as record:
        record.save(dict(plan_binding=prep.digest(prep.json_bytes(plan)), result=result))
    return dict(result, checked_resources=len(checks),
                passed_resources=sum(c['passed'] for c in checks),
                checks=[c for c in checks if not c['passed']])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', default='~/.local/state/korbiva/ap11-phone-plan-01')
    parser.add_argument('--use-sudo', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = run(args.plan, args.use_sudo)
    except Exception as exc:
        result = dict(test='ap11-phone-effective-acl', passed=False,
                      error_code=str(exc) if isinstance(exc, (prep.PreparationError, probe.ProbeError)) else type(exc).__name__,
                      phone_acl_verified=False, cloud_writes=0, deployment_performed=False, app_write_ready=False)
        if isinstance(exc, probe.DiagnosticFailure):
            result.update(error_code=exc.error_code, failed_stage=exc.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
