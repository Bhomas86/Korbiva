#!/usr/bin/env python3
"""Check compiled JAR/APK contents, not just a hidden beta menu."""
import argparse
import json
from pathlib import Path
import zipfile

MARKERS = (b'de/korbiva/connectionbeta/bench/', b'benchmark-control.json', b'Tempo-Test-')
PILOT_MARKERS = (
    b'de/korbiva/connectionbeta/NextcloudPilotProfileKt',
    b'de/korbiva/connectionbeta/NextcloudNativeProfileKt',
    b'de/korbiva/connectionbeta/NextcloudNativeWriteProfileKt',
    b'de/korbiva/connectionbeta/NextcloudShoppingTestProfileKt',
)


def verify(path, expected):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        code = [name for name in names if name.endswith(('.class', '.dex'))]
        if not code:
            raise ValueError('No compiled code found')
        found = set()
        for name in code:
            raw = archive.read(name)
            for marker in MARKERS + PILOT_MARKERS:
                if marker in raw or marker in name.encode():
                    found.add(marker)
        if expected == 'absent' and found:
            raise ValueError('Beta benchmark or pilot code present')
        if expected == 'present' and not set(MARKERS) <= found:
            raise ValueError('Beta benchmark code or controls missing')
    return dict(test='compiled-beta-benchmark-separation', passed=True, expected=expected,
                compiled_entries=len(code), benchmark_markers=len(found.intersection(MARKERS)),
                pilot_markers=len(found.intersection(PILOT_MARKERS)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifact', type=Path)
    parser.add_argument('--expect', required=True, choices=('absent', 'present'))
    args = parser.parse_args()
    print(json.dumps(verify(args.artifact, args.expect)))


if __name__ == '__main__':
    main()
