# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import os,tempfile,time,unittest
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app
 app.init()
 now=time.time()
 def row(tid,system='Stanton',buy=0,sell=0,stock=0,demand=0):
  return dict(cid=1,tid=tid,commodity='Copper',terminal='T'+str(tid),system=system,auto=True,dock=True,buy=buy,sell=sell,stock=stock,demand=demand,ts=now)
 with app.db() as c: app.put(c,'market',[row(1,buy=100,stock=200),row(2,sell=200,demand=120),row(3,sell=180,demand=200),row(4,'Pyro',sell=300,demand=500),row(5,sell=400,demand=0)])
 app.action({'action':'settings','settings':{'balance':1000000}})
 state=app.state(); assert all(r['dest']['system']=='Stanton' and r['dest']['demand']>0 for r in state['routes'])
 app.action({'action':'start','cid':1,'origin':1,'dest':2})
 def a(action,**kw): app.action(dict(action=action,**kw))
 a('next');a('next',qty=120,price=100,fee=50);a('pause'); assert app.state()['mission']['since'] is None; a('pause');a('next');a('next');a('blocked');assert next(r for r in app.state()['market'] if r['tid']==2)['demand']==0
 a('redirect',tid=3);a('next');a('next',qty=50,price=180,fee=10);a('next');assert app.state()['mission']['phase']==4
 a('next',qty=70,price=180,fee=10);a('next');s=app.state();assert s['mission'] is None and s['history'][0]['profit']==9530 and s['settings']['balance']==1009530,s
 a('mission_check',history_id=s['pending_check']['history_id'],balance=1009530);a('session_close',balance=1009530,mode='none');a('season',balance=1000);assert app.state()['stats']['profit']==0 and len(app.state()['history'])==1
 print('OK: filtry, mise, pauza, vlastní hlášení, přesměrování, částečný prodej, účetnictví, sezóny')
