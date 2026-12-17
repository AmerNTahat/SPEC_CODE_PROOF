import unittest
from inspecta_scp.reporting.accounting import Task, compare_tasks, task_figure, approval_scope


class RatesTest(unittest.TestCase):
    def test_missing_chart_denominators(self):
        pair = [dict(Task('K',0,1,60,5,0.25).measure(),endpoint='model'),
                dict(Task('K+',1,1,None,10,0.50).measure(),endpoint='model')]
        data = compare_tasks(pair, 'Model', ['K','K+'], 'Illustration')
        html = task_figure(data)
        self.assertIn('Undefined · 0 completed',html)
        self.assertIn('Wall time unavailable',html)
        self.assertIn('$0.50',html)
        self.assertEqual(html.count('<meter '),9)
        pair[1]['endpoint']='runtime'
        with self.assertRaises(ValueError):
            compare_tasks(pair,'Model',['K','K+'],'Scope')

    def test_approved_and_original_scope(self):
        d = approval_scope(range(40),range(36),range(36),range(36,40))
        self.assertEqual(d['approved'], (36,36))
        self.assertEqual(d['original'], (36,40))
        self.assertEqual(len(d['deferred']),4)
        with self.assertRaises(ValueError):
            approval_scope([1],[1],[1],[1])
