from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
import re


CATEGORIES = ('Food', 'Housing', 'Transport', 'Education', 'Entertainment',
              'Health', 'Shopping', 'Salary', 'Other')


class ValidationError(ValueError):
    pass


@dataclass(frozen=True)
class Transaction:
    transaction_id: int
    date: str
    kind: str
    amount_cents: int
    category: str
    description: str


def validate_transaction(fields):
    day = fields.get('date', '').strip()
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
            raise ValueError()
        parsed = date.fromisoformat(day)
        if parsed > date.today():
            raise ValueError()
    except ValueError:
        raise ValidationError('Enter a valid transaction date, no later than today.')
    kind = fields.get('kind', '')
    if kind not in ('income', 'expense'):
        raise ValidationError('Choose income or expense.')
    raw = fields.get('amount', '').strip()
    if not re.fullmatch(r'\d{1,9}(?:\.\d{1,2})?', raw):
        raise ValidationError('Enter a positive USD amount with at most two decimal places.')
    try:
        amount = Decimal(raw)
    except InvalidOperation:
        raise ValidationError('Enter a valid amount.')
    if not Decimal('0') < amount <= Decimal('999999999.99'):
        raise ValidationError('The amount must be greater than zero and at most 999999999.99.')
    category = fields.get('category', '')
    if category not in CATEGORIES:
        raise ValidationError('Choose a listed category.')
    description = fields.get('description', '').strip()
    if len(description) > 200:
        raise ValidationError('Description must be 200 characters or fewer.')
    return dict(date=day, kind=kind, amount_cents=int(amount * 100),
                category=category, description=description)
