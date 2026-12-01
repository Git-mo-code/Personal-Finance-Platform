from datetime import date
import unittest
import test_foundation as foundation
from finance.analytics import dashboard_data, previous_months
from finance.models import Transaction, ValidationError


def record(day, cents, category='Food', kind='expense'):
    return Transaction(1,day,kind,cents,category,'Synthetic test')


def history():
    return [record(f'2026-{month:02d}-{day:02d}',2000) for month in (7,8,9) for day in (1,2)]


class AnalyticsTests(unittest.TestCase):
    def test_totals_categories_and_six_month_shared_scale(self):
        rows=[record('2026-10-01',10),record('2026-10-02',20),
              record('2026-10-02',100,kind='income'),record('2026-09-01',999),
              record('2026-10-03',30,'Transport')]
        data=dashboard_data(rows,'2026-10',date(2026,11,19))
        self.assertEqual((data['income'],data['expense'],data['net']),(100,60,40))
        self.assertEqual(data['count'],4)
        self.assertEqual(sum(row['share'] for row in data['categories']),100)
        self.assertEqual([row['month'] for row in data['trend']],['2026-05','2026-06','2026-07','2026-08','2026-09','2026-10'])
        self.assertEqual(data['trend'][-2]['expense_height'],160)
        self.assertEqual(data['trend'][0]['count'],0)

    def test_both_thresholds_and_rounding(self):
        for cents, expected in [(5999,False),(6000,True),(6001,True)]:
            data=dashboard_data(history()+[record('2026-10-01',cents)],'2026-10',date(2026,11,19))
            row=data['checks']['rows'][0]
            self.assertEqual(row['flagged'],expected)
            self.assertEqual(row['average'],4000)
        low=[record(f'2026-{month:02d}-{day:02d}',500) for month in (7,8,9) for day in (1,2)]
        # A 100% rise of $10 is not enough for the $20 absolute threshold.
        self.assertFalse(dashboard_data(low+[record('2026-10-01',2000)],'2026-10',date(2026,11,19))['checks']['rows'][0]['flagged'])
        high=[record(f'2026-{month:02d}-{day:02d}',10000) for month in (7,8,9) for day in (1,2)]
        # An increase of $30 is not enough for the 50% relative threshold.
        self.assertFalse(dashboard_data(high+[record('2026-10-01',23000)],'2026-10',date(2026,11,19))['checks']['rows'][0]['flagged'])

    def test_partial_month_uses_same_day_and_excludes_future(self):
        rows=history()+[record('2026-07-25',99999),record('2026-10-01',6000),record('2026-10-25',99999)]
        data=dashboard_data(rows,'2026-10',date(2026,10,10))
        self.assertTrue(data['checks']['partial'])
        self.assertEqual(data['expense'],6000)
        self.assertEqual(data['checks']['rows'][0]['average'],4000)
        self.assertTrue(data['checks']['rows'][0]['flagged'])
        # A completed October compares full July, including July 25.
        completed=dashboard_data(rows,'2026-10',date(2026,11,19))
        self.assertEqual(completed['checks']['rows'][0]['history']['2026-07'],103999)

    def test_insufficient_history_zero_baseline_and_category_isolation(self):
        for baseline in [[],history()[:4], [record(f'2026-{m:02d}-01',2000) for m in (7,8,9)]]:
            row=dashboard_data(baseline+[record('2026-10-01',100000)],'2026-10',date(2026,11,19))['checks']['rows'][0]
            self.assertFalse(row['enough'])
            self.assertFalse(row['flagged'])
            self.assertIsNone(row['average'])
        rows=history()+[record('2026-10-01',100000,'Transport'),record('2026-10-01',999999,kind='income')]
        checks=dashboard_data(rows,'2026-10',date(2026,11,19))['checks']['rows']
        self.assertFalse(any(row['flagged'] for row in checks))
        self.assertEqual(next(row for row in checks if row['category']=='Food')['current'],0)

    def test_empty_invalid_month_and_calendar_edges(self):
        data=dashboard_data([],'2026-10',date(2026,11,19))
        self.assertEqual(data['categories'],[])
        self.assertEqual(data['checks']['rows'],[])
        self.assertEqual(data['net'],0)
        for month in ['2026-12','2026-13','bad','2026-1']:
            with self.assertRaises(ValidationError):dashboard_data([],month,date(2026,11,19))
        self.assertEqual(previous_months('2026-01',3),['2025-10','2025-11','2025-12'])
        self.assertEqual(previous_months('0001-01',3),[])
        self.assertEqual(len(dashboard_data([],'0001-01',date(2026,11,19))['trend']),1)
        feb=[record('2024-02-29',1000),record('2024-02-28',1000),record('2024-03-01',2000)]
        self.assertEqual(dashboard_data(feb,'2024-03',date(2024,3,31))['checks']['rows'][0]['history']['2024-02'],2000)


class DashboardRouteTests(unittest.TestCase):
    setUp=foundation.FoundationTests.setUp
    token=foundation.FoundationTests.token
    register=foundation.FoundationTests.register
    add=foundation.FoundationTests.add

    def test_auth_owner_filtering_and_svg_render(self):
        self.assertEqual(self.a.get('/dashboard').status_code,302)
        self.register(self.a,'alice')
        self.add(self.a,date='2026-10-01',amount='123.45')
        page=self.a.get('/dashboard?month=2026-10')
        self.assertEqual(page.status_code,200)
        self.assertIn('$123.45',page.text)
        self.assertIn('<svg',page.text)
        self.assertIn('Insufficient history',page.text)
        self.register(self.b,'bob')
        other=self.b.get('/dashboard?month=2026-10')
        self.assertEqual(other.status_code,200)
        self.assertNotIn('$123.45',other.text)
        self.assertIn('No expenses recorded',other.text)
        self.assertEqual(self.a.get('/dashboard?month=bad').status_code,400)

    def test_budget_link_updates_and_no_storage_side_effects(self):
        self.register(self.a,'alice')
        ext=self.app.extensions['finance']
        ext['planning'].save_budget(1,dict(month='2026-10',category='Food',amount='100'))
        self.add(self.a,date='2026-10-01',amount='80')
        page=self.a.get('/dashboard?month=2026-10')
        self.assertIn('Near limit',page.text)
        self.assertIn('/budgets?month=2026-10',page.text)
        ext['records'].delete(1,1)
        self.assertIn('Within budget',self.a.get('/dashboard?month=2026-10').text)
        self.assertEqual(ext['records'].list(1),[])

    def test_pages_use_no_inline_styles_blocked_by_csp(self):
        # The Content-Security-Policy blocks style="..." attributes, so bars and
        # chart colours must come from <progress> elements and CSS classes.
        self.register(self.a,'alice')
        ext=self.app.extensions['finance']
        ext['planning'].save_budget(1,dict(month='2026-10',category='Food',amount='100'))
        self.add(self.a,date='2026-10-01',amount='85')
        self.add(self.a,date='2026-10-02',amount='15',category='Transport')
        page=self.a.get('/dashboard?month=2026-10')
        self.assertIn("default-src 'self'",page.headers['Content-Security-Policy'])
        self.assertIn('<progress max="10000" value="8500"',page.text)
        self.assertIn('class="key c0"',page.text)
        self.assertIn('class="key c1"',page.text)
        for path in ('/dashboard?month=2026-10','/','/budgets?month=2026-10','/goals','/import','/insights?month=2026-10'):
            self.assertNotRegex(self.a.get(path).text,r'\sstyle=',path)
