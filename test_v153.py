import datetime,time,unittest
from unittest.mock import patch
from test_v151 import V151
import app,autopilot,connect_api

class Auto153(V151):
    def start_trade(self,loc='Baijini Point',code='RR_ARC_LEO',pre=False):
        now=time.time();origin={'cid':1,'tid':1,'commodity':'Copper','terminal':'Admin - '+loc,'place':loc,'system':'Stanton','buy':100,'sell':0,'stock':200,'demand':0,'ts':now,'auto':True,'dock':True};dest={**origin,'tid':2,'terminal':'Port Tressler','place':'Port Tressler','buy':0,'sell':200,'stock':0,'demand':150};app.action({'action':'settings','settings':{'balance':1000000}})
        with app.db() as c:app.put(c,'market',[origin,dest])
        self.i=0
        if pre:self.send('location',code)
        app.action({'action':'start','cid':1,'origin':1,'dest':2})
    def send(self,kind=None,code=None,**extra):
        events=[]
        if kind:
            self.i+=1;e={'id':f'{self.i:064x}','kind':kind,'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),**extra};
            if code:e['code']=code
            events.append(e)
        return connect_api.ingest(app,self.headers,{'version':'1.2.0','log_ok':True,'game_running':True,'events':events})
    def m(self):return app.state()['mission']
    def settle(self):
        self.send()
    def request(self,kind='buy_request',q=50,amount=5000,uuid='a789f57a-e12b-4bcd-8132-e0c03d84fc89'):
        return self.send(kind,resource=uuid,scu=q,amount=amount,auto=True)
    def test_auto_flow(self):
        self.start_trade(pre=True);self.assertEqual(self.m()['phase'],1);self.assertEqual(app.state()['session_location']['name'],'Baijini Point')
        self.request();self.assertEqual(self.m()['phase'],3);self.assertEqual(app.state()['settings']['balance'],995000)
        self.settle();self.assertEqual(self.m()['phase'],3);self.assertEqual(self.m()['remaining'],50);self.assertEqual(app.state()['settings']['balance'],995000)
        with app.db() as c:self.assertFalse(app.get(c,'market_tx',[]))
        self.send('quantum_target','rs_ext_mic-leo1');self.send('quantum_arrival');self.assertEqual(self.m()['phase'],3)
        self.send('location','RR_MIC_LEO');self.assertEqual(self.m()['phase'],4)
        self.request('sell_request',50,10000);self.settle();s=app.state();self.assertIsNone(s['mission']);self.assertEqual(s['pending_check']['expected'],1005000);self.assertEqual(s['stats']['profit'],5000);self.assertTrue(s['pending_check']['auto_completed']);self.assertEqual(len(s['history'][0]['auto_estimates']),2)
        app.action({'action':'auto_undo_completed'});self.assertEqual(self.m()['phase'],4);self.assertEqual(self.m()['remaining'],50);self.assertEqual(app.state()['settings']['balance'],995000);self.assertTrue(self.m()['auto_problem']);self.assertFalse(app.state()['history'])
    def test_error_and_reset(self):
        self.start_trade();self.send('location','RR_ARC_LEO');self.request();self.send('trade_error','CargoCreationFailed');self.assertFalse(self.m().get('auto_problem',False));self.assertNotIn('auto_pending',self.m());self.assertEqual(app.state()['settings']['balance'],995000)
        self.settle();self.send('location','RR_MIC_LEO');self.assertEqual(self.m()['phase'],4);app.action({'action':'auto_problem'});app.action({'action':'auto_reset'});self.assertEqual(self.m()['phase'],1);self.assertEqual(app.state()['settings']['balance'],1000000);self.assertTrue(self.m()['auto_problem'])
    def test_wrong_and_duplicates(self):
        self.start_trade();self.send('location','RR_ARC_LEO');self.request(uuid='65fa8e9f-0413-46a6-a9cd-3fce91194f18');self.assertNotIn('auto_pending',self.m());self.request();self.request();self.assertFalse(self.m().get('auto_problem',False));self.assertNotIn('auto_pending',self.m());self.assertEqual(app.state()['settings']['balance'],995000)
    def test_partial(self):
        self.start_trade();self.send('location','RR_ARC_LEO');self.request();self.settle();self.send('location','RR_MIC_LEO');self.request('sell_request',20,4000);self.settle();self.assertEqual(self.m()['remaining'],30);self.assertEqual(self.m()['phase'],4);self.request('sell_request',30,6000);self.settle();self.assertIsNone(self.m());self.assertEqual(app.state()['pending_check']['expected'],1005000)
    def test_skip_handling_and_accept_estimate(self):
        self.start_trade();self.send('location','RR_ARC_LEO');self.request();self.send('trade_error','AutoLoadStartFailed');self.settle();self.assertEqual(self.m()['phase'],3)
        self.send('location','RR_MIC_LEO');self.request('sell_request',50,10000);self.settle();st=app.state();self.assertIsNone(st['mission']);check=st['pending_check']
        app.action({'action':'mission_check','history_id':check['history_id'],'balance':check['expected'],'extras':[],'free':[],'accept_estimate':True})
        st=app.state();self.assertIsNone(st['pending_check']);self.assertTrue(st['history'][0]['estimate_accepted']);self.assertNotIn('reconciliation',st['history'][0])
        with app.db() as c:self.assertFalse(app.get(c,'market_tx',[]))
    def test_sell_from_legacy_loading_phase(self):
        self.start_trade();self.send('location','RR_ARC_LEO');self.request();self.settle()
        with app.db() as c:
            m=app.get(c,'mission');m['phase']=2;app.put(c,'mission',m)
        self.send('location','RR_MIC_LEO');self.request('sell_request',50,10000);self.settle();self.assertIsNone(self.m())
    def test_session(self):
        self.start_trade(pre=True);self.assertTrue(app.state()['session_location']['fresh']);self.send('quantum_arrival');self.assertFalse(app.state()['session_location']['fresh'])
    def test_aliases(self):
        for c,n in [('RR_ARC_LEO','Baijini Point'),('rs_ext_cru-leo1','Seraphim Station'),('LOC_RR_S1_L2','HUR-L2 Faithful Dream Station'),('RR_P3_L3','Patch City Station'),('LOC_rs_ext_stan-terra_jp1','Terra Gateway (Stanton)')]:self.assertTrue(autopilot.match(c,{'place':n,'system':'Stanton'}))
        self.assertFalse(autopilot.match('RR_JP_PyroStanton',{'place':'Stanton Gateway (Nyx)','system':'Nyx'}))
if __name__=='__main__':unittest.main()
