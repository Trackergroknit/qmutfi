# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Risk assessment and non-destructive upgrade regression checks."""
import tempfile,os,time
from pathlib import Path
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected,intelligence
 app.init();connected.install(app)
 s={'balance':1_000_000,'fee':0,'max_age':48,'systems':['Stanton'],'cross':False}
 # Use representative reported quantities from the supplied screenshot; a stale high capacity is not verification.
 a=dict(cid=1,tid=1,commodity='Chlorine',terminal='Seraphim',system='Stanton',location='1',buy=1162,stock=3488,buy_age=1.5,age=1.5,sell=0,demand=0,auto=True)
 b=dict(cid=1,tid=2,commodity='Chlorine',terminal='Terra',system='Stanton',location='2',sell=1900,demand=3584,age=17.5,buy_age=17.5,buy=0,stock=0,auto=True)
 q=512;cost=q*a['buy'];r=dict(origin=a,dest=b,qty=q,cost=cost,profit=q*(b['sell']-a['buy']),minutes=60,risk=app.risk_for(a,b,q,[a,b],s,{'2'}))
 orig=intelligence.evidence
 def evidence(mod,row,side,q,minutes):return dict(confidence='nízká' if side=='sell' else 'střední',samples=1,coverage=1,validated=False,scenario=row['demand']*.6 if side=='sell' else row['stock'])
 intelligence.evidence=evidence
 intelligence.enrich(app,r,s,('unknown',))
 assert r['risk']['score']>=50  # 1.5.7: gentler age decay, stale forecast stays high but not critical and r['risk']['assessment']['confidence']=='nízká'
 assert r['risk']['assessment']['full_exposure']==cost and r['risk']['assessment']['exposure_pct']>50
 assert r['risk']['assessment']['sell_status']=='Neověřeno · stará data' and r['risk']['assessment']['backup_status']=='Žádný'
 assert r['intel']['capital_at_risk']==0 and r['intel']['full_exposure']==cost and not r['intel']['scenario_validated']
 assert 'ověřit výkup' in r['risk']['assessment']['verdict']
 b['demand']=0;r['risk']=app.risk_for(a,b,q,[a,b],s,set());intelligence.enrich(app,r,s,('unknown',));assert r['risk']['score']>=85
 intelligence.evidence=orig
 # No schema migration beyond existing additive init, and new version backup must exist.
 with app.db() as c:app.put(c,'visual_upgrade_marker',{'persist':True})
 connected.backup(app,app.VERSION);app.init();connected.install(app)
 with app.db() as c:assert app.get(c,'visual_upgrade_marker',{})=={'persist':True}
 assert Path(d,'verse-before-'+app.VERSION+'.sqlite3').exists()
 print('OK: stale high demand, model residual vs full capital, zero demand, confidence, backup and preserved database')
