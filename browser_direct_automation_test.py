"""Focus regression: a mobile purchase/sale form must disappear even with active input.
Run with Python Playwright and /usr/bin/chromium. Mock HTTP transport, real backend/state and UI.
"""
import os,tempfile,time,json,datetime
from pathlib import Path
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected,connect_api,core
 app.init();connected.install(app);connect_api.install(app);core.install(app)
 token=connect_api.manage(app,{'action':'pair'})['token'];headers={'Authorization':'Bearer '+token}
 app.action({'action':'settings','settings':{'balance':600000}})
 origin={'cid':1,'tid':1,'commodity':'Copper','terminal':'Seraphim Admin','place':'Seraphim Station','system':'Stanton','buy':2000,'sell':0,'stock':512,'demand':0,'ts':time.time(),'auto':True,'dock':True}
 dest={**origin,'tid':2,'terminal':'Baijini Point','place':'Baijini Point','buy':0,'sell':4000,'stock':0,'demand':512}
 with app.db() as c:app.put(c,'market',[origin,dest])
 app.action({'action':'start','cid':1,'origin':1,'dest':2})
 count=0
 def send(kind,code=None,**extra):
  global count
  count+=1;e={'id':f'{count:064x}','kind':kind,'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),**extra}
  if code:e['code']=code
  return connect_api.ingest(app,headers,{'version':'1.2.0','log_ok':True,'game_running':True,'events':[e]})
 def trade_state():
  with app.LOCK:
   x=app.state()
   with app.db() as c:x.update(revision=app.revision(c),mission_revision=app.mission_revision(c),radar=connected.radar_info(app,c),market_revision=[app.get(c,'sync',{}).get('time'),None,None,None])
  return x
 def bridge(url,body=None):
  if url=='/api/state':data=trade_state()
  elif url=='/api/live':
   x=trade_state();data={k:x[k] for k in ('notices','report_sync','revision','mission_revision','market_revision')}
  elif url=='/api/action':
   req=json.loads(body)
   with app.LOCK:
    with app.db() as c:
     if req.get('revision')!=app.revision(c):return {'data':{'error':'Stav se změnil'},'status':409}
    data=app.action(req) or {}
  else:return {'data':{},'status':404}
  return {'data':data,'status':200}
 mock="<script>window.fetch=async (url,opts)=>{let r=await mockApi(url,opts?.body);return new Response(JSON.stringify(r.data),{status:r.status})};</script>"
 html=Path('index.html').read_text().replace('<script>',mock+'<script>',1).replace("new URLSearchParams(location.search).get('page')",'"mission"')
 send('location','RR_CRU_LEO')
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);errors=[]
  def screen(view):
   p=b.new_page(viewport=view,is_mobile=view['width']==390,has_touch=view['width']==390);p.on('pageerror',lambda e:errors.append(str(e)));p.expose_function('mockApi',bridge);p.set_content(html,wait_until='domcontentloaded');return p
  phone=screen({'width':390,'height':844});pc=screen({'width':1440,'height':900})
  for p in (phone,pc):p.locator('#qty').wait_for(timeout=10000)
  phone.locator('#price').fill('2011');phone.locator('#price').focus();assert phone.evaluate('document.activeElement.id')=='price'
  # Market-only refresh must not wipe a draft while editing.
  phone.evaluate('pollLive()');assert phone.locator('#price').input_value()=='2011'
  send('buy_request',resource='a789f57a-e12b-4bcd-8132-e0c03d84fc89',scu=512,amount=1636992,auto=True)
  phone.evaluate('pollLive()');pc.evaluate('pollLive()')
  for p in (phone,pc):
   p.locator('#qty').wait_for(state='detached',timeout=12000);p.get_by_text('Fáze: Přeprava',exact=False).wait_for(timeout=10000);assert p.locator('#price').count()==0
  send('location','RR_ARC_LEO');phone.evaluate('pollLive()');pc.evaluate('pollLive()');phone.locator('#qty').wait_for(timeout=10000);phone.locator('#qty').focus()
  send('sell_request',resource='a789f57a-e12b-4bcd-8132-e0c03d84fc89',scu=512,amount=1954320,auto=True)
  phone.evaluate('pollLive()');pc.evaluate('pollLive()')
  for p in (phone,pc):
   p.get_by_text('Finanční kontrola mise',exact=True).wait_for(timeout=10000);assert p.locator('#qty').count()==0;assert p.locator('#price').count()==0
  assert not errors,errors
  print('Mobile + PC: focused purchase and sale forms removed; draft preserved until actual phase change; financial check shown. OK')
  b.close()
