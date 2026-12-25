import os,sqlite3,tempfile,unittest
from pathlib import Path
from activate_accounts import repair_exact_data_permissions,apply_and_check

class Activation(unittest.TestCase):
    def test_repairs_and_imports(self):
        with tempfile.TemporaryDirectory() as t:
            data=Path(t)/'work-test-data';data.mkdir();db=data/'work.sqlite3'
            with sqlite3.connect(db) as c:
                c.executescript('CREATE TABLE users(id TEXT PRIMARY KEY,email TEXT UNIQUE,role TEXT,salt TEXT,passhash TEXT); CREATE TABLE sessions(token TEXT PRIMARY KEY,user TEXT,expiry INTEGER); CREATE TABLE tasks(id TEXT PRIMARY KEY); INSERT INTO tasks VALUES("sample");')
            os.chmod(data,0o500);os.chmod(db,0o400)
            self.assertEqual(repair_exact_data_permissions(data,os.getuid(),os.getgid()),db.resolve())
            self.assertEqual(db.stat().st_mode&0o777,0o600);self.assertEqual(data.stat().st_mode&0o777,0o700)
            m=dict(format=1,revision=1,accounts=[dict(id='owner',email='owner@example.invalid',role='owner',salt='a'*32,passhash='b'*64)])
            report=apply_and_check(data,m);self.assertEqual(report['status'],'applied');self.assertEqual(report['write_check'],'OK');self.assertEqual(report['activated'],1)
            self.assertEqual(apply_and_check(data,m)['status'],'unchanged')
            with sqlite3.connect(db) as c:
                self.assertEqual(c.execute('SELECT count(*) FROM tasks').fetchone()[0],1)
                self.assertEqual(c.execute("SELECT count(*) FROM sqlite_master WHERE name LIKE '__shixu_activation_probe_%'").fetchone()[0],0)
    def test_no_new_db_created(self):
        with tempfile.TemporaryDirectory() as t:
            data=Path(t)/'missing';data.mkdir()
            with self.assertRaises(ValueError):repair_exact_data_permissions(data,os.getuid(),os.getgid())
            self.assertFalse((data/'work.sqlite3').exists())
if __name__=='__main__':unittest.main()
