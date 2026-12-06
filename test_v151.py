# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
import unittest,tempfile,datetime,time,io,zipfile,json,hashlib,base64
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding,rsa
import app,updates,connect_api,core,connected

def make_release(key,version='1.2.1',tamper=False):
    n=key.public_key().public_numbers();b64=lambda v:base64.b64encode(v.to_bytes((v.bit_length()+7)//8,'big')).decode();exe=b'MZ-test-release'
    manifest=json.dumps({'version':version,'file':'VERSE-Connect.exe','size':len(exe),'sha256':hashlib.sha256(exe).hexdigest(),'notes':'Test'}).encode();sig=key.sign(manifest,padding.PKCS1v15(),hashes.SHA256());p=f'<RSAKeyValue><Modulus>{b64(n.n)}</Modulus><Exponent>{b64(n.e)}</Exponent></RSAKeyValue>'.encode();buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name,data in {'manifest.json':manifest,'manifest.sig':base64.b64encode(sig),'VERSE-Connect.exe':exe+(b'bad' if tamper else b''),'public.xml':p}.items():z.writestr(name,data)
    return buf.getvalue()
class V151(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=(app.DATA,app.DB);app.DATA=Path(self.tmp.name);app.DB=app.DATA/'db';app.init();connected.install(app);connect_api.install(app);core.install(app)
        self.token=connect_api.manage(app,{'action':'pair'})['token'];self.headers={'Authorization':'Bearer '+self.token}
    def tearDown(self):app.DATA,app.DB=self.old;self.tmp.cleanup()
    def test_release(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        raw=make_release(key);self.assertEqual(updates.publish(app,raw)['release']['version'],'1.2.1');self.assertEqual(updates.metadata(app)['release']['version'],'1.2.1');self.assertEqual(core.update_file(app,self.headers,'VERSE-Connect.exe'),(b'MZ-test-release',200));self.assertEqual(core.update_file(app,{},'manifest.json')[1],401)
        for r in (raw,make_release(key,'1.2.2',True),make_release(rsa.generate_private_key(public_exponent=65537,key_size=2048),'1.2.2')):
            with self.assertRaises(ValueError):updates.publish(app,r)
        self.assertEqual(updates.metadata(app)['release']['version'],'1.2.1');updates.publish(app,make_release(key,'1.2.2'));self.assertEqual(updates.metadata(app)['release']['version'],'1.2.2')
    def test_arrival_and_undo(self):
        now=time.time();origin={'cid':1,'tid':1,'commodity':'Copper','terminal':'Seraphim Admin','place':'Seraphim Station','system':'Stanton','buy':100,'sell':0,'stock':200,'demand':0,'ts':now,'auto':True,'dock':True};dest={**origin,'tid':2,'terminal':'Port Tressler','place':'Port Tressler','buy':0,'sell':200,'stock':0,'demand':150};app.action({'action':'settings','settings':{'balance':1000000}})
        with app.db() as c:app.put(c,'market',[origin,dest])
        app.action({'action':'start','cid':1,'origin':1,'dest':2})
        def send(kind,i,code=None,**extra):
            stamp=datetime.datetime.now(datetime.timezone.utc).isoformat();e={'id':f'{i:064x}','kind':kind,'time':stamp,**extra};
            if code:e['code']=code
            return connect_api.ingest(app,self.headers,{'version':'1.2.0','log_ok':True,'game_running':True,'events':[e]})
        send('location',1,'RR_CRU_LEO');self.assertEqual(app.state()['mission']['phase'],1)
        send('quantum_target',2,'RR_CRU_LEO');send('quantum_arrival',3);send('location',4,'RR_CRU_LEO');self.assertEqual(app.state()['mission']['phase'],1);self.assertEqual(app.state()['settings']['balance'],1000000)
        send('buy_request',5,resource='01234567-0123-0123-0123-0123456789ab',scu=50,amount=5000);self.assertEqual(app.state()['mission']['phase'],1);self.assertEqual(app.state()['settings']['balance'],1000000)
        app.action({'action':'auto_problem'});app.action({'action':'auto_undo'});self.assertEqual(app.state()['mission']['phase'],0);self.assertTrue(app.state()['mission']['auto_problem']);self.assertEqual(app.state()['settings']['balance'],1000000)
        send('quantum_target',6,'RR_CRU_LEO');send('quantum_arrival',7);send('location',8,'RR_CRU_LEO');self.assertEqual(app.state()['mission']['phase'],0);self.assertTrue(connect_api.get_status(app)['game_running'])
if __name__=='__main__':unittest.main()
