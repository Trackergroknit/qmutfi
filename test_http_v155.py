# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""HTTP regression: paired Connect events, two authenticated clients and stale action protection."""
import os,tempfile,time,json,threading,urllib.request,urllib.error,http.cookiejar,datetime
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected,connect_api,core
 app.init();connected.install(app);connect_api.install(app);core.install(app)
 app.action({'action':'settings','settings':{'balance':600000}})
 origin={'cid':1,'tid':1,'commodity':'Copper','terminal':'Seraphim Admin','place':'Seraphim Station','system':'Stanton','buy':2000,'sell':0,'stock':512,'demand':0,'ts':time.time(),'auto':True,'dock':True};dest={**origin,'tid':2,'terminal':'Baijini Point','place':'Baijini Point','buy':0,'sell':4000,'stock':0,'demand':512}
 with app.db() as c:app.put(c,'market',[origin,dest])
 app.action({'action':'start','cid':1,'origin':1,'dest':2})
 server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);threading.Thread(target=server.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(server.server_port)
 def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
 def req(cl,path,d=None,headers=None):
  q=urllib.request.Request(base+path,data=None if d is None else json.dumps(d).encode(),headers={'Content-Type':'application/json',**(headers or {})})
  try:
   with cl.open(q,timeout=10) as r:return r.status,json.load(r)
  except urllib.error.HTTPError as e:return e.code,json.load(e)
 try:
  pc,phone,connect=client(),client(),client();cred={'username':'tester','password':'Strong-Password-123','token':Path(d,'setup-token.txt').read_text()};assert req(pc,'/api/setup',cred)[0]==200;assert req(phone,'/api/login',cred)[0]==200
  code,res=req(pc,'/api/connect/manage',{'action':'pair'});assert code==200;headers={'Authorization':'Bearer '+res['token']}
  i=0
  def send(kind,code=None,**extra):
   global i
   i+=1;e={'id':f'{i:064x}','kind':kind,'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),**extra}
   if code:e['code']=code
   assert req(connect,'/api/connect/events',{'version':'1.2.0','log_ok':True,'game_running':True,'events':[e]},headers)[0]==200
  send('location','RR_CRU_LEO');before=req(phone,'/api/state')[1];assert before['mission']['phase']==1
  send('buy_request',resource='a789f57a-e12b-4bcd-8132-e0c03d84fc89',scu=512,amount=1636992,auto=True)
  live=req(phone,'/api/live')[1];after=req(pc,'/api/state')[1];assert live['mission_revision']==after['mission_revision']!=before['mission_revision'];assert after['mission']['phase']==3
  assert req(phone,'/api/action',{'action':'next','qty':512,'price':2000,'revision':before['revision']})[0]==409
  send('location','RR_ARC_LEO');send('sell_request',resource='a789f57a-e12b-4bcd-8132-e0c03d84fc89',scu=512,amount=1954320,auto=True)
  live=req(phone,'/api/live')[1];after=req(phone,'/api/state')[1];assert live['mission_revision']==after['mission_revision'];assert after['mission'] is None and after['pending_check']['auto_completed'];assert after['history'][0]['profit']==317328
  print('HTTP: paired Connect -> state/live -> stale manual action rejected -> completed purchase and sale. OK')
 finally:server.shutdown();server.server_close()
