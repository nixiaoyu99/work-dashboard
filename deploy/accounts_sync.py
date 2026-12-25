#!/usr/bin/env python3
"""Central account registry and encrypted, signed deployment bundles.

The public source repository must never contain registry files, verifiers, or keys.
Only an encrypted CMS bundle is published via a separately authorized private channel.
"""
import argparse, getpass, hashlib, json, os, re, secrets, sqlite3, subprocess, tempfile
from pathlib import Path

ROLES = {'owner', 'editor', 'viewer'}
ID = re.compile(r'[a-z0-9_-]{1,32}\Z')
EMAIL = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]+\Z')
HEX32 = re.compile(r'[0-9a-f]{32}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
MAX = 2_000_000

def require(condition, message):
    if not condition: raise ValueError(message)

def central(path):
    path = Path(path).expanduser().resolve()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(path.parent.stat().st_mode & 0o077 == 0, 'registry directory must be private (0700)')
    c = sqlite3.connect(path)
    c.executescript('''CREATE TABLE IF NOT EXISTS registry(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,role TEXT NOT NULL,salt TEXT,passhash TEXT);
        CREATE TABLE IF NOT EXISTS version(id INTEGER PRIMARY KEY CHECK(id=1),rev INTEGER NOT NULL);
        INSERT OR IGNORE INTO version VALUES(1,0);''')
    os.chmod(path, 0o600)
    return c

def validate_account(x):
    require(isinstance(x, dict) and set(x) == {'id','email','role','salt','passhash'}, 'invalid account record')
    require(isinstance(x['id'], str) and ID.fullmatch(x['id']), 'invalid id')
    require(isinstance(x['email'], str) and len(x['email']) <= 120 and x['email'] == x['email'].lower() and EMAIL.fullmatch(x['email']), 'invalid email')
    require(x['role'] in ROLES, 'invalid role')
    require((x['salt'] is None and x['passhash'] is None) or (isinstance(x['salt'],str) and HEX32.fullmatch(x['salt']) and isinstance(x['passhash'],str) and HEX64.fullmatch(x['passhash'])), 'invalid password verifier')
    return x

def register(path, account, email, role):
    x = validate_account(dict(id=account.lower(),email=email.lower(),role=role,salt=None,passhash=None))
    with central(path) as c:
        current = c.execute('SELECT email,role FROM registry WHERE id=?',(x['id'],)).fetchone()
        if current == (x['email'],x['role']): return
        c.execute('INSERT INTO registry(id,email,role) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET email=excluded.email,role=excluded.role,salt=NULL,passhash=NULL',(x['id'],x['email'],x['role']))
        c.execute('UPDATE version SET rev=rev+1')

def set_password(path, account, password):
    require(12 <= len(password) <= 200, 'password must contain 12–200 characters')
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000).hex()
    with central(path) as c:
        require(c.execute('UPDATE registry SET salt=?,passhash=? WHERE id=?',(salt.hex(),digest,account.lower())).rowcount == 1,'unknown account')
        c.execute('UPDATE version SET rev=rev+1')

def set_role(path, account, role):
    require(role in ROLES, 'invalid role')
    with central(path) as c:
        existing=c.execute('SELECT role FROM registry WHERE id=?',(account.lower(),)).fetchone()
        require(existing is not None,'unknown account')
        if existing[0]!=role:
            c.execute('UPDATE registry SET role=? WHERE id=?',(role,account.lower()))
            c.execute('UPDATE version SET rev=rev+1')

def revoke(path, account):
    with central(path) as c:
        require(c.execute('DELETE FROM registry WHERE id=?',(account.lower(),)).rowcount == 1, 'unknown account')
        c.execute('UPDATE version SET rev=rev+1')

def manifest(path):
    with central(path) as c:
        revision=c.execute('SELECT rev FROM version').fetchone()[0]
        users=[dict(zip(('id','email','role','salt','passhash'),x)) for x in c.execute('SELECT id,email,role,salt,passhash FROM registry ORDER BY id')]
    return dict(format=1,revision=revision,accounts=users)

def validate_manifest(m):
    require(isinstance(m,dict) and set(m)=={'format','revision','accounts'} and type(m['format']) is int and m['format']==1 and type(m['revision']) is int and m['revision']>0,'invalid manifest')
    users=m['accounts'];require(isinstance(users,list) and 1<=len(users)<=10000,'invalid account list')
    for x in users: validate_account(x)
    require(len({x['id'] for x in users})==len(users) and len({x['email'] for x in users})==len(users),'duplicate account or email')
    require(any(x['role']=='owner' and x['passhash'] for x in users),'an activated owner must remain')
    return m

def ssl(args):
    p=subprocess.run([os.environ.get('SHIXU_OPENSSL','openssl'),*map(str,args)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    require(p.returncode==0,'OpenSSL operation failed: '+args[1])

def export_bundle(registry, signer_cert, signer_key, recipient_cert, output):
    m=validate_manifest(manifest(registry)); output=Path(output).resolve(); require(output.parent.is_dir(),'output directory missing')
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp); plain=tmp/'manifest'; signed=tmp/'signed'; cipher=tmp/'cipher'
        plain.write_bytes(json.dumps(m,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())
        ssl(['cms','-sign','-binary','-nodetach','-md','sha256','-in',plain,'-signer',signer_cert,'-inkey',signer_key,'-outform','DER','-out',signed])
        ssl(['cms','-encrypt','-binary','-aes-256-gcm','-in',signed,'-outform','DER','-out',cipher,recipient_cert])
        require(cipher.stat().st_size<=MAX,'bundle too large')
        fd,temp=tempfile.mkstemp(prefix='.accounts-',dir=output.parent)
        try:
            with os.fdopen(fd,'wb') as f: f.write(cipher.read_bytes());f.flush();os.fsync(f.fileno())
            os.replace(temp,output)
        finally:
            if os.path.exists(temp):os.unlink(temp)
    return m['revision'],len(m['accounts'])

def decrypt_bundle(bundle, recipient_cert, recipient_key, signer_cert):
    bundle=Path(bundle).resolve();require(bundle.is_file() and bundle.stat().st_size<=MAX,'invalid bundle size')
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp); signed=tmp/'signed'; plain=tmp/'manifest'
        ssl(['cms','-decrypt','-binary','-inform','DER','-in',bundle,'-recip',recipient_cert,'-inkey',recipient_key,'-out',signed])
        ssl(['cms','-verify','-binary','-inform','DER','-in',signed,'-nointern','-certfile',signer_cert,'-CAfile',signer_cert,'-purpose','any','-out',plain])
        require(plain.stat().st_size<=MAX,'manifest too large')
        return validate_manifest(json.loads(plain.read_bytes()))

def credential_fingerprint(x):
    return hashlib.sha256(((x['salt'] or '')+':'+(x['passhash'] or '')).encode()).hexdigest()

def apply_manifest(data_dir, m):
    m=validate_manifest(m); path=Path(data_dir).resolve()/'work.sqlite3'
    require(path.is_file(),'production database must be initialized first')
    digest=hashlib.sha256(json.dumps(m,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
    incoming={x['id']:x for x in m['accounts']}
    with sqlite3.connect(path,timeout=15,isolation_level=None) as c:
        c.execute('BEGIN IMMEDIATE')
        try:
            c.execute('CREATE TABLE IF NOT EXISTS account_sync_state(id INTEGER PRIMARY KEY CHECK(id=1),rev INTEGER NOT NULL,digest TEXT NOT NULL,managed TEXT NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS account_credential_origin(id TEXT PRIMARY KEY,fingerprint TEXT NOT NULL)')
            previous=c.execute('SELECT rev,digest,managed FROM account_sync_state WHERE id=1').fetchone()
            if previous:
                require(m['revision']>=previous[0],'stale account bundle')
                if m['revision']==previous[0]:
                    require(digest==previous[1],'conflicting account bundle revision');c.execute('COMMIT');return 'unchanged'
            existing={x[0]:dict(zip(('id','email','role','salt','passhash'),x)) for x in c.execute('SELECT id,email,role,salt,passhash FROM users')}
            managed=set(json.loads(previous[2])) if previous else set()
            require(not (set(existing)-managed-set(incoming)), 'unmanaged production accounts exist; reconcile them before first sync')
            for i,x in incoming.items():
                if i in existing and i not in managed:
                    require(existing[i]['email']==x['email'],'existing account identity mismatch; reconcile first')
                    require(not (existing[i]['passhash'] and not x['passhash']),'activated production account has pending central password; reconcile first')
            # Preserve self-chosen server passwords when the central credential itself has not changed.
            origins=dict(c.execute('SELECT id,fingerprint FROM account_credential_origin'))
            source_fingerprints={i:credential_fingerprint(x) for i,x in incoming.items()}
            for i,x in list(incoming.items()):
                if i in existing and (origins.get(i) or credential_fingerprint(existing[i]))==source_fingerprints[i] and x['passhash']:
                    incoming[i]={**x,'salt':existing[i]['salt'],'passhash':existing[i]['passhash']}
            for i in managed-set(incoming):
                c.execute('DELETE FROM sessions WHERE user=?',(i,));c.execute('DELETE FROM users WHERE id=?',(i,));c.execute('DELETE FROM account_credential_origin WHERE id=?',(i,))
            # Delete changed rows before reinsertion to handle email reassignment atomically.
            changed=[i for i,x in incoming.items() if existing.get(i)!=x]
            for i in changed:
                c.execute('DELETE FROM sessions WHERE user=?',(i,));c.execute('DELETE FROM users WHERE id=?',(i,))
            for i in changed:
                x=incoming[i];c.execute('INSERT INTO users(id,email,role,salt,passhash) VALUES(?,?,?,?,?)',tuple(x[k] for k in ('id','email','role','salt','passhash')))
            for i,fingerprint in source_fingerprints.items():c.execute('INSERT OR REPLACE INTO account_credential_origin VALUES(?,?)',(i,fingerprint))
            c.execute('INSERT OR REPLACE INTO account_sync_state VALUES(1,?,?,?)',(m['revision'],digest,json.dumps(sorted(incoming))))
            c.execute('COMMIT')
        except BaseException:
            c.execute('ROLLBACK');raise
    return 'applied'

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    for action in ('register','set-role','set-password','revoke','status','export'):
        a=s.add_parser(action);a.add_argument('--registry',required=True)
        if action in ('register','set-role','set-password','revoke'): a.add_argument('account')
        if action=='register': a.add_argument('--email',required=True)
        if action in ('register','set-role'):a.add_argument('--role',choices=sorted(ROLES),required=True)
        if action=='export':
            for n in ('signer-cert','signer-key','recipient-cert','output'):a.add_argument('--'+n,required=True)
    a=s.add_parser('import');
    for n in ('data-dir','bundle','recipient-cert','recipient-key','signer-cert'):a.add_argument('--'+n,required=True)
    a=p.parse_args()
    if a.action=='register':register(a.registry,a.account,a.email,a.role);print('Account registered; password setup required.')
    elif a.action=='set-role':set_role(a.registry,a.account,a.role);print('Account role updated; password unchanged.')
    elif a.action=='set-password':
        password=getpass.getpass('New password: ');require(password==getpass.getpass('Confirm: '),'password mismatch');set_password(a.registry,a.account,password);print('Password verifier updated.')
    elif a.action=='revoke':revoke(a.registry,a.account);print('Revocation recorded.')
    elif a.action=='status':
        m=manifest(a.registry);print(json.dumps({'revision':m['revision'],'accounts':len(m['accounts']),'activated':sum(bool(x['passhash']) for x in m['accounts'])}))
    elif a.action=='export':
        rev,count=export_bundle(a.registry,a.signer_cert,a.signer_key,a.recipient_cert,a.output);print(f'Encrypted signed bundle: revision {rev}, {count} accounts')
    else:print(apply_manifest(a.data_dir,decrypt_bundle(a.bundle,a.recipient_cert,a.recipient_key,a.signer_cert)))
if __name__=='__main__':main()
