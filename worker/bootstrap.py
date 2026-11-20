"""Explicit initialization of a genuinely empty database, never legacy adoption."""
from worker import domain
from worker.processor import SyncError


def initialize_empty(db):
    if domain.active(db):return False
    if db.execute('SELECT state_version FROM metadata WHERE singleton=1').fetchone()[0]!=0 or db.execute('SELECT COUNT(*) FROM operations').fetchone()[0] or domain.entries(db) or any(domain.objects(db,t) for t in domain.TABLES):
        raise SyncError('refuse-nonempty-dataset-initialization')
    db.execute('BEGIN IMMEDIATE')
    try:
        domain.put(db,'units',dict(id='00000000000000000000000000000001',name='Stück',symbol='Stk',compatibility_key='piece',base_factor='1',revision=1))
        db.execute('UPDATE domain_settings SET active=1 WHERE id=1')
        domain.publish_device_bindings(db)
        db.execute('UPDATE metadata SET state_version=state_version+1 WHERE singleton=1')
        db.execute('COMMIT')
    except Exception:db.execute('ROLLBACK');raise
    return True
