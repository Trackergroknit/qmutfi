import os,tempfile,time
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app
 app.init()
 def a(action,**kw): app.action(dict(action=action,**kw))
 def st(): return app.state()
 now=time.time()-100
 def row(tid,buy=0,sell=0,stock=1000,demand=1000,h=0,loc=None,auto=True,**kw):
  return dict(cid=1,tid=tid,commodity='Scrap',terminal='T'+str(tid),system='Stanton',auto=auto,dock=True,buy=buy,sell=sell,stock=stock,demand=demand,ts=now-h*3600,location=loc or 'loc:'+str(tid),**kw)
 def setrows(rows):
  with app.db() as c: app.put(c,'market',rows)
 def find(tid): return next(r for r in st()['market'] if r['tid']==tid)
 a('settings',settings={'balance':1000000,'reserve':0,'budget':500000})
 rows=[row(1,100),row(2,sell=200),row(3,sell=190),row(4,sell=180,loc='loc:3'),row(5,sell=170,auto=False),row(6,sell=220,demand=2100,sell_stock=2100,sell_status=7),row(7,sell=250,h=12,demand=300)]
 setrows(rows);z=st(); assert find(6)['demand']==0 and find(6)['sell_stock']==2100
 r=next(r for r in z['routes'] if r['dest']['tid']==2);assert r['risk']['locations']==2 and r['risk']['backups']==1 and r['risk']['score']<60
 stale=next(r for r in z['routes'] if r['dest']['tid']==7);assert stale['risk']['confidence']=='nízká' and stale['risk']['score']<80
 assert not any(r['dest']['tid'] in (5,6) for r in z['routes'])
 rows.append(row(8,sell=185));setrows(rows);r=next(r for r in st()['routes'] if r['dest']['tid']==2);assert r['risk']['locations']==3 and r['risk']['score']<60
 # Report raw stock must not become demand; own direct observation can supersede it.
 with app.db() as c:
  app.put(c,'uex_auth',{'username':'me','token':'x','secret':'x'});app.put(c,'reports',{'r':{'cid':1,'tid':2,'date_added':time.time()-0.01,'status':'approved','sell':201,'sell_stock':2100,'sell_status':7}})
 assert find(2)['demand']==0 and find(2)['sell_stock']==2100
 a('observe',cid=1,tid=2,demand=300);assert find(2)['demand']==300 and find(2)['sell_source']=='Vlastní hlášení'
 with app.db() as c:
  app.put(c,'reports',{'r':{'cid':1,'tid':3,'date_added':time.time(),'status':'approved','sell':190,'sell_stock':900,'sell_status':5}})
 assert find(3)['demand']==1000 and find(3)['demand_carried'] and find(3)['age']>find(3)['sell_report_age']
 # Preserve mission and timing during upgrade and redirect before purchase.
 a('start',cid=1,origin=1,dest=2);a('next',at_origin=True);m=st()['mission'];app.init();assert st()['mission']['started']==m['started']
 a('redirect',tid=8);assert st()['mission']['phase']==1 and st()['mission']['started']==m['started']
 a('next',qty=100,price=100,fee=50);a('next');a('next');a('next',qty=46,price=185,fee=0);a('next')
 a('observe',cid=1,tid=8,demand=0)
 a('warehouse_store',confirmed=True);z=st();assert z['mission'] is None and z['warehouse'][0]['qty']==54 and z['warehouse'][0]['cost']==5400 and z['history'][0]['profit']==3860,z['history'][0]
 a('mission_check',history_id=z['pending_check']['history_id'],balance=z['settings']['balance']);assert not st()['warehouse'][0]['ready']
 a('observe',cid=1,tid=8,demand=20);z=st();n=len(z['notices']);assert z['warehouse'][0]['ready'] and not z['warehouse'][0]['full'];assert len(st()['notices'])==n
 a('observe',cid=1,tid=8,demand=100);z=st();assert z['warehouse'][0]['full'] and len(z['notices'])==n+1
 lot=z['warehouse'][0]['id'];a('warehouse_sale',id=lot,qty=20,price=190,fee=0,confirmed=True);z=st();assert z['warehouse'][0]['qty']==34 and z['warehouse'][0]['cost']==3400 and z['history'][0]['profit']==1800
 a('mission_check',history_id=z['pending_check']['history_id'],balance=z['settings']['balance']);z=st();a('warehouse_sale',id=lot,qty=34,price=190,fee=0,confirmed=True);z=st();a('mission_check',history_id=z['pending_check']['history_id'],balance=z['settings']['balance']);z=st()
 assert not z['warehouse'] and z['stats']['trade_profit']==8720 and z['settings']['balance']==1008720,z['stats']
 a('session_close',balance=z['settings']['balance'],mode='none');assert st()['sessions'][0]['trade_profit']==8720
 # Public schema: exact forecast field, cache refresh must preserve observation age.
 def fixture(path,auth=None):
  if path.startswith('terminals'): return [dict(id=11,fullname='HDMS-Hahn',star_system_name='Stanton',is_available_live=1,is_auto_load=0,id_outpost=3)]
  if path=='commodities_prices_all': return [dict(id_commodity=1,id_terminal=11,commodity_name='Scrap',price_sell=3500,scu_sell_stock=2100,scu_sell=0,status_sell=7,date_modified=now-43200)]
  raise AssertionError(path)
 app.fetch=fixture;app.sync();z=st();r=find(11);assert r['demand']==0 and r['sell_stock']==2100 and r['age']>=12
 app.sync();assert find(11)['age']>=12
 a('warehouse_add',cid=1,tid=11,qty=54,cost=0,confirmed=True);assert st()['warehouse'][0]['qty']==54
 app.init();assert st()['warehouse'][0]['qty']==54 and len(st()['history'])==3
 print('OK: 1.1.0 risk, distinct locations, stale data, full inventory, own reports, redirect, warehouse, partial sale, notifications, accounting, cache freshness and preservation')
