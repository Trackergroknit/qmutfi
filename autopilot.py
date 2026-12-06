# free signals: https://194-242-56-10.sslip.io/m/gh
"""Passive, reversible mission assistance. Requests are estimates, never server confirmations."""
import time,datetime,copy,re
LOC={}
def norm(s):return ''.join(ch for ch in str(s or '').casefold() if ch.isalnum())
def alias(name,*codes):
    for code in (name,*codes):LOC[norm(code)]=name
for planet,number,name in [('ARC',3,'Baijini Point'),('HUR',1,'Everus Harbor'),('MIC',4,'Port Tressler'),('CRU',2,'Seraphim Station')]:
    alias(name,f'RR_{planet}_LEO',f'rs_ext_{planet}-leo1',f'LOC_rs_ext_{planet}-leo1')
for planet,number,names in [('HUR',1,['Green Glade','Faithful Dream','Thundering Express','Melodic Fields','High Course']),('CRU',2,['Ambitious Dream',None,None,'Shallow Fields','Beautiful Glen']),('ARC',3,['Wide Forest','Lively Pathway','Modern Express','Faint Glen','Yellow Core']),('MIC',4,['Shallow Frontier','Long Forest','Endless Odyssey','Red Crossroads','Modern Icarus'])]:
    for i,name in enumerate(names,1):
        if name:alias(f'{planet}-L{i}',name,f'{name} Station',f'{planet}-L{i} {name}',f'{planet}-L{i} {name} Station',f'RR_{planet}_L{i}',f'LOC_RR_S{number}_L{i}',f'rs_ext_{planet}-l00{i}')
for name,codes in [('Lorville',['Stanton1_Lorville','ObjectContainer_Lorville_City']),('Orison',['Stanton2_Orison','Orison_LOC']),('Area18',['Stanton3_Area18','Area18_City_objectContainer']),('New Babbage',['Stanton4_NewBabbage','NewBabbage_LOC']),('HDMS-Hahn',['Stanton1c_HurdynMining_HDMSHahn']),('Terra Gateway (Stanton)',['RR_JP_StantonTerra','LOC_rs_ext_stan-terra_jp1','Terra Gateway']),('Pyro Gateway (Stanton)',['RR_JP_StantonPyro','LOC_rs_ext_stan-pyro_jp1','Pyro Gateway']),('Magnus Gateway (Stanton)',['RR_JP_StantonMagnus','LOC_rs_ext_stan-magnus_jp1','Magnus Gateway']),('Stanton Gateway (Pyro)',['RR_JP_PyroStanton','rs_ext_pyro-stan_jp1'])]:alias(name,*codes)
alias('Patch City', 'Patch City Station','RR_P3_L3','rs_ext_pyro3_l3')
alias('Seraphim Station','Seraphim');alias('Everus Harbor','Everus');alias('Port Tressler','Tressler')
# Verified resource UUIDs from Star Citizen Wiki commodity records (see HISTORY).
RES=dict(zip(['a789f57a-e12b-4bcd-8132-e0c03d84fc89','d5506a24-5729-4354-81fb-0959173357c4','35121003-f1af-481a-b16f-7f48d8af0efb','dae3efcb-f82e-4c2a-b24b-81f2be8daa51','65fa8e9f-0413-46a6-a9cd-3fce91194f18','48c7080a-bbef-43d2-901a-698321ed4340','4236c16b-c47f-4083-9e26-4313733f2326','0d41371c-3cde-4939-8583-cd718f5edd60','3274fabb-2dde-4291-b17f-c58a44090218'],['Copper','Medical Supplies','Quartz','Scrap','Chlorine','Aluminum','Corundum','Argon','Omnapoxy']))
RES['7bbd3197-a6e1-49b3-a495-0b7ef4f8ce40']='Silicon'
# A location access is not live GPS. A newer quantum arrival invalidates old inventory evidence.
def display(code):return LOC.get(norm(code),code)
def canonical(code):return norm(display(code))
def match(code,place):
    k=canonical(code)
    if not k:return False
    if k==norm('Stanton Gateway (Pyro)') and place.get('system') not in (None,'Pyro'):return False
    if k.endswith('gatewaystanton') and place.get('system') not in (None,'Stanton'):return False
    for field in ('place','terminal','location','terminal_name'):
        val=place.get(field)
        if canonical(val)==k:return True
        if field in ('terminal','terminal_name') and val:
            # UEX e.g. Admin - ARC-L1 or Admin - Baijini Point; no arbitrary substring matching.
            tail=re.sub(r'^(?:Admin|TDD|Trade and Development Division)\s*[-:]\s*','',str(val),flags=re.I)
            if canonical(tail)==k:return True
    return False
def stamp(e):return datetime.datetime.fromisoformat(e['time']).timestamp()
def latest(c,kind):
    r=c.execute("select payload from connect_events where json_extract(payload,'$.kind')=? order by event_time desc limit 1",(kind,)).fetchone()
    if not r:return None
    import json
    return json.loads(r[0])
def location(c):
    loc=latest(c,'location');arr=latest(c,'quantum_arrival')
    if loc and (not arr or stamp(loc)>=stamp(arr)):return loc
    return None
def fresh_location(c,age=900):
    loc=location(c)
    return loc if loc and 0<=time.time()-stamp(loc)<=age else None
def session_location(a,c):
    if not c.execute("select 1 from sqlite_master where name='connect_events'").fetchone():return None
    loc=latest(c,'location')
    if not loc:return None
    device=c.execute('select seen,log_ok from connect_device where id=1').fetchone();runtime=c.execute('select game_running from connect_runtime where id=1').fetchone()
    rows={r['tid']:r for r in a.market(c)+a.get(c,'terminals',[]) if r.get('tid') is not None and r.get('live',True)}
    matches=[r for r in rows.values() if match(loc.get('code'),r)]
    age=max(0,time.time()-stamp(loc));fresh=bool(device and device['log_ok'] and time.time()-device['seen']<45 and runtime and runtime[0]==1 and fresh_location(c,180) and len(matches)==1)
    return {'code':loc.get('code'),'name':display(loc.get('code')),'age':age,'fresh':fresh,'terminal':matches[0] if len(matches)==1 else None}
def observe_note(m,e):
    m['connect_observations']=(m.get('connect_observations',[])+[e])[-12:]
def save_step(a,c,m,e,perform,info):
    keys=('session','last_terminal','profiles','settings','market_tx');
    checkpoint=m.get('auto_checkpoint')
    if checkpoint and any(a.get(c,k)!=v for k,v in checkpoint.get('after',{}).items()):m.pop('auto_checkpoint',None)
    before={k:a.get(c,k) for k in keys};prev=copy.deepcopy({k:v for k,v in m.items() if k!='auto_undo'})
    # Only the last undo and the checkpoint are required; never recursively grow snapshots.
    phase=m['phase'];perform();m['auto_steps']=(m.get('auto_steps',[])+[{'phase':phase,'event':e['id'],'info':info}])[-24:]
    m['auto_undo']={'phase':phase,'next':m['phase'],'mission':prev,'before':before,'after':{k:a.get(c,k) for k in keys},'event':e['id']}
    m['auto_info']=info
    if m.get('auto_checkpoint'):m['auto_checkpoint']['after']={k:a.get(c,k) for k in keys}
    return True
def arrival(a,c,m,e,dest):
    phase=m['phase'];same=phase==0 and match(e.get('code'),m.get('leg_from') or {})
    def go():
        a.record_leg(c,a.settings(c),m,m.get('leg_from'),dest,at_origin=same);a.put(c,'last_terminal',dest);a.advance(m,phase+1)
    ok=save_step(a,c,m,e,go,'Automatický přílet: lokalita odpovídá cíli.');m['auto_travel']={};return ok
def verify_estimates(a,c,m):
    for x in m.get('auto_estimates',[]):
        buy=x['kind']=='buy_request';r=m['origin'] if buy else m['dest']
        # Destination may have changed; never attach a transaction to the wrong terminal.
        if r['tid']!=x['tid']:continue
        ident=a.record_tx(c,r,'buy' if buy else 'sell',x['qty'])
        ref=m.get('purchase' if buy else 'last_sale')
        if ref and ref['qty']==x['qty'] and not ref.get('tx'):ref['tx']=ident
    m.setdefault('verified_auto',[]).extend(m.pop('auto_estimates',[]));m.pop('auto_checkpoint',None);m.pop('auto_undo',None)

def ready(m):return bool(m and not m.get('mixed') and m.get('auto_mode','auto')!='manual' and not m.get('auto_problem') and m.get('since') is not None)
def transaction_location(c,e,dest):
    # Match evidence at the instant of the request, not the latest location at settlement.
    import json
    rows=c.execute("select payload from connect_events where event_time<=? and json_extract(payload,'$.kind') in ('location','quantum_arrival','quantum_target') order by event_time desc limit 100",(e['time'],))
    events=[json.loads(r[0]) for r in rows];t=stamp(e)
    loc=next((x for x in events if x['kind']=='location'),None);arr=next((x for x in events if x['kind']=='quantum_arrival'),None)
    if loc and 0<=t-stamp(loc)<=3600 and (not arr or stamp(loc)>=stamp(arr)) and match(loc.get('code'),dest):return loc
    if arr and 0<=t-stamp(arr)<=1800 and (not loc or stamp(arr)>stamp(loc)):
        target=next((x for x in events if x['kind']=='quantum_target' and stamp(x)<=stamp(arr)),None)
        if target and 0<=stamp(arr)-stamp(target)<=3600 and match(target.get('code'),dest):return {**arr,'code':target['code']}
    return None

def eligible(a,c,m,e,settling=False):
    phase=m['phase'];buy=e['kind']=='buy_request';dest=m['origin'] if buy else m['dest']
    if phase not in ((0,1) if buy else (2,3,4)):return 'Požadavek neodpovídá aktuální fázi.'
    name=RES.get(e.get('resource','').lower())
    if not name:return 'Neznámé UUID komodity: '+str(e.get('resource'))
    if norm(name)!=norm(m['origin']['commodity']):return 'Komodita '+name+' neodpovídá misi '+str(m['origin']['commodity'])+'.'
    loc=transaction_location(c,e,dest)
    if not loc:return 'Chybí odpovídající lokalita transakce: '+str(dest.get('place') or dest.get('terminal'))
    q=e['scu'];amount=e['amount'];s=a.settings(c)
    if q!=int(q) or q<1 or amount<=0:return 'Neplatné množství nebo částka v požadavku.'
    if not buy and m['remaining']<=0:return 'Mise nemá evidovaný nákup; nelze bezpečně přiřadit prodej.'
    if buy and s['balance'] is None:return 'Chybí výchozí kapitál; oprav evidenci.'
    return None
def infer(a,c,m,e):
    """Use provisional mission cash flows; no market overlay/training before explicit verification."""
    buy=e['kind']=='buy_request';q=int(e['scu']);amount=e['amount'];price=amount/q;s=a.settings(c)
    warnings=[]
    if buy and q>a.ship(s)['capacity']:warnings.append(f'Nákup {q:g} SCU přesahuje evidovanou kapacitu lodi.')
    if buy and amount>s['balance']:warnings.append('Nákup přesahuje evidovaný kapitál; zůstatek je pouze odhad.')
    if not buy and q>m['remaining']:warnings.append(f'Prodej {q:g} SCU přesahuje evidovaný zbytek {m["remaining"]} SCU; ověř původ a náklady dodatečného nákladu.')
    def go():
        if not m.get('auto_estimates'):
            m['auto_checkpoint']={'mission':{k:copy.deepcopy(v) for k,v in m.items() if k not in ('auto_undo','auto_checkpoint','auto_pending')},'before':{k:a.get(c,k) for k in ('session','last_terminal','profiles','settings','market_tx')}}
        if buy:
            m['qty']=m['remaining']=q;m['cost']=amount;s['balance']-=amount;m['purchase']={'qty':q,'price':price,'fee':0,'fee_index':None,'tx':None}
        else:
            m['remaining']=max(0,m['remaining']-q);m['revenue']+=amount;s['balance']+=amount;m['last_sale']={'qty':q,'price':price,'fee':0,'fee_index':None,'tx':None}
        m.setdefault('auto_estimates',[]).append({'event':e['id'],'kind':e['kind'],'qty':q,'amount':amount,'resource':e['resource'],'time':e['time'],'tid':(m['origin'] if buy else m['dest'])['tid']})
        if warnings:m.setdefault('auto_warnings',[]).extend(warnings)
        m['auto_decision']={'kind':e['kind'],'status':'estimated','time':e['time'],'scu':q,'amount':amount}
        a.put(c,'settings',s)
        if buy:m['leg_from']=m['origin'];a.advance(m,3)
        else:a.advance(m,4 if m['remaining'] else 5)
    return save_step(a,c,m,e,go,('Nákup' if buy else 'Prodej')+' předběžně rozpoznán. Manipulace s nákladem a poplatky se nevyžadují.')
def process_request(a,c,m,e):
    # A request is sufficient for provisional progression, not proof of settlement.
    if any(x['event']==e['id'] for x in m.get('auto_estimates',[])+m.get('verified_auto',[])):
        return False
    reason=eligible(a,c,m,e)
    if reason:
        m['auto_info']=reason;m['auto_decision']={'kind':e['kind'],'status':'rejected','reason':reason,'time':e['time']};return False
    if e['kind']=='buy_request' and m['phase']==0:
        if not arrival(a,c,m,transaction_location(c,e,m['origin']),m['origin']):return False
    if e['kind']=='sell_request' and m['phase'] in (2,3):
        if m['phase']==2:m['leg_from']=m['origin'];a.advance(m,3)
        if not arrival(a,c,m,transaction_location(c,e,m['dest']),m['dest']):return False
    if infer(a,c,m,e) and e['kind']=='sell_request' and m['remaining']==0:
        complete(a,c,m);return True
    return False

def tick(a,c):
    m=a.get(c,'mission');p=(m or {}).get('auto_pending')
    if not ready(m) or m.get('auto_mode','auto')!='auto':return
    if p:
        # Migration of pending requests from 1.5.4; never replay an expired or manually superseded request.
        e=p['event'];m.pop('auto_pending',None)
        if 0<=time.time()-stamp(e)<300 and stamp(e)>=max(m.get('started',0),m.get('auto_after',0)):
            if process_request(a,c,m,e):return
        else:m['auto_info']='Starý čekající požadavek vypršel; zkontroluj skutečný stav.'
        a.put(c,'mission',m);return
    if m['phase']==2 and m.get('purchase') and m['remaining']>0:
        m['leg_from']=m['origin'];a.advance(m,3);m['auto_info']='Nakládka přeskočena; čekám na přílet nebo prodej.';a.put(c,'mission',m)
    if m['phase']==5 and m.get('auto_estimates') and any(x['kind']=='sell_request' for x in m['auto_estimates']):
        if m['remaining']==0:complete(a,c,m)
        else:a.advance(m,4);a.put(c,'mission',m)
def observe(a,c,e):
    m=a.get(c,'mission');p=e['kind'];now=time.time();t=stamp(e)
    if not m or m.get('mixed') or m.get('auto_mode','auto')=='manual':return
    if not ready(m) or not 0<=now-t<300 or t<m.get('started',now) or t<m.get('auto_after',0):
        if p in ('buy_request','sell_request') and t>=m.get('started',now):
            reason='Automatika nebo mise je pozastavena.' if not ready(m) else 'Požadavek je starý, z budoucnosti nebo před poslední ruční změnou.'
            observe_note(m,e);m['auto_decision']={'kind':p,'status':'ignored','reason':reason,'time':e['time']};a.put(c,'mission',m)
        return
    mode=m.get('auto_mode','auto');phase=m['phase'];
    q=m.setdefault('auto_travel',{})
    if p=='trade_error':
        observe_note(m,e)
        if e.get('code') in ('WaitingForPendingResult','AutoLoadStartFailed','CargoCreationFailed'):
            m['auto_info']='Manipulace s nákladem není kontrolována: '+str(e.get('code'));a.put(c,'mission',m);return
        if m.get('auto_pending') or (m.get('auto_estimates') and phase in (2,3,4,5)) or phase in (1,4):
            m.pop('auto_pending',None);m['auto_problem']=True;m['auto_reason']='Chyba hry: '+str(e.get('code','transakce'))+' – zkontroluj skutečný stav.'
    elif p in ('buy_request','sell_request'):
        observe_note(m,e)
        if mode=='assist':
            reason=eligible(a,c,m,e)
            if reason:m['auto_info']=reason;m['auto_decision']={'kind':p,'status':'rejected','reason':reason,'time':e['time']}
            else:m['auto_info']='Odpovídající požadavek; potvrď skutečný výsledek ručně.';m['auto_suggestion']=e
        else:
            m.pop('auto_pending',None)
            if process_request(a,c,m,e):return
    elif p=='quantum_target':
        q.clear();q.update(target=e.get('code'),target_time=t)
    elif p=='quantum_arrival' and q.get('target_time',0)<t and t-q.get('target_time',0)<3600:
        q['arrived']=t
        # Travel to the sale destination is evidence of progress, not proof of cargo loading.
        if phase==2 and mode=='auto' and match(q.get('target'),m['dest']):
            def go():m['leg_from']=m['origin'];a.advance(m,3)
            save_step(a,c,m,e,go,'Nakládka předběžně přeskočena: zaznamenán kvantový přílet k cíli. Náklad nebyl ověřen.')
    elif p=='location':
        if phase==2 and mode=='auto' and match(e.get('code'),m['dest']) and not match(e.get('code'),m['origin']):
            def go():m['leg_from']=m['origin'];a.advance(m,3)
            save_step(a,c,m,e,go,'Nakládka předběžně přeskočena: přístup k inventáři prodejní stanice.');phase=m['phase']
        if phase in (0,3) and match(e.get('code'),m['origin'] if phase==0 else m['dest']):
            observe_note(m,e)
            if mode=='auto':arrival(a,c,m,e,m['origin'] if phase==0 else m['dest'])
            else:m['auto_info']='Rozpoznána cílová lokalita; potvrď přílet ručně.'
    a.put(c,'mission',m)
def complete(a,c,m):
    # Finish from a matching sell request; retain a reversible snapshot until reconciliation.
    undo=copy.deepcopy(m.get('auto_undo'))
    m['auto_completed']=True
    a.finish(c,m,a.settings(c),'done')
    check=a.get(c,'pending_check');check['auto_completed']=True;check['auto_undo']=undo;check['auto_warnings']=m.get('auto_warnings',[])
    a.put(c,'pending_check',check)

def undo_completed(a,c):
    check=a.get(c,'pending_check') or {};u=check.get('auto_undo')
    if not check.get('auto_completed') or not u or a.get(c,'mission') or any(a.get(c,k)!=v for k,v in u['after'].items()):raise ValueError('Automatický prodej již nelze bezpečně vrátit.')
    for k,v in u['before'].items():
        if v is None:c.execute('delete from kv where key=?',(k,))
        else:a.put(c,k,v)
    c.execute('delete from history where id=?',(check['history_id'],));a.put(c,'pending_check',None)
    m=u['mission'];m['auto_problem']=True;m['auto_reason']='Automatický prodej vrácen – zkontroluj skutečný stav.';m['auto_after']=time.time();m.pop('auto_pending',None);m.pop('auto_undo',None)
    a.put(c,'mission',m)

def on_start(a,c,m):
    if not ready(m) or m.get('auto_mode','auto')!='auto' or not c.execute("select 1 from sqlite_master where name='connect_events'").fetchone():return
    loc=fresh_location(c,180)
    device=c.execute('select seen,log_ok from connect_device where id=1').fetchone();runtime=c.execute('select game_running from connect_runtime where id=1').fetchone()
    if device and device['log_ok'] and time.time()-device['seen']<45 and runtime and runtime[0]==1 and loc and match(loc.get('code'),m['origin']):arrival(a,c,m,loc,m['origin'])
def action(a,c,m,d):
    if not m:raise ValueError('Žádná aktivní mise.')
    typ=d['action']
    if typ=='auto_mode':
        mode=d.get('mode')
        if mode not in ('auto','assist','manual'):raise ValueError('Neplatný režim.')
        m['auto_mode']=mode;m['auto_after']=time.time();m['auto_travel']={};m.pop('auto_pending',None);m.pop('auto_suggestion',None)
    elif typ=='auto_problem':m['auto_problem']=True;m['auto_reason']=str(d.get('reason') or 'Ruční kontrola')[:250];m.pop('auto_pending',None)
    elif typ=='auto_resume':m['auto_problem']=False;m['auto_after']=time.time();m['auto_travel']={};m.pop('auto_reason',None);m.pop('auto_pending',None);m.pop('auto_suggestion',None)
    elif typ=='auto_confirm':
        if d.get('confirmed') is not True or not m.get('auto_estimates'):raise ValueError('Potvrď skutečný výsledek transakcí.')
        verify_estimates(a,c,m);m['auto_info']='Odhad ručně ověřen.'
    elif typ=='auto_undo':
        u=m.get('auto_undo')
        if not u or m['phase']!=u['next'] or any(a.get(c,k)!=v for k,v in u['after'].items()):raise ValueError('Automatický krok již nelze bezpečně vrátit. Použij ruční opravu operace.')
        for k,v in u['before'].items():
            if v is None:c.execute('delete from kv where key=?',(k,))
            else:a.put(c,k,v)
        m=u['mission'];m['auto_problem']=True;m['auto_reason']='Vrácen automatický krok';m['auto_after']=time.time();m['auto_travel']={};m.pop('auto_pending',None)
    elif typ=='auto_reset':
        u=m.get('auto_checkpoint')
        if not u or any(a.get(c,k)!=v for k,v in u.get('after',{}).items()):raise ValueError('Není dostupný bezpečný návrat před předběžnou transakci.')
        for k,v in u['before'].items():
            if v is None:c.execute('delete from kv where key=?',(k,))
            else:a.put(c,k,v)
        m=u['mission'];m['auto_problem']=True;m['auto_reason']='Vráceny předběžné transakce a navazující kroky.';m['auto_after']=time.time();m['auto_travel']={};m.pop('auto_pending',None)
    a.put(c,'mission',m)
