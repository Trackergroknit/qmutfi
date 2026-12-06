# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
import os,tempfile
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app
 s={**app.DEFAULT,'balance':1300000,'max_age':24}
 q=289
 def row(tid,**kw):
  return dict(dict(cid=1,tid=tid,system='Stanton',auto=True,dock=True,location='loc:'+str(tid),age=3,buy_age=3,sell=3500,buy=3000,stock=5000,demand=5000,sell_status=4),**kw)
 a=row(1,sell=0); b=row(2,buy=0); backup=row(3,buy=0)
 def risk(a=a,b=b,others=(backup,)): return app.risk_for(a,b,q,[a,b,*others],s)
 good=risk(); assert good['score']<35 and good['backups']==1 and good['reserve_ratio']==17.3,good
 alone=risk(others=()); assert alone['score']>good['score'] and alone['score']<60,alone
 same=risk(others=(row(4,location=b['location']),)); assert same['backups']==0
 several=risk(others=(backup,row(4))); assert several['score']<good['score'] and several['backups']==2
 small=risk(b=row(2,demand=289,age=6)); assert small['score']>=60 and small['score']>good['score'],small
 old=risk(b=row(2,age=12)); assert old['score']<80 and old['confidence']=='nízká'
 empty=risk(b=row(2,demand=0,sell_status=7)); assert empty['score']>=80
 unknown=risk(b=row(2,demand=None)); assert unknown['score']>=80
 pending=risk(a=row(1,buy_report_status='pending',buy_source='Komunita UEX · pending'))
 own=risk(a=row(1,buy_report_status='pending',buy_source='Můj report pending')); assert own['score']==good['score'] and pending['score']==own['score']
 rejected_backup=risk(others=(row(3,sell_report_status='pending',sell_report_source='Komunita UEX · pending'),)); assert rejected_backup['backups']==1
 # Verify example from screenshot: old stock/demand combined with large reserve is not high by default.
 scrap=risk(a=row(1,stock=501,buy_age=26/60,buy_source='Můj report under_review',buy_report_status='under_review'),b=row(2,demand=2460,age=2),others=()); assert scrap['score']<60,scrap
 print('OK: 5000/289 3h + backup:',good['score'],'without backup:',alone['score'],'small stale:',small['score'],'old:',old['score'],'screenshot:',scrap['score'])
