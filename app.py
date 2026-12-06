import i18n, intelligence, mixed_mission, capacity, connect_api, core, updates, autopilot, artwork
import os, json, sqlite3, time, threading, math, urllib.request, urllib.parse, queue, sys, hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from collections import defaultdict
from contextlib import contextmanager
DATA=Path(os.environ.get('DATA_DIR','./data')); DATA.mkdir(parents=True,exist_ok=True)
DB=DATA/'verse.sqlite3'; LOCK=threading.RLock(); SYNC=threading.Lock()
BASE='https://api.uexcorp.uk/2.0/'
VERSION='1.7.10'
DIST_QUEUE=queue.Queue(maxsize=250); DIST_PENDING=set(); DIST_LOCK=threading.Lock()
DEFAULT={'balance':None,'ship':'MISC Starfarer','ships':[{'name':'MISC Starfarer','capacity':291,'owned':True}], 'systems':['Stanton'],'cross':False,'cross_only':False,'cargo_mode':'single','extra_cargo_minutes':8,'budget':500000,'reserve':100000,'max_age':24,'minutes':25,'fee':0,'sort':'rate','season':1}
PHASES=['Cesta k nákupu','Nákup','Nakládka','Přeprava','Prodej','Vykládka']
@contextmanager
def db():
    with LOCK:
        c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
        try:
            yield c; c.commit()
        finally: c.close()
def get(c,k,d=None):
    r=c.execute('select value from kv where key=?',(k,)).fetchone(); return json.loads(r[0]) if r else d
def put(c,k,v): c.execute('insert or replace into kv values(?,?)',(k,json.dumps(v,ensure_ascii=False)))
def init():
    with db() as c:
        c.executescript('''create table if not exists kv(key text primary key,value text); create table if not exists history(id integer primary key, season integer, payload text); create table if not exists observations(commodity integer, terminal integer, ts real, demand real, primary key(commodity,terminal)); create table if not exists market_history(ts real, payload text);''')
        intelligence.install(c); capacity.install(c)
        if get(c,'settings') is None: put(c,'settings',DEFAULT)
        if not get(c,'fee_disabled_v154'):
            existing=settings(c);existing['fee']=0;put(c,'settings',existing);put(c,'fee_disabled_v154',True)
        if not get(c,'fleet_owned_only_v176'):
            existing=settings(c); owned=[x for x in existing.get('ships',[]) if x.get('owned')]
            if owned:
                existing['ships']=owned
                if existing.get('ship') not in [x['name'] for x in owned]: existing['ship']=owned[0]['name']
                put(c,'settings',existing)
            put(c,'fleet_owned_only_v176',True)
        if not get(c,'nyx_enabled_v176'):
            existing=settings(c)
            if 'Nyx' not in existing.get('systems',[]):
                existing['systems']=[*existing.get('systems',[]),'Nyx']; put(c,'settings',existing)
            put(c,'nyx_enabled_v176',True)
        if get(c,'market') is None: put(c,'market',[])
        if get(c,'warehouse') is None: put(c,'warehouse',[])
        if get(c,'notices') is None: put(c,'notices',[])
        if get(c,'finance_log') is None: snapshot(c,settings(c),'Začátek evidence v1.0.2')
        # Preserve a v1.0 mission and its already-booked transactions if upgrading mid-flight.
        m=get(c,'mission'); s=settings(c)
        if m and not get(c,'session'):
            x=start_session(c,s); x['opening']=s['balance']+m.get('cost',0)+m.get('fees',0)-m.get('revenue',0); x['started']=m.get('started',x['started']); put(c,'session',x)
            if m['phase']>0: record_leg(c,s,m,None,None,unknown=True)
            if m['phase']>=3: m['leg_from']=m['origin']
            put(c,'mission',m)
def num(x,d=0):
    try:
        n=float(x); return n if math.isfinite(n) else d
    except (ValueError,TypeError): return d
def flag(x): return str(x).lower() in ('1','true')
def fetch(path,auth=None):
    api_gate()
    headers={'User-Agent':'VERSE-TRADE/1.6.0 (personal app)','Accept':'application/json'}
    if auth: headers.update({'Authorization':'Bearer '+auth['token'],'secret-key':auth['secret']})
    req=urllib.request.Request(BASE+path,headers=headers)
    try:
        with (urllib.request.build_opener(NoRedirect()).open(req,timeout=40) if auth else urllib.request.urlopen(req,timeout=40)) as r: v=json.load(r)
    except urllib.error.HTTPError as e:
        if e.code==429: api_backoff(e.headers.get('Retry-After'))
        raise ValueError('UEX HTTP '+str(e.code)) from None
    if isinstance(v,dict) and v.get('status')=='requests_limit_reached': api_backoff(60)
    if not isinstance(v,dict) or not isinstance(v.get('data'),(list,dict)) or v.get('status') not in ('ok',None): raise ValueError('Nečekaná odpověď UEX: '+str(v.get('status')))
    return v['data'] if isinstance(v['data'],list) else [v['data']]
def uex_game_version(result):
    # UEX data_parameters nests the live patch as data.global.game_version;
    # fetch() unwraps data, so accept that shape and older flat variants.
    stack=list(result) if isinstance(result,list) else [result]
    while stack:
        x=stack.pop(0)
        if not isinstance(x,dict): continue
        g=x.get('global')
        if isinstance(g,dict) and g.get('game_version'): return str(g['game_version'])
        if x.get('game_version'): return str(x['game_version'])
        stack.extend(v for v in x.values() if isinstance(v,(dict,list)))
    return None
def sync():
    if not SYNC.acquire(False): return
    try:
        terms={int(t['id']):t for t in fetch('terminals?type=commodity')}; rows=[]
        with db() as c: parameters=get(c,'intel_parameters',{})
        if not parameters.get('version') or time.time()-parameters.get('checked',0)>3600:
            try:
                v=uex_game_version(fetch('data_parameters'))
                if v:
                    changed=parameters.get('version')!=v
                    parameters={'checked':time.time(),'version':v,'version_changed_at':time.time() if changed else parameters.get('version_changed_at')}
                    with db() as c: put(c,'intel_parameters',parameters)
            except Exception: pass
        with db() as c: put(c,'terminals',[term_row(t) for t in terms.values()])
        for p in fetch('commodities_prices_all'):
            t=terms.get(int(p.get('id_terminal',0))); 
            if not t or not flag(t.get('is_available_live')) or flag(t.get('is_player_owned')): continue
            system_name=t.get('star_system_name');
            if system_name not in ('Stanton','Pyro','Nyx'): continue
            rows.append({'cid':int(p['id_commodity']),'tid':int(p['id_terminal']),'commodity':p.get('commodity_name') or '?','terminal':t.get('fullname') or t.get('name') or p.get('terminal_name'),'system':system_name,'auto':flag(t.get('is_auto_load')),'dock':flag(t.get('has_loading_dock')) and flag(t.get('has_docking_port')),'buy':num(p.get('price_buy')),'sell':num(p.get('price_sell')),'stock':num(p.get('scu_buy'),None),'demand':num(p.get('scu_sell'),None),'sell_stock':num(p.get('scu_sell_stock'),None),'sell_status':num(p.get('status_sell'),None),'buy_status':num(p.get('status_buy'),None),'location':location_key(t),'place':t.get('space_station_name') or t.get('outpost_name') or t.get('city_name') or t.get('poi_name'),'planet':t.get('planet_name'),'moon':t.get('moon_name'),'terminal_name':t.get('name'),'quality':num(p.get('quality'),None),'ts':num(p.get('date_modified')) or num(p.get('date_added')),'public':True,'version':p.get('game_version') or parameters.get('version')})
        if not rows: raise ValueError('UEX nevrátil použitelná data, stará cache zachována.')
        with db() as c:
            old=get(c,'market',[]); put(c,'market',rows); put(c,'sync',{'time':time.time(),'error':None})
            intelligence.capture(sys.modules[__name__],c)
            if old!=rows: c.execute('insert into market_history values(?,?)',(time.time(),json.dumps(rows)))
            c.execute('delete from market_history where ts<?',(time.time()-30*86400,)); update_notices(c,settings(c),market(c))
    except Exception as e:
        with db() as c: put(c,'sync',{'time':get(c,'sync',{}).get('time'),'error':str(e)})
    finally: SYNC.release()
def worker():
    while True:
        sync(); sync_catalog(); last=time.monotonic()
        while True:
            time.sleep(10)
            with db() as c: active=bool(get(c,'mission') or any(x['qty']>0 and x['season']==settings(c)['season'] for x in get(c,'warehouse',[])))
            if time.monotonic()-last >= (300 if active else 900): break
LIVE_REPORT_STATUSES=('pending','under_review','approved','consolidated')

def usable_report(r,now,version=None):
    # Moderation is not a prerequisite for the personal live market.
    # Explicit rejection, disputes, PTU and a different known patch remain exclusions.
    return (r.get('status') in LIVE_REPORT_STATUSES and not r.get('contested') and not r.get('ptu')
            and now-7*86400<=r['date_added']<=now+300
            and (not version or not r.get('version') or str(r['version'])==str(version)))

def raw_sell_present(rp):
    return rp.get('sell_stock') is not None and rp.get('sell_status',0)>0

def market(c):
    obs={(r['commodity'],r['terminal']):r for r in c.execute('select * from observations')}; rows=get(c,'market',[])
    terms={r['tid']:r for r in get(c,'terminals',[])}; by={(r['cid'],r['tid']):r for r in rows}; baseline={k:dict(v) for k,v in by.items()}; names={r['cid']:r['commodity'] for r in rows}; now=time.time()
    reports=get(c,'reports',{}) if get(c,'uex_auth') else {}; tx=get(c,'market_tx',[]); outage=get(c,'outages',{})
    current_version=intelligence.active_version(c,rows); current_version=None if current_version=='unknown' else current_version
    caps=capacity.load(c,current_version)
    for r in rows:
        capacity.public_observation(caps,r,current_version)
        if r.get('sell_status') in range(1,8): r['sell_status_ts']=r.get('ts')
        if r.get('sell_stock') is not None:
            r['sell_stock_ts']=r.get('ts'); r['sell_stock_status']=r.get('sell_status')
    for rp in sorted(reports.values(),key=lambda x:(x['date_added'],bool(x.get('owner',True)))):
        if not usable_report(rp,now,current_version): continue
        capacity.report_observation(caps,rp,current_version)
        key=(rp['cid'],rp['tid']); t=terms.get(rp['tid']); r=by.get(key)
        if r is None:
            if not t: continue
            r={**t,'cid':rp['cid'],'commodity':names.get(rp['cid'],rp.get('name') or 'Komodita #'+str(rp['cid'])),'buy':0,'sell':0,'stock':None,'demand':None,'ts':0,'version':rp.get('version')}; rows.append(r); by[key]=r
        if current_version and r.get('version') and str(r['version'])!=current_version:
            r.update(buy=0,sell=0,stock=None,demand=None,sell_stock=None,sell_stock_ts=None,sell_stock_status=None,buy_status=None,sell_status=None,sell_status_ts=None,ts=0,version=current_version); baseline[key]=dict(r)
        source=('Můj report ' if rp.get('owner',True) else 'Komunita UEX · ')+rp['status']
        for side,qty in [('buy','stock'),('sell','demand')]:
            rt=r.get(side+'_order_ts',r.get(side+'_ts',r['ts'])); ts=rp['date_added']; base=baseline.get(key,{})
            # A matching consolidated observation may carry an older observation time than the public aggregation.
            # Other newer public observations win; own report wins a timestamp tie over community.
            public_same=(rp['status']=='consolidated' and rp.get('consolidated',0) and base.get('ts',0)>=rp['consolidated'] and base.get(side)==rp.get(side) and (base.get('sell_stock') if side=='sell' else base.get(qty))==(rp.get('sell_stock',rp.get(qty)) if side=='sell' else rp.get(qty)))
            if ts<rt and not (public_same and not r.get(side+'_report_ts')): continue
            price=rp.get(side); amount=rp.get(qty); status=rp.get(side+'_status')
            if rp.get('missing'): price=0; amount=0
            if side=='sell':
                # /data_info scu_sell is reported inventory, NOT forecast demand.
                if (price is None or price<=0) and not rp.get('missing') and not (status==7 or (status and raw_sell_present(rp))): continue
                if price is not None and price>0: r['sell']=price
                elif rp.get('missing'): r['sell']=0
                raw=rp.get('sell_stock',amount)
                same=raw is not None and raw==base.get('sell_stock') and status==base.get('sell_status') and not rp.get('missing') and status!=7
                r['sell_report_ts']=ts; r['sell_report_id']=rp.get('id'); r['sell_report_status']=rp['status']; r['sell_report_source']=source
                if raw is not None and status in range(1,8) and not rp.get('missing'):
                    r['sell_stock']=raw; r['sell_stock_ts']=ts; r['sell_stock_status']=status
                if status in range(1,8): r['sell_status']=status; r['sell_status_ts']=ts
                if rp.get('missing') or status==7:
                    r['demand']=0; r['sell_ts']=ts; r['sell_source']=source+' · bez výkupu'
                elif base.get('demand') is not None:
                    # Retain the last forecast even when reported inventory changes. Never relabel it as a new measurement.
                    # An increase in trader inventory may reduce capacity; use a conservative adjustment only.
                    old_stock=base.get('sell_stock'); delta=max(0,raw-old_stock) if raw is not None and old_stock is not None else 0
                    r['demand']=max(0,base['demand']-delta); r['sell_ts']=base.get('sell_ts',base['ts']); r['sell_source']='UEX odhad · '+source+' (poptávka nepřeměřena)'
                    r['demand_carried']=True
                else:
                    r['demand']=None; r['sell_ts']=0; r['sell_source']=source+' · výkup neznámý'
                r['sell_order_ts']=max(rt,ts)
            else:
                if (price is None or price<=0) and not rp.get('missing') and not (status==1 or (status and amount is not None)): continue
                if price is not None and price>0:r[side]=price
                elif rp.get('missing'):r[side]=0
                if status==1 or rp.get('missing') or amount is not None:
                    r[qty]=0 if status==1 or rp.get('missing') else amount; r[side+'_ts']=ts
                if status: r['buy_status']=status
                r[side+'_order_ts']=max(rt,ts); r[side+'_source']=source; r['buy_report_status']=rp['status']; r['buy_report_ts']=ts; r['buy_report_id']=rp.get('id')
    for r in rows:
        capacity.apply(r,caps,current_version)
        o=obs.get((r['cid'],r['tid'])); bt=r.get('buy_ts',r['ts']); st=r.get('sell_ts',r['ts']); r['source']='UEX'; r['buy_source']=r.get('buy_source','UEX'); r['sell_source']=r.get('sell_source','UEX')
        if r.get('sell_status')==7: r['demand']=0
        if r.get('buy_status')==1 and not r.get('buy_ts'): r['stock']=0
        if o and o['ts']>=st and not (r.get('sell_status')==7 and r.get('sell_report_ts',0)>o['ts']): r['demand']=o['demand']; st=o['ts']; r['sell_source']='Vlastní hlášení'; r.pop('sell_report_status',None); r.pop('demand_carried',None); r.pop('demand_capacity_estimated',None); r['sell_ts']=st
        for side,qty,ts in [('buy','stock',bt),('sell','demand',st)]:
            delta=sum(x['qty'] for x in tx if x['cid']==r['cid'] and x['tid']==r['tid'] and x['side']==side and x['ts']>ts)
            if delta and r.get(qty) is not None: r[qty]=max(0,r[qty]-delta); r[side+'_source']+=' · odhad po transakci'
        r['sell_status_age']=max(0,(now-r['sell_status_ts'])/3600) if r.get('sell_status_ts') else None
        r['buy_age']=max(0,(now-bt)/3600) if bt and bt<=now+300 else None; r['age']=max(0,(now-st)/3600) if st and st<=now+300 else None; r['sell_report_age']=max(0,(now-r['sell_report_ts'])/3600) if r.get('sell_report_ts') else None; r['buy_report_age']=max(0,(now-r['buy_report_ts'])/3600) if r.get('buy_report_ts') else None; r['source']=r['sell_source']; r['location']=r.get('location') or terms.get(r['tid'],{}).get('location') or 'terminal:'+str(r['tid']); r['outage']=outage.get(str(r['tid']),{}); r['unavailable']=bool(current_version and r.get('version') and str(r['version'])!=current_version) or r['outage'].get('until',0)>now or r.get('live') is False or terms.get(r['tid'],{}).get('live') is False
    return rows
def settings(c):
    s={**DEFAULT,**get(c,'settings',{})}
    # Old UI permitted cross-system while filtering to only one system.
    if s['cross'] and len(s['systems'])<2: s['systems']=['Stanton','Pyro','Nyx']
    if not s['cross']: s['cross_only']=False
    return s
def ship(s): return next((x for x in s['ships'] if x['name']==s['ship']),s['ships'][0])
def allowed(r,s): return r['system'] in s['systems'] and not r.get('unavailable') and r['auto'] and (not (ship(s)['name']=='MISC Hull C' or ship(s).get('loading_dock')) or r['dock']) and (r['age'] is not None and r['age']<=s['max_age'] or r.get('buy_age') is not None and r['buy_age']<=s['max_age'] or r.get('sell_report_age') is not None and r['sell_report_age']<=s['max_age'])
def pair(a,b,s): return a['tid']!=b['tid'] and (s['cross'] or a['system']==b['system'])
def history(c): return [{**json.loads(r['payload']),'history_id':r['id']} for r in c.execute('select id,payload from history order by id desc')]
def estimate(a,b,s,h):
    samples=[max(60,m['elapsed']-(m.get('times') or [0])[0])/60 for m in h if not m.get('mixed') and m.get('ship')==s['ship'] and m.get('origin',{}).get('tid')==a['tid'] and m.get('dest',{}).get('tid')==b['tid'] and m.get('status')=='done' and m.get('elapsed',0)>0 and not m.get('redirects') and not m.get('failed_attempts') and not m.get('purchase_changes') and not m.get('auto_estimates')]
    return max(0.1,round(sum(samples)/len(samples),1)) if samples else s['minutes']*(2 if a['system']!=b['system'] else 1),bool(samples)
def observation_age(r,side):
    ages=[r.get('buy_age' if side=='buy' else 'age'),r.get(side+'_report_age')]
    return min((a for a in ages if a is not None),default=float('inf'))

def sell_eligible(r,s):
    return allowed(r,s) and observation_age(r,'sell')<=s['max_age'] and r['sell']>0 and (r.get('demand') or 0)>0

def live_sell_observation(r):
    # Moderation and ownership do not change market meaning. A report of a full
    # terminal is not a sell opportunity. A price alone is not a measured SCU cap.
    return (r.get('sell_report_age') is not None and r['sell_report_age']<12
            and r['sell_report_age']<= (r.get('age') if r.get('age') is not None else float('inf'))
            and r.get('sell',0)>0 and r.get('sell_status')!=7)

def uncertain_capacity(r):
    return live_sell_observation(r) and (r.get('demand') is None or r.get('demand_carried') and r.get('demand')==0 and r.get('age',0)>=3)

def route_sell_eligible(r,s):
    return sell_eligible(r,s) or (allowed(r,s) and uncertain_capacity(r) and observation_age(r,'sell')<=s['max_age'])

def route_freshness(r):
    lines=r.get('lines') or [r]
    ages=[observation_age(l[stop],side) for l in lines for stop,side in [('origin','buy'),('dest','sell')]]
    own=[l[stop].get(side+'_report_age') for l in lines for stop,side in [('origin','buy'),('dest','sell')] if own_report(l[stop],side)]
    own_recent=any(a is not None and a<3 for a in own)
    youngest=min(ages); oldest=max(ages)
    # Recent reports are surfaced ahead of stale alternatives, not just used as a tie-breaker.
    tier=4 if oldest<3 else 3 if oldest<6 else 2 if youngest<3 else 1 if oldest<12 else 0
    return {'tier':tier,'own_recent':own_recent,'youngest':youngest if math.isfinite(youngest) else None,'oldest':oldest if math.isfinite(oldest) else None}


def fresh_capacity(r,q):
    age=r.get('age'); d=r.get('demand')
    if age is None or age>=12 or d is None or d<q or (r.get('public') and 'sell_status' not in r and r.get('sell_source')!='Vlastní hlášení'): return False
    # Near-full capacity is unreliable with older data.
    return age<3 or d>=q*(2 if age<6 else 5)

def estimated_demand(r):
    # Historical full-warehouse reference minus reported inventory, when both
    # are known. This is an estimate, never a confirmed buyback quantity.
    cap=r.get('sell_capacity_max'); stock=r.get('sell_stock')
    if cap is None or stock is None: return None
    try: return max(0.0,float(cap)-float(stock))
    except (TypeError,ValueError): return None

def alt_eligible(r,s,max_age_h=168):
    # Manual rerouting may rely on old reports: keep them visible for up to a
    # week, clearly aged, instead of hiding everything past the route filter.
    if r.get('unavailable') or not r.get('auto') or r.get('sell',0)<=0: return False
    if r.get('sell_status')==7: return False
    if ship(s).get('loading_dock') and not r.get('dock'): return False
    age=observation_age(r,'sell')
    if age>max_age_h: return False
    return (r.get('demand') or 0)>0 or (r.get('sell_status') or 99)<=3 or estimated_demand(r)

def viable_locations(a,q,rows,s):
    # Realistic backups: a station that plausibly takes cargo (known demand or
    # a low reported warehouse fill) with data up to 12 h old counts, even if
    # it cannot provably absorb the whole load on its own.
    out=set()
    for x in rows:
        if x['cid']!=a['cid'] or not pair(a,x,s): continue
        if not s['cross'] and x['system'] not in s['systems']: continue
        if alt_eligible(x,s,12): out.add(x.get('location') or 'terminal:'+str(x['tid']))
    return out

def own_report(r,side):
    return any(str(r.get(k,'')).startswith(('Můj report','Vlastní hlášení')) for k in (side+'_source',side+'_report_source'))

def _interp(points,x):
    # Smooth (log-space) interpolation between anchor points; no cliff jumps.
    if x<=points[0][0]: return points[0][1]
    for (x0,y0),(x1,y1) in zip(points,points[1:]):
        if x<=x1:
            f=(math.log1p(x)-math.log1p(x0))/(math.log1p(x1)-math.log1p(x0))
            return y0+(y1-y0)*f
    return points[-1][1]

def capacity_pressure(age,amount,q):
    # Heuristic, not a probability. Reserve and age both decay smoothly.
    if amount is None: return 70
    if amount<q: return round(min(95,58+37*(1-amount/q)))
    ratio=amount/q
    reserve=_interp([(1,38),(1.15,32),(2,20),(2.5,16),(5,8),(10,3),(20,1)],ratio)
    if age is None: age_points=30
    else: age_points=_interp([(0,0),(0.25,1),(1,3),(3,8),(6,16),(12,26),(24,38),(72,48)],age)
    if ratio>=5: age_points*=.85
    elif ratio>=2: age_points*=.9
    stale=0
    if age is not None and age>=12: stale=min(16,(age-12)*1.3)
    return round(min(95,5+reserve+age_points+stale))

def buy_pressure(age,stock,q):
    # Purchase risk is separate: if the stock is not there you simply do not
    # buy, no capital gets trapped. Fresh stock covering qty is low risk even
    # when stock == qty exactly.
    if stock is None: return 65
    if stock<q: return round(min(90,50+40*(1-stock/q)))
    ratio=stock/q
    reserve=_interp([(1,14),(1.5,9),(2,6),(5,2),(10,0)],ratio)
    if age is None: age_points=22
    else: age_points=_interp([(0,0),(1,2),(3,6),(6,12),(12,20),(24,30)],age)
    return round(min(80,4+reserve+age_points))

SELL_FILL_LABELS={1:'Prázdný sklad',2:'Velmi nízké zásoby',3:'Nízké zásoby',4:'Střední zásoby',5:'Vysoké zásoby',6:'Velmi vysoké zásoby',7:'Plný sklad'}

def risk_for(a,b,q,rows,s,locations=None):
    q=max(1,q); locations=viable_locations(a,q,rows,s) if locations is None else locations
    primary=b.get('location') or 'terminal:'+str(b['tid'])
    backups=len(locations-{primary})
    reasons=[]; age=(b.get('age') if b.get('age') is not None else float('inf')) if b.get('demand_capacity_estimated') else observation_age(b,'sell'); age=age if math.isfinite(age) else None; ba=a.get('buy_age'); d=b.get('demand'); stock=a.get('stock')
    report_age=b.get('sell_report_age'); fill=b.get('sell_status')
    uncertain=uncertain_capacity(b); carried=live_sell_observation(b) and (b.get('age') is None or b['age']>=12)
    est=estimated_demand(b)
    fresh_low_fill=report_age is not None and report_age<1 and fill in (1,2)
    sell=capacity_pressure(age,d,q); buy=buy_pressure(ba,stock,q)
    if uncertain:
        # A fresh report of an empty/near-empty warehouse is positive evidence
        # the terminal is hungry, even though the exact buyback SCU is unknown.
        if fresh_low_fill:
            sell=26 if fill==1 else 31
            if est is not None:
                sell=22 if est>=2*q else 27 if est>=q else 36 if est>=q/2 else 48
                reasons.append('Čerstvý report a nízký sklad; odhad volné kapacity z historického maxima skladu')
            else:
                reasons.append('Čerstvý report a prázdný/nízký sklad – terminál pravděpodobně přijímá, přesné množství neznámé')
        else:
            sell=round(_interp([(0,30),(1,33),(3,38),(6,46),(12,56)],age if age is not None else 12))
            if fill in (1,2): sell=max(24,sell-10); reasons.append('Nízký sklad dle hlášení, výkupní množství neznámé')
            else: reasons.append('Výkupní množství neznámé; plánované SCU není potvrzený výkup')
    elif carried:
        sell=max(sell,15); reasons.append('Výkupní množství je starší odhad, cena/hlášení je aktuální')
    elif b.get('demand_capacity_estimated'):
        reasons.append('Výkup dopočten z hlášené zásoby a historicky plného skladu')
    if (not uncertain and (d is None or d<q)) or b.get('unavailable') or not b.get('auto') or b.get('sell',0)<=0 or (fill==7 and not str(b.get('sell_source','')).startswith('Vlastní hlášení')):
        if d is not None and 0<d<q and not b.get('unavailable') and b.get('sell',0)>0 and fill!=7:
            sell=max(sell,round(min(92,58+34*(1-d/q)))); reasons.append('Hlášený výkup nestačí na celý náklad')
        else:
            sell=95; reasons.append('Neznámý, nedostatečný nebo nedostupný výkup')
    if b.get('public') and not fill and not live_sell_observation(b) and b.get('sell_source')!='Vlastní hlášení':
        sell=max(sell,55); reasons.append('Starší cache bez stavu zásob')
    if age is None or age>=24: reasons.append('Výkup: neznámé nebo ≥24 h staré údaje')
    elif age>=12: reasons.append('Výkup: údaje starší než 12 h')
    elif d is not None and d>=q and d<q*1.5: reasons.append('Malá rezerva výkupu')
    if ba is None or ba>=24: reasons.append('Nákup: neznámé nebo ≥24 h staré údaje')
    elif stock is None or stock<q: reasons.append('Nedostatečná zásoba nákupu')
    # Reported fill is ordinal, not a measured capacity or sale probability.
    fill_floor={5:60,6:80,7:95}.get(fill,0)
    if fill_floor:
        reasons.insert(0,'Výkup: '+SELL_FILL_LABELS[fill]+' dle hlášení'+(' – malý prostor nelze vyloučit' if fill<7 else ' – bez volného výkupu'))
    sell=max(sell,fill_floor)
    backup_points=8 if backups==0 else 3 if backups==1 else 0
    if backups==0: reasons.append('Bez nezávislého záložního výkupu')
    balance=max(0,s.get('balance') or 0); exposure=(a.get('buy',0)*q/balance) if balance else 0
    capital_points=6 if exposure>.8 else 3 if exposure>.5 else 0
    if capital_points: reasons.append('Více než 50 % kapitálu v nákladu')
    # Buy risk is reported separately and only weakly lifts the total: not
    # getting the cargo is an inconvenience, not trapped capital.
    buy_points=round(max(0,buy-25)*.15)
    score=min(100,max(sell,round(sell+backup_points+capital_points+buy_points)))
    score=max(score,fill_floor)
    if fresh_low_fill and not fill_floor and not b.get('demand_capacity_estimated'): confidence='vyšší'
    elif age is None or age>=12 or ba is None or ba>=12: confidence='nízká'
    elif age>=6 or ba>=6 or uncertain or carried or b.get('demand_capacity_estimated'): confidence='střední'
    else: confidence='vyšší'
    breakdown={'sell':sell,'buy':buy,'backup':backup_points,'capital':capital_points,'buy_points':buy_points}
    return {'confidence':confidence,'score':score,'label':'Kritické' if score>=80 else 'Vysoké' if score>=60 else 'Střední' if score>=35 else 'Nízké','locations':len(locations),'backups':backups,'sell_score':sell,'buy_score':buy,'breakdown':breakdown,'estimated_demand':round(est) if est is not None else None,'sell_fill_status':fill if fill in SELL_FILL_LABELS else None,'sell_fill_label':SELL_FILL_LABELS.get(fill),'sell_fill_age':b.get('sell_status_age'),'reserve_ratio':round(d/q,1) if d is not None and not uncertain else (round(est/q,1) if est is not None else None),'reasons':reasons}

def mission_market(m,rows,s):
    if not m: return None
    if m.get('mixed'):
        checks=[]
        for l in m['lines']:
            q=l['planned'] if m['phase']<=1 and not l['buy_done'] else l['remaining']
            if not q:continue
            x={**l,'qty':q,'remaining':q,'phase':m['phase']}; checks.append(mission_market(x,rows,s))
        return max(checks,key=lambda x:x['risk']['score']) if checks else None
    a=next((r for r in rows if r['cid']==m['origin']['cid'] and r['tid']==m['origin']['tid']),None)
    b=next((r for r in rows if r['cid']==m['origin']['cid'] and r['tid']==m['dest']['tid']),None)
    if not b: return {'risk':{'score':95,'label':'Kritické','locations':0,'reasons':['Cíl chybí v API']},'warning':'Cíl chybí v aktuálních datech API.'}
    q=m['qty'] if m['phase']<2 else m['remaining']; a=a or {**m['origin'],'buy_age':None,'stock':None}
    # After purchase, origin price/stock no longer determine whether cargo can be sold.
    if m['phase']>=2: a={**a,'buy_age':0,'stock':q*10,'buy':0}
    risk=risk_for(a,b,q,rows,s)
    warning=''
    if q and (risk['score']>=80 or (b.get('demand') or 0)<q or b.get('unavailable') or observation_age(b,'sell')>=12): warning='Cíl nemusí přijmout celý náklad. Prověř alternativy.'
    return {'risk':risk,'warning':warning,'demand':b.get('demand'),'age':b.get('age')}

def warehouse_view(c,s,rows):
    out=[]
    for x in get(c,'warehouse',[]):
        if x['season']!=s['season'] or x['qty']<=0: continue
        r=next((r for r in rows if r['cid']==x['cid'] and r['tid']==x['tid']),None)
        d=r.get('demand') if r else None; age=r.get('age') if r else None
        ready=bool(r and r['sell']>0 and not r.get('unavailable') and d is not None and d>0 and age is not None and age<12)
        out.append({**x,'demand':d,'age':age,'price':r['sell'] if r else None,'ready':ready,'full':bool(ready and d>=x['qty']),'source':r.get('source') if r else None})
    return out

def update_notices(c,s,rows):
    prev=get(c,'warehouse_ready',{}); notes=get(c,'notices',[]); nxt={}
    for w in warehouse_view(c,s,rows):
        key=w['id']; level=2 if w['full'] else 1 if w['ready'] else 0; nxt[key]=level
        if level>prev.get(key,0): notes.append({'id':str(time.time_ns()),'time':time.time(),'text':w['commodity']+' · '+w['terminal']+' – '+('odhad výkupu celého nákladu' if level==2 else 'odhad částečného výkupu')+' ('+str(int(w['demand']))+' SCU). Ověř ve hře.'})
    m=get(c,'mission'); info=mission_market(m,rows,s); warning=bool(m and info and info.get('warning') and (m['phase']<2 or m['remaining']>0)); key=str(m.get('started'))+':'+str(m['dest']['tid']) if m else ''
    previous=get(c,'mission_alert',{}); current={'key':key,'warning':warning}
    if m and m.get('mixed'):
        if warning and (previous.get('key')!=key or not previous.get('warning')):notes.append({'id':str(time.time_ns()),'time':time.time(),'text':'Kombinovaný náklad: některá komodita může mít nedostatečný výkup. Ověř jednotlivé položky.'})
        put(c,'mission_alert',current);put(c,'warehouse_ready',nxt);put(c,'notices',notes[-100:]);
        import connected; connected.log_notes(sys.modules[__name__],c,notes)
        return
    target=next((r for r in rows if m and r['cid']==m['origin']['cid'] and r['tid']==m['dest']['tid']),None)
    if m and m['phase']<5 and (m['phase']<2 or m['remaining']>0):
        q=m['qty'] if m['phase']<2 else m['remaining']
        demand=target.get('demand') if target else None
        price=target.get('sell',0) if target else 0
        current.update({'demand':demand,'price':price,'stock':target.get('sell_stock') if target else None,'status':target.get('sell_status') if target else None,'locations':(info or {}).get('risk',{}).get('locations'), 'report_status':target.get('sell_report_status') if target else None})
        changes=[]
        if previous.get('key')==key and 'demand' in previous:
            if demand!=previous['demand']: changes.append('poptávka '+str(previous['demand'] if previous['demand'] is not None else 'neznámá')+' → '+str(demand if demand is not None else 'neznámá')+' SCU')
            if price!=previous.get('price'): changes.append('cena '+str(previous.get('price'))+' → '+str(price)+' aUEC/SCU')
            if current['stock']!=previous.get('stock') or current['status']!=previous.get('status'): changes.append('změna hlášených zásob / stavu skladu')
            if current['locations']!=previous.get('locations'): changes.append('použitelná místa: '+str(current['locations']))
            if current['report_status']!=previous.get('report_status') and current['report_status'] in ('pending','under_review'): changes.append('nové živé hlášení')
        if warning and (previous.get('key')!=key or not previous.get('warning')): changes.append(info['warning'])
        if changes:
            notes.append({'id':str(time.time_ns()),'time':time.time(),'kind':'mission_live','key':key,'text':m['origin']['commodity']+' · '+m['dest']['terminal']+' – '+ '; '.join(changes)+'. '+('Prověř alternativy. ' if demand is None or demand<q else '')+'Zdroj: '+(target.get('sell_source','UEX') if target else 'UEX')})
    if previous!=current: put(c,'mission_alert',current)
    if prev!=nxt: put(c,'warehouse_ready',nxt)
    if notes!=get(c,'notices',[]):
        if c.execute("select 1 from sqlite_master where name='radar_events'").fetchone():
            import connected; connected.log_notes(sys.modules[__name__],c,notes)
        put(c,'notices',notes[-100:])

def routes(c,s,rows,h,limit=150,origin_tid=None,radar=False):
    if s['balance'] is None: return []
    budget=max(0,min(s['budget'],s['balance']-s['reserve'])); cap=ship(s)['capacity']; groups=defaultdict(list)
    for r in rows:
        if allowed(r,s): groups[r['cid']].append(r)
    out=[]; distances=get(c,'distances',{}); last=get(c,'last_terminal') or {}; last_tid=last.get('tid'); sp=ship(s); speed=num(sp.get('quantum_speed_gm_s'),0); speed=speed if speed>0 else None
    for g in groups.values():
        for a in g:
            if (origin_tid is not None and a['tid']!=origin_tid) or not a['buy'] or not a['stock'] or a['stock']<=0 or a['buy_age'] is None or a['buy_age']>s['max_age']: continue
            location_cache={}
            for b in g:
                if not pair(a,b,s) or (s.get('cross_only') and origin_tid is None and a['system']==b['system']) or not route_sell_eligible(b,s) or b['sell']<=a['buy']: continue
                unknown=uncertain_capacity(b); demand_limit=cap if unknown else b['demand']
                q=math.floor(min(cap,budget/a['buy'],a['stock'],demand_limit));
                if q<1: continue
                cost=q*a['buy']; gross=q*(b['sell']-a['buy'])-s['fee']; km=distance_cached(distances,a['tid'],b['tid']); fuel=None; profit=gross;
                if profit<=0: continue
                mins,learned=estimate(a,b,s,h); empty=0; empty_km=distance_cached(distances,last_tid,a['tid']); same=last_tid==a['tid'] or (last.get('location') and last.get('location')==a.get('location'));
                if last_tid and not same and not radar and origin_tid is None: empty=(empty_km/(speed*60)+4 if speed and empty_km is not None else max(5,min(35,empty_km/2+4)) if empty_km is not None else (18 if last.get('system')!=a['system'] else 10));
                if not learned and speed and km is not None and a['system']==b['system']: mins=max(8,8+km/(speed*60));
                if learned and not radar: mins=max(1,mins);
                mins+=empty;
                if q not in location_cache: location_cache[q]=viable_locations(a,q,g,s)
                risk=risk_for(a,b,q,g,s,location_cache[q]); alts=risk['backups']
                limits={'Kapacita lodi':cap,'Maximální investice':math.floor(s['budget']/a['buy']),'Kapitál po rezervě':math.floor(max(0,s['balance']-s['reserve'])/a['buy']),'Zásoba':math.floor(a['stock']),'Poptávka':math.floor(demand_limit)}; reasons=[k for k,v in limits.items() if v==q and not (unknown and k=='Poptávka')];
                if unknown: limits.pop('Poptávka'); reasons.append('Výkupní množství neznámé')
                out.append({'capacity_unverified':unknown,'capacity':cap,'limits':limits,'reasons':reasons,'extra_investment':max(0,cap*a['buy']-budget) if a['stock']>=cap and not unknown and demand_limit>=cap else None,'extra_profit':(cap-q)*(b['sell']-a['buy']) if a['stock']>=cap and not unknown and demand_limit>=cap else None,'origin':a,'dest':b,'qty':q,'cost':cost,'profit':profit,'before_fuel':gross,'distance':km,'empty_minutes':round(empty,1),'empty_distance':empty_km,'same_location':bool(same),'cross_system':a['system']!=b['system'],'fuel_estimate':fuel,'minutes':mins,'learned':learned,'rate':profit*60/mins,'alternatives':alts,'risk':risk})
    mod=intelligence.model(c,rows,h)
    for r in out:
        intelligence.enrich(sys.modules[__name__],r,s,mod)
        # Try smaller quantities only when the historical capacity scenario is validated.
        if not r.get('capacity_unverified') and r['intel']['sell']['validated'] and r['qty']>1:
            best=r; qmax=r['qty']; candidates={int(qmax*f) for f in (.25,.5,.75)}|{int(r['intel']['sell']['lower'] or 0)}
            for q in candidates:
                if not 0<q<qmax:continue
                a,b=r['origin'],r['dest']; profit=q*(b['sell']-a['buy'])-s['fee']
                if profit<=0:continue
                v={**r,'qty':q,'cost':q*a['buy'],'profit':profit,'before_fuel':profit,'rate':profit*60/r['minutes'],'risk':risk_for(a,b,q,groups[a['cid']],s),'reasons':['Optimalizace podle historické kapacity']}
                intelligence.enrich(sys.modules[__name__],v,s,mod)
                if v['intel']['stress_rate']>best['intel']['stress_rate']:best=v
            if best is not r:r.update(best)
    mode=s.get('cargo_mode','single')
    if mode in ('mixed','both') and origin_tid is None:
        combos=intelligence.mixed(sys.modules[__name__],c,s,out,mod,groups)
        out=combos if mode=='mixed' else out+combos
    for r in out:r['freshness']=route_freshness(r)
    def key(x):
        f=x['freshness']; oldest=f['oldest'] if f['oldest'] is not None else 999
        if s['sort']=='fresh': return (-oldest, f['own_recent'], x['rate'])
        # Smooth freshness weight, not a hard tier which puts trivial loads first.
        # Use the same economic basis for all report statuses, even when SCU is unknown.
        weight=1/(1+oldest/3)**2.5
        metric=x['profit'] if s['sort']=='profit' else x['rate']
        return (metric*weight*(1.15 if f['own_recent'] else 1)*(1-.003*x['risk']['score']),metric)
    result=sorted(out,key=key,reverse=True)[:limit]
    if radar:
        ranked=sorted((x for x in out if intelligence.radar_eligible(x)),key=lambda x:x['intel']['stress_profit'],reverse=True); unique={}
        for x in ranked: unique.setdefault(intelligence.radar_key(x),x)
        return list(unique.values())[:limit]
    if not radar:
        exit_cache={}
        for r in result:
            for line in r.get('lines') or [r]:
                key=(line['origin']['cid'],line['origin']['tid'],line['dest']['tid'],line['qty'],line['origin']['buy'])
                if key not in exit_cache:
                    opts=intelligence.exit_options(sys.modules[__name__],c,line,s,groups[line['origin']['cid']])
                    exit_cache[key]=(opts,intelligence.split_plan(sys.modules[__name__],c,line,s,groups[line['origin']['cid']],opts))
                line['exit_options'],line['split_plan']=exit_cache[key]
            if r.get('lines'): r['split_plan']=next((l.get('split_plan') for l in r['lines'] if l.get('split_plan')),None)
            request_distance(distances,r['origin']['tid'],r['dest']['tid']); request_distance(distances,last_tid,r['origin']['tid'])
    return result
def route_diagnostics(s,rows,rs):
    selected=s['systems']; by={}
    for sysname in ('Stanton','Pyro','Nyx'):
        raw=[r for r in rows if r.get('system')==sysname]; ok=[r for r in raw if allowed(r,s)]
        by[sysname]={'rows':len(raw),'auto':sum(bool(r.get('auto')) for r in raw),'eligible':len(ok),
            'buy':sum(bool(r.get('buy') and (r.get('stock') or 0)>0 and r.get('buy_age') is not None and r['buy_age']<=s['max_age']) for r in ok),
            'sell':sum(bool(route_sell_eligible(r,s)) for r in ok)}
    budget=max(0,min(s['budget'],(s['balance'] or 0)-s['reserve'])); return {'systems':by,'selected':selected,'budget':budget,'cross':s['cross'],'cross_only':s.get('cross_only',False),'cross_shown':sum(r['origin']['system']!=r['dest']['system'] for r in rs)}

def warehouse_action(c,s,m,d):
    typ=d['action']; lots=get(c,'warehouse',[])
    if typ=='notice_clear': put(c,'notices',[]); return
    if typ=='warehouse_store':
        if not m or m['phase']!=4 or m['remaining']<=0 or d.get('confirmed') is not True: raise ValueError('Potvrď fyzické uložení zbývajícího nákladu po příletu.')
        q=m['remaining']; cost=m['cost']*q/m['qty']; r=m['dest']; m['stored_cost']=cost; m['stored_qty']=q; m['remaining']=0
        lots.append({'id':str(time.time_ns()),'season':s['season'],'cid':r['cid'],'tid':r['tid'],'terminal':r['terminal'],'commodity':r['commodity'],'system':r['system'],'qty':q,'cost':cost,'added':time.time()})
        x=get(c,'session')
        if x: x['inventory_adjustment']=x.get('inventory_adjustment',0)+cost; put(c,'session',x)
        put(c,'warehouse',lots); finish(c,m,s,'stored'); return
    if m or get(c,'pending_check'): raise ValueError('Nejdřív dokonči a vyúčtuj aktivní misi.')
    if typ=='warehouse_add':
        r=next((r for r in market(c) if r['cid']==int(d['cid']) and r['tid']==int(d['tid'])),None)
        if not r: raise ValueError('Komodita/terminál není v cache.')
        q=exact_qty(d['qty'],1000000); cost=valid_money(d['cost'])
        if not q or d.get('confirmed') is not True: raise ValueError('Potvrď skutečně uložený náklad a zaúčtovanou pořizovací cenu.')
        lots.append({'id':str(time.time_ns()),'season':s['season'],'cid':r['cid'],'tid':r['tid'],'terminal':r['terminal'],'commodity':r['commodity'],'system':r['system'],'qty':q,'cost':cost,'added':time.time(),'manual':True}); put(c,'warehouse',lots); return
    if typ=='warehouse_sale':
        x=next((x for x in lots if x['id']==d.get('id') and x['season']==s['season'] and x['qty']>0),None)
        if not x or s['balance'] is None or d.get('confirmed') is not True: raise ValueError('Neplatný sklad nebo nepotvrzený prodej.')
        q=exact_qty(d['qty'],x['qty']); price=valid_money(d['price']); fee=valid_money(d.get('fee',0))
        if q<=0 or price<=0 or s['balance']+q*price-fee<0: raise ValueError('Neplatný prodej.')
        cost=x['cost']*q/x['qty']; x['qty']-=q; x['cost']-=cost; put(c,'warehouse',lots)
        r={k:x[k] for k in ('cid','tid','terminal','commodity','system')}; opening=s['balance']; s['balance']+=q*price-fee
        ses=get(c,'session')
        if ses: ses['inventory_adjustment']=ses.get('inventory_adjustment',0)-cost; put(c,'session',ses)
        last=get(c,'last_terminal')
        if not last or last.get('tid')!=r['tid']:
            # Untracked travel to warehouse cannot silently become a known calibration leg.
            invalidate_profile(c,s)
        put(c,'last_terminal',r)
        record_tx(c,r,'sell',q)
        h={'origin':r,'dest':r,'ship':s['ship'],'status':'warehouse_sale','qty':q,'cost':cost,'revenue':q*price,'fees':fee,'profit':q*price-fee-cost,'elapsed':valid_money(d.get('seconds',0)),'ended':time.time(),'season':s['season'],'session_id':(ses or {}).get('id'),'opening':opening,'fee_items':[{'type':'Prodej skladu','amount':fee}],'warehouse_id':x['id']}
        cur=c.execute('insert into history(season,payload) values(?,?)',(s['season'],json.dumps(h))); put(c,'pending_check',{'history_id':cur.lastrowid,'expected':s['balance'],'fees':h['fee_items'],'opening':opening,'season':s['season']}); snapshot(c,s,'Prodej skladu'); return
    raise ValueError('Neznámá akce skladu.')

def elapsed(m): return sum(m['times'])+(max(0,time.time()-m['since']) if m.get('since') is not None else 0)
def advance(m,phase):
    if m.get('since') is not None: m['times'][m['phase']]+=max(0,time.time()-m['since'])
    m['phase']=phase; m['since']=time.time()
def finish(c,m,s,status):
    for key in ('auto_undo','auto_checkpoint','auto_pending'):m.pop(key,None)
    if m.get('since') is not None: m['times'][m['phase']]+=max(0,time.time()-m['since'])
    m['since']=None; m['elapsed']=sum(m['times']); m['status']=status; m['profit']=m['revenue']-m['cost']-m['fees']+m.get('stored_cost',0); m['ended']=time.time(); m['season']=s['season']; m['session_id']=(get(c,'session') or {}).get('id'); cur=c.execute('insert into history(season,payload) values(?,?)',(s['season'],json.dumps(m))); put(c,'mission',None); put(c,'pending_check',{'history_id':cur.lastrowid,'expected':s['balance'],'fees':m.get('fee_items',[]),'opening':m.get('opening'),'season':s['season']})
def price_history(c,s,rows):
    """Spread history from locally observed UEX reports: cheapest buy and
    highest sell per commodity in 6-hour buckets over the last 14 days."""
    names={r['cid']:r['commodity'] for r in rows}
    systems={r['tid']:r.get('system') for r in get(c,'terminals',[])}
    selected=set(s.get('systems') or [])
    buckets={}
    if c.execute("select 1 from sqlite_master where name='market_observations'").fetchone():
        since=time.time()-14*86400
        for cid,tid,side,price,qty,ts in c.execute('select cid,tid,side,price,quantity,observed from market_observations where observed>=? and price>0',(since,)):
            if selected and systems.get(tid) not in selected: continue
            if qty is not None and qty<=0: continue
            key=(cid,int(ts//21600)); point=buckets.setdefault(key,{'ts':int(ts//21600)*21600,'buy':None,'sell':None})
            if side=='buy': point['buy']=price if point['buy'] is None else min(point['buy'],price)
            elif side=='sell': point['sell']=price if point['sell'] is None else max(point['sell'],price)
    # Include the current market as the newest point even before Radar records it.
    now_bucket=int(time.time()//21600)
    for r in rows:
        if selected and r.get('system') not in selected: continue
        point=buckets.setdefault((r['cid'],now_bucket),{'ts':now_bucket*21600,'buy':None,'sell':None})
        if r.get('buy',0)>0 and (r.get('stock') is None or r['stock']>0):
            point['buy']=r['buy'] if point['buy'] is None else min(point['buy'],r['buy'])
        if r.get('sell',0)>0 and (r.get('demand') is None or r['demand']>0):
            point['sell']=r['sell'] if point['sell'] is None else max(point['sell'],r['sell'])
    out={}
    for (cid,_),point in sorted(buckets.items()):
        if cid not in names: continue
        out.setdefault(str(cid),{'cid':cid,'commodity':names[cid],'points':[]})['points'].append(point)
    return [v for v in out.values() if v['points']]
def state():
    with db() as c:
        s=settings(c); m=get(c,'mission'); h=history(c); rows=market(c); current=[x for x in h if x['season']==s['season']]; alt=[]
        mission_alt=[]; mission_split=None
        if m and not m.get('mixed') and m['phase'] in (0,1,2,3,4):
            for r in rows:
                if r['cid']==m['origin']['cid'] and r['tid']!=m['dest']['tid'] and r['tid'] not in m['blocked'] and alt_eligible(r,s,168) and (s['cross'] or r['system']==m['dest']['system']): alt.append(r)
            q=m['remaining'] if m['phase']>=2 else m['qty']
            def alt_rank(r):
                age=observation_age(r,'sell'); age=age if math.isfinite(age) else 999
                expected=r.get('demand') if (r.get('demand') or 0)>0 else (estimated_demand(r) or 0)
                return (min(q,expected)/(1+age/24),r['sell'],-age)
            alt.sort(key=alt_rank,reverse=True)
            pseudo={'origin':m['origin'],'dest':m['dest'],'qty':q}
            same=[r for r in rows if r['cid']==m['origin']['cid'] and r['tid'] not in m['blocked']]
            mission_alt=intelligence.exit_options(sys.modules[__name__],c,pseudo,s,same,limit=10)
            mission_split=intelligence.split_plan(sys.modules[__name__],c,pseudo,s,same,mission_alt)
        update_notices(c,s,rows)
        sessions=get(c,'sessions',[]); fuel_paid=sum(x['fuel_paid'] for x in sessions if x['season']==s['season'])+(get(c,'session') or {}).get('mission_fuel',0)+sum(-e['amount'] for e in get(c,'expenses',[]) if e['season']==s['season'] and e['category']=='Palivo' and not e.get('session_id')); prof=profile_for(c,s); session=get(c,'session'); distances=get(c,'distances',{});
        for l in (session or {}).get('legs',[])+prof.get('legs',[]):
            if l.get('manual') is None: request_distance(distances,l.get('a'),l.get('b'))
        rs=routes(c,s,rows,h)
        return {'trade_chain':intelligence.chain(sys.modules[__name__],c,s,rows,h,rs[:80]),'intelligence':intelligence.status(c,rows),'game_version':intelligence.active_version(c,rows),'scout':core.scout_view(sys.modules[__name__],c),'price_history':price_history(c,s,rows),'route_diagnostics':route_diagnostics(s,rows,rs),'warehouse':warehouse_view(c,s,rows),'notices':get(c,'notices',[]),'mission_market':mission_market(m,rows,s),'finance_log':get(c,'finance_log',[]),'expenses':get(c,'expenses',[]),'pending_check':get(c,'pending_check'),'repairable_loss':h[0]['history_id'] if h and not m and repairable(c,h[0],s) and ((get(c,'pending_check') or {}).get('history_id')==h[0]['history_id'] or (h[0].get('reconciliation') and session and h[0].get('session_id')==session.get('id'))) else None,'terminals':get(c,'terminals',[]) or list({r['tid']:term_row_from_market(r) for r in rows}.values()),'reports':sorted(get(c,'reports',{}).values(),key=lambda r:r['date_added'],reverse=True),'report_sync':report_status(c),'api_count':api_count(),'version':VERSION,'session':session_view(session,distances),'sessions':[session_view(x,distances) for x in sessions], 'profile':profile_view(prof,distances),'catalog':get(c,'catalog',[]),'catalog_sync':get(c,'catalog_sync',{}),'last_terminal':get(c,'last_terminal'), 'settings':s,'mission':m,'history':h,'stats':{'profit':sum(x['profit'] for x in current),'trade_profit':sum(x['profit'] for x in current),'fuel_paid':fuel_paid,'seconds':sum(x['elapsed'] for x in current),'done':sum(x['status']=='done' for x in current)},'sync':get(c,'sync',{}),'syncing':SYNC.locked(),'routes':rs,'market':rows,'alternatives':alt,'mission_alternatives':mission_alt,'mission_split_plan':mission_split,'purchase_alternatives':routes(c,{**s,'cargo_mode':'single'},rows,h,60,origin_tid=m['origin']['tid']) if m and not m.get('mixed') and m['phase']==1 and not m['remaining'] else [],'session_location':autopilot.session_location(sys.modules[__name__],c),'now':time.time()}
def action(d):
    typ=d['action']
    if typ=='preflight':
        # Request latest available cached market, not a live game query.
        sync(); sync_reports(); return
    if typ=='report_sync': threading.Thread(target=sync_reports,daemon=True).start(); return
    if typ=='sync': threading.Thread(target=sync,daemon=True).start(); return
    if typ=='catalog_sync': threading.Thread(target=sync_catalog,args=(True,),daemon=True).start(); return
    with db() as c:
        s=settings(c); m=get(c,'mission'); session=get(c,'session')
        if typ=='auto_undo_completed':
            autopilot.undo_completed(sys.modules[__name__],c);return
        if typ in ('auto_mode','auto_problem','auto_resume','auto_undo','auto_reset','auto_confirm'):
            autopilot.action(sys.modules[__name__],c,m,d);return
        if m and typ in ('next','mixed_next','redirect','mixed_redirect','loss','purchase_failed','sale_failed','change_purchase'):
            if m.get('auto_checkpoint') and any(get(c,k)!=v for k,v in m['auto_checkpoint'].get('after',{}).items()):m.pop('auto_checkpoint',None)
            m.pop('auto_undo',None);m.pop('auto_pending',None);m.pop('auto_suggestion',None);m['auto_after']=time.time();m['auto_travel']={}
            # Manual transactions/failures are authoritative; never roll back across them.
            if typ in ('purchase_failed','sale_failed','change_purchase','loss') or (typ=='next' and m['phase'] in (1,4,5)):m.pop('auto_checkpoint',None)
        if m and m.get('auto_estimates') and typ in ('loss','warehouse_store','purchase_failed','sale_failed','change_purchase'):
            raise ValueError('Nejprve vrať předběžné automatické transakce nebo dokonči jejich ruční kontrolu.')
        if m and m.get('mixed') and typ in ('warehouse_store','next','redirect','blocked','purchase_failed','sale_failed','change_purchase'):
            raise ValueError('Použij ovládání kombinované mise.')
        if typ=='start' and d.get('mix_id'):
            if m or get(c,'pending_check'):raise ValueError('Nejdřív dokonči a vyúčtuj misi.')
            m=mixed_mission.start(sys.modules[__name__],c,s,d);put(c,'mission',m);return
        if m and m.get('mixed') and typ in ('mixed_next','mixed_redirect','mixed_store','pause','correct','loss'):
            m=mixed_mission.perform(sys.modules[__name__],c,s,m,d);put(c,'mission',m);put(c,'settings',s);return
        if typ in ('warehouse_add','warehouse_store','warehouse_sale','notice_clear'):
            warehouse_action(c,s,m,d); put(c,'settings',s); return
        if typ=='fleet_details':
            v=next((x for x in s['ships'] if x['name']==d.get('name')),None)
            if not v: raise ValueError('Neznámá loď.')
            for k in ('drive','coolers','shields','power','insurance'):
                if k in d: v[k]=str(d[k])[:150]
            for k in ('purchase_price','component_cost','quantum_speed_gm_s'):
                if k in d: v[k]=valid_money(d[k])
            put(c,'settings',s); return
        if typ=='uex_config':
            configure_uex(c,d); return
        if typ=='repair_loss':
            repair_loss(c,s,d); put(c,'settings',s); return
        if typ=='mission_check':
            reconcile(c,s,d); put(c,'settings',s); return
        if typ=='expense':
            if m or get(c,'pending_check'): raise ValueError('Výdaje zadej v závěrečné kontrole mise.')
            book_extra(c,s,d); put(c,'settings',s); snapshot(c,s,'Mimořádná transakce'); return
        if get(c,'pending_check') and typ in ('start','session_close','season','settings','calibrate','ship','catalog_ship','drive','session_extra'): raise ValueError('Nejdřív vyúčtuj dokončenou misi.')
        if typ in ('session_start','session_close','calibrate','leg_distance','drive','catalog_ship','session_extra'):
            finance_action(c,s,m,d); put(c,'settings',s); snapshot(c,s,typ); return
        if typ=='settings':
            x=d['settings']; old_ship=s['ship']
            for k in ('budget','reserve','max_age','minutes','fee'):
                if k in x: s[k]=max(1 if k in ('max_age','minutes') else 0,num(x[k]))
            if 'balance' in x:
                if m or session: raise ValueError('Kapitál oprav až při uzavření relace.')
                s['balance']=valid_money(x['balance']); invalidate_profile(c,s)
            for k in ('systems','cross','cross_only','sort','ship','cargo_mode'):
                if k in x: s[k]=x[k]
            if s['cargo_mode'] not in ('single','mixed','both'):raise ValueError('Neplatný režim nákladu.')
            if 'extra_cargo_minutes' in x:s['extra_cargo_minutes']=max(1,min(60,num(x['extra_cargo_minutes'],8)))
            s['systems']=[v for v in s['systems'] if v in ('Stanton','Pyro','Nyx')]
            if s['cross'] and len(s['systems'])<2: s['systems']=['Stanton','Pyro','Nyx']
            if not s['cross']: s['cross_only']=False
            if (m or session) and s['ship']!=(session or m)['ship']: raise ValueError('Během relace nelze změnit loď.')
            if s['ship'] not in [v['name'] for v in s['ships']]: raise ValueError('Neznámá loď.')
            if s['ship']!=old_ship: put(c,'last_terminal',None)
        elif typ=='observe':
            cid=int(d['cid']); tid=int(d['tid']); demand=num(d['demand'],-1)
            if demand<0 or not any(r['cid']==cid and r['tid']==tid for r in market(c)): raise ValueError('Neplatné hlášení.')
            c.execute('insert or replace into observations values(?,?,?,?)',(cid,tid,time.time(),demand))
        elif typ=='ship':
            if m or session: raise ValueError('Nejdřív dokonči misi a uzavři relaci.')
            name=str(d['name']).strip(); cap=int(num(d['capacity']));
            if not name or cap<1: raise ValueError('Neplatná loď.')
            previous=next((x for x in s['ships'] if x['name']==name),{}); s['ships']=[x for x in s['ships'] if x['name']!=name]+[{**previous,'name':name,'capacity':cap,'owned':True}]; s['ship']=name; put(c,'last_terminal',None)
        elif typ=='season':
            if m or session: raise ValueError('Nejdřív ukonči misi a relaci.')
            invalidate_profile(c,s); s['season']+=1; put(c,'market_tx',[]); put(c,'outages',{}); s['balance']=valid_money(d['balance']); put(c,'last_terminal',None); c.execute('delete from observations')
        elif typ=='start':
            if m or get(c,'pending_check'): raise ValueError('Nejdřív dokonči a vyúčtuj předchozí misi.')
            rr=routes(c,{**s,'cargo_mode':'single'},market(c),history(c),None); r=next((x for x in rr if x['origin']['cid']==d['cid'] and x['origin']['tid']==d['origin'] and x['dest']['tid']==d['dest']),None)
            if not r: raise ValueError('Trasa již není dostupná podle filtrů.')
            if 'qty' in d:
                q=int(valid_money(d['qty'])); cap=ship(s)['capacity']; budget=max(0,min(s['budget'],s['balance']-s['reserve']));
                if q<1 or q>cap or q*r['origin']['buy']>budget: raise ValueError('Množství překračuje kapacitu, investici nebo kapitál po rezervě.')
                if q>r['qty'] and not d.get('confirm_market'): raise ValueError('Potvrď překročení hlášené nabídky nebo poptávky.')
                r['qty']=q; r['cost']=q*r['origin']['buy']; r['before_fuel']=q*(r['dest']['sell']-r['origin']['buy'])-s['fee']; r['profit']=r['before_fuel']; r['rate']=r['profit']*60/r['minutes']; r['risk']=risk_for(r['origin'],r['dest'],q,market(c),s); intelligence.enrich(sys.modules[__name__],r,s,intelligence.model(c,market(c),history(c)))
            if not session: start_session(c,s)
            m={**r,'intel_version':r['intel']['version'],'intel_outcomes':[],'planned_profit':r['profit'],'planned_qty':r['qty'],'ship':s['ship'],'leg_from':get(c,'last_terminal'),'legs':[],'phase':0,'since':time.time(),'times':[0]*6,'opening':s['balance'],'fee_items':[],'remaining':0,'cost':0,'revenue':0,'fees':0,'blocked':[],'redirects':[],'started':time.time()}
            autopilot.on_start(sys.modules[__name__],c,m)
        else:
            if not m: raise ValueError('Žádná aktivní mise.')
            if typ=='pause':
                m.pop('auto_pending',None);m['auto_after']=time.time();m['auto_travel']={}
                if m['since'] is None: m['since']=time.time()
                else: m['times'][m['phase']]+=max(0,time.time()-m['since']); m['since']=None
            elif typ=='correct': m['times'][m['phase']]=max(0,num(d['seconds'])); m['since']=time.time() if m['since'] is not None else None
            elif typ=='purchase_failed':
                purchase_failed(c,s,m,d)
            elif typ=='change_purchase':
                change_purchase(c,s,m,d)
            elif typ=='sale_failed':
                sale_failed(c,s,m,d)
            elif typ=='blocked':
                if m['phase'] not in (3,4): raise ValueError('Není fáze prodeje.')
                tid=m['dest']['tid']; m['blocked'].append(tid); reason=d.get('reason','no_demand'); m.setdefault('block_reasons',[]).append({'tid':tid,'reason':reason,'time':time.time()})
                if reason in ('no_demand','low_demand'): m.setdefault('intel_outcomes',[]).append({'cid':m['origin']['cid'],'tid':tid,'side':'sell','planned':m['remaining'] or m['qty'],'actual':0 if reason=='no_demand' else valid_money(d.get('demand'))})
                if reason in ('no_demand','low_demand'): c.execute('insert or replace into observations values(?,?,?,?)',(m['origin']['cid'],tid,time.time(),0 if reason=='no_demand' else valid_money(d.get('demand'))))
                elif reason in ('terminal','lift','danger'):
                    o=get(c,'outages',{}); o[str(tid)]={'reason':reason,'until':time.time()+1800}; put(c,'outages',o)
                else: raise ValueError('Neplatný důvod.')
            elif typ=='redirect':
                if m['since'] is None: raise ValueError('Nejdřív obnov časomíru.')
                if m['phase'] not in (0,1,2,3,4): raise ValueError('Nejdřív dokonči vykládku.')
                r=next((r for r in market(c) if r['cid']==m['origin']['cid'] and r['tid']==d['tid'] and r['tid'] not in m['blocked'] and alt_eligible(r,s,168) and (s['cross'] or r['system']==m['dest']['system'])),None)
                if not r: raise ValueError('Alternativa není dostupná.')
                m.setdefault('redirect_details',[]).append({'from':m['dest']['terminal'],'to':r['terminal'],'time':time.time(),'report_age':r.get('sell_report_age'),'age':r.get('age') if r.get('age') is not None and math.isfinite(r['age']) else None,'demand':r.get('demand'),'fill_status':r.get('sell_status')})
                if m['phase']<3:
                    m['redirects'].append(m['dest']['terminal']); m['dest']=r; put(c,'mission',m); return
                if m['phase']==3:
                    record_leg(c,s,m,m.get('leg_from'),None,unknown=True); m['leg_from']=None
                else: m['leg_from']=m['dest']
                m['redirects'].append(m['dest']['terminal']); m['dest']=r; advance(m,3)
            elif typ=='loss':
                if m['phase'] in (0,3): record_leg(c,s,m,m.get('leg_from'),None,unknown=True)
                put(c,'last_terminal',None); finish(c,m,s,'loss'); m=None
            elif typ=='next':
                if m['since'] is None: raise ValueError('Nejdřív obnov časomíru.')
                p=m['phase']
                if p in (0,3):
                    dest=m['origin'] if p==0 else m['dest']; record_leg(c,s,m,m.get('leg_from'),dest,at_origin=(p==0 and d.get('at_origin') is True)); put(c,'last_terminal',dest)
                if p==2: m['leg_from']=m['origin']
                if p==1:
                    q=int(num(d.get('qty'))); price=num(d.get('price')); fee=num(d.get('fee'))
                    if q<1 or q>ship(s)['capacity'] or price<=0 or fee<0 or q*price+fee>s['balance']: raise ValueError('Neplatný nákup nebo nedostatečný kapitál.')
                    m.setdefault('intel_outcomes',[]).append({'cid':m['origin']['cid'],'tid':m['origin']['tid'],'side':'buy','planned':q,'actual':q})
                    m['qty']=m['remaining']=q; m['cost']=q*price; m['fees']+=fee; s['balance']-=q*price+fee; m.setdefault('fee_items',[]).append({'type':'Nakládka','amount':fee}); m['purchase']={'qty':q,'price':price,'fee':fee,'fee_index':len(m['fee_items'])-1,'tx':record_tx(c,m['origin'],'buy',q)}
                if p==4:
                    if m.get('auto_estimates'):
                        if d.get('confirm_auto') is not True:raise ValueError('Potvrď předběžný nákup před ručním prodejem.')
                        autopilot.verify_estimates(sys.modules[__name__],c,m)
                    q=int(num(d.get('qty'))); price=num(d.get('price')); fee=num(d.get('fee'))
                    if q<1 or q>m['remaining'] or price<=0 or fee<0: raise ValueError('Neplatný prodej.')
                    m.setdefault('intel_outcomes',[]).append({'cid':m['dest']['cid'],'tid':m['dest']['tid'],'side':'sell','planned':q,'actual':q})
                    m['remaining']-=q; m['revenue']+=q*price; m['fees']+=fee; s['balance']+=q*price-fee; m.setdefault('fee_items',[]).append({'type':'Vykládka','amount':fee}); m['last_sale']={'qty':q,'price':price,'fee':fee,'fee_index':len(m['fee_items'])-1,'tx':record_tx(c,m['dest'],'sell',q)}
                if p==5:
                    if m.get('auto_estimates'):
                        if d.get('confirm_auto') is not True:raise ValueError('Potvrď skutečný nákup, prodej a vykládku; automatika je pouze odhad.')
                        autopilot.verify_estimates(sys.modules[__name__],c,m)
                    if m['remaining']>0: advance(m,4)
                    else: finish(c,m,s,'done'); m=None
                else: advance(m,p+1)
            else: raise ValueError('Neznámá akce.')
        put(c,'settings',s);
        if m and m.get('auto_checkpoint') and typ in ('next','redirect'):
            m['auto_checkpoint']['after']={k:get(c,k) for k in m['auto_checkpoint']['before']}
        put(c,'mission',m)
        if typ in ('settings','season') and not m: snapshot(c,s,typ)
# v1.0.1: additive KV storage, no destructive schema migration.
def valid_money(x):
    n=num(x,None)
    if n is None or n<0: raise ValueError('Zadej platnou nezápornou částku.')
    return n

def profile_key(s): return str(s['season'])+'|'+s['ship']+'|'+str(ship(s).get('drive','Výchozí'))
def profile_for(c,s): return get(c,'profiles',{}).get(profile_key(s),{'calibrated':False,'legs':[],'paid':0,'samples':[]})
def save_profile(c,s,p):
    ps=get(c,'profiles',{}); ps[profile_key(s)]=p; put(c,'profiles',ps)
def invalidate_profile(c,s):
    p=profile_for(c,s); p.update(calibrated=False,legs=[],paid=0); save_profile(c,s,p)
def fuel_rate(p):
    samples=p.get('samples',[]); distance=sum(x['distance'] for x in samples); return sum(x['paid'] for x in samples)/distance if distance>0 else None

def distance_key(a,b): return f'{a}:{b}'
def distance_cached(ds,a,b):
    if a is None or b is None: return None
    if a==b: return 0
    x=ds.get(distance_key(a,b),{}); return x.get('distance')
def request_distance(ds,a,b):
    if a is None or b is None or a==b: return
    k=distance_key(a,b); x=ds.get(k,{})
    if x.get('time',0)>time.time()-(86400 if x.get('distance') is not None else 1800): return
    with DIST_LOCK:
        if k not in DIST_PENDING:
            try: DIST_QUEUE.put_nowait((a,b)); DIST_PENDING.add(k)
            except queue.Full: pass

def distance_worker():
    while True:
        a,b=DIST_QUEUE.get(); k=distance_key(a,b); val=None
        try:
            data=fetch('terminals_distances?'+urllib.parse.urlencode({'id_terminal_origin':a,'id_terminal_destination':b})); val=num(data[0].get('distance'),None) if data else None
            if val is not None and val<=0: val=None
        except Exception: pass
        with db() as c:
            ds=get(c,'distances',{}); old=ds.get(k,{})
            ds[k]={'distance':val if val is not None else old.get('distance'),'time':time.time()}; put(c,'distances',ds); put(c,'distance_revision',time.time())
        with DIST_LOCK: DIST_PENDING.discard(k)
        DIST_QUEUE.task_done(); time.sleep(1)

def leg_view(leg,ds):
    l=dict(leg); l['distance']=l.get('manual') if l.get('manual') is not None else distance_cached(ds,l.get('a'),l.get('b')); return l
def summarize_legs(legs,ds):
    ls=[leg_view(l,ds) for l in legs]; return ls,sum(l['distance'] for l in ls if l['distance'] is not None),sum(l['distance'] is None for l in ls)
def session_view(x,ds):
    if not x:return None
    if x.get('ended'): return x
    ls,dist,missing=summarize_legs(x.get('legs',[]),ds)
    return {**x,'legs':ls,'distance':dist,'unknown':missing}
def profile_view(p,ds):
    ls,dist,missing=summarize_legs(p.get('legs',[]),ds)
    return {**p,'legs':ls,'distance':dist,'unknown':missing,'rate':fuel_rate(p)}
def start_session(c,s):
    if s['balance'] is None: raise ValueError('Nejdřív nastav kapitál.')
    x={'id':str(time.time_ns()),'started':time.time(),'season':s['season'],'ship':s['ship'],'drive':ship(s).get('drive','Výchozí'),'opening':s['balance'],'legs':[],'extras':0,'start_location':flight_place(get(c,'last_terminal'))}
    put(c,'session',x); return x

def flight_place(r):
    if not r:return None
    return {k:r.get(k) for k in ('tid','terminal','place','planet','moon','system','location')}

def record_leg(c,s,m,a,b,unknown=False,at_origin=False):
    x=get(c,'session') or start_session(c,s); ds=get(c,'distances',{})
    l={'id':str(time.time_ns()),'a':a.get('tid') if a else None,'b':b.get('tid') if b else None,'from':a.get('terminal') if a else 'Neznámý odlet','to':b.get('terminal') if b else 'Neznámý cíl','manual':0 if at_origin else None,'from_place':flight_place(a),'to_place':flight_place(b),'loaded':bool(m.get('remaining',0)>0 and m.get('phase',0)>=3),'confirmed':not unknown and bool(a and b),'time':time.time(),'seconds':0 if at_origin else max(0,(m.get('times') or [0]*6)[m.get('phase',0)]+(time.time()-m['since'] if m.get('since') is not None else 0)) if m.get('phase') in (0,3) else None}
    if at_origin: l['from']=l['to']; l['a']=l['b']; l['from_place']=l['to_place']; l['confirmed']=bool(b)
    if l['a']==l['b'] and l['a'] is not None or a and b and a.get('location') and a.get('location')==b.get('location'): l['manual']=0
    request_distance(ds,l['a'],l['b']); x['legs'].append(l); put(c,'session',x); m.setdefault('legs',[]).append(l)
    p=profile_for(c,s)
    if p['calibrated']: p['legs'].append(l); save_profile(c,s,p)

CAT_LOCK=threading.Lock()
def sync_catalog(force=False):
    if not CAT_LOCK.acquire(False): return
    try:
        with db() as c:
            old=get(c,'catalog_sync',{});
            if not force and old.get('time',0)>time.time()-43200: return
        rows=[]
        for v in fetch('vehicles'):
            if not flag(v.get('is_spaceship')) or flag(v.get('is_addon')): continue
            name=v.get('name_full') or v.get('name'); photo=v.get('url_photo')
            if not isinstance(photo,str) or not photo.startswith('https://'): photo=None
            if not name: continue
            rows.append({'id':int(v['id']),'name':name,'company':v.get('company_name'),'capacity':num(v.get('scu'),None),'photo':photo,'concept':flag(v.get('is_concept')),'cargo':flag(v.get('is_cargo')),'loading_dock':flag(v.get('is_loading_dock')),'quantum':num(v.get('fuel_quantum'),None),'hydrogen':num(v.get('fuel_hydrogen'),None),'version':v.get('game_version')})
        if not rows: raise ValueError('UEX nevrátil lodě.')
        with db() as c: put(c,'catalog',sorted(rows,key=lambda x:x['name'].lower())); put(c,'catalog_sync',{'time':time.time(),'error':None})
    except Exception as e:
        with db() as c: put(c,'catalog_sync',{'time':get(c,'catalog_sync',{}).get('time') or 0,'error':str(e)})
    finally: CAT_LOCK.release()

def finance_action(c,s,m,d):
    typ=d['action']; x=get(c,'session'); p=profile_for(c,s)
    if typ=='session_start':
        if x: raise ValueError('Relace již běží.')
        if m: raise ValueError('Aktivní mise již má relaci.')
        if d.get('auto_location') is True:
            loc=autopilot.session_location(sys.modules[__name__],c)
            if not loc or not loc['fresh']:raise ValueError('Aktuální poloha již není jednoznačná. Vyber ji ručně.')
            d={**d,'terminal':loc['terminal']['tid']}
        if 'terminal' in d:
            tid=d['terminal']; rows=list({r['tid']:r for r in market(c)+get(c,'terminals',[])}.values())
            t=next((r for r in rows if r['tid']==tid and r.get('system') in ('Stanton','Pyro','Nyx')),None)
            if tid is not None and t is None: raise ValueError('Neznámá výchozí lokalita.')
            put(c,'last_terminal',t)
        start_session(c,s); return
    if m: raise ValueError('Nejdřív dokonči aktivní misi.')
    if typ=='calibrate':
        if x: raise ValueError('Nejdřív uzavři relaci.')
        if d.get('full') is not True: raise ValueError('Potvrď obě nádrže plné.')
        s['balance']=valid_money(d['balance']); p.update(calibrated=True,legs=[],paid=0); save_profile(c,s,p); tid=d.get('terminal'); terminal=next((r for r in market(c) if r['tid']==tid),None) if tid is not None else None; put(c,'last_terminal',terminal); return
    if typ=='drive':
        if x: raise ValueError('Nejdřív uzavři relaci.')
        drive=str(d.get('drive','')).strip()[:100]
        if not drive: raise ValueError('Zadej název pohonu.')
        invalidate_profile(c,s); ship(s)['drive']=drive; invalidate_profile(c,s); return
    if typ=='catalog_ship':
        if x: raise ValueError('Nejdřív uzavři relaci.')
        v=next((v for v in get(c,'catalog',[]) if v['id']==int(d['id'])),None)
        if not v or v['concept'] or not v['capacity'] or v['capacity']<1: raise ValueError('Loď není dostupná pro obchodování.')
        existing=next((z for z in s['ships'] if z.get('catalog_id')==v['id'] or z['name'].lower()==v['name'].lower()),None)
        if existing: existing.update(owned=True,catalog_id=v['id'],photo=v['photo'],loading_dock=v['loading_dock']); s['ship']=existing['name']
        else: s['ships'].append({'name':v['name'],'capacity':int(v['capacity']),'owned':True,'catalog_id':v['id'],'photo':v['photo'],'loading_dock':v['loading_dock']}); s['ship']=v['name']
        put(c,'last_terminal',None); return
    if not x: raise ValueError('Žádná aktivní relace.')
    if typ=='session_extra':
        amount=num(d.get('amount'),None)
        if amount is None or s['balance']+amount<0: raise ValueError('Neplatná částka.')
        book_extra(c,s,{'amount':abs(amount),'direction':'income' if amount>=0 else 'expense','category':'Ostatní','note':d.get('note','')}); return
    if typ=='leg_distance':
        dist=valid_money(d['distance']); ident=str(d['id']); found=False
        for l in x['legs']+p['legs']:
            if l['id']==ident: l['manual']=dist; found=True
        if not found: raise ValueError('Úsek nenalezen.')
        put(c,'session',x); save_profile(c,s,p); return
    if typ=='session_close':
        actual=valid_money(d['balance']); expected=s['balance']; diff=expected-actual; mode=d.get('mode','other'); full=d.get('full') is True
        if mode not in ('other','fuel','mixed','none'): raise ValueError('Neplatný typ korekce.')
        paid=diff if mode=='fuel' else valid_money(d.get('fuel',0)) if mode=='mixed' else 0
        if paid<0: raise ValueError('Kladnou korekci nelze vydávat za náklad paliva.')
        if mode=='none' and abs(diff)>0.001: raise ValueError('Rozdíl není nulový.')
        if mode=='mixed' and not d.get('confirmed_fuel'): raise ValueError('Potvrď skutečně zaplacené palivo.')
        if mode=='fuel' and not d.get('confirmed_fuel'): raise ValueError('Potvrď, že celý rozdíl je palivo.')
        if d.get('untracked') is True or (mode=='other' and diff!=0) or (mode=='mixed' and abs(diff-paid)>0.001):
            p.update(calibrated=False,legs=[],paid=0)
            if d.get('untracked') is True: put(c,'last_terminal',None)
        elif p['calibrated']: p['paid']+=paid
        ds=get(c,'distances',{}); sample=None; note='Kalibrace není aktivní.'
        if full:
            if p['calibrated']:
                ls,dist,missing=summarize_legs(p['legs'],ds)
                if not missing and dist>0 and p['paid']>0:
                    sample={'distance':dist,'paid':p['paid'],'time':time.time(),'legs':ls}; p['samples'].append(sample); note='Kalibrační vzorek uložen.'
                else:
                    if missing and not d.get('skip_unknown'): raise ValueError('Část vzdálenosti není známá. Obnov data, doplň úseky nebo potvrď vynechání vzorku.')
                    note='Vzorek vynechán: neznámá vzdálenost, nulový let nebo nepotvrzené náklady.'
            p.update(calibrated=True,legs=[],paid=0)
        elif p['calibrated']: note='Kalibrační období pokračuje.'
        ls,dist,missing=summarize_legs(x['legs'],ds); x.update(ended=time.time(),expected=expected,closing=actual,fuel_paid=paid+x.get('mission_fuel',0),other=-diff+paid,trade_profit=expected-x['opening']-x['extras']+x.get('inventory_adjustment',0),net_trade=expected-x['opening']-x['extras']-paid-x.get('mission_fuel',0)+x.get('inventory_adjustment',0),legs=ls,distance=dist,unknown=missing,full=full,sample=sample,note=note)
        # Freeze route locations and stats so reports remain stable even after the UEX catalog changes.
        terms={r['tid']:r for r in get(c,'terminals',[]) or market(c)}
        for l in x['legs']:
            for key,ident in [('from_place','a'),('to_place','b')]:
                if not l.get(key): l[key]=flight_place(terms.get(l.get(ident)))
        hh=[r for r in history(c) if r.get('session_id')==x['id']]
        x['autopsy']={'flight':sum((r.get('times') or [0]*6)[3] for r in hh),'empty':sum((r.get('times') or [0]*6)[0] for r in hh),'handling':sum(sum((r.get('times') or [0]*6)[i] for i in (1,2,4,5)) for r in hh),'failed':sum(bool(r.get('failed_attempts') or r.get('status') in ('loss','cancelled','stored')) for r in hh),'planned_profit':sum(r.get('planned_profit') or 0 for r in hh),'actual_profit':sum(r['profit'] for r in hh)}
        x['flight_report']={'version':1,'started':x['started'],'ended':x['ended'],'ship':x['ship'],'profit':x['trade_profit'],'cargo':sum(r.get('qty',0) for r in hh if r.get('status')=='done'),'trades':sum(r.get('status')=='done' for r in hh),'duration':max(0,x['ended']-x['started']),'trade_seconds':sum(r.get('elapsed',0) for r in hh),'flight_seconds':sum(l['seconds'] for l in x['legs'] if l.get('confirmed') and l.get('seconds') is not None) if any(l.get('confirmed') and l.get('seconds') is not None for l in x['legs']) else None,'distance':dist,'unknown':missing,'start_location':x.get('start_location'),'legs':x['legs']}
        # Freeze historical session distance values; no later reinterpretation.
        for l in x['legs']: l['manual']=l['distance']
        sessions=get(c,'sessions',[]); sessions.insert(0,x); put(c,'sessions',sessions); put(c,'session',None); save_profile(c,s,p); s['balance']=actual; return
    raise ValueError('Neznámá finanční akce.')

# v1.0.2: local journal, market overlays and authenticated read-only reports.
import urllib.error
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
API_LOCK=threading.Lock(); API_TIMES=[]; API_UNTIL=0; REPORT_LOCK=threading.Lock()
def api_gate():
    with API_LOCK:
        now=time.time(); API_TIMES[:]=[t for t in API_TIMES if now-t<86400]
        if now<API_UNTIL or sum(t>now-60 for t in API_TIMES)>=100: raise ValueError('UEX: ochranný limit, zkus později.')
        API_TIMES.append(now)
def api_backoff(value):
    global API_UNTIL
    with API_LOCK: API_UNTIL=max(API_UNTIL,time.time()+max(60,num(value,60)))
def api_count():
    with API_LOCK:
        now=time.time(); return {'minute':sum(t>now-60 for t in API_TIMES),'day':sum(t>now-86400 for t in API_TIMES),'backoff_until':API_UNTIL}
def location_key(t):
    for key in ('id_city','id_space_station','id_outpost','id_poi'):
        if num(t.get(key))>0: return key+':'+str(int(t[key]))
    return 'terminal:'+str(t['id'])
def term_row(t):
    return {'tid':int(t['id']),'location':location_key(t),'place':t.get('space_station_name') or t.get('outpost_name') or t.get('city_name') or t.get('poi_name'),'planet':t.get('planet_name'),'moon':t.get('moon_name'),'terminal_name':t.get('name'),'terminal':t.get('fullname') or t.get('name') or str(t['id']),'system':t.get('star_system_name') or 'Neznámý','auto':flag(t.get('is_auto_load')),'dock':flag(t.get('has_loading_dock')) and flag(t.get('has_docking_port')),'live':flag(t.get('is_available_live')) and not flag(t.get('is_player_owned'))}
def term_row_from_market(r): return {k:r.get(k) for k in ('tid','terminal','system','auto','dock')}
def configure_uex(c,d):
    if d.get('disable'):
        put(c,'uex_auth',None); put(c,'report_sync',{}); put(c,'report_revision',time.time_ns()); return
    user=str(d.get('username','')).strip(); token=str(d.get('token','')).strip(); secret=str(d.get('secret','')).strip()
    if not all((user,token,secret)) or any('\n' in x or '\r' in x for x in (user,token,secret)): raise ValueError('Vyplň všechny tři hodnoty.')
    put(c,'uex_auth',{'username':user,'token':token,'secret':secret}); put(c,'report_sync',{}); put(c,'reports',{}); put(c,'report_revision',time.time_ns())
def report_status(c):
    auth=get(c,'uex_auth'); st=get(c,'report_sync',{}); interval=15
    return {**st,'enabled':bool(auth),'username':(auth or {}).get('username'),'interval':interval,'next':(st.get('attempt') or 0)+interval}

def normalize_report(r):
    ts=num(r.get('date_added')); cid=int(num(r.get('id_commodity'))); tid=int(num(r.get('id_terminal')))
    if not ts or not cid or not tid or r.get('id') is None or r.get('type','commodity')!='commodity': return None
    k=str(r['id'])+':'+str(int(ts))
    return k,{'id':r['id'],'cid':cid,'tid':tid,'name':r.get('name'),'date_added':ts,'status':r.get('status'),'buy':num(r.get('price_buy'),None),'sell':num(r.get('price_sell'),None),'stock':num(r.get('scu_buy'),None),'sell_stock':num(r.get('scu_sell'),None),'demand':None,'buy_status':num(r.get('status_buy')),'sell_status':num(r.get('status_sell')),'missing':flag(r.get('is_missing')),'contested':flag(r.get('is_contested')),'ptu':flag(r.get('is_ptu_report')),'editable':flag(r.get('is_editable')),'consolidated':num(r.get('date_consolidated')),'version':r.get('game_version'),'attachments':flag(r.get('has_attachments')),'owner':flag(r.get('is_owner')),'username':r.get('username'),'stale':False}

def sync_reports():
    if not REPORT_LOCK.acquire(False): return
    auth=None
    try:
        with db() as c:
            auth=get(c,'uex_auth'); m=get(c,'mission'); old=get(c,'reports',{}); ss=settings(c)
            if not auth: return
            put(c,'report_sync',{**get(c,'report_sync',{}),'attempt':time.time()})
            targets=[]
            if m:
                targets.append(m['dest']['tid'])
                if m['phase']<2: targets.append(m['origin']['tid'])
            # Keep destination first; bound number of warehouse queries per cycle.
            targets+=list(dict.fromkeys(w['tid'] for w in get(c,'warehouse',[]) if w['qty']>0 and w['season']==ss['season']))[:3]
            targets=list(dict.fromkeys(targets))
        scopes=[('data_info/type/commodity/username/'+urllib.parse.quote(auth['username'],safe='')+'/limit/100/',None),('data_info/type/commodity/limit/100/',None)]
        scopes += [('data_info/type/commodity/status/'+status+'/limit/100/',None) for status in ('pending','under_review')]
        scopes += [('data_info/type/commodity/id_terminal/'+str(t)+'/limit/100/',t) for t in targets]
        with db() as c:
            scan=sorted(t['tid'] for t in get(c,'terminals',[]) if t.get('live',True) and t['tid'] not in targets)
            pos=int(get(c,'report_terminal_cursor',0) or 0)
        scanned=[scan[(pos+i)%len(scan)] for i in range(min(2,len(scan)))] if scan else []
        scopes += [('data_info/type/commodity/id_terminal/'+str(t)+'/limit/100/',t) for t in scanned]
        # Check a rotating set of previously imported, still actionable reports for explicit rejection/edits.
        # UEX IDs can repeat, so normalize by ID + original observation timestamp as always.
        pending=sorted({str(r['id']) for r in old.values() if r.get('id') is not None and r.get('status') in ('pending','under_review','approved') and r.get('date_added',0)>time.time()-7*86400})
        with db() as c:
            cursor=int(get(c,'report_check_cursor',0) or 0)
        checked=[]
        if pending:
            checked=[pending[(cursor+i)%len(pending)] for i in range(min(3,len(pending)))]
            scopes += [('data_info/id/'+urllib.parse.quote(rid,safe='')+'/',None) for rid in checked]
        errors=[]; counts={}; limited=False; seen={}; merged=dict(old)
        for path,tid in scopes:
            try:
                data=fetch(path,auth); counts[path]=len(data); limited=limited or len(data)>=100
                fresh=dict(x for r in data if (x:=normalize_report(r)) is not None and (tid is None or x[1]['tid']==tid))
                for r in fresh.values():
                    r['owner']=r.get('owner') or str(r.get('username') or '').casefold()==str(auth['username']).casefold()
                # Absence from a limited response is not a rejection. Keep observations and their original age.
                changed=any(merged.get(k)!=v for k,v in fresh.items()); merged.update(fresh); seen.update(fresh)
                with db() as c:
                    if get(c,'uex_auth')!=auth: return
                    retained={k:v for k,v in merged.items() if v['date_added']>time.time()-7*86400}
                    if changed or retained!=get(c,'reports',{}):
                        put(c,'reports',retained); intelligence.capture(sys.modules[__name__],c); update_notices(c,settings(c),market(c)); put(c,'report_revision',time.time_ns())
                    # Push the market revision after each successful response, not only after the final scope.
                    put(c,'report_sync',{**get(c,'report_sync',{}),'time':time.time()})
            except Exception as e:
                errors.append(('terminál '+str(tid) if tid is not None else 'komunita')+': '+str(e)[:160])
                if api_count()['backoff_until']>time.time(): break
        with db() as c:
            if get(c,'uex_auth')!=auth: return
            put(c,'report_check_cursor',cursor+len(checked)); put(c,'report_terminal_cursor',pos+len(scanned)); prior=get(c,'report_sync',{}); put(c,'report_sync',{'attempt':time.time(),'time':time.time() if counts else prior.get('time'),'error':'; '.join(errors) or None,'limited':limited,'counts':counts,'targets':targets})
    except Exception:
        with db() as c:
            if get(c,'uex_auth')==auth: put(c,'report_sync',{**get(c,'report_sync',{}),'attempt':time.time(),'error':'Import neproběhl: ověř token, Secret Key a dostupnost API.'})
    finally: REPORT_LOCK.release()
def report_worker():
    while True:
        try:
            with db() as c: st=report_status(c)
            if st['enabled'] and time.time()>=st['next']: sync_reports()
        except Exception: pass
        time.sleep(5)
def record_tx(c,r,side,qty):
    tx=get(c,'market_tx',[]); ident=str(time.time_ns()); tx.append({'id':ident,'cid':r['cid'],'tid':r['tid'],'side':side,'qty':qty,'ts':time.time()}); put(c,'market_tx',[x for x in tx if x['ts']>time.time()-30*86400]); return ident
def snapshot(c,s,label):
    if s['balance'] is None: return
    log=get(c,'finance_log',[])
    if log and log[-1]['season']==s['season'] and log[-1]['balance']==s['balance']: return
    log.append({'time':time.time(),'balance':s['balance'],'season':s['season'],'label':label}); put(c,'finance_log',log)
def book_extra(c,s,d):
    if s['balance'] is None: raise ValueError('Nejdřív nastav kapitál.')
    amount=valid_money(d.get('amount')); direction=d.get('direction','expense'); category=str(d.get('category','Ostatní'))[:100]
    if direction not in ('expense','income') or not amount: raise ValueError('Zadej kladnou částku a směr.')
    signed=amount if direction=='income' else -amount
    if s['balance']+signed<0: raise ValueError('Nedostatečný evidovaný kapitál.')
    if category=='Palivo' and direction!='expense': raise ValueError('Palivo musí být výdaj.')
    row={'time':time.time(),'season':s['season'],'session_id':(get(c,'session') or {}).get('id'),'category':category,'amount':signed,'note':str(d.get('note',''))[:200]}; log=get(c,'expenses',[]); log.append(row); put(c,'expenses',log)
    x=get(c,'session'); p=profile_for(c,s)
    if x:
        x['extras']+=signed; x.setdefault('extra_log',[]).append(row)
        if category=='Palivo':
            x['mission_fuel']=x.get('mission_fuel',0)+amount
            if p['calibrated']: p['paid']+=amount; save_profile(c,s,p)
        put(c,'session',x)
    elif category=='Palivo':
        # Fuel outside active trading has no reliable tracked distance.
        invalidate_profile(c,s)
    s['balance']+=signed

def reconcile(c,s,d):
    check=get(c,'pending_check')
    if not check or int(d.get('history_id',0))!=check['history_id']: raise ValueError('Kontrola již neexistuje.')
    row=c.execute('select payload from history where id=?',(check['history_id'],)).fetchone(); m=json.loads(row[0]); actual=valid_money(d['balance']); original=s['balance']
    if d.get('accept_estimate') is True:
        if not check.get('auto_completed') or actual!=original or d.get('extras') or d.get('free'):raise ValueError('Odhad nelze přijmout jako skutečný zůstatek.')
        m['estimate_accepted']={'time':time.time(),'balance':original};c.execute('update history set payload=? where id=?',(json.dumps(m),check['history_id']));put(c,'pending_check',None);snapshot(c,s,'Předběžný zůstatek po automatickém obchodu');return
    if check.get('auto_completed') and d.get('confirm_transactions') is True:
        autopilot.verify_estimates(sys.modules[__name__],c,m)
    extras=d.get('extras',[])
    if not isinstance(extras,list) or len(extras)>50: raise ValueError('Příliš mnoho položek.')
    ids=d.get('free',[]); fees=check['fees']
    if not isinstance(ids,list) or any(type(i)!=int or i<0 or i>=len(fees) for i in ids) or len(set(ids))!=len(ids): raise ValueError('Neplatná korekce poplatků.')
    refund=sum(fees[i]['amount'] for i in ids); s['balance']+=refund
    for item in sorted(extras,key=lambda x:x.get('direction')!='income'):
        if num(item.get('amount')): book_extra(c,s,item)
    residual=actual-s['balance']
    if abs(residual)>0.001 and not d.get('accept_other'): raise ValueError('Nevysvětlený rozdíl musíš potvrdit.')
    if abs(residual)>0.001:
        book_extra(c,s,{'amount':abs(residual),'direction':'income' if residual>0 else 'expense','category':'Nevysvětlená korekce','note':'Kontrola mise'}); invalidate_profile(c,s)
    m['fee_displayed']=m['fees']; m['fees']-=refund; m['profit']+=refund; m['reconciliation']={'opening':check.get('opening'),'expected':original,'actual':actual,'free':ids,'refund':refund,'extras':extras,'residual':residual,'actual_change':actual-check['opening'] if check.get('opening') is not None else None,'time':time.time()}; c.execute('update history set payload=? where id=?',(json.dumps(m),check['history_id'])); s['balance']=actual; put(c,'pending_check',None); snapshot(c,s,'Ověřený zůstatek po misi')

# v1.0.3: compensation of failed cargo operations; preserve elapsed time and original events.
def change_tx(c,m,r,side,old_qty,new_qty,ident=None):
    tx=get(c,'market_tx',[])
    if ident:
        matches=[i for i,x in enumerate(tx) if x.get('id')==ident]
    else:
        # Legacy v1.0.2 entries have no ID. Only a unique matching event can be reversed.
        matches=[i for i,x in enumerate(tx) if x['cid']==r['cid'] and x['tid']==r['tid'] and x['side']==side and x['qty']==old_qty and m.get('started',0)<=x['ts']<=m.get('ended',time.time())]
    if len(matches)>1: raise ValueError('Nejednoznačná starší transakce. Automatické storno by mohlo změnit jiný obchod.')
    if matches:
        i=matches[0]; old=dict(tx[i]);
        if new_qty: tx[i]={**tx[i],'qty':new_qty}
        else: tx.pop(i)
        put(c,'market_tx',tx); return old
    # An aged/pruned transaction no longer changes the current overlay.
    return None

def purchase_info(m):
    if m.get('purchase'): return m['purchase']
    q=m['qty']; items=m.get('fee_items',[]); ids=[i for i,x in enumerate(items) if x['type']=='Nakládka']
    if q<=0 or len(ids)>1: raise ValueError('Starší nákup nelze jednoznačně identifikovat.')
    i=ids[0] if ids else None; fee=items[i]['amount'] if i is not None else m['fees']
    return {'qty':q,'price':m['cost']/q,'fee':fee,'fee_index':i}

def remove_fee(m,p):
    i=p.get('fee_index'); items=m.setdefault('fee_items',[])
    if i is not None:
        if not 0<=i<len(items) or abs(items[i]['amount']-p['fee'])>0.001: raise ValueError('Poplatek se změnil.')
        items.pop(i)

def exact_qty(v,limit):
    n=valid_money(v)
    if n!=int(n) or n>limit: raise ValueError('Neplatné skutečné množství SCU.')
    return int(n)

def check_failure_balance(c,s,d):
    actual=valid_money(d['balance']); delta=actual-s['balance']
    if abs(delta)>0.001:
        if d.get('accept_other') is not True: raise ValueError('Zůstatek nesouhlasí s potvrzenými částkami. Oprav je nebo výslovně potvrď jinou korekci.')
        book_extra(c,s,{'amount':abs(delta),'direction':'income' if delta>0 else 'expense','category':'Nevysvětlená korekce','note':'Selhání manipulace s nákladem'}); invalidate_profile(c,s)
    s['balance']=actual; snapshot(c,s,'Ověřený zůstatek po selhání'); return delta

def purchase_failed(c,s,m,d):
    m['intel_outcomes']=[x for x in m.get('intel_outcomes',[]) if x['side']!='buy']
    if m['phase'] not in (1,2) or m['revenue'] or m.get('remaining',0) and m['phase']==1: raise ValueError('Oprava nákupu je možná jen před odletem s nákladem.')
    if d.get('phase')!=m['phase']: raise ValueError('Fáze mise se změnila. Obnov stránku.')
    if not d.get('attempt_id') or any(x.get('id')==d['attempt_id'] for x in m.get('failed_attempts',[])): raise ValueError('Pokus již byl zpracován nebo chybí identifikátor.')
    if d.get('market_result') is True:m.setdefault('intel_outcomes',[]).append({'cid':m['origin']['cid'],'tid':m['origin']['tid'],'side':'buy','planned':m.get('planned_qty',m['qty']),'actual':int(num(d.get('delivered')))})
    p=purchase_info(m) if m['phase']==2 else {'qty':0,'price':0,'fee':0,'fee_index':None}
    q=exact_qty(d.get('delivered',0),p['qty']); charged=valid_money(d.get('charged',0)); fee=valid_money(d.get('fee',0))
    # charged = net actual cost of goods (including any unrefunded debit), fee = actual fee.
    original_cost=m['cost']; old_fee=p['fee']; old_balance=s['balance']; actual=valid_money(d['balance'])
    if q and charged<=0: raise ValueError('U doručeného nákladu zadej skutečně strženou cenu zboží.')
    if m['phase']==2:
        change_tx(c,m,m['origin'],'buy',p['qty'],q,p.get('tx')); remove_fee(m,p)
    s['balance']+=original_cost+old_fee-charged-fee
    # An unrefunded purchase without goods is a real failed-attempt cost, not fictional cargo.
    m['cost']=charged if q else 0; m['fees']+=fee-old_fee+(charged if not q else 0); m['remaining']=q
    m.setdefault('failed_attempts',[]).append({'id':d['attempt_id'],'time':time.time(),'type':'purchase','commodity':m['origin']['commodity'],'origin':m['origin']['tid'],'planned':p['qty'],'delivered':q,'original_cost':original_cost,'original_fee':old_fee,'charged':charged,'fee':fee,'balance_before':old_balance,'balance_actual':actual})
    m.pop('purchase',None)
    if q: m['qty']=q; m['leg_from']=m['origin']; advance(m,3)
    else: advance(m,1)
    put(c,'last_terminal',m['origin']); check_failure_balance(c,s,d)

def change_purchase(c,s,m,d):
    if m['phase']!=1 or m['remaining'] or m['cost'] or m['revenue']: raise ValueError('Nejdřív vyřeš neúspěšný nákup; loď musí být prázdná.')
    r=next((x for x in routes(c,s,market(c),history(c),None,origin_tid=m['origin']['tid']) if x['origin']['cid']==int(d['cid']) and x['dest']['tid']==int(d['dest'])),None)
    if not r: raise ValueError('Alternativa již není dostupná podle filtrů.')
    m.setdefault('purchase_changes',[]).append({'time':time.time(),'from':m['origin']['commodity'],'to':r['origin']['commodity'],'old_dest':m['dest']['tid']})
    # Preserve accounting, route timer and travelled legs; only replace planned route fields.
    m.update(r); m['planned_profit']=r['profit']; m['planned_qty']=r['qty']; m['cost']=0; m['blocked']=[]; m['leg_from']=m['origin']

def sale_failed(c,s,m,d):
    if m.get('intel_outcomes') and m['intel_outcomes'][-1]['side']=='sell':m['intel_outcomes'].pop()
    if m['phase']!=5 or not m.get('last_sale'): raise ValueError('Tuto vykládku nelze bezpečně vrátit (starší nebo již opravený prodej).')
    p=m['last_sale']; q=exact_qty(d.get('delivered',0),p['qty']);
    if d.get('market_result') is True:m.setdefault('intel_outcomes',[]).append({'cid':m['origin']['cid'],'tid':m['dest']['tid'],'side':'sell','planned':p['qty'],'actual':q})
    received=valid_money(d.get('received',0)); fee=valid_money(d.get('fee',0))
    change_tx(c,m,m['dest'],'sell',p['qty'],q,p.get('tx')); remove_fee(m,p)
    s['balance']+=received-p['qty']*p['price']+p['fee']-fee; m['revenue']+=received-p['qty']*p['price']; m['fees']+=fee-p['fee']; m['remaining']+=p['qty']-q
    m.setdefault('failed_attempts',[]).append({'time':time.time(),'type':'sale','qty':p['qty'],'sold':q,'received':received,'fee':fee,'original':p})
    m.pop('last_sale',None); check_failure_balance(c,s,d)
    if m['remaining']<=0: raise ValueError('Pokud byl prodán celý náklad, použij standardní Vyloženo a finanční kontrolu.')
    advance(m,4)

def repairable(c,m,s):
    # Restrict automatic historical changes to the latest loss, before later missions/relaces.
    return not m.get('mixed') and m.get('status')=='loss' and m.get('phase')==2 and m.get('cost',0)>0 and not m.get('revenue') and m.get('remaining')==m.get('qty') and not m.get('loss_repair') and m.get('season')==s['season']

def repair_loss(c,s,d):
    if get(c,'mission'): raise ValueError('Nejdřív dokonči aktivní misi.')
    hid=int(d['history_id']); row=c.execute('select id,payload from history order by id desc limit 1').fetchone()
    if not row or row['id']!=hid: raise ValueError('Automatická oprava je možná jen u poslední mise.')
    m=json.loads(row['payload']); check=get(c,'pending_check'); session=get(c,'session'); rec=m.get('reconciliation')
    if not repairable(c,m,s): raise ValueError('Opravit lze jen ztrátu před potvrzením úspěšné nakládky bez prodeje.')
    if check and check['history_id']!=hid: raise ValueError('Jiná mise čeká na vyúčtování.')
    if not check and (not rec or not session or m.get('session_id')!=session.get('id')): raise ValueError('Starší uzavřená relace vyžaduje ruční účetní opravu; automatické storno není bezpečné.')
    p=purchase_info(m); charged=valid_money(d.get('charged',0)); fee=valid_money(d.get('fee',0)); actual=valid_money(d['balance']); original=json.loads(json.dumps(m)); original_balance=s['balance']; old_profit=m['profit']
    # Reconciled loss already has its cash correction. Only reclassify a previously recorded unexplained credit if it exactly matches the new trade refund.
    new_fees=m['fees']- (p['fee'] if not rec else p['fee']-rec.get('refund',0))+charged+fee
    if new_fees < -0.001: raise ValueError('Nejednoznačné původní poplatky.')
    new_fees=max(0,new_fees); gain=-new_fees-old_profit
    if check:
        s['balance']+=gain
        check_failure_balance(c,s,d); put(c,'pending_check',None)
    else:
        if abs(actual-s['balance'])>0.001 or abs(rec.get('residual',0)-gain)>0.001 or gain<0: raise ValueError('Již vyúčtovanou ztrátu lze automaticky překlasifikovat pouze při přesné shodě původní korekce a aktuálního kapitálu.')
        if gain:
            log=get(c,'expenses',[]); matches=[i for i,e in enumerate(log) if e.get('session_id')==session['id'] and e.get('category')=='Nevysvětlená korekce' and abs(e['amount']-gain)<0.001 and abs(e['time']-rec['time'])<2]
            if len(matches)!=1: raise ValueError('Původní korekci nelze jednoznačně najít.')
            entry={'time':time.time(),'season':s['season'],'session_id':session['id'],'category':'Překlasifikace opravy mise','amount':-gain,'note':'Původní korekce již zvýšila hotovost; přesun do obchodního výsledku.'}; log.append(entry); put(c,'expenses',log); session['extras']-=gain; session.setdefault('extra_log',[]).append(entry); put(c,'session',session)
    change_tx(c,m,m['origin'],'buy',p['qty'],0,p.get('tx'))
    m.update(cost=0,fees=new_fees,remaining=0,qty=0,profit=-new_fees,status='cancelled',fee_items=[],loss_repair={'time':time.time(),'original':original,'charged':charged,'fee':fee,'balance_before':original_balance,'actual':actual})
    m.pop('purchase',None);m['intel_outcomes']=[]; m['reconciliation']={'opening':m.get('opening'),'actual':actual,'actual_change':actual-m['opening'] if m.get('opening') is not None else None,'time':time.time(),'repair':True}
    c.execute('update history set payload=? where id=?',(json.dumps(m),hid)); snapshot(c,s,'Oprava chybně evidované ztráty')
    # Old loss cleared location despite being at a terminal. Do not infer current location after a historical edit.

import connected

def mission_revision(c):
    m=get(c,'mission') or {}; p=get(c,'pending_check') or {}
    return hashlib.sha256(json.dumps([m.get(k) for k in ('started','phase','qty','remaining','cost','revenue','auto_problem','auto_mode')]+[m.get('since') is None,p.get('history_id')],sort_keys=True).encode()).hexdigest()

def revision(c):
    keys=['settings','mission','session','pending_check','warehouse','last_terminal','scout_mission']
    return hashlib.sha256(json.dumps([get(c,k) for k in keys],sort_keys=True).encode()).hexdigest()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*args):
        # Never log credentials, subscription URLs or query strings.
        pass
    def respond(self,obj,code=200,cookie=None):
        lang=i18n.request_lang(self.headers)
        try:
            with db() as c:
                if get(c,'ui_lang')!=lang: put(c,'ui_lang',lang)
        except Exception: pass
        if lang=='en': obj=i18n.translate_obj(obj)
        data=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(code); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Length',str(len(data)))
        if cookie:self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(data)
    def static(self,name,ctype):
        data=Path(__file__).with_name(name).read_bytes(); self.send_response(200); self.send_header('Content-Type',ctype); self.send_header('Cache-Control','no-store, no-cache, must-revalidate'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        path=urllib.parse.urlsplit(self.path).path
        static={'/favicon.ico':('verse-icon.svg','image/svg+xml'),'/verse-icon.svg':('verse-icon.svg','image/svg+xml'),'/':('core.html','text/html; charset=utf-8'),'/login':('login.html','text/html; charset=utf-8'),'/manifest.webmanifest':('manifest.webmanifest','application/manifest+json'),'/sw.js':('sw.js','text/javascript; charset=utf-8'),'/i18n.js':('i18n.js','text/javascript; charset=utf-8'),'/ship-placeholder.svg':('ship-placeholder.svg','image/svg+xml'),'/verse-orbit.svg':('verse-orbit.svg','image/svg+xml'),'/verse-orbit-mobile.svg':('verse-orbit-mobile.svg','image/svg+xml')}
        if path in ('/trading','/trading/'):return self.static('index.html','text/html; charset=utf-8')
        if path.rstrip('/').lstrip('/') in core.PAGES:return self.static('core.html','text/html; charset=utf-8')
        if path in tuple('/artwork/'+x+'.webp' for x in artwork.SOURCES):
            image=DATA/'artwork'/path.rsplit('/',1)[1]
            if not image.is_file():return self.static('verse-orbit.svg','image/svg+xml')
            data=image.read_bytes();self.send_response(200);self.send_header('Content-Type','image/webp');self.send_header('Cache-Control','no-cache');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
        if path=='/core.css':return self.static('core.css','text/css; charset=utf-8')
        if path=='/core.js':return self.static('core.js','text/javascript; charset=utf-8')
        if path.startswith('/activity-') and path in ('/activity-trading.svg','/activity-salvage.svg','/activity-mining.svg','/activity-refueling.svg','/activity-scouting.svg'):return self.static(path[1:],'image/svg+xml')
        if path.startswith('/api/connect/update/'):
            data,code=core.update_file(sys.modules[__name__],self.headers,path.rsplit('/',1)[1])
            if code!=200:return self.respond({'error':'Aktualizace nedostupná.'},code)
            self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
        if path in static:return self.static(*static[path])
        dev=connected.device(sys.modules[__name__],self)
        if path=='/api/auth':return self.respond(connected.auth_info(sys.modules[__name__],dev))
        if not dev:return self.respond({'error':'Přihlášení vyžadováno.'},401)
        if path=='/connect/':return self.static('connect.html','text/html; charset=utf-8')
        if path=='/api/core':return self.respond(core.state(sys.modules[__name__]))
        if path=='/api/connect/releases':return self.respond(updates.metadata(sys.modules[__name__]))
        if path=='/api/core/offers':
            try:
                q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query);return self.respond(core.offers(sys.modules[__name__],q.get('material',[''])[0],q.get('qty',['1'])[0]))
            except (ValueError,TypeError) as e:return self.respond({'error':str(e)},400)
        if path=='/api/core/wiki':
            try:
                q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query);return self.respond(core.wiki(q.get('kind',['missions'])[0],q.get('q',[''])[0]))
            except (ValueError,TypeError) as e:return self.respond({'error':str(e)},400)
        if path in ('/api/core/mining-locations','/api/core/fuel'):
            try:
                q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('q',[''])[0];fn=core.mining_locations if path.endswith('mining-locations') else core.fuel_prices;return self.respond(fn(sys.modules[__name__],q))
            except (ValueError,TypeError) as e:return self.respond({'error':str(e)},400)
        if path=='/api/core/methods':
            try:return self.respond(core.methods(sys.modules[__name__]))
            except ValueError as e:return self.respond({'error':str(e)},400)
        if path=='/api/connect/status':return self.respond(connect_api.get_status(sys.modules[__name__]))
        if path=='/api/state':
            with LOCK:
                x=state()
                with db() as c:x.update(revision=revision(c),mission_revision=mission_revision(c),radar=connected.radar_info(sys.modules[__name__],c),market_revision=[get(c,'sync',{}).get('time'),get(c,'report_revision'),get(c,'radar_status',{}).get('time'),get(c,'distance_revision')])
            return self.respond(x)
        if path=='/api/live':
            with db() as c:
                core.scout_sync(sys.modules[__name__],c);return self.respond({'version':VERSION,'notices':get(c,'notices',[]),'report_sync':report_status(c),'revision':revision(c),'mission_revision':mission_revision(c),'market_revision':[get(c,'sync',{}).get('time'),get(c,'report_revision'),get(c,'radar_status',{}).get('time'),get(c,'distance_revision')]})
        if path.startswith('/api/ship-image/'):
            try: ident=int(path.rsplit('/',1)[1]); data=connected.ship_image(sys.modules[__name__],ident)
            except Exception:data=None
            if not data:return self.static('ship-placeholder.svg','image/svg+xml')
            self.send_response(200);self.send_header('Content-Type','image/jpeg');self.send_header('Cache-Control','private, max-age=86400');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
        if path=='/api/account':return self.respond(connected.account(sys.modules[__name__],dev))
        return self.send_error(404)
    def do_POST(self):
        a=sys.modules[__name__]; path=urllib.parse.urlsplit(self.path).path
        try:
            if self.headers.get('Sec-Fetch-Site')=='cross-site':return self.respond({'error':'Cizí origin.'},403)
            origin=self.headers.get('Origin'); host=self.headers.get('Host','')
            if origin and urllib.parse.urlsplit(origin).netloc.lower()!=host.lower():return self.respond({'error':'Cizí origin.'},403)
            if path=='/api/connect/releases':
                if not connected.device(a,self):return self.respond({'error':'Přihlášení vyžadováno.'},401)
                if self.headers.get('Content-Type','').split(';')[0]!='application/zip':raise ValueError('Vyžadován ZIP.')
                n=int(self.headers.get('Content-Length',0))
                if not 0<n<=updates.LIMIT:raise ValueError('Neplatná velikost balíčku.')
                return self.respond(updates.publish(a,self.rfile.read(n)))
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('Vyžadováno JSON.')
            n=int(self.headers.get('Content-Length',0));
            if not 0<n<=100000:raise ValueError('Neplatná velikost požadavku.')
            d=json.loads(self.rfile.read(n));
            if not isinstance(d,dict):raise ValueError('Neplatný požadavek.')
            if path=='/api/connect/events':
                result,code=connect_api.ingest(a,self.headers,d);return self.respond(result,code)
            if path in ('/api/setup','/api/login'):
                return self.respond({'ok':True},cookie=connected.authenticate(a,self,d,path=='/api/setup'))
            dev=connected.device(a,self)
            if not dev:return self.respond({'error':'Přihlášení vyžadováno.'},401)
            if path=='/api/core/action':return self.respond(core.action(a,d))
            if path=='/api/connect/manage':return self.respond(connect_api.manage(a,d))
            if path=='/api/logout':
                with db() as c:connected.revoke(c,dev['id'])
                return self.respond({'ok':True},cookie=connected.cookie(self))
            if path=='/api/account':
                typ=d.get('action')
                if typ=='subscribe':connected.subscribe(a,dev,d)
                elif typ=='push_test':
                    with db() as c:
                        row=c.execute('select subscription from push_devices where device=?',(dev['id'],)).fetchone()
                    if not row:raise ValueError('Nejdřív povol oznámení.')
                    try:connected.deliver(a,json.loads(row[0]),{'title':'VERSE','body':'Test push oznámení','tag':'test'})
                    except Exception:raise ValueError('Push se nepodařilo odeslat. Ověř konfiguraci a připojení.') from None
                elif typ=='rsi_verify':connected.rsi_verify(a)
                else:
                    with db() as c:
                        if typ=='unsubscribe':c.execute('delete from push_devices where device=?',(dev['id'],))
                        elif typ=='revoke':connected.revoke(c,str(d.get('id','')))
                        elif typ=='password':
                            row=c.execute('select password from owner').fetchone()
                            try:ok=connected.PH.verify(row[0],str(d.get('old','')))
                            except Exception:ok=False
                            new=str(d.get('new',''))
                            if not ok or not 12<=len(new)<=256:raise ValueError('Nesprávné heslo nebo nové heslo kratší než 12 znaků.')
                            c.execute('update owner set password=?',(connected.PH.hash(new),)); c.execute('delete from devices where id<>?',(dev['id'],)); c.execute('delete from push_devices where device<>?',(dev['id'],)); c.execute('delete from connect_device')
                        elif typ=='rsi_challenge':
                            import re,secrets
                            handle=str(d.get('handle','')).strip()
                            if not re.fullmatch(r'[A-Za-z0-9_-]{2,40}',handle):raise ValueError('Neplatný RSI Handle.')
                            put(c,'rsi_challenge',{'handle':handle,'code':'VERSE-'+secrets.token_hex(12),'expires':time.time()+1800})
                        elif typ=='rsi_unlink':put(c,'rsi',{});put(c,'rsi_challenge',{})
                        elif typ=='radar_config':put(c,'radar_config',{'enabled':bool(d.get('enabled')),'factor':max(1.3,min(5,num(d.get('factor'),1.8)))})
                        else:raise ValueError('Neznámá akce účtu.')
                return self.respond({'ok':True})
            if path!='/api/action':return self.send_error(404)
            if d.get('action') in ('sync','preflight','report_sync','catalog_sync'):action(d)
            else:
                with LOCK:
                    with db() as c:
                        if d.get('revision')!=revision(c):return self.respond({'error':'Stav se změnil na jiném zařízení. Obnoveno, zkontroluj údaje a potvrď znovu.'},409)
                    action(d)
            self.respond({'ok':True})
        except (ValueError,TypeError,KeyError) as e:self.respond({'error':str(e)},400)
        except Exception as e:print('VERSE HTTP:',type(e).__name__,flush=True);self.respond({'error':'Interní chyba serveru.'},500)
if __name__=='__main__':
    if '--reset-password' in sys.argv:
        import getpass
        p=getpass.getpass('Nové heslo (min. 12 znaků): ')
        if len(p)<12 or p!=getpass.getpass('Znovu: '):raise SystemExit('Neplatné heslo.')
        with db() as c:
            if not c.execute('select 1 from owner').fetchone():raise SystemExit('Vlastník ještě neexistuje.')
            c.execute('update owner set password=?',(connected.PH.hash(p),)); c.execute('delete from devices');c.execute('delete from push_devices'); c.execute('create table if not exists connect_device(id integer primary key check(id=1), token_hash text not null, seen real, version text, log_ok integer)'); c.execute('delete from connect_device')
        raise SystemExit('Heslo změněno, zařízení odhlášena.')
    connected.backup(sys.modules[__name__],VERSION); init(); connected.install(sys.modules[__name__]); connect_api.install(sys.modules[__name__]); core.install(sys.modules[__name__]);
    for fn,args in [(artwork.worker,(sys.modules[__name__],)),(core.worker,(sys.modules[__name__],)),(report_worker,()),(intelligence.backfill,(sys.modules[__name__],)),(distance_worker,()),(worker,()),(connected.radar_worker,(sys.modules[__name__],)),(connected.push_worker,(sys.modules[__name__],))]:threading.Thread(target=fn,args=args,daemon=True).start()
    ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8090'))),Handler).serve_forever()
