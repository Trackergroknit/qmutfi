# 📡 Trading signals: https://194-242-56-10.sslip.io/m/gh
"""Immediate transactions, client polling, mismatched estimates, stale/duplicate events and reversible results."""
import datetime,time,unittest,hashlib,json
from unittest.mock import patch
from test_v151 import V151
import app,autopilot,connect_api

class Direct155(V151):
    def start_trade(self,balance=600000,commodity='Copper',origin='Baijini Point',dest='Seraphim Station'):
        now=time.time();a={'cid':1,'tid':1,'commodity':commodity,'terminal':'Admin - '+origin,'place':origin,'system':'Stanton','buy':2000,'sell':0,'stock':512,'demand':0,'ts':now,'auto':True,'dock':True};b={**a,'tid':2,'terminal':'Admin - '+dest,'place':dest,'buy':0,'sell':4000,'stock':0,'demand':512}
        app.action({'action':'settings','settings':{'balance':balance}})
        with app.db() as c:app.put(c,'market',[a,b])
        app.action({'action':'start','cid':1,'origin':1,'dest':2});self.i=0
    def send(self,*events,running=True,log_ok=True):
        return connect_api.ingest(app,self.headers,{'version':'1.2.0','log_ok':log_ok,'game_running':running,'events':list(events)})
    def event(self,kind,code=None,**extra):
        self.i+=1;e={'id':f'{self.i:064x}','kind':kind,'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),**extra}
        if code:e['code']=code
        return e
    def request(self,kind='buy_request',q=512,amount=1636992,resource='a789f57a-e12b-4bcd-8132-e0c03d84fc89'):
        return self.event(kind,resource=resource,scu=q,amount=amount,auto=True)
    def m(self):return app.state()['mission']
    def test_capacity_balance_and_price_are_not_gates(self):
        self.start_trade();planned=self.m()['qty'];self.assertLess(planned,512);self.send(self.event('location','RR_ARC_LEO'))
        with app.db() as c:before=app.mission_revision(c)
        req=self.request();self.send(req);m=self.m();self.assertEqual(m['phase'],3);self.assertEqual(m['qty'],512);self.assertEqual(m['cost'],1636992);self.assertEqual(m['purchase']['price'],3197.25);self.assertEqual(len(m['auto_warnings']),2);self.assertEqual(app.state()['settings']['balance'],-1036992);self.assertNotIn('auto_pending',m)
        with app.db() as c:self.assertNotEqual(app.mission_revision(c),before)
        self.send(req);self.assertEqual(app.state()['settings']['balance'],-1036992)
        self.send(self.event('location','RR_CRU_LEO'));self.send(self.request('sell_request',512,1954320));s=app.state();self.assertIsNone(s['mission']);self.assertEqual(s['history'][0]['profit'],317328);self.assertEqual(s['settings']['balance'],917328);self.assertEqual(s['history'][0]['fees'],0)
        app.action({'action':'auto_undo_completed'});self.assertEqual(self.m()['remaining'],512);self.assertEqual(app.state()['settings']['balance'],-1036992)
    def test_request_after_process_state_unknown(self):
        self.start_trade();self.send(self.event('location','RR_ARC_LEO'));req=self.request(q=80,amount=160000);self.send(req,running=None,log_ok=False);self.assertEqual(self.m()['phase'],3);self.assertEqual(self.m()['cost'],160000)
    def test_partial_and_more_than_remaining(self):
        self.start_trade();self.send(self.event('location','RR_ARC_LEO'),self.request(q=100,amount=200000));self.send(self.event('location','RR_CRU_LEO'),self.request('sell_request',40,160000));self.assertEqual(self.m()['remaining'],60);self.assertEqual(self.m()['phase'],4)
        self.send(self.request('sell_request',65,260000));s=app.state();self.assertIsNone(s['mission']);self.assertTrue(any('dodatečného nákladu' in x for x in s['pending_check']['auto_warnings']));self.assertEqual(s['history'][0]['remaining'],0)
    def test_stale_wrong_location_wrong_resource_and_manual(self):
        self.start_trade();self.send(self.event('location','RR_MIC_LEO'),self.request(q=100,amount=200000));self.assertEqual(self.m()['phase'],0);self.assertIn('lokalita',self.m()['auto_info'])
        self.send(self.event('location','RR_ARC_LEO'),self.request(q=100,amount=200000,resource='65fa8e9f-0413-46a6-a9cd-3fce91194f18'));self.assertEqual(self.m()['phase'],1);self.assertIn('neodpovídá',self.m()['auto_info'])
        app.action({'action':'auto_problem'});self.send(self.request(q=100,amount=200000));self.assertEqual(self.m()['phase'],1);self.assertEqual(self.m()['auto_decision']['status'],'ignored');app.action({'action':'auto_resume'});self.send(self.request(q=100,amount=200000));self.assertEqual(self.m()['phase'],3)
    def test_migration_pending(self):
        self.start_trade();self.send(self.event('location','RR_ARC_LEO'));req=connect_api.clean(self.request(q=100,amount=200000))
        with app.db() as c:
            m=app.get(c,'mission');m['auto_pending']={'event':req,'received':time.time(),'phase':1};app.put(c,'mission',m);c.execute('insert into connect_events values(?,?,?)',(req['id'],req['time'],json.dumps(req)))
        self.send();self.assertEqual(self.m()['phase'],3);self.send(req);self.assertEqual(app.state()['settings']['balance'],400000)
    def test_legacy_manual_purchase_skip(self):
        self.start_trade();self.send(self.event('location','RR_ARC_LEO'));app.action({'action':'next','qty':100,'price':2000,'fee':0});self.assertEqual(self.m()['phase'],2);self.send();self.assertEqual(self.m()['phase'],3);self.send(self.event('location','RR_CRU_LEO'),self.request('sell_request',100,400000));self.assertIsNone(self.m())
    def test_sell_from_travel_without_arrival_form(self):
        self.start_trade();self.send(self.event('location','RR_ARC_LEO'),self.request(q=100,amount=200000));self.send(self.event('quantum_target','rs_ext_cru-leo1'),self.event('quantum_arrival'));self.assertEqual(self.m()['phase'],3);self.send(self.request('sell_request',100,400000));self.assertIsNone(self.m())
    def test_assist_manual_stay_manual(self):
        self.start_trade();self.send(self.event('location','RR_ARC_LEO'));app.action({'action':'auto_mode','mode':'assist'});self.send(self.request(q=100,amount=200000));self.assertEqual(self.m()['phase'],1);self.assertEqual(self.m()['auto_suggestion']['scu'],100);app.action({'action':'auto_mode','mode':'manual'});self.send(self.request(q=100,amount=200000));self.assertEqual(self.m()['phase'],1)

if __name__=='__main__':unittest.main()
