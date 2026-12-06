# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import os,tempfile,time,datetime,json,unittest
from pathlib import Path
from unittest.mock import patch
import app,core,connected,connect_api
class CoreTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old_db,self.old_data=app.DB,app.DATA;app.DATA=Path(self.tmp.name);app.DB=app.DATA/'db';app.init();connected.install(app);connect_api.install(app);core.install(app)
 def tearDown(self):
  app.DB,app.DATA=self.old_db,self.old_data;self.tmp.cleanup()
 def test_operations(self):
  core.action(app,{'action':'balance','balance':4000000});core.action(app,{'action':'fleet_add','name':'Drake Vulture','capacity':12});core.action(app,{'action':'operation','name':'Wreck','mode':'salvage','ship':'Drake Vulture','cost':10000});x=core.state(app)['records']['operation'][0]
  with self.assertRaises(ValueError):core.action(app,{'action':'operation','name':'Duplicate','mode':'salvage','ship':'Drake Vulture'})
  core.action(app,{'action':'finish','id':x['id'],'revenue':200000,'cost':12000,'qty':24});s=core.state(app);self.assertEqual(s['balance'],4000000);self.assertEqual(s['records']['operation'][0]['profit'],188000)
  with self.assertRaises(ValueError):core.action(app,{'action':'finish','id':x['id'],'revenue':200000,'cost':12000,'qty':24})
  core.action(app,{'action':'material','name':'RMC','qty':24});core.action(app,{'action':'refinery','name':'CM','qty':10,'expected':8,'cost':500,'hours':0.01});r=core.state(app)['records']['refinery'][0]
  with app.db() as c:
   r['due']=time.time()-1;c.execute('update core_records set payload=? where id=?',(json.dumps(r),r['id']))
  core.refinery_tick(app);core.refinery_tick(app)
  with app.db() as c:self.assertEqual(len([x for x in app.get(c,'notification_log') if x['kind']=='refinery']),1)
  core.action(app,{'action':'book_extra','amount':1000,'direction':'expense','category':'Ostatní'});self.assertEqual(core.state(app)['balance'],3999000)
 def test_origin_and_update(self):
  core.action(app,{'action':'auto_location','enabled':True});token=connect_api.manage(app,{'action':'pair'})['token'];h={'Authorization':'Bearer '+token};t=datetime.datetime.now(datetime.timezone.utc).isoformat();e={'id':'b'*64,'kind':'location','time':t,'code':'RR_CRU_LEO'}
  with app.db() as c:app.put(c,'terminals',[{'tid':1,'place':'Seraphim Station','live':True}])
  self.assertEqual(connect_api.ingest(app,h,{'events':[e],'version':'1.1.0','log_ok':True})[1],200)
  with app.db() as c:self.assertEqual(app.get(c,'last_terminal')['tid'],1)
  folder=app.DATA/'connect-updates';folder.mkdir();(folder/'manifest.json').write_text('{}');self.assertEqual(core.update_file(app,{},'manifest.json')[1],401);self.assertEqual(core.update_file(app,h,'manifest.json'),(b'{}',200));self.assertEqual(core.update_file(app,h,'private.xml')[1],404)
 def test_wiki(self):
  from io import BytesIO
  class R(BytesIO): pass
  fixture={'data':[{'type':'vehicles','results':[{'name':'Hammerhead','class_name':'AEGS_Hammerhead'}]},{'type':'items','results':[{'name':'Other'}]}]}
  with patch('urllib.request.urlopen',return_value=R(json.dumps(fixture).encode())) as f:
   self.assertEqual(core.wiki('vehicles','Hammerhead')['items'][0]['name'],'Hammerhead');self.assertIn('filter%5Bquery%5D=Hammerhead',f.call_args[0][0].full_url)
if __name__=='__main__':unittest.main()
