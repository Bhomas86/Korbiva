"""Local Nextcloud administrator adapter; a fresh PHP process for every action."""
import json
import re
from pathlib import Path
import subprocess
from tools.ap15_provision import ProvisionError


class NativeAdapter:
    def __init__(self, root='/var/www/nextcloud'):
        self.root = str(Path(root).resolve(strict=True))
        self.source = Path(__file__).with_suffix('.php').read_text().removeprefix('<?php')

    def __call__(self, action, value):
        raw = json.dumps(dict(root=self.root,action=action,value=value))
        if len(raw.encode()) > 16384: raise ProvisionError('native-request-too-large')
        result = subprocess.run(['sudo','-u','www-data','/usr/bin/php','-r',self.source],
                                input=raw,text=True,capture_output=True,timeout=90)
        if len(result.stdout)>16384: raise ProvisionError('native-response-too-large')
        if result.returncode:
            try:
                error=json.loads(result.stdout).get('error')
            except (ValueError,TypeError,AttributeError):
                error=None
            if isinstance(error,str) and re.fullmatch(r'[a-z0-9-]{1,100}',error):
                raise ProvisionError(error)
            raise ProvisionError('native-provisioning-failed:'+action)
        try:
            response=json.loads(result.stdout)
            if set(response)!={'result'}: raise ValueError()
            return response['result']
        except (ValueError,TypeError):
            raise ProvisionError('invalid-native-response') from None
