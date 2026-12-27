import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from update_workstation import Updater, UpdateError

def git(root,*args):
    return subprocess.check_output(["git","-c","user.name=Test","-c","user.email=test@example.invalid",*args],cwd=root,text=True,stderr=subprocess.DEVNULL).strip()

class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.remote=self.base/"remote"
        self.remote.mkdir()
        git(self.remote,"init","-b","main")
        for name in ("deploy/server.py","deploy/regional_sales.py","public/index.html","public/assets/app.js","public/assets/app.css"):
            path=self.remote/name;path.parent.mkdir(exist_ok=True,parents=True);path.write_text("pass\n" if name.endswith(".py") else "original\n")
        git(self.remote,"add",".");git(self.remote,"commit","-m","baseline")
        self.root=self.base/"work"
        git(self.base,"clone",str(self.remote),str(self.root))
        self.original=git(self.root,"rev-parse","HEAD")
        self.data=self.base/"data";self.data.mkdir()
        self.db=self.data/"work.sqlite3"
        with sqlite3.connect(self.db) as db:
            db.execute("CREATE TABLE tasks(value TEXT)")
            db.execute("INSERT INTO tasks VALUES ('keep')")
        self.state=self.base/"state"
        self.up=Updater(self.root,self.state,str(self.remote))
        self.restarts=0
    def tearDown(self):self.tmp.cleanup()
    def push_new(self):
        (self.remote/"public/index.html").write_text("updated\n")
        git(self.remote,"add",".");git(self.remote,"commit","-m","approved change")
        return git(self.remote,"rev-parse","HEAD")
    def restart(self):self.restarts+=1
    def run_update(self,mode="apply",health=lambda:True,**kwargs):
        return self.up.apply(mode,lambda:self.data,health,self.restart,**kwargs)
    def assert_data(self):
        with sqlite3.connect(self.db) as db:self.assertEqual(db.execute("SELECT value FROM tasks").fetchall(),[("keep",)])
    def test_unchanged(self):
        self.assertEqual(self.run_update()["result"],"unchanged");self.assertEqual(self.restarts,0)
    def test_check_does_not_deploy(self):
        new=self.push_new(); self.assertEqual(self.run_update("check")["candidate"],new)
        self.assertEqual(git(self.root,"rev-parse","HEAD"),self.original);self.assertEqual(self.restarts,0)
    def test_success_keeps_data_and_verified_backup(self):
        new=self.push_new();self.assertEqual(self.run_update()["revision"],new)
        self.assertEqual(self.restarts,1);self.assert_data()
        with sqlite3.connect(self.state/"pre-upgrade.sqlite3") as db:self.assertEqual(db.execute("SELECT value FROM tasks").fetchall(),[("keep",)])
    def test_health_failure_rolls_back_and_skips_next_run(self):
        new=self.push_new();responses=iter([True,False,True])
        result=self.run_update(health=lambda:next(responses));self.assertEqual(result["result"],"rolled_back")
        self.assertEqual(result["failed"],new);self.assertEqual(git(self.root,"rev-parse","HEAD"),self.original);self.assertEqual(self.restarts,2);self.assert_data()
        self.assertEqual(self.run_update()["result"],"skipped_failed_release")
        self.assertEqual(self.run_update(retry_failed=True)["result"],"updated")
    def test_dirty_checkout_stops(self):
        self.push_new();(self.root/"untracked.txt").write_text("keep")
        with self.assertRaises(UpdateError):self.run_update()
        self.assertTrue((self.root/"untracked.txt").exists());self.assertEqual(self.restarts,0)
    def test_divergence_stops(self):
        self.push_new();(self.root/"public/index.html").write_text("local")
        git(self.root,"add",".");git(self.root,"commit","-m","local")
        with self.assertRaises(UpdateError):self.run_update()
        self.assertEqual(self.restarts,0)
    def test_wrong_origin_stops(self):
        git(self.root,"remote","set-url","origin","https://example.invalid/other.git")
        with self.assertRaises(UpdateError):self.run_update()
        self.assertEqual(self.restarts,0)
    def test_interruption_stops(self):
        self.push_new();self.up.save({"result":"updating","previous":self.original})
        with self.assertRaises(UpdateError):self.run_update()
        self.assertEqual(git(self.root,"rev-parse","HEAD"),self.original)
    def test_unhealthy_current_stops(self):
        self.push_new()
        with self.assertRaises(UpdateError):self.run_update(health=lambda:False)
        self.assertEqual(self.restarts,0);self.assert_data()
    def test_private_file_rejected(self):
        self.push_new();(self.remote/"users.json").write_text("{}");git(self.remote,"add",".");git(self.remote,"commit","-m","accidental data")
        with self.assertRaises(UpdateError):self.run_update()
        self.assertEqual(self.restarts,0)

if __name__=="__main__":unittest.main()
