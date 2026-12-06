# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Download fixed public artwork into persistent local cache, never block UI."""
import io,time,urllib.request,urllib.parse,os
from PIL import Image,ImageOps
SOURCES={
 'trading':['https://robertsspaceindustries.com/i/89a02d07d7c44dfcf6d22345e2e60258bda29739/ADdPNihJzmPbNuTnFsH1DqUeqBRpXdSXVVtgJTyDDgscGKrzJuoFjResk7WGA5zYC839Vta7SyMZqgrTEw5JUSXqQ/star-citizen-misc-hull-b-jumpgate.jpg'],
 'salvage':['https://enlistcitizen.com/uploads/StarCitizen/Reclaimer-scaled-1280x620.jpg','https://starlti.com/cdn/shop/articles/Reclaimer-Ext-Claw.png?v=1727322488&width=3840'],
 'mining':['https://robertsspaceindustries.com/i/d896e21fddf9a27cc33e883bee472a1f3896f00f/resize%283641%2C2048%2Ccover%2CADdPNihJzmPbNuTnFsH1DqUeqBRpXdSXVVtgJTyDDgscGKrzJuoFjReskCfiZuwKY3WQYfwBuZnUGKrSX9RGJw2VC%29/source.webp'],
 'refueling':['https://starcitizen-ships.com/_astro/88.DjSf1a2p.jpg']}
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None

def fetch(a):
 folder=a.DATA/'artwork';folder.mkdir(exist_ok=True)
 for mode,urls in SOURCES.items():
  path=folder/(mode+'.webp')
  if path.is_file():continue
  for url in urls:
   try:
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (VERSE private artwork)','Accept':'image/*'});opener=urllib.request.build_opener(NoRedirect())
    with opener.open(req,timeout=12) as res:raw=res.read(12_000_001)
    if len(raw)>12_000_000:continue
    with Image.open(io.BytesIO(raw)) as im:
     if im.width*im.height>30_000_000 or im.width<400:continue
     im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1920,1080));tmp=path.with_suffix('.tmp');im.save(tmp,'WEBP',quality=84);os.replace(tmp,path)
    break
   except Exception as e:print('VERSE artwork:',mode,type(e).__name__,flush=True)

def worker(a):
 while True:
  try:fetch(a)
  except Exception as e:print('VERSE artwork:',type(e).__name__,flush=True)
  time.sleep(3600*24)
