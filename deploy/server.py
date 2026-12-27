#!/usr/bin/env python3
"""Dedicated work-only self-hosted backend, stdlib Python and SQLite."""
import argparse, getpass, hashlib, hmac, json, logging, mimetypes, os, re, secrets, sqlite3, time, uuid
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit
from http.cookies import SimpleCookie
try:
    from regional_sales import current_sales,update_actuals,crm_snapshot
except ModuleNotFoundError:
    from deploy.regional_sales import current_sales,update_actuals,crm_snapshot
BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("SHIXU_DATA", str(BASE/"data")))
DB = DATA/"work.sqlite3"
PUBLIC = BASE/"public"
ALLOW_HTTP = os.environ.get("SHIXU_ALLOW_HTTP", "0") == "1"
def db():
    c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; return c
def ms(): return int(time.time()*1000)
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def hashpass(p,salt): return hashlib.pbkdf2_hmac("sha256",p.encode(),salt,600000).hex()
def init():
    DATA.mkdir(parents=True,exist_ok=True,mode=0o700)
    os.chmod(DATA,0o700)
    with db() as c:
        c.executescript("""PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,role TEXT NOT NULL,salt TEXT,passhash TEXT);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user TEXT NOT NULL,expiry INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS account_credential_origin(id TEXT PRIMARY KEY,fingerprint TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,updated INTEGER NOT NULL,data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS task_audit(id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT NOT NULL,actor TEXT NOT NULL,action TEXT NOT NULL,at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS report(id INTEGER PRIMARY KEY CHECK(id=1),generated INTEGER NOT NULL,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS attempts(key TEXT PRIMARY KEY,n INTEGER NOT NULL,until INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS usage_daily(day TEXT NOT NULL,event TEXT NOT NULL,n INTEGER NOT NULL,PRIMARY KEY(day,event));""")
        snapshot=DATA/"report.json"
        if snapshot.is_file():
            r=json.loads(snapshot.read_text()); valid_report(r,False)
            c.execute("INSERT OR IGNORE INTO report VALUES(1,?,?)",(r["generated"],json.dumps(r,ensure_ascii=False)))
    os.chmod(DB,0o600)
def usage(c,event):
    import datetime
    day=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()
    try:c.execute("INSERT INTO usage_daily VALUES(?,?,1) ON CONFLICT(day,event) DO UPDATE SET n=n+1",(day,event))
    except sqlite3.Error:pass
def usage_summary(c):
    import datetime
    start=(datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()-datetime.timedelta(days=7)).isoformat()
    return {"since":start,"counts":[dict(r) for r in c.execute("SELECT day,event,n FROM usage_daily WHERE day>=? ORDER BY day,event",(start,))]}
def valid_report(r,fresh=True):
    assert isinstance(r,dict) and set(r)=={"generated","excluded","items","days"}
    assert type(r["generated"]) is int and (not fresh or abs(ms()-r["generated"])<=900000)
    def count(x): return type(x) is int and 0<=x<=1000000
    def date(x): return isinstance(x,str) and re.fullmatch(r"\d{4}-\d\d-\d\d",x)
    def brief(x,n): return isinstance(x,str) and len(x)<=n and not re.search(r"https?:|@|\d{9}|[\\/\r\n]",x,re.I)
    assert count(r["excluded"]) and isinstance(r["days"],list) and len(r["days"])<=370 and isinstance(r["items"],list) and len(r["items"])<=1000
    refs=set(); dates=set()
    for x in r["days"]:
        assert set(x)=={"date","outputs","sales"} and date(x["date"]) and x["date"] not in dates and count(x["outputs"])
        dates.add(x["date"]); assert isinstance(x["sales"],list) and len(x["sales"])==4 and all(isinstance(y,list) and len(y)==6 and all(count(n) for n in y) for y in x["sales"])
    for x in r["items"]:
        assert set(x)=={"ref","title","owner","next","date","clock","kind","state","urgent"} and re.fullmatch(r"T\d{3,6}|W[0-9A-Z-]{2,24}",x["ref"]) and x["ref"] not in refs
        refs.add(x["ref"]); assert brief(x["title"],48) and brief(x["owner"],22) and brief(x["next"],64)
        assert x["date"]=="" or date(x["date"]); assert re.fullmatch(r"|(?:[01]\d|2[0-3]):[0-5]\d",x["clock"])
        assert x["kind"] in ("task","meeting","visit") and x["state"] in ("todo","active","blocked","review","done") and type(x["urgent"]) is bool
def valid_task_fields(x):
    assert isinstance(x,dict) and set(x)=={"project","title","owner","next","notes","priority","status","due","reminder"}
    assert x["project"]=="work" and x["status"] in ("todo","doing","done") and x["priority"] in ("high","medium","low")
    for k,n in (("title",160),("owner",100),("next",500),("notes",3000)):
        assert isinstance(x[k],str) and len(x[k])<=n
    assert x["title"].strip()
    for k in ("due","reminder"):
        assert x[k] is None or (type(x[k]) is int and 0<=x[k]<=4102444800000)
    return {**x,"title":x["title"].strip()}
class Handler(BaseHTTPRequestHandler):
    server_version="Shixu"
    def log_message(self,fmt,*args): pass
    def answer(self,status,body,ctype="application/json; charset=utf-8",extra=()):
        if isinstance(body,dict): body=json.dumps(body,ensure_ascii=False,separators=(",",":")).encode()
        elif isinstance(body,str): body=body.encode()
        self.send_response(status); self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(body)));self.send_header("Cache-Control","private, no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer");self.send_header("X-Frame-Options","DENY");self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");self.send_header("X-Robots-Tag","noindex, nofollow")
        for k,v in extra:self.send_header(k,v)
        self.end_headers(); self.wfile.write(body)
    def error(self,status,msg): self.answer(status,{"error":msg})
    def secure(self): return self.headers.get("X-Forwarded-Proto")=="https"
    def transport_allowed(self): return self.secure() or ALLOW_HTTP
    def cookie_name(self): return "__Host-shixu" if self.secure() else "shixu-http"
    def cookie_value(self,value,age):
        secure=" Secure;" if self.secure() else ""
        return f"{self.cookie_name()}={value}; Path=/;{secure} HttpOnly; SameSite=Strict; Max-Age={age}"
    def session(self,c):
        if not self.transport_allowed(): return None
        try:
            jar=SimpleCookie(self.headers.get("Cookie","")); token=jar[self.cookie_name()].value
            return c.execute("SELECT u.id,u.role FROM sessions s JOIN users u ON s.user=u.id WHERE s.token=? AND s.expiry>? AND u.passhash IS NOT NULL",(digest(token),ms())).fetchone()
        except (KeyError,ValueError): return None
    def jsonbody(self):
        n=int(self.headers.get("Content-Length","-1"));assert 0<=n<=450000 and self.headers.get("Content-Type","").split(";")[0]=="application/json"
        return json.loads(self.rfile.read(n))
    def all(self,c):
        r=c.execute("SELECT payload FROM report WHERE id=1").fetchone()
        return {"tasks":[json.loads(i[0]) for i in c.execute("SELECT data FROM tasks ORDER BY updated DESC")],"report":json.loads(r[0]) if r else None,"regionalSales":current_sales(DATA,c),"crm":crm_snapshot(DATA,c)}
    def do_GET(self):
        p=urlsplit(self.path).path
        if p=="/health": return self.answer(200,{"ok":True})
        if not self.transport_allowed(): return self.error(426,"需要 HTTPS 安全连接或管理员明确启用的受控 HTTP 模式")
        if p.startswith("/api/"):
            with db() as c:
                who=self.session(c)
                if p=="/api/session":return self.answer(200,{"role":who["role"] if who else "guest"})
                if not who:return self.error(401,"请登录后重试")
                if p=="/api/usage":
                    if who["role"]!="owner":return self.error(403,"仅管理员可查看使用统计")
                    return self.answer(200,usage_summary(c))
                if p=="/api/tasks":
                    if urlsplit(self.path).query=="initial=1":usage(c,"dashboard_open");c.commit()
                    return self.answer(200,self.all(c))
                return self.error(404,"未找到")
        if p=="/signout-with-chatgpt": return self.answer(303,"",extra=(("Location","/"),))
        if p=="/":p="/index.html"
        f=(PUBLIC/p.lstrip("/")).resolve()
        if PUBLIC.resolve() not in f.parents or not f.is_file():return self.error(404,"未找到")
        self.answer(200,f.read_bytes(),mimetypes.guess_type(str(f))[0] or "application/octet-stream")
    def do_POST(self):
        if not self.transport_allowed():return self.error(426,"需要 HTTPS 安全连接或管理员明确启用的受控 HTTP 模式")
        p=urlsplit(self.path).path
        try:
            with db() as c:
                c.execute("BEGIN IMMEDIATE")
                if p in ("/api/work-sync","/api/regional-sales-sync"):
                    token=self.headers.get("Authorization","").removeprefix("Bearer ")
                    stored=c.execute("SELECT value FROM settings WHERE name='sync_hash'").fetchone()
                    if not token or not stored or not hmac.compare_digest(stored[0],digest(token)) or self.headers.get("Origin"):return self.error(403,"service only")
                    data=self.jsonbody()
                    if p=="/api/regional-sales-sync":
                        if self.headers.get("Sec-Fetch-Site") or self.headers.get("X-Forwarded-For") or self.session(c):return self.error(403,"service only")
                        if not update_actuals(DATA,c,data,ms()):return self.error(409,"stale or incomplete")
                        usage(c,"crm_snapshot");c.commit();return self.answer(200,{"verified":True,"generated":data["generated"],**({"projects":len(data["projects"])} if "projects" in data else {})})
                    valid_report(data);old=c.execute("SELECT generated FROM report WHERE id=1").fetchone()
                    if old and old[0]>=data["generated"]:return self.error(409,"stale")
                    c.execute("INSERT INTO report VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET generated=excluded.generated,payload=excluded.payload",(data["generated"],json.dumps(data,ensure_ascii=False)))
                    usage(c,"work_snapshot");c.commit(); return self.answer(200,{"verified":True,"generated":data["generated"],"items":len(data["items"]),"days":len(data["days"])})
                if self.headers.get("x-shixu")!="1" or self.headers.get("Sec-Fetch-Site")=="cross-site":return self.error(403,"无效请求")
                if p=="/api/login":
                    data=self.jsonbody();a=str(data.get("account","")).strip().lower();pw=str(data.get("password",""))
                    if len(a)>120 or not 1<=len(pw)<=200:return self.error(400,"登录信息无效")
                    k=digest(a);row=c.execute("SELECT n,until FROM attempts WHERE key=?",(k,)).fetchone()
                    if row and row[0]>=8 and row[1]>ms():return self.error(429,"尝试过多，请稍后重试")
                    u=c.execute("SELECT * FROM users WHERE id=? OR email=?",(a,a)).fetchone()
                    salt=bytes.fromhex(u["salt"]) if u and u["salt"] else b"\0"*16
                    ok=hmac.compare_digest(hashpass(pw,salt),u["passhash"] if u and u["passhash"] else "0"*64)
                    if not ok:
                        n=(row[0]+1) if row and row[1]>ms() else 1
                        c.execute("INSERT INTO attempts VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET n=excluded.n,until=excluded.until",(k,n,ms()+900000));c.commit();return self.error(401,"账号或密码错误")
                    c.execute("DELETE FROM attempts WHERE key=?",(k,));c.execute("DELETE FROM sessions WHERE expiry<?",(ms(),))
                    t=secrets.token_urlsafe(32);c.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(t),u["id"],ms()+28800000))
                    usage(c,"login_success");c.commit(); return self.answer(200,{"role":u["role"]},extra=(("Set-Cookie",self.cookie_value(t,28800)),))
                who=self.session(c)
                if not who:return self.error(401,"请登录后重试")
                if p=="/api/password":
                    x=self.jsonbody();assert set(x)=={"current","new"} and isinstance(x["current"],str) and isinstance(x["new"],str)
                    current,new=x["current"],x["new"]
                    if not 1<=len(current)<=200 or not 12<=len(new)<=200 or current==new:return self.error(400,"新密码应至少12个字符且不同于当前密码")
                    k=digest("password-change:"+who["id"]);attempt=c.execute("SELECT n,until FROM attempts WHERE key=?",(k,)).fetchone();now=ms()
                    if attempt and attempt[0]>=5 and attempt[1]>now:return self.error(429,"尝试过多，请稍后再试")
                    u=c.execute("SELECT salt,passhash FROM users WHERE id=?",(who["id"],)).fetchone()
                    if not hmac.compare_digest(hashpass(current,bytes.fromhex(u["salt"])),u["passhash"]):
                        n=attempt[0]+1 if attempt and attempt[1]>now else 1
                        c.execute("INSERT OR REPLACE INTO attempts VALUES(?,?,?)",(k,n,now+900000));c.commit();return self.error(401,"当前密码错误")
                    origin=digest(u["salt"]+":"+u["passhash"])
                    c.execute("INSERT OR IGNORE INTO account_credential_origin VALUES(?,?)",(who["id"],origin))
                    salt=secrets.token_bytes(16);c.execute("UPDATE users SET salt=?,passhash=? WHERE id=?",(salt.hex(),hashpass(new,salt),who["id"]))
                    c.execute("DELETE FROM sessions WHERE user=?",(who["id"],));c.execute("DELETE FROM attempts WHERE key=?",(k,));c.commit()
                    return self.answer(200,{"ok":True},extra=(("Set-Cookie",self.cookie_value("",0)),))
                if p=="/api/logout":
                    jar=SimpleCookie(self.headers.get("Cookie",""));c.execute("DELETE FROM sessions WHERE token=?",(digest(jar[self.cookie_name()].value),))
                    c.commit(); return self.answer(200,{"ok":True},extra=(("Set-Cookie",self.cookie_value("",0)),))
                if p!="/api/tasks":return self.error(404,"未找到")
                x=self.jsonbody();op=x.get("op")
                if op=="open":return self.answer(200,self.all(c))
                if who["role"] not in ("owner","editor"):return self.error(403,"当前账号仅有查看权限")
                if op not in ("create","save"):return self.error(403,"仅可创建和编辑工作站自有事项；CRM 数据只读")
                fields=valid_task_fields(x["data"]);now=ms()
                if op=="create":
                    assert set(x)=={"op","data"}
                    task_id="manual-"+uuid.uuid4().hex; task={**fields,"id":task_id,"created":now,"updated":now,"completed":now if fields["status"]=="done" else None,"sample":False}
                    c.execute("INSERT INTO tasks VALUES(?,?,?)",(task_id,now,json.dumps(task,ensure_ascii=False)))
                else:
                    assert set(x)=={"op","id","updated","data"} and isinstance(x["id"],str) and type(x["updated"]) is int
                    task_id=x["id"];row=c.execute("SELECT updated,data FROM tasks WHERE id=?",(task_id,)).fetchone()
                    if not row:return self.error(404,"只可编辑工作站自有事项")
                    if row["updated"]!=x["updated"]:return self.error(409,"事项已更新，请刷新后重试")
                    old=json.loads(row["data"]);now=max(now,row["updated"]+1)
                    task={**fields,"id":task_id,"created":old["created"],"updated":now,"completed":(old.get("completed") or now) if fields["status"]=="done" else None,"sample":False}
                    c.execute("UPDATE tasks SET updated=?,data=? WHERE id=?",(now,json.dumps(task,ensure_ascii=False),task_id))
                c.execute("INSERT INTO task_audit(task_id,actor,action,at) VALUES(?,?,?,?)",(task_id,who["id"],op,now));usage(c,"task_"+op);c.commit()
                return self.answer(200,{"task":task})
        except (AssertionError,KeyError,ValueError,TypeError,AttributeError):return self.error(400,"请求字段或格式不正确")
        except sqlite3.Error as e:
            code=getattr(e,"sqlite_errorname",type(e).__name__)
            logging.getLogger("shixu").warning("Database operation failed: %s",code)
            if code.startswith("SQLITE_READONLY") or "readonly" in str(e).lower():return self.error(503,"账号数据库无法写入，请联系管理员修复权限")
            if code.startswith(("SQLITE_BUSY","SQLITE_LOCKED")) or "locked" in str(e).lower():return self.error(503,"账号数据库暂时被占用，请稍后重试")
            return self.error(503,"后台数据库暂时无法保存，请联系管理员查看日志")
def main():
    os.umask(0o077); p=argparse.ArgumentParser();p.add_argument("action",choices=["serve","init","add-user","set-password","sync-token"]);p.add_argument("account",nargs="?");p.add_argument("--email");p.add_argument("--role",choices=["owner","editor","viewer"],default="viewer");p.add_argument("--port",type=int,default=18083);a=p.parse_args();init()
    if a.action=="init":print("Initialized. Accounts disabled until password setup.");return
    if a.action=="add-user":
        assert a.account and re.fullmatch(r"[A-Za-z0-9_-]{1,32}",a.account),"invalid account"
        assert a.email and len(a.email)<=120 and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",a.email),"invalid email"
        with db() as c: c.execute("INSERT INTO users(id,email,role) VALUES(?,?,?)",(a.account.lower(),a.email.lower(),a.role))
        print("Account registered, password must be set separately.");return
    if a.action=="set-password":
        with db() as c: assert c.execute("SELECT 1 FROM users WHERE id=?",(a.account,)).fetchone(),"unknown account"
        password=getpass.getpass("New password (12+ characters): ");assert 12<=len(password)<=200 and password==getpass.getpass("Confirm: "),"password mismatch or length"
        salt=secrets.token_bytes(16)
        with db() as c:c.execute("UPDATE users SET salt=?,passhash=? WHERE id=?",(salt.hex(),hashpass(password,salt),a.account));c.execute("DELETE FROM sessions WHERE user=?",(a.account,));c.execute("DELETE FROM account_credential_origin WHERE id=?",(a.account,))
        print("Account activated.");return
    if a.action=="sync-token":
        token=secrets.token_urlsafe(40)
        with db() as c:c.execute("INSERT OR REPLACE INTO settings VALUES('sync_hash',?)",(digest(token),))
        print(token);return
    ThreadingHTTPServer(("127.0.0.1",a.port),Handler).serve_forever()
if __name__=="__main__":main()
