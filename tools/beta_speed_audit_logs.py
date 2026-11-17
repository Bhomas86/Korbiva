#!/usr/bin/env python3
"""Bounded access-log reader; outputs aggregate labels only, never original lines."""
from collections import Counter
import glob
import json
from pathlib import Path
import re
import stat
import sys


def inspect(folder, paths=None):
    if not re.fullmatch(r'Tempo-Test-[a-f0-9]{32}', folder):
        raise ValueError('invalid-laboratory-folder')
    paths = paths if paths is not None else sorted(set(glob.glob('/var/log/apache2/*access*.log') + glob.glob('/var/log/nginx/*access*.log')))
    counts = Counter(); scanned = 0; unavailable = 0
    for name in paths[:8]:
        try:
            # Avoid symlinks/devices/FIFOs; only conventional current regular logs.
            path = Path(name)
            if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode):
                continue
            with path.open('rb') as f:
                scanned += 1
                f.seek(0, 2); f.seek(max(0, f.tell() - 4*1024*1024))
                for raw in f:
                    line = raw.decode('utf-8', errors='replace')
                    m = re.search(r'"(GET|PUT|POST|DELETE|PROPFIND|MKCOL) ([^"\r\n]+)"\s+(\d{3})', line)
                    if not m:
                        continue
                    method, target, status = m.groups()
                    # Exact segment, not a substring belonging to a similarly named lab.
                    if not re.search(r'(?:/|%2[fF])' + re.escape(folder) + r'(?:/|%2[fF]|\s|\?)', target):
                        continue
                    role = next((x for x in ('state/current.json', 'receipts/', 'inbox/', 'benchmark-control.json', 'benchmark-stats.json', 'benchmark.json') if x in target), 'lab-other')
                    counts[f'{method} {role} HTTP {status}'] += 1
        except OSError:
            unavailable += 1
    return dict(scanned_files=scanned, unavailable_files=unavailable, responses=dict(counts),
                window='last-4MiB-of-at-most-8-current-log-files', identity_scope='combined-worker-and-phone-not-separated',
                lock_duration_verified=False)


if __name__ == '__main__':
    try:
        print(json.dumps(inspect(sys.argv[1])))
    except Exception:
        print(json.dumps(dict(error='access-log-inspection-unavailable')))
        raise SystemExit(2)
