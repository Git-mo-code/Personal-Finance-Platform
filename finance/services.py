import re
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from .categorization import suggest_category
from .models import ValidationError, validate_transaction


class AccountService:
    def __init__(self, repository):
        self.repository = repository
        self.dummy_hash = generate_password_hash('not-a-user-password')

    def register(self, username, password):
        username = username.strip().lower()
        if not re.fullmatch(r'[a-z0-9_]{3,30}', username):
            raise ValidationError('Username: 3–30 letters, numbers or underscores.')
        if not 12 <= len(password) <= 128:
            raise ValidationError('Use a password between 12 and 128 characters.')
        try:
            return self.repository.create(username, generate_password_hash(password))
        except sqlite3.IntegrityError:
            raise ValidationError('That username is already taken.')

    def authenticate(self, username, password):
        user = self.repository.find(username.strip().lower())
        if len(password) > 128:
            return None
        valid = check_password_hash(user['password_hash'] if user else self.dummy_hash, password)
        return user['user_id'] if user and valid else None


class TransactionService:
    def __init__(self, repository):
        self.repository = repository

    def save(self, user_id, fields, transaction_id=None):
        fields = dict(fields)
        if fields.get('category') == 'Automatic':
            fields['category'], _ = suggest_category(fields.get('description', ''), fields.get('kind', ''))
        values = validate_transaction(fields)
        if transaction_id is None:
            return self.repository.create(user_id, values)
        if not self.repository.update(user_id, transaction_id, values):
            raise LookupError('Transaction not found.')
        return transaction_id

    def summary(self, transactions):
        income = sum(t.amount_cents for t in transactions if t.kind == 'income')
        expense = sum(t.amount_cents for t in transactions if t.kind == 'expense')
        return dict(income=income, expense=expense, net=income-expense)
