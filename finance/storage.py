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
            return db.execute('SELECT user_id,username,password_hash FROM users WHERE username=?',
                              (username,)).fetchone()

    def get(self, user_id):
        with self.database.connect() as db:
            return db.execute('SELECT user_id,username FROM users WHERE user_id=?',
                              (user_id,)).fetchone()

    def create(self, username, password_hash):
        with self.database.connect() as db:
            return db.execute('INSERT INTO users(username,password_hash) VALUES (?,?)',
                              (username, password_hash)).lastrowid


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
