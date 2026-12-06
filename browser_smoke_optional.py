# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Optional headless Chromium smoke test. Not required on Unraid."""
import tempfile,os,time,threading,io
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
with tempfile.TemporaryDirectory() as d:
 os.environ['DATA_DIR']=d
 import app,connected
 app.init();connected.install(app)
 def row(tid,place,buy=0,sell=0,system='Stanton'):
  return dict(cid=1,tid=tid,commodity='Copper',terminal=place+' - Admin (Buy/Sell)',place=place,planet='Hurston' if system=='Stanton' else None,system=system,auto=True,dock=True,buy=buy,sell=sell,stock=5000,demand=5000,ts=time.time(),location='station:'+str(tid))
 rows=[row(1,'HDMS-Hahn',100),row(2,'Everus Harbor',sell=200),row(3,'Lorville',sell=180),row(4,'Ruin Station',sell=300,system='Pyro')]
 with app.db() as c:
  app.put(c,'market',rows);app.put(c,'catalog',[{'id':1,'name':'MISC Hull B','capacity':512,'company':'MISC','cargo':True,'concept':False,'photo':None}]);app.put(c,'distances',{'2:1':{'distance':2,'time':time.time()},'1:2':{'distance':10,'time':time.time()},'1:4':{'distance':33,'time':time.time()}})
 connected.ship_image=lambda *a:None
 app.action({'action':'settings','settings':{'balance':1000000}})
 server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);threading.Thread(target=server.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(server.server_port)
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);desk=browser.new_context(viewport={'width':1600,'height':1000},accept_downloads=True);pc=desk.new_page();errors=[];pc.on('pageerror',lambda e:errors.append(str(e)));pc.goto(base);pc.wait_for_url('**/login');pc.locator('#username').fill('Hondraz');pc.locator('#password').fill('StrongPassword123');pc.locator('#confirm').fill('StrongPassword123');pc.locator('#token').fill(Path(d,'setup-token.txt').read_text());pc.locator('#submit').click();pc.wait_for_url(base+'/');pc.get_by_text('Řídicí centrum',exact=True).wait_for();assert pc.locator('.reportage').count()>=4
  if os.getenv('VERSE_TEST_SCREENSHOTS'):pc.screenshot(path='/tmp/verse121-desktop.png',full_page=True)
  pc.get_by_role('button',name='Obchodní trasy',exact=True).click();pc.locator('.routecard').first.wait_for();pc.evaluate("window.testCard=document.querySelector('.routecard');window.testDetail=testCard.querySelector('details');testDetail.open=true")
  # Simulate live market update; route card and expanded details must survive.
  rows[1]['sell']=210
  with app.db() as c:app.put(c,'market',rows);app.put(c,'sync',{'time':time.time()})
  pc.evaluate('pollLive()');assert pc.evaluate('window.testCard.isConnected && window.testDetail.open && window.testCard === document.querySelector(`[data-route="${window.testCard.dataset.route}"]`)');assert '210' in pc.evaluate('JSON.stringify(S.market)')
  pc.get_by_role('button',name='Zahájit obchod').first.click();pc.locator('#sessionLocation').wait_for();pc.locator('#sessionSearch').fill('Everus');pc.locator('#sessionLocations button').first.click();pc.locator('#sessionConfirm').click();pc.wait_for_selector('.destination');assert 'HDMS-Hahn' in pc.locator('.destination').inner_text()
  mobile=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True,device_scale_factor=3);phone=mobile.new_page();phone.on('pageerror',lambda e:errors.append(str(e)));phone.goto(base);phone.wait_for_url('**/login');phone.locator('#username').fill('Hondraz');phone.locator('#password').fill('StrongPassword123');phone.locator('#submit').click();phone.wait_for_url(base+'/');phone.wait_for_selector('.destination');assert phone.locator('#nav button').count()==4;assert phone.locator('#nav').get_by_text('Obchody',exact=True).count()==1
  if os.getenv('VERSE_TEST_SCREENSHOTS'):phone.screenshot(path='/tmp/verse121-mobile.png',full_page=True)
  phone.get_by_role('button',name='Přistál jsem',exact=True).click();phone.wait_for_selector('#qty');phone.locator('#qty').fill('100');phone.get_by_role('button',name='Nakoupeno',exact=True).click();phone.get_by_role('button',name='Naloženo – letím',exact=True).wait_for();pc.get_by_role('button',name='Naloženo – letím',exact=True).wait_for(timeout=15000);assert phone.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
  # Mobile notifications/settings, no desktop navigation.
  phone.get_by_role('button',name='Oznámení',exact=True).click();phone.get_by_role('heading',name='Oznámení',exact=True).first.wait_for();phone.get_by_role('button',name='Nastavení',exact=True).click();phone.get_by_text('Přihlášená zařízení').wait_for();phone.get_by_role('button',name='Mise',exact=True).click();phone.get_by_role('button',name='Naloženo – letím',exact=True).click();phone.get_by_role('button',name='Přistál jsem',exact=True).click();phone.get_by_role('button',name='Prodáno',exact=True).click();phone.get_by_role('button',name='Vyloženo',exact=True).click();phone.wait_for_selector('#actualcheck');phone.locator('#actualcheck').fill(str(app.state()['settings']['balance']));phone.get_by_role('button',name='Potvrdit dokončení mise',exact=True).click();phone.get_by_text('Čekám na misi').wait_for(timeout=10000)
  pc.evaluate('pollLive()');pc.get_by_role('button',name='Letové relace',exact=True).click();pc.locator('#simplebalance').wait_for();pc.get_by_role('button',name='Ukončit a vytvořit Flight Report',exact=True).click();pc.wait_for_selector('#reportCanvas');assert pc.locator('#reportCanvas').evaluate('e=>e.width')==3840
  if os.getenv('VERSE_TEST_SCREENSHOTS'):pc.screenshot(path='/tmp/verse121-report.png',full_page=True)
  with pc.expect_download() as dl:pc.get_by_role('button',name='Export PNG · 4K',exact=True).click()
  im=Image.open(dl.value.path());assert im.size==(3840,2160) and im.format=='PNG'
  assert not errors,errors
  browser.close()
 server.shutdown()
 print('OK: Chromium desktop & mobile, login, stable route DOM, preserved details, location selector, mission and device sync, mobile companion, report PNG 3840×2160, no JS exceptions')
