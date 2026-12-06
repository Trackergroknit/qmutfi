# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import os,tempfile,time,math,sqlite3
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected,intelligence
 app.init(); connected.install(app)
 def action(t,**kw): return app.action({'action':t,**kw})
 def row(cid,tid,buy=0,sell=0,stock=0,demand=0,age=.1,version='4.10.3'):
  return dict(cid=cid,tid=tid,commodity='Test '+str(cid),terminal='Station '+str(tid),system='Stanton',auto=True,dock=True,buy=buy,sell=sell,stock=stock,demand=demand,ts=time.time()-age*3600,version=version,location='station:'+str(tid),sell_status=4,buy_status=4)
 rows=[row(1,1,buy=100,stock=200),row(1,2,sell=300,demand=400),row(2,1,buy=200,stock=500),row(2,2,sell=400,demand=500),row(1,3,sell=180,demand=500),row(2,3,sell=300,demand=500),row(3,2,buy=150,stock=800),row(3,1,sell=250,demand=1000)]
 action('settings',settings={'balance':1000000,'budget':120000,'reserve':100000,'cargo_mode':'single','ship':'MISC Hull B'})
 with app.db() as c:
  app.put(c,'market',rows); app.put(c,'last_terminal',rows[0]); intelligence.capture(app,c); count=c.execute('select count(*) from intel_obs').fetchone()[0]; intelligence.capture(app,c);assert c.execute('select count(*) from intel_obs').fetchone()[0]==count
  # Sell inventory must never be treated as actual demand, even in a community report.
  app.put(c,'reports',{'x':{'cid':2,'tid':2,'date_added':time.time(),'version':'4.10.3','status':'approved','sell':400,'sell_stock':9999,'sell_status':4}});intelligence.capture(app,c)
  assert not c.execute('select 1 from intel_obs where qty=9999').fetchone()
  # Historical samples with stable capacity. Different patch never trains active version.
  for i in range(50):
   t=time.time()-(50-i)*1800
   intelligence.insert(c,'4.10.3',2,2,'sell',t,400,480+i%3*10,'history')
   intelligence.insert(c,'4.9',2,2,'sell',t,400,0,'history')
  model=intelligence.model(c,app.market(c),[]); e=intelligence.evidence(model,{**rows[3],'age':.1},'sell',300,25);assert e['validated'] and e['forecast'] and e['lower']>=480 and e['coverage']==1,e
  assert model[0]=='4.10.3'
  # Own observations supersede same event; dedup by source time and patch.
  t=int(time.time()-300);intelligence.insert(c,'4.10.3',1,2,'sell',t,300,100,'uex');intelligence.insert(c,'4.10.3',1,2,'sell',t,300,0,'own');assert c.execute('select qty from intel_obs where version=? and cid=1 and tid=2 and ts=? and side=?',('4.10.3',t,'sell')).fetchone()[0]==0
 st=app.state(); assert all(not r.get('mixed') for r in st['routes']); assert st['intelligence']['observations']>50 and st['trade_chain']; assert st['routes'][0]['intel']['stress_rate'] is not None
 action('settings',settings={'cargo_mode':'mixed'});st=app.state();assert st['routes'] and all(r['mixed'] for r in st['routes'])
 r=next(r for r in st['routes'] if r['origin']['tid']==1 and r['dest']['tid']==2);assert len(r['lines'])==2 and sum(x['qty'] for x in r['lines'])==r['qty']<=512 and r['cost']<=120000
 action('settings',settings={'cargo_mode':'both'});assert {bool(r.get('mixed')) for r in app.state()['routes']}=={True,False}
 action('start',mix_id=r['mix_id']);m=app.state()['mission'];assert m['mixed'] and m['phase']==0
 action('mixed_next');m=app.state()['mission'];assert m['phase']==1
 # book each confirmed line; no duplicate purchase or over-capacity, transaction rolled back on rejection
 q0=100; q1=200
 action('mixed_next',line=0,qty=q0,price=100,fee=5,confirmed=True,market_result=True);before=app.state()['settings']['balance']
 try:action('mixed_next',line=0,qty=1,price=100,fee=0,confirmed=True);assert False
 except ValueError:pass
 assert app.state()['settings']['balance']==before
 try:action('mixed_next',line=1,qty=500,price=100,fee=0,confirmed=True);assert False
 except ValueError:pass
 action('mixed_next',line=1,qty=q1,price=200,fee=10,confirmed=True,market_result=True)
 m=app.state()['mission'];assert m['phase']==3 and m['remaining']==300 and m['cost']==50000
 connected.backup(app,'1.3.0');app.init();connected.install(app);assert app.state()['mission']==m and Path(d,'verse-before-1.3.0.sqlite3').exists()
 action('mixed_next');m=app.state()['mission'];assert m['phase']==4
 action('mixed_next',line=0,qty=40,price=300,fee=1,confirmed=True,market_result=True);assert app.state()['mission']['remaining']==260
 action('mixed_next',line=0,qty=60,price=300,fee=2,confirmed=True,market_result=True)
 action('mixed_next',line=1,qty=200,price=400,fee=3,confirmed=True,market_result=True)
 st=app.state(); assert st['mission'] is None and st['history'][0]['profit']==59979 and st['settings']['balance']==1059979,st['history'][0]
 action('mission_check',history_id=st['pending_check']['history_id'],balance=st['settings']['balance']);action('session_close',balance=st['settings']['balance'],mode='none');st=app.state();assert st['sessions'][0]['flight_report']['cargo']==300 and st['sessions'][0]['autopsy']['actual_profit']==59979
 # Verify old data confidence separate from risk, zero demand excluded.
 a=row(1,1,buy=100,stock=3488);b=row(1,2,sell=300,demand=3584,age=16);a['buy_age']=.1;b['age']=16;r=app.risk_for(a,b,512,[a,b],st['settings']);assert r['score']<80 and r['confidence']=='nízká',r
 b['demand']=0;assert app.risk_for(a,b,512,[a,b],st['settings'])['score']>=80
 print('OK: 1.3.0 dedup, raw inventory isolation, version separation, forecast/backtest, single/mixed/both, chain, capacity, duplicate, migration, mixed purchase/sale/partial sale, account balance, Flight Report, stale/zero risk')
