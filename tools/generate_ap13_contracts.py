"""Deterministic v2 fixture generated only from the checked-in synthetic v1 case."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from worker.engine import canonical
from worker.partitioned_snapshot import project


def fixture():
    legacy = json.loads((ROOT / "contracts/sync-v1/native-worker-scenarios.json").read_text())
    scenarios = []
    for snapshot in [legacy["initial"]] + [e["snapshot"] for e in legacy["events"]]:
        current, resources = project(snapshot)
        scenarios.append(dict(legacy=snapshot, current=canonical(current).decode(),
                              resources={p: raw.decode() for p, raw in resources.items()}))
    return canonical(dict(device_id=legacy["device_id"], scenarios=scenarios)) + b"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    path = ROOT / "contracts/sync-v2/partitioned-worker-scenarios.json"
    if args.write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fixture())
    else:
        if not path.is_file() or path.read_bytes() != fixture():
            raise SystemExit("AP13 fixture differs")
        print("AP13 synthetic worker/Android fixture matches")
