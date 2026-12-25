import json,sqlite3,tempfile,unittest,subprocess,os
from pathlib import Path
from restore_report import restore,export_report,decrypt_report
class ReportRestore(unittest.TestCase):
    def test_preserve_and_recover(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'work.sqlite3'
            with sqlite3.connect(p) as c:c.executescript('CREATE TABLE report(id INTEGER PRIMARY KEY,generated INTEGER,payload TEXT);CREATE TABLE users(id TEXT);INSERT INTO users VALUES("synthetic-user");CREATE TABLE tasks(id TEXT);INSERT INTO tasks VALUES("synthetic-task");')
            report={'generated':1,'excluded':0,'items':[{'ref':'T001','title':'Example','owner':'Example','next':'Example','date':'','clock':'','kind':'task','state':'todo','urgent':False}],'days':[]}
            self.assertEqual(restore(d,report),'restored');self.assertEqual(restore(d,report),'unchanged')
            other={**report,'items':[{**report['items'][0],'title':'Another'}]}
            with self.assertRaises(ValueError):restore(d,other)
            with sqlite3.connect(p) as c:self.assertEqual(c.execute('SELECT count(*) FROM tasks').fetchone()[0],1);self.assertEqual(c.execute('SELECT count(*) FROM users').fetchone()[0],1);self.assertEqual(json.loads(c.execute('SELECT payload FROM report').fetchone()[0]),report)
    def test_encrypted_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d)
            def keypair(n):
                cert=d/(n+'.pem');key=d/(n+'.key');subprocess.run([os.environ.get('SHIXU_OPENSSL','openssl'),'req','-x509','-newkey','rsa:2048','-nodes','-subj','/CN='+n,'-days','2','-keyout',str(key),'-out',str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);return cert,key
            sc,sk=keypair('synthetic-signer');rc,rk=keypair('synthetic-receiver');report={'generated':1,'excluded':0,'items':[],'days':[]};source=d/'report.json';source.write_text(json.dumps(report));bundle=d/'work-report.cms'
            export_report(source,sc,sk,rc,bundle);self.assertEqual(decrypt_report(bundle,rc,rk,sc),report);self.assertNotIn(b'work-report-v1',bundle.read_bytes())
if __name__=='__main__':unittest.main()
