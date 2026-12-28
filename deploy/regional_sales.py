"""Private regional sales config, verified aggregates, and public-quote conversion."""
import datetime,json,math,os,re,tempfile,threading,time,urllib.request
from pathlib import Path
REGIONS=("hq","sea","spanish","us")
FX_URL="https://biquote.io/api/latest?symbols=USDCNY"
FX_LOCK=threading.Lock()
def num(n):return type(n) in (int,float) and math.isfinite(n) and 0<=n<=10**12
def day(d):
    try:return isinstance(d,str) and len(d)==10 and datetime.date.fromisoformat(d).isoformat()==d
    except ValueError:return False
def quote_time(q):
    return datetime.datetime.fromisoformat(q["at"].replace("Z","+00:00")).timestamp()
def valid_quote(q):
    try:return isinstance(q,dict) and set(q)=={"rate","at","source","stale"} and num(q["rate"]) and 1<q["rate"]<20 and isinstance(q["at"],str) and quote_time(q)<=time.time()+60 and q["source"]=="Biquote" and type(q["stale"]) is bool
    except (TypeError,ValueError,KeyError,OverflowError):return False
def valid_sales(x):
    required={"year","fx","asOf","baselineDate","regions"}
    assert isinstance(x,dict) and required<=set(x)<=required|{"fxQuote"}
    assert type(x["year"]) is int and 2000<=x["year"]<=2100
    assert num(x["fx"]) and x["fx"]>0 and day(x["asOf"]) and day(x["baselineDate"])
    assert x.get("fxQuote") is None or valid_quote(x["fxQuote"])
    assert isinstance(x["regions"],list) and len(x["regions"])==4
    assert tuple(r["id"] for r in x["regions"])==REGIONS
    for r in x["regions"]:
        required={"id","owner","scope","currency","minimum","minimumMW","actual","actualMW","actualAsOf","baseline","issues"}
        assert required<=set(r)<=required|{"company","stretch","stretchMW"}
        assert r["currency"]==("USD" if r["id"]=="us" else "CNY")
        assert all(isinstance(r[k],str) and 0<len(r[k])<=160 for k in ("owner","scope"))
        assert "company" not in r or isinstance(r["company"],str) and 0<len(r["company"])<=80
        assert all(num(r[k]) and r[k]>0 for k in ("minimum","minimumMW"))
        assert r.get("stretch") is None or num(r["stretch"]) and r["stretch"]>=r["minimum"]
        assert r.get("stretchMW") is None or num(r["stretchMW"]) and r["stretchMW"]>=r["minimumMW"]
        valid_actual(r,x["year"])
        assert isinstance(r["baseline"],list) and len(r["baseline"])==6 and all(type(n) is int and 0<=n<=1000000 for n in r["baseline"])
        assert isinstance(r["issues"],list) and len(r["issues"])<=6 and all(isinstance(t,str) and 0<len(t)<=300 for t in r["issues"])
    return x
def valid_actual(r,year):
    assert (r["actual"] is None or num(r["actual"])) and (r["actualMW"] is None or num(r["actualMW"]))
    if r["actualAsOf"] is None:assert r["actual"] is None and r["actualMW"] is None
    else:assert day(r["actualAsOf"]) and r["actualAsOf"][:4]==str(year)
def load_sales(data):
    p=Path(data)/"regional-sales.json"
    try:
        if not p.is_file() or p.stat().st_size>100000:return None
        return valid_sales(json.loads(p.read_text(encoding="utf-8")))
    except (AssertionError,ValueError,TypeError,KeyError,OSError,OverflowError):return None
def public_sales(x):
    if x is None:return None
    # Baseline targets only; historical internal planning targets never reach the client.
    return {**x,"regions":[{k:v for k,v in r.items() if k not in ("stretch","stretchMW")} for r in x["regions"]]}
def atomic_json(dest,payload,uid=None,gid=None,no_overwrite=False):
    dest=Path(dest)
    fd,tmp=tempfile.mkstemp(prefix=".regional-",dir=dest.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(payload,f,ensure_ascii=False,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
            if uid is not None:os.fchown(f.fileno(),uid,gid)
            os.fchmod(f.fileno(),0o600)
        if no_overwrite:os.link(tmp,dest)
        else:os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def install(source,dest,uid,gid,update_targets=False):
    source=Path(source)
    if source.stat().st_size>100000:raise ValueError("Summary file too large")
    x=valid_sales(json.loads(source.read_text(encoding="utf-8")))
    dest=Path(dest).resolve()
    if not (dest/"work.sqlite3").is_file():raise ValueError("Existing work database not found")
    p=dest/"regional-sales.json"
    if p.exists():
        old=valid_sales(json.loads(p.read_text(encoding="utf-8")))
        if old==x:return "unchanged"
        if not update_targets:raise ValueError("Existing regional sales data differs. Use --update-targets for approved update.")
        if old["year"]!=x["year"]:raise ValueError("Existing target year differs; review first")
        # New targets must not reset already verified actuals stored by the original version.
        for prev,new in zip(old["regions"],x["regions"]):
            if prev["actualAsOf"] and (new["actualAsOf"] is None or prev["actualAsOf"]>=new["actualAsOf"]):
                for k in ("actual","actualMW","actualAsOf"):new[k]=prev[k]
        if old==x:return "unchanged"
        if valid_quote(old.get("fxQuote")) and (not valid_quote(x.get("fxQuote")) or quote_time(old["fxQuote"])>quote_time(x["fxQuote"])):x["fxQuote"]=old["fxQuote"]
        atomic_json(dest/"regional-sales.previous.json",old,uid,gid)
        atomic_json(p,x,uid,gid)
        return "updated"
    atomic_json(p,x,uid,gid,no_overwrite=True);return "installed"
def latest_fx(data,seed=None,fetch=None):
    """Only a public currency symbol leaves the server, cached for one minute."""
    if fetch is None:
        def fetch():
            req=urllib.request.Request(FX_URL,headers={"Accept":"application/json","User-Agent":"WorkDashboard/1.0"})
            with urllib.request.urlopen(req,timeout=4) as r:return json.loads(r.read(32768))
    p=Path(data)/"regional-fx-cache.json"
    with FX_LOCK:
        previous=seed if valid_quote(seed) else None
        try:
            cached=json.loads(p.read_text(encoding="utf-8"));q=cached["quote"]
            if valid_quote(q) and (previous is None or quote_time(q)>=quote_time(previous)):previous=q
            if 0<=time.time()-cached["fetched"]<60:return previous
        except (OSError,ValueError,TypeError,KeyError):pass
        try:
            tick=fetch()["USDCNY"]
            if tick["symbol"]!="USDCNY":raise ValueError("wrong currency")
            q={"rate":tick["mid"],"at":tick["timestamp"],"source":"Biquote","stale":bool(tick["stale"] or tick["marketState"]!="open")}
            if not valid_quote(q):raise ValueError("invalid quote")
            q["stale"]=q["stale"] or time.time()-quote_time(q)>600
            result=q if previous is None or quote_time(q)>=quote_time(previous) else {**previous,"stale":True}
        except Exception:result={**previous,"stale":True} if previous else None
        try:atomic_json(p,{"quote":result,"fetched":time.time()})
        except OSError:pass
        return result
def valid_actuals(x,year,now=None):
    assert isinstance(x,dict) and {"year","generated","regions"} <= set(x) <= {"year","generated","regions","projects"} and x["year"]==year
    assert type(x["generated"]) is int and (now is None or abs(now-x["generated"])<=900000)
    assert isinstance(x["regions"],list) and len(x["regions"])==4 and tuple(r["id"] for r in x["regions"])==REGIONS
    for r in x["regions"]:
        assert set(r)=={"id","actual","actualMW","actualAsOf"}
        valid_actual(r,year)
        if now is not None and r["actualAsOf"]:assert r["actualAsOf"]<=datetime.datetime.fromtimestamp(now/1000,datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()
    if "projects" in x:valid_projects(x["projects"])
    return x
ACTUAL_KEY="regional_sales_actuals"
PROJECT_KEY="regional_crm_projects"
STAGES=('lead', 'qualified', 'solution', 'negotiation', 'tender', 'won', 'lost', 'quote', 'contract', 'delivery', 'collection', 'closed')
def valid_projects(rows):
    # Only a compact, non-sensitive management projection; missing actions are visible exceptions.
    assert isinstance(rows,list) and len(rows)<=500
    refs=set()
    for r in rows:
        assert isinstance(r,dict) and set(r)=={"ref","region","stage","owner","next","due","blocked"}
        assert isinstance(r["ref"],str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,60}",r["ref"]) and r["ref"] not in refs
        refs.add(r["ref"])
        assert r["region"] in REGIONS and r["stage"] in STAGES and type(r["blocked"]) is bool
        for k,n in (("owner",60),("next",160)):
            assert isinstance(r[k],str) and len(r[k])<=n and not re.search(r"https?://|@|[\r\n]|\d{9,}",r[k],re.I)
        assert r["due"] is None or day(r["due"])
    return rows
def crm_snapshot(data,c):
    # Independent timestamps prevent a successful KPI-only refresh from disguising an old project snapshot.
    result={"aggregateAt":None,"projectsAt":None,"projects":None}
    base=load_sales(data)
    if not base:return result
    row=c.execute("SELECT value FROM settings WHERE name=?",(ACTUAL_KEY,)).fetchone()
    if row:
        try:result["aggregateAt"]=valid_actuals(json.loads(row[0]),base["year"])["generated"]
        except (AssertionError,ValueError,TypeError,KeyError):pass
    row=c.execute("SELECT value FROM settings WHERE name=?",(PROJECT_KEY,)).fetchone()
    if row:
        try:
            x=json.loads(row[0])
            assert type(x["generated"]) is int and x["year"]==base["year"]
            result.update(projectsAt=x["generated"],projects=valid_projects(x["projects"]))
        except (AssertionError,ValueError,TypeError,KeyError):pass
    return result
def current_sales(data,c,fetch=None):
    x=load_sales(data)
    if not x:return None
    row=c.execute("SELECT value FROM settings WHERE name=?",(ACTUAL_KEY,)).fetchone()
    if row:
        try:
            a=valid_actuals(json.loads(row[0]),x["year"])
            for r,new in zip(x["regions"],a["regions"]):r.update(new)
        except (AssertionError,ValueError,TypeError,KeyError):pass
    x["fxQuote"]=latest_fx(data,x.get("fxQuote"),fetch)
    return public_sales(x)
def update_actuals(data,c,x,now):
    base=load_sales(data);assert base
    valid_actuals(x,base["year"],now)
    row=c.execute("SELECT value FROM settings WHERE name=?",(ACTUAL_KEY,)).fetchone()
    old=valid_actuals(json.loads(row[0]),base["year"]) if row else None
    if old and old["generated"]>=x["generated"]:return False
    previous=old["regions"] if old else base["regions"]
    for p,r in zip(previous,x["regions"]):
        if p["actual"] is not None and r["actual"] is None or p["actualMW"] is not None and r["actualMW"] is None or p["actualAsOf"] and (not r["actualAsOf"] or r["actualAsOf"]<p["actualAsOf"]):return False
    aggregate={k:v for k,v in x.items() if k!="projects"}
    c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(ACTUAL_KEY,json.dumps(aggregate,ensure_ascii=False)))
    if "projects" in x:
        project={"year":x["year"],"generated":x["generated"],"projects":x["projects"]}
        c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",(PROJECT_KEY,json.dumps(project,ensure_ascii=False)))
    return True
if __name__=="__main__":
    import argparse,sys
    from activate_accounts import real_service
    p=argparse.ArgumentParser(description="Install approved baseline targets without modifying accounts, reports or tasks")
    p.add_argument("source");p.add_argument("--pid",type=int);p.add_argument("--update-targets",action="store_true");a=p.parse_args()
    if not sys.platform.startswith("linux") or os.geteuid()!=0:p.error("Run using sudo on the Linux dashboard server")
    try:
        _,data,uid,gid,_=real_service(a.pid)
        print(install(a.source,data,uid,gid,a.update_targets))
    except Exception as e:
        print("Regional sales import stopped:",type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
