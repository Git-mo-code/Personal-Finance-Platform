"""Descriptive totals and a transparent spending rule, not financial advice."""
from calendar import monthrange
from datetime import date
from .models import CATEGORIES, ValidationError
from .planning import valid_month


def previous_months(month, count):
    year, number = map(int, month.split('-'))
    index = (year - 1) * 12 + number - 1
    result = []
    for offset in range(count, 0, -1):
        earlier = index - offset
        if earlier >= 0:
            result.append(f'{earlier // 12 + 1:04d}-{earlier % 12 + 1:02d}')
    return result


def spending_check(records, month, today):
    """Compare category totals with three earlier comparable periods.

    Need expenses in each period and >=5 historical category transactions.
    Flag >=50% AND >=$20 above the historical mean. Compare using integers,
    so rounding a displayed average never changes the decision.
    """
    history = previous_months(month, 3)
    partial = month == today.strftime('%Y-%m')
    periods = {}
    for prior in history:
        year, number = map(int, prior.split('-'))
        periods[prior] = min(today.day, monthrange(year, number)[1]) if partial else 31
    results = []
    for category in CATEGORIES:
        prior_totals = {period: 0 for period in history}
        prior_count = 0
        current = 0
        for record in records:
            if record.kind != 'expense' or record.category != category:
                continue
            period = record.date[:7]
            if period == month and (not partial or int(record.date[8:]) <= today.day):
                current += record.amount_cents
            elif period in periods and int(record.date[8:]) <= periods[period]:
                prior_totals[period] += record.amount_cents
                prior_count += 1
        if not current and not any(prior_totals.values()):
            continue
        total = sum(prior_totals.values())
        enough = len(history) == 3 and all(prior_totals.values()) and prior_count >= 5
        flagged = enough and current * 2 >= total and current * 3 - total >= 6000
        results.append(dict(category=category, current=current, history=prior_totals,
                            count=prior_count, enough=enough, flagged=flagged,
                            average=(total+1)//3 if enough else None,
                            increase_percent=(current*300-total*100)//total if enough else None,
                            status='Higher spending' if flagged else 'No increase flag' if enough else 'Insufficient history'))
    return dict(rows=results, partial=partial, day=today.day, history=history,
                flag_count=sum(row['flagged'] for row in results))


def dashboard_data(records, month, today=None):
    today = today or date.today()
    valid_month(month)
    if month > today.strftime('%Y-%m'):
        raise ValidationError('Choose the current month or an earlier month.')
    # Ignore future-dated input even when called outside validated storage.
    records = [record for record in records if record.date <= today.isoformat()]
    selected = [record for record in records if record.date[:7] == month]
    income = sum(record.amount_cents for record in selected if record.kind == 'income')
    expense = sum(record.amount_cents for record in selected if record.kind == 'expense')
    category_rows = []
    for category in CATEGORIES:
        total = sum(record.amount_cents for record in selected if record.kind == 'expense' and record.category == category)
        if total:
            category_rows.append(dict(category=category, total=total))
    category_rows.sort(key=lambda row: (-row['total'], row['category']))
    largest = max((row['total'] for row in category_rows), default=1)
    for row in category_rows:
        row['width'] = round(row['total'] * 440 / largest, 2)
        row['share'] = round(row['total'] * 100 / expense, 1)
    trend = []
    for period in previous_months(month, 5) + [month]:
        rows = [record for record in records if record.date[:7] == period]
        trend.append(dict(month=period,
                          income=sum(r.amount_cents for r in rows if r.kind == 'income'),
                          expense=sum(r.amount_cents for r in rows if r.kind == 'expense'),
                          count=len(rows)))
    largest = max([row[kind] for row in trend for kind in ('income','expense')] + [1])
    for row in trend:
        row['income_height'] = round(row['income'] * 160 / largest, 2)
        row['expense_height'] = round(row['expense'] * 160 / largest, 2)
    return dict(month=month, current_month=today.strftime('%Y-%m'),
                income=income, expense=expense, net=income-expense, count=len(selected),
                categories=category_rows, trend=trend,
                checks=spending_check(records, month, today))
