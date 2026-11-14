"""Generate artificial contract example using the actual SQLite/journal engine."""
import json
from pathlib import Path
from unittest.mock import patch
import uuid
from datetime import datetime, timezone
from worker.tests.test_domain import DomainTests
from worker.engine import state


class FixedTime:
    @staticmethod
    def now(tz): return datetime(2026,11,13,12,0,tzinfo=timezone.utc)


def generate():
    count=iter(range(100000,101000))
    with patch('uuid.uuid4', side_effect=lambda:uuid.UUID(int=next(count))), patch('worker.domain.datetime',FixedTime):
        case=DomainTests();case.setUp()
        try:
            a=case.add('2');b=case.add('1','store',case.store);t=case.start();case.buy(t,{a:'1',b:'1'});case.finish(t)
            result=state(case.db);result['generated_at']='2026-11-13T12:00:00Z'
            return result
        finally:case.tearDown()


if __name__=='__main__':
    path=Path(__file__).resolve().parents[2]/'contracts/sync-v1/snapshot.domain-v1.json'
    path.write_text(json.dumps(generate(),indent=2,ensure_ascii=False,sort_keys=True)+'\n')
