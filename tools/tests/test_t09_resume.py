import copy
import tempfile
from unittest.mock import patch
import unittest

from tools import nextcloud_t09 as original
from tools import nextcloud_t09_resume as resume
from tools import nextcloud_parallel_lab as parallel
from tools import nextcloud_worker_inbox_probe as probe
from tools.tests import test_t09 as fixtures


class ResumeTests(unittest.TestCase):
    def fixture(self, root):
        values = fixtures.T09Tests().fixture(root)
        directory, lab, clients, predecessor, previous, cloud, args, operator = values
        real = clients['B'].dav._req
        def preconditions_first(method, parts, data=None, headers=None, **kw):
            headers = headers or {}
            if method in ('PUT', 'DELETE') and 'If-Match' in headers and not clients['B'].dav.rights(parts)[0]:
                cloud.calls.append(('B', method, tuple(parts), data, copy.deepcopy(headers)))
                return 412, b'', {}
            return real(method, parts, data, headers, **kw)
        clients['B'].dav._req = preconditions_first
        def run(*a): return original.run(*a, operator=operator)
        with parallel.ParallelLedger(directory / 'acl-live') as store:
            with self.assertRaises(probe.DiagnosticFailure) as error:
                run(lab, clients, predecessor, previous, store, args)
            self.assertEqual(error.exception.stage, 't09.probe.B.put.receipt_A')
            self.assertEqual(error.exception.error_code, 't09-denial-not-confirmed-http-412')
            self.assertEqual(store.load()['index'], 17)
        return (*values, run)

    def test_hidden_resource_preconditions_before_acl_resume_without_replacing_old_request(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                old = copy.deepcopy(store.load())
                result = resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                self.assertTrue(result['passed']); self.assertTrue(result['t09_complete'])
                self.assertEqual(result['additional_denial_probes_completed'], 4)
                evidence = proofs.load()['probes']['17']['request']
                self.assertEqual(evidence['original_headers'], old['pending']['headers'])
                self.assertEqual(evidence['parts'], old['files']['receipt_A']['parts'])
                self.assertEqual(evidence['alternate_headers'], {})
                self.assertEqual(store.load()['files'], old['files'])
                self.assertEqual(store.load()['namespace'], old['namespace'])
                self.assertTrue(all(x['original_http_status'] == 412 and x['separate_probe_http_status'] == 404
                                    for x in result['supplemental_denial_probes']))
                self.assertEqual(len(cloud.writes), 8)
                writes = len(cloud.writes)
                self.assertEqual(resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator), result)
                self.assertEqual(len(cloud.writes), writes)

    def test_lost_supplement_denial_response_reuses_saved_body_and_empty_headers(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
            real = clients['B'].dav._req; lost = [False]
            def lose(method, parts, data=None, headers=None, **kw):
                if method == 'PUT' and not headers and parts[0] == 'receipts' and not lost[0]:
                    lost[0] = True; raise TimeoutError('PRIVATE SECRET')
                return real(method, parts, data, headers, **kw)
            clients['B'].dav._req = lose
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                with self.assertRaises(probe.DiagnosticFailure):
                    resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                saved = copy.deepcopy(proofs.load()['probes']['17']['request'])
                self.assertTrue(resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)['passed'])
                self.assertEqual(proofs.load()['probes']['17']['request'], saved)

    def test_crash_between_proof_and_old_record_advance_does_not_repeat_verified_supplement(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                save = store.save; interrupted = [False]
                def fail(value):
                    if value['index'] == 18 and value['pending'] is None and not interrupted[0]:
                        interrupted[0] = True; raise OSError('crash before old record fsync')
                    return save(value)
                with patch.object(store, 'save', side_effect=fail):
                    with self.assertRaises(OSError): resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                self.assertTrue(proofs.load()['probes']['17']['verified'])
                receipt = tuple(store.load()['files']['receipt_A']['parts'])
                before = len([c for c in cloud.calls if c[0] == 'B' and c[1] == 'PUT' and c[2] == receipt and not c[4]])
                self.assertTrue(resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)['passed'])
                after = len([c for c in cloud.calls if c[0] == 'B' and c[1] == 'PUT' and c[2] == receipt and not c[4]])
                self.assertEqual(before, after)

    def test_unconditional_unexpected_allow_blocks_and_never_repairs_fixture(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
            real = clients['B'].dav._req
            def allowed(method, parts, data=None, headers=None, **kw):
                if method == 'PUT' and not headers and parts[0] == 'receipts':
                    cloud.files[tuple(parts)] = (data, '"UNEXPECTED"')
                    cloud.writes.append(('B', method, tuple(parts), data))
                    return 204, b'', {}
                return real(method, parts, data, headers, **kw)
            clients['B'].dav._req = allowed
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                with self.assertRaises(probe.ProbeError): resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                self.assertIsNotNone(store.load()['blocked']); count = len(cloud.writes)
                with self.assertRaises(probe.ProbeError): resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                self.assertEqual(len(cloud.writes), count)

    def test_unexpected_effect_after_lost_supplement_response_is_detected_on_resume(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
            real = clients['B'].dav._req
            def lose_allowed(method, parts, data=None, headers=None, **kw):
                if method == 'PUT' and not headers and parts[0] == 'receipts':
                    cloud.files[tuple(parts)] = (data, '"UNEXPECTED"')
                    raise TimeoutError('SECRET changed before lost reply')
                return real(method, parts, data, headers, **kw)
            clients['B'].dav._req = lose_allowed
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                with self.assertRaises(probe.DiagnosticFailure): resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                with self.assertRaises(probe.ProbeError): resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                self.assertIsNotNone(store.load()['blocked'])

    def test_unconditional_412_still_is_not_a_denial(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
            real = clients['B'].dav._req
            def still412(method, parts, data=None, headers=None, **kw):
                if method == 'PUT' and not headers and parts[0] == 'receipts': return 412, b'', {}
                return real(method, parts, data, headers, **kw)
            clients['B'].dav._req = still412
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                with self.assertRaisesRegex(probe.ProbeError, 'denial-not-confirmed-http-412'):
                    resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                self.assertEqual(store.load()['index'], 17); self.assertFalse(proofs.load()['probes']['17']['verified'])

    def test_conditions_are_not_removed_for_creates_or_positive_operations(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                record = store.load(); count = len(cloud.writes)
                for index in [0, next(i for i, s in enumerate(original.steps()) if s['slot'] == 'state_create_A')]:
                    changed = copy.deepcopy(record); changed['index'] = index; changed['results'] = changed['results'][:index]
                    step = original.steps()[index]
                    changed['pending'] = dict(step=step, attempted=True, headers={'If-None-Match': '*'})
                    store.save(changed)
                    error = probe.DiagnosticFailure('t09.probe.' + step['actor'] + '.' + step['method'].lower() + '.' + step['slot'],
                                                    probe.ProbeError('t09-denial-not-confirmed-http-412'))
                    with self.assertRaises(probe.ProbeError):
                        resume.supplement(lab, clients, previous, store, proofs, dict(probes={}), error)
                self.assertEqual(len(cloud.writes), count)

    def test_unknown_legacy_code_is_not_accepted_by_weakening_binding(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs, \
                    patch.dict(resume.PINNED, {'tools/nextcloud_t09.py': '0' * 64}):
                count = len(cloud.calls)
                with self.assertRaisesRegex(probe.ProbeError, 'known-pinned-code'):
                    resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                self.assertEqual(len(cloud.calls), count)

    def test_no_fresh_run_is_created(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, predecessor, previous, cloud, args, operator = fixtures.T09Tests().fixture(root)
            with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                with self.assertRaisesRegex(probe.ProbeError, 'existing-run-required'):
                    resume.resume(lab, clients, predecessor, previous, store, proofs, args)
                self.assertIsNone(store.load()); self.assertFalse(cloud.writes)

    def test_changed_actor_or_etag_prevents_unconditional_probe(self):
        for problem in ('actor', 'etag'):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as root:
                directory, lab, clients, predecessor, previous, cloud, args, operator, run = self.fixture(root)
                with parallel.ParallelLedger(directory / 'acl-live') as store, parallel.ParallelLedger(directory / 'acl-live-denials') as proofs:
                    record = store.load(); count = len(cloud.writes)
                    if problem == 'actor': clients['B'].uid = 'OTHER'
                    else:
                        path = tuple(record['files']['receipt_A']['parts'])
                        cloud.files[path] = (cloud.files[path][0], '"different-etag"')
                    with self.assertRaises((probe.ProbeError, probe.DiagnosticFailure)):
                        resume.resume(lab, clients, predecessor, previous, store, proofs, args, run, operator)
                    self.assertEqual(len(cloud.writes), count)


if __name__ == '__main__':
    unittest.main()
