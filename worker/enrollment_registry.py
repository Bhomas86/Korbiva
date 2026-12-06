"""Local administrator-owned device grants; never accept these from WebDAV."""
import json
import datetime
import os
from pathlib import Path
import re
from worker.processor import SyncError, MAX_DEVICES


class RegistryUnavailable(SyncError):
    """Wait for a current administrative grant list before processing anything."""


class Registry:
    def __init__(self,path,owner_uid=0,mount=None):
        self.path=Path(path);self.owner_uid=owner_uid;self.known={};self.mount=mount
    def load(self):
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            raise RegistryUnavailable('missing-device-registry') from None
        with os.fdopen(fd,'rb') as source:
            st=os.fstat(source.fileno())
            if st.st_uid!=self.owner_uid or st.st_mode & 0o022 or st.st_size>16384:
                raise SyncError('untrusted-device-registry')
            value=json.loads(source.read(16385))
        if not isinstance(value,dict) or set(value)!={'schema','devices','mount','updated_at'} or value['schema']!=1 or not isinstance(value['devices'],dict) or len(value['devices'])>MAX_DEVICES:
            raise SyncError('invalid-device-registry')
        try:
            checked=datetime.datetime.fromisoformat(value['updated_at'])
            age=(datetime.datetime.now(datetime.timezone.utc)-checked).total_seconds()
            if not checked.tzinfo:raise ValueError()
        except (ValueError,TypeError):raise SyncError('invalid-registry-timestamp') from None
        if not -5 <= age <= 120:
            raise RegistryUnavailable('stale-device-registry')
        if value['mount']!=self.mount: raise SyncError('registry-mount-mismatch')
        devices=value['devices']
        for device,grant in devices.items():
            if not isinstance(device,str) or not re.fullmatch(r'[0-9a-f]{32}',device) or not isinstance(grant,dict) or set(grant)!={'uid','active'} or type(grant['active']) is not bool or not isinstance(grant['uid'],str) or not grant['uid'] or len(grant['uid'])>512 or any(ord(c)<32 or ord(c)==127 for c in grant['uid']):
                raise SyncError('invalid-device-grant')
            if device in self.known and self.known[device]!=grant['uid']:
                raise SyncError('device-owner-changed')
        if not set(self.known)<=set(devices): raise SyncError('device-registry-history-removed')
        self.known={d:g['uid'] for d,g in devices.items()}
        return {d:g['uid'] for d,g in devices.items() if g['active']}


class RegisteredTransport:
    def __init__(self,adapter,registry):self.adapter,self.registry,self.active=adapter,registry,{}
    def refresh(self):self.active=self.registry.load();return self.active
    def list_devices(self):
        found=self.adapter.list_devices()
        if not set(found)<=set(self.registry.known):
            # The administrator can reserve a new, inactive directory while this
            # cycle is running. Learn its trusted identity without widening the
            # current cycle's active device set.
            current=self.registry.load()
            if not set(self.active)<=set(current):raise SyncError('device-grant-revoked-during-cycle')
        if len(found)!=len(set(found)) or not set(found)<=set(self.registry.known) or not set(self.active)<=set(found):
            raise SyncError('device-folders-registry-mismatch')
        return sorted(self.active)
    def __getattr__(self,name):return getattr(self.adapter,name)
