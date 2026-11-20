from datetime import date, timedelta
import unittest
import test_foundation as foundation
from finance.planning import budget_progress, positive_cents, valid_month, goal_progress
from finance.models import ValidationError
from finance.web import create_app


class PlanningTests(unittest.TestCase):
    setUp = foundation.FoundationTests.setUp
    token = foundation.FoundationTests.token
    register = foundation.FoundationTests.register
    add = foundation.FoundationTests.add

    def ready(self):
        self.register(self.a,'alice')
        self.ext = self.app.extensions['finance']
        self.service = self.ext['planning']
        self.month = date.today().strftime('%Y-%m')

    def goal(self, **changes):
        fields = dict(name='Synthetic laptop goal', amount='100.00', due_date=date.today().isoformat())
        fields.update(changes)
        return self.service.save_goal(1,fields)

    def test_budget_thresholds_income_excluded_and_recomputed(self):
        self.ready()
        self.service.save_budget(1,dict(month=self.month,category='Food',amount='100'))
        self.add(self.a, amount='80')
        self.add(self.a, kind='income', amount='999')
        def progress():
            return budget_progress(self.ext['plans'].read(1)['budgets'].values(),self.ext['records'].list(1),self.month)[0]
        self.assertEqual(progress()['status'],'Near limit')
        self.assertEqual(progress()['remaining'],2000)
        self.add(self.a,amount='20')
        self.assertEqual(progress()['status'],'Limit reached')
        self.add(self.a,amount='0.01')
        self.assertEqual(progress()['status'],'Over budget')
        self.assertEqual(progress()['remaining'],-1)
        self.ext['records'].delete(1,4)
        self.ext['records'].delete(1,3)
        self.ext['transactions'].save(1,dict(self.fields,amount='79.99'),1)
        self.assertEqual(progress()['status'],'Within budget')

    def test_budget_upsert_months_categories_and_removal(self):
        self.ready()
        for amount in ['10','20']:
            self.service.save_budget(1,dict(month='2026-01',category='Food',amount=amount))
        self.service.save_budget(1,dict(month='2026-02',category='Food',amount='30'))
        self.add(self.a,date='2026-01-01',amount='2')
        self.add(self.a,date='2026-02-01',amount='9')
        self.add(self.a,date='2026-01-01',amount='5',category='Transport')
        plan = self.ext['plans'].read(1)
        self.assertEqual(len(plan['budgets']),2)
        row = budget_progress(plan['budgets'].values(),self.ext['records'].list(1),'2026-01')[0]
        self.assertEqual((row['limit_cents'],row['spent']),(2000,200))
        path='/budgets/2026-01/Food/delete'
        self.assertEqual(self.a.get(path).status_code,200)
        self.assertEqual(len(self.ext['plans'].read(1)['budgets']),2)
        self.a.post(path,data={'csrf':self.token(self.a)})
        self.assertEqual(len(self.ext['plans'].read(1)['budgets']),1)
        self.assertEqual(len(self.ext['records'].list(1)),3)

    def test_contributions_exact_totals_no_double_count_and_edit_preserves(self):
        self.ready()
        goal_id=self.goal(amount='0.30')
        for amount in ['0.10','0.20']:
            self.service.contribute(1,goal_id,dict(amount=amount,date=date.today().isoformat()))
        goal=self.service.get_goal(1,goal_id)
        self.assertEqual((goal['saved'],goal['remaining'],goal['status']),(30,0,'Reached'))
        self.assertEqual(self.ext['records'].list(1),[])
        self.service.save_goal(1,dict(name='New name',amount='0.20',due_date='2026-01-01'),goal_id)
        goal=self.service.get_goal(1,goal_id)
        self.assertEqual((goal['percent'],len(goal['contributions'])),(150,2))
        self.service.remove_contribution(1,goal_id,goal['contributions'][1]['id'])
        self.assertEqual(self.service.get_goal(1,goal_id)['saved'],10)
        self.assertEqual(self.service.get_goal(1,goal_id)['status'],'Overdue')

    def test_routes_create_edit_contribute_and_confirm_deletion(self):
        self.ready()
        response=self.a.post('/goals/new',data=dict(name='School',amount='100',due_date='2026-12-01',csrf=self.token(self.a)))
        path=response.headers['Location']; goal_id=path.split('/')[-1]
        self.assertEqual(self.a.get(path).status_code,200)
        self.a.post(path,data=dict(amount='20',date=date.today().isoformat(),csrf=self.token(self.a)))
        self.a.post(path+'/edit',data=dict(name='School books',amount='110',due_date='2026-12-02',csrf=self.token(self.a)))
        self.assertIn('School books',self.a.get('/goals').text)
        goal=self.service.get_goal(1,goal_id)
        remove=path+'/contributions/'+goal['contributions'][0]['id']+'/delete'
        self.assertEqual(self.a.get(remove).status_code,200)
        self.a.post(remove,data={'csrf':self.token(self.a)})
        self.assertEqual(self.service.get_goal(1,goal_id)['saved'],0)
        self.assertEqual(self.a.get(path+'/delete').status_code,200)
        self.assertEqual(len(self.ext['plans'].read(1)['goals']),1)
        self.a.post(path+'/delete',data={'csrf':self.token(self.a)})
        self.assertEqual(self.a.get(path).status_code,404)

    def test_other_user_cannot_access_or_mutate_goals_and_budgets(self):
        self.ready()
        goal_id=self.goal()
        self.service.contribute(1,goal_id,dict(amount='1',date=date.today().isoformat()))
        entry=self.service.get_goal(1,goal_id)['contributions'][0]['id']
        self.service.save_budget(1,dict(month=self.month,category='Food',amount='100'))
        self.register(self.b,'bob')
        paths=[f'/goals/{goal_id}',f'/goals/{goal_id}/edit',f'/goals/{goal_id}/delete',
               f'/goals/{goal_id}/contributions/{entry}/delete',f'/budgets/{self.month}/Food/delete']
        for path in paths:
            self.assertEqual(self.b.get(path).status_code,404)
            self.assertEqual(self.b.post(path,data={'csrf':self.token(self.b)}).status_code,404)
        self.assertNotIn('Synthetic laptop',self.b.get('/goals').text)
        self.assertEqual(self.service.get_goal(1,goal_id)['saved'],100)
        self.assertEqual(self.ext['plans'].read(2)['goals'],{})

    def test_validation_csrf_and_failed_change_atomic(self):
        self.ready()
        for amount in ['0','-1','1.001','NaN','1e2','1000000000']:
            with self.assertRaises(ValidationError): positive_cents(amount)
        for month in ['2026-13','2026-1','0000-01']:
            with self.assertRaises(ValidationError): valid_month(month)
        self.assertEqual(self.a.post('/budgets',data=dict(month=self.month,category='Food',amount='1')).status_code,400)
        self.assertEqual(self.ext['plans'].read(1)['budgets'],{})
        goal_id=self.goal()
        for fields in [dict(amount='1',date=(date.today()+timedelta(days=1)).isoformat()),dict(amount='-1',date=date.today().isoformat())]:
            with self.assertRaises(ValidationError):self.service.contribute(1,goal_id,fields)
        def broken(plan):
            plan['goals'].clear()
            raise ValidationError('Simulated error')
        with self.assertRaises(ValidationError):self.ext['plans'].change(1,broken)
        self.assertEqual(len(self.ext['plans'].read(1)['goals']),1)
        self.assertEqual(self.service.get_goal(1,goal_id)['saved'],0)

    def test_encryption_restart_and_html_escaping(self):
        self.ready()
        goal_id=self.goal(name='<script>private goal</script>')
        self.service.save_budget(1,dict(month=self.month,category='Food',amount='25'))
        with self.ext['database'].connect() as db:
            payload=db.execute('SELECT payload FROM plans').fetchone()[0]
        self.assertNotIn(b'private goal',payload)
        self.assertNotIn(b'limit_cents',payload)
        restarted=create_app(self.temp.name)
        self.assertEqual(restarted.extensions['finance']['planning'].get_goal(1,goal_id)['target_cents'],10000)
        self.assertEqual(len(restarted.extensions['finance']['plans'].read(1)['budgets']),1)
        self.assertNotIn('<script>',self.a.get('/goals').text)
        self.assertIn('&lt;script&gt;',self.a.get('/goals').text)

    def test_budget_http_form_and_invalid_month(self):
        self.ready()
        response=self.a.post('/budgets',data=dict(month=self.month,category='Food',amount='10',csrf=self.token(self.a)),follow_redirects=True)
        self.assertEqual(response.status_code,200)
        self.assertIn('Within budget',response.text)
        self.assertEqual(self.a.get('/budgets?month=garbage').status_code,400)
