"""Capacity learning and live route integration using synthetic full-store history."""
import os,tempfile,time,json
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,capacity,intelligence,connected
 app.init(); connected.install(app)
 now=time.time(); v='4.10.3'; key=(1,2)
 def row(tid,**kw):return dict(dict(cid=1,tid=tid,commodity='Scrap',terminal='T'+str(tid),place='New Babbage' if tid==2 else 'Terra Gateway',system='Stanton',auto=True,dock=True,buy=0,sell=0,stock=0,demand=None,sell_stock=None,buy_status=4,sell_status=1,ts=now-18*3600,version=v,location='loc:'+str(tid)),**kw)
 def rp(i,tid,**kw):return app.normalize_report(dict(dict(id=i,id_terminal=tid,id_commodity=1,type='commodity',username='me',is_owner=1,date_added=now-60,status='under_review',game_version=v),**kw))
 def hist(stock,status=7,**kw):return dict(dict(id_commodity=1,id_terminal=2,game_version=v,price_sell=3600,scu_sell_stock=stock,scu_sell=0,status_sell=status,date_added=now-86400),**kw)
 reports=dict([rp(1,1,price_buy=3172,scu_buy=1479,status_buy=4),rp(2,2,price_sell=3600,scu_sell=161,status_sell=1)])
 rows=[row(1,buy=3172,stock=1479),row(2,sell=3600,sell_stock=161,demand=0)]
 with app.db() as c:
  app.put(c,'market',rows);app.put(c,'uex_auth',{'username':'me'});app.put(c,'reports',reports);s={**app.DEFAULT,'balance':4044483,'budget':3000000,'reserve':0,'ship':'MISC Hull B'};app.put(c,'settings',s)
 def marketrow():
  with app.db() as c:return next(r for r in app.market(c) if r['tid']==2)
 def route():return next(r for r in app.state()['routes'] if r['dest']['tid']==2)
 assert route()['capacity_unverified']
 with app.db() as c:
  intelligence.import_history(app,c,v,1,2,[hist(7000),hist(100000,game_version='old'),hist(99999,id_terminal=3),hist(4000,5)])
 r=marketrow();assert r['demand']==6839 and r['sell_capacity_max']==7000 and r['demand_capacity_estimated'] and r['age']<.1,r
 rt=route();assert rt['qty']==512 and rt['profit']==219136 and not rt['capacity_unverified'],rt
 assert rt['risk']['confidence']!='vyšší' and 'historické kapacity' in rt['risk']['assessment']['warning']
 # A pending community inventory report has identical weight, and a price-only report does not refresh its stock age.
 with app.db() as c:
  rr=dict(reports);rr.update([rp(3,2,price_sell=3600,scu_sell=500,status_sell=3,date_added=now-30,is_owner=0,status='pending')]);rr.update([rp(4,2,price_sell=3700,date_added=now-10)]);app.put(c,'reports',rr)
 r=marketrow();assert r['demand']==6500 and r['sell']==3700 and r['sell_ts']==now-30 and r['sell_report_ts']==now-10,r
 # Explicit full status prevents a route, regardless of historical capacity.
 with app.db() as c:app.put(c,'reports',dict([*reports.items(),rp(5,2,price_sell=3600,scu_sell=7000,status_sell=7,date_added=now-5)]))
 assert marketrow()['demand']==0 and not app.state()['routes']
 # Inconsistent observed inventory above the reference must not produce fake demand.
 with app.db() as c:app.put(c,'reports',dict([*reports.items(),rp(6,2,price_sell=3600,scu_sell=8000,status_sell=5,date_added=now-5)]))
 assert not marketrow().get('demand_capacity_estimated')
 # Rejected full report is not retained as evidence. A different game version is isolated.
 with app.db() as c:
  app.put(c,'reports',reports);app.put(c,'market',[{**r,'version':'next'} for r in rows]);app.put(c,'intel_parameters',{'version':'next','checked':now});app.put(c,'reports',dict([rp(7,2,price_sell=3600,scu_sell=161,status_sell=1,game_version='next'),rp(8,2,price_sell=3600,scu_sell=9000,status_sell=7,status='declined',game_version='next',date_added=now-100)]))
 assert not marketrow().get('demand_capacity_estimated')
 # Local pre-upgrade snapshots supply same-version full observation; additive persistent table survives init.
 with app.db() as c:
  c.execute('insert into market_history values(?,?)',(now-100,json.dumps([row(2,sell=3600,sell_stock=7000,sell_status=7,version='next')])))
  assert capacity.seed_local(app,c)
 app.init(); assert marketrow()['demand']==6839
 assert 'Výkup (dopočet)' in Path('index.html').read_text() and 'capacity.py' in Path('Dockerfile').read_text()
 print('OK: 7000−161=6839 estimated SCU; 512 SCU/219136 profit; same-source history, live community + own price-only, full/conflict/version/rejection, legacy snapshots and persistence')
