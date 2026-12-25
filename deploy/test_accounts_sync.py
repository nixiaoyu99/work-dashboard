#!/usr/bin/env python3
import os, sqlite3, subprocess, tempfile, unittest
from pathlib import Path
import accounts_sync as s

class SyncTest(unittest.TestCase):
    def test_encrypted_signed_sync(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); registry=d/'registry.sqlite3'; data=d/'data';data.mkdir();db=data/'work.sqlite3'
            with sqlite3.connect(db) as c:
                c.executescript('CREATE TABLE users(id TEXT PRIMARY KEY,email TEXT UNIQUE,role TEXT,salt TEXT,passhash TEXT);CREATE TABLE sessions(token TEXT PRIMARY KEY,user TEXT,expiry INTEGER);CREATE TABLE tasks(id TEXT PRIMARY KEY);INSERT INTO tasks VALUES("synthetic-task");')
            def keypair(name):
                k=d/(name+'.key');cert=d/(name+'.pem')
                subprocess.run([os.environ.get('SHIXU_OPENSSL','openssl'),'req','-x509','-newkey','rsa:2048','-nodes','-subj','/CN='+name,'-days','2','-keyout',str(k),'-out',str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                return cert,k
            sc,sk=keypair('test-signer');rc,rk=keypair('test-recipient');wc,wk=keypair('wrong-signer')
            s.register(registry,'owner','owner@example.invalid','owner');s.register(registry,'reader','reader@example.invalid','viewer')
            with self.assertRaises(ValueError):s.export_bundle(registry,sc,sk,rc,d/'pending.cms')
            s.set_password(registry,'owner','synthetic-password-123');s.set_password(registry,'reader','synthetic-password-456')
            before=next(x for x in s.manifest(registry)['accounts'] if x['id']=='reader');s.set_role(registry,'reader','editor');after=next(x for x in s.manifest(registry)['accounts'] if x['id']=='reader');self.assertEqual((before['salt'],before['passhash']),(after['salt'],after['passhash']));self.assertEqual(after['role'],'editor')
            bundle=d/'first.cms';s.export_bundle(registry,sc,sk,rc,bundle)
            self.assertNotIn(b'owner@example.invalid',bundle.read_bytes());self.assertNotIn(b'synthetic-password',bundle.read_bytes())
            with self.assertRaises(ValueError):s.decrypt_bundle(bundle,rc,rk,wc)
            m=s.decrypt_bundle(bundle,rc,rk,sc)
            with sqlite3.connect(db) as c:c.execute('INSERT INTO users VALUES(?,?,?,?,?)',('unknown','unknown@example.invalid','viewer',None,None))
            with self.assertRaises(ValueError):s.apply_manifest(data,m)
            with sqlite3.connect(db) as c:c.execute('DELETE FROM users')
            self.assertEqual(s.apply_manifest(data,m),'applied');self.assertEqual(s.apply_manifest(data,m),'unchanged')
            with sqlite3.connect(db) as c:
                c.execute('UPDATE users SET salt=?,passhash=? WHERE id=?',('f'*32,'e'*64,'reader'))
            s.set_role(registry,'reader','viewer');changed=s.manifest(registry);self.assertEqual(s.apply_manifest(data,changed),'applied')
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute('SELECT role,salt,passhash FROM users WHERE id="reader"').fetchone(),('viewer','f'*32,'e'*64))
                c.execute('INSERT INTO sessions VALUES("s","reader",1)');c.execute('INSERT INTO sessions VALUES("o","owner",1)')
            s.revoke(registry,'reader');s.set_password(registry,'owner','synthetic-replacement-123')
            nextbundle=d/'second.cms';s.export_bundle(registry,sc,sk,rc,nextbundle)
            self.assertEqual(s.apply_manifest(data,s.decrypt_bundle(nextbundle,rc,rk,sc)),'applied')
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute('SELECT id FROM users').fetchall(),[('owner',)]);self.assertEqual(c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0],0);self.assertEqual(c.execute('SELECT COUNT(*) FROM tasks').fetchone()[0],1)
            with self.assertRaises(ValueError):s.apply_manifest(data,m)
            damaged=bytearray(bundle.read_bytes());damaged[len(damaged)//2]^=1;(d/'tampered.cms').write_bytes(damaged)
            with self.assertRaises(ValueError):s.decrypt_bundle(d/'tampered.cms',rc,rk,sc)
if __name__=='__main__':unittest.main()
