"""Monthly limits and manually recorded savings. All money uses integer cents."""
from datetime import date
from decimal import Decimal
import re
import uuid
from .models import CATEGORIES, ValidationError


def positive_cents(raw):
    raw = raw.strip()
    if not re.fullmatch(r'\d{1,9}(?:\.\d{1,2})?', raw) or Decimal(raw) <= 0:
        raise ValidationError('Enter a positive USD amount with at most two decimals (maximum 999999999.99).')
    return int(Decimal(raw) * 100)


def valid_month(raw):
    try:
        if not re.fullmatch(r'\d{4}-\d{2}', raw):
            raise ValueError()
        date.fromisoformat(raw + '-01')
    except ValueError:
        raise ValidationError('Choose a valid month.')
    return raw


def valid_day(raw):
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw):
            raise ValueError()
        date.fromisoformat(raw)
    except ValueError:
        raise ValidationError('Choose a valid date.')
    return raw


def budget_progress(budgets, transactions, month):
    totals = {}
    for record in transactions:
        if record.kind == 'expense' and record.date[:7] == month:
            totals[record.category] = totals.get(record.category, 0) + record.amount_cents
    rows = []
    for budget in budgets:
        if budget['month'] != month:
            continue
        spent = totals.get(budget['category'], 0)
        limit = budget['limit_cents']
        status = ('Over budget' if spent > limit else 'Limit reached' if spent == limit
                  else 'Near limit' if spent * 100 >= limit * 80 else 'Within budget')
        rows.append(dict(budget, spent=spent, remaining=limit-spent,
                         percent=spent*100//limit, status=status))
    return sorted(rows, key=lambda row: row['category'])


def goal_progress(goal):
    saved = sum(entry['amount_cents'] for entry in goal['contributions'])
    target = goal['target_cents']
    status = ('Reached' if saved >= target else
              'Overdue' if goal['due_date'] < date.today().isoformat() else 'In progress')
    return dict(goal, saved=saved, remaining=max(0, target-saved),
                percent=saved*100//target, status=status)


class PlanningService:
    def __init__(self, repository):
        self.repository = repository

    def budget_key(self, month, category):
        valid_month(month)
        if category not in CATEGORIES:
            raise ValidationError('Choose a listed category.')
        return month + ':' + category

    def save_budget(self, user_id, fields):
        month = fields.get('month', '')
        category = fields.get('category', '')
        key = self.budget_key(month, category)
        limit = positive_cents(fields.get('amount', ''))
        def change(plan):
            plan['budgets'][key] = dict(month=month, category=category, limit_cents=limit)
        self.repository.change(user_id, change)

    def delete_budget(self, user_id, month, category):
        key = self.budget_key(month, category)
        def change(plan):
            if key not in plan['budgets']:
                raise LookupError('Budget not found.')
            del plan['budgets'][key]
        self.repository.change(user_id, change)

    def get_goal(self, user_id, goal_id):
        goal = self.repository.read(user_id)['goals'].get(goal_id)
        if goal is None:
            raise LookupError('Goal not found.')
        return goal_progress(goal)

    def save_goal(self, user_id, fields, goal_id=None):
        name = fields.get('name', '').strip()
        if not 1 <= len(name) <= 80:
            raise ValidationError('Goal name must be 1–80 characters.')
        target = positive_cents(fields.get('amount', ''))
        due = valid_day(fields.get('due_date', ''))
        editing = goal_id is not None
        goal_id = goal_id or uuid.uuid4().hex
        def change(plan):
            if editing and goal_id not in plan['goals']:
                raise LookupError('Goal not found.')
            previous = plan['goals'].get(goal_id, {})
            plan['goals'][goal_id] = dict(id=goal_id, name=name, target_cents=target,
                                        due_date=due, contributions=previous.get('contributions', []))
        self.repository.change(user_id, change)
        return goal_id

    def delete_goal(self, user_id, goal_id):
        def change(plan):
            if goal_id not in plan['goals']:
                raise LookupError('Goal not found.')
            del plan['goals'][goal_id]
        self.repository.change(user_id, change)

    def contribute(self, user_id, goal_id, fields):
        amount = positive_cents(fields.get('amount', ''))
        day = valid_day(fields.get('date', ''))
        if day > date.today().isoformat():
            raise ValidationError('Contribution date cannot be in the future.')
        note = fields.get('note', '').strip()
        if len(note) > 200:
            raise ValidationError('Note must be 200 characters or fewer.')
        entry = dict(id=uuid.uuid4().hex, date=day, amount_cents=amount, note=note)
        def change(plan):
            if goal_id not in plan['goals']:
                raise LookupError('Goal not found.')
            plan['goals'][goal_id]['contributions'].append(entry)
        self.repository.change(user_id, change)

    def remove_contribution(self, user_id, goal_id, entry_id):
        def change(plan):
            goal = plan['goals'].get(goal_id)
            if not goal or not any(e['id'] == entry_id for e in goal['contributions']):
                raise LookupError('Contribution not found.')
            goal['contributions'] = [e for e in goal['contributions'] if e['id'] != entry_id]
        self.repository.change(user_id, change)
