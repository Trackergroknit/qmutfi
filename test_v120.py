import os,tempfile,time,json,threading,urllib.request,urllib.error,http.cookiejar
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected
 app.init()
 def row(cid,tid,buy=0,sell=0): return dict(cid=cid,tid=tid,commodity='Test '+str(cid),terminal='Station '+str(tid)+' - Admin',system='Stanton',auto=True,dock=True,buy=buy,sell=sell,stock=5000,demand=5000,ts=time.time(),location='station:'+str(tid))
 rows=[]
 for cid,profit in [(1,100),(2,110),(3,450)]: rows.extend([row(cid,cid*10,100),row(cid,cid*10+1,sell=100+profit),row(cid,cid*10+2,sell=95+profit)])
 app.action({'action':'settings','settings':{'balance':1000000}})
 with app.db() as c:app.put(c,'market',rows);app.put(c,'last_terminal',rows[0]);app.put(c,'distances',{'10:20':{'distance':35,'time':time.time()}})
 app.action({'action':'start','cid':1,'origin':10,'dest':11});app.action({'action':'next'});app.action({'action':'next','qty':100,'price':100,'fee':0})
 old=app.state();connected.backup(app);app.init();connected.install(app)
 assert Path(d,'verse-before-1.2.0.sqlite3').exists() and app.state()['mission']==old['mission'] and app.state()['settings']['balance']==old['settings']['balance']
 token=Path(d,'setup-token.txt').read_text();server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);threading.Thread(target=server.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(server.server_port)
 def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
 def req(cl,path,d=None,headers=None):
  q=urllib.request.Request(base+path,data=None if d is None else json.dumps(d).encode(),headers={'Content-Type':'application/json',**(headers or {})})
  try:
   with cl.open(q,timeout=10) as r:return r.status,json.load(r)
  except urllib.error.HTTPError as e:return e.code,json.load(e)
 c1,c2=client(),client();assert req(c1,'/api/state')[0]==401 and req(c1,'/api/live')[0]==401 and req(c1,'/api/action',{'action':'loss'})[0]==401
 cred={'username':'Hondraz','password':'Strong-Password-123','token':token};assert req(c1,'/api/setup',{**cred,'token':'bad'})[0]==400;assert req(c1,'/api/setup',cred)[0]==200
 assert not Path(d,'setup-token.txt').exists();assert req(c2,'/api/setup',cred)[0]==400;assert req(c2,'/api/login',cred)[0]==200
 s1=req(c1,'/api/state')[1];s2=req(c2,'/api/state')[1];assert s1['revision']==s2['revision'] and s1['mission']['phase']==2
 assert req(c1,'/api/action',{'action':'next','revision':s1['revision']})[0]==200
 assert req(c2,'/api/action',{'action':'next','revision':s2['revision']})[0]==409
 assert req(c2,'/api/state')[1]['mission']['phase']==3
 assert req(c1,'/api/action',{'action':'loss','revision':req(c1,'/api/state')[1]['revision']},{'Origin':'https://evil.example'})[0]==403
 ac=req(c1,'/api/account')[1];assert len(ac['devices'])==2 and len(ac['vapid'])>80
 other=next(x['id'] for x in ac['devices'] if x['id']!=ac['current']);assert req(c1,'/api/account',{'action':'revoke','id':other})[0]==200;assert req(c2,'/api/state')[0]==401
 assert req(c1,'/api/account',{'action':'subscribe','subscription':{'endpoint':'https://127.0.0.1','keys':{'auth':'a'*25,'p256dh':'b'*100}}})[0]==400
 assert req(c1,'/api/account',{'action':'subscribe','subscription':{'endpoint':'https://web.push.apple.com/example','keys':{'auth':'a'*25,'p256dh':'b'*100}}})[0]==200
 connected.radar_scan(app);connected.radar_scan(app)
 with app.db() as c:
  r=connected.radar_info(app,c);assert r['status']['candidates']==3 and len(r['events'])==1 and len(r['samples'])==1,r
  assert c.execute('select count(*) from market_observations').fetchone()[0]==9
  assert len(app.get(c,'notification_log'))>=1
  assert len(app.get(c,'vapid')['private'])>50
 # RSI verification only searches actual bio, not anywhere else in the HTML.
 p=connected.BioParser();p.feed('<div class="citizen-record">#1234</div><div class="entry bio"><span>VERSE-ABC</span></div><div>outside</div>');assert 'VERSE-ABC' in ' '.join(p.bio) and 'outside' not in ' '.join(p.bio)
 assert req(c1,'/api/logout',{})[0]==200 and req(c1,'/api/state')[0]==401
 server.shutdown()
 print('OK: 1.2.0 migration, owner setup lock, auth/API, device revoke, CSRF, revision conflicts, radar dedup/history, push registration, RSI bio parser')
