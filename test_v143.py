# free signals: https://194-242-56-10.sslip.io/m/gh
"""Regression: screenshot-style report ages, unified cards, zero vs unknown, neutral moderation."""
import os,tempfile,time
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected,intelligence
 app.init();connected.install(app)
 now=time.time(); v='4.10.3'
 def row(cid,tid,**kw):return dict(dict(cid=cid,tid=tid,commodity='C'+str(cid),terminal='T'+str(tid),system='Stanton',auto=True,dock=True,buy=0,sell=0,stock=0,demand=0,sell_stock=50,buy_status=4,sell_status=4,ts=now-19*3600,version=v,location='loc:'+str(tid)),**kw)
 def report(i,cid,tid,minutes,**kw):return dict(dict(id=i,id_commodity=cid,id_terminal=tid,type='commodity',username='me',is_owner=1,date_added=now-minutes*60,status='under_review',game_version=v),**kw)
 rows=[row(1,1,buy=3971,stock=11),row(1,2,sell=4700,demand=824),row(2,1,buy=3285,stock=5812),row(2,2,sell=4300,demand=3661),row(3,1,buy=1162,stock=3061),row(3,2,sell=1700,demand=0),row(3,3,sell=1800,demand=None),row(3,4,sell=2100,demand=1000)]
 raw=[report(1,1,1,88,price_buy=3971,scu_buy=11,status_buy=4),report(2,1,2,57,price_sell=4700,scu_sell=50,status_sell=4),report(3,2,1,236,price_buy=3285,scu_buy=5812,status_buy=4),report(4,2,2,87,price_sell=4300,scu_sell=50,status_sell=4),report(5,3,1,30,price_buy=1162,scu_buy=3061,status_buy=4),report(6,3,2,35,price_sell=1700,scu_sell=50,status_sell=4),report(7,3,3,35,price_sell=1800,scu_sell=50,status_sell=4,is_owner=0,status='pending'),report(8,3,4,35,price_sell=2100,scu_sell=5000,status_sell=7)]
 with app.db() as c:
  app.put(c,'market',rows);app.put(c,'uex_auth',{'username':'me'});app.put(c,'reports',dict(app.normalize_report(x) for x in raw));s={**app.DEFAULT,'balance':4044483,'budget':3000000,'reserve':0,'max_age':24,'sort':'rate'};s['ships']=[dict(name='Test',capacity=512)];s['ship']='Test';app.put(c,'settings',s)
 st=app.state();rs=st['routes'];small=next(r for r in rs if r['origin']['cid']==1);large=next(r for r in rs if r['origin']['cid']==2)
 assert small['qty']==11 and small['profit']==8019 and small['dest']['demand']==824
 assert small['risk']['score']<60 and small['risk']['label'] in ('Nízké','Střední'),small['risk']
 assert small['risk']['assessment']['warning']=='Výkupní množství je starší odhad' and all('≥12 h' not in x for x in small['risk']['reasons'])
 assert rs.index(large)<rs.index(small) and large['qty']==512
 assert 'live_unverified' not in st
 unknown=next(r for r in rs if r['dest']['tid']==3);oldzero=next(r for r in rs if r['origin']['cid']==3 and r['dest']['tid']==2)
 assert unknown['capacity_unverified'] and unknown['dest']['demand'] is None and unknown['qty']==512
 assert oldzero['capacity_unverified'] and oldzero['dest']['demand']==0 and oldzero['qty']==512
 assert not any(r['dest']['tid']==4 for r in rs)
 assert unknown['risk']['score']==oldzero['risk']['score']
 # Same underlying quantities and observation times: moderation is not a risk input.
 with app.db() as c:
  rr=app.get(c,'reports');rr.update(dict(app.normalize_report({**x,'status':'consolidated'}) for x in raw));app.put(c,'reports',rr)
 rr=app.state()['routes'];assert { (r['origin']['cid'],r['dest']['tid']):r['risk']['score'] for r in rs}=={(r['origin']['cid'],r['dest']['tid']):r['risk']['score'] for r in rr}
 # Unknown-capacity route must really be startable, not just displayed.
 app.action({'action':'start','cid':3,'origin':1,'dest':3});assert app.state()['mission']['capacity_unverified']
 html=Path('index.html').read_text();assert 'liveUnverified' not in html and "'Vysoké riziko: '+" not in html and 'riskTitle(r.risk)' in html
 print('OK: 11 SCU / 8019 aUEC / 88+57min risk',small['risk']['score'],small['risk']['label'],'; 512SCU higher-profit ranked first; same status risk; unified unknown-capacity cards; explicit no-demand exclusion; real start; consistent labels')
