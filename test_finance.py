import os,tempfile,time
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app
 app.init()
 def a(action,**kw): app.action(dict(action=action,**kw))
 def st(): return app.state()
 def row(tid,buy=0,sell=0): return dict(cid=1,tid=tid,commodity='Copper',terminal='T'+str(tid),system='Stanton',auto=True,dock=True,buy=buy,sell=sell,stock=200,demand=200,ts=time.time())
 with app.db() as c:
  app.put(c,'market',[row(1,100),row(2,sell=200),row(3,sell=180)])
  app.put(c,'distances',{k:{'distance':v,'time':time.time()} for k,v in {'1:2':10,'2:1':10,'2:3':5,'3:1':12}.items()})
 a('settings',settings={'balance':1000000}); a('calibrate',full=True,balance=999000)
 def mission(at_origin=False,redirect=False):
  a('start',cid=1,origin=1,dest=2); a('next',at_origin=at_origin);a('next',qty=100,price=100,fee=50);a('next');a('next')
  if redirect: a('redirect',tid=3);a('next')
  a('next',qty=100,price=180 if redirect else 200,fee=20);a('next');a('mission_check',history_id=st()['pending_check']['history_id'],balance=st()['settings']['balance'])
 mission(True); assert st()['session']['distance']==10
 a('session_close',balance=st()['settings']['balance']-500,mode='fuel',confirmed_fuel=True,full=False)
 assert st()['profile']['paid']==500 and st()['profile']['distance']==10 and st()['profile']['rate'] is None
 mission(redirect=True); assert st()['session']['distance']==25 and st()['profile']['distance']==35
 before=st()['settings']['balance']; a('session_close',balance=before-3000,mode='mixed',fuel=3000,confirmed_fuel=True,full=True)
 z=st();assert z['profile']['rate']==100 and z['profile']['samples'][0]['distance']==35 and z['stats']['fuel_paid']==3500 and z['stats']['profit']==z['stats']['trade_profit']
 with app.db() as c: app.put(c,'market',[row(1,100),row(2,sell=200),row(3,sell=180)])
 z=st();r=next(r for r in z['routes'] if r['dest']['tid']==2);assert r['fuel_estimate'] is None and r['profit']==r['before_fuel']
 a('session_start');a('session_extra',amount=-200,note='repair');a('session_close',balance=st()['settings']['balance'],mode='none',full=False);assert st()['stats']['fuel_paid']==3500
 # Unknown initial location must not produce a sample, even with refueling.
 a('calibrate',full=True,balance=st()['settings']['balance']);mission();assert st()['profile']['unknown']==1
 try: a('session_close',balance=st()['settings']['balance']-100,mode='fuel',confirmed_fuel=True,full=True);raise AssertionError('missing leg was accepted')
 except ValueError: pass
 a('session_close',balance=st()['settings']['balance']-100,mode='fuel',confirmed_fuel=True,full=True,skip_unknown=True);assert len(st()['profile']['samples'])==1
 # Fixture for documented catalog response; concepts cannot be selected.
 original=app.fetch
 app.fetch=lambda path:[{'id':12,'name_full':'Test Ship','is_spaceship':1,'is_cargo':1,'scu':450,'url_photo':'https://example.org/ship.png','fuel_quantum':50},{'id':13,'name_full':'Future Ship','is_spaceship':1,'is_concept':1,'scu':500},{'id':14,'name_full':'Car','is_spaceship':0}]
 app.sync_catalog(True);app.fetch=original;assert len(st()['catalog'])==2
 a('catalog_ship',id=12);assert st()['settings']['ship']=='Test Ship' and st()['profile']['rate'] is None
 try: a('catalog_ship',id=13);raise AssertionError('concept accepted')
 except ValueError: pass
 app.init();assert len(st()['history'])==3 and len(st()['sessions'])==4
 print('OK: kalibrace, více relací, částečné tankování, přesměrování, korekce, vážený model, neznámé úseky, katalog, zachování dat')
