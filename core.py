# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""Shared private industrial workspace. All observations remain distinct from accounting."""
import datetime,json,time,uuid,math,urllib.request,urllib.parse,threading,re
import mining
from pathlib import Path
MODES=('salvage','mining','refueling')
PAGES=('fleet','finance','contracts','inventory','refinery','career','notifications','settings','missions','scouting')+MODES

def text(v,n=120): return str(v or '').strip()[:n]
def number(v,lo=0,hi=1e12):
    v=float(v)
    if not math.isfinite(v) or not lo<=v<=hi:raise ValueError('Hodnota mimo rozsah.')
    return v

def install(a):
    with a.db() as c:
        c.execute('create table if not exists core_records(id text primary key, kind text not null, season integer not null, payload text not null)')
        c.execute('create index if not exists core_kind on core_records(kind,season)')

def records(c,season):
    out={k:[] for k in ('operation','material','refinery','goal','note')}
    for r in c.execute('select * from core_records where season=? order by rowid desc',(season,)):
        out.setdefault(r['kind'],[]).append(json.loads(r['payload']))
    return out

def state(a):
    with a.db() as c:
        s=a.settings(c); season=s['season']; h=a.history(c); rec=records(c,season)
        # Do not expose credentials or full trading data to every screen.
        active=a.get(c,'mission'); session=a.get(c,'session'); now=time.time()
        return {'version':a.VERSION,'season':season,'balance':s['balance'],'balance_estimated':bool((a.get(c,'mission') or {}).get('auto_estimates') or any(x.get('auto_estimates') and not x.get('reconciliation') for x in h if x.get('season')==season)),'ship':s['ship'],'ships':s['ships'],'records':rec,'trade_active':bool(active),'trade_needs_check':bool(a.get(c,'pending_check')),'trade_count':sum(x.get('status')=='done' and x['season']==season for x in h),'trade_profit':sum(x.get('profit',0) for x in h if x['season']==season),'finance':a.get(c,'finance_log',[])[-120:],'expenses':a.get(c,'expenses',[])[-100:],'notices':a.get(c,'notices',[])[-100:],'session':{'started':session.get('started')} if session else None,'warehouse':a.get(c,'warehouse',[]),'sync':a.get(c,'sync',{}),'methods':a.get(c,'core_methods',{}),'auto_location':a.get(c,'core_auto_location',False),'scout':scout_view(a,c),'connect':a.connect_api.get_status(a),'now':now,'mining':{'ships':[{'name':n,'capacity_scu':c,'crew':cr,'note_cz':cz,'note_en':en} for n,c,cr,cz,en in mining.SHIPS],'ores':mining.ORES,'summary':mining.summary(rec['operation']),'signatures':[{'ore':o,'signature':sg,'tier':t} for o,sg,t in mining.SIGNATURES],'lasers':[{'name':n,'size':sz,'power':pw,'resistance':r,'instability':i,'window':w,'slots':sl} for n,sz,pw,r,i,w,sl in mining.LASERS],'modules':mining.MODULES,'gadgets':mining.GADGETS,'methods':mining.REFINERY_METHODS,'hotspots':mining.HOTSPOTS}}

def action(a,d):
    typ=d.get('action')
    with a.db() as c:
        s=a.settings(c); season=s['season']; now=time.time()
        if typ=='scout_start':
            system=text(d.get('system'))
            if system not in SCOUT_SYSTEMS:raise ValueError('Vyber systém Stanton, Pyro nebo Nyx.')
            if a.get(c,'scout_mission'):raise ValueError('Nejdřív ukonči aktivní scout misi.')
            stops=scout_stations(a,c,system)
            if not stops:raise ValueError('V tomto systému nejsou žádné autoload stanice s UEX daty.')
            mission={'id':uuid.uuid4().hex,'system':system,'created':now,'ended':None,'last_checked':now,'stops':[{**x,'done':False,'done_at':None,'done_via':None} for x in stops]}
            a.put(c,'scout_mission',mission);return {'ok':True}
        if typ=='scout_toggle':
            mission=a.get(c,'scout_mission')
            if not mission:raise ValueError('Žádná aktivní scout mise.')
            stop=next((x for x in mission['stops'] if x['key']==text(d.get('key'),200)),None)
            if stop is None:raise ValueError('Stanice není v misi.')
            done=bool(d.get('done'))
            stop.update(done=done,done_at=now if done else None,done_via='manual' if done else None)
            if mission['stops'] and all(x.get('done') for x in mission['stops']):scout_archive(a,c,mission,now)
            else:a.put(c,'scout_mission',mission)
            return {'ok':True}
        if typ=='scout_end':
            mission=a.get(c,'scout_mission')
            if not mission:raise ValueError('Žádná aktivní scout mise.')
            scout_archive(a,c,mission,now);return {'ok':True}
        if typ=='auto_location':a.put(c,'core_auto_location',bool(d.get('enabled')));return {'ok':True}
        if typ=='fleet_note':
            name=text(d.get('name')); item=next((x for x in s['ships'] if x['name']==name),None)
            if item is None:raise ValueError('Loď nenalezena.')
            item['core_note']=text(d.get('note'),1000);a.put(c,'settings',s);return {'ok':True}
        if typ=='fleet_add':
            if a.get(c,'mission') or a.get(c,'session'):raise ValueError('Nejdřív ukonči obchodní relaci.')
            name=text(d.get('name'));cap=number(d.get('capacity'),0,100000)
            if not name or any(x['name'].casefold()==name.casefold() for x in s['ships']):raise ValueError('Loď již existuje nebo chybí název.')
            s['ships'].append({'name':name,'capacity':cap,'owned':True,'core_note':text(d.get('note'),1000)});a.put(c,'settings',s);return {'ok':True}
        if typ=='balance':
            if a.get(c,'mission') or a.get(c,'session') or a.get(c,'pending_check'):raise ValueError('Nejdřív dokonči a vyúčtuj obchodní relaci.')
            s['balance']=number(d.get('balance'));a.put(c,'settings',s);a.snapshot(c,s,'Ruční potvrzení kapitálu · CORE');return {'ok':True}
        if typ=='book_extra':
            if a.get(c,'mission') or a.get(c,'pending_check'):raise ValueError('Nejdřív dokonči obchod.')
            a.book_extra(c,s,{'amount':number(d.get('amount'),0.01),'direction':d.get('direction'),'category':text(d.get('category')),'note':text(d.get('note'),200)});a.put(c,'settings',s);a.snapshot(c,s,'Ruční transakce · CORE');return {'ok':True}
        if typ=='delete':
            c.execute('delete from core_records where id=? and season=?',(text(d.get('id')),season));return {'ok':True}
        if typ=='progress':
            row=c.execute("select payload from core_records where id=? and season=? and kind='operation'",(text(d.get('id')),season)).fetchone()
            if not row:raise ValueError('Operace nenalezena.')
            r=json.loads(row['payload'])
            if r.get('ended'):raise ValueError('Operace je ukončena.')
            r['qty']=number(d.get('qty'));r['cost']=number(d.get('cost'));r['phase']=text(d.get('phase'),80);r['progress_note']=text(d.get('note'),300)
            c.execute('update core_records set payload=? where id=?',(json.dumps(r,ensure_ascii=False),r['id']));return {'ok':True}
        if typ=='finish':
            row=c.execute('select kind,payload from core_records where id=? and season=?',(text(d.get('id')),season)).fetchone()
            if not row or row['kind'] not in ('operation','refinery'):raise ValueError('Záznam nenalezen.')
            r=json.loads(row['payload'])
            if r.get('ended'):raise ValueError('Již dokončeno.')
            r['ended']=now
            if row['kind']=='operation':
                r.update(revenue=number(d.get('revenue')),cost=number(d.get('cost')),qty=number(d.get('qty')),result_note=text(d.get('note'),500));r['profit']=r['revenue']-r['cost']
            c.execute('update core_records set payload=? where id=?',(json.dumps(r,ensure_ascii=False),r['id']));return {'ok':True}
        r={'id':uuid.uuid4().hex,'created':now,'name':text(d.get('name')),'note':text(d.get('note'),500)}
        if not r['name']:raise ValueError('Zadej název.')
        if typ=='operation':
            mode=d.get('mode');ship=text(d.get('ship'))
            if mode not in MODES or not any(x['name']==ship and x.get('owned') for x in s['ships']):raise ValueError('Vyber vlastní loď a aktivitu.')
            if any(not x.get('ended') and x['mode']==mode for x in records(c,season)['operation']):raise ValueError('Tento modul už má aktivní operaci.')
            r.update(mode=mode,ship=ship,cost=number(d.get('cost',0)),location=text(d.get('location')),qty=0)
        elif typ=='material':r.update(qty=number(d.get('qty')),location=text(d.get('location')))
        elif typ=='refinery':r.update(qty=number(d.get('qty')),expected=number(d.get('expected')),cost=number(d.get('cost')),location=text(d.get('location')),method=text(d.get('method')),due=now+number(d.get('hours'),0.01,720)*3600)
        elif typ=='goal':r.update(target=number(d.get('target'),1))
        elif typ=='note':pass
        else:raise ValueError('Neznámá akce.')
        c.execute('insert into core_records values(?,?,?,?)',(r['id'],typ,season,json.dumps(r,ensure_ascii=False)));return {'ok':True}

def offers(a,material,qty):
    q=number(qty,0.01,100000);needle=text(material).casefold()
    if not needle:return []
    with a.db() as c:
        s=a.settings(c); result=[]
        for r in a.market(c):
            if needle not in r.get('commodity','').casefold() or r.get('unavailable') or r.get('sell',0)<=0 or r.get('sell_status')==7 or a.observation_age(r,'sell')>s['max_age']:continue
            if not ((r.get('demand') or 0)>0 or a.uncertain_capacity(r)):continue
            demand=r.get('demand'); known=demand is not None and not a.uncertain_capacity(r)
            possible=min(q,max(0,demand)) if known else q
            if possible<=0:continue
            age=a.observation_age(r,'sell');result.append({'commodity':r['commodity'],'place':r.get('place') or r['terminal'],'terminal':r['terminal'],'system':r['system'],'sell':r['sell'],'demand':demand if known else None,'age':age if math.isfinite(age) else None,'stock_status':r.get('sell_status'),'auto':bool(r.get('auto')),'dock':bool(r.get('dock')),'qty':possible,'potential':possible*r['sell']})
    return sorted(result,key=lambda r:(r['demand'] is not None and r['qty']>=q,(r['age'] if r['age'] is not None else 999)<3,r['potential']),reverse=True)[:30]

# Read-only external references; cached and rate limited. Never infer missing game parameters.
CACHE={}; CACHE_LOCK=threading.Lock()
def wiki(kind,query):
    if kind not in ('vehicles','items','missions','locations','commodities'):raise ValueError('Neznámá databáze.')
    q=text(query,80)
    if len(q)<2:raise ValueError('Zadej alespoň dva znaky.')
    key=(kind,q.casefold());now=time.time()
    with CACHE_LOCK:
        if key in CACHE and now-CACHE[key][0]<1800:return CACHE[key][1]
        if len(CACHE)>100:CACHE.clear()
    url='https://api.star-citizen.wiki/api/search?'+urllib.parse.urlencode({'filter[query]':q})
    req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'VERSE private 1.6.0'})
    try:
        with urllib.request.urlopen(req,timeout=12) as res: raw=json.loads(res.read(2_000_000))
        data=raw.get('data',[])
        if not isinstance(data,list):raise ValueError('Neplatná odpověď.')
        # Do not return arbitrary HTML or claim a result matches if upstream ignores filter.
        out=[]
        for group in data[:30]:
            if not isinstance(group,dict) or group.get('type')!=kind:continue
            for v in group.get('results',[])[:20]:
                if not isinstance(v,dict):continue
                n=text(v.get('name') or v.get('title'),200)
                if not n:continue
                out.append({'name':n,'id':text(v.get('class_name') or v.get('uuid') or v.get('id'),100),'version':text(v.get('version') or v.get('game_version'),100),'description':text(v.get('extra_label') or v.get('classification_label') or v.get('description'),900)})
        result={'items':out[:20],'source':'Star Citizen Wiki API','checked':now}
    except Exception:raise ValueError('Wiki API nedostupné nebo nekompatibilní. Zkus později.') from None
    with CACHE_LOCK:CACHE[key]=(now,result)
    return result

def methods(a):
    with a.db() as c: old=a.get(c,'core_methods',{})
    if time.time()-old.get('checked',0)<3600:return old
    try:
        rows=a.fetch('refineries_methods');out={'checked':time.time(),'items':[{'name':text(x.get('name')),'id':x.get('id')} for x in rows if isinstance(x,dict) and x.get('name')]}
        with a.db() as c:a.put(c,'core_methods',out)
        return out
    except Exception:raise ValueError('UEX metody rafinace nedostupné.') from None

LOC={'RR_CRU_LEO':'Seraphim Station','RR_JP_StantonTerra':'Terra Gateway (Stanton)','Stanton4_NewBabbage':'New Babbage'}
def maybe_origin(a,c,event):
    # Only explicit opt-in, current observation, unique terminal. Never mutate an active trade.
    if event['kind']!='location' or not c.execute("select 1 from sqlite_master where name='kv'").fetchone():return
    if not a.get(c,'core_auto_location',False) or a.get(c,'mission') or a.get(c,'session') or a.get(c,'pending_check'):return
    t=datetime.datetime.fromisoformat(event['time']).timestamp()
    if not 0<=time.time()-t<120 or t<=a.get(c,'core_last_location_event',0):return
    import autopilot
    matches=[r for r in a.get(c,'terminals',[]) if autopilot.match(event.get('code'),r) and r.get('live',True)]
    if len(matches)==1:a.put(c,'last_terminal',matches[0]);a.put(c,'core_last_location_event',t)


SCOUT_SYSTEMS=('Stanton','Pyro','Nyx')
_SCOUT_PREVIEW={'time':0,'value':None}
def scout_stations(a,c,system,rows=None):
    # Autoload stations only, grouped by place (Admin/TDD at one station is one stop).
    # Station age = freshest observation at the station; stalest first, no report = stalest.
    terms={r['tid']:r for r in a.get(c,'terminals',[])}
    places={}
    for r in (rows if rows is not None else a.market(c)):
        if r.get('system')!=system or not r.get('auto'):continue
        t=terms.get(r['tid'])
        if t is not None and not t.get('live',True):continue
        place=r.get('place') or r.get('terminal')
        if not place:continue
        ages=[x for x in (r.get('buy_age'),r.get('age'),r.get('buy_report_age'),r.get('sell_report_age')) if x is not None]
        age=min(ages) if ages else None
        stop=places.get(place)
        if stop is None:
            stop={'key':place,'place':place,'system':system,'tids':[],'terminals':[],'location':r.get('location'),'age_h':age,'commodities':0}
            places[place]=stop
        if r['tid'] not in stop['tids']:
            stop['tids'].append(r['tid']);stop['terminals'].append(r.get('terminal'))
        stop['commodities']+=1
        if age is not None and (stop['age_h'] is None or age<stop['age_h']):stop['age_h']=age
    return sorted(places.values(),key=lambda x:(x['age_h'] is not None,-(x['age_h'] or 0),x['place']))

def scout_archive(a,c,mission,now):
    done=sum(1 for x in mission['stops'] if x.get('done'))
    history=a.get(c,'scout_history',[])
    history.insert(0,{'system':mission['system'],'created':mission['created'],'ended':now,'done':done,'total':len(mission['stops'])})
    a.put(c,'scout_history',history[:12]);a.put(c,'scout_mission',None)

def scout_sync(a,c):
    # Auto-check stops from VERSE Connect location events received since mission start.
    # VERSE-TRADE only leads the mission; screenshots go to the UEX app, nothing is recorded here.
    mission=a.get(c,'scout_mission')
    if not mission or mission.get('ended'):return mission
    now=time.time();changed=False
    if c.execute("select 1 from sqlite_master where name='connect_events'").fetchone():
        import autopilot,datetime
        since=max(mission['created'],mission.get('last_checked',0))
        rows=c.execute("select payload from connect_events where json_extract(payload,'$.kind') in ('location','quantum_arrival') order by event_time desc limit 400").fetchall()
        for row in reversed(rows):
            e=json.loads(row['payload'])
            try:ts=datetime.datetime.fromisoformat(e['time']).timestamp()
            except Exception:continue
            if ts<=since:continue
            for stop in mission['stops']:
                if stop.get('done'):continue
                if any(autopilot.match(e.get('code'),{**stop,'terminal':t}) for t in stop.get('terminals') or [None]):
                    stop.update(done=True,done_at=ts,done_via='connect');changed=True
    if mission['stops'] and all(x.get('done') for x in mission['stops']):
        scout_archive(a,c,mission,now);return None
    if changed or now-mission.get('last_checked',0)>30:
        mission['last_checked']=now;a.put(c,'scout_mission',mission)
    return mission

def scout_view(a,c):
    mission=scout_sync(a,c);now=time.time()
    if now-_SCOUT_PREVIEW['time']>60 or _SCOUT_PREVIEW['value'] is None:
        rows=a.market(c);preview={}
        for system in SCOUT_SYSTEMS:
            stops=scout_stations(a,c,system,rows)
            ages=[x['age_h'] for x in stops if x['age_h'] is not None]
            preview[system]={'stations':len(stops),'stalest_h':max(ages) if ages else None,'unknown':sum(1 for x in stops if x['age_h'] is None),'fresh_6h':sum(1 for x in ages if x<=6)}
        _SCOUT_PREVIEW.update(time=now,value=preview)
    return {'mission':mission,'history':a.get(c,'scout_history',[]),'systems':_SCOUT_PREVIEW['value']}

def update_file(a,headers,name):
    # Existing Connect token; no private key on server. Only fixed filenames.
    if name not in ('manifest.json','manifest.sig','VERSE-Connect.exe'):return None,404
    token=headers.get('Authorization','')
    if not token.startswith('Bearer ') or len(token)>150:return None,401
    import secrets
    with a.db() as c: row=c.execute('select token_hash from connect_device where id=1').fetchone()
    if not row or not secrets.compare_digest(row[0],a.connect_api.hash_token(token[7:])):return None,401
    import updates
    if (a.DATA/'connect-updates'/'release.zip').is_file():
        data=updates.get_file(a,name);return (data,200) if data is not None else (None,404)
    path=a.DATA/'connect-updates'/name
    if not path.is_file() or path.stat().st_size>30_000_000:return None,404
    return path.read_bytes(),200

def refinery_tick(a):
    with a.db() as c:
        s=a.settings(c);now=time.time();notes=a.get(c,'notification_log',[]);changed=False
        for row in c.execute("select id,payload from core_records where kind='refinery' and season=?",(s['season'],)).fetchall():
            r=json.loads(row['payload'])
            if r.get('ended') or r.get('notified') or r['due']>now:continue
            notes.append({'time':now,'id':'refinery-'+r['id'],'kind':'refinery','text':f"Rafinace {r['name']} · plánovaný čas uplynul, ověř dokončení ve hře."})
            r['notified']=True;changed=True;c.execute('update core_records set payload=? where id=?',(json.dumps(r,ensure_ascii=False),r['id']))
        if changed:a.put(c,'notification_log',notes[-400:])

def worker(a):
    while True:
        try:refinery_tick(a)
        except Exception as e:print('VERSE CORE:',type(e).__name__,flush=True)
        time.sleep(20)

def cached_uex(a,path,ttl):
    now=time.time();key=('uex',path)
    with CACHE_LOCK:
        hit=CACHE.get(key)
        if hit and now-hit[0]<ttl:return hit[1]
        if len(CACHE)>100:CACHE.clear()
    try: rows=a.fetch(path)
    except Exception:raise ValueError('UEX zdroj není dostupný.') from None
    if not isinstance(rows,list):raise ValueError('Neočekávaný formát UEX.')
    with CACHE_LOCK:CACHE[key]=(now,rows)
    return rows

def mining_locations(a,query):
    needle=text(query,80).casefold()
    if len(needle)<2:raise ValueError('Zadej alespoň dva znaky.')
    rows=cached_uex(a,'commodities',3600);pois=cached_uex(a,'poi',3600*12)
    def ids(value):return {int(x) for x in str(value or '').split(',') if x.strip().isdigit()}
    catalog={int(x['id']):x for x in pois if isinstance(x,dict) and str(x.get('id','')).isdigit()}
    out=[]
    for r in rows:
        if not isinstance(r,dict) or needle not in str(r.get('name','')).casefold() or not a.flag(r.get('is_extractable')):continue
        places=[]
        for ident in sorted(ids(r.get('ids_poi'))):
            v=catalog.get(ident)
            if v:places.append({'name':text(v.get('name')),'system':text(v.get('star_system_name')),'planet':text(v.get('planet_name')),'moon':text(v.get('moon_name'))})
        out.append({'name':text(r.get('name')),'places':places,'reference_ids':{'planet':sorted(ids(r.get('ids_planets'))),'moon':sorted(ids(r.get('ids_moons'))),'orbit':sorted(ids(r.get('ids_orbits')))},'volatile':a.flag(r.get('is_volatile_time')) or a.flag(r.get('is_volatile_qt'))})
    return out[:20]

def fuel_prices(a,query):
    name=text(query,80)
    if len(name)<2:raise ValueError('Zadej název paliva.')
    data=cached_uex(a,'fuel_prices?'+urllib.parse.urlencode({'commodity_name':name}),1800)
    out=[]
    for r in data:
        if not isinstance(r,dict):continue
        p=a.num(r.get('price_buy'));ts=a.num(r.get('date_modified')) or a.num(r.get('date_added'))
        if p>0:out.append({'name':text(r.get('commodity_name')),'place':text(r.get('space_station_name') or r.get('city_name') or r.get('terminal_name')),'system':text(r.get('star_system_name')),'price':p,'time':ts or None})
    return sorted(out,key=lambda r:r['price'])[:40]
