"""Privileged local enrollment pump; native personal folders prove request owner."""
import datetime
import json
import os
from pathlib import Path
import re
import time
from worker.processor import MAX_DEVICES
from tools.ap15_provision import atomic, ProvisionError


def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()


class EnrollmentPump:
    def __init__(self,provisioner,registry_path,confirmed,registry_gid=None,monotonic=time.monotonic):
        self.provisioner=provisioner;self.api=provisioner.api
        self.path=Path(registry_path);self.confirmed=confirmed;self.registry_gid=registry_gid
        self.monotonic = monotonic
        self.completed = {}
    def cycle(self):
        source=self.provisioner.directory/'provision.json'
        if source.is_symlink() or source.stat().st_size>16384:raise ProvisionError('invalid-setup-journal')
        setup=json.loads(source.read_text());target=setup['target']
        if setup.get('steps',{}).get('verify') is not True:raise ProvisionError('setup-not-verified')
        value={'schema':1,'mount':target['mount'],'updated_at':now(),'devices':{}}
        if self.path.is_symlink():raise ProvisionError('registry-symlink')
        if self.path.exists():
            if self.path.stat().st_size>16384:raise ProvisionError('registry-too-large')
            value=json.loads(self.path.read_text())
            if value['mount']!=target['mount']:raise ProvisionError('registry-target-changed')
        # Previously prepared test/device directories must be known but inactive
        # before the worker starts; a local ACL journal is not an app request.
        journals=list(self.provisioner.directory.glob('device-*.json'))
        if len(journals)>MAX_DEVICES:raise ProvisionError('too-many-device-journals')
        for file in journals:
            if file.is_symlink() or file.stat().st_size>16384:raise ProvisionError('invalid-device-journal')
            record=json.loads(file.read_text());binding=record['binding']
            device=binding.get('device');uid=binding.get('owner')
            expected={**target,'staging':setup['staging'],'folder_id':setup['folder_id'],'device':device,'owner':uid}
            if binding!=expected or not isinstance(device,str) or file.name!='device-'+device+'.json' or not re.fullmatch('[0-9a-f]{32}',device) or not isinstance(uid,str) or not uid:raise ProvisionError('device-journal-binding-mismatch')
            previous=value['devices'].get(device)
            if previous and previous['uid']!=uid:raise ProvisionError('device-owner-conflict')
            if not previous:
                if len(value['devices'])>=MAX_DEVICES:raise ProvisionError('too-many-devices')
                value['devices'][device]={'uid':uid,'active':False}
        members=self.api('members',target)
        if not isinstance(members,list) or len(members)>20 or len(set(members))!=len(members) or any(not isinstance(uid,str) for uid in members):raise ProvisionError('invalid-members')
        for grant in value['devices'].values():
            if grant['uid'] not in members:grant['active']=False
        value['updated_at']=now();atomic(self.path,value,mode=0o640 if self.registry_gid is not None else 0o600,gid=self.registry_gid)
        requests=self.api('requests',target)
        if not isinstance(requests,list) or len(requests)>20:raise ProvisionError('too-many-requests')
        # Retain proofs only for requests observed again in this live scan.
        prior_completed, self.completed = self.completed, {}
        completed=0
        for request in requests:
            if not isinstance(request,dict) or set(request)!={'uid','device','request_id','digest'}:raise ProvisionError('invalid-request-proof')
            uid,device=request['uid'],request['device']
            if uid not in members or not isinstance(device,str) or not re.fullmatch('[0-9a-f]{32}',device) or request['request_id']!=device or not re.fullmatch('[0-9a-f]{64}',request['digest']):raise ProvisionError('invalid-request-proof')
            previous=value['devices'].get(device)
            if previous and previous['uid']!=uid:raise ProvisionError('device-owner-conflict')
            key = (uid, device, request['digest'])
            checked_at = prior_completed.get(key)
            if previous and previous['active'] and checked_at is not None and self.monotonic() - checked_at < 60:
                # Membership and the native private request proof are still
                # checked each cycle. Periodically recheck ACL and snapshot.
                self.completed[key] = checked_at
                continue
            def status(stage,version=None):
                self.api('request_status',{**target,'owner':uid,'device':device,'digest':request['digest'],'status':dict(schema=1,request_id=device,device_id=device,stage=stage,updated_at=now(),state_version=version)})
            if device not in value['devices']:
                if len(value['devices'])>=MAX_DEVICES:raise ProvisionError('too-many-devices')
                value['devices'][device]={'uid':uid,'active':False}
                value['updated_at']=now();atomic(self.path,value,mode=0o640 if self.registry_gid is not None else 0o600,gid=self.registry_gid)
            status('provisioning')
            try:
                self.provisioner.enroll(uid,device)
            except Exception:
                value['devices'][device]['active']=False
                value['updated_at']=now();atomic(self.path,value,mode=0o640 if self.registry_gid is not None else 0o600,gid=self.registry_gid)
                raise
            # Recheck actual request and live owner membership after ACL changes.
            status('waiting_worker')
            if device not in value['devices'] and len(value['devices'])>=MAX_DEVICES:raise ProvisionError('too-many-devices')
            value['devices'][device]={'uid':uid,'active':True}
            value['updated_at']=now();atomic(self.path,value,mode=0o640 if self.registry_gid is not None else 0o600,gid=self.registry_gid)
            version=self.confirmed(device,uid)
            if type(version) is int and version>=0:
                status('ready',version);completed+=1
                self.completed[key] = self.monotonic()
        return completed
