from test_regional_sales import sample as regional_sample
import importlib.util, pathlib, tempfile, os, unittest, threading, http.client, json, secrets, datetime
from unittest.mock import patch
from regional_sales import public_sales
ROOT=pathlib.Path(__file__).resolve().parent
class Test(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();os.environ["SHIXU_DATA"]=self.temp.name
        self.fxpatch=patch("regional_sales.latest_fx",return_value=None);self.fxpatch.start();self.addCleanup(self.fxpatch.stop)
        spec=importlib.util.spec_from_file_location("shixu_server",ROOT/"server.py");self.m=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.m);self.m.init()
        self.pw=secrets.token_urlsafe(18);self.sync=secrets.token_urlsafe(30)
        with self.m.db() as c:
            for account,role in (("test-owner","owner"),("test-viewer","viewer"),("test-editor","editor")):
                salt=secrets.token_bytes(16);c.execute("INSERT INTO users(id,email,role,salt,passhash) VALUES(?,?,?,?,?)",(account,account+"@example.invalid",role,salt.hex(),self.m.hashpass(self.pw,salt)))
            sample={"generated":self.m.ms()-1000,"excluded":0,"days":[],"items":[{"ref":"T001","title":"示例事项","owner":"示例岗位","next":"示例核查","date":"","clock":"","kind":"task","state":"todo","urgent":False}]}
            self.m.valid_report(sample,False);c.execute("INSERT INTO report VALUES(1,?,?)",(sample["generated"],json.dumps(sample)))
            c.execute("INSERT INTO settings VALUES('sync_hash',?)",(self.m.digest(self.sync),))
        self.server=self.m.ThreadingHTTPServer(("127.0.0.1",0),self.m.Handler);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):self.server.shutdown();self.server.server_close();self.temp.cleanup()
    def req(self,method,path,body=None,cookie=None,secure=True,token=None):
        h={"x-shixu":"1"}
        if secure:h["X-Forwarded-Proto"]="https"
        if cookie:h["Cookie"]=cookie
        if token:h["Authorization"]="Bearer "+token
        if body is not None:h["Content-Type"]="application/json";body=json.dumps(body)
        c=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=5);c.request(method,path,body,h);r=c.getresponse();b=r.read();cookie=r.getheader("Set-Cookie");status=r.status;c.close();return status,b,cookie
    def test_roles_and_sync(self):
        self.assertEqual(self.req("GET","/health",secure=False)[0],200)
        self.assertEqual(self.req("GET","/api/tasks",secure=False)[0],426)
        self.assertEqual(self.req("GET","/api/tasks")[0],401)
        self.assertEqual(self.req("POST","/api/login",{"account":"test-owner","password":self.pw},secure=False)[0],426)
        s,b,cookie=self.req("POST","/api/login",{"account":"test-owner","password":self.pw});self.assertEqual(s,200);self.assertIn("Secure",cookie);owner=cookie.split(";")[0]
        s,b,cookie=self.req("POST","/api/login",{"account":"test-viewer","password":self.pw});self.assertEqual(s,200);viewer=cookie.split(";")[0]
        status,data,_=self.req("GET","/api/tasks",cookie=viewer);self.assertEqual(status,200);report=json.loads(data)["report"];self.assertEqual(len(report["items"]),1);self.assertIsNone(json.loads(data)["regionalSales"])
        kpi=regional_sample();kpi["year"]=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).year;(pathlib.Path(self.temp.name)/"regional-sales.json").write_text(json.dumps(kpi))
        self.assertEqual(self.req("GET","/api/tasks")[0],401)
        self.assertEqual(json.loads(self.req("GET","/api/tasks",cookie=viewer)[1])["regionalSales"],{**public_sales(kpi),"fxQuote":None})
        self.assertEqual(self.req("GET","/api/tasks?initial=1",cookie=owner)[0],200)
        self.assertEqual(self.req("GET","/api/usage",cookie=viewer)[0],403)
        self.assertEqual(self.req("GET","/api/usage")[0],401)
        self.assertEqual(sum(r["n"] for r in json.loads(self.req("GET","/api/usage",cookie=owner)[1])["counts"] if r["event"]=="dashboard_open"),1)
        today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()
        a={"year":kpi["year"],"generated":self.m.ms(),"regions":[{"id":r["id"],"actual":1000,"actualMW":0.5,"actualAsOf":today} for r in kpi["regions"]]}
        self.assertEqual(self.req("POST","/api/regional-sales-sync",a,cookie=viewer)[0],403)
        self.assertEqual(self.req("POST","/api/regional-sales-sync",a,token=self.sync)[0],200)
        loaded=json.loads(self.req("GET","/api/tasks",cookie=viewer)[1])["regionalSales"]
        self.assertEqual(loaded["regions"][0]["actual"],1000);self.assertEqual(loaded["regions"][0]["actualMW"],0.5)
        self.assertEqual(self.req("POST","/api/regional-sales-sync",a,token=self.sync)[0],409)
        self.assertEqual(self.req("GET","/regional-sales.json",cookie=viewer)[0],404)
        fields={"project":"work","title":"Test","owner":"","next":"","notes":"","priority":"medium","status":"todo","due":None,"reminder":None}
        self.assertEqual(self.req("POST","/api/tasks",{"op":"create","data":fields},viewer)[0],403)
        s,b,cookie=self.req("POST","/api/login",{"account":"test-editor","password":self.pw});self.assertEqual(s,200);editor=cookie.split(";")[0]
        s,b,_=self.req("POST","/api/tasks",{"op":"create","data":fields},editor);self.assertEqual(s,200);t=json.loads(b)["task"]
        self.assertEqual(self.req("POST","/api/tasks",{"op":"save","id":t["id"],"updated":t["updated"],"data":fields},viewer)[0],403)
        s,b,_=self.req("POST","/api/tasks",{"op":"save","id":t["id"],"updated":t["updated"],"data":{**fields,"title":"Updated"}},editor);self.assertEqual(s,200)
        self.assertEqual(self.req("POST","/api/tasks",{"op":"save","id":t["id"],"updated":t["updated"],"data":fields},editor)[0],409)
        self.assertEqual(self.req("POST","/api/tasks",{"op":"save","id":"ledger-T001","updated":0,"data":fields},editor)[0],404)
        self.assertEqual(self.req("POST","/api/tasks",{"op":"create","data":{**fields,"project":"private"}},editor)[0],400)
        self.assertEqual(self.req("POST","/api/tasks",{"op":"create","data":fields},owner)[0],200)
        self.assertEqual(self.req("POST","/api/tasks",{"op":"delete","id":"test","updated":0},owner)[0],403)
        self.assertEqual(self.req("POST","/api/work-sync",report,cookie=editor)[0],403)
        with self.m.db() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM task_audit").fetchone()[0],3)
        report["generated"]=max(self.m.ms(),report["generated"]+1)
        self.assertEqual(self.req("POST","/api/work-sync",report,token="wrong")[0],403)
        self.assertEqual(self.req("POST","/api/work-sync",report,token=self.sync)[0],200)
        self.assertEqual(self.req("POST","/api/work-sync",report,token=self.sync)[0],409)
        self.assertEqual(self.req("POST","/api/logout",cookie=owner)[0],200)
        self.assertEqual(self.req("GET","/api/tasks",cookie=owner)[0],401)
        replacement="synthetic-new-password-123"
        self.assertEqual(self.req("POST","/api/password",{"current":"wrong","new":replacement},editor)[0],401)
        self.assertEqual(self.req("POST","/api/password",{"current":self.pw,"new":"short"},editor)[0],400)
        self.assertEqual(self.req("POST","/api/password",{"current":self.pw,"new":replacement},editor,secure=False)[0],426)
        self.assertEqual(self.req("POST","/api/password",{"current":self.pw,"new":replacement},editor)[0],200)
        self.assertEqual(self.req("GET","/api/tasks",cookie=editor)[0],401)
        self.assertEqual(self.req("POST","/api/login",{"account":"test-editor","password":self.pw})[0],401)
        self.assertEqual(self.req("POST","/api/login",{"account":"test-editor","password":replacement})[0],200)
        self.assertEqual(self.req("GET","/")[0],200)
    def test_crm_sales_closure(self):
        import copy
        today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()
        kpi=regional_sample();kpi["year"]=int(today[:4]);(pathlib.Path(self.temp.name)/"regional-sales.json").write_text(json.dumps(kpi))
        status,_,cookie=self.req("POST","/api/login",{"account":"test-editor","password":self.pw});self.assertEqual(status,200);editor=cookie.split(";")[0]
        get=lambda:json.loads(self.req("GET","/api/tasks",cookie=editor)[1])
        self.assertEqual(get()["crm"],{"aggregateAt":None,"projectsAt":None,"projects":None})
        a={"year":kpi["year"],"generated":self.m.ms(),"regions":[{"id":r["id"],"actual":1000,"actualMW":0.5,"actualAsOf":today} for r in kpi["regions"]]}
        row={"ref":"TEST-01","region":"hq","stage":"lead","owner":"测试销售","next":"确认客户需求","due":today,"blocked":False}
        def submit(rows,stage=None):
            import time
            time.sleep(.005)
            a["generated"]=self.m.ms()
            if rows is not None:a["projects"]=rows
            else:a.pop("projects",None)
            return self.req("POST","/api/regional-sales-sync",a,token=self.sync)
        self.assertEqual(submit([row])[0],200)
        first=get()["crm"];self.assertEqual(first["projects"],[row])
        self.assertEqual(self.req("GET","/api/tasks")[0],401)
        for stage in ("qualified","solution","negotiation","tender","won","lost","quote","contract","delivery","collection","closed"):
            row["stage"]=stage;row["next"]="测试下一步" if stage not in ("won","lost","closed") else "";row["due"]=today if stage not in ("won","lost","closed") else None
            status,b,_=submit([row]);self.assertEqual(status,200);self.assertEqual(json.loads(b)["projects"],1)
            x=get();self.assertEqual(x["crm"]["projects"][0]["stage"],stage)
            self.assertEqual(x["regionalSales"]["regions"][0]["actual"],1000)
        last=get()["crm"]
        self.assertEqual(submit([{**row,"stage":"unsupported"}])[0],400);self.assertEqual(get()["crm"],last)
        self.assertEqual(submit([row,dict(row)])[0],400);self.assertEqual(get()["crm"], last)
        self.assertEqual(submit([{**row,"next":"test@example.invalid"}])[0],400);self.assertEqual(get()["crm"],last)
        self.assertEqual(submit(None)[0],200);after=get()["crm"]
        self.assertGreater(after["aggregateAt"],last["aggregateAt"]);self.assertEqual(after["projectsAt"],last["projectsAt"])
        self.assertEqual(after["projects"],last["projects"])
        self.assertEqual(submit([])[0],200);self.assertEqual(get()["crm"]["projects"],[])
        self.assertEqual(self.req("POST","/api/regional-sales-sync",a,token="wrong")[0],403)
        self.assertEqual(self.req("POST","/api/regional-sales-sync",a,token=self.sync)[0],409)
        self.assertEqual(self.req("POST","/api/regional-sales-sync",a,cookie=editor)[0],403)
        self.assertEqual(len(get()["report"]["items"]),1)
    def test_opt_in_http(self):
        self.m.ALLOW_HTTP=True
        s,b,cookie=self.req("POST","/api/login",{"account":"test-owner","password":self.pw},secure=False)
        self.assertEqual(s,200);self.assertTrue(cookie.startswith("shixu-http="));self.assertIn("HttpOnly",cookie);self.assertIn("SameSite=Strict",cookie);self.assertNotIn("Secure",cookie)
        http_cookie=cookie.split(";")[0];self.assertEqual(self.req("GET","/api/tasks",cookie=http_cookie,secure=False)[0],200)
        self.assertEqual(self.req("GET","/api/tasks",cookie=http_cookie,secure=True)[0],401)
        replacement="new-http-mode-test-123";self.assertEqual(self.req("POST","/api/password",{"current":self.pw,"new":replacement},cookie=http_cookie,secure=False)[0],200)
        self.assertEqual(self.req("GET","/api/tasks",cookie=http_cookie,secure=False)[0],401)
        self.assertEqual(self.req("POST","/api/login",{"account":"test-owner","password":replacement},secure=False)[0],200)
if __name__=="__main__":unittest.main(verbosity=2)
