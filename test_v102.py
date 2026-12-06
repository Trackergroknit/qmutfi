import os,tempfile,time
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app
 app.init()
 def a(action,**kw): app.action(dict(action=action,**kw))
 def st(): return app.state()
 now=time.time()-100
 def row(tid,buy=0,sell=0,stock=500,demand=500): return dict(cid=1,tid=tid,commodity='Copper',terminal='T'+str(tid),system='Stanton',auto=True,dock=True,buy=buy,sell=sell,stock=stock,demand=demand,ts=now)
 with app.db() as c:
  app.put(c,'market',[row(1,100),row(2,sell=200),row(3,sell=180)])
  app.put(c,'terminals',[{**app.term_row_from_market(row(i)),'live':True} for i in range(1,5)])
 a('settings',settings={'balance':1000000,'budget':15000,'reserve':0}); assert st()['routes'][0]['qty']==150 and 'Maximální investice' in st()['routes'][0]['reasons'];assert len(st()['terminals'])==4
 a('calibrate',full=True,balance=1000000);a('start',cid=1,origin=1,dest=2);a('next',at_origin=True);a('next',qty=100,price=100,fee=50);a('next');a('next');a('blocked',reason='lift');assert next(r for r in st()['market'] if r['tid']==2)['demand']==500
 a('redirect',tid=3);a('next');a('next',qty=100,price=180,fee=13500);a('next');s=st();assert s['pending_check']['fees'][1]['amount']==13500
 try: a('start',cid=1,origin=1,dest=3);raise AssertionError('unfinished check allowed')
 except ValueError: pass
 a('mission_check',history_id=s['pending_check']['history_id'],balance=1007750,free=[1],extras=[{'amount':200,'direction':'expense','category':'Jídlo a pití'}]);s=st();assert s['settings']['balance']==1007750 and s['history'][0]['profit']==7950 and s['pending_check'] is None
 a('session_close',balance=1007750,mode='none');a('expense',category='Nákup lodi',direction='expense',amount=500000,note='Hull B');s=st();assert s['settings']['balance']==507750 and s['finance_log'][-1]['balance']==507750 and s['stats']['profit']==7950
 a('uex_config',username='test',token='TOKEN',secret='SECRET');assert 'TOKEN' not in str(st()) and 'SECRET' not in str(st())
 original=app.fetch
 def fixture(path,auth=None):
  assert auth['token']=='TOKEN'
  if path!='data_info/type/commodity/limit/100/': return []
  return [dict(id=11,id_commodity=1,id_terminal=1,is_owner=1,username='test',date_added=now+10,status='under_review',price_buy=105,scu_buy=150,status_buy=3),dict(id=12,id_commodity=1,id_terminal=2,is_owner=0,username='other',date_added=now+10,status='approved',price_sell=999,scu_sell=999)]
 app.fetch=fixture;app.sync_reports();s=st();assert len(s['reports'])==2 and next(r for r in s['market'] if r['tid']==1)['stock']==50
 app.fetch=lambda path,auth=None:[{**r,'status':'declined'} for r in fixture(path,auth) if r['id']==11];app.sync_reports();assert next(r for r in st()['market'] if r['tid']==1)['stock']==400
 app.fetch=original;app.init();assert st()['settings']['balance']==507750 and len(st()['history'])==1
 print('OK: limit nákladu, katalog bez cen, provozní výpadek, vyúčtování, výdaj za loď, graf, autorizované reporty (mock), zamítnutí, migrace')
