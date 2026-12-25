"""Private regional targets and verified CRM summary, separate from the public code."""
import datetime,json,math
from pathlib import Path

REGIONS=("hq","sea","spanish","us")
def valid_sales(x):
    def num(n): return type(n) in (int,float) and math.isfinite(n) and 0<=n<=10**12
    def day(d): return isinstance(d,str) and len(d)==10 and datetime.date.fromisoformat(d).isoformat()==d
    assert isinstance(x,dict) and set(x)=={"year","fx","asOf","baselineDate","regions"}
    assert type(x["year"]) is int and 2000<=x["year"]<=2100
    assert num(x["fx"]) and x["fx"]>0 and day(x["asOf"]) and day(x["baselineDate"])
    assert isinstance(x["regions"],list) and len(x["regions"])==4
    assert tuple(r["id"] for r in x["regions"])==REGIONS
    for r in x["regions"]:
        assert set(r)=={"id","owner","scope","currency","minimum","stretch","minimumMW","stretchMW","actual","actualMW","actualAsOf","baseline","issues"}
        assert r["currency"]==("USD" if r["id"]=="us" else "CNY")
        assert all(isinstance(r[k],str) and 0<len(r[k])<=160 for k in ("owner","scope"))
        assert all(num(r[k]) and r[k]>0 for k in ("minimum","stretch","minimumMW","stretchMW"))
        assert r["stretch"]>=r["minimum"] and r["stretchMW"]>=r["minimumMW"]
        assert (r["actual"] is None or num(r["actual"])) and (r["actualMW"] is None or num(r["actualMW"]))
        if r["actualAsOf"] is None: assert r["actual"] is None and r["actualMW"] is None
        else: assert day(r["actualAsOf"]) and r["actualAsOf"][:4]==str(x["year"])
        assert isinstance(r["baseline"],list) and len(r["baseline"])==6 and all(type(n) is int and 0<=n<=1000000 for n in r["baseline"])
        assert isinstance(r["issues"],list) and len(r["issues"])<=6 and all(isinstance(t,str) and 0<len(t)<=300 for t in r["issues"])
    return x

def load_sales(data):
    p=Path(data)/"regional-sales.json"
    if not p.exists(): return None
    try:
        if p.stat().st_size>100000: return None
        return valid_sales(json.loads(p.read_text(encoding="utf-8")))
    except (AssertionError,ValueError,TypeError,KeyError,OSError,OverflowError): return None

def install(source, dest, uid, gid):
    import os,tempfile
    source=Path(source)
    if source.stat().st_size>100000: raise ValueError("Summary file too large")
    x=valid_sales(json.loads(source.read_text(encoding="utf-8")))
    dest=Path(dest).resolve()
    if not (dest/"work.sqlite3").is_file(): raise ValueError("Existing work database not found; refusing to create another data directory")
    p=dest/"regional-sales.json"
    payload=json.dumps(x,ensure_ascii=False,indent=2)+"\n"
    if p.exists():
        if p.read_text(encoding="utf-8")==payload: return "unchanged"
        raise ValueError("Existing regional sales data differs; preserve it and stop. Review before replacing.")
    fd,tmp=tempfile.mkstemp(prefix=".regional-sales-",dir=dest)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            f.write(payload);f.flush();os.fsync(f.fileno());os.fchown(f.fileno(),uid,gid);os.fchmod(f.fileno(),0o600)
        # Atomic no-overwrite installation.
        os.link(tmp,p)
    finally:
        os.unlink(tmp)
    return "installed"

if __name__=="__main__":
    import argparse,os,sys
    from activate_accounts import real_service
    p=argparse.ArgumentParser(description="Install initial regional sales summary without modifying accounts, tasks or database")
    p.add_argument("source");p.add_argument("--pid",type=int);a=p.parse_args()
    if not sys.platform.startswith("linux") or os.geteuid()!=0: p.error("Run using sudo on the Linux dashboard server")
    try:
        _,data,uid,gid,_=real_service(a.pid)
        print(install(a.source,data,uid,gid))
    except Exception as e:
        print("Regional sales import stopped:",type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
