from contextlib import contextmanager
import json
import os
import sqlite3
import secrets
import time
from cryptography.fernet import Fernet
from .models import Transaction


class Database:
    def __init__(self, path, encryption_key):
        self.path = path
        self.cipher = Fernet(encryption_key)
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS transactions (
                    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(user_id),
                    payload BLOB NOT NULL);
                CREATE INDEX IF NOT EXISTS transactions_owner ON transactions(user_id);
                CREATE TABLE IF NOT EXISTS plans (
                    user_id INTEGER PRIMARY KEY REFERENCES users(user_id),
                    payload BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS import_batches (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(user_id),
                    created REAL NOT NULL,
                    payload BLOB NOT NULL);
            ''')
            db.execute('BEGIN IMMEDIATE')
            columns = {row['name'] for row in db.execute('PRAGMA table_info(users)')}
            additions = {
                'email': 'TEXT',
                'avatar': "TEXT NOT NULL DEFAULT 'initial'",
                'avatar_image': 'BLOB',
                'display_name': "TEXT NOT NULL DEFAULT ''",
                'start_page': "TEXT NOT NULL DEFAULT 'home'",
                'session_version': 'INTEGER NOT NULL DEFAULT 0',
                'pending_email': 'TEXT',
                'email_code_hash': 'TEXT',
                'email_code_expires': 'REAL',
                'reset_code_hash': 'TEXT',
                'reset_code_expires': 'REAL',
            }
            for column, declaration in additions.items():
                if column not in columns:
                    db.execute(f'ALTER TABLE users ADD COLUMN {column} {declaration}')
            db.execute('CREATE UNIQUE INDEX IF NOT EXISTS users_verified_email ON users(email)')
        os.chmod(path, 0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()


class UserRepository:
    def __init__(self, database):
        self.database = database

    def find(self, username):
        with self.database.connect() as db:
            return db.execute('SELECT user_id,username,password_hash,session_version FROM users WHERE username=?',
                              (username,)).fetchone()

    def get(self, user_id):
        with self.database.connect() as db:
            return db.execute('''SELECT user_id,username,email,avatar,session_version,display_name,start_page
                                 FROM users WHERE user_id=?''',
                              (user_id,)).fetchone()

    def create(self, username, password_hash):
        with self.database.connect() as db:
            return db.execute('INSERT INTO users(username,password_hash) VALUES (?,?)',
                              (username, password_hash)).lastrowid

    def set_avatar(self, user_id, avatar):
        with self.database.connect() as db:
            db.execute('UPDATE users SET avatar=?,avatar_image=NULL WHERE user_id=?', (avatar, user_id))

    def set_avatar_photo(self, user_id, image):
        payload = self.database.cipher.encrypt(image)
        with self.database.connect() as db:
            db.execute("UPDATE users SET avatar='photo',avatar_image=? WHERE user_id=?",
                       (payload, user_id))

    def get_avatar_photo(self, user_id):
        with self.database.connect() as db:
            row = db.execute("SELECT avatar_image FROM users WHERE user_id=? AND avatar='photo'",
                             (user_id,)).fetchone()
        return self.database.cipher.decrypt(row['avatar_image']) if row and row['avatar_image'] else None

    def update_preferences(self, user_id, display_name, start_page):
        with self.database.connect() as db:
            db.execute('UPDATE users SET display_name=?,start_page=? WHERE user_id=?',
                       (display_name, start_page, user_id))

    def stage_email(self, user_id, version, email, digest, expires, available_before):
        with self.database.connect() as db:
            return db.execute(
                '''UPDATE users SET pending_email=?,email_code_hash=?,email_code_expires=?
                   WHERE user_id=? AND session_version=?
                     AND (email_code_expires IS NULL OR email_code_expires <= ?)''',
                (email, digest, expires, user_id, version, available_before)).rowcount == 1

    def verify_email(self, user_id, version, digest, now):
        with self.database.connect() as db:
            return db.execute(
                '''UPDATE users SET email=pending_email,pending_email=NULL,
                          email_code_hash=NULL,email_code_expires=NULL,
                          reset_code_hash=NULL,reset_code_expires=NULL
                   WHERE user_id=? AND session_version=? AND pending_email IS NOT NULL
                     AND email_code_hash=? AND email_code_expires > ?''',
                (user_id, version, digest, now)).rowcount == 1

    def stage_reset(self, email, digest, expires, available_before):
        with self.database.connect() as db:
            return db.execute(
                '''UPDATE users SET reset_code_hash=?,reset_code_expires=? WHERE email=?
                   AND (reset_code_expires IS NULL OR reset_code_expires <= ?)''',
                (digest, expires, email, available_before)).rowcount == 1

    def has_reset(self, email, digest, now):
        with self.database.connect() as db:
            return db.execute(
                'SELECT 1 FROM users WHERE email=? AND reset_code_hash=? AND reset_code_expires>?',
                (email, digest, now)).fetchone() is not None

    def password_update(self, password_hash, *, user_id=None, version=None, email=None, digest=None, now=None):
        # This UPDATE also consumes the reset code and revokes the previous sessions.
        condition = 'user_id=? AND session_version=?'
        params = (user_id, version)
        if email is not None:
            condition = 'email=? AND reset_code_hash=? AND reset_code_expires > ?'
            params = (email, digest, now)
        with self.database.connect() as db:
            return db.execute(
                '''UPDATE users SET password_hash=?,session_version=session_version+1,
                          reset_code_hash=NULL,reset_code_expires=NULL,
                          pending_email=NULL,email_code_hash=NULL,email_code_expires=NULL
                   WHERE ''' + condition, (password_hash, *params)).rowcount == 1


class TransactionRepository:
    def __init__(self, database):
        self.database = database

    def _encode(self, user_id, values):
        # Authenticate the owner inside the encrypted payload as well as in SQL.
        return self.database.cipher.encrypt(json.dumps(dict(values, owner=user_id)).encode())

    def _decode(self, row, user_id):
        values = json.loads(self.database.cipher.decrypt(row['payload']))
        if values.pop('owner') != user_id:
            raise ValueError('Encrypted record owner mismatch')
        return Transaction(transaction_id=row['transaction_id'], **values)

    def list(self, user_id):
        with self.database.connect() as db:
            rows = db.execute('SELECT transaction_id,payload FROM transactions WHERE user_id=?',
                              (user_id,)).fetchall()
        return sorted((self._decode(row, user_id) for row in rows),
                      key=lambda t: (t.date, t.transaction_id), reverse=True)

    def get(self, user_id, transaction_id):
        with self.database.connect() as db:
            row = db.execute('SELECT transaction_id,payload FROM transactions WHERE user_id=? AND transaction_id=?',
                             (user_id, transaction_id)).fetchone()
        return self._decode(row, user_id) if row else None

    def create(self, user_id, values):
        with self.database.connect() as db:
            return db.execute('INSERT INTO transactions(user_id,payload) VALUES (?,?)',
                              (user_id, self._encode(user_id, values))).lastrowid

    def update(self, user_id, transaction_id, values):
        with self.database.connect() as db:
            return db.execute('UPDATE transactions SET payload=? WHERE user_id=? AND transaction_id=?',
                              (self._encode(user_id, values), user_id, transaction_id)).rowcount

    def delete(self, user_id, transaction_id):
        with self.database.connect() as db:
            return db.execute('DELETE FROM transactions WHERE user_id=? AND transaction_id=?',
                              (user_id, transaction_id)).rowcount


class ImportRepository:
    def __init__(self, database, records):
        self.database = database
        self.records = records

    def stage(self, user_id, rows):
        token = secrets.token_urlsafe(32)
        payload = self.database.cipher.encrypt(json.dumps(rows).encode())
        with self.database.connect() as db:
            db.execute('DELETE FROM import_batches WHERE created < ?', (time.time()-1800,))
            db.execute('INSERT INTO import_batches VALUES (?,?,?,?)',
                       (token, user_id, time.time(), payload))
        return token

    def get(self, user_id, token):
        with self.database.connect() as db:
            row = db.execute('SELECT payload FROM import_batches WHERE token=? AND user_id=? AND created>=?',
                             (token, user_id, time.time()-1800)).fetchone()
        return json.loads(self.database.cipher.decrypt(row['payload'])) if row else None

    def confirm(self, user_id, token, selected, categories, allow_duplicates=False):
        from .importing import fingerprint
        from .models import CATEGORIES, ValidationError
        from dataclasses import asdict
        with self.database.connect() as db:
            # Serialize the duplicate check, inserts and consumption of the preview.
            db.execute('BEGIN IMMEDIATE')
            batch = db.execute('SELECT payload FROM import_batches WHERE token=? AND user_id=? AND created>=?',
                               (token, user_id, time.time()-1800)).fetchone()
            if not batch:
                raise LookupError('Preview expired or already saved. Upload the CSV again.')
            rows = json.loads(self.database.cipher.decrypt(batch['payload']))
            valid = {str(i): row for i, row in enumerate(rows) if row['values'] is not None}
            if not selected or not set(selected).issubset(valid):
                raise ValidationError('Select at least one valid row from this preview.')
            stored = db.execute('SELECT transaction_id,payload FROM transactions WHERE user_id=?', (user_id,)).fetchall()
            seen = {fingerprint(asdict(self.records._decode(row, user_id))) for row in stored}
            count = skipped = 0
            for index in dict.fromkeys(selected):
                values = dict(valid[index]['values'])
                category = categories.get(index, values['category'])
                if category not in CATEGORIES:
                    raise ValidationError('Choose a listed category.')
                values['category'] = category
                key = fingerprint(values)
                if key in seen and not allow_duplicates:
                    skipped += 1
                    continue
                db.execute('INSERT INTO transactions(user_id,payload) VALUES (?,?)',
                           (user_id, self.records._encode(user_id, values)))
                seen.add(key)
                count += 1
            db.execute('DELETE FROM import_batches WHERE token=? AND user_id=?', (token, user_id))
        return count, skipped

    def discard(self, user_id, token):
        with self.database.connect() as db:
            db.execute('DELETE FROM import_batches WHERE token=? AND user_id=?', (token, user_id))


class PlanningRepository:
    """One encrypted planning document per user; serialized edits avoid lost writes."""
    def __init__(self, database):
        self.database = database

    def _read(self, db, user_id):
        row = db.execute('SELECT payload FROM plans WHERE user_id=?', (user_id,)).fetchone()
        if row is None:
            return dict(owner=user_id, budgets={}, goals={})
        plan = json.loads(self.database.cipher.decrypt(row['payload']))
        if plan['owner'] != user_id:
            raise ValueError('Encrypted plan owner mismatch')
        return plan

    def read(self, user_id):
        with self.database.connect() as db:
            return self._read(db, user_id)

    def change(self, user_id, operation):
        with self.database.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            plan = self._read(db, user_id)
            operation(plan)
            payload = self.database.cipher.encrypt(json.dumps(plan).encode())
            db.execute('INSERT INTO plans(user_id,payload) VALUES (?,?) '
                       'ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload', (user_id, payload))
