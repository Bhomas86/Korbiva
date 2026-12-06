"""Recoverable local provisioning coordinator; no passwords and no network listener."""
import fcntl
import json
import os
import re
from pathlib import Path
import tempfile
import uuid


class ProvisionError(Exception):
    pass


SUPPORTED_PLATFORMS = {'34.0.5': '22.0.6', '35.0.3': '23.0.2'}


def accounts_confirmed(proof):
    if not isinstance(proof, dict) or set(proof) != {'nextcloud', 'groupfolders', 'authorized'}:
        return False
    version = proof['nextcloud']
    return (proof['authorized'] is True and isinstance(version, str)
            and version in SUPPORTED_PLATFORMS and SUPPORTED_PLATFORMS[version] == proof['groupfolders'])


def atomic(path, value, mode=0o600, gid=None):
    fd, temp = tempfile.mkstemp(prefix='.provision-', dir=path.parent)
    try:
        if gid is not None: os.fchown(fd,-1,gid)
        os.fchmod(fd,mode)
        with os.fdopen(fd, 'w') as out:
            json.dump(value, out)
            out.flush(); os.fsync(out.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp): os.unlink(temp)


class Provisioner:
    def __init__(self, directory, adapter):
        self.directory = Path(directory)
        self.api = adapter

    def setup(self, target, apply=False):
        required = {'group', 'worker', 'admin', 'mount'}
        if set(target) != required or any(not isinstance(v,str) or not v or len(v)>128 or any(ord(c)<32 for c in v) for v in target.values()):
            raise ProvisionError('invalid-target')
        if '/' in target['mount'] or target['mount'] in ('.','..') or target['worker']==target['admin']:
            raise ProvisionError('invalid-target')
        proof = self.api('accounts', target)
        if not accounts_confirmed(proof):
            raise ProvisionError('accounts-or-platform-not-confirmed')
        if not apply:
            return {'mode':'preview', 'target':target, 'changes':['gemeinsamer Ordner','Stammstruktur','eingeschränkte Rechte']}
        if not self.directory.is_dir() or self.directory.is_symlink() or self.directory.stat().st_mode & 0o077:
            raise ProvisionError('private-journal-directory-required')
        lock_path = self.directory/'provision.lock'
        fd = os.open(lock_path, os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd,'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
            path = self.directory/'provision.json'
            if path.is_symlink(): raise ProvisionError('journal-symlink')
            if path.exists():
                if path.stat().st_size > 16384: raise ProvisionError('journal-too-large')
                state = json.loads(path.read_text())
                if (not isinstance(state,dict) or set(state)!={'schema','target','staging','folder_id','steps'} or state['schema']!=1
                    or not isinstance(state['staging'],str) or not re.fullmatch(r'korbiva-setup-[0-9a-f]{32}',state['staging'])
                    or state['folder_id'] is not None and (type(state['folder_id']) is not int or state['folder_id']<=0)
                    or not isinstance(state['steps'],dict)):
                    raise ProvisionError('invalid-journal')
                if state['target'] != target: raise ProvisionError('journal-target-mismatch')
            else:
                if self.api('lookup',target): raise ProvisionError('unowned-existing-folder')
                state = {'schema':1,'target':target,'staging':'korbiva-setup-'+uuid.uuid4().hex,'folder_id':None,'steps':{}}
                atomic(path,state)
            binding = {**target, 'staging':state['staging'], 'folder_id':state['folder_id']}
            if state['folder_id'] is None:
                folder_id = self.api('create_private',binding)
                if type(folder_id) is not int or folder_id <= 0: raise ProvisionError('invalid-folder-id')
                state['folder_id'] = folder_id; binding['folder_id'] = folder_id
                atomic(path,state)
            # Every adapter call revalidates identity, version, account state and
            # folder ownership. Never skip verification based on a journal flag.
            for step in ('bind_groups','root_acl','state','catalog','archive','inbox','receipts','publish_mount','verify'):
                result = self.api(step,{**binding,'completed':state['steps'].get(step)})
                if result is False or result is None: raise ProvisionError('step-not-confirmed:'+step)
                state['steps'][step] = result
                atomic(path,state)
            return {'mode':'applied','folder_id':state['folder_id'],'structure_ready':True}

    def enroll(self, owner, device):
        """Called only after the native personal-folder owner has been proven.

        This method does not itself authenticate an incoming app request or
        activate the device in the worker. It prepares verified ACLs only.
        """
        if not isinstance(owner,str) or not owner or len(owner)>512 or any(ord(c)<32 for c in owner):
            raise ProvisionError('invalid-owner')
        if not isinstance(device,str) or not re.fullmatch(r'[0-9a-f]{32}',device):
            raise ProvisionError('invalid-device')
        if self.directory.is_symlink() or not self.directory.is_dir() or self.directory.stat().st_mode & 0o077:
            raise ProvisionError('private-journal-directory-required')
        fd=os.open(self.directory/'provision.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            source=self.directory/'provision.json'
            if source.is_symlink() or source.stat().st_size>16384: raise ProvisionError('invalid-journal')
            setup=json.loads(source.read_text())
            if setup.get('steps',{}).get('verify') is not True: raise ProvisionError('setup-not-confirmed')
            binding={**setup['target'],'staging':setup['staging'],'folder_id':setup['folder_id'],'owner':owner,'device':device}
            path=self.directory/('device-'+device+'.json')
            if path.is_symlink(): raise ProvisionError('device-journal-symlink')
            if path.exists():
                if path.stat().st_size>16384: raise ProvisionError('device-journal-too-large')
                state=json.loads(path.read_text())
                if state['binding']!=binding: raise ProvisionError('device-owner-conflict')
            else:
                state={'binding':binding,'ids':None,'rules_applied':False}
                atomic(path,state)
            proof=self.api('accounts',setup['target'])
            if not accounts_confirmed(proof):
                raise ProvisionError('accounts-not-confirmed')
            ids=self.api('device_reserve',{**binding,'completed':state['ids']})
            if not isinstance(ids,dict) or set(ids)!={'inbox','receipts'} or any(type(i) is not int or i<=0 for i in ids.values()):
                raise ProvisionError('invalid-device-ids')
            state['ids']=ids;atomic(path,state)
            if not state['rules_applied']:
                if self.api('device_create',{**binding,'completed':ids})!=ids: raise ProvisionError('device-rules-not-confirmed')
                state['rules_applied']=True;atomic(path,state)
            if self.api('device_verify',{**binding,'completed':ids})!=ids: raise ProvisionError('device-acl-verification-failed')
            return {'device':device,'acl_verified':True,'worker_activated':False}
