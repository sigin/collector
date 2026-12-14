import unittest
from collector.indirect import model_for,normalize,list_rows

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
