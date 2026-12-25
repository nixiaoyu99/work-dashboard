#!/usr/bin/env python3
"""One-step activation of an already signed/encrypted account bundle on Linux.
Only the running dashboard's actual data directory and SQLite files are repaired.
No changes to the app, network, CRM records, or systemd service; no password output.
"""
import argparse, hashlib, json, os, pathlib, secrets, sqlite3, stat, subprocess, sys
import accounts_sync as sync
Path=pathlib.Path

def check(ok, message):
    if not ok: raise ValueError(message)

def real_service(pid=None):
    if pid is None:
        try:
            x=subprocess.check_output(['systemctl','show','shixu-work','-p','MainPID','--value'],text=True,stderr=subprocess.DEVNULL).strip()
            if x.isdigit() and int(x)>0:pid=int(x)
        except Exception:pass
    if pid is None:
        matches=[]
        for p in Path('/proc').iterdir():
            if p.name.isdigit():
                try:
                    a=(p/'cmdline').read_bytes().split(b'\0')
                    if b'serve' in a and any(x.endswith(b'/deploy/server.py') or x==b'deploy/server.py' for x in a):matches.append(int(p.name))
                except OSError:pass
        check(len(matches)==1,'Cannot identify exactly one running work-dashboard service; pass --pid PID')
        pid=matches[0]
    p=Path('/proc')/str(pid);a=(p/'cmdline').read_bytes().split(b'\0')
    check(b'serve' in a and any(x.endswith(b'/deploy/server.py') or x==b'deploy/server.py' for x in a),'Selected process is not the dashboard server')
    env=(p/'environ').read_bytes().split(b'\0');data=next((Path(x.split(b'=',1)[1].decode()) for x in env if x.startswith(b'SHIXU_DATA=')),None)
    if data is None:
        script=Path(next(x.decode() for x in a if x.endswith(b'server.py')))
        script=script if script.is_absolute() else (p/'cwd').resolve()/script
        data=script.resolve().parent.parent/'data'
    elif not data.is_absolute():data=(p/'cwd').resolve()/data
    st={line.split(':',1)[0]:line.split(':',1)[1].split() for line in (p/'status').read_text().splitlines() if ':' in line}
    uid=int(st['Uid'][1]);gid=int(st['Gid'][1]);groups=list(map(int,st.get('Groups',[])))
    return pid,data.resolve(),uid,gid,groups

def check_runtime_mount(pid,data):
    # systemd ProtectSystem can make a host-writable database read-only inside the service.
    mounts=[]
    for line in (Path('/proc')/str(pid)/'mountinfo').read_text().splitlines():
        f=line.split();point=f[4].replace('\\040',' ').replace('\\011','\t').replace('\\134','\\')
        if str(data)==point or str(data).startswith(point.rstrip('/')+'/'):mounts.append((len(point),f[5].split(',')))
    if mounts:check('ro' not in max(mounts,key=lambda x:x[0])[1],'Running service sees database directory as read-only; configure its StateDirectory or ReadWritePaths for the actual SHIXU_DATA path')

def repair_exact_data_permissions(data,uid,gid):
    data=Path(data).resolve();db=data/'work.sqlite3'
    check(len(data.parts)>=3 and str(data) not in ('/var/lib','/var/tmp','/usr/local','/home','/apps','/opt','/root','/tmp'), 'Data directory is not a dedicated dashboard directory')
    check(data.is_dir() and db.is_file() and not db.is_symlink(),'Existing actual work.sqlite3 not found; refusing to create another database')
    paths=[(data,0o700)]+[(data/n,0o600) for n in ('work.sqlite3','work.sqlite3-wal','work.sqlite3-shm','work.sqlite3-journal') if (data/n).exists()]
    for p,mode in paths:
        check(not p.is_symlink(),'Unexpected symlink in dashboard database files')
        st=p.stat();check(p==data or stat.S_ISREG(st.st_mode),'Unexpected non-regular database file')
    for p,mode in paths:
        st=p.stat()
        if (st.st_uid,st.st_gid)!=(uid,gid):os.chown(p,uid,gid)
        if stat.S_IMODE(st.st_mode)!=mode:os.chmod(p,mode)
    return db

def apply_and_check(data,manifest):
    db=Path(data)/'work.sqlite3';result=sync.apply_manifest(data,manifest)
    with sqlite3.connect(db,timeout=15) as c:
        c.execute('BEGIN IMMEDIATE');probe='__shixu_activation_probe_'+secrets.token_hex(8);c.execute('CREATE TABLE '+probe+'(id INTEGER)');c.rollback()
        revision=c.execute('SELECT rev FROM account_sync_state WHERE id=1').fetchone()[0]
        expected={x['id']:x for x in manifest['accounts']};actual={x[0]:x for x in c.execute('SELECT id,email,role,salt,passhash FROM users')}
        check(revision==manifest['revision'] and set(actual)==set(expected),'Account revision or membership differs')
        accepted=0;self_changed=0
        for i,x in expected.items():
            row=actual[i];check(row[1]==x['email'] and row[2]==x['role'],'Account role or identity differs')
            if x['passhash']:
                check(bool(row[3] and row[4]),'Expected account is not activated');accepted+=1
                if sync.credential_fingerprint(dict(salt=row[3],passhash=row[4]))!=sync.credential_fingerprint(x):
                    origin=c.execute('SELECT fingerprint FROM account_credential_origin WHERE id=?',(i,)).fetchone();check(origin and origin[0]==sync.credential_fingerprint(x),'Account verifier differs from central bundle');self_changed+=1
        return dict(status=result,revision=revision,accounts=len(actual),activated=accepted,self_changed_passwords=self_changed,write_check='OK')

def cert_fingerprint(cert):
    der=subprocess.check_output([os.environ.get('SHIXU_OPENSSL','openssl'),'x509','-in',str(cert),'-outform','DER'],stderr=subprocess.DEVNULL)
    return hashlib.sha256(der).hexdigest()

def main():
    os.umask(0o077);p=argparse.ArgumentParser(description=__doc__);p.add_argument('--keys',required=True,help='directory of original server recipient.pem and recipient.key');p.add_argument('--bundle',default='accounts.cms');p.add_argument('--signer-cert',default='signer.pem');p.add_argument('--signer-sha256',required=True);p.add_argument('--pid',type=int);a=p.parse_args()
    check(sys.platform.startswith('linux') and os.geteuid()==0,'Run on the Linux dashboard server using sudo')
    check(cert_fingerprint(a.signer_cert)==a.signer_sha256.replace(':','').lower(),'Signer certificate fingerprint mismatch')
    keys=Path(a.keys).resolve();manifest=sync.decrypt_bundle(a.bundle,keys/'recipient.pem',keys/'recipient.key',a.signer_cert)
    pid,data,uid,gid,groups=real_service(a.pid);check_runtime_mount(pid,data)
    repair_exact_data_permissions(data,uid,gid)
    print('Identified running dashboard DB:',data/'work.sqlite3',flush=True)
    # The account change/import and write probe run as the actual service identity, never as root unless the service itself does.
    child=os.fork()
    if child==0:
        try:
            os.setgroups(groups);os.setgid(gid);os.setuid(uid)
            print(json.dumps(apply_and_check(data,manifest),ensure_ascii=False),flush=True);os._exit(0)
        except Exception as e:print('Activation failed:',type(e).__name__,str(e),flush=True);os._exit(1)
    _,status=os.waitpid(child,0);return 0 if os.WIFEXITED(status) and os.WEXITSTATUS(status)==0 else 1
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as e:print('Activation stopped:',type(e).__name__,str(e),file=sys.stderr);raise SystemExit(1)
