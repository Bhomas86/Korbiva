import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from tools import ap12_worker_session as session
from tools.nextcloud_worker_inbox_probe import Ledger


class TerminalSessionTests(unittest.TestCase):
    def test_empty_proc_cmdline_is_not_a_valid_identity(self):
        original = Path.read_bytes
        target = Path('/proc') / str(os.getpid()) / 'cmdline'
        with patch.object(Path, 'read_bytes', lambda path: b'' if path == target else original(path)):
            self.assertIsNone(session.identity(os.getpid()))

    def test_start_waits_for_identity_before_saving_record(self):
        original = session.identity
        calls = []
        def transient(pid):
            calls.append(pid)
            return None if len(calls) == 1 else original(pid)
        with patch.object(session, 'identity', transient):
            result = self.start()
        self.assertGreaterEqual(len(calls), 2)
        self.assertTrue(result['worker_ready'])
        os.kill(result['pid'], signal.SIGHUP)
        current = session.status(self.directory)
        self.assertTrue(current['running']); self.assertTrue(current['worker_ready'])
        self.assertTrue(session.stop(self.directory)['stop_requested'])

    def test_unavailable_start_identity_leaves_no_untracked_child(self):
        before = set(session._CHILDREN)
        with patch.object(session, 'identity', return_value=None):
            result = self.start(wait_ready=.02)
        self.assertFalse(result['started'])
        self.assertEqual(result['reason'], 'worker-identity-unavailable-see-private-log')
        self.assertEqual(before, set(session._CHILDREN))
        self.assertFalse((self.directory / 'run.json').exists())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name) / 'private-session'
        self.children = []
        self.command = [sys.executable, '-u', '-c',
                        "import signal,time; assert signal.getsignal(signal.SIGHUP)==signal.SIG_IGN; "
                        "print('KORBIVA version=123 neu=1 abgelehnt=0 wiederholt=0 Lücken=0 bereinigt=1',flush=True); time.sleep(60)"]

    def start(self, **kwargs):
        result = session.start(self.directory, kwargs.pop('command', self.command), self.temp.name,
                               wait_ready=kwargs.pop('wait_ready', 1), **kwargs)
        if result.get('started'):
            self.children.append(result['pid'])
        return result

    def tearDown(self):
        for pid in self.children:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                session._CHILDREN.pop(pid).wait(timeout=5)
            except (ChildProcessError, KeyError):
                pass
        self.temp.cleanup()

    def test_hangup_does_not_kill_test_worker_and_stop_targets_exact_child(self):
        result = self.start()
        self.assertTrue(result['worker_ready'])
        self.assertEqual(result['first_cycle']['version'], 123)
        os.kill(result['pid'], signal.SIGHUP)
        time.sleep(.05)
        self.assertTrue(session.status(self.directory)['running'])
        self.assertEqual(stat.S_IMODE((self.directory / 'worker.log').stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.directory / 'run.json').stat().st_mode), 0o600)
        self.assertTrue(session.stop(self.directory)['stop_requested'])
        self.assertFalse(result['boot_autostart_configured'])
        self.assertFalse(result['old_service_changed'])

    def test_second_start_keeps_same_managed_worker(self):
        first = self.start(); second = self.start()
        self.assertEqual(first['pid'], second['pid'])
        self.assertTrue(second['already_running']); self.assertFalse(second['started'])

    def test_existing_foreground_worker_is_not_replaced_or_stopped(self):
        result = self.start(find_existing=lambda: os.getpid())
        self.assertTrue(result['already_running']); self.assertFalse(result['detached'])
        self.assertFalse((self.directory / 'worker.log').exists())
        self.assertFalse(session.stop(self.directory)['stop_requested'])

    def test_pid_reuse_or_changed_command_is_never_signaled(self):
        value = session.identity(os.getpid())
        value.update(schema=1, command_sha256='0' * 64)
        with Ledger(self.directory) as ledger:
            ledger.save(value)
        self.assertFalse(session.status(self.directory)['running'])
        self.assertFalse(session.stop(self.directory)['stop_requested'])

    def test_log_symlink_is_refused_without_touching_target(self):
        self.directory.mkdir(mode=0o700)
        target = Path(self.temp.name) / 'unchanged'
        target.write_text('preserve')
        (self.directory / 'worker.log').symlink_to(target)
        with self.assertRaises(OSError):
            self.start()
        self.assertEqual(target.read_text(), 'preserve')

    def test_status_does_not_create_files_or_directories(self):
        self.assertFalse(session.status(self.directory)['running'])
        self.assertFalse(self.directory.exists())

    def test_previous_ready_line_does_not_confirm_new_startup(self):
        self.directory.mkdir(mode=0o700)
        log = self.directory / 'worker.log'
        log.write_text('KORBIVA version=999 neu=0 abgelehnt=0 wiederholt=0 Lücken=0 bereinigt=0\n')
        result = self.start(command=[sys.executable, '-c', 'import time; time.sleep(60)'], wait_ready=.1)
        self.assertFalse(result['worker_ready']); self.assertTrue(result['started'])
        self.assertIn('version=999', log.read_text())

    def test_read_only_status_confirms_slow_preflight_without_restarting(self):
        command = [sys.executable, '-u', '-c', "import time; time.sleep(.2); "
                   "print('KORBIVA version=124 neu=0 abgelehnt=0 wiederholt=0 Lücken=0 bereinigt=0',flush=True); time.sleep(60)"]
        started = self.start(command=command, wait_ready=.01)
        self.assertFalse(started['worker_ready'])
        self.assertFalse(session.status(self.directory)['worker_ready'])
        deadline = time.monotonic() + 3
        while not session.status(self.directory)['worker_ready'] and time.monotonic() < deadline:
            time.sleep(.02)
        current = session.status(self.directory)
        self.assertTrue(current['worker_ready']); self.assertEqual(started['pid'], current['pid'])
        self.assertEqual(current['first_cycle']['version'], 124)
        self.assertFalse(current['app_write_ready'])

    def test_process_detection_is_bound_to_exact_checkout_script(self):
        script = Path(self.temp.name) / 'ap12_single_device_worker.py'
        script.write_text('import time; time.sleep(60)')
        child = subprocess.Popen([sys.executable, str(script), 'run', '--enable-writes'])
        session._CHILDREN[child.pid] = child
        self.children.append(child.pid)
        self.assertEqual(session.existing_worker(script), child.pid)
        self.assertIsNone(session.existing_worker(Path(self.temp.name) / 'other-checkout' / script.name))
