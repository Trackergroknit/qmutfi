# free signals: https://194-242-56-10.sslip.io/m/gh
import os,tempfile,time
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected
 app.init();connected.install(app)
 def row(tid,sys,place,buy=0,sell=0):return dict(cid=1,tid=tid,commodity='Copper',terminal=place+' - Admin',place=place,planet='Hurston' if sys=='Stanton' else None,system=sys,auto=True,dock=True,buy=buy,sell=sell,stock=5000,demand=5000,ts=time.time(),location='station:'+str(tid))
 rows=[row(1,'Stanton','Hahn',100),row(2,'Stanton','Everus',sell=120),row(3,'Pyro','Ruin',sell=300),row(4,'Nyx','Levski',sell=250)]
 with app.db() as c:
  app.put(c,'market',rows);app.put(c,'last_terminal',rows[1]);app.put(c,'distances',{'2:1':{'distance':2,'time':time.time()},'1:3':{'distance':32,'time':time.time()}})
 def a(action,**extra):return app.action({'action':action,**extra})
 a('settings',settings={'balance':1000000,'cross':True,'cross_only':True,'systems':['Stanton']})
 s=app.state();assert s['settings']['systems']==['Stanton','Pyro','Nyx'];assert s['routes'] and all(x['cross_system'] for x in s['routes']);assert s['route_diagnostics']['cross_shown']==2
 try:a('session_start',terminal=999);raise AssertionError('Unknown terminal accepted')
 except ValueError:pass
 a('session_start',terminal=2);assert app.state()['last_terminal']['tid']==2
 a('start',cid=1,origin=1,dest=3);a('next');a('next',qty=100,price=100,fee=0);a('next');a('next');a('next',qty=100,price=300,fee=0);a('next')
 z=app.state();a('mission_check',history_id=z['pending_check']['history_id'],balance=z['settings']['balance'],extras=[],free=[],accept_other=True)
 z=app.state();a('session_close',balance=z['settings']['balance'],mode='none',full=False)
 r=app.state()['sessions'][0]['flight_report'];assert r['profit']==20000 and r['cargo']==100 and r['trades']==1 and r['distance']==34 and r['unknown']==0 and r['flight_seconds']>=0
 assert r['legs'][0]['loaded']==False and r['legs'][1]['loaded']==True and r['legs'][1]['to_place']['system']=='Pyro'
 assert r['start_location']['tid']==2 and r['duration']>=0
 with app.db() as c:app.put(c,'market',[]);app.put(c,'terminals',[]);app.put(c,'distances',{})
 assert app.state()['sessions'][0]['flight_report']==r
 connected.backup(app,'1.2.1');assert Path(d,'verse-before-1.2.1.sqlite3').exists()
 print('OK: 1.2.1 cross filters, diagnostics, session location, immutable flight report, cargo/empty legs, distance, stats, backup')
