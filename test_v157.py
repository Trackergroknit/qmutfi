# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""1.5.7: recalibrated risk, old-report alternatives, split-sale plan."""
import os,tempfile
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,intelligence
 app.init()
 s={**app.DEFAULT,'balance':50_000_000,'max_age':24}
 q=2200
 def row(tid,**kw):
  return dict(dict(cid=1,tid=tid,commodity='Scrap',terminal='T'+str(tid),system='Stanton',auto=True,dock=True,location='loc:'+str(tid),age=1,buy_age=1,sell=3500,buy=3000,stock=3000,demand=3000,sell_status=2,sell_report_age=1),**kw)
 a=row(1,sell=0); backup=row(3,buy=0)
 def risk(b,others=(backup,)): return app.risk_for(a,b,q,[a,b,*others],s)
 # (a) fresh own/community report, empty warehouse, unknown demand
 fresh=risk(row(2,buy=0,demand=0,demand_carried=True,age=6,sell_report_age=.25,sell_status=1))
 assert fresh['score']<=40 and fresh['confidence']=='vyšší',fresh
 assert fresh['breakdown']['sell']<=35 and 'breakdown' in fresh
 # (b) demand 2.5x qty, 1 h data, low fill
 good=risk(row(2,buy=0,demand=5500,age=1,sell_report_age=1,sell_status=2))
 assert good['score']<35 and good['label']=='Nízké',good
 # (c) full warehouse stays critical
 full=risk(row(2,buy=0,demand=0,sell_status=7,age=.5,sell_report_age=.5))
 assert full['score']>=80,full
 # (d) 24 h old data is penalised but smoothly, confidence drops
 old=risk(row(2,buy=0,demand=5500,age=24,sell_report_age=24,sell_status=3))
 assert old['score']>good['score'] and old['confidence']=='nízká',old
 # buy risk separated: stock == qty fresh does not inflate the total
 exact=app.risk_for(row(1,sell=0,stock=q,buy_age=.5),row(2,buy=0,demand=5500),q,[a,row(2,buy=0),backup],s)
 assert exact['score']<35 and exact['buy_score']<35,exact
 # alternatives: old reports (100 h) stay visible with age + confidence
 dest=row(2,buy=0,demand=1000)
 rows=[a,dest,row(3,buy=0,demand=800,age=100,sell_report_age=100,sell_status=2),row(4,buy=0,demand=700,age=2,sell_report_age=2,sell_status=1),row(5,buy=0,demand=9000,sell_status=7)]
 route={'origin':a,'dest':dest,'qty':q}
 with app.db() as c:
  opts=intelligence.exit_options(app,c,route,s,rows)
  plan=intelligence.split_plan(app,c,route,s,rows,opts)
 tids=[x['tid'] for x in opts]
 assert 3 in tids and 5 not in tids,opts
 old_opt=next(x for x in opts if x['tid']==3)
 assert old_opt['stale'] and old_opt['report_age']==100 and old_opt['confidence']=='nízká',old_opt
 assert plan and plan['complete'] and len(plan['legs'])==3 and plan['covered']==q,plan
 assert app.alt_eligible(rows[2],s,168) and not app.alt_eligible(rows[4],s,168)
 print('OK 1.5.7 risk fresh-unknown',fresh['score'],'good',good['score'],'full',full['score'],'old24h',old['score'],'split legs',len(plan['legs']))
