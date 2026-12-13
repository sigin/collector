import tempfile
import unittest
from pathlib import Path
import yaml
from collector.engine import extract_product,money,persist,Fetcher,ROOT,extract_generic,discover
CFG=yaml.safe_load((ROOT/'monitors/violino.yaml').read_text(encoding='utf-8'))
HTML=b'''<html><head><script type="application/ld+json">{"@type":"Product","name":"Violino Eagle VE144 4/4","description":"Ajustado por luthier. Inclui arco, estojo e breu.","offers":{"@type":"Offer","price":"1199.90","priceCurrency":"BRL","availability":"https://schema.org/InStock","itemCondition":"https://schema.org/NewCondition"}}</script></head><body><nav>Espaleira</nav></body></html>'''
class TestEngine(unittest.TestCase):
    def test_money(self):
        self.assertEqual(money('R$ 1.109,00'),1109)
        self.assertIsNone(money('unknown'))
        self.assertIsNone(money('0'))
    def test_product(self):
        d=extract_product(HTML,CFG,{'seller':'Fixture'})
        self.assertEqual(d['price'],1199.90)
        self.assertEqual(d['availability'],'in_stock')
        self.assertEqual(d['qualification'],'candidate')
        self.assertEqual(d['accessories']['espaleira']['status'],'not_informed')
        self.assertTrue(d['evidence']['luthier'])
        self.assertIsNone(d['shipping'])
    def test_wrong_product(self):
        with self.assertRaises(ValueError): extract_product(HTML.replace(b'VE144',b'VE441'),CFG,{})
    def test_domains(self):
        f=Fetcher(['example.com'])
        self.assertTrue(f.allowed('https://www.example.com/a'))
        self.assertFalse(f.allowed('https://example.com.evil.com/a'))
        self.assertFalse(f.allowed('http://example.com/'))
    def test_failed_history(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); r=persist(CFG,[],[{'status':'error'}],p)
            self.assertEqual(r['status'],'failed'); self.assertEqual(r['observations'],[])
            self.assertTrue((p/'history.jsonl').exists())
    def test_generic(self):
        self.assertEqual(extract_generic(b'{"a": {"b": 3}}',{'type':'json','path':['a','b']}),{'value':3})
        self.assertEqual(extract_generic(b'<h1>hello</h1>',{'selectors':{'title':'h1'}}),{'fields':{'title':'hello'}})
    def test_listing(self):
        links=discover(b'<a href="/produto/eagle-ve144">Eagle VE144</a><a href="https://evil.com/produto/eagle-ve144">Eagle VE144</a>','https://preludemusical.com.br/',{'link_regex':'/produto/'},Fetcher(CFG['allowed_domains']),CFG)
        self.assertEqual(links,['https://preludemusical.com.br/produto/eagle-ve144'])
