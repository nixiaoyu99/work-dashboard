#!/usr/bin/env python3
"""Restore a signed, encrypted pre-migration WORK report; leave accounts and tasks intact."""
import argparse,hashlib,json,os,sqlite3,sys,tempfile
from pathlib import Path
import accounts_sync as sync
from activate_accounts import real_service,check_runtime_mount,cert_fingerprint
from server import valid_report

def validate(x):
    if not isinstance(x,dict) or set(x)!={'format','report'} or x['format']!='work-report-v1':raise ValueError('invalid work-report bundle')
    valid_report(x['report'],False);return x['report']

def export_report(source,signer_cert,signer_key,recipient_cert,output):
    report=json.loads(Path(source).read_text());valid_report(report,False)
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);plain=d/'manifest';signed=d/'signed';cipher=d/'cipher'
        plain.write_text(json.dumps({'format':'work-report-v1','report':report},ensure_ascii=False,separators=(',',':')))
        sync.ssl(['cms','-sign','-binary','-nodetach','-md','sha256','-in',plain,'-signer',signer_cert,'-inkey',signer_key,'-outform','DER','-out',signed])
        sync.ssl(['cms','-encrypt','-binary','-aes-256-gcm','-in',signed,'-outform','DER','-out',cipher,recipient_cert])
        Path(output).write_bytes(cipher.read_bytes());os.chmod(output,0o600)
    return report

def decrypt_report(bundle,recipient_cert,recipient_key,signer_cert):
    bundle=Path(bundle).resolve()
    if not bundle.is_file() or bundle.stat().st_size>sync.MAX:raise ValueError('invalid encrypted bundle')
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);signed=d/'signed';plain=d/'manifest'
        sync.ssl(['cms','-decrypt','-binary','-inform','DER','-in',bundle,'-recip',recipient_cert,'-inkey',recipient_key,'-out',signed]);sync.ssl(['cms','-verify','-binary','-inform','DER','-in',signed,'-nointern','-certfile',signer_cert,'-CAfile',signer_cert,'-purpose','any','-out',plain]);
        if plain.stat().st_size>sync.MAX:raise ValueError('manifest too large')
        return validate(json.loads(plain.read_bytes()))

def restore(data,report):
    valid_report(report,False);db=Path(data).resolve()/'work.sqlite3'
    if not db.is_file():raise ValueError('actual dashboard database is absent; will not create a new one')
    with sqlite3.connect(db,timeout=15,isolation_level=None) as c:
        c.execute('BEGIN IMMEDIATE')
        try:
            row=c.execute('SELECT payload FROM report WHERE id=1').fetchone()
            if row:
                old=json.loads(row[0]);valid_report(old,False)
                if old['items']==report['items'] and old['days']==report['days']:
                    c.execute('COMMIT');return 'unchanged'
                if old['items'] or old['days']:raise ValueError('Production already contains a different nonempty report; preserve it and stop')
            c.execute('INSERT OR REPLACE INTO report(id,generated,payload) VALUES(1,?,?)',(report['generated'],json.dumps(report,ensure_ascii=False)))
            c.execute('COMMIT')
        except BaseException:c.execute('ROLLBACK');raise
    return 'restored'

def main():
    os.umask(0o077);p=argparse.ArgumentParser();sp=p.add_subparsers(dest='action',required=True)
    a=sp.add_parser('export');
    for n in ('source','signer-cert','signer-key','recipient-cert','output'):a.add_argument('--'+n,required=True)
    a=sp.add_parser('restore');a.add_argument('--keys',required=True);a.add_argument('--bundle',default='work-report.cms');a.add_argument('--signer-cert',default='signer.pem');a.add_argument('--signer-sha256',required=True);a.add_argument('--pid',type=int);a=p.parse_args()
    if a.action=='export':
        x=export_report(a.source,a.signer_cert,a.signer_key,a.recipient_cert,a.output);print(json.dumps(dict(items=len(x['items']),days=len(x['days']),generated=x['generated'])));return 0
    if not sys.platform.startswith('linux') or os.geteuid()!=0:raise ValueError('Run on the production Linux server with sudo')
    if cert_fingerprint(a.signer_cert)!=a.signer_sha256.replace(':','').lower():raise ValueError('signer fingerprint mismatch')
    keys=Path(a.keys).resolve();report=decrypt_report(a.bundle,keys/'recipient.pem',keys/'recipient.key',a.signer_cert);pid,data,uid,gid,groups=real_service(a.pid);check_runtime_mount(pid,data)
    child=os.fork()
    if child==0:
        try:
            os.setgroups(groups);os.setgid(gid);os.setuid(uid);state=restore(data,report);print(json.dumps(dict(status=state,items=len(report['items']),days=len(report['days']),accounts_unchanged=True,tasks_unchanged=True),ensure_ascii=False),flush=True);os._exit(0)
        except Exception as e:print('Restore stopped:',type(e).__name__,str(e),flush=True);os._exit(1)
    _,status=os.waitpid(child,0);return 0 if os.WIFEXITED(status) and os.WEXITSTATUS(status)==0 else 1
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as e:print('Restore stopped:',type(e).__name__,str(e),file=sys.stderr);raise SystemExit(1)
