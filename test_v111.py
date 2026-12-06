# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import os,tempfile,time
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app
 app.init()
 def a(action,**kw): app.action(dict(action=action,**kw))
 def st(): return app.state()
 now=time.time()-1000
 def row(tid,buy=0,sell=0): return dict(cid=1,tid=tid,commodity='Scrap',terminal='T'+str(tid),system='Stanton',auto=True,dock=True,buy=buy,sell=sell,stock=1000,demand=1000,sell_stock=100,sell_status=4,buy_status=4,ts=now,location='loc:'+str(tid),public=True,version='4.10.3')
 with app.db() as c:
  app.put(c,'market',[row(1,100),row(2,sell=200),row(3,sell=190),row(4,sell=180),row(5,sell=175)])
  app.put(c,'uex_auth',{'username':'me','token':'TOKEN','secret':'SECRET'})
 a('settings',settings={'balance':1000000,'reserve':0,'budget':500000});a('start',cid=1,origin=1,dest=2);a('next',at_origin=True);a('next',qty=100,price=100,fee=0);a('next');z=st();assert z['mission']['phase']==3
 def rp(id=11,tid=2,status='pending',**kw): return dict(id=id,id_commodity=1,id_terminal=tid,type='commodity',is_owner=0,username='other',date_added=now+100,status=status,price_sell=200,scu_sell=2100,status_sell=7,game_version='4.10.3',**kw)
 data=[rp()];calls=[]
 def fetch(path,auth):
  calls.append(path);assert auth['secret']=='SECRET'
  if 'id_terminal/2/' in path: return data
  if path.startswith('data_info/'): return []
  raise AssertionError(path)
 app.fetch=fetch;app.sync_reports();z=st();r=next(r for r in z['market'] if r['tid']==2);assert r['demand']==0 and 'pending' in r['sell_source'];assert z['mission_market']['warning'] and z['alternatives'][0]['tid']!=2;assert any(n.get('kind')=='mission_live' and 'poptávka' in n['text'] for n in z['notices']);n=len(z['notices']);assert 'SECRET' not in str(z) and 'TOKEN' not in str(z);assert len(calls)==5
 app.sync_reports();assert len(st()['notices'])==n
 # Decline reverts the unconfirmed overlay; a newer report on another game version is ignored.
 data[:]=[rp(status='declined'),{**rp(id=12),'date_added':now+200,'game_version':'4.9.9'},rp(id=13,is_ptu_report=1),rp(id=14,is_contested=1)]
 app.sync_reports();z=st();assert next(r for r in z['market'] if r['tid']==2)['demand']==1000;assert len(z['notices'])==n+1
 # Same inventory allows old forecast, never refreshes its age; pending counts like any other report when underlying forecast is fresh.
 data[:]=[{**rp(id=15),'scu_sell':100,'status_sell':4,'date_added':now+300,'price_sell':195}]
 app.sync_reports();z=st();r=next(r for r in z['market'] if r['tid']==2);assert r['demand']==1000 and r['age']>0.25 and r['sell']==195;assert app.fresh_capacity(r,100)
 # Changed non-full inventory is NOT projected demand. Own direct observation wins.
 data[:]=[{**rp(id=16),'scu_sell':400,'status_sell':5,'date_added':now+400}];app.sync_reports();z=st();assert next(r for r in z['market'] if r['tid']==2)['demand']==700
 a('observe',cid=1,tid=2,demand=500);assert next(r for r in st()['market'] if r['tid']==2)['demand']==500
 app.init();assert st()['mission']['started']==z['mission']['started'];assert st()['report_sync']['interval']==15
 print('OK: pending community, targeted polling, full stock, dedup, decline, PTU, version mismatch, disputed, forecast freshness, own observation, alerts, preservation')
