# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import os,tempfile,unittest
from pathlib import Path
import app,connect_api
class ConnectTest(unittest.TestCase):
 def test_ingest(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as d:
   app.DB=Path(d)/'db.sqlite';connect_api.install(app)
   token=connect_api.manage(app,{'action':'pair'})['token'];h={'Authorization':'Bearer '+token};ev={'id':'a'*64,'time':'2026-12-08T05:20:21.009Z','kind':'location','code':'RR_CRU_LEO'};body={'version':'1.0.0','log_ok':True,'events':[ev]}
   self.assertEqual(connect_api.ingest(app,{},body)[1],401);self.assertEqual(connect_api.ingest(app,h,body)[1],200);self.assertEqual(connect_api.ingest(app,h,body)[1],200);s=connect_api.get_status(app);self.assertEqual(s['count'],1);self.assertTrue(s['online']);self.assertEqual(s['state']['location']['code'],'RR_CRU_LEO');connect_api.manage(app,{'action':'revoke'});self.assertEqual(connect_api.ingest(app,h,body)[1],401)
  app.DB=old
if __name__=='__main__':unittest.main()
