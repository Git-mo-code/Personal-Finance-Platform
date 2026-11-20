from dataclasses import asdict
from datetime import date
import io
import sqlite3
import time
import unittest
import test_foundation as foundation
from finance.importing import preview_csv
from finance.categorization import suggest_category
from finance.models import ValidationError


class ImportTests(unittest.TestCase):
    setUp = foundation.FoundationTests.setUp
    token = foundation.FoundationTests.token
    register = foundation.FoundationTests.register
    add = foundation.FoundationTests.add
    def upload(self, text):
        return self.a.post('/import', data={'csrf': self.token(self.a),
                          'file': (io.BytesIO(text.encode()), 'sample.csv')})

    def csv(self, *rows):
        return 'date,kind,amount,description,category\n' + '\n'.join(rows)

    def test_preview_only_then_selected_rows_and_override(self):
        self.register(self.a, 'alice')
        result = self.upload(self.csv('2026-01-01,expense,1.20,coffee,',
                                      '2026-01-01,expense,bad,invalid,',
                                      '2026-01-01,income,200,payroll,'))
        path = result.headers['Location']
        self.assertEqual(result.status_code, 302)
        page = self.a.get(path)
        self.assertEqual(page.status_code, 200)
        self.assertIn('Keyword: coffee', page.text)
        self.assertIn('positive USD', page.text)
        self.assertEqual(self.app.extensions['finance']['records'].list(1), [])
        saved = self.a.post(path, data={'csrf': self.token(self.a), 'selected': ['0', '2'],
                                       'category_0':'Other', 'category_2':'Salary'})
        self.assertEqual(saved.status_code, 302)
        rows = self.app.extensions['finance']['records'].list(1)
        self.assertEqual(len(rows), 2)
        self.assertEqual({r.category for r in rows}, {'Other', 'Salary'})
        self.assertEqual(self.a.post(path, data={'csrf':self.token(self.a), 'selected':'0'}).status_code, 404)
        self.assertEqual(len(self.app.extensions['finance']['records'].list(1)), 2)

    def test_duplicate_check_again_at_commit_and_explicit_override(self):
        self.register(self.a, 'alice')
        text = self.csv('2026-01-01,expense,1.20,coffee,', '2026-01-01,expense,1.20, COFFEE ,')
        path = self.upload(text).headers['Location']
        self.assertIn('Possible duplicate.', self.a.get(path).text)
        # A transaction added after preview is still detected on confirmation.
        self.add(self.a, date='2026-01-01', amount='1.20', description='coffee')
        result = self.a.post(path, data={'csrf':self.token(self.a), 'selected':['0','1'],
                                        'category_0':'Food','category_1':'Food'}, follow_redirects=True)
        self.assertIn('Imported 0 transactions. Skipped 2',result.text)
        path = self.upload(text).headers['Location']
        self.a.post(path, data={'csrf':self.token(self.a), 'selected':'1', 'category_1':'Food', 'allow_duplicates':'yes'})
        self.assertEqual(len(self.app.extensions['finance']['records'].list(1)),2)

    def test_preview_ownership_cancel_expiry_and_csrf(self):
        self.register(self.a,'alice')
        text = self.csv('2026-01-01,expense,1.20,coffee,')
        path = self.upload(text).headers['Location']
        self.register(self.b,'bob')
        self.assertEqual(self.b.get(path).status_code,404)
        self.assertEqual(self.b.post(path,data={'csrf':self.token(self.b),'action':'cancel'}).status_code,404)
        self.assertEqual(self.a.post(path,data={'action':'cancel'}).status_code,400)
        self.a.post(path,data={'csrf':self.token(self.a),'action':'cancel'})
        self.assertEqual(self.a.get(path).status_code,404)
        path = self.upload(text).headers['Location']
        db = self.app.extensions['finance']['database']
        with db.connect() as conn:
            conn.execute('UPDATE import_batches SET created=?',(time.time()-1801,))
        self.assertEqual(self.a.get(path).status_code,404)
        self.assertEqual(self.app.extensions['finance']['records'].list(1),[])

    def test_invalid_selection_and_batch_rolls_back(self):
        self.register(self.a,'alice')
        path = self.upload(self.csv('2026-01-01,expense,1.20,coffee,', '2026-01-02,expense,2.00,bus,')).headers['Location']
        token = path.rsplit('/',1)[1]
        imports = self.app.extensions['finance']['imports']
        with self.assertRaises(ValidationError):
            imports.confirm(1,token,['99'],{})
        with self.assertRaises(ValidationError):
            imports.confirm(1,token,['0','1'],{'0':'Food','1':'Invalid'})
        self.assertEqual(self.app.extensions['finance']['records'].list(1),[])
        self.assertIsNotNone(imports.get(1,token))
        self.assertEqual(imports.confirm(1,token,['0','0'],{'0':'Food'}),(1,0))

    def test_file_limits_headers_encoding_and_quoted_fields(self):
        for text in [b'',b'\xff',b'a'*1048577,b'date,date\n1,2', b'date,kind,amount,description\n"unfinished']:
            with self.subTest(text=text[:20]),self.assertRaises(ValidationError):
                preview_csv(text,[])
        text = 'date,kind,amount,description\n2026-01-01,expense,2.00,"coffee, lunch"\n'
        rows = preview_csv(('\ufeff'+text).encode(),[])
        self.assertEqual(rows[0]['values']['description'],'coffee, lunch')
        with self.assertRaises(ValidationError):
            preview_csv(('date,kind,amount,description\n'+'2026-01-01,expense,2.00,lunch\n'*501).encode(),[])
        malformed = preview_csv(b'date,kind,amount,description\n2026-01-01,expense,1\n',[])
        self.assertTrue(malformed[0]['error'])

    def test_rules_ambiguity_word_boundaries_and_manual_choice(self):
        self.assertEqual(suggest_category('GROCERY purchase','expense')[0],'Food')
        self.assertEqual(suggest_category('gastronomy','expense')[0],'Other')
        self.assertEqual(suggest_category('coffee and bus','expense')[0],'Other')
        self.assertEqual(suggest_category('payroll','income')[0],'Salary')
        self.register(self.a,'alice')
        self.add(self.a,category='Automatic',description='Coffee')
        self.add(self.a,category='Education',description='Coffee')
        rows = self.app.extensions['finance']['records'].list(1)
        self.assertEqual([r.category for r in rows],['Education','Food'])

    def test_encrypted_preview_and_safe_html(self):
        self.register(self.a,'alice')
        path = self.upload(self.csv('2026-01-01,expense,1.20,<script>secret-example</script>,')).headers['Location']
        self.assertNotIn('<script>', self.a.get(path).text)
        db = self.app.extensions['finance']['database']
        with db.connect() as conn:
            blob = conn.execute('SELECT payload FROM import_batches').fetchone()[0]
        self.assertNotIn(b'secret-example',blob)
