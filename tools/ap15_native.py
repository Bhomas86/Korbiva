"""Local Nextcloud administrator adapter; a fresh PHP process for every action."""
import json
import os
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
        # A root service can drop identity directly; sudo would log the entire
        # inline PHP source on every poll. Non-root operator calls retain sudo.
        runner = (['/usr/sbin/runuser','-u','www-data','--']
                  if os.geteuid()==0 and Path('/usr/sbin/runuser').is_file()
                  else ['sudo','-u','www-data'])
        result = subprocess.run(runner+['/usr/bin/php','-r',self.source],
                                input=raw,text=True,capture_output=True,timeout=90)
        if len(result.stdout)>16384: raise ProvisionError('native-response-too-large')
        try:
            response=json.loads(result.stdout)
        except (ValueError,TypeError):
            if 'config_is_read_only' in result.stdout:
                raise ProvisionError('nextcloud-config-not-writable') from None
            raise ProvisionError('native-provisioning-failed:'+action if result.returncode else 'invalid-native-response') from None
        if result.returncode:
            error=response.get('error') if isinstance(response,dict) else None
            if isinstance(error,str) and re.fullmatch(r'[a-z0-9-]{1,100}',error):
                raise ProvisionError(error)
            raise ProvisionError('native-provisioning-failed:'+action)
        if not isinstance(response,dict) or set(response)!={'result'}:
            raise ProvisionError('invalid-native-response')
        return response['result']
