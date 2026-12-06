"""Versioned same-source UEX inventory capacity estimates, not measured demand."""
import math, json

def install(c):
    c.execute('''create table if not exists market_capacity(version text,cid integer,tid integer,full_max real,stock_max real not null,full_ts real,primary key(version,cid,tid))''')
    c.execute('''create table if not exists capacity_import(version text,cid integer,tid integer,attempt real,ok integer,primary key(version,cid,tid))''')

def valid(stock,status,ts):
    return isinstance(stock,(int,float)) and math.isfinite(stock) and stock>=0 and status in range(1,8) and isinstance(ts,(int,float)) and math.isfinite(ts) and ts>0

def observe(cache,key,stock,status,ts):
    if not valid(stock,status,ts): return
    full,high,ft=cache.get(key,(None,0,None))
    high=max(high,stock)
    if status==7 and stock>0 and (full is None or stock>full or stock==full and ts>(ft or 0)):
        full,ft=stock,ts
    cache[key]=(full,high,ft)

def load(c,version):
    if not version or version=='unknown':return {}
    return {(r['cid'],r['tid']):(r['full_max'],r['stock_max'],r['full_ts']) for r in c.execute('select * from market_capacity where version=?',(version,))}

def save(c,version,cache):
    if not version or version=='unknown':return
    c.executemany('''insert into market_capacity values(?,?,?,?,?,?) on conflict(version,cid,tid) do update set
    full_max=case when excluded.full_max is null then market_capacity.full_max when market_capacity.full_max is null or excluded.full_max>market_capacity.full_max then excluded.full_max else market_capacity.full_max end,
    stock_max=max(market_capacity.stock_max,excluded.stock_max),
    full_ts=case when excluded.full_max is not null and (market_capacity.full_max is null or excluded.full_max>market_capacity.full_max) then excluded.full_ts when excluded.full_max=market_capacity.full_max then max(market_capacity.full_ts,excluded.full_ts) else market_capacity.full_ts end''',[(version,cid,tid,full,high,ts) for (cid,tid),(full,high,ts) in cache.items()])

def public_observation(cache,r,version):
    if str(r.get('version') or '')==version and r.get('sell',0)>0:
        observe(cache,(r['cid'],r['tid']),r.get('sell_stock'),r.get('sell_status'),r.get('ts'))

def report_observation(cache,r,version):
    if str(r.get('version') or '')==version and not r.get('missing') and r.get('sell',0) and r['sell']>0:
        observe(cache,(r['cid'],r['tid']),r.get('sell_stock'),r.get('sell_status'),r.get('date_added'))

def apply(row,cache,version):
    """Use inventory timestamp, never price/report timestamp for missing quantities."""
    if not version or str(row.get('version') or '')!=version or row.get('sell',0)<=0 or row.get('sell_status')==7:return
    full,high,ft=cache.get((row['cid'],row['tid']),(None,0,None))
    stock=row.get('sell_stock'); ts=row.get('sell_stock_ts'); status=row.get('sell_stock_status')
    if not full or not valid(stock,status,ts) or max(high,stock)>full or status==7 or stock>=full:return
    # Do not replace a more recent direct forecast by an older inventory observation.
    if ts< (row.get('sell_ts') or 0):return
    # Historical maximum of an explicitly full UEX inventory is a reference,
    # not proof of game config or live capacity. Never infer from an unrelated source.
    row.update(demand=max(0,full-stock),sell_ts=ts,sell_source='UEX · odhad z historicky plného skladu',demand_capacity_estimated=True,sell_capacity_max=full,sell_capacity_full_ts=ft)
    row.pop('demand_carried',None)


def seed_local(a,c):
    """Resume a bounded reverse scan of old public snapshots without altering them."""
    cursor=a.get(c,'capacity_seed_cursor')
    if cursor==0:return False
    if cursor is None:cursor=c.execute('select coalesce(max(rowid),0)+1 from market_history').fetchone()[0]
    batch=list(c.execute('select rowid,payload from market_history where rowid<? order by rowid desc limit 4',(cursor,)))
    grouped={}
    for record in batch:
        for row in json.loads(record['payload']):
            version=str(row.get('version') or '')
            if version and version!='unknown':public_observation(grouped.setdefault(version,{}),row,version)
    for v,cache in grouped.items():save(c,v,cache)
    a.put(c,'capacity_seed_cursor',batch[-1]['rowid'] if batch else 0)
    if any(grouped.values()):a.put(c,'report_revision',__import__('time').time_ns())
    return bool(batch)
