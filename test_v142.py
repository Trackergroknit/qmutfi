# free signals: https://194-242-56-10.sslip.io/m/gh
"""Fresh report -> market -> actual ordered recommendations -> live revision, with no fabricated demand."""
import os,tempfile,time
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected
 app.init();connected.install(app)
 now=time.time(); v='4.10.3'
 def row(cid,tid,**kw):return dict(dict(cid=cid,tid=tid,commodity='C'+str(cid),terminal='T'+str(tid),system='Stanton',auto=True,dock=True,buy=0,sell=0,stock=0,demand=0,sell_stock=50,buy_status=4,sell_status=4,ts=now-18*3600,version=v,location='loc:'+str(tid)),**kw)
 def rp(id,cid,tid,**kw):return dict(dict(id=id,id_commodity=cid,id_terminal=tid,type='commodity',username='me',is_owner=1,date_added=now-60,status='under_review',game_version=v),**kw)
 old=[row(1,1,buy=100,stock=2000),row(1,2,sell=5000,demand=2000),row(2,3,buy=100,stock=2000),row(2,4,sell=200,demand=1200),row(2,5,sell=250,demand=None),row(2,6,sell=250,demand=1200)]
 own=rp(1,2,3,price_buy=105,scu_buy=800,status_buy=4)
 sell=rp(2,2,4,username='other',is_owner=0,status='pending',price_sell=220,scu_sell=100,status_sell=4)
 unknown=rp(3,2,5,price_sell=230,scu_sell=100,status_sell=4)
 full=rp(4,2,6,price_sell=240,scu_sell=1000,status_sell=7)
 with app.db() as c:
  app.put(c,'market',old);app.put(c,'uex_auth',{'username':'me','token':'x','secret':'x'});app.put(c,'settings',{**app.DEFAULT,'balance':2000000,'budget':500000,'reserve':0,'max_age':24})
 assert app.state()['routes'][0]['origin']['cid']==1
 calls=[]
 def fetch(path,auth=None):
  calls.append(path)
  if 'username/me/' in path:return [own,unknown,full]
  if 'status/pending/' in path:return [sell]
  return []
 app.fetch=fetch;app.sync_reports();st=app.state();r=next(x for x in st['routes'] if x['dest']['tid']==4)
 assert r['origin']['cid']==2 and r['dest']['tid']==4 and r['freshness']['own_recent'] and r['freshness']['tier']==4,r
 assert r['origin']['buy']==105 and r['dest']['sell']==220 and r['dest']['demand']==1150 and r['dest']['age']>=18 and r['dest']['sell_report_age']<.1
 assert r['qty']==291 and r['profit']==291*115
 assert not any(x['dest']['tid']==6 for x in st['routes'])
 assert next(x for x in st['routes'] if x['dest']['tid']==5)['capacity_unverified']
 assert 'live_unverified' not in st
 assert st['routes'][0]['origin']['cid']==2
 assert 'username/me/' in calls[0]
 with app.db() as c:rev=app.get(c,'report_revision');assert rev
 app.sync_reports()
 with app.db() as c:assert app.get(c,'report_revision')==rev
 # Fresh reports also permit an old, explicitly labelled forecast beyond age filter, but not a full terminal.
 with app.db() as c:
  ss=app.settings(c);ss['max_age']=3;app.put(c,'settings',ss)
 assert any(r['dest']['tid']==4 for r in app.state()['routes'])
 print('OK: own first, pending community, live rank over 18h high profit, old forecast separate, unverified opportunity, full exclusion, revision only on change')
