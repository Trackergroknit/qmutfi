# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Offline DOM/render test with real backend fixture snapshots; no browser network."""
import tempfile,os,time,json
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected
 app.init();connected.install(app)
 def row(cid,tid,place,buy=0,sell=0,system='Stanton',commodity='Copper',planet='Hurston'):
  return dict(cid=cid,tid=tid,commodity=commodity,terminal=place+' - Admin (Buy/Sell)',place=place,planet=planet,system=system,auto=True,dock=True,buy=buy,sell=sell,stock=5000,demand=5000,ts=time.time()-540,location='station:'+str(tid))
 rows=[row(1,1,'HDMS-Hahn',100),row(1,2,'Everus Harbor',sell=200),row(1,3,'Lorville',sell=180),row(1,4,'Ruin Station',sell=300,system='Pyro',planet=None)]
 for cid,commodity,buy,sell,orig,dest in [(2,'Chlorine',200,480,'Seraphim Station','Terra Gateway'),(3,'Gold',8000,9600,'ARC-L3 Modern Express Station','New Babbage'),(4,'Argon',100,340,'Pyro Gateway','Seraphim Station'),(5,'Titanium',200,560,'HDMS-Edmond','Port Tressler')]:
  rows.extend([row(cid,cid*10,orig,buy,commodity=commodity),row(cid,cid*10+1,dest,sell=sell,commodity=commodity)])
 app.action({'action':'settings','settings':{'balance':4126980,'budget':4000000,'ship':'MISC Starfarer'}})
 with app.db() as c:
  app.put(c,'market',rows);app.put(c,'last_terminal',rows[1]);app.put(c,'distances',{'2:1':{'distance':2,'time':time.time()},'1:2':{'distance':10,'time':time.time()}});app.put(c,'sync',{'time':time.time()})
 def state():
  x=app.state()
  with app.db() as c:x.update(revision=app.revision(c),radar=connected.radar_info(app,c),market_revision=[app.get(c,'sync',{}).get('time'),None,None,None])
  return x
 rows[0]['stock']=2345;rows[1]['demand']=6789
 with app.db() as c:app.put(c,'market',rows)
 initial=state();rows[1]['sell']=210;rows[1]['demand']=4321
 with app.db() as c:app.put(c,'market',rows);app.put(c,'sync',{'time':time.time()+1})
 updated=state(); updated['routes']=list(reversed(updated['routes']))
 def a(action,**extra):return app.action({'action':action,**extra})
 a('session_start',terminal=2);a('start',cid=1,origin=1,dest=2);active=state();a('next');buying=state();a('next',qty=100,price=100,fee=0);a('next');a('next');a('next',qty=100,price=210,fee=0);a('next');z=state();a('mission_check',history_id=z['pending_check']['history_id'],balance=z['settings']['balance'],extras=[],free=[],accept_other=True);a('session_close',balance=state()['settings']['balance'],mode='none',full=False);closed=state()
 html=Path('index.html').read_text();mock='''<script>window.mockState=MOCK;window.fetch=async (url,opts)=>{if(url==='/api/state')return new Response(JSON.stringify(window.mockState));if(url==='/api/live')return new Response(JSON.stringify({notices:mockState.notices,report_sync:mockState.report_sync,revision:mockState.revision,market_revision:mockState.market_revision}));if(url==='/api/account')return new Response(JSON.stringify({devices:[],current:'',push:{}}));return new Response('{}',{status:400})};</script>'''.replace('MOCK',json.dumps(initial,ensure_ascii=False).replace('</','<\\/'))
 html=html.replace('<script>',mock+'<script>',1)
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);pc=browser.new_page(viewport={'width':1600,'height':1000},accept_downloads=True);errors=[];pc.on('pageerror',lambda e:errors.append(str(e)));pc.set_content(html,wait_until='domcontentloaded');pc.get_by_text('Řídicí centrum',exact=True).wait_for(timeout=6000);assert pc.locator('.reportage').count()>=4
  if os.getenv('VERSE_TEST_SCREENSHOTS'):pc.screenshot(path='/tmp/verse121-desktop.png',full_page=True)
  pc.get_by_role('button',name='Obchodní trasy',exact=True).click();pc.locator('.routecard').first.wait_for();
  if os.getenv('VERSE_TEST_SCREENSHOTS'):pc.screenshot(path='/tmp/verse140-routes.png',full_page=True)
  pc.evaluate("window.testCard=document.querySelector('.routecard');window.testDetail=testCard.querySelector('details');testDetail.open=true")
  q=pc.locator('[data-route="1:1:2"] .routequantity');assert q.count()==2;assert '2 345 SCU' in q.nth(0).inner_text().replace('\u202f','\u00a0');assert '6 789 SCU' in q.nth(1).inner_text().replace('\u202f','\u00a0');assert 'Neznámé' in pc.evaluate("routeQuantity({demand:null},'sell')")
  pc.evaluate('(x)=>window.mockState=x',updated);pc.evaluate('pollLive()');assert pc.evaluate('window.testCard.isConnected && window.testDetail.open && window.testCard === document.querySelector(`[data-route="${window.testCard.dataset.route}"]`)');assert pc.evaluate('Array.from(document.querySelectorAll(".routegrid .routecard")).map(x=>x.dataset.route)')==[f"{r['origin']['cid']}:{r['origin']['tid']}:{r['dest']['tid']}" for r in updated['routes']];assert '210' in pc.evaluate('JSON.stringify(S.market)');assert '4 321 SCU' in q.nth(1).inner_text().replace('\u202f','\u00a0')
  pc.evaluate('openSession()');pc.locator('#sessionSearch').fill('Everus');pc.locator('#sessionLocations button').first.click();assert pc.locator('#sessionConfirm').is_enabled();pc.locator('#sessionLocation').evaluate('d=>d.close()')
  pc.evaluate('(x)=>window.mockState=x',closed);pc.evaluate('load()');pc.get_by_role('button',name='Letové relace',exact=True).click();pc.get_by_role('button',name='Flight Report',exact=True).first.click();pc.wait_for_selector('#reportCanvas');assert pc.locator('#reportCanvas').evaluate('e=>e.width')==3840
  if os.getenv('VERSE_TEST_SCREENSHOTS'):pc.screenshot(path='/tmp/verse121-report.png',full_page=True)
  # Verify canvas raster bytes, including dimensions, independent of OS download dialog.
  import base64,io
  data=pc.locator('#reportCanvas').evaluate('e=>e.toDataURL("image/png")');im=Image.open(io.BytesIO(base64.b64decode(data.split(',')[1])));assert im.size==(3840,2160) and im.format=='PNG'
  if os.getenv('VERSE_TEST_SCREENSHOTS'):im.thumbnail((1600,900));im.save('/tmp/verse121-flight-preview.png')
  phone=browser.new_page(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,device_scale_factor=2);phone.on('pageerror',lambda e:errors.append(str(e)));phone.set_content(html,wait_until='domcontentloaded');phone.get_by_text('Čekám na misi').wait_for(timeout=6000);phone.get_by_role('button',name='Obchody',exact=True).click();phone.locator('.routecard').first.wait_for();assert phone.evaluate('document.documentElement.scrollWidth <= innerWidth+1');phone.get_by_role('button',name='Mise',exact=True).click();phone.evaluate('(x)=>window.mockState=x',active);phone.evaluate('pollLive()');phone.wait_for_selector('.destination');assert phone.locator('#nav button').count()==4
  if os.getenv('VERSE_TEST_SCREENSHOTS'):phone.screenshot(path='/tmp/verse121-mobile.png',full_page=True)
  phone.evaluate('(x)=>window.mockState=x',buying);phone.evaluate('pollLive()');phone.wait_for_selector('#qty');assert phone.evaluate('document.documentElement.scrollWidth <= innerWidth+1');phone.get_by_role('button',name='Oznámení',exact=True).click();phone.get_by_role('button',name='Nastavení',exact=True).click();phone.get_by_text('Přihlášená zařízení').wait_for(timeout=6000)
  # Reproduce production-sized results on a small mobile viewport, without
  # pretending Chromium is physical iOS WebKit. All routes remain accessible.
  import copy
  large=copy.deepcopy(initial);base=next(r for r in initial['routes'] if not r.get('mixed'))
  large['routes']=[]
  for i in range(102):
   r=copy.deepcopy(base);r['dest']['tid']=10000+i;large['routes'].append(r)
  phone.evaluate('(x)=>window.mockState=x',large);phone.evaluate('load()');phone.get_by_role('button',name='Obchody',exact=True).click()
  assert phone.locator('.routegrid .routecard').count()==10
  assert phone.locator('#routePageTop').inner_text().find('1–10 / 102')>=0
  assert phone.evaluate("getComputedStyle(document.querySelector('main')).animationName")=='none'
  assert phone.evaluate("getComputedStyle(document.querySelector('.routecard')).animationName")=='none'
  assert phone.evaluate("getComputedStyle(document.querySelector('header')).backdropFilter")=='none'
  observed=[]
  for page in range(11):
   observed.extend(phone.locator('.routegrid .routecard').evaluate_all('els=>els.map(e=>e.dataset.route)'))
   assert phone.locator('.routegrid .routecard').count()<=10
   if page<10:phone.locator('#routePageTop button').last.click()
  assert len(observed)==len(set(observed))==102
  assert phone.locator('#routePageTop button').last.is_disabled()
  assert phone.locator('.routegrid .routecard').count()==2
  phone.locator('#routePageTop button').first.click();assert phone.locator('.routegrid .routecard').count()==10
  smaller=copy.deepcopy(large);smaller['routes']=smaller['routes'][:12];smaller['market_revision']=['mobile-test']
  phone.evaluate('(x)=>window.mockState=x',smaller);phone.evaluate('pollLive()');assert phone.locator('.routegrid .routecard').count()==2
  assert 'Strana 2/2' in phone.locator('#routePageTop').inner_text()
  pc.evaluate('(x)=>window.mockState=x',large);pc.evaluate('load()');pc.get_by_role('button',name='Obchodní trasy',exact=True).click();assert pc.locator('.routegrid .routecard').count()==102
  assert pc.locator('.route-pager').count()==0
  print('OK: 102 routes accessible on mobile with max 10 rendered, live shrink clamps page, desktop keeps all 102')
  assert not errors,errors
  browser.close()
 print('OK: offline Chromium, desktop/mobile layouts, route DOM preserved, expanded details retained, location picker, report 4K PNG raster, mobile mission/notifications/account, no JS exceptions')
