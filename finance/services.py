import re
import sqlite3
import hashlib
import secrets
import time
from werkzeug.security import generate_password_hash, check_password_hash
from .categorization import suggest_category
from .models import ValidationError, validate_transaction


AVATARS = {'initial': 'Initial', 'leaf': 'Leaf', 'star': 'Star',
           'moon': 'Moon', 'gem': 'Gem'}
START_PAGES = {'home': 'Transactions', 'dashboard': 'Dashboard'}
CODE_TTL = 15 * 60
RESEND_INTERVAL = 60


def recovery_address(value):
    email = value.strip().lower()
    if len(email) <= 254 and re.fullmatch(
            r"[a-z0-9][a-z0-9.!#$%&'*+/=?^_`{|}~-]{0,63}@[a-z0-9.-]+\.[a-z]{2,63}", email):
        return email
    return None


def code_digest(code):
    return hashlib.sha256(code.encode('ascii')).hexdigest()


def submitted_digest(code):
    code = code.strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}', code):
        raise ValidationError('Invalid or expired code. Request a new code and try again.')
    return code_digest(code)


def new_password_hash(password, confirmation):
    if not 12 <= len(password) <= 128:
        raise ValidationError('Use a password between 12 and 128 characters.')
    if password != confirmation:
        raise ValidationError('The new passwords do not match.')
    return generate_password_hash(password)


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
        return (user['user_id'], user['session_version']) if user and valid else None

    def require_password(self, user, password):
        identity = (user['user_id'], user['session_version'])
        if self.authenticate(user['username'], password) != identity:
            raise ValidationError('Current password is incorrect.')

    def update_preferences(self, user_id, display_name, start_page):
        display_name = display_name.strip()
        if len(display_name) > 40 or any(not character.isprintable() for character in display_name):
            raise ValidationError('Use at most 40 printable characters for your display name.')
        if start_page not in START_PAGES:
            raise ValidationError('Choose Dashboard or Transactions as your start page.')
        self.repository.update_preferences(user_id, display_name, start_page)

    def change_password(self, user, current, password, confirmation):
        self.require_password(user, current)
        password_hash = new_password_hash(password, confirmation)
        if not self.repository.password_update(password_hash, user_id=user['user_id'],
                                               version=user['session_version']):
            raise ValidationError('Your session has changed. Sign in again.')
        return user['session_version'] + 1

    def send_email_verification(self, user, current, email, mailer):
        self.require_password(user, current)
        email = recovery_address(email)
        if not email:
            raise ValidationError('Enter a valid recovery email address.')
        if not mailer.ready:
            raise ValidationError('Email delivery is not available in this installation.')
        code = secrets.token_urlsafe(32)
        now = time.time()
        expires = now + CODE_TTL
        if not self.repository.stage_email(user['user_id'], user['session_version'], email,
                                           code_digest(code), expires, expires - RESEND_INTERVAL):
            raise ValidationError('Wait one minute before requesting another email code.')
        mailer.send(email, 'Verify your recovery email', code)

    def verify_email(self, user, code):
        digest = submitted_digest(code)
        try:
            updated = self.repository.verify_email(user['user_id'], user['session_version'],
                                                   digest, time.time())
        except sqlite3.IntegrityError:
            raise ValidationError('This email is already linked to an account.') from None
        if not updated:
            raise ValidationError('Invalid or expired code. Request a new code and try again.')

    def send_reset(self, email, mailer):
        email = recovery_address(email)
        if not email or not mailer.ready:
            return
        code = secrets.token_urlsafe(32)
        expires = time.time() + CODE_TTL
        if self.repository.stage_reset(email, code_digest(code), expires, expires - RESEND_INTERVAL):
            mailer.send(email, 'Reset your password', code)

    def reset_password(self, email, code, password, confirmation):
        email = recovery_address(email)
        digest = submitted_digest(code)
        message = 'Invalid or expired code. Request a new code and try again.'
        if not email or not self.repository.has_reset(email, digest, time.time()):
            raise ValidationError(message)
        password_hash = new_password_hash(password, confirmation)
        if not self.repository.password_update(password_hash, email=email, digest=digest,
                                               now=time.time()):
            raise ValidationError(message)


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
