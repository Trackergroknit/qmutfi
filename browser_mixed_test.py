# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Offline rendering of mixed route and mission with real backend fixtures."""
import tempfile,os,time,json
from pathlib import Path
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected
 app.init();connected.install(app)
 def action(t,**kw):app.action({'action':t,**kw})
 def row(cid,tid,buy=0,sell=0):return dict(cid=cid,tid=tid,commodity='Test '+str(cid),terminal='Station '+str(tid),place='Station '+str(tid),system='Stanton',auto=True,dock=True,buy=buy,sell=sell,stock=180 if buy else 0,demand=180 if sell else 0,ts=time.time()-60,version='4.10.3',location='station:'+str(tid),sell_status=4,buy_status=4)
 rows=[row(i,1,buy=100) for i in (1,2,3)]+[row(i,2,sell=300) for i in (1,2,3)]+[row(1,3,sell=200),row(2,4,sell=200)]
 action('settings',settings={'balance':1000000,'budget':500000,'reserve':100000,'cargo_mode':'mixed','ship':'MISC Hull B','extra_cargo_minutes':1})
 with app.db() as c:app.put(c,'market',rows);app.put(c,'last_terminal',rows[0]);app.put(c,'sync',{'time':time.time()})
 def state():
  x=app.state()
  with app.db() as c:x.update(revision=app.revision(c),radar=connected.radar_info(app,c),market_revision=[app.get(c,'sync',{}).get('time'),None,None,None])
  return x
 initial=state();r=initial['routes'][0];assert r['mixed'] and len(r['lines'])==3,r['lines']
 action('session_start',terminal=1);action('start',mix_id=r['mix_id']);action('mixed_next');buying=state()
 for i,l in enumerate(buying['mission']['lines']):action('mixed_next',line=i,qty=20,price=100,fee=0,confirmed=True)
 action('mixed_next');selling=state();assert selling['mission']['phase']==4
 action('mixed_redirect',tid=3);action('mixed_next');split=state();assert split['mission']['phase']==4 and split['mission']['dest']['tid']==3 and sum(l['dest']['sell']==0 for l in split['mission']['lines'])==2
 i=next(i for i,l in enumerate(split['mission']['lines']) if l['origin']['cid']==1);action('mixed_next',line=i,qty=20,price=200,fee=0,confirmed=True);action('mixed_store',confirmed=True);z=state();assert len(z['warehouse'])==2 and sum(x['qty'] for x in z['warehouse'])==40 and z['history'][0]['profit']==2000
 html=Path('index.html').read_text();mock='''<script>window.mockState=MOCK;window.fetch=async (url,opts)=>{if(url==='/api/state')return new Response(JSON.stringify(window.mockState));if(url==='/api/live')return new Response(JSON.stringify({notices:mockState.notices,report_sync:mockState.report_sync,revision:mockState.revision,market_revision:mockState.market_revision}));if(url==='/api/account')return new Response(JSON.stringify({devices:[],current:'',push:{}}));return new Response('{}',{status:400})};</script>'''.replace('MOCK',json.dumps(initial,ensure_ascii=False).replace('</','<\\/'));html=html.replace('<script>',mock+'<script>',1)
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);pc=browser.new_page(viewport={'width':1600,'height':1000});errors=[];pc.on('pageerror',lambda e:errors.append(str(e)));pc.set_content(html,wait_until='domcontentloaded');pc.get_by_text('Řídicí centrum',exact=True).wait_for(timeout=6000);pc.get_by_role('button',name='Obchodní trasy',exact=True).click();assert pc.locator('#cargo_mode').input_value()=='mixed';assert pc.locator('[data-route^="mix:"]').count()>=1;assert pc.get_by_text('Stresový zisk / h').count()>=1
  pc.evaluate('(x)=>window.mockState=x',buying);pc.evaluate('load()');pc.evaluate("go('Aktivní mise')");assert pc.locator('#mixq0').count()==1 and pc.locator('#mixq2').count()==1
  mobile=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True);mobile.on('pageerror',lambda e:errors.append(str(e)));mobile.set_content(html,wait_until='domcontentloaded');mobile.get_by_text('Čekám na misi').wait_for(timeout=6000);mobile.evaluate('(x)=>window.mockState=x',selling);mobile.evaluate('load()');mobile.locator('#mixq0').wait_for();assert mobile.get_by_text('PRODEJ A VYLOŽ POSTUPNĚ').count()==1 and mobile.get_by_text('Alternativní a rozdělené výkupy').count()==1
  assert not errors,errors;browser.close()
 print('OK: mixed 3 commodities, alternate partial destination, inventory accounting, desktop/mixed cards, iPhone-sized mission UI, no JS exceptions')
