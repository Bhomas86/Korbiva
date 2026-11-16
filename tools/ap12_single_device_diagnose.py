#!/usr/bin/env python3
"""Read-only native inspection after an interrupted S10 provisioning attempt."""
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
from tools import ap12_single_device_provision as provisioning
from tools import model_lab_service_credential as credential
from tools import nextcloud_worker_inbox_probe as probe
from worker import engine

INSPECTION = r'''
$GLOBALS['korbiva_stage'] = 'inspect-snapshot';
$remote = json_decode($api['read_snapshot'](), false, 512, JSON_THROW_ON_ERROR);
unset($remote->generated_at);
korbivaRequire(korbivaCanonical($remote) === korbivaCanonical($input['expected_projection']),
    'native-snapshot-baseline-mismatch');
$targets = [];
foreach (['inbox', 'receipts'] as $area) {
    $GLOBALS['korbiva_stage'] = 'inspect-new-' . $area;
    $p = $area . '/' . $input['device'];
    $exists = $api['exists']($p);
    $row = ['exists' => $exists];
    if ($exists) {
        $row['is_directory'] = $api['is_dir']($p);
        if ($row['is_directory']) {
            $row['empty'] = $api['children']($p) === [];
            $row['cache_id'] = $api['id']($p);
        }
    }
    $targets[$area] = $row;
    $GLOBALS['korbiva_partial_targets'] = $targets;
}
$GLOBALS['korbiva_stage'] = 'inspect-parent-permissions';
$unsafe = 0;
foreach (['inbox', 'receipts'] as $area) {
    foreach ($input['users'] as $uid) {
        if (($api['permissions']($uid, $area) & 30) !== 0) { $unsafe++; }
    }
}
$GLOBALS['korbiva_stage'] = 'inspect-admin-directory-read';
$queue = [['', 0]]; $checked = 0; $missing = [];
while ($queue !== []) {
    [$path, $depth] = array_shift($queue);
    korbivaRequire($depth <= 12 && $checked < 512, 'admin-directory-audit-limit');
    $checked++;
    if (($api['permissions']($input['admin'], $path) & 1) !== 1) { $missing[] = $path; }
    foreach ($api['children']($path) as $child) {
        $next = $path === '' ? $child : $path . '/' . $child;
        if ($api['is_dir']($next)) { $queue[] = [$next, $depth + 1]; }
    }
}
$GLOBALS['korbiva_stage'] = 'inspection-complete';
return ['passed' => true, 'new_targets' => $targets, 'unsafe_parent_permission_rows' => $unsafe,
    'admin_directories_checked' => $checked, 'admin_directories_missing_read' => count($missing),
    'admin_all_directories_readable' => $missing === [],
    'private_admin_missing_paths' => $missing,
    'unrelated_acls_digest' => $api['rules_digest'](['inbox/' . $input['device'], 'receipts/' . $input['device']]),
    'cloud_writes' => 0];
'''

WRAPPER = r'''
$level = ob_get_level(); ob_start();
$GLOBALS['korbiva_stage'] = 'read-input';
try {
    $raw = stream_get_contents(STDIN, 4194305);
    korbivaRequire(strlen($raw) <= 4194304, 'native-input-too-large');
    $object = json_decode($raw, false, 512, JSON_THROW_ON_ERROR);
    $input = json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
    $input['expected_projection'] = $object->expected_projection;
    $result = korbivaNative($input);
} catch (Throwable $error) {
    $trace = [];
    foreach (array_slice($error->getTrace(), 0, 8) as $frame) {
        $trace[] = ($frame['class'] ?? '') . ($frame['type'] ?? '') . ($frame['function'] ?? '');
    }
    // Do not emit getMessage(), source paths, arguments, account values or URLs.
    $result = ['passed' => false, 'error_class' => get_class($error),
        'failed_stage' => $GLOBALS['korbiva_stage'], 'native_line' => $error->getLine(),
        'call_functions' => $trace, 'cloud_writes' => 0,
        'partial_new_targets' => $GLOBALS['korbiva_partial_targets'] ?? []];
    if ($error instanceof TypeError && preg_match(
        '/must be of type ([A-Za-z0-9_\\\\|?]+), ([A-Za-z0-9_\\\\]+) (?:given|returned)/',
        $error->getMessage(), $types)) {
        $result['expected_type'] = $types[1]; $result['actual_type'] = $types[2];
    }
}
while (ob_get_level() > $level) { ob_end_clean(); }
echo json_encode($result, JSON_THROW_ON_ERROR);
exit($result['passed'] ? 0 : 2);
'''


def native_source():
    core = (REPO / provisioning.NATIVE_FILES[0]).read_text()
    adapter = (REPO / provisioning.NATIVE_FILES[1]).read_text()
    anchor = 'return korbivaProvision($input, $api);'
    prep.require(adapter.count(anchor) == 1, 'native-inspection-anchor-changed')
    adapter = adapter.replace(anchor, INSPECTION)
    stages = {
        "define('OC_CONSOLE', true);": 'bootstrap',
        "\\OC_App::loadApps(['filesystem']);": 'load-filesystem-apps',
        "korbivaRequire(Server::get(IConfig::class)": 'check-groupfolders-version',
        '$manager = Server::get(FolderManager::class);': 'get-folder-manager',
        "$folder = $manager->getFolder($input['folder_id']);": 'get-verified-folder',
        '$users = Server::get(IUserManager::class);': 'check-known-accounts',
        '$mount = Server::get(MountProvider::class)->getMount(': 'create-operator-mount',
        '$storage = $mount->getStorage();': 'get-native-storage',
        '$ruleManager = Server::get(RuleManager::class);': 'get-rule-manager',
        '$aclFactory = Server::get(ACLManagerFactory::class);': 'get-acl-manager-factory',
        "$input['groups'] = [];": 'read-folder-memberships',
        '$rootPath = $folder->rootCacheEntry->getPath();': 'read-root-cache-path',
    }
    for text, stage in stages.items():
        prep.require(adapter.count(text) == 1, 'native-inspection-stage-anchor-changed')
        adapter = adapter.replace(text, "$GLOBALS['korbiva_stage'] = '" + stage + "';\n    " + text)
    # Definitions of write callbacks exist in the adapter, but inspection calls only read callbacks.
    sources = [s.replace('<?php', '', 1).replace('declare(strict_types=1);', '', 1) for s in (core, adapter)]
    return 'declare(strict_types=1);\n' + '\n'.join(sources) + WRAPPER


def call_native(payload, runner=subprocess.run):
    result = runner(['sudo', '-n', '-u', 'www-data', '--', '/usr/bin/php', '-r', native_source()],
                    input=prep.json_bytes(payload), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=120, check=False)
    prep.require(len(result.stdout) <= 65536, 'native-inspection-output-too-large')
    try: record = probe.strict(result.stdout)
    except (ValueError, UnicodeError): raise prep.PreparationError('native-inspection-not-json') from None
    prep.require(isinstance(record, dict) and type(record.get('passed')) is bool
                 and record.get('cloud_writes') == 0, 'invalid-native-inspection-result')
    return record


def diagnose(directory, use_sudo=False, factory=None, native=None, remote_check=None):
    directory, original, plan, cfg = cloud.load_plan(directory)
    _, prior = prep.private_json(directory / 'provision/run.json')
    prep.require(prior.get('phase') in ('calling-native', 'provisioned', 'verified'), 'existing-provision-record-required')
    _, cloud_record = prep.private_json(directory / 'cloud-check/run.json')
    prep.require(cloud_record.get('plan_binding') == prep.digest(prep.json_bytes(plan))
                 and cloud_record.get('result', {}).get('passed') is True,
                 'bound-cloud-report-required')
    folder_id = cloud_record['result']['verified_groupfolder_id']
    owner, worker, admin, users = provisioning.expected_accounts(original, plan)
    with cloud.baseline_guard(plan, cfg) as db:
        selected = copy.deepcopy(original); selected['config'] = cfg
        client = factory(selected) if factory else credential.worker_client(selected, use_sudo, credential.source_path())
        prep.require(client.uid == worker, 'worker-ocs-identity-mismatch')
        baseline = engine.state(db)
        validate = remote_check or provisioning.verify_remote
        validate(client, plan, baseline, folder_id)
        payload = dict(apply=False, folder_id=folder_id, mount=cfg['nextcloud']['mount'],
                       device=next(iter(plan['proposed_phone'])), owner=owner, worker=worker, admin=admin,
                       users=users, expected_projection=baseline, completed_ids={})
        detail = (native or call_native)(payload)
        validate(client, plan, baseline, folder_id)
        result = dict(test='ap12-single-device-native-diagnosis', **detail,
                      prior_provision_phase=prior['phase'], state_version=baseline['state_version'],
                      original_database_changed=False, old_service_changed=False,
                      phone_acl_verified=False, deployment_performed=False, app_write_ready=False)
        with probe.Ledger(directory / 'provision-inspection') as record:
            record.save(dict(plan_binding=prep.digest(prep.json_bytes(plan)), prior_record=prior, result=result))
        public = copy.deepcopy(result)
        public.pop('private_admin_missing_paths', None)
        return public


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', default='~/.local/state/korbiva/ap12-s10-preparation-01')
    p.add_argument('--use-sudo', action='store_true')
    args = p.parse_args(argv)
    try: result = diagnose(args.plan, args.use_sudo)
    except (Exception, KeyboardInterrupt) as exc:
        result = dict(test='ap12-single-device-native-diagnosis', passed=False,
                      error_code=str(exc) if isinstance(exc, (prep.PreparationError, probe.ProbeError)) else type(exc).__name__,
                      cloud_writes=0, deployment_performed=False, app_write_ready=False)
        if isinstance(exc, probe.DiagnosticFailure): result.update(failed_stage=exc.stage, error_code=exc.error_code)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__': raise SystemExit(main())
