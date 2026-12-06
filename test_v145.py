# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import os,tempfile,time
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,intelligence,connected
 app.init(); connected.install(app)
 now=time.time(); v='test-version'
 def row(tid,**kw): return dict(dict(cid=1,tid=tid,commodity='Scrap',terminal='T'+str(tid),system='Stanton',auto=True,dock=True,buy=0,sell=0,stock=0,demand=None,sell_stock=None,buy_status=4,sell_status=1,ts=now-3600,version=v,location='loc:'+str(tid)),**kw)
 def rp(i,fill,**kw):return app.normalize_report(dict(dict(id=i,id_terminal=2,id_commodity=1,type='commodity',username='me',is_owner=1,date_added=now-60,status='under_review',game_version=v,price_sell=3600,scu_sell=161,status_sell=fill),**kw))
 with app.db() as c:
  app.put(c,'market',[row(1,buy=3172,stock=1479),row(2,sell=3600,sell_stock=161,demand=None)]);app.put(c,'uex_auth',{'username':'me'});app.put(c,'settings',{**app.DEFAULT,'balance':4044483,'budget':3000000,'reserve':0,'ship':'MISC Hull B'})
 def route(fill,**kw):
  with app.db() as c:app.put(c,'reports',dict([rp(1,fill,**kw)]))
  return app.state()['routes']
 low=route(2)[0]; high=route(5)[0]; very=route(6)[0]
 assert low['risk']['score']<60 and high['risk']['score']>=60 and very['risk']['score']>=80
 assert high['risk']['assessment']['warning']=='Výkup: vysoké zásoby' and very['risk']['assessment']['warning']=='Výkup: velmi vysoké zásoby'
 assert high['dest']['sell_status_age']<.1 and high['dest']['demand'] is None
 assert route(5,is_owner=0,status='pending')[0]['risk']['score']==high['risk']['score']
 assert not route(7)
 with app.db() as c:app.put(c,'reports',dict([rp(1,5),rp(2,0,scu_sell=None,date_added=now-5)]))
 r=app.state()['routes'][0]; assert r['dest']['sell_status']==5 and r['dest']['sell_status_age']>r['dest']['sell_report_age']
 print('OK: fill warning, risk floors, full exclusion, moderation equality, independent status age')
