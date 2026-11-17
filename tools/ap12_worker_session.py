#!/usr/bin/env python3
"""Keep the existing bound S10 test worker across an SSH hangup, with private logs.

No boot autostart, new service, credentials, worker source changes or auto-restarts.
Start in the same terminal as sudo -v; retain it until worker_ready=true.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap11_lab_prepare as prep
from tools.nextcloud_worker_inbox_probe import Ledger

DEFAULT = '~/.local/state/korbiva/ap12-s10-terminal'
_CHILDREN = {}  # Callers embedding the launcher can reap their own child handles.
CYCLE = re.compile(r'^KORBIVA version=(\d+) neu=(\d+) abgelehnt=(\d+) wiederholt=(\d+) Lücken=(\d+) bereinigt=(\d+)$', re.M)


def identity(pid):
    try:
        base = Path('/proc') / str(pid)
        fields = (base / 'stat').read_text().rsplit(')', 1)[1].split()
        if fields[0] in ('Z', 'X') or base.stat().st_uid != os.getuid():
            return None
        raw = (base / 'cmdline').read_bytes().rstrip(b'\0')
        # Linux may expose an empty cmdline briefly during exec even though
        # Popen has returned. Never bind a live session to the empty-string hash.
        if not raw:
            return None
        return dict(pid=pid, start_ticks=fields[19], command_sha256=hashlib.sha256(raw).hexdigest())
    except (OSError, IndexError, ValueError):
        return None


def running(record):
    if not record:
        return False
    if record.get('schema') != 1 or type(record.get('pid')) is not int or record['pid'] < 1:
        raise ValueError('invalid-session-record')
    actual = identity(record['pid'])
    return actual is not None and all(actual[k] == record.get(k) for k in actual)


def existing_worker(script):
    """Recognize only this script's run action, never the separate legacy service."""
    script = Path(script).resolve()
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            args = (entry / 'cmdline').read_bytes().split(b'\0')
            args = [a.decode() for a in args if a]
            if 'run' not in args or '--enable-writes' not in args:
                continue
            for arg in args[1:3]:
                if Path(arg).name != script.name:
                    continue
                candidate = Path(arg)
                if not candidate.is_absolute():
                    candidate = (entry / 'cwd').resolve() / candidate
                if candidate.resolve() == script and identity(int(entry.name)) is not None:
                    return int(entry.name)
        except (OSError, UnicodeError, ValueError):
            continue
    return None


def result(**fields):
    return dict(test='ap12-bound-worker-terminal-session', old_service_changed=False,
                boot_autostart_configured=False, auto_restart_configured=False, **fields)


def first_cycle(directory, offset):
    if type(offset) is not int or offset < 0:
        return None
    fd = os.open(Path(directory).expanduser() / 'worker.log', os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size < offset:
            raise ValueError('unsafe-or-truncated-log-file')
        stream.seek(offset)
        match = CYCLE.search(stream.read(262144).decode('utf-8', errors='replace'))
    return dict(zip(('version', 'applied', 'rejected', 'duplicates', 'gaps', 'cleaned'), map(int, match.groups()))) if match else None


def start(directory, command, cwd, *, find_existing=lambda: None, wait_ready=30):
    for pid, process in list(_CHILDREN.items()):
        if process.poll() is not None:
            del _CHILDREN[pid]
    with Ledger(directory) as ledger:
        record = ledger.load()
        if running(record):
            return result(started=False, already_running=True, detached=True, pid=record['pid'],
                          worker_ready=first_cycle(directory, record.get('log_offset')) is not None)
        found = find_existing()
        if found is not None:
            return result(started=False, already_running=True, detached=False, pid=found,
                          reason='existing-foreground-worker-kept')
        log = ledger.directory / 'worker.log'
        fd = os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                raise ValueError('unsafe-log-file')
            os.fchmod(fd, 0o600)
            offset = info.st_size
            # Inherit the controlling terminal until privileged preflight has finished,
            # so sudo -v's TTY-scoped ticket remains usable. Only HUP is ignored.
            previous = signal.signal(signal.SIGHUP, signal.SIG_IGN)
            try:
                child = subprocess.Popen(command, cwd=cwd, stdin=subprocess.DEVNULL,
                                         stdout=fd, stderr=subprocess.STDOUT, close_fds=True)
                _CHILDREN[child.pid] = child
            finally:
                signal.signal(signal.SIGHUP, previous)
        finally:
            os.close(fd)
        deadline = time.monotonic() + wait_ready
        record = identity(child.pid)
        while record is None and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
            record = identity(child.pid)
        if record is None:
            # A newly launched child without a usable identity must not remain
            # untracked. This handle owns this unreaped child, not an old PID file.
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill(); child.wait(timeout=5)
                _CHILDREN.pop(child.pid, None)
                return result(started=False, worker_ready=False, reason='worker-identity-unavailable-see-private-log')
            return result(started=False, worker_ready=False, reason='worker-exited-see-private-log')
        record['schema'] = 1
        record['log_offset'] = offset
        ledger.save(record)
        while True:
            cycle = first_cycle(directory, offset)
            if cycle:
                return result(started=True, detached=True, worker_ready=True, pid=child.pid, first_cycle=cycle,
                              log_private=True, app_write_ready=False)
            if child.poll() is not None:
                return result(started=False, worker_ready=False, reason='worker-exited-see-private-log')
            if time.monotonic() >= deadline:
                return result(started=True, detached=True, worker_ready=False, pid=child.pid,
                              reason='preflight-still-running-keep-terminal-open', log_private=True)
            time.sleep(0.05)


def status(directory):
    path = Path(directory).expanduser() / 'run.json'
    record = prep.private_json(path)[1] if path.exists() or path.is_symlink() else None
    active = running(record)
    cycle = first_cycle(directory, record.get('log_offset')) if active else None
    return result(running=active, pid=record.get('pid') if record else None,
                  worker_ready=active and cycle is not None, first_cycle=cycle, app_write_ready=False)


def stop(directory):
    with Ledger(directory) as ledger:
        record = ledger.load()
        if not running(record):
            return result(stop_requested=False, running=False)
        os.kill(record['pid'], signal.SIGTERM)
        return result(stop_requested=True, pid=record['pid'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('start', 'status', 'stop'))
    parser.add_argument('--directory', default=DEFAULT)
    parser.add_argument('--plan', default='~/.local/state/korbiva/ap12-s10-preparation-01')
    parser.add_argument('--enable-writes', action='store_true')
    parser.add_argument('--use-sudo', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.action == 'start':
            if not args.enable_writes:
                raise ValueError('explicit-enable-writes-required')
            script = REPO / 'tools/ap12_single_device_worker.py'
            command = [sys.executable, '-u', str(script), 'run', '--enable-writes', '--plan', str(Path(args.plan).expanduser())]
            if args.use_sudo:
                command.append('--use-sudo')
            value = start(args.directory, command, REPO, find_existing=lambda: existing_worker(script))
        else:
            if args.enable_writes or args.use_sudo:
                raise ValueError('start-flags-not-allowed')
            value = status(args.directory) if args.action == 'status' else stop(args.directory)
        print(json.dumps(value, indent=2))
        return 2 if value.get('started') is False and not value.get('already_running') else 0
    except Exception as exc:
        print(json.dumps(result(passed=False, error_class=type(exc).__name__,
                                error_code=str(exc) if type(exc) is ValueError else 'session-operation-failed'), indent=2))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
