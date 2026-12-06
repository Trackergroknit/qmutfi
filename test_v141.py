# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Live report priority, bounded feed retention and honest demand age."""
import os,tempfile,time
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,intelligence,connected
 app.init(); connected.install(app)
 now=time.time(); v='4.10.3'
 def row(tid,**kw):return dict(dict(cid=1,tid=tid,commodity='Copper',terminal='T'+str(tid),system='Stanton',auto=True,dock=True,buy=0,sell=0,stock=0,demand=0,buy_status=4,sell_status=4,sell_stock=50,ts=now-18*3600,version=v,location='loc:'+str(tid)),**kw)
 def report(i,tid,age,status='under_review',owner=False,**kw):return dict(dict(id=i,id_terminal=tid,id_commodity=1,date_added=now-age,status=status,is_owner=int(owner),username='me' if owner else 'other',game_version=v,type='commodity'),**kw)
 own=report(1,1,120,owner=True,price_buy=105,scu_buy=800,status_buy=4)
 tied=report(2,1,120,price_buy=99,scu_buy=900,status_buy=4)
 freshsell=report(3,2,60,price_sell=210,scu_sell=50,status_sell=4)
 newbuy=report(4,3,50,status='pending',price_buy=95,scu_buy=1000,status_buy=4)
 with app.db() as c:
  app.put(c,'market',[row(1,buy=100,stock=200),row(2,sell=200,demand=1200),row(3,buy=100,stock=100)])
  app.put(c,'uex_auth',{'username':'me','token':'x','secret':'x'})
  app.put(c,'settings',{**app.DEFAULT,'balance':1000000,'budget':500000,'reserve':0,'max_age':24})
  app.put(c,'reports',{app.normalize_report(own)[0]:{**app.normalize_report(own)[1],'stale':True}})
 calls=[]; phase=0
 def fetch(path,auth=None):
  calls.append(path)
  if phase==0:
   if 'username/me/' in path:return [own]
   if 'status/under_review/' in path:return [tied,freshsell]
   if 'status/pending/' in path:return [newbuy]
  if phase==2 and '/id/4/' in '/'+path:return [{**newbuy,'status':'declined'}]
  return []
 app.fetch=fetch
 def market():
  with app.db() as c:return {r['tid']:r for r in app.market(c)}
 assert market()[1]['stock']==800  # legacy stale flag no longer disables valid data
 app.sync_reports();m=market()
 assert m[1]['buy']==105 and m[1]['buy_source'].startswith('Můj report') and m[1]['stock']==800
 assert m[3]['stock']==1000 and m[3]['buy_report_status']=='pending'
 assert m[2]['sell']==210 and m[2]['demand']==1200 and m[2]['age']>=18 and m[2]['sell_report_age']<.1
 assert any('username/me/' in p for p in calls) and any('status/under_review/' in p for p in calls)
 with app.db() as c:
  assert c.execute("select count(*) from intel_obs where source='report_pending'").fetchone()[0]>=1
  assert not intelligence.Series(c,v).get((1,3,'buy')) or all(q!=1000 for _,q in intelligence.Series(c,v).get((1,3,'buy')))
 phase=1;app.sync_reports();assert market()[3]['stock']==1000  # missing from 100-row window is not a rejection
 # Force ID recheck and confirm explicit rejection falls back to original public data.
 with app.db() as c:app.put(c,'report_check_cursor',3)
 phase=2;app.sync_reports();assert market()[3]['stock']==100
 # Newer community wins over an older own report; wrong patch does not.
 newer=report(5,1,15,price_buy=102,scu_buy=700,status_buy=4)
 wrong=report(6,1,5,price_buy=1,scu_buy=1,status_buy=4,game_version='old')
 full=report(7,2,10,price_sell=220,scu_sell=5000,status_sell=7)
 with app.db() as c:
  r=app.get(c,'reports');r.update(dict(app.normalize_report(x) for x in (newer,wrong,full)));app.put(c,'reports',r)
 m=market();assert m[1]['buy']==102 and m[1]['stock']==700 and m[2]['demand']==0
 # Equal fresh quantities/ages have equal risk regardless of moderation or owner.
 a={**m[1],'buy_age':.1}; b={**m[2],'age':.1,'demand':1000,'sell_status':4}; ss={**app.DEFAULT,'balance':1000000}
 score=app.risk_for(a,b,100,[a,b],ss)['score']
 assert score==app.risk_for({**a,'buy_report_status':'consolidated'},{**b,'sell_report_status':'consolidated'},100,[a,b],ss)['score']
 with app.db() as c:app.put(c,'marker',123)
 connected.backup(app,app.VERSION);app.init()
 with app.db() as c:assert app.get(c,'marker')==123
 assert Path(d,('verse-before-'+app.VERSION+'.sqlite3')).exists()
 print('OK: own priority tie, live community, separate report/forecast ages, status-neutral risk, cache retention, explicit rejection, version protection, provisional history and backup')
