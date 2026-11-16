#!/usr/bin/env python3
"""Read-only cloud comparison for an existing single-device preparation.

May save a private local result; never provisions folders/ACLs or starts a worker.
"""
import argparse
import contextlib
import copy
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import urllib.parse

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap11_lab_prepare as prep
from tools import ap12_single_device as single
from tools import model_lab_service_credential as credential
from tools import nextcloud_worker_inbox_probe as probe
from tools import nextcloud_t09 as t09
from worker import engine, service, webdav


def load_plan(directory):
    directory = Path(directory).expanduser()
    info = directory.stat()
    prep.require(not directory.is_symlink() and stat.S_ISDIR(info.st_mode)
                 and info.st_uid == os.getuid() and not info.st_mode & 0o077, 'private-single-plan-required')
    directory = directory.resolve()
    _, ready = prep.private_json(directory / 'READY.json')
    raw, original = prep.private_json(directory / 'run.json')
    _, plan = prep.private_json(directory / 'preparation.json')
    prep.require(ready == dict(local_preparation_complete=True, backup_verified=True,
                              rehearsal_passed=True, app_write_ready=False), 'complete-local-preparation-required')
    prep.require(plan.get('schema_version') == 1
                 and plan.get('purpose') == 'single-device-addition-local-preparation', 'single-plan-type-mismatch')
    prep.require(prep.digest(raw) == plan['original_manifest_sha256']
                 and original.get('code_hash') == prep.LEGACY_CODE_HASH, 'single-plan-source-binding-mismatch')
    prep.require(plan['source_code_hash'] == prep.digest(b''.join((REPO / p).read_bytes() for p in single.CODE_FILES)),
                 'prepared-worker-code-changed')
    phones, owners = plan['proposed_phone'], plan['existing_owners']
    prep.require(isinstance(phones, dict) and len(phones) == 1, 'exactly-one-new-phone-required')
    device, uid = next(iter(phones.items()))
    prep.require(engine.valid_hex32(device) and uid in owners.values() and uid != original['worker_uid']
                 and device not in owners and device not in plan['original']['processed_sequences'],
                 'single-phone-identity-mismatch')
    candidate = copy.deepcopy(original['config'])
    candidate['safety']['allow_writes'] = False
    candidate['worker']['devices'] = [device]
    candidate['worker']['device_owners'] = phones
    prep.require(plan['candidate'] == candidate and service.read_config(directory / 'worker.toml') == candidate,
                 'single-phone-config-mismatch')
    database = Path(candidate['worker']['database'])
    prep.require(database.is_absolute() and database.is_file() and not database.is_symlink()
                 and database.name == 'worker.sqlite3', 'original-lab-database-required')
    backup = directory / 'backup.sqlite3'
    prep.require(backup.is_file() and not backup.is_symlink()
                 and prep.digest(backup.read_bytes()) == plan['backup_sha256'], 'single-backup-hash-mismatch')
    with contextlib.closing(sqlite3.connect(backup.as_uri() + '?mode=ro', uri=True)) as archived:
        archived.execute('PRAGMA query_only=ON'); archived.execute('BEGIN')
        prep.require(prep.database_manifest(archived) == plan['original']
                     and dict(archived.execute('SELECT device_id,uid FROM device_owners')) == owners,
                     'single-backup-baseline-mismatch')
    prep.require(plan['original']['dataset_id'] == original['dataset_id'], 'single-dataset-binding-mismatch')
    return directory, original, plan, candidate


@contextlib.contextmanager
def baseline_guard(plan, cfg):
    database = Path(cfg['worker']['database'])
    lab = database.parent
    with contextlib.ExitStack() as stack:
        stack.enter_context(prep.existing_lock(lab / 'run.lock'))
        stack.enter_context(prep.existing_lock(Path(str(database) + '.worker-lock')))
        raw, _ = prep.private_json(lab / 'run.json')
        prep.require(prep.digest(raw) == plan['original_manifest_sha256'], 'original-lab-plan-changed')
        for relative in ('client/run.json', 'acl-live/run.json'):
            path = lab / relative
            if path.exists() or path.is_symlink():
                prep.require(not path.parent.is_symlink(), 'client-directory-symlink')
                stack.enter_context(prep.existing_lock(path.parent / 'run.lock'))
                _, record = prep.private_json(path)
                prep.require(record.get('pending') is None, 'unresolved-client-operation')
        with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
            prep.require(prep.database_manifest(db) == plan['original'], 'database-changed-after-single-preparation')
            prep.require(dict(db.execute('SELECT device_id,uid FROM device_owners')) == plan['existing_owners'],
                         'existing-owner-bindings-changed')
            yield db


def folder_present(dav, area, device):
    status, body, _ = dav._req('PROPFIND', (area, device), webdav.PROPFIND,
                                {'Depth': '0'}, max_response=webdav.MAX_XML)
    if status == 404:
        return False  # Missing OR hidden: never treat this as an ACL proof.
    if status != 207:
        raise prep.PreparationError('new-phone-folder-read-not-confirmed', target=area, http_status=status)
    expected = urllib.parse.unquote(urllib.parse.urlsplit(dav._url(area, device)).path).rstrip('/')
    entries = webdav._xml_entries(body)
    prep.require(len(entries) == 1 and entries[0][1]
                 and urllib.parse.unquote(urllib.parse.urlsplit(entries[0][0]).path).rstrip('/') == expected,
                 'new-phone-folder-response-mismatch')
    return True


def check(directory, use_sudo=False, factory=None, group_folder=t09.group_folder):
    directory, original, plan, cfg = load_plan(directory)
    with baseline_guard(plan, cfg) as db:
        selected = copy.deepcopy(original); selected['config'] = cfg
        client = factory(selected) if factory else credential.worker_client(selected, use_sudo, credential.source_path())
        prep.require(client.uid == original['worker_uid'], 'worker-ocs-identity-mismatch')
        baseline = engine.state(db)
        prep.require(prep.json_bytes(client.snapshot()) == prep.json_bytes(baseline), 'cloud-snapshot-database-mismatch')
        visible = client.dav.list_devices()
        allowed = set(plan['existing_owners']) | set(plan['proposed_phone'])
        prep.require(len(visible) == len(set(visible)) and set(visible) <= allowed, 'unknown-visible-device-inbox')
        pending = sum(len(client.dav.list_operations(d)) for d in visible)
        prep.require(pending == 0, 'cloud-inbox-not-empty-do-not-reset')
        device = next(iter(plan['proposed_phone']))
        folders = {area: folder_present(client.dav, area, device) for area in ('inbox', 'receipts')}
        prep.require((device in visible) == folders['inbox'], 'new-inbox-listing-inconsistent')
        number = group_folder(client)
        prep.require(type(number) is int and 0 < number < 2**31, 'verified-groupfolder-id-required')
        prep.require(prep.json_bytes(client.snapshot()) == prep.json_bytes(baseline), 'cloud-changed-during-single-check')
        prep.require(set(client.dav.list_devices()) == set(visible), 'inbox-folders-changed-during-single-check')
        result = dict(test='ap12-single-device-cloud-check', passed=True,
                      state_version=baseline['state_version'], existing_device_bindings=len(plan['existing_owners']),
                      cloud_snapshot_matches=True, visible_inbox_devices=len(visible), cloud_inbox_operations=0,
                      new_inbox_visible=folders['inbox'], new_receipts_visible=folders['receipts'],
                      new_folders_ready=all(folders.values()), verified_groupfolder_id=number,
                      verification_scope='worker-read-only-snapshot-and-folder-visibility',
                      phone_acl_verified=False, negative_http_write_probes_performed=False,
                      cloud_writes=0, old_service_changed=False, deployment_performed=False, app_write_ready=False)
        with probe.Ledger(directory / 'cloud-check') as record:
            record.save(dict(plan_binding=prep.digest(prep.json_bytes(plan)),
                             checker_code_hash=prep.digest(Path(__file__).read_bytes()), result=result))
        return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', default='~/.local/state/korbiva/ap12-s10-preparation-01')
    p.add_argument('--use-sudo', action='store_true')
    args = p.parse_args(argv)
    try:
        result = check(args.plan, args.use_sudo)
    except (Exception, KeyboardInterrupt) as exc:
        result = dict(test='ap12-single-device-cloud-check', passed=False,
                      error_code=str(exc) if isinstance(exc, (prep.PreparationError, probe.ProbeError)) else type(exc).__name__,
                      cloud_writes=0, phone_acl_verified=False, deployment_performed=False, app_write_ready=False)
        if isinstance(exc, prep.PreparationError): result.update(exc.details)
        if isinstance(exc, probe.DiagnosticFailure): result.update(failed_stage=exc.stage, error_code=exc.error_code)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
