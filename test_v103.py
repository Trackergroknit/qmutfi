# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import os,tempfile,time
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app
 app.init()
 def a(action,**kw): app.action(dict(action=action,**kw))
 def st(): return app.state()
 def reject(action,**kw):
  try: a(action,**kw)
  except ValueError: return
  raise AssertionError('Expected rejection: '+action)
 now=time.time()-100
 def row(cid,tid,buy=0,sell=0): return dict(cid=cid,tid=tid,commodity={1:'Quartz',2:'Copper'}[cid],terminal='T'+str(tid),system='Stanton',auto=True,dock=True,buy=buy,sell=sell,stock=500,demand=500,ts=now)
 with app.db() as c: app.put(c,'market',[row(1,1,100),row(1,2,sell=200),row(2,1,150),row(2,3,sell=300),row(1,4,50)])
 a('settings',settings={'balance':1000000,'budget':500000,'reserve':0});a('start',cid=1,origin=1,dest=2);a('next',at_origin=True);a('next',qty=100,price=100,fee=50)
 z=st();assert z['settings']['balance']==989950 and z['mission']['phase']==2
 a('correct',seconds=120);reject('purchase_failed',phase=2,attempt_id='f1',delivered=0,charged=0,fee=20,balance=999970)
 assert st()['mission']['phase']==2 and st()['settings']['balance']==989950
 a('purchase_failed',phase=2,attempt_id='f1',delivered=0,charged=0,fee=20,balance=999980)
 z=st(); assert z['mission']['phase']==1 and z['mission']['fees']==20 and z['mission']['cost']==0 and z['settings']['balance']==999980 and z['mission']['times'][2]>=120
 assert next(r for r in z['market'] if r['cid']==1 and r['tid']==1)['stock']==500
 assert any(r['origin']['cid']==2 for r in z['purchase_alternatives']) and all(r['origin']['tid']==1 for r in z['purchase_alternatives'])
 reject('purchase_failed',phase=1,attempt_id='f1',delivered=0,charged=0,fee=20,balance=999960)
 a('change_purchase',cid=2,dest=3);assert st()['mission']['cost']==0 and st()['mission']['times'][2]>=120
 a('next',qty=100,price=150,fee=100);a('purchase_failed',phase=2,attempt_id='partial',delivered=40,charged=6000,fee=30,balance=993950)
 z=st();assert z['mission']['phase']==3 and z['mission']['remaining']==40 and z['mission']['fees']==50 and z['mission']['cost']==6000 and next(r for r in z['market'] if r['cid']==2 and r['tid']==1)['stock']==460
 a('next');a('next',qty=40,price=300,fee=100);a('sale_failed',delivered=10,received=3000,fee=10,balance=996940);z=st();assert z['mission']['phase']==4 and z['mission']['remaining']==30 and z['mission']['revenue']==3000 and next(r for r in z['market'] if r['cid']==2 and r['tid']==3)['demand']==490
 reject('sale_failed',delivered=10,received=3000,fee=10,balance=996940)
 a('next',qty=30,price=300,fee=50);a('next');z=st();a('mission_check',history_id=z['pending_check']['history_id'],balance=1005940,free=[0]);assert st()['history'][0]['profit']==5940
 # Simulate the legacy 1.0.2 loss exactly: purchase already booked, no ID, no purchase metadata.
 a('start',cid=1,origin=1,dest=2);a('next');a('next',qty=100,price=100,fee=50);a('loss');z=st();hid=z['pending_check']['history_id']
 with app.db() as c:
  m=app.history(c)[0];m.pop('purchase');m.pop('history_id');c.execute('update history set payload=? where id=?',(app.json.dumps(m),hid));tx=app.get(c,'market_tx');tx[-1].pop('id');app.put(c,'market_tx',tx)
 app.init();assert st()['repairable_loss']==hid
 a('repair_loss',history_id=hid,charged=0,fee=25,balance=1005915);z=st();assert z['history'][0]['status']=='cancelled' and z['history'][0]['profit']==-25 and z['pending_check'] is None and z['settings']['balance']==1005915 and z['repairable_loss'] is None and next(r for r in z['market'] if r['cid']==1 and r['tid']==1)['stock']==500
 reject('repair_loss',history_id=hid,charged=0,fee=25,balance=1005915)
 # Already reconciled with explicit unknown positive difference, reclassify without double credit.
 a('start',cid=1,origin=1,dest=2);a('next');a('next',qty=50,price=100,fee=20);a('loss');hid=st()['pending_check']['history_id'];a('mission_check',history_id=hid,balance=1005915,accept_other=True)
 assert st()['repairable_loss']==hid
 a('repair_loss',history_id=hid,charged=0,fee=0,balance=1005915);z=st();assert z['settings']['balance']==1005915 and z['history'][0]['profit']==0 and z['session']['extras']==0
 a('session_close',balance=1005915,mode='none');assert st()['sessions'][0]['trade_profit']==5915
 print('OK: rollback, duplicate protection, same-terminal alternatives, time preservation, partial load/unload, legacy loss, reconciled loss, session accounting')
