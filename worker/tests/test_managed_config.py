import tempfile
from pathlib import Path
import types
import unittest
from unittest.mock import patch
from worker.partitioned_service import read_config
from worker.service import ConfigError


class ManagedConfigTests(unittest.TestCase):
    def test_regular_test_entry_cannot_open_production_even_with_protected_config(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'worker.toml'
            path.write_text(f'''[nextcloud]
url="https://example.invalid"
username="synthetic"
mount="Shared"
[worker]
database="{d}/worker.sqlite3"
devices=[]
poll_seconds=1
[safety]
test_only=false
allow_writes=true
''')
            with self.assertRaises(ConfigError):read_config(path,allow_empty_devices=True)
            real=Path.stat
            def rootstat(p,*a,**kw):
                st=real(p,*a,**kw)
                return types.SimpleNamespace(st_uid=0,st_mode=st.st_mode,st_size=st.st_size)
            path.chmod(0o640)
            with patch.object(Path,'stat',rootstat):
                self.assertEqual(read_config(path,allow_empty_devices=True,managed=True)['nextcloud']['mount'],'Shared')
            path.chmod(0o660)
            with patch.object(Path,'stat',rootstat),self.assertRaises(ConfigError):read_config(path,allow_empty_devices=True,managed=True)
