import json,os,tempfile,unittest
from pathlib import Path
from regional_sales import valid_sales,load_sales,install,REGIONS
def sample():
    return dict(year=2030,fx=5.5,asOf="2029-12-24",baselineDate="2029-12-24",regions=[
        dict(id=id,owner="Test "+id,scope="Synthetic region",currency="USD" if id=="us" else "CNY",minimum=100000,stretch=200000,minimumMW=1,stretchMW=2,actual=None,actualMW=None,actualAsOf=None,baseline=[1,0,0,0,0,0],issues=["Synthetic test issue"]) for id in REGIONS])
class Test(unittest.TestCase):
    def test_initial_install(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d);(dest/"work.sqlite3").write_bytes(b"original")
            source=dest/"initial.json";x=sample();source.write_text(json.dumps(x))
            self.assertIsNone(load_sales(dest))
            self.assertEqual(install(source,dest,os.getuid(),os.getgid()),"installed")
            self.assertEqual(load_sales(dest),x)
            self.assertEqual(install(source,dest,os.getuid(),os.getgid()),"unchanged")
            x["regions"][0]["actual"]=0;x["regions"][0]["actualAsOf"]="2030-01-01";source.write_text(json.dumps(x))
            with self.assertRaises(ValueError):install(source,dest,os.getuid(),os.getgid())
            self.assertIsNone(load_sales(dest)["regions"][0]["actual"])
            self.assertEqual((dest/"work.sqlite3").read_bytes(),b"original")
    def test_invalid(self):
        x=sample();x["regions"][0]["actual"]=0
        with self.assertRaises(AssertionError): valid_sales(x)
        x["regions"][0]["actualAsOf"]="2030-01-01";self.assertEqual(valid_sales(x),x)
        x["regions"][0]["actualAsOf"]="2029-12-31"
        with self.assertRaises(AssertionError):valid_sales(x)
if __name__=="__main__":unittest.main()
