# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Local, version-separated observations. UEX estimates are not live demand measurements."""
import time, math, statistics, hashlib, json, capacity
from collections import defaultdict

def install(c):
 c.executescript('''create table if not exists intel_obs(version text,cid integer,tid integer,side text,ts integer,price real,qty real,source text, primary key(version,cid,tid,side,ts)); create index if not exists intel_date on intel_obs(ts); create table if not exists intel_import(version text,cid integer,tid integer,attempt real,ok integer,primary key(version,cid,tid));''')

def version(rows):
 vs=[str(r['version']) for r in rows if r.get('version')]; return max(set(vs),key=vs.count) if vs else 'unknown'

def active_version(c,rows):
 row=c.execute("select value from kv where key='intel_parameters'").fetchone()
 if row:
  p=json.loads(row[0]);v=p.get('version')
  if v:return str(v)
 return version(rows)

def insert(c,v,cid,tid,side,ts,price,qty,source):
 if not ts or ts>time.time()+300 or ts<time.time()-90*86400 or qty is None or qty<0 or price is None or price<0:return
 c.execute('insert into intel_obs values(?,?,?,?,?,?,?,?) on conflict(version,cid,tid,side,ts) do update set price=excluded.price,qty=excluded.qty,source=excluded.source where (excluded.source=\'own\' and intel_obs.source<>\'own\') or (intel_obs.source in (\'own_pending\',\'report_pending\') and excluded.source in (\'own\',\'report\',\'own_pending\'))',(v,cid,tid,side,int(ts),price,qty,source))

def capture(a,c):
 raw=a.get(c,'market',[]); v=active_version(c,raw)
 caps={}
 for r in raw: capacity.public_observation(caps,r,v)
 capacity.save(c,v,caps)
 # A public aggregate and local deductions are different things; never learn from adjusted stock.
 for r in raw:
  rv=str(r.get('version') or 'unknown')
  for side,field,status,empty in [('buy','stock','buy_status',1),('sell','demand','sell_status',7)]:
   qty=0 if r.get(status)==empty else r.get(field)
   if not r.get(side) and r.get(status)!=empty:continue
   insert(c,rv,r['cid'],r['tid'],side,r.get(side+'_ts',r.get('ts')),r.get(side),qty,'uex')
 for r in a.get(c,'reports',{}).values():
  rv=str(r.get('version') or 'unknown'); src='own' if r.get('owner') else 'report'
  if r.get('contested') or r.get('ptu') or r.get('status') in ('declined','expired','queued'):
   c.execute("delete from intel_obs where version=? and cid=? and tid=? and ts=? and source in ('own_pending','report_pending')",(rv,r['cid'],r['tid'],int(r['date_added'])))
   continue
  if r.get('status') not in ('pending','under_review','approved','consolidated'):continue
  if r.get('status') in ('pending','under_review'):src+='_pending'
  if r.get('buy') is not None and (r['buy']>0 or r.get('buy_status')==1):insert(c,rv,r['cid'],r['tid'],'buy',r['date_added'],r['buy'],0 if r.get('buy_status')==1 else r.get('stock'),src)
  # Raw reported sell stock is NOT demand. Only explicit no-demand status is usable.
  if r.get('sell_status')==7 or r.get('missing'):insert(c,rv,r['cid'],r['tid'],'sell',r['date_added'],r.get('sell') or 0,0,src)
 for r in c.execute('select * from observations'):
  row=next((x for x in raw if x['cid']==r['commodity'] and x['tid']==r['terminal']),None)
  if row:insert(c,str(row.get('version') or v),r['commodity'],r['terminal'],'sell',r['ts'],row.get('sell') or 0,r['demand'],'own')
 c.execute('delete from intel_obs where ts<?',(time.time()-90*86400,))

def import_history(a,c,v,cid,tid,data):
 caps={}
 for p in data:
  if str(p.get('game_version') or '')!=v or a.num(p.get('id_commodity'))!=cid or a.num(p.get('id_terminal'))!=tid:continue
  if a.num(p.get('price_sell'))>0:capacity.observe(caps,(cid,tid),a.num(p.get('scu_sell_stock'),None),a.num(p.get('status_sell'),None),a.num(p.get('date_added')))
  for side,field,empty in [('buy','scu_buy',1),('sell','scu_sell',7)]:
   qty=0 if a.num(p.get('status_'+side))==empty else a.num(p.get(field),None)
   if not a.num(p.get('price_'+side)) and a.num(p.get('status_'+side))!=empty:continue
   insert(c,v,cid,tid,side,a.num(p.get('date_added')),a.num(p.get('price_'+side),None),qty,'history')
 capacity.save(c,v,caps); a.put(c,'report_revision',time.time_ns())

def backfill(a):
 while True:
  try:
   with a.db() as c:
    capacity.seed_local(a,c)
    raw=a.get(c,'market',[]); v=active_version(c,raw); now=time.time(); prev={(r['cid'],r['tid']):r['attempt'] for r in c.execute('select * from intel_import where version=?',(v,))}; cp={(r['cid'],r['tid']):r['attempt'] for r in c.execute('select * from capacity_import where version=?',(v,))}; caps=capacity.load(c,v)
    live={(r['cid'],r['tid']):r for r in sorted(a.get(c,'reports',{}).values(),key=lambda x:x['date_added']) if a.usable_report(r,now,v) and r.get('sell') and r['sell']>0}; rows={(r['cid'],r['tid']):r for r in raw if r.get('buy',0)>0 or r.get('sell',0)>0}
    for key in live: rows.setdefault(key,{'cid':key[0],'tid':key[1],'sell':live[key]['sell']})
    def needs(key,r): return r.get('sell',0)>0 and now-cp.get(key,0)>86400
    candidates=sorted((r for key,r in rows.items() if needs(key,r) or now-prev.get(key,0)>86400),key=lambda r:(0 if (r['cid'],r['tid']) in live and needs((r['cid'],r['tid']),r) and not caps.get((r['cid'],r['tid']),(None,))[0] and live[(r['cid'],r['tid'])].get('owner') else 1 if (r['cid'],r['tid']) in live and needs((r['cid'],r['tid']),r) and not caps.get((r['cid'],r['tid']),(None,))[0] else 2 if needs((r['cid'],r['tid']),r) else 3, min(prev.get((r['cid'],r['tid']),0),cp.get((r['cid'],r['tid']),0))))
    r=candidates[0] if candidates and v!='unknown' and a.api_count()['minute']<75 else None
   if r:
    cid,tid=r['cid'],r['tid']; ok=0
    try:
     from urllib.parse import urlencode
     data=a.fetch('commodities_prices_history?'+urlencode({'id_commodity':cid,'id_terminal':tid,'game_version':v}))
     with a.db() as c:
      import_history(a,c,v,cid,tid,data); ok=1
    finally:
     with a.db() as c:
      c.execute('insert or replace into intel_import values(?,?,?,?,?)',(v,cid,tid,time.time(),ok)); c.execute('insert or replace into capacity_import values(?,?,?,?,?)',(v,cid,tid,time.time(),ok))
  except Exception as e: print('VERSE history:',type(e).__name__,flush=True)
  time.sleep(30)

class Series:
 def __init__(self,c,v):self.c=c;self.v=v;self.cache={}
 def get(self,k,default=None):
  if k not in self.cache:
   # Indexed per-terminal lookups avoid loading the entire market history at each state refresh.
   records=list(self.c.execute("select ts,qty from intel_obs where version=? and cid=? and tid=? and side=? and ts>? and source not in ('own_pending','report_pending') order by ts desc limit 500",(self.v,*k,time.time()-30*86400)))
   bins={}
   for r in records:bins.setdefault(r['ts']//1800,(r['ts'],r['qty']))
   self.cache[k]=sorted(list(bins.values())[:160])
  return self.cache[k]

def model(c,rows,h):
 v=active_version(c,rows); data=Series(c,v); outcomes=defaultdict(list)
 for r in h:
  if v=='unknown' or not r.get('intel_version') or r['intel_version']!=v:continue
  seen={}
  for e in r.get('intel_outcomes',[]):
   k=(e['cid'],e['tid'],e['side']); old=seen.get(k); seen[k]=e if not old else {**e,'planned':max(e['planned'],old['planned']),'actual':max(e['actual'],old['actual'])}
  for k,e in seen.items():outcomes[k].append(e)
 return v,data,outcomes,{}

def quantile(ls,p):
 a=sorted(ls); return a[int((len(a)-1)*p)] if a else None

def evidence(mod,r,side,q,minutes):
 v,data,outcomes,cache=mod; key=(r['cid'],r['tid'],side); ls=data.get(key,[]) if not r.get('version') or str(r['version'])==v else []; vals=[x[1] for x in ls]; age=r.get('buy_age' if side=='buy' else 'age'); current=r.get('stock' if side=='buy' else 'demand'); n=len(vals); ck=(key,q,round(minutes or 0),age,current)
 if ck in cache:return cache[ck]
 # Match historic observation gaps to age + travel horizon; walk-forward, no future information.
 horizon=min(48,max(.5,(age or 0)+(minutes or 30)/60)); bucket=min((.5,1,2,4,8,12,24,48),key=lambda x:abs(math.log(x/horizon)))
 fk=(key,'forecast',bucket, bool(ls))
 if fk not in cache:
  pairs=[]; j=0
  for i,(ts,value) in enumerate(ls):
   while j<i and ls[j][0]<ts-bucket*3600*1.5:j+=1
   if j<i and bucket*1800<=ts-ls[j][0]<=bucket*5400:pairs.append((j,i,value-ls[j][1]))
  checks=[]; prior=[]
  for j,i,delta in pairs:
   eligible=[p[2] for p in prior if p[1]<=j]
   if len(eligible)>=8 and j>=12:checks.append(vals[i]>=max(0,min(quantile(vals[max(0,j-23):j+1],.25),vals[j]+quantile(eligible,.25))))
   prior.append((j,i,delta))
  changes=[p[2] for p in pairs]; cache[fk]=(checks,changes)
 checks,changes=cache[fk]; validated=v!='unknown' and n>=20 and len(checks)>=8 and sum(checks)/len(checks)>=.65
 low=quantile(vals,.25); med=quantile(vals,.5); high=quantile(vals,.75)
 forecast=None
 if validated and current is not None and changes:
  forecast={'low':round(max(0,min(low,current+quantile(changes,.25)))),'mid':round(max(0,current+quantile(changes,.5))),'high':round(max(0,current+quantile(changes,.75))),'hours':bucket,'pairs':len(changes)}
 # Historical frequency is explicitly a frequency of UEX estimates, not probability of an actual sale.
 freq=sum(x>=q for x in vals)/n if n else None
 known=[x for x in outcomes.get(key,[]) if x.get('planned',0)>=q or x.get('actual',0)>=q]; successes=sum(x.get('actual',0)>=q for x in known)
 conf='nízká' if v=='unknown' or age is None or age>=12 else 'střední' if age>=3 or n<20 else 'vyšší'
 # Stable history influences ranking only after backtest; conservative stress scenario, not an asserted probability.
 scenario=current if current is not None else 0
 if validated and forecast:scenario=min(current,forecast['low']) if current is not None else 0
 if age is None:scenario=0
 elif age>=12:scenario*=.6 if not validated else .85
 elif age>=3:scenario*=.85
 if known:scenario*=max(.25,(successes+3)/(len(known)+3))
 periods=[]
 for start in range(0,24,6):
  subset=[x[1] for x in ls if start<=int(x[0]//3600%24)<start+6]
  if len(subset)>=5:periods.append({'start':start,'n':len(subset),'median':quantile(subset,.5),'coverage':sum(vv>=q for vv in subset)/len(subset)})
 result=dict(patterns=periods,samples=n,median=med,lower=low,upper=high,coverage=freq,validated=validated,checks=len(checks),backtest=(sum(checks)/len(checks) if checks else None),confidence=conf,scenario=max(0,scenario),own_n=len(known),own_success=successes,forecast=forecast)
 cache[ck]=result;return result

def assessment(r,s,lines=None):
 """Explain risk without claiming probabilities or treating reported capacity as verified sales."""
 lines=lines or [r]; q=r['qty']; cost=r['cost']; bal=s.get('balance'); exposure=round(cost/bal*100,1) if bal and bal>0 else None
 def side_status(side):
  statuses=[]
  for l in lines:
   row=l['origin' if side=='buy' else 'dest']; amt=row.get('stock' if side=='buy' else 'demand'); age=row.get('buy_age' if side=='buy' else 'age'); e=l.get('intel',{}).get(side,{})
   if side=='sell' and row.get('sell_report_age') is not None and not row.get('demand_capacity_estimated'): age=min(age if age is not None else float('inf'),row['sell_report_age'])
   if side=='sell' and l.get('capacity_unverified'):statuses.append((2,'Čerstvé hlášení · množství neznámé'));continue
   if row.get('unavailable') or amt is not None and amt<l['qty']: statuses.append((4,'Nedostatečné / nedostupné'))
   elif amt is None or age is None:statuses.append((3,'Neznámé údaje'))
   elif age>=12:statuses.append((3,'Neověřeno · stará data'))
   elif age>=3:statuses.append((2,'Starší hlášení'))
   elif side=='sell' and row.get('demand_capacity_estimated'):statuses.append((1,'Dopočteno z historické kapacity'))
   elif not e.get('validated'):statuses.append((1,'Hlášeno · bez ověřené historie'))
   else:statuses.append((0,'Příznivé hlášení + historie'))
  return max(statuses,key=lambda x:x[0])[1]
 confidence_order={'nízká':0,'střední':1,'vyšší':2}; es=[l.get('intel',{}).get(side,{}) for l in lines for side in ('buy','sell')]; conf=min((l['risk'].get('confidence','nízká') for l in lines),key=lambda x:confidence_order.get(x,0)); validated=all(e.get('validated',False) for e in es)
 # For a mixed load, component backups need not be the same terminal. Do not promise one common destination.
 backups=min(l['risk'].get('backups',0) for l in lines); buy_status=side_status('buy');sell_status=side_status('sell')
 roi=r['profit']/max(1,cost)*100; positive=f'Teoretická návratnost {roi:.1f} %'.replace('.',',') if r['profit']>0 else 'Bez kladného odhadovaného zisku'
 old_sell=any((l['dest'].get('age') if l['dest'].get('age') is not None else float('inf'))>=12 if l['dest'].get('demand_capacity_estimated') else min((x for x in (l['dest'].get('age'),l['dest'].get('sell_report_age')) if x is not None),default=float('inf'))>=12 for l in lines);old_buy=any(l['origin'].get('buy_age') is None or l['origin']['buy_age']>=12 for l in lines)
 fill=max((l['dest'].get('sell_status') or 0 for l in lines),default=0)
 if fill in (5,6,7):
  warning={5:'Výkup: vysoké zásoby',6:'Výkup: velmi vysoké zásoby',7:'Výkup: plný sklad'}[fill];verdict='Před nákupem ověřit volnou kapacitu; stav skladu je nepříznivý.'
 elif any(l['risk'].get('sell_score',0)>=85 for l in lines): warning='Výkup může být nedostupný nebo nedostatečný'; verdict='Nezahajovat bez ověření výkupu.'
 elif any(l.get('capacity_unverified') and (l['dest'].get('sell_report_age') is not None and l['dest']['sell_report_age']<1 and l['dest'].get('sell_status') in (1,2)) for l in lines):warning='Čerstvý report, prázdný/nízký sklad';verdict='Terminál pravděpodobně přijímá; přesné množství není potvrzené, ověř při prodeji.'
 elif any(l.get('capacity_unverified') for l in lines):warning='Výkupní množství neznámé';verdict='Cena je hlášená, zisk platí při prodeji plánovaného množství.'
 elif old_sell:warning='Výkup: stará nebo neznámá data';verdict='Nejdřív ověřit výkup; odhad zisku není potvrzený.'
 elif old_buy:warning='Nákup: stará nebo neznámá data';verdict='Nejdřív ověřit zásobu k nákupu.'
 elif any(l['dest'].get('sell_report_age') is not None and l['dest']['sell_report_age']<12 and (l['dest'].get('age') is None or l['dest']['age']>=12) for l in lines):warning='Výkupní množství je starší odhad';verdict='Hlášení je aktuální, kapacita výkupu je orientační.'
 elif any(l['dest'].get('demand_capacity_estimated') for l in lines):warning='Výkup dopočten z historické kapacity';verdict='Odhad podle hlášené zásoby, nikoli garantovaný výkup.'
 elif backups==0:warning='Bez nezávislého záložního výkupu';verdict='Před nákupem ověřit výkup a počítat s vázaným kapitálem.'
 elif exposure is not None and exposure>50:warning='Více než polovina kapitálu v nákladu';verdict='Zvážit menší náklad; výkup není garantovaný.'
 elif not validated:warning='Málo ověřené historie';verdict='Orientační příležitost; vychází z posledních hlášení.'
 else:warning='Výkup je stále odhad, ne garance';verdict='Příznivější podklady, ověř stav při nákupu a prodeji.'
 return dict(confidence=conf,buy_status=buy_status,sell_status=sell_status,backup_status=('Žádný pro některou komoditu' if len(lines)>1 else 'Žádný') if backups==0 else (f'Nejméně {backups} / komodita' if len(lines)>1 else f'{backups} nezávislých míst'),exposure_pct=exposure,full_exposure=round(cost),scenario_validated=validated,positive=positive,warning=warning,verdict=verdict)

def enrich(a,r,s,mod):
 q=r['qty']; buy=evidence(mod,r['origin'],'buy',q,r['minutes']); sell=evidence(mod,r['dest'],'sell',q,r['minutes']); risk=r['risk']; risk['historical_samples']=sell['samples']; risk['historical_coverage']=sell['coverage']
 bought=min(q,buy['scenario']);sold=min(bought,sell['scenario']); unit=r['dest']['sell']-r['origin']['buy']; residual=(bought-sold)*r['origin']['buy']; stress=sold*unit-s.get('fee',0)-.05*residual
 # Stress rate remains a model scenario. Full exposure is a separate worst-case tied-up capital, not a certain loss.
 r['intel']={'buy':buy,'sell':sell,'stress_profit':round(stress),'stress_rate':round(stress*60/(r['minutes']+ (q-sold)/max(1,q)*15)),'capital_at_risk':round(residual),'full_exposure':round(r['cost']),'scenario_validated':bool(buy['validated'] and sell['validated']),'roi':r['profit']/max(1,r['cost']),'version':mod[0]}
 risk['assessment']=assessment(r,s);risk['confidence']=risk['assessment']['confidence']
 return r

def mixed(a,c,s,rs,mod,groups):
 from itertools import permutations, product
 bypair=defaultdict(list); cap=a.ship(s)['capacity']; budget=max(0,min(s['budget'],s['balance']-s['reserve'])); out=[]
 for r in rs:bypair[(r['origin']['tid'],r['dest']['tid'])].append(r)
 def priority(r):
  f=a.route_freshness(r);old=f['oldest'] if f['oldest'] is not None else 999;return (1/(1+old/3)**2.5*(1.15 if f['own_recent'] else 1),)
 for group in sorted((g for g in bypair.values() if len(g)>=2),key=lambda g:max(priority(r)[0]*r['rate'] for r in g),reverse=True)[:150]:
  # Bounded deterministic search: up to 3 different commodities, same two terminals.
  ranked=sorted(group,key=lambda x:priority(x)[0]*x['profit']/max(1,x['qty']),reverse=True)[:5]; best=None; cache={}
  for nlines in (2,3):
   if len(ranked)<nlines:continue
   candidates=ranked if nlines==2 else ranked[:4]
   usable=budget-nlines*s.get('fee',0)
   if usable<=0:continue
   for order in permutations(candidates,nlines):
    for fractions in product((.25,.5,.75,1),repeat=nlines-1):
     left=cap; cash=usable; alloc=[]
     for i,r in enumerate(order):
      q=min(r['qty'],left,int(cash/r['origin']['buy']),max(1,int(cap*fractions[i])) if i<nlines-1 else left)
      if q<1 or q*(r['dest']['sell']-r['origin']['buy'])<=s['fee']:break
      alloc.append((r,q));left-=q;cash-=q*r['origin']['buy']
     if len(alloc)!=nlines:continue
     lines=[]
     for r,q in alloc:
      k=(r['origin']['cid'],q)
      if k not in cache:
       profit=q*(r['dest']['sell']-r['origin']['buy'])-s['fee'];v={**r,'qty':q,'cost':q*r['origin']['buy'],'profit':profit,'rate':profit*60/r['minutes'],'risk':a.risk_for(r['origin'],r['dest'],q,groups[r['origin']['cid']],s)};enrich(a,v,s,mod);cache[k]=v
      lines.append(cache[k])
     profit=sum(l['profit'] for l in lines); minutes=max(l['minutes'] for l in lines)+max(1,s.get('extra_cargo_minutes',8))*(nlines-1); stress=sum(l['intel']['stress_profit'] for l in lines); rate=stress*60/minutes
     if best is None or priority({'lines':lines})[0]*profit*60/minutes>priority({'lines':best[1]})[0]*best[2]*60/best[3]:best=(rate,lines,profit,minutes)
  if best:
   rate,lines,profit,minutes=best; x=lines[0]; risk=dict(max((l['risk'] for l in lines),key=lambda z:z['score'])); risk['reasons']=list(risk['reasons']); total_cost=sum(l['cost'] for l in lines)
   if total_cost>max(1,s['balance'])*.5 and not any(l['cost']>max(1,s['balance'])*.5 for l in lines):
    risk['score']=min(100,risk['score']+4);risk['label']='Kritické' if risk['score']>=80 else 'Vysoké' if risk['score']>=60 else 'Střední' if risk['score']>=35 else 'Nízké';risk['reasons'].append('Součet komodit: více než 50 % kapitálu')
   ident='mix:'+':'.join(map(str,[x['origin']['tid'],x['dest']['tid'],*sorted(l['origin']['cid'] for l in lines)]));out.append({**x,'mixed':True,'mix_id':ident,'lines':lines,'qty':sum(l['qty'] for l in lines),'cost':total_cost,'profit':profit,'rate':profit*60/minutes,'minutes':minutes,'risk':risk,'intel':{'stress_rate':round(rate),'stress_profit':sum(l['intel']['stress_profit'] for l in lines),'capital_at_risk':sum(l['intel']['capital_at_risk'] for l in lines),'version':mod[0]}})
   combined=out[-1];combined['capacity_unverified']=any(l.get('capacity_unverified') for l in lines);combined['risk']['assessment']=assessment(combined,s,lines);combined['risk']['confidence']=combined['risk']['assessment']['confidence'];combined['intel'].update(full_exposure=round(total_cost),scenario_validated=combined['risk']['assessment']['scenario_validated'])
 return out

def status(c,rows):
 v=active_version(c,rows); n=c.execute('select count(*) from intel_obs where version=?',(v,)).fetchone()[0]; pairs=c.execute('select count(*) from (select distinct cid,tid from intel_obs where version=?)',(v,)).fetchone()[0]; imported=c.execute('select count(*) from intel_import where version=? and ok=1',(v,)).fetchone()[0];return {'version':v,'observations':n,'pairs':pairs,'imported':imported,'total':len({(r['cid'],r['tid']) for r in rows}),'history_waiting':v=='unknown','capacity_pairs':c.execute('select count(*) from market_capacity where version=? and full_max is not null and full_max>=stock_max',(v,)).fetchone()[0],'capacity_imported':c.execute('select count(*) from capacity_import where version=? and ok=1',(v,)).fetchone()[0]}

FILL_LABELS={1:'Prázdný sklad',2:'Velmi nízké zásoby',3:'Nízké zásoby',4:'Střední zásoby',5:'Vysoké zásoby',6:'Velmi vysoké zásoby',7:'Plný sklad'}

def _alt_row(a,c,r,s,b,distances):
 q=r['qty']; est=a.estimated_demand(b); demand=b.get('demand')
 known=demand if demand is not None and demand>0 else None
 expected=known if known is not None else est
 qty=min(q,int(expected)) if expected else 0
 age=a.observation_age(b,'sell'); age=age if age!=float('inf') else None
 km=a.distance_cached(distances,r['dest']['tid'],b['tid'])
 minutes=round(max(5,min(35,km/2+4)) if km is not None else (18 if b['system']!=r['dest']['system'] else 10),1)
 fill=b.get('sell_status')
 confidence='vyšší' if age is not None and age<3 and fill in (1,2,3) else 'střední' if age is not None and age<24 else 'nízká'
 return {'terminal':b['terminal'],'tid':b['tid'],'system':b.get('system'),'qty':qty,'demand':demand,'estimated_demand':round(est) if est is not None else None,'unknown_capacity':expected is None,'age':age,'report_age':b.get('sell_report_age'),'price':b['sell'],'profit':round(qty*(b['sell']-r['origin']['buy'])-s['fee']) if qty else None,'minutes':minutes,'distance':km,'full':qty>=q,'fresh':age is not None and age<3,'stale':age is None or age>=24,'fill_status':fill if fill in FILL_LABELS else None,'fill_label':FILL_LABELS.get(fill),'confidence':confidence,'source':b.get('sell_source')}

def exit_options(a,c,r,s,rows,limit=6):
 # Alternatives stay visible even with old reports (up to a week): the pilot
 # can reroute manually and judges the report age shown next to each option.
 distances=a.get(c,'distances',{}); opts=[]
 for b in rows:
  if b['cid']!=r['origin']['cid'] or b['tid'] in (r['dest']['tid'],r['origin']['tid']):continue
  if not a.pair(r['origin'],b,s) or not a.alt_eligible(b,s,168):continue
  opts.append(_alt_row(a,c,r,s,b,distances))
 def rank(x):
  age=x['age'] if x['age'] is not None else 999
  freshness=1/(1+age/24)
  return (x['qty']*freshness, x['profit'] or -10**9, -age)
 return sorted(opts,key=rank,reverse=True)[:limit]

def split_plan(a,c,r,s,rows,opts=None):
 # When no single station plausibly takes the whole load, combine the
 # destination with up to two alternatives into a split-sale plan.
 q=r['qty']; dest=r['dest']; est=a.estimated_demand(dest)
 dest_qty=min(q,int(dest['demand'])) if dest.get('demand') else (min(q,int(est)) if est else 0)
 if dest_qty>=q:return None
 opts=exit_options(a,c,r,s,rows,limit=8) if opts is None else opts
 candidates=[]
 if dest_qty>0:
  age=a.observation_age(dest,'sell')
  candidates.append({'terminal':dest['terminal'],'tid':dest['tid'],'qty':dest_qty,'price':dest['sell'],'age':age if age!=float('inf') else None,'report_age':dest.get('sell_report_age'),'fill_status':dest.get('sell_status'),'fill_label':FILL_LABELS.get(dest.get('sell_status')),'minutes':0,'primary':True})
 candidates += [dict(x) for x in opts if x['qty']>0]
 if not candidates:return None
 legs=[]; left=q
 for x in candidates:
  if left<=0 or len(legs)>=3:break
  take=min(left,x['qty'])
  if take<=0:continue
  legs.append({**x,'qty':take,'profit':round(take*(x['price']-r['origin']['buy']))}); left-=take
 if len(legs)<2:return None
 extra_minutes=round(sum(x.get('minutes') or 0 for x in legs[1:])+8*(len(legs)-1),1)
 return {'legs':legs,'covered':q-left,'qty':q,'complete':left<=0,'profit':round(sum(x['profit'] for x in legs)-s['fee']*len(legs)),'extra_minutes':extra_minutes}

def chain(a,c,s,rows,h,rs):
 # Bounded forward simulation: spend only available capital, deplete every used market side.
 if not rs or s.get('balance') is None:return []
 # Use the selected route mode. Repeat market capacity is not assumed to regenerate.
 chosen=next((r for r in rs if not any(l.get('capacity_unverified') for l in r.get('lines') or [r])),None)
 if not chosen:return []
 cash=s['balance']; out=[]; stock={}; demand={}; last=a.get(c,'last_terminal'); current=chosen
 for _ in range(3):
  lines=current.get('lines') or [current]; available=max(0,min(s['budget'],cash-s['reserve'])); amount=0; profit=0; cost=0; selected=[]
  for l in lines:
   x,y=l['origin'],l['dest']; sk=(x['cid'],x['tid']); dk=(y['cid'],y['tid']); quantity=min(l['qty'],stock.get(sk,x.get('stock') or 0),demand.get(dk,y.get('demand') or 0),int(available/x['buy'])); quantity=int(quantity)
   if quantity<=0:continue
   if quantity*(y['sell']-x['buy'])<=s['fee']:continue
   selected.append((l,quantity,sk,dk)); amount+=quantity; cost+=quantity*x['buy'];available-=quantity*x['buy'];profit+=quantity*(y['sell']-x['buy'])-s['fee']
  if not selected or (current.get('mixed') and len(selected)<2):break
  for l,q,sk,dk in selected:
   stock[sk]=stock.get(sk,l['origin']['stock'])-q; demand[dk]=demand.get(dk,l['dest']['demand'])-q
  mins=current['minutes'] if not out else current['minutes']-current.get('empty_minutes',0)
  out.append({'commodity':' + '.join(l['origin']['commodity'] for l,q,sk,dk in selected),'from':current['origin']['terminal'],'to':current['dest']['terminal'],'qty':amount,'profit':round(profit),'minutes':round(mins,1)})
  cash+=profit;last=current['dest']; candidates=[]
  for r in rs:
   # Prefer same physical terminal/location, not an unexplained cross-system relocation.
   if r['origin']['tid']!=last['tid'] and r['origin'].get('location')!=last.get('location'):continue
   lns=r.get('lines') or [r]
   if not all(stock.get((l['origin']['cid'],l['origin']['tid']),l['origin']['stock'])>0 and (demand.get((l['dest']['cid'],l['dest']['tid']),l['dest']['demand']) or 0)>0 for l in lns):continue
   candidates.append(r)
  if not candidates:break
  current=max(candidates,key=lambda r:r['intel']['stress_rate'])
 return out


def radar_eligible(r):
 return r['risk']['score']<60 and all(max(l['origin'].get('buy_age',999) if l['origin'].get('buy_age') is not None else 999,l['dest'].get('age',999) if l['dest'].get('age') is not None else 999)<=6 for l in r.get('lines') or [r]) and r['qty']>0

def radar_key(r):
 return (tuple(sorted(l['origin']['cid'] for l in r.get('lines') or [r])),r['origin']['tid'])

def radar_signature(r):
 return [(l['origin']['cid'],l['origin']['tid'],l['dest']['tid'],l['origin'].get('buy_ts',l['origin'].get('ts')),l['dest'].get('sell_ts',l['dest'].get('ts')),l['qty']) for l in r.get('lines') or [r]]
