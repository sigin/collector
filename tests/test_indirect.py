import unittest
from collector.indirect import model_for,normalize,list_rows,normalize_open

class TestIndirect(unittest.TestCase):
    def test_model(self):
        self.assertEqual(model_for('Violino Eagle VE 144 4/4',['VE144']),'VE144')
        self.assertIsNone(model_for('Violino Eagle VE144 3/4',['VE144']))
        self.assertIsNone(model_for('Estojo Eagle VE144',['VE144']))
    def test_source_date_and_price(self):
        row={'id':'1','title':'Violino Eagle VE144 4/4','price':1000,'currency':'BRL','pageUrl':'https://descontinho.app/p/1','discount':{'certainty':'claimed','percent':20}}
        d=normalize(row,'descontinho',['VE144'])
        self.assertEqual(d['price'],1000)
        self.assertIsNone(d['source_verified_at'])
        self.assertIsNone(d['verified_discount_pct'])
        self.assertEqual(d['qualification'],'indirect_candidate')
        self.assertEqual(d['availability'],'unknown')
        self.assertIsNone(d['shipping'])
    def test_bad_source(self):
        self.assertIsNone(normalize({'title':'Violino Eagle VE144','pageUrl':'https://descontinho.app.evil.com/1'},'descontinho',['VE144']))
    def test_rows(self):
        self.assertEqual(list_rows({'data':[]}),[])
        self.assertEqual(list_rows({'ofertas':[{'title':'a'}]}),[{'title':'a'}])
        with self.assertRaises(ValueError):
            list_rows({'message':'blocked'})

    def test_fareja_fresh_and_withheld(self):
        from datetime import datetime,timezone
        row={'id':'shopee-123','product':'Violino Eagle VE144 4/4','product_url':'https://farejapreco.com.br/p/shopee-123/violino','price':1000,'currency':'BRL','price_status':'published','price_checked_at':datetime.now(timezone.utc).isoformat(),'store':'Shopee'}
        self.assertEqual(normalize_open(row,'farejapreco',['VE144'])['price'],1000)
        self.assertIsNone(normalize_open(dict(row,price_status='withheld'),'farejapreco',['VE144'])['price'])
        self.assertIsNone(normalize_open(dict(row,price_checked_at='2020-01-01T00:00:00Z'),'farejapreco',['VE144'])['price'])
    def test_mundo_link_only(self):
        row={'id':'shopee-123','product_url':'https://mundododesconto.com.br/p/shopee-123/violino-eagle-ve144-4-4','price':1000,'currency':'BRL','store':'Shopee'}
        d=normalize_open(row,'mundododesconto',['VE144'])
        self.assertIsNone(d['price'])
        self.assertEqual(d['identity_source'],'url_slug_hint')
    def test_open_data_rows(self):
        self.assertEqual(list_rows({'produtos':[{'id':'1','product_url':'https://farejapreco.com.br/p/1'}]})[0]['id'],'1')
