from datetime import date, timedelta
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
from werkzeug.test import Client
from werkzeug.wrappers import Response
from finance.models import validate_transaction, ValidationError
from finance.web import create_app


class FoundationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = create_app(self.temp.name)
        self.app.config['TESTING'] = True
        self.a = Client(self.app, Response)
        self.b = Client(self.app, Response)
        self.fields = dict(date=date.today().isoformat(), kind='expense', amount='12.34',
                           category='Food', description='Synthetic lunch example')

    def token(self, client, page='/'):
        response = client.get(page)
        return re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)

    def register(self, client, name):
        return client.post('/register', data=dict(username=name, password='sample-password-123',
                                                 csrf=self.token(client, '/register')))

    def add(self, client, **changes):
        values = dict(self.fields, **changes)
        return client.post('/transactions/new', data=dict(values, csrf=self.token(client)))

    def test_sign_in_pages_have_colour_switch_without_inline_code(self):
        # The pattern background and colour button exist only on the sign-in,
        # create-account and password-recovery pages, and use an external script
        # so the Content-Security-Policy allows it.
        for path in ('/login', '/register', '/forgot-password', '/reset-password'):
            page = self.a.get(path).text
            self.assertIn('<body class="auth">', page)
            self.assertIn('id="theme-button"', page)
            self.assertIn('src="/static/theme.js"', page)
            self.assertNotRegex(page, r'<script(?![^>]*\bsrc=)')
            self.assertNotRegex(page, r'\sstyle=')
        for name in ('theme.js', 'logo-pattern.svg', 'logo-pattern-orange.svg', 'logo-pattern-cream.svg',
                     'logo-pattern-olive.svg', 'logo-pattern-blue.svg', 'logo-pattern-burgundy.svg'):
            response = self.a.get('/static/' + name)
            self.assertEqual(response.status_code, 200, name)
            response.close()
        self.register(self.a, 'alice')
        self.assertNotIn('theme-button', self.a.get('/').text)

    def test_signup_login_logout_and_password_hash(self):
        self.assertEqual(self.a.get('/').status_code, 302)
        self.assertEqual(self.register(self.a, 'alice').status_code, 302)
        self.assertIn('alice', self.a.get('/').text)
        stored = self.app.extensions['finance']['users'].find('alice')['password_hash']
        self.assertNotEqual(stored, 'sample-password-123')
        self.assertNotIn('password_hash', self.a.get('/').text)
        self.a.post('/logout', data={'csrf': self.token(self.a)})
        self.assertEqual(self.a.get('/').status_code, 302)
        response = self.a.post('/login', data=dict(username='alice', password='wrong', csrf=self.token(self.a, '/login')))
        self.assertIn('incorrect', response.text)
        response = self.a.post('/login', data=dict(username='ALICE', password='sample-password-123', csrf=self.token(self.a, '/login')))
        self.assertEqual(response.status_code, 302)

    def test_account_validation(self):
        response = self.a.post('/register', data=dict(username='alice', password='short', csrf=self.token(self.a, '/register')))
        self.assertEqual(response.status_code, 400)
        self.register(self.a, 'alice')
        self.assertEqual(self.register(self.b, 'ALICE').status_code, 400)

    def test_transaction_create_edit_delete_and_exact_totals(self):
        self.register(self.a, 'alice')
        self.add(self.a, amount='0.10')
        self.add(self.a, amount='0.20')
        self.add(self.a, kind='income', amount='1.00', category='Salary')
        ext = self.app.extensions['finance']
        rows = ext['records'].list(1)
        self.assertEqual(ext['transactions'].summary(rows), {'income':100, 'expense':30, 'net':70})
        response = self.a.post('/transactions/1/edit', data=dict(self.fields, amount='0.40', csrf=self.token(self.a)))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ext['records'].get(1, 1).amount_cents, 40)
        self.assertEqual(self.a.get('/transactions/1/delete').status_code, 200)
        self.assertIsNotNone(ext['records'].get(1, 1))  # GET is confirmation only.
        self.assertEqual(self.a.post('/transactions/1/delete', data={'csrf':self.token(self.a)}).status_code, 302)
        self.assertIsNone(ext['records'].get(1, 1))

    def test_other_user_cannot_read_edit_delete(self):
        self.register(self.a, 'alice')
        self.add(self.a)
        self.register(self.b, 'bob')
        self.assertNotIn('Synthetic lunch example', self.b.get('/').text)
        for action in ['edit', 'delete']:
            path = f'/transactions/1/{action}'
            self.assertEqual(self.b.get(path).status_code, 404)
            self.assertEqual(self.b.post(path, data=dict(self.fields, csrf=self.token(self.b))).status_code, 404)
        self.assertEqual(self.app.extensions['finance']['records'].get(1, 1).amount_cents, 1234)

    def test_missing_csrf_does_not_write(self):
        self.register(self.a, 'alice')
        self.assertEqual(self.a.post('/transactions/new', data=self.fields).status_code, 400)
        self.assertEqual(self.app.extensions['finance']['records'].list(1), [])

    def test_invalid_values(self):
        for amount in ['0', '-1', 'NaN', 'Infinity', '0.001', '1e2', '1000000000', 'abc']:
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                validate_transaction(dict(self.fields, amount=amount))
        for field, value in [('date', '2026-02-30'), ('date', (date.today()+timedelta(days=1)).isoformat()),
                             ('kind','transfer'), ('category','Invalid'), ('description','x'*201)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                validate_transaction(dict(self.fields, **{field:value}))

    def test_persistence_and_encrypted_payload(self):
        self.register(self.a, 'alice')
        self.add(self.a)
        with sqlite3.connect(Path(self.temp.name)/'finance.sqlite3') as db:
            payload = db.execute('SELECT payload FROM transactions').fetchone()[0]
        self.assertNotIn(b'Synthetic lunch example', payload)
        self.assertNotIn(b'amount_cents', payload)
        restarted = create_app(self.temp.name)
        self.assertEqual(restarted.extensions['finance']['records'].get(1,1).description, 'Synthetic lunch example')
        client = Client(restarted, Response)
        response = client.post('/login', data=dict(username='alice', password='sample-password-123', csrf=self.token(client, '/login')))
        self.assertEqual(response.status_code,302)
        self.assertIn('Synthetic lunch example',client.get('/').text)

    def test_missing_key_fails_without_replacing_it(self):
        key = Path(self.temp.name)/'encryption.key'
        key.unlink()
        with self.assertRaises(RuntimeError):
            create_app(self.temp.name)
        self.assertFalse(key.exists())

    def test_tampered_ciphertext_shows_storage_error(self):
        self.register(self.a, 'alice')
        self.add(self.a)
        with sqlite3.connect(Path(self.temp.name)/'finance.sqlite3') as db:
            db.execute('UPDATE transactions SET payload=?', (b'not-encrypted-data',))
        response = self.a.get('/')
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('Traceback', response.text)

    def test_html_is_escaped_and_favicon_does_not_break_login(self):
        csrf = self.token(self.a, '/register')
        self.a.get('/favicon.ico')
        response = self.a.post('/register', data=dict(username='alice', password='sample-password-123', csrf=csrf))
        self.assertEqual(response.status_code, 302)
        self.add(self.a, description='<script>alert(1)</script>')
        response = self.a.get('/')
        self.assertNotIn('<script>alert(1)</script>', response.text)
        self.assertIn('&lt;script&gt;', response.text)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')


if __name__ == '__main__':
    unittest.main()
