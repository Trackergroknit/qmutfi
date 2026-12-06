import unittest, mining
class Mining(unittest.TestCase):
    def test_yield(self):
        r=mining.yield_calc(32,30,90,8000,5000,60)
        self.assertEqual(r['refined_scu'],8.64); self.assertEqual(r['profit'],64120)
    def test_ship_fit(self):
        self.assertTrue(mining.ship_fit('ARGO MOLE',96)['fits'])
        self.assertFalse(mining.ship_fit('MISC Prospector',50)['fits'])
    def test_sell_plan(self):
        p=mining.sell_plan([{'place':'A','system':'S','qty':5,'sell':8000,'age':1},{'place':'B','system':'S','qty':10,'sell':7500,'age':2}],8)
        self.assertEqual(p['total_revenue'],62500)
    def test_summary(self):
        s=mining.summary([{'mode':'mining','ended':3600,'created':0,'qty':10,'profit':50000}])
        self.assertEqual(s['profit_per_hour'],50000)
if __name__=='__main__': unittest.main()
