"""Offline comparator and decision checks. Run directly with Python 3.11+."""
import tempfile,unittest,datetime
from pathlib import Path
import video_review as v

class Tests(unittest.TestCase):
    def compare(self,k,a,e,expected='FAIL',**kw):
        self.assertEqual(v.evaluate(dict(kind=k,actual=a,expected=e,evidence='fixture',**kw),datetime.date(2026,12,14)),expected)
    def test01_expired(self):self.compare('price',10,10,'STALE',expires='2026-12-13')
    def test02_free(self):self.compare('scope',['free'],['paid','region'])
    def test03_source(self):self.compare('origin','measured','official')
    def test04_mock(self):self.compare('interface','generated','screen recording')
    def test05_direction(self):self.compare('shadow',[1,0],[1,0])
    def test06_phase(self):self.compare('moon',1,0)
    def test07_water(self):self.compare('pipe',[15,12],.5,equilibrium=True)
    def test08_species(self):self.compare('species','sparrow','swallow')
    def test09_caption(self):
        r=v.read(self.d/'issues.json')['X']
        self.assertEqual((r['time'],r['status']),('01:02','FAIL'))
    def test10_frame(self):self.compare('animation','west','east')
    def test11_short(self):self.compare('scope',['50%'],['50%','test conditions'])
    def test12_thumbnail(self):
        self.p['checks'][-1].update(kind='thumbnail',actual='always',expected='trial')
        self.assertEqual(self.run_plan('thumbnail')['status'],'HOLD')
    def test13_keep(self):
        v.decide(self.d,['X'],'keep','intentional')
        with self.assertRaises(ValueError):v.edit(self.d,'X',self.f,self.g,'X')
        self.assertEqual(self.f.read_bytes(),b'25 and 30')
        v.decide(self.d,['X'],'mute','this revision')
        self.run_plan('muted')
        self.assertFalse(v.read(self.t/'muted/issues.json')['X']['prompt'])
        self.p['model']='changed'
        self.run_plan('new')
        self.assertTrue(v.read(self.t/'new/issues.json')['X']['prompt'])
    def test14_select(self):
        v.decide(self.d,['X'],'fix','approved')
        self.g.write_bytes(b'26 and 31')
        with self.assertRaises(ValueError):v.edit(self.d,'X',self.f,self.g,'X')
        self.g.write_bytes(b'26 and 30')
        v.edit(self.d,'X',self.f,self.g,'X')
        self.assertEqual(self.f.read_bytes(),b'26 and 30')
        v.edit(self.d,'X',self.f,None,'X',True)
        self.assertEqual(self.f.read_bytes(),b'25 and 30')
    def test15_regression(self):
        self.p['checks'][0]['actual']=False
        self.p['checks'][-1]['actual']=26
        self.run_plan('r2')
        self.assertIn('G1 PASS → FAIL',(self.t/'r2/regression-report.md').read_text(encoding='utf8'))
    def test16_unknown(self):self.compare('claim',None,25,'UNTESTED')
    def test17_clean(self):
        self.p['checks'][-1]['actual']=26
        self.assertEqual(self.run_plan('clean')['status'],'CHECKS_PASS')
        self.assertFalse((self.t/'clean/review.html').exists())
    def test18_locked(self):
        self.p['checks'][-1]['kind']='narration'
        self.run_plan('red')
        red=self.t/'red'
        self.assertEqual(v.read(red/'issues.json')['X']['permission'],'red')
        v.decide(red,['X'],'fix','proposal')
        with self.assertRaises(ValueError):v.edit(red,'X',self.f,self.g,'all')
        self.assertEqual(self.f.read_bytes(),b'25 and 30')
    def run_plan(self,name):
        v.save(self.t/'plan.json',self.p)
        return v.audit(self.t/'plan.json',self.t/name,previous=self.d if self.d.exists() else None)
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.t=Path(temp.name)
        self.d=self.t/'r1'
        self.f=self.t/'lesson.txt'
        self.f.write_bytes(b'25 and 30')
        self.g=self.t/'proposal.txt'
        self.g.write_bytes(b'26 and 30')
        checks=[dict(id='G'+str(i),gate='G'+str(i),kind='review',actual=True,expected=True,evidence='fixture') for i in range(1,9)]
        checks.append(dict(id='X',gate='G6',kind='subtitle',time='01:02',actual=25,expected=26,evidence='voice',
            old='25',new='26',sha256=v.hashfile(self.f)))
        self.p=dict(revision=v.hashfile(self.f),checks=checks)
        self.run_plan('r1')
if __name__=='__main__':unittest.main(verbosity=2)
