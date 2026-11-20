import argparse
import contextlib
import io
import json
from pathlib import Path
import subprocess
import shutil
import tempfile
import unittest
from unittest.mock import patch
from tools import ap15_deploy as deploy


class DeployTests(unittest.TestCase):
    def test_release_comes_from_exact_commit_and_excludes_worktree_secrets(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'worker').mkdir();(root/'tools').mkdir();(root/'deploy/ap15').mkdir(parents=True)
            files={'worker/deployment.json':json.dumps(deploy.COMPATIBILITY),'worker/managed_runner.py':'# worker','tools/ap15_enrollment_service.py':'# enroll',**{'deploy/ap15/'+name+'.in':'# unit' for name in deploy.UNITS}}
            for name,raw in files.items():(root/name).write_text(raw)
            def git(*args):return subprocess.check_output(['git','-C',d,*args],stderr=subprocess.DEVNULL).decode().strip()
            git('init');git('add','.');git('-c','user.name=Synthetic','-c','user.email=test@example.invalid','commit','-m','Synthetic release')
            revision=git('rev-parse','HEAD')
            (root/'worker/private-password').write_text('DO-NOT-PACKAGE')
            (root/'worker/managed_runner.py').write_text('uncommitted')
            packaged=deploy.source_archive(root,revision)
            self.assertEqual(packaged['worker/managed_runner.py'],b'# worker')
            self.assertNotIn('worker/private-password',packaged)
            with self.assertRaises(deploy.DeployError):deploy.source_archive(root,'HEAD')
            (root/'worker/deployment.json').write_text('{"storage_contract":2}');git('add','.');git('-c','user.name=Synthetic','-c','user.email=test@example.invalid','commit','-m','Incompatible')
            with self.assertRaises(deploy.DeployError):deploy.source_archive(root,git('rev-parse','HEAD'))

    def test_untrusted_paths_and_unexpanded_service_substitutes_rejected(self):
        for value in ('relative','/tmp/../etc','/tmp/x%h','/tmp/a b','/tmp/a\nExecStart=x'):
            with self.subTest(value=value),self.assertRaises(deploy.DeployError):deploy.safe_path(value)
        with self.assertRaises(deploy.DeployError):deploy.render(b'@MISSING@',{})
        with self.assertRaises(deploy.DeployError):deploy.render(b'@PATH@',{'PATH':'/tmp/x%h'})
        with tempfile.TemporaryDirectory() as d:
            link=Path(d)/'alias';link.symlink_to('/tmp')
            with self.assertRaises(deploy.DeployError):deploy.safe_path(str(link/'file'))

    def fixture(self,d):
        root=Path(d)
        args=argparse.Namespace(root=root/'code',etc=root/'etc',state=root/'state',units=root/'units',revision='b'*40)
        for p in (args.etc,args.state,args.units,args.root/'releases'):p.mkdir(parents=True)
        old='a'*40;oldrelease=args.root/'releases'/old
        oldtemplates=oldrelease/'deploy/ap15';oldtemplates.mkdir(parents=True)
        values={'RELEASE_DIR':str(oldrelease),'VERSION':old}
        for unit in deploy.UNITS:
            template=b'WorkingDirectory=@RELEASE_DIR@\nVersion=@VERSION@\n'
            (oldtemplates/(unit+'.in')).write_bytes(template)
            (args.units/unit).write_text(deploy.render(template,values))
        manifest=dict(schema=1,revision=old,compatibility=deploy.COMPATIBILITY,phase='active',values=values)
        (args.etc/'install.json').write_text(json.dumps(manifest));(args.state/'worker.sqlite3').write_bytes(b'SYNTHETIC-DATABASE')
        (args.etc/'nextcloud-password').write_bytes(b'PRIVATE')
        new=args.root/'releases'/args.revision;new.mkdir()
        files={'deploy/ap15/'+unit+'.in':b'WorkingDirectory=@RELEASE_DIR@\nVersion=@VERSION@\n' for unit in deploy.UNITS}
        return args,files,new,manifest

    def test_update_failure_restores_compatible_code_and_preserves_database_and_secret(self):
        with tempfile.TemporaryDirectory() as d,patch.object(deploy.os,'fchown'),patch.object(deploy,'protected_file',return_value=True),patch('builtins.input',return_value='ja'),contextlib.redirect_stdout(io.StringIO()):
            args,files,new,manifest=self.fixture(d);calls=[]
            with patch.object(deploy,'prepare_release',return_value=new),patch.object(deploy,'systemctl',side_effect=lambda *x:calls.append(x)),patch.object(deploy,'wait_ready',side_effect=[deploy.DeployError('not-ready'),None]):
                with self.assertRaisesRegex(deploy.DeployError,'vorheriger kompatibler Code'):deploy.update(args,files)
            self.assertEqual(json.loads((args.etc/'install.json').read_text()),manifest)
            self.assertEqual((args.root/'current').resolve(),args.root/'releases'/manifest['revision'])
            self.assertEqual((args.state/'worker.sqlite3').read_bytes(),b'SYNTHETIC-DATABASE')
            self.assertEqual((args.etc/'nextcloud-password').read_bytes(),b'PRIVATE')
            self.assertFalse((args.etc/'update-pending.json').exists())
            self.assertTrue(all(set(c[1:])<=set(deploy.UNITS) for c in calls if c[0] in ('stop','start','reset-failed')))

    def test_success_only_commits_after_health_and_changed_service_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d,patch.object(deploy.os,'fchown'),patch.object(deploy,'protected_file',return_value=True),patch('builtins.input',return_value='ja'),contextlib.redirect_stdout(io.StringIO()):
            args,files,new,manifest=self.fixture(d)
            def health(*_):self.assertEqual(json.loads((args.etc/'install.json').read_text())['revision'],manifest['revision'])
            with patch.object(deploy,'prepare_release',return_value=new),patch.object(deploy,'systemctl'),patch.object(deploy,'wait_ready',side_effect=health):deploy.update(args,files)
            self.assertEqual(json.loads((args.etc/'install.json').read_text())['revision'],args.revision)
        with tempfile.TemporaryDirectory() as d,patch.object(deploy,'protected_file',return_value=True):
            args,files,new,_=self.fixture(d);(args.units/deploy.UNITS[0]).write_text('changed')
            with patch.object(deploy,'systemctl') as service,self.assertRaises(deploy.DeployError):deploy.update(args,files)
            service.assert_not_called()

    def test_install_decline_has_no_local_or_cloud_writes(self):
        with tempfile.TemporaryDirectory() as d,contextlib.redirect_stdout(io.StringIO()):
            root=Path(d)
            args=argparse.Namespace(etc=root/'etc',units=root/'units',nextcloud_root='/synthetic')
            calls=[]
            def api(action,value):
                calls.append(action)
                return {'data_directory':'/srv/nextcloud-data'} if action=='installation_info' else {'authorized':True}
            with patch.object(deploy,'check_server',return_value='https://example.invalid'),patch.object(deploy,'NativeAdapter',return_value=api),patch.object(deploy,'authenticate'),patch.object(deploy.getpass,'getpass',return_value='PRIVATE'),patch('builtins.input',side_effect=['https://example.invalid','members','writer','operator','Shared','nein']),patch.object(deploy,'command') as command:
                deploy.install(args,{})
                self.assertEqual(calls,['accounts','installation_info']);command.assert_not_called()
                self.assertEqual(list(root.iterdir()),[])

    def test_install_and_resume_connect_both_services_without_resetting_state(self):
        import tomllib
        import types
        from tools.tests.test_ap15_provision import Fake
        with tempfile.TemporaryDirectory() as d,contextlib.redirect_stdout(io.StringIO()) as out:
            root=Path(d);args=argparse.Namespace(root=root/'code',etc=root/'etc',state=root/'state',admin=root/'admin',registry=root/'registry',units=root/'units',revision='b'*40,nextcloud_root='/synthetic',journal_directory=None)
            args.units.mkdir()
            release=root/'seed-release';templates=release/'deploy/ap15';templates.mkdir(parents=True)
            for unit in deploy.UNITS:(templates/(unit+'.in')).write_text('Version=@VERSION@\nWorkingDirectory=@RELEASE_DIR@\n')
            base=Fake()
            def native(action,value):
                if action=='installation_info':return {'data_directory':'/srv/synthetic-data'}
                return base(action,value)
            account=types.SimpleNamespace(pw_uid=1234,pw_gid=1234,pw_shell='/usr/sbin/nologin',pw_dir=str(args.state))
            # The package path remains fixed by the revision in a real install.
            destination=args.root/'releases'/args.revision
            def prepare(*_):
                destination.mkdir(parents=True,exist_ok=True)
                shutil.copytree(release/'deploy',destination/'deploy',dirs_exist_ok=True)
                return destination
            def config(path,**kwargs):
                value=tomllib.loads(path.read_text());self.assertEqual(value['worker']['poll_seconds'],1)
                self.assertFalse(value['safety']['test_only']);self.assertTrue(kwargs['managed'])
                self.assertNotIn('PRIVATE',path.read_text());return value
            calls=[]
            def service(*parts):
                calls.append(parts)
                if parts==('start',deploy.UNITS[0]):(args.registry/'devices.json').write_text('{}')
            contexts=[patch.object(deploy,'check_server',return_value='https://example.invalid'),patch.object(deploy,'NativeAdapter',return_value=native),patch.object(deploy,'authenticate'),patch.object(deploy.getpass,'getpass',return_value='PRIVATE'),patch('builtins.input',side_effect=['https://example.invalid','members','writer','operator','Shared','ja','ja']),patch.object(deploy.pwd,'getpwnam',return_value=account),patch.object(deploy.grp,'getgrgid',return_value=types.SimpleNamespace(gr_name=deploy.USER,gr_mem=[])),patch.object(deploy.os,'chown'),patch.object(deploy.os,'fchown'),patch.object(deploy,'prepare_release',side_effect=prepare),patch.object(deploy,'read_config',side_effect=config),patch.object(deploy,'systemctl',side_effect=service),patch.object(deploy,'wait_ready'),patch.object(deploy,'protected_file',return_value=True),patch('worker.partitioned_dav.PartitionedDav')]
            with contextlib.ExitStack() as stack:
                entered=[stack.enter_context(c) for c in contexts]
                entered[-1].return_value.read_state.return_value=None
                deploy.install(args,{})
                manifest=json.loads((args.etc/'install.json').read_text())
                self.assertEqual(manifest['phase'],'active');self.assertEqual(base.created,1)
                self.assertEqual((args.etc/'nextcloud-password').stat().st_mode & 0o777,0o600)
                (args.state/'worker.sqlite3').write_bytes(b'PRESERVE')
                deploy.resume(args,{})
                self.assertEqual((args.state/'worker.sqlite3').read_bytes(),b'PRESERVE')
                self.assertEqual(base.created,1)
                self.assertEqual(calls.count(('start',deploy.UNITS[0])),2)
                self.assertEqual(calls.count(('start',deploy.UNITS[1])),2)
                self.assertNotIn('PRIVATE',out.getvalue())

    def test_prepared_install_can_be_repaired_after_interruption_without_data_reset(self):
        with tempfile.TemporaryDirectory() as d,patch.object(deploy.os,'fchown'),patch.object(deploy,'protected_file',return_value=True),patch('builtins.input',return_value='ja'),contextlib.redirect_stdout(io.StringIO()):
            args,files,new,manifest=self.fixture(d);args.registry=Path(d)/'registry';args.registry.mkdir()
            (args.registry/'devices.json').write_text('{}')
            manifest['phase']='prepared';(args.etc/'install.json').write_text(json.dumps(manifest))
            (new/'deploy/ap15').mkdir(parents=True)
            for unit in deploy.UNITS:(new/'deploy/ap15'/(unit+'.in')).write_bytes(files['deploy/ap15/'+unit+'.in'])
            with patch.object(deploy,'prepare_release',return_value=new),patch.object(deploy,'systemctl'),patch.object(deploy,'wait_ready',side_effect=[deploy.DeployError('interrupted'),None]):
                with self.assertRaises(deploy.DeployError):deploy.repair(args,files)
                self.assertTrue((args.etc/'repair-pending.json').is_file())
                self.assertEqual(json.loads((args.etc/'install.json').read_text())['phase'],'prepared')
                deploy.resume(args,files)
            installed=json.loads((args.etc/'install.json').read_text())
            self.assertEqual(installed['phase'],'active');self.assertEqual(installed['revision'],args.revision)
            self.assertFalse((args.etc/'repair-pending.json').exists())
            self.assertEqual((args.state/'worker.sqlite3').read_bytes(),b'SYNTHETIC-DATABASE')
            self.assertEqual((args.etc/'nextcloud-password').read_bytes(),b'PRIVATE')

    def test_repair_refuses_active_installs_and_manually_changed_service_files(self):
        with tempfile.TemporaryDirectory() as d,patch.object(deploy,'protected_file',return_value=True):
            args,files,new,manifest=self.fixture(d)
            with patch.object(deploy,'systemctl') as service,self.assertRaisesRegex(deploy.DeployError,'Aktive Installation'):deploy.repair(args,files)
            service.assert_not_called()
            manifest['phase']='prepared';(args.etc/'install.json').write_text(json.dumps(manifest))
            (args.units/deploy.UNITS[0]).write_text('manual change')
            with patch.object(deploy,'prepare_release',return_value=new),patch.object(deploy,'systemctl') as service,self.assertRaisesRegex(deploy.DeployError,'Veränderten Dienst'):deploy.repair(args,files)
            service.assert_not_called()
