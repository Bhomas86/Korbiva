#!/usr/bin/env python3
"""Read-only Korbiva LXC diagnostic. No imports of worker startup/migrations.

Only local SELECT/PRAGMA and HTTPS GET; no secret values in the report.
"""
import argparse
import base64
import getpass
import json
from pathlib import Path
import sqlite3
import ssl
import stat
import subprocess
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request

LIMIT=2*1024*1024


def strict(raw):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('duplicate')
            result[key]=value
        return result
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(ValueError('constant')))


def config(path):
    source=Path(path)
    if source.is_symlink() or source.stat().st_size>65536:raise ValueError('config')
    with source.open('rb') as f:cfg=tomllib.load(f)
    nc=cfg['nextcloud'];parsed=urllib.parse.urlsplit(nc['url'])
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:raise ValueError('url')
    mount=nc['mount']
    if not isinstance(mount,str) or not mount or any(x in ('','.','..') for x in mount.split('/')) or '\\' in mount or any(ord(c)<32 for c in mount):raise ValueError('mount')
    if not Path(cfg['worker']['database']).is_absolute():raise ValueError('database-path')
    if cfg['safety'].get('test_only') is not True:raise ValueError('not-test')
    return cfg


def local_state(path):
    path=Path(path)
    if not path.is_file() or path.is_symlink():raise ValueError('database')
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5,isolation_level=None)
    try:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        if db.execute('PRAGMA application_id').fetchone()[0]!=1263684183:raise ValueError('database-identity')
        if db.execute('PRAGMA user_version').fetchone()[0]!=1:raise ValueError('database-version')
        integrity=db.execute('PRAGMA quick_check').fetchone()[0]
        version=db.execute('SELECT state_version FROM metadata WHERE singleton=1').fetchone()[0]
        ack=dict(db.execute('SELECT device_id,processed_sequence FROM devices'))
        columns=['entry_id','product_id','list_scope','store_id','quantity','unit_id','revision','removed']
        rows=[dict(zip(columns,r)) for r in db.execute('SELECT '+','.join(columns)+' FROM entries ORDER BY entry_id')]
        for row in rows:row['removed']=bool(row['removed'])
        data={k:[] for k in ['stores','products','units','entries','trips','purchased_entries','history','presence']};data['entries']=rows
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'domain_objects' in tables:
            for kind in ['stores','products','units','trips','purchased_entries','history']:
                data[kind]=[strict(r[0]) for r in db.execute('SELECT body FROM domain_objects WHERE kind=? ORDER BY id',(kind,))]
            active=db.execute('SELECT active FROM domain_settings WHERE id=1').fetchone()[0]==1
            if active:data['history']=[strict(r[0]) for r in db.execute("SELECT body FROM domain_objects WHERE kind='metadata' ORDER BY id")]+data['history']
        journal=db.execute('SELECT count(*) FROM operations').fetchone()[0]
        db.execute('ROLLBACK')
        return dict(schema_version=1,state_version=version,processed_sequences=ack,data=data),dict(integrity='ok' if integrity=='ok' else 'failed',state_version=version,entries=len(rows),journal_operations=journal,model_marker=any(r.get('record_type')=='dataset' for r in data['history']))
    finally:db.close()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def request(url,user,password):
    if not user or not password or ':' in user or any(ord(c)<32 for c in user+password):raise ValueError('credential-input')
    auth=base64.b64encode((user+':'+password).encode()).decode()
    req=urllib.request.Request(url,headers={'Authorization':'Basic '+auth,'OCS-APIRequest':'true','Accept':'application/json','User-Agent':'Korbiva-readonly-readiness/1'},method='GET')
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with opener.open(req,timeout=15) as response:
        if response.status!=200:raise ValueError('status')
        raw=response.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError('size')
        return strict(raw.decode('utf-8'))


def password_file(path,prompt):
    if not path:
        if not sys.stdin.isatty():raise ValueError('interactive-terminal-required')
        return getpass.getpass(prompt)
    p=Path(path)
    if p.is_symlink() or not p.is_file() or stat.S_IMODE(p.stat().st_mode)&0o077 or p.stat().st_size>8192:raise ValueError('private-file')
    return p.read_text().rstrip('\r\n')


def account(cfg,user,password):
    base=cfg['nextcloud']['url'].rstrip('/')
    ocs=request(base+'/ocs/v2.php/cloud/user?format=json',user,password)['ocs']
    if ocs['meta']['status']!='ok' or ocs['meta']['statuscode'] not in (100,200):raise ValueError('ocs')
    uid=ocs['data']['id']
    if not isinstance(uid,str) or not uid or uid in ('.','..') or any(c in uid for c in '/\\%') or any(ord(c)<32 for c in uid):raise ValueError('uid')
    path='/'.join(urllib.parse.quote(x,safe='') for x in cfg['nextcloud']['mount'].split('/'))
    url=base+'/remote.php/dav/files/'+urllib.parse.quote(uid,safe='')+'/'+path+'/state/current.json'
    before=request(url,user,password)
    db,summary=local_state(cfg['worker']['database'])
    after=request(url,user,password)
    def projection(s):return {k:v for k,v in s.items() if k!='generated_at'}
    if projection(before)!=projection(after):match='moving-snapshot-repeat-later'
    else:match='identical' if projection(after)==db else 'different-inspect-before-upgrade'
    return uid,dict(ocs='ok',snapshot_read='ok',comparison=match,sqlite=summary)


def service_status():
    result={}
    for verb in ['is-active','is-enabled']:
        try:
            p=subprocess.run(['systemctl',verb,'korbiva-worker.service'],capture_output=True,text=True,timeout=5)
            value=p.stdout.strip()
            result[verb]=value if value in ('active','inactive','failed','disabled','enabled','static','activating','deactivating') else 'unavailable'
        except (OSError,subprocess.TimeoutExpired):result[verb]='unavailable'
    return result


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',default='/etc/korbiva/worker-run.toml')
    ap.add_argument('--accounts',action='store_true',help='Zusätzlich beide Konten mit ausschließlich GET prüfen')
    ap.add_argument('--user-a',default='Thomas');ap.add_argument('--user-b',default='Test-User')
    ap.add_argument('--password-file-a');ap.add_argument('--password-file-b')
    args=ap.parse_args(argv)
    report={'test':'korbiva-readonly-readiness','writes_performed':False,'app_write_ready':False,'service':service_status(),'account_checks':[],'limitations':['Keine Inbox-Uploads oder ACL-Schreibproben','Kein Deployment, Neustart, Cleanup oder Produktivnachweis']}
    try:
        cfg=config(args.config);_,summary=local_state(cfg['worker']['database']);report['sqlite']=summary
    except Exception as e:
        report['error']='Lokale Konfiguration/SQLite nicht lesbar oder nicht unterstützt: '+type(e).__name__
        print(json.dumps(report,ensure_ascii=False,indent=2));return 2
    if args.accounts:
        uids=[]
        for label,user,pwpath in [('A',args.user_a,args.password_file_a),('B',args.user_b,args.password_file_b)]:
            try:
                secret=password_file(pwpath,'App-Passwort Konto '+label+' (unsichtbar): ')
                try:uid,result=account(cfg,user,secret)
                finally:del secret
                uids.append(uid);report['account_checks'].append(dict(account=label,**result))
            except urllib.error.HTTPError as e:report['account_checks'].append(dict(account=label,http_status=e.code,result='not-confirmed'))
            except Exception as e:report['account_checks'].append(dict(account=label,result='not-confirmed',error_type=type(e).__name__))
        report['two_distinct_uids']=len(uids)==2 and uids[0]!=uids[1]
    else:report['account_note']='Nicht geprüft; --accounts fragt beide App-Passwörter vor Ort verdeckt ab.'
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if summary['integrity']!='ok':return 3
    if args.accounts and (not report.get('two_distinct_uids') or any(r.get('comparison')!='identical' for r in report['account_checks'])):return 3
    return 0


if __name__=='__main__':raise SystemExit(main())
