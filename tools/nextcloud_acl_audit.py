#!/usr/bin/env python3
"""T-09 first step: read DAV permission metadata, never send write methods."""
import argparse
import json
from pathlib import Path
import sys
import urllib.parse
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_parallel_lab as parallel
from tools import nextcloud_worker_inbox_probe as probe
from tools import model_lab_service_credential as credential
from worker.webdav import MAX_XML

DAV = '{DAV:}'
OC = '{http://owncloud.org/ns}'
NC = '{http://nextcloud.org/ns}'
PROPERTIES = (DAV + 'resourcetype', OC + 'permissions', NC + 'is-mount-root')
PROPFIND = (b'<?xml version="1.0" encoding="utf-8"?>'
            b'<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns" '
            b'xmlns:nc="http://nextcloud.org/ns"><d:prop><d:resourcetype/>'
            b'<oc:permissions/><nc:is-mount-root/></d:prop></d:propfind>')
KNOWN_FLAGS = frozenset('SRMGDNVWCK')
RIGHTS = ('read', 'update', 'create_files', 'create_folders', 'delete', 'share', 'rename', 'move')
require = labtool.require


def metadata(raw, expected_path, folder):
    """Strict Depth:0 parser; a missing property is unknown, never an empty grant."""
    require(isinstance(raw, bytes) and len(raw) <= MAX_XML, 'acl-xml-too-large-or-invalid')
    require(b'<!DOCTYPE' not in raw.upper() and b'<!ENTITY' not in raw.upper(), 'acl-xml-declaration-forbidden')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise probe.ProbeError('acl-xml-invalid') from None
    require(root.tag == DAV + 'multistatus', 'acl-xml-not-multistatus')
    responses = root.findall(DAV + 'response')
    require(len(responses) == 1, 'acl-depth-zero-not-single-response')
    response = responses[0]
    hrefs = response.findall(DAV + 'href')
    require(len(hrefs) == 1 and isinstance(hrefs[0].text, str), 'acl-href-missing-or-duplicate')
    href = urllib.parse.urlsplit(hrefs[0].text)
    require(hrefs[0].text.startswith('/') and not href.netloc and not href.query and not href.fragment
            and urllib.parse.unquote(href.path).rstrip('/') == expected_path.rstrip('/'), 'acl-href-mismatch')
    found = {}
    seen = set()
    for propstat in response.findall(DAV + 'propstat'):
        statuses = propstat.findall(DAV + 'status')
        props = propstat.findall(DAV + 'prop')
        require(len(statuses) == 1 and len(props) == 1, 'acl-propstat-invalid')
        status = (statuses[0].text or '').split()
        require(len(status) >= 2 and status[0].startswith('HTTP/') and status[1].isdigit(), 'acl-propstat-status-invalid')
        for prop in props[0]:
            if prop.tag not in PROPERTIES:
                continue
            require(prop.tag not in seen, 'acl-property-duplicate')
            seen.add(prop.tag)
            if status[1] == '200':
                found[prop.tag] = prop
    rt = found.get(DAV + 'resourcetype')
    require(rt is not None and (rt.find(DAV + 'collection') is not None) == folder, 'acl-resource-type-mismatch')
    permission = found.get(OC + 'permissions')
    if permission is None:
        raise probe.ProbeError('acl-permissions-property-unavailable')
    require(not list(permission), 'acl-permissions-property-invalid')
    flags = permission.text or ''
    require(len(flags) <= len(KNOWN_FLAGS) and len(set(flags)) == len(flags)
            and set(flags) <= KNOWN_FLAGS, 'acl-permissions-flags-unknown')
    # G=read, R=share! S and M only describe shared/mounted nodes.
    # C/K are file/folder creation; N/V are rename/move; W is file content.
    grants = dict(read='G' in flags, update=bool(set(flags) & set('NV')) if folder else 'W' in flags,
                  create_files='C' in flags, create_folders='K' in flags,
                  delete='D' in flags, share='R' in flags, rename='N' in flags, move='V' in flags)
    mount = found.get(NC + 'is-mount-root')
    mount_root = None
    if mount is not None:
        require(not list(mount) and mount.text in ('true', 'false'), 'acl-mount-property-invalid')
        mount_root = mount.text == 'true'
    return grants, mount_root


def policy(role, target):
    if target in ('lab_root',):
        # Movable mount roots can expose N/V for a local mount rename. Do not
        # infer their content update permission from these flags.
        return dict(read=True), False
    rights = {k: False for k in RIGHTS}
    if target in ('inbox', 'receipts'):
        rights['read'] = True
    elif target in ('state', 'snapshot'):
        rights['read'] = True
        if role == 'worker':
            rights.update(update=True, rename=True, move=True)
            if target == 'state':
                rights.update(create_files=True, create_folders=True)
    else:
        is_inbox = target.startswith('inbox_')
        owner = target.split('_')[1]
        if role == 'worker':
            rights['read'] = True
            if is_inbox:
                rights['delete'] = True
            elif not target.endswith('_file'):
                rights.update(create_files=True, create_folders=True)
        elif role == owner:
            rights['read'] = True
            if is_inbox:
                rights.update(create_files=True, create_folders=True)
        elif role == 'A':
            # Existing documented trusted ACL-administrator exception: read
            # visibility only, never grant foreign writes or share by default.
            rights['read'] = True
    hidden_expected = role == 'B' and target in ('inbox_A', 'receipts_A', 'receipt_A_file')
    return rights, hidden_expected


def targets(lab, state):
    a, b = lab['config']['worker']['devices']
    rows = [('lab_root', (), True), ('inbox', ('inbox',), True), ('receipts', ('receipts',), True),
            ('state', ('state',), True), ('snapshot', ('state', 'current.json'), False),
            ('inbox_A', ('inbox', a), True), ('inbox_B', ('inbox', b), True),
            ('receipts_A', ('receipts', a), True), ('receipts_B', ('receipts', b), True)]
    for role, device in zip(('A', 'B'), (a, b)):
        operation = parallel.ident(lab, 'product_units-operation-' + role)
        sequence = state['processed_sequences'][device]
        rows.append(('receipt_' + role + '_file',
                     ('receipts', device, probe.operation_filename(sequence, operation)), False))
    return rows


def inspect(client, role, target, parts, folder):
    expected, hidden = policy(role, target)
    result = dict(account=role, target=target, passed=False, permissions_verified=False)
    try:
        status, body, _ = client.dav._req('PROPFIND', parts, PROPFIND, {'Depth': '0'}, max_response=MAX_XML)
        result['http_status'] = status
        if hidden and status in (403, 404):
            result.update(passed=True, visibility_denied=True, effective_permissions_unknown=True,
                          note='Hidden resource: create/update/delete/share denial needs operator ACL evidence')
            return result
        if status != 207:
            result['error_code'] = 'acl-propfind-not-successful'
            return result
        expected_path = urllib.parse.unquote(urllib.parse.urlsplit(client.dav._url(*parts)).path)
        grants, mount_root = metadata(body, expected_path, folder)
        if mount_root is True and folder:
            grants['update'] = None
            result['mount_root_content_update_unknown'] = True
        result.update(observed_rights=[k for k, v in grants.items() if v is True], permissions_verified=True)
        mismatches = [right for right, value in expected.items() if grants[right] != value]
        # N/V on a movable mount root are not sufficient to infer inherited
        # content-update rights. The lab root only has a visibility expectation.
        if target != 'lab_root' and folder and mount_root is True:
            result['error_code'] = 'acl-unexpected-mount-root-needs-review'
            return result
        result['passed'] = not mismatches
        if mismatches:
            result.update(mismatched_rights=mismatches,
                          expected_rights=[k for k, v in expected.items() if v])
        if role == 'A' and target in ('inbox_B', 'receipts_B', 'receipt_B_file'):
            result['trusted_acl_admin_read_exception'] = True
    except Exception as error:
        result['error_code'] = str(error) if isinstance(error, probe.ProbeError) else type(error).__name__
    return result


def completed_parallel(lab, clients, original, record):
    parallel.predecessor_ready(lab, original)
    require(record is not None and record.get('binding') == parallel.binding(lab, clients, original),
            'acl-parallel-record-binding-mismatch')
    require(record.get('index') == len(parallel.STEPS) and record.get('pending') is None
            and [x['stage'] for x in record['stages']] == list(parallel.STEPS)
            and all(x.get('initial_request_intervals_overlap') is True
                    and x.get('business_outcome_verified') is True
                    and x.get('byte_identical_receipts_on_replay') is True for x in record['stages']),
            'acl-requires-passed-parallel-lab')


def audit(lab, clients, worker, original, record):
    require(lab['verified'] and lab['started'], 'acl-requires-started-lab')
    devices = lab['config']['worker']['devices']
    require([c.uid for c in clients] == [lab['config']['worker']['device_owners'][d] for d in devices]
            and worker.uid == lab['worker_uid'] and len({c.uid for c in [*clients, worker]}) == 3,
            'acl-three-expected-identities-required')
    completed_parallel(lab, clients, original, record)
    everyone = [*clients, worker]
    states = [c.snapshot() for c in everyone]
    for state in states:
        probe.validate_snapshot(state)
        require(probe.digest(state) == record['last_hash'], 'acl-state-changed-outside-test')
    checks = [inspect(client, role, name, parts, folder)
              for client, role in zip(everyone, ('A', 'B', 'worker'))
              for name, parts, folder in targets(lab, states[0])]
    for client in everyone:
        require(probe.digest(client.snapshot()) == record['last_hash'], 'acl-state-changed-during-audit')
    unknown = sum(c.get('effective_permissions_unknown', False) for c in checks)
    return dict(test='korbiva-model-lab-acl-readonly', passed=all(c['passed'] for c in checks),
                three_distinct_uids=True, checks=checks, hidden_resources_unverified=unknown,
                visible_metadata_matches=all(c['passed'] and c['permissions_verified']
                                             for c in checks if not c.get('visibility_denied')),
                permissions_matrix_complete=unknown == 0 and all(c['permissions_verified'] for c in checks),
                negative_http_write_probes_performed=False, t09_complete=False,
                verification_scope='DAV-permission-metadata-and-read-visibility',
                nextcloud_writes_performed=False, cloud_state_preserved=True,
                client_records_changed=False, app_write_ready=False, old_service_actions=[], client_deletes=0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lab', default=labtool.DEFAULT_LAB)
    parser.add_argument('--use-sudo', action='store_true', help='Nur vorhandenes Dienst-Credential geschützt lesen')
    parser.add_argument('--password-file-a'); parser.add_argument('--password-file-b')
    args = parser.parse_args(argv)
    try:
        directory = Path(args.lab).expanduser()
        require(not directory.is_symlink(), 'lab-directory-symlink')
        directory = directory.resolve()
        lab = labtool.read_lab(directory)
        require(lab['verified'] and lab['started'], 'acl-requires-started-lab')
        require((directory / 'client' / 'run.json').is_file()
                and (directory / 'parallel' / 'run.json').is_file(), 'acl-requires-existing-completed-records')
        # Read both immutable completed records while excluding either testclient.
        # The worker's root-manifest lock is intentionally not acquired.
        with probe.Ledger(directory / 'client') as prior, parallel.ParallelLedger(directory / 'parallel') as store:
            original, record = prior.load(), store.load()
            parallel.predecessor_ready(lab, original)
            path = probe.diagnosed('worker.discover_existing_credential', credential.source_path)
            worker = credential.worker_client(lab, args.use_sudo, path)
            clients = [labtool.authenticate(lab, role, path) for role, path in
                       [('A', args.password_file_a), ('B', args.password_file_b)]]
            result = audit(lab, clients, worker, original, record)
    except (Exception, KeyboardInterrupt) as error:
        result = dict(test='korbiva-model-lab-acl-readonly', passed=False,
                      error_code=str(error) if isinstance(error, probe.ProbeError) else type(error).__name__,
                      nextcloud_writes_performed=False, negative_http_write_probes_performed=False,
                      t09_complete=False, app_write_ready=False, old_service_actions=[], client_deletes=0)
        if isinstance(error, probe.DiagnosticFailure):
            result.update(error_code=error.error_code, failed_stage=error.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
