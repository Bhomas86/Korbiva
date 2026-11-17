import tempfile
import unittest
import zipfile
from pathlib import Path
from tools.verify_benchmark_exclusion import MARKERS, verify


class CompiledSeparationTests(unittest.TestCase):
    def test_hidden_or_partial_benchmark_is_rejected_in_stable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'classes.jar'
            for marker in MARKERS:
                with zipfile.ZipFile(path, 'w') as archive:
                    archive.writestr('Example.class', b'compiled-code' + marker)
                with self.assertRaises(ValueError): verify(path, 'absent')

    def test_beta_requires_all_markers_and_stable_requires_code(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'app.apk'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('classes.dex', b'compiled-code' + b' '.join(MARKERS))
            self.assertTrue(verify(path, 'present')['passed'])
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('Bridge.class', b'compiled-code')
            self.assertTrue(verify(path, 'absent')['passed'])
            with self.assertRaises(ValueError): verify(path, 'present')
            with zipfile.ZipFile(path, 'w') as archive: archive.writestr('README', '')
            with self.assertRaises(ValueError): verify(path, 'absent')
