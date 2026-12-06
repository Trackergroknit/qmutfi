# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Phone entry, active trade controls, notices and shared operations; offline fixture."""
import os,tempfile,time,json
from pathlib import Path
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected,connect_api,core
 app.init();connected.install(app);connect_api.install(app);core.install(app)
 app.action({'action':'settings','settings':{'balance':1000000}});core.action(app,{'action':'fleet_add','name':'Drake Vulture','capacity':12})
 origin={'cid':1,'tid':1,'commodity':'Copper','terminal':'Seraphim Admin','place':'Seraphim Station','system':'Stanton','buy':100,'sell':0,'stock':200,'demand':0,'ts':time.time(),'auto':True,'dock':True}
 dest={**origin,'tid':2,'terminal':'Port Tressler','place':'Port Tressler','buy':0,'sell':200,'stock':0,'demand':150}
 with app.db() as c:app.put(c,'market',[origin,dest])
 def trade_state():
  x=app.state()
  with app.db() as c:x.update(revision=app.revision(c),radar=connected.radar_info(app,c),market_revision=[app.get(c,'sync',{}).get('time'),None,None,None])
  return x
 def bridge(url,body=None):
  if url=='/api/state':data=trade_state()
  elif url=='/api/core':data=core.state(app)
  elif url=='/api/live':
   x=trade_state();data={k:x[k] for k in ('notices','report_sync','revision','market_revision')}
  elif url=='/api/action':data=app.action(json.loads(body)) or {}
  elif url=='/api/core/action':data=core.action(app,json.loads(body)) or {}
  else:return {'data':{},'status':404}
  return {'data':data,'status':200}
 mock="<script>window.fetch=async (url,opts)=>{let r=await mockApi(url,opts?.body);return new Response(JSON.stringify(r.data),{status:r.status})};</script>"
 import re
 def core_html(mode):
  h=Path('core.html').read_text();css=Path('core.css').read_text();js=Path('core.js').read_text().replace("location.pathname.split('/')[1]||''",json.dumps(mode))
  h=re.sub(r'<script>if\(matchMedia.*?</script>','<script>if(matchMedia("(max-width:800px)").matches)document.documentElement.classList.add("mission-companion")</script>',h,count=1)
  return h.replace('<link rel="stylesheet" href="/core.css">','<style>'+css+'</style>').replace('<script src="/core.js" defer></script>',mock+'<script>'+js+'</script>')
 def trade_html(requested=''):
  return Path('index.html').read_text().replace('<script>',mock+'<script>',1).replace("new URLSearchParams(location.search).get('page')",json.dumps(requested))
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);errors=[]
  def screen(view,html):
   p=b.new_page(viewport=view,is_mobile=view['width']==390,has_touch=view['width']==390);p.on('pageerror',lambda e:errors.append(str(e)));p.expose_function('mockApi',bridge);p.set_content(html,wait_until='domcontentloaded');return p
  pc=screen({'width':1440,'height':900},core_html(''));pc.get_by_text('Vítej zpět, Hondrazi.').wait_for(timeout=7000);assert pc.locator('.activity').count()==4
  pc=screen({'width':1440,'height':900},trade_html('routes'));pc.get_by_role('button',name='Obchodní trasy',exact=True).wait_for(timeout=7000);assert pc.locator('nav').get_by_text('Finance',exact=True).count()==1
  phone=screen({'width':390,'height':844},trade_html('mission'));phone.get_by_text('Čekám na misi').wait_for(timeout=7000);assert 'Obchody' not in phone.locator('nav').inner_text();assert 'Nastavení' not in phone.locator('nav').inner_text();assert phone.locator('.routecard').count()==0
  app.action({'action':'start','cid':1,'origin':1,'dest':2});phone.get_by_role('button',name='⚠ Nastal problém').wait_for(timeout=15000);assert phone.get_by_text('Copper ·',exact=False).count()>0;phone.get_by_role('button',name='⚠ Nastal problém').click();phone.get_by_text('Automatika pozastavena',exact=False).first.wait_for(timeout=7000)
  phone.locator('nav').get_by_role('button',name='Oznámení').click();phone.get_by_role('button',name='Povolit push').wait_for(timeout=7000)
  phone=screen({'width':390,'height':844},trade_html('routes'));phone.get_by_role('button',name='⚠ Nastal problém').wait_for(timeout=7000);assert phone.locator('.routecard').count()==0
  core.action(app,{'action':'operation','name':'Wreck','mode':'salvage','ship':'Drake Vulture','cost':10000});phone=screen({'width':390,'height':844},core_html('missions'));phone.get_by_text('Wreck',exact=True).wait_for(timeout=7000);assert phone.locator('#mobile').get_by_text('Aktivity',exact=True).count()==0;phone.get_by_role('button',name='Průběh').click();phone.locator('dialog[open]').wait_for(timeout=7000);phone.locator('dialog').get_by_role('button',name='Zavřít').click()
  assert not errors,errors
  b.close();print('Mission companion desktop/mobile DOM, live trade, repair, push controls, operation: OK')
