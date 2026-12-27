#!/usr/bin/env python3
"""Pull only reviewed public main releases. Preserve production data and revert failed code."""
import argparse
import ast
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import urllib.request

ROOT = Path("/apps/work")
STATE = Path("/var/lib/shixu-work-updater")
REMOTE = "https://github.com/nixiaoyu99/work-dashboard.git"
SERVICE = "shixu-work.service"
HEALTH = "http://127.0.0.1:18083/health"

class UpdateError(RuntimeError):
    pass

def require(ok, message):
    if not ok:
        raise UpdateError(message)

def command(*args, cwd=None, timeout=90):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, timeout=timeout)
    # Avoid printing remote credentials, private paths or service logs.
    require(result.returncode == 0, f"{args[0]} {args[1] if len(args)>1 else ''} failed ({result.returncode})")
    return result.stdout.strip()

class Updater:
    def __init__(self, root, state, remote=REMOTE):
        self.root, self.state, self.remote = root, state, remote
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.statefile = state / "status.json"

    def git(self, *args):
        return command("git", "-c", "core.hooksPath=/dev/null", *args, cwd=self.root)

    def status(self):
        if not self.statefile.exists():
            return {}
        return json.loads(self.statefile.read_text())

    def save(self, record):
        temp = self.state / ".status.tmp"
        temp.write_text(json.dumps(record, ensure_ascii=False) + "\n")
        temp.chmod(0o600)
        temp.replace(self.statefile)

    def preflight(self):
        require(self.root.is_dir() and (self.root / ".git").is_dir(),
                "Expected a dedicated Git checkout; ask IT to configure existing deployment first")
        require(Path(self.git("rev-parse", "--show-toplevel")).resolve() == self.root.resolve(),
                "Not the intended checkout")
        require(self.git("remote", "get-url", "origin") == self.remote, "Unexpected GitHub origin")
        require(self.git("branch", "--show-current") == "main", "Expected production branch main")
        require(not self.git("status", "--porcelain", "--untracked-files=all"),
                "Uncommitted or untracked files in deployment checkout; no files changed")
        require(not any((self.root / ".git" / n).exists() for n in
                        ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD")),
                "A Git operation is unfinished")
        return self.git("rev-parse", "HEAD")

    def candidate(self, current):
        self.git("fetch", "--no-tags", self.remote, "refs/heads/main")
        new = self.git("rev-parse", "FETCH_HEAD")
        if new != current:
            try:
                self.git("merge-base", "--is-ancestor", current, new)
            except UpdateError as exc:
                raise UpdateError("Remote main is not a fast-forward of installed version; stopped") from exc
            for item in ("deploy/server.py", "deploy/regional_sales.py", "public/index.html",
                         "public/assets/app.js", "public/assets/app.css"):
                blob = self.git("show", f"{new}:{item}")
                require(bool(blob), "Release missing required code or frontend assets")
                if item.endswith(".py"):
                    ast.parse(blob, filename=item)
            # The app always serves its checked-in assets. Reject accidental tracked private files.
            for item in self.git("ls-tree", "-r", "--name-only", new).splitlines():
                p=Path(item)
                require(not (p.parts[0] in {"data", "credentials", "account-keys", "account-registry"}
                             or p.name.startswith(".env")
                             or p.suffix.lower() in {".sqlite", ".sqlite3", ".db", ".pem", ".key", ".cms", ".p12"}
                             or p.name in {"report.json", "users.json", "regional-sales.json"}),
                        "Release contains a prohibited private-data file")
        return new

    def apply(self, mode, service_data, healthy, restart, retry_failed=False):
        current = self.preflight()
        status = self.status()
        # Interrupted updates require IT review, never blindly run another deployment.
        require(status.get("result") != "updating", "Previous upgrade interrupted; inspect status and restore if needed")
        new = self.candidate(current)
        if new == current:
            return {"result":"unchanged","revision":current}
        if not retry_failed and status.get("failed") == new:
            return {"result":"skipped_failed_release","revision":current,"candidate":new}
        if mode == "check":
            return {"result":"available","revision":current,"candidate":new}
        require(healthy(), "Current dashboard is not healthy; refusing to upgrade")
        data = service_data()
        require(data.is_dir() and (data / "work.sqlite3").is_file()
                and not (data / "work.sqlite3").is_symlink(), "Existing dashboard database not found")
        require(data.resolve() != self.root.resolve() and self.root.resolve() not in data.resolve().parents,
                "Data must be outside Git checkout; no files changed")
        self.backup(data / "work.sqlite3")
        self.save({"result":"updating","previous":current,"candidate":new,"at":int(time.time())})
        try:
            self.git("merge", "--ff-only", "--no-edit", "--no-overwrite-ignore", new)
            require(self.git("rev-parse","HEAD") == new, "Candidate revision mismatch")
            restart()
            require(healthy(), "Upgraded service did not become healthy")
        except Exception:
            # Roll back code only. Never overwrite the live SQLite database: it may have new writes.
            if self.git("rev-parse","HEAD") != current:
                self.git("reset","--hard",current)
                restart()
            require(healthy(), "Rollback health failed; manual IT action required")
            record={"result":"rolled_back","revision":current,"failed":new,"at":int(time.time())}
            self.save(record)
            return record
        record={"result":"updated","previous":current,"revision":new,"at":int(time.time())}
        self.save(record)
        return record

    def backup(self, db):
        tmp=self.state / ".pre-upgrade.sqlite3.tmp"
        try:
            if tmp.exists():
                tmp.unlink()
            with sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True, timeout=15) as src:
                with sqlite3.connect(tmp) as dest:
                    src.backup(dest)
                    require(dest.execute("PRAGMA quick_check").fetchone()[0] == "ok", "Database backup failed validation")
            tmp.chmod(0o600)
            tmp.replace(self.state / "pre-upgrade.sqlite3")
        finally:
            if tmp.exists():
                tmp.unlink()

def service_data():
    pid=command("systemctl","show","-p","MainPID","--value",SERVICE)
    require(pid.isdigit() and int(pid)>0,"Dashboard service not running")
    proc=Path("/proc")/pid
    args=(proc/"cmdline").read_bytes().split(b"\0")
    cwd=(proc/"cwd").resolve()
    require(b"serve" in args and cwd == ROOT.resolve() and
            any((Path(i.decode()).resolve() if i.startswith(b"/") else (cwd/Path(i.decode())).resolve()) == ROOT/"deploy/server.py"
                for i in args if i.endswith(b"server.py")), "Actual service does not use expected checkout")
    env=(proc/"environ").read_bytes().split(b"\0")
    data=next((Path(e[11:].decode()) for e in env if e.startswith(b"SHIXU_DATA=")),ROOT/"data")
    return (data if data.is_absolute() else cwd/data).resolve()

def healthy():
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(15):
        try:
            with opener.open(HEALTH, timeout=2) as r:
                if r.geturl()==HEALTH and r.status==200 and json.load(r).get("ok") is True:
                    return True
        except (OSError,ValueError):
            pass
        time.sleep(2)
    return False

def restart():
    command("systemctl","restart",SERVICE,timeout=90)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["check","apply","status"])
    parser.add_argument("--retry-failed",action="store_true",help="Retry the same failed release after IT review")
    args=parser.parse_args()
    require(sys.platform.startswith("linux") and os.geteuid()==0,"Administrator on Linux required")
    os.umask(0o077)
    updater=Updater(ROOT,STATE)
    require(STATE.stat().st_uid==0 and not STATE.is_symlink() and STATE.stat().st_mode&0o077==0,
            "Updater state must be administrator only")
    require(ROOT.stat().st_uid==0 and ROOT.stat().st_mode&0o022==0 and not ROOT.is_symlink(),
            "Production checkout must be administrator-owned")
    with (STATE/"lock").open("w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        result=updater.status() if args.mode=="status" else updater.apply(args.mode,service_data,healthy,restart,args.retry_failed)
        print(json.dumps(result,ensure_ascii=False))
        return 1 if result.get("result")=="rolled_back" else 0

if __name__=="__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("Update stopped:", str(exc) if isinstance(exc,UpdateError) else type(exc).__name__, file=sys.stderr)
        sys.exit(1)
