import re
import sqlite3
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from PIL import Image
from werkzeug.security import generate_password_hash
from werkzeug.test import Client, EnvironBuilder
from werkzeug.wrappers import Response

from finance.web import create_app


OLD = 'synthetic-password-old'
NEW = 'synthetic-password-new'
EMAIL = 'test-user@example.test'


class Outbox:
    ready = True

    def __init__(self):
        self.messages = []

    def send(self, address, purpose, code):
        self.messages.append((address, purpose, code))


class AccountSettingsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.mailer = Outbox()
        self.app = create_app(self.directory, mailer=self.mailer)
        self.a = Client(self.app, Response)
        self.b = Client(self.app, Response)
        self.assertEqual(self.post(self.a, '/register', username='alice', password=OLD).status_code, 302)

    def post(self, client, path, **data):
        page = client.get('/settings' if path == '/logout' else path)
        token = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
        return client.post(path, data=dict(data, csrf=token))

    def upload_photo(self, token, payload, filename):
        builder = EnvironBuilder('/settings/avatar', method='POST',
                                 data={'csrf':token, 'photo':(BytesIO(payload), filename)})
        try:
            environ = builder.get_environ()
            try:
                return self.a.open(environ)
            finally:
                environ['wsgi.input'].close()
        finally:
            builder.close()

    def enroll_email(self):
        response = self.post(self.a, '/settings', action='send_email', current_password=OLD, email=EMAIL)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.mailer.messages[-1][0], EMAIL)
        code = self.mailer.messages[-1][2]
        return self.post(self.a, '/settings', action='verify_email', code=code)

    def test_avatar_is_owner_scoped_and_requires_csrf(self):
        self.assertEqual(self.b.get('/settings').status_code, 302)
        self.assertEqual(self.a.post('/settings', data={'action':'avatar','avatar':'star'}).status_code, 400)
        self.assertEqual(self.post(self.a, '/settings', action='avatar', avatar='star').status_code, 302)
        self.assertIn('avatar-star', self.a.get('/').text)
        self.post(self.b, '/register', username='bob', password=OLD)
        self.assertNotIn('avatar-star', self.b.get('/').text)
        self.assertEqual(self.post(self.b, '/settings', action='avatar', avatar='unlisted').status_code, 400)

    def test_local_photo_is_resized_stripped_encrypted_and_private(self):
        original = BytesIO()
        exif = Image.Exif()
        exif[270] = 'synthetic camera metadata'
        Image.new('RGB', (640, 480), color='blue').save(original, 'JPEG', exif=exif)
        photo = original.getvalue() + b'\0' * (3 * 1024 * 1024)
        self.assertEqual(self.a.post('/settings/avatar', data={}).status_code, 400)
        token = re.search(r'name="csrf" value="([^"]+)"', self.a.get('/settings').text).group(1)
        response = self.upload_photo(token, photo, 'photo.jpg')
        self.assertEqual(response.status_code, 302)
        self.assertIn('class="avatar avatar-photo"', self.a.get('/settings').text)
        shown = self.a.get('/settings/avatar')
        self.assertEqual(shown.mimetype, 'image/png')
        self.assertEqual(shown.headers['Cache-Control'], 'no-store')
        with Image.open(BytesIO(shown.data)) as image:
            self.assertEqual(image.size, (256, 256))
            self.assertEqual(len(image.getexif()), 0)
        db = self.app.extensions['finance']['database']
        with db.connect() as connection:
            payload = connection.execute('SELECT avatar_image FROM users').fetchone()[0]
            self.assertNotEqual(payload, shown.data)
            self.assertEqual(db.cipher.decrypt(payload), shown.data)
        self.assertEqual(self.b.get('/settings/avatar').status_code, 302)
        self.post(self.b, '/register', username='bob', password=OLD)
        self.assertEqual(self.b.get('/settings/avatar').status_code, 404)
        self.post(self.a, '/settings', action='avatar', avatar='star')
        self.assertEqual(self.a.get('/settings/avatar').status_code, 404)
        with db.connect() as connection:
            self.assertIsNone(connection.execute("SELECT avatar_image FROM users WHERE username='alice'").fetchone()[0])

    def test_avatar_rejects_unsupported_content_and_oversized_request(self):
        token = re.search(r'name="csrf" value="([^"]+)"', self.a.get('/settings').text).group(1)
        for payload, status in ((b'<svg xmlns="http://www.w3.org/2000/svg"/>', 400),
                                (b'x' * (8 * 1024 * 1024 + 70_000), 413)):
            response = self.upload_photo(token, payload, 'image.png')
            self.assertEqual(response.status_code, status)
            self.assertEqual(self.a.get('/settings/avatar').status_code, 404)

    def test_display_name_and_start_page_are_saved_and_scoped(self):
        self.assertEqual(self.post(self.a, '/settings', action='preferences',
                                   display_name='文龙 & friends', start_page='dashboard').status_code, 302)
        self.assertIn('文龙 &amp; friends', self.a.get('/').text)
        self.assertEqual(self.post(self.a, '/settings', action='preferences',
                                   display_name='Alice', start_page='https://other.test').status_code, 400)
        self.assertEqual(self.post(self.b, '/login', username='alice', password=OLD).location, '/dashboard')
        self.post(self.b, '/logout')
        self.post(self.b, '/register', username='bob', password=OLD)
        self.assertNotIn('文龙', self.b.get('/').text)
        self.post(self.b, '/logout')
        self.assertEqual(self.post(self.b, '/login', username='bob', password=OLD).location, '/')

    def test_authenticated_change_requires_current_password_and_revokes_other_sessions(self):
        self.post(self.b, '/login', username='alice', password=OLD)
        self.assertEqual(self.post(self.a, '/settings', action='password', current_password='wrong',
                                   password=NEW, confirmation=NEW).status_code, 400)
        self.assertEqual(self.post(self.a, '/settings', action='password', current_password=OLD,
                                   password=NEW, confirmation=NEW).status_code, 302)
        self.assertEqual(self.a.get('/settings').status_code, 200)
        self.assertEqual(self.b.get('/settings').status_code, 302)
        self.assertIn('incorrect', self.post(self.b, '/login', username='alice', password=OLD).text)
        self.assertEqual(self.post(self.b, '/login', username='alice', password=NEW).status_code, 302)

    def test_recovery_requires_verified_email_and_code_is_private_single_use(self):
        unknown = self.post(self.b, '/forgot-password', email=EMAIL)
        self.assertEqual(unknown.status_code, 302)
        self.assertEqual(self.mailer.messages, [])
        self.assertEqual(self.enroll_email().status_code, 302)
        email_code = self.mailer.messages[-1][2]
        self.assertEqual(self.post(self.a, '/settings', action='verify_email', code=email_code).status_code, 400)
        self.assertEqual(self.post(self.b, '/forgot-password', email=EMAIL).location, unknown.location)
        code = self.mailer.messages[-1][2]
        self.assertNotIn(code, self.b.get('/reset-password').text)
        db = self.app.extensions['finance']['database']
        with db.connect() as connection:
            self.assertNotEqual(connection.execute('SELECT reset_code_hash FROM users').fetchone()[0], code)
        self.post(self.b, '/forgot-password', email=EMAIL)
        self.assertEqual(len(self.mailer.messages), 2)
        fields = dict(email=EMAIL, code=code, password=NEW, confirmation=NEW)
        self.assertEqual(self.post(self.b, '/reset-password', **fields).status_code, 302)
        self.assertEqual(self.a.get('/settings').status_code, 302)
        self.assertEqual(self.post(self.b, '/reset-password', **fields).status_code, 400)
        self.assertEqual(self.post(self.b, '/login', username='alice', password=NEW).status_code, 302)

    def test_expired_reset_cannot_change_password(self):
        self.enroll_email()
        self.post(self.b, '/forgot-password', email=EMAIL)
        code = self.mailer.messages[-1][2]
        with patch('finance.services.time.time', return_value=10**10):
            self.assertEqual(self.post(self.b, '/reset-password', email=EMAIL, code=code,
                                       password=NEW, confirmation=NEW).status_code, 400)
        self.assertEqual(self.post(self.b, '/login', username='alice', password=OLD).status_code, 302)

    def test_legacy_user_table_migrates_without_new_tables_or_password_change(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path/'encryption.key').write_bytes(Fernet.generate_key())
            with sqlite3.connect(path/'finance.sqlite3') as db:
                db.execute('CREATE TABLE users (user_id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL)')
                db.execute('INSERT INTO users(username,password_hash) VALUES (?,?)', ('legacy', generate_password_hash(OLD)))
            app = create_app(path, mailer=self.mailer)
            client = Client(app, Response)
            self.assertEqual(self.post(client, '/login', username='legacy', password=OLD).status_code, 302)
            self.assertIn('Add a verified address', client.get('/settings').text)
            with app.extensions['finance']['database'].connect() as db:
                rows = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
                self.assertEqual({row[0] for row in rows}, {'users','transactions','plans','import_batches'})
