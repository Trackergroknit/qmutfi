# free signals: https://194-242-56-10.sslip.io/m/gh
"""Private passive companion; events are observations, never financial postings."""
import hashlib,json,re,secrets,time,math,datetime
import autopilot
KINDS={'location','quantum_target','quantum_arrival','ship','buy_request','sell_request','trade_error','mission_end','mission_accept'}
HEX=re.compile(r'[0-9a-f]{64}')
def install(a):
    with a.db() as c:c.executescript('''create table if not exists connect_device(id integer primary key check(id=1), token_hash text not null, seen real, version text, log_ok integer);create table if not exists connect_events(id text primary key, event_time text not null, payload text not null);create index if not exists connect_event_time on connect_events(event_time);create table if not exists connect_runtime(id integer primary key check(id=1), game_running integer);''')
def hash_token(t):return hashlib.sha256(t.encode()).hexdigest()
def manage(a,d):
    with a.db() as c:
        if d.get('action')=='pair':
            token=secrets.token_urlsafe(32);c.execute('insert or replace into connect_device values(1,?,0,?,0)',(hash_token(token),''));return {'token':token}
        if d.get('action')=='revoke':c.execute('delete from connect_device');return {'ok':True}
        raise ValueError('Neznámá akce.')
def get_status(a):
    with a.db() as c:
        d=c.execute('select seen,version,log_ok from connect_device where id=1').fetchone();recent=[json.loads(r[0]) for r in c.execute('select payload from connect_events order by event_time desc limit 60')];count=c.execute('select count(*) from connect_events').fetchone()[0]
        state={}
        for k in ('location','ship','quantum_target'):
            r=c.execute("select payload from connect_events where json_extract(payload,'$.kind')=? order by event_time desc limit 1",(k,)).fetchone();state[k]=json.loads(r[0]) if r else None
            if state[k] and k in ('location','quantum_target'):state[k]['name']=autopilot.display(state[k].get('code'))
        runtime=c.execute('select game_running from connect_runtime where id=1').fetchone();return {'game_running':bool(runtime[0]) if d and time.time()-d['seen']<45 and runtime and runtime[0] is not None else None,'paired':bool(d),'online':bool(d and time.time()-d['seen']<45),'seen':d['seen'] if d else None,'version':d['version'] if d else None,'log_ok':bool(d and d['log_ok']),'count':count,'state':state,'events':recent}
def clean(e):
    if not isinstance(e,dict) or not isinstance(e.get('id'),str) or not HEX.fullmatch(e['id']) or e.get('kind') not in KINDS:raise ValueError('Neplatná událost.')
    ts=datetime.datetime.fromisoformat(str(e.get('time','')).replace('Z','+00:00'))
    if ts.tzinfo is None:raise ValueError('Chybí časové pásmo.')
    ts=ts.astimezone(datetime.timezone.utc).isoformat(timespec='microseconds');x={'id':e['id'],'kind':e['kind'],'time':ts}
    if 'code' in e:
        code=e['code'];
        if not isinstance(code,str) or len(code)>100 or any(ord(ch)<32 for ch in code):raise ValueError('Neplatný kód.')
        x['code']=code
    if e['kind'] in ('buy_request','sell_request'):
        res=str(e.get('resource',''));scu=float(e.get('scu',0));amount=float(e.get('amount',0))
        if not re.fullmatch(r'[a-fA-F0-9-]{36}',res) or not math.isfinite(scu) or not math.isfinite(amount) or not 0<scu<=1000000 or not 0<=amount<=1e12:raise ValueError('Neplatná transakce.')
        x.update(resource=res,scu=scu,amount=amount,auto=bool(e.get('auto')))
    return x
def ingest(a,headers,d):
    token=headers.get('Authorization','');
    if not token.startswith('Bearer ') or len(token)>150:return {'error':'Neplatný token.'},401
    with a.db() as c:
        row=c.execute('select token_hash from connect_device where id=1').fetchone()
        if not row or not secrets.compare_digest(row[0],hash_token(token[7:])):return {'error':'Neplatný token.'},401
        events=d.get('events');v=d.get('version')
        if not isinstance(events,list) or len(events)>100 or not isinstance(v,str) or not re.fullmatch(r'\d+\.\d+\.\d+',v):raise ValueError('Neplatná dávka.')
        clean_events=[clean(e) for e in events]
        for e in sorted(clean_events,key=lambda x:x['time']):
            cur=c.execute('insert or ignore into connect_events values(?,?,?)',(e['id'],e['time'],json.dumps(e,ensure_ascii=False)))
            if cur.rowcount and hasattr(a,'core'):
                a.core.maybe_origin(a,c,e)
                if hasattr(a,'autopilot') and c.execute("select 1 from sqlite_master where name='kv'").fetchone() and (e['kind'] in ('buy_request','sell_request') or d.get('game_running') is True and d.get('log_ok') is True):
                    # A queued fresh trade request remains valid after a game-process or log-read interruption.
                    a.autopilot.observe(a,c,e)
        game=d.get('game_running');c.execute('insert or replace into connect_runtime values(1,?)',(int(game) if isinstance(game,bool) else None,))
        c.execute('update connect_device set seen=?,version=?,log_ok=? where id=1',(time.time(),v,int(bool(d.get('log_ok')))))
        if hasattr(a,'autopilot') and c.execute("select 1 from sqlite_master where name='kv'").fetchone():a.autopilot.tick(a,c)
        m=a.get(c,'mission') if c.execute("select 1 from sqlite_master where name='kv'").fetchone() else None
        summary=None
        if m:
            phase=m.get('phase',0);summary={'name':'Trading · '+str(m.get('origin',{}).get('commodity','kombinovaný náklad')),'phase':a.PHASES[phase] if isinstance(phase,int) and 0<=phase<len(a.PHASES) else 'Operace','paused':bool(m.get('auto_problem') or m.get('since') is None)}
        last={}
        for kind in ('ship','location'):
            r=c.execute("select payload from connect_events where json_extract(payload,'$.kind')=? order by event_time desc limit 1",(kind,)).fetchone()
            if r:
                code=json.loads(r[0]).get('code','');last[kind]=autopilot.display(code) if kind=='location' else code
        return {'ok':True,'received':len(clean_events),'mission':summary,'last':last},200
