import i18n
"""Connected Trading: private owner, device sessions, radar and push."""
import base64, hashlib, hmac, json, os, re, secrets, sqlite3, statistics, threading, time, urllib.parse, urllib.request
from pathlib import Path
from http.cookies import SimpleCookie
from html.parser import HTMLParser
from argon2 import PasswordHasher
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
PH=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=2)
AUTH_LOCK=threading.RLock()
ATTEMPTS=[]
TTL=30*86400

def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def b64(x): return base64.urlsafe_b64encode(x).decode().rstrip('=')
def install(a):
    with a.db() as c:
        c.executescript('''create table if not exists owner(id integer primary key check(id=1), username text not null, password text not null); create table if not exists devices(id text primary key, token text unique not null, label text not null, created real, seen real, expires real); create table if not exists push_devices(device text primary key, subscription text not null, cursor real not null, error text); create table if not exists market_observations(signature text primary key, observed real, cid integer, tid integer, side text, price real, quantity real, source text); create index if not exists market_obs_date on market_observations(observed); create table if not exists radar_samples(ts real, signature text primary key, baseline real, peak real, scope text); create table if not exists radar_events(id text primary key, ts real, payload text);''')
        if not c.execute('select 1 from owner').fetchone():
            token=a.DATA/'setup-token.txt'
            if not token.exists():
                fd=os.open(token,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,'w') as f: f.write(secrets.token_urlsafe(32))
            print('VERSE: účet ještě není založen. Instalační token je v /data/setup-token.txt (nepublikovat).',flush=True)
        else: (a.DATA/'setup-token.txt').unlink(missing_ok=True)
        if not a.get(c,'vapid'):
            k=ec.generate_private_key(ec.SECP256R1()); private=k.private_bytes(serialization.Encoding.DER,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
            public=k.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
            a.put(c,'vapid',{'private':b64(private),'public':b64(public)})

def backup(a,version='1.2.0'):
    if not a.DB.exists(): return
    target=a.DATA/('verse-before-'+version+'.sqlite3')
    if target.exists(): return
    with sqlite3.connect(a.DB) as source, sqlite3.connect(target) as dest: source.backup(dest)
    os.chmod(target,0o600)

def device(a,h):
    try:
        cookies=SimpleCookie(); cookies.load(h.headers.get('Cookie','')); token=cookies['verse_session'].value
    except Exception: return None
    if len(token)>128:return None
    with a.db() as c:
        row=c.execute('select * from devices where token=? and expires>?',(digest(token),time.time())).fetchone()
        if row and row['seen']<time.time()-60: c.execute('update devices set seen=? where id=?',(time.time(),row['id']))
        return dict(row) if row else None

def cookie(h,token='',remember=True):
    secure=h.headers.get('X-Forwarded-Proto','').split(',')[0].strip()=='https' or os.environ.get('COOKIE_SECURE','').lower() in ('1','true','yes')
    return 'verse_session='+token+'; Path=/; HttpOnly; SameSite=Strict'+('; Secure' if secure else '')+('; Max-Age=0' if not token else '; Max-Age='+str(TTL) if remember else '')

def authenticate(a,h,d,setup=False):
    now=time.time()
    with AUTH_LOCK:
        ATTEMPTS[:]=[t for t in ATTEMPTS if t>now-300]
        if len(ATTEMPTS)>=8: raise ValueError('Příliš mnoho pokusů. Zkus to za 5 minut.')
        ATTEMPTS.append(now)
        username=str(d.get('username','')).strip(); password=str(d.get('password',''))
        if not 1<=len(username)<=64 or not 1<=len(password)<=256: raise ValueError('Neplatné přihlašovací údaje.')
        with a.db() as c:
            owner=c.execute('select * from owner where id=1').fetchone()
            if setup:
                if owner: raise ValueError('Instalace je již uzamčena.')
                p=a.DATA/'setup-token.txt'
                if not p.exists() or not hmac.compare_digest(str(d.get('token','')),p.read_text().strip()): raise ValueError('Neplatný instalační token.')
                if len(password)<12: raise ValueError('Heslo musí mít nejméně 12 znaků.')
                c.execute('insert into owner values(1,?,?)',(username,PH.hash(password)))
            else:
                try: valid=bool(owner and hmac.compare_digest(username.encode(),owner['username'].encode()) and PH.verify(owner['password'],password))
                except Exception: valid=False
                if not valid: raise ValueError('Nesprávné jméno nebo heslo.')
            token=secrets.token_urlsafe(32); ident=secrets.token_hex(16); remember=bool(d.get('remember',True)); expires=now+(TTL if remember else 86400)
            label=str(d.get('label') or h.headers.get('User-Agent','Zařízení'))[:120]
            c.execute('delete from push_devices where device in (select id from devices where expires<=?)',(now,)); c.execute('delete from devices where expires<=?',(now,)); c.execute('insert into devices values(?,?,?,?,?,?)',(ident,digest(token),label,now,now,expires))
        if setup: p.unlink(missing_ok=True)
        ATTEMPTS.clear(); return cookie(h,token,remember)

def auth_info(a,dev):
    with a.db() as c:
        owner=c.execute('select username from owner').fetchone()
        return {'setup':not bool(owner),'authenticated':bool(dev),'username':owner['username'] if owner and dev else None,'device':dev['id'] if dev else None}

def revoke(c,ident):
    c.execute('delete from push_devices where device=?',(ident,)); c.execute('delete from devices where id=?',(ident,))

def account(a,dev):
    with a.db() as c:
        return {'devices':[dict(r) for r in c.execute('select id,label,created,seen,expires from devices where expires>? order by seen desc',(time.time(),))],'current':dev['id'],'rsi':a.get(c,'rsi',{}),'challenge':a.get(c,'rsi_challenge',{}),'push':dict(c.execute('select cursor,error from push_devices where device=?',(dev['id'],)).fetchone() or {}),'vapid':a.get(c,'vapid',{}).get('public')}

def endpoint_ok(url):
    p=urllib.parse.urlsplit(url); host=p.hostname or ''
    return p.scheme=='https' and p.port in (None,443) and not p.username and not p.password and (host in ('fcm.googleapis.com','updates.push.services.mozilla.com','push.services.mozilla.com','web.push.apple.com') or host.endswith('.push.apple.com') or host.endswith('.notify.windows.com'))

def subscribe(a,dev,d):
    sub=d.get('subscription',{}); url=sub.get('endpoint',''); keys=sub.get('keys',{})
    if len(url)>2500 or not endpoint_ok(url) or not all(isinstance(keys.get(k),str) and 10<len(keys[k])<200 for k in ('auth','p256dh')): raise ValueError('Nepodporovaný Web Push endpoint.')
    with a.db() as c: c.execute('insert or replace into push_devices values(?,?,?,null)',(dev['id'],json.dumps(sub),time.time()))

def deliver(a,sub,msg):
    from pywebpush import webpush
    with a.db() as c: key=a.get(c,'vapid')['private']
    webpush(subscription_info=sub,data=json.dumps(msg,ensure_ascii=False),vapid_private_key=key,vapid_claims={'sub':os.environ.get('VAPID_SUBJECT','https://example.org')},ttl=900,timeout=12)

def push_worker(a):
    while True:
        try:
            with a.db() as c:
                devices=[dict(r) for r in c.execute('select p.* from push_devices p join devices d on p.device=d.id where d.expires>?',(time.time(),))]; notes=a.get(c,'notification_log',[]); ui_lang=a.get(c,'ui_lang','cs')
            for d in devices:
                pending=[n for n in notes if n['time']>d['cursor'] and n['time']>time.time()-900]
                for n in sorted(pending,key=lambda n:n['time']):
                    try:
                        deliver(a,json.loads(d['subscription']),{'title':'VERSE · '+('Radar' if n.get('kind')=='radar' else ('Refining' if ui_lang=='en' else 'Rafinace') if n.get('kind')=='refinery' else 'LIVE'),'body':(i18n.translate_text(n['text']) if ui_lang=='en' else n['text'])[:250],'tag':n['id'],'url':'/refinery/' if n.get('kind')=='refinery' else '/trading/?page=radar'})
                        with a.db() as c: c.execute('update push_devices set cursor=?,error=null where device=?',(n['time'],d['device']))
                    except Exception as e:
                        status=getattr(getattr(e,'response',None),'status_code',None)
                        with a.db() as c:
                            if status in (404,410): c.execute('delete from push_devices where device=?',(d['device'],))
                            else: c.execute('update push_devices set error=? where device=?',('Doručení selhalo'+(' HTTP '+str(status) if status else ''),d['device']))
                        break
        except Exception as e: print('VERSE push worker:',type(e).__name__,flush=True)
        time.sleep(20)

def radar_scan(a):
    with a.db() as c:
        a.intelligence.capture(a,c); s=a.settings(c); rows=a.market(c); h=a.history(c); now=time.time(); scope=json.dumps(['intel-176',a.intelligence.active_version(c,rows),s['season'],s['ship'],s.get('cargo_mode','single'),s['systems'],s['cross'],s['budget'],s['reserve'],int(max(0,min(s['budget'],(s['balance'] or 0)-s['reserve']))//50000)],sort_keys=True)
        records=[]
        for r in rows:
            for side,qfield in [('buy','stock'),('sell','demand')]:
                ts=r.get(side+'_ts',r.get('ts',0)); price=r.get(side,0); quantity=r.get(qfield); source=r.get(side+'_source','UEX')
                if ts and ts>now-30*86400 and price>0:
                    key=digest(json.dumps([r['cid'],r['tid'],side,ts,price,quantity,source])); records.append((key,ts,r['cid'],r['tid'],side,price,quantity,source))
        c.executemany('insert or ignore into market_observations values(?,?,?,?,?,?,?,?)',records); c.execute('delete from market_observations where observed<?',(now-30*86400,))
        routes=a.routes(c,s,rows,h,limit=250, radar=True); safe=[r for r in routes if a.intelligence.radar_eligible(r)]
        safe=[r for r in safe if r.get('intel',{}).get('stress_profit',r['profit'])>0]
        value=lambda r:r.get('intel',{}).get('stress_profit',r['profit'])
        safe.sort(key=value,reverse=True)
        # Avoid counting many sell variants of the same cargo as independent normal routes.
        unique=list({a.intelligence.radar_key(r):r for r in reversed(safe)}.values()); unique.sort(key=value,reverse=True)
        status={'scope':scope,'time':now,'candidates':len(unique),'enabled':True,'baseline':None,'history':False}
        if len(unique)<3: a.put(c,'radar_status',status); return
        peak=unique[0]; current=statistics.median(value(r) for r in unique[1:]); past=[r[0] for r in c.execute('select baseline from radar_samples where scope=? and ts>? order by ts desc limit 400',(scope,now-7*86400))]
        historical=len(past)>=12; baseline=max(current,statistics.median(past)) if historical else current
        # Only new observed input creates a new history point, not repeated downloads.
        signature=digest(json.dumps([scope,[(a.intelligence.radar_signature(r),value(r)) for r in unique[:30]]],sort_keys=True))
        c.execute('insert or ignore into radar_samples values(?,?,?,?,?)',(now,signature,current,value(peak),scope)); c.execute('delete from radar_samples where ts<?',(now-30*86400,))
        status.update(baseline=baseline,history=historical,peak=value(peak),samples=len(past)); a.put(c,'radar_status',status)
        factor=value(peak)/max(1,baseline); setting=a.get(c,'radar_config',{})
        if not setting.get('enabled',True) or factor<setting.get('factor',1.8) or value(peak)-baseline<max(10000,baseline*.4):return
        key=f"{s['season']}:{s['ship']}:{peak.get('mix_id') or str(peak['origin']['cid'])+':'+str(peak['origin']['tid'])+':'+str(peak['dest']['tid'])}"; seen=a.get(c,'radar_seen',{}); last=seen.get(key,{})
        if last and now-last['time']<21600 and value(peak)<last['profit']*1.25:return
        if last and now-last['time']<86400 and value(peak)==last['profit']:return
        event={'id':secrets.token_hex(12),'time':now,'kind':'radar','text':f"{' + '.join(l['origin']['commodity'] for l in peak.get('lines') or [peak])} · {peak['origin']['terminal']} → {peak['dest']['terminal']} · stresový scénář +{value(peak):,.0f} aUEC ({factor:.1f}× běžný scénář). Ověř ve hře.",'route':peak,'baseline':baseline,'factor':factor,'historical':historical,'scope':scope,'game_version':a.intelligence.active_version(c,rows)}
        seen={k:v for k,v in seen.items() if v['time']>now-7*86400}; seen[key]={'time':now,'profit':value(peak)}; a.put(c,'radar_seen',seen)
        c.execute('insert into radar_events values(?,?,?)',(event['id'],now,json.dumps(event,ensure_ascii=False))); c.execute('delete from radar_events where ts<?',(now-30*86400,)); a.put(c,'notices',(a.get(c,'notices',[])+[event])[-100:]); log_notes(a,c,[event])

def log_notes(a,c,notes):
    log=a.get(c,'notification_log',[]); ids={n['id'] for n in log}; a.put(c,'notification_log',(log+[n for n in notes if n['id'] not in ids])[-300:])

def radar_worker(a):
    while True:
        try: radar_scan(a)
        except Exception as e:
            with a.db() as c: a.put(c,'radar_status',{'time':time.time(),'error':type(e).__name__})
        time.sleep(60)

def radar_info(a,c):
    status=a.get(c,'radar_status',{}); scope=status.get('scope'); samples=c.execute('select ts,baseline,peak from radar_samples where scope=? order by ts desc limit 80',(scope,)) if scope else c.execute('select ts,baseline,peak from radar_samples order by ts desc limit 80')
    events=[json.loads(r[0]) for r in c.execute('select payload from radar_events order by ts desc limit 100')]
    if scope: events=[e for e in events if e.get('scope')==scope][:30]
    return {'status':status,'config':a.get(c,'radar_config',{'enabled':True,'factor':1.8}),'events':events,'samples':[dict(r) for r in samples][::-1]}

class BioParser(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.stack=[]; self.bio=[]; self.fields={}
    def handle_starttag(self,tag,attrs):
        x=dict(attrs); classes=set(x.get('class','').split()); parent=self.stack[-1][1] if self.stack else None; field='bio' if 'bio' in classes and 'entry' in classes else 'record' if 'citizen-record' in classes else 'org' if 'main-org' in classes else parent
        if tag=='img' and parent!='bio' and not self.fields.get('avatar') and self.stack and any('thumb' in z[2] for z in self.stack): self.fields['avatar']=x.get('src')
        if tag not in ('img','meta','link','input','br','hr','source','area','wbr'): self.stack.append((tag,field,classes))
    def handle_endtag(self,tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag: del self.stack[i:]; break
    def handle_data(self,data):
        field=self.stack[-1][1] if self.stack else None
        if field=='bio':self.bio.append(data)
        if field in ('record','org'): self.fields[field]=self.fields.get(field,'')+' '+data.strip()

def rsi_verify(a):
    with a.db() as c: ch=a.get(c,'rsi_challenge',{})
    if not ch or ch['expires']<time.time():raise ValueError('Nejdřív vygeneruj platný kód.')
    url='https://robertsspaceindustries.com/citizens/'+urllib.parse.quote(ch['handle'],safe=''); req=urllib.request.Request(url,headers={'User-Agent':'VERSE personal profile verification'})
    try:
        with urllib.request.urlopen(req,timeout=12) as res:
            if urllib.parse.urlsplit(res.geturl()).hostname not in ('robertsspaceindustries.com','www.robertsspaceindustries.com'):raise ValueError('Nečekané přesměrování RSI.')
            parser=BioParser(); parser.feed(res.read(2_000_000).decode('utf-8','replace'))
    except Exception:raise ValueError('RSI profil se nepodařilo načíst. Zkus později.') from None
    if ch['code'] not in ' '.join(parser.bio):raise ValueError('Ověřovací kód nebyl nalezen v Short Bio. Profil musí být veřejný.')
    with a.db() as c:
        if a.get(c,'rsi_challenge')!=ch:raise ValueError('Kód byl mezitím změněn.')
        a.put(c,'rsi',{'handle':ch['handle'],'verified':time.time(),'url':url,'record':parser.fields.get('record','').strip(),'organization':parser.fields.get('org','').strip()[:250],'avatar':urllib.parse.urljoin(url,parser.fields.get('avatar') or '') if parser.fields.get('avatar') and image_host(urllib.parse.urljoin(url,parser.fields['avatar'])) else None}); a.put(c,'rsi_challenge',{})

# Ship art: trusted public hosts only, no credentials forwarded. Cache validated raster images.
IMAGE_LOCK=threading.Lock(); IMAGE_FAIL={}
def image_host(url):
    p=urllib.parse.urlsplit(url); host=p.hostname or ''
    return p.scheme=='https' and p.port in (None,443) and not p.username and not p.password and any(host==d or host.endswith('.'+d) for d in ('uexcorp.space','uexcorp.uk','robertsspaceindustries.com','starcitizen.tools','star-citizen.wiki','starcitizen.wiki','cloudimperiumgames.com'))
class ImageRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not image_host(newurl):raise ValueError('Image host not allowed')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def image_open(url,limit):
    if not image_host(url):raise ValueError('Image host not allowed')
    req=urllib.request.Request(url,headers={'User-Agent':'VERSE-TRADE/1.2.0 (personal app; image cache)'})
    with urllib.request.build_opener(ImageRedirect()).open(req,timeout=5) as res:
        data=res.read(limit+1)
        if len(data)>limit:raise ValueError('Image too large')
        return data

def wiki_photo(name):
    # Use exact title candidates, no fuzzy matching that could show the wrong ship.
    candidates=[name]
    for prefix in ('MISC ','RSI ','AEGIS ','ANVIL ','ARGO ','DRAKE ','CRUSADER ','ORIGIN ','CO ','CNOU ','MIRAI ','TUMBRIL ','BANU ','ESPERIA '):
        if name.upper().startswith(prefix):candidates.append(name[len(prefix):]);break
    query=urllib.parse.urlencode({'action':'query','format':'json','prop':'pageimages','pithumbsize':480,'redirects':1,'titles':'|'.join(candidates)})
    result=json.loads(image_open('https://starcitizen.tools/api.php?'+query,500_000))
    for v in result.get('query',{}).get('pages',{}).values():
        url=v.get('thumbnail',{}).get('source')
        if url and image_host(url):return url
    return None

def ship_image(a,ident):
    from io import BytesIO
    from PIL import Image
    with a.db() as c: v=next((x for x in a.get(c,'catalog',[]) if x['id']==ident),None)
    if not v:return None
    folder=a.DATA/'ship-images'; folder.mkdir(exist_ok=True); path=folder/(str(ident)+'.jpg')
    if path.exists():return path.read_bytes()
    if IMAGE_FAIL.get(ident,0)>time.time()-3600:return None
    # Limit concurrent outbound work, but don't block the entire application.
    if not IMAGE_LOCK.acquire(timeout=10):return None
    try:
        if path.exists():return path.read_bytes()
        for source in (lambda:v.get('photo'),lambda:wiki_photo(v['name'])):
            try:
                url=source()
                if not url:continue
                raw=image_open(url,5_000_000); im=Image.open(BytesIO(raw)); im.load(); im.thumbnail((640,400)); out=BytesIO(); im.convert('RGB').save(out,'JPEG',quality=86); data=out.getvalue(); path.write_bytes(data); return data
            except Exception:continue
        IMAGE_FAIL[ident]=time.time();return None
    finally:IMAGE_LOCK.release()
