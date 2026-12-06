"""One origin, one initial destination; each line is independently confirmed after handling."""
import time

def start(a,c,s,d):
 ss={**s,'cargo_mode':'mixed'}; rr=a.routes(c,ss,a.market(c),a.history(c),None); r=next((x for x in rr if x.get('mix_id')==d.get('mix_id')),None)
 if not r:raise ValueError('Kombinace již není dostupná. Obnov trasy.')
 if not a.get(c,'session'):a.start_session(c,s)
 lines=[{**x,'planned':x['qty'],'bought':0,'remaining':0,'sold':0,'actual_cost':0,'actual_revenue':0,'actual_fees':0,'buy_done':False,'sell_done':False} for x in r['lines']]
 return {**r,'lines':lines,'intel_version':r['intel']['version'],'intel_outcomes':[],'planned_profit':r['profit'],'planned_qty':r['qty'],'ship':s['ship'],'leg_from':a.get(c,'last_terminal'),'legs':[],'phase':0,'since':time.time(),'times':[0]*6,'opening':s['balance'],'fee_items':[],'remaining':0,'cost':0,'revenue':0,'fees':0,'blocked':[],'redirects':[],'started':time.time()}

def perform(a,c,s,m,d):
 typ=d['action']; p=m['phase']; lines=m['lines']
 if typ=='pause':
  if m['since'] is None:m['since']=time.time()
  else:m['times'][p]+=max(0,time.time()-m['since']);m['since']=None
  return m
 if typ=='correct':m['times'][p]=max(0,a.num(d['seconds']));m['since']=time.time() if m['since'] is not None else None;return m
 if m['since'] is None:raise ValueError('Nejdřív obnov časomíru.')
 if typ=='loss':
  if d.get('confirmed') is not True:raise ValueError('Potvrď skutečnou ztrátu zbývajícího nákladu.')
  if p in (0,3):a.record_leg(c,s,m,m.get('leg_from'),None,unknown=True)
  a.put(c,'last_terminal',None);a.finish(c,m,s,'loss');return None
 if typ=='mixed_redirect':
  if p not in (3,4):raise ValueError('Přesměrování až po nakládce.')
  rows=a.market(c); tid=int(d['tid']); candidates={r['cid']:r for r in rows if r['tid']==tid and a.alt_eligible(r,s,168) and (s['cross'] or r['system']==m['dest']['system'])}
  if not any(l['origin']['cid'] in candidates for l in lines if l['remaining']):raise ValueError('Cíl nemá hlášený výkup žádné zbývající komodity.')
  if p==3:a.record_leg(c,s,m,m.get('leg_from'),None,unknown=True);m['leg_from']=None
  else:m['leg_from']=m['dest']
  m.setdefault('redirect_details',[]).append({'from':m['dest']['terminal'],'to':next(iter(candidates.values()))['terminal'],'time':time.time()});m['redirects'].append(m['dest']['terminal']);m['dest']=next(iter(candidates.values()))
  for l in lines:
   if l['remaining']:l['dest']=candidates.get(l['origin']['cid'],{**m['dest'],'cid':l['origin']['cid'],'commodity':l['origin']['commodity'],'sell':0,'demand':None,'age':None,'sell_source':'Bez hlášeného výkupu'})
  a.advance(m,3);return m
 if typ=='mixed_store':
  if p!=4 or d.get('confirmed') is not True:raise ValueError('Potvrď fyzické uložení všech zbývajících komodit na stanici.')
  lots=a.get(c,'warehouse',[]); stored=0; qty=0
  for l in lines:
   q=l['remaining']
   if not q:continue
   cost=l['actual_cost']*q/l['bought'];r=l['dest'];stored+=cost;qty+=q
   lots.append({'id':str(time.time_ns()),'season':s['season'],'cid':r['cid'],'tid':r['tid'],'terminal':r['terminal'],'commodity':r['commodity'],'system':r['system'],'qty':q,'cost':cost,'added':time.time()});l['remaining']=0
  m['stored_cost']=stored;m['stored_qty']=qty;m['remaining']=0;a.put(c,'warehouse',lots);x=a.get(c,'session');x['inventory_adjustment']=x.get('inventory_adjustment',0)+stored;a.put(c,'session',x);a.finish(c,m,s,'stored');return None
 if typ!='mixed_next':raise ValueError('Použij ovládání kombinované mise.')
 if p in (0,3):
  dest=m['origin'] if p==0 else m['dest'];a.record_leg(c,s,m,m.get('leg_from'),dest,at_origin=(p==0 and d.get('at_origin') is True));a.put(c,'last_terminal',dest);a.advance(m,1 if p==0 else 4);return m
 if p not in (1,4):raise ValueError('Neplatná fáze.')
 if d.get('confirmed') is not True:raise ValueError('Potvrď skutečné dokončení nakládky/vykládky.')
 i=int(d['line']);l=lines[i] if 0<=i<len(lines) else None
 if not l or (p==1 and l['buy_done']) or (p==4 and not l['remaining']):raise ValueError('Položka již byla zpracována.')
 q=a.exact_qty(d['qty'],a.ship(s)['capacity']-sum(z['remaining'] for z in lines) if p==1 else l['remaining']);price=a.valid_money(d.get('price',0));fee=a.valid_money(d.get('fee',0));extra=a.valid_money(d.get('unrefunded',0))
 if q and not price:raise ValueError('Zadej skutečnou cenu.')
 if p==1:
  if q*price+fee+extra>s['balance']:raise ValueError('Nedostatečný kapitál.')
  s['balance']-=q*price+fee+extra;l.update(bought=q,remaining=q,actual_cost=q*price,buy_done=True);m['cost']+=q*price;m['fees']+=fee+extra;l['actual_fees']+=fee+extra
  if q:a.record_tx(c,l['origin'],'buy',q)
  if d.get('market_result') is True:m['intel_outcomes'].append({'cid':l['origin']['cid'],'tid':l['origin']['tid'],'side':'buy','planned':l['planned'],'actual':q})
  if all(z['buy_done'] for z in lines):
   m['qty']=sum(z['bought'] for z in lines);m['remaining']=sum(z['remaining'] for z in lines)
   if not m['remaining']:a.finish(c,m,s,'cancelled');return None
   m['leg_from']=m['origin'];a.advance(m,3)
 else:
  if extra:raise ValueError('Při prodeji použij jen skutečný poplatek.')
  if not q and not fee and d.get('market_result') is not True:raise ValueError('Zadej prodej nebo potvrď nedostupný výkup.')
  if s['balance']+q*price-fee<0:raise ValueError('Zůstatek by byl záporný.')
  planned=l['remaining'];s['balance']+=q*price-fee;l['remaining']-=q;l['sold']+=q;l['actual_revenue']+=q*price;l['actual_fees']+=fee;m['revenue']+=q*price;m['fees']+=fee
  if q:a.record_tx(c,l['dest'],'sell',q)
  if d.get('market_result') is True:m['intel_outcomes'].append({'cid':l['dest']['cid'],'tid':l['dest']['tid'],'side':'sell','planned':planned,'actual':q})
  if not q and d.get('market_result') is True:c.execute('insert or replace into observations values(?,?,?,?)',(l['dest']['cid'],l['dest']['tid'],time.time(),0))
 m['fee_items'].append({'type':('Nakládka' if p==1 else 'Vykládka')+' · '+l['origin']['commodity'],'amount':fee+extra});m['remaining']=sum(z['remaining'] for z in lines)
 if p==4 and not m['remaining']:a.finish(c,m,s,'done');return None
 return m
