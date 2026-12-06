# free signals: https://194-242-56-10.sslip.io/m/gh
"""Owner-only signed release upload; clients independently verify pinned RSA signatures."""
import base64,hashlib,io,json,os,re,tempfile,zipfile,xml.etree.ElementTree as ET
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding,rsa
LIMIT=30_000_000
FILES={'manifest.json','manifest.sig','VERSE-Connect.exe','public.xml'}
def validate(raw):
    if len(raw)>LIMIT:raise ValueError('Balíček je příliš velký.')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            entries=z.infolist()
            if len(entries)!=4 or {x.filename for x in entries}!=FILES or any(x.file_size>LIMIT or x.flag_bits&1 for x in entries):raise ValueError('Neplatná struktura ZIP.')
            if sum(x.file_size for x in entries)>LIMIT or any(x.file_size>20000 for x in entries if x.filename!='VERSE-Connect.exe'):raise ValueError('Neplatná velikost ZIP.')
            files={x.filename:z.read(x) for x in entries}
        m=json.loads(files['manifest.json']);exe=files['VERSE-Connect.exe'];root=ET.fromstring(files['public.xml'])
        if set(x.tag for x in root)!= {'Modulus','Exponent'} or root.tag!='RSAKeyValue':raise ValueError('Pouze veřejný klíč.')
        n=int.from_bytes(base64.b64decode(root.findtext('Modulus'),validate=True),'big');e=int.from_bytes(base64.b64decode(root.findtext('Exponent'),validate=True),'big')
        if n.bit_length()<2048 or n.bit_length()>4096 or e!=65537:raise ValueError('Neplatný veřejný klíč.')
        if not re.fullmatch(r'\d{1,6}\.\d{1,6}\.\d{1,6}',m['version']) or m['file']!='VERSE-Connect.exe' or m['size']!=len(exe) or not exe.startswith(b'MZ') or m['sha256']!=hashlib.sha256(exe).hexdigest():raise ValueError('Neplatný manifest nebo EXE.')
        if not isinstance(m.get('notes',''),str) or len(m.get('notes',''))>4000:raise ValueError('Neplatné poznámky.')
        rsa.RSAPublicNumbers(e,n).public_key().verify(base64.b64decode(files['manifest.sig'].strip(),validate=True),files['manifest.json'],padding.PKCS1v15(),hashes.SHA256())
        return m,files,hashlib.sha256(n.to_bytes((n.bit_length()+7)//8,'big')).hexdigest()
    except Exception as ex:
        raise ValueError('Neplatný nebo nepodepsaný aktualizační balíček.') from ex

def current(a):
    p=a.DATA/'connect-updates'/'release.zip'
    if not p.is_file():return None
    try:return validate(p.read_bytes())
    except ValueError:return None

def metadata(a):
    x=current(a)
    return {'release':x[0] if x else None,'fingerprint':x[2] if x else None}

def publish(a,raw):
    m,_,fp=validate(raw)
    with a.LOCK:
        old=current(a)
        if old and old[2]!=fp:raise ValueError('Klíč se liší od publikovaného klíče.')
        if old and tuple(map(int,m['version'].split('.')))<=tuple(map(int,old[0]['version'].split('.'))):raise ValueError('Verze musí být novější.')
        folder=a.DATA/'connect-updates';folder.mkdir(exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=folder)
        try:
            with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
            os.replace(tmp,folder/'release.zip')
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    return {'ok':True,'release':m}

def get_file(a,name):
    p=a.DATA/'connect-updates'/'release.zip'
    if p.is_file():
        try:
            with zipfile.ZipFile(p) as z:return z.read(name)
        except (KeyError,zipfile.BadZipFile,OSError):return None
    return None
