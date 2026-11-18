#!/usr/bin/env python3
"""Compile the unmodified pure app validators for JVM11 and run on Java11.0.13.
Run after Gradle tests populate the Kotlin/Gson dependency cache. Artificial data only.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools.tests.shopping_flow_worker import Peer, ident
from worker import domain, engine, processor
from datetime import timedelta


def run(java11):
    cache = Path(os.environ.get('GRADLE_USER_HOME', Path.home() / '.gradle')) / 'caches/modules-2/files-2.1'
    def jar(group, name):
        found = sorted((cache / group / name).glob('**/*.jar'))
        if not found:
            raise RuntimeError('Run Android Gradle tests first; dependency missing: ' + name)
        return str(found[-1])
    compiler = ':'.join(jar(g, n) for g, n in [
        ('org.jetbrains.kotlin', 'kotlin-compiler-embeddable'), ('org.jetbrains.kotlin', 'kotlin-stdlib'),
        ('org.jetbrains.kotlin', 'kotlin-reflect'), ('org.jetbrains.kotlin', 'kotlin-script-runtime'),
        ('org.jetbrains.intellij.deps', 'trove4j'), ('org.jetbrains.kotlinx', 'kotlinx-coroutines-core-jvm'),
        ('org.jetbrains', 'annotations')])
    libs = ':'.join(jar(g, n) for g, n in [('org.jetbrains.kotlin', 'kotlin-stdlib'), ('com.google.code.gson', 'gson'), ('org.jetbrains', 'annotations')])
    with tempfile.TemporaryDirectory(prefix='korbiva-time-compat-') as temp:
        out = Path(temp)
        peer = Peer()
        try:
            c = peer.case
            def send(kind, **fields):
                result = c.send(kind, device=92, **fields)
                if result['status'] != 'applied':
                    raise RuntimeError('Artificial fixture operation rejected')
            def save(name):
                (out / (name + '.json')).write_bytes(engine.canonical(processor.snapshot_for(c.db, peer.clock)))
            # Two captured product additions in one planning session, after owner binding.
            for product in [c.product, ident(8)]:
                send('entry.add', entry_id=ident(20000 + int(product, 16)), product_id=product,
                     list_scope='general', store_id=None, quantity='1', unit_id=c.unit, planning_session_id=ident(50000))
            trip = ident(9000)
            send('trip.start', trip_id=trip, store_id=c.store); save('started')
            send('presence.update', trip_id=trip, active=True, initials='A'); save('presence')
            send('trip.check_group', trip_id=trip, expected_revision=c.trip(trip)['revision'], product_id=c.product,
                 source_revisions={e['entry_id']: e['revision'] for e in domain.opened(c.db, c.store) if e['product_id'] == c.product}); save('purchased')
            send('trip.finish', trip_id=trip, expected_revision=c.trip(trip)['revision'],
                 open_source_revisions=c.open(trip),
                 purchase_revisions={p['id']: p['revision'] for p in c.live(trip)}); save('closed')
            send('trip.restore', trip_id=trip, expected_revision=c.trip(trip)['revision']); save('restored')
            domain.expire_presence(c.db, peer.clock() + timedelta(seconds=60)); save('expired')
        finally:
            peer.close()
        src = REPO / 'android-connection-beta/app/src/main/kotlin/de/korbiva/connectionbeta'
        probe = REPO / 'android-connection-beta/app/src/testCompat/kotlin/de/korbiva/connectionbeta/ServerTimeCompatibility.kt'
        sources = [str(src / n) for n in ['Protocol.kt', 'PartitionedSnapshots.kt', 'DomainContract.kt', 'LogoReference.kt', 'MetricUnits.kt', 'ServerTime.kt', 'ShoppingCommands.kt', 'LearningRanking.kt']]
        classes = out / 'classes'
        subprocess.run(['java', '-cp', compiler, 'org.jetbrains.kotlin.cli.jvm.K2JVMCompiler', '-no-stdlib', '-no-reflect',
                        '-jvm-target', '11', '-classpath', libs, '-d', str(classes), *sources, str(probe)], check=True)
        subprocess.run([java11, '-cp', str(classes) + ':' + libs, 'de.korbiva.connectionbeta.ServerTimeCompatibilityKt', str(out)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--java11', required=True, help='Java11.0.13 executable for the legacy regression control')
    run(parser.parse_args().java11)
