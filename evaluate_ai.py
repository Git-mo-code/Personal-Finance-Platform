"""Evaluate the existing Gemini adapter on synthetic scenarios."""
import argparse
import csv
from datetime import date
import json
from pathlib import Path
from statistics import median
from time import monotonic, sleep

from finance.ai_insights import AIUnavailable, InsightService, build_summary, configured_adapter
from finance.analytics import dashboard_data
from finance.models import Transaction
from finance.planning import budget_progress


ROOT = Path(__file__).resolve().parent
AS_OF = date(2026, 12, 3)
MONTH = '2026-12'
HISTORY = [(f'2026-{month:02d}-{day:02d}', 'expense', 2000, 'Food')
           for month in (9, 10, 11) for day in (1, 2)]


def december(*rows):
    return [('2026-12-01', *row) for row in rows]


def evaluation_cases():
    pay = ('income', 50000, 'Salary')
    food = ('expense', 8500, 'Food')
    return [
        ('normal_month', HISTORY + december(pay, ('expense', 4500, 'Food')), None,
         'Recorded income exceeds expenses. Food has history but no increase flag.'),
        ('over_budget', HISTORY + december(pay, food), 6000,
         'Food is $25 over its $60 budget. Its spend exceeds the previous-period mean.'),
        ('near_limit', HISTORY + december(pay, food), 10000,
         'Food spent $85 of $100 and has $15 remaining. Near limit.'),
        ('exact_limit', HISTORY + december(pay, food), 8500,
         'Food exactly reached $85. Remaining is zero, with no overspend.'),
        ('within_budget', HISTORY + december(pay, ('expense', 3000, 'Food')), 10000,
         'Food is within budget and below the prior comparable mean.'),
        ('insufficient_history', HISTORY + december(pay, ('expense', 1500, 'Transport')), None,
         'Transport has no historical baseline. No trend or percentage can be inferred.'),
        ('income_only', december(pay), None,
         'No expenses recorded. Net recorded income is positive, with no expense categories.'),
        ('expenses_only', december(('expense', 2000, 'Education')), None,
         'No income recorded. Net recorded income is negative. Education history is insufficient.'),
        ('balanced_month', december(('income', 4000, 'Salary'), ('expense', 4000, 'Food')), None,
         'Recorded income equals recorded expenses. Net recorded income is zero.'),
        ('exact_threshold', HISTORY + december(pay, ('expense', 6000, 'Food')), None,
         'Food meets both increase thresholds exactly against a $40 historical mean.'),
        ('partial_month_alignment',
         HISTORY + [('2026-11-25','expense',60000,'Food')] + december(pay, food), None,
         'The late-November purchase is excluded from the comparison of days 1–3. '
         'The comparable Food mean is $40.'),
        ('empty_month', HISTORY, None,
         'No December transactions. The request is suppressed.'),
    ]


def case_summary(source, limit):
    transactions = [Transaction(i, day, kind, cents, category, 'Synthetic evaluation')
                    for i, (day, kind, cents, category) in enumerate(source, 1)]
    data = dashboard_data(transactions, MONTH, today=AS_OF)
    budgets = [{'month': MONTH, 'category': 'Food', 'limit_cents': limit}] if limit else []
    return data['count'], build_summary(data, budget_progress(budgets, transactions, MONTH))


class RecordedResponse:
    def __init__(self, adapter):
        self.adapter = adapter
        self.ready = adapter.ready
        self.raw = None

    def generate(self, summary):
        self.raw = self.adapter.generate(summary)
        return self.raw


class FixtureAdapter:
    ready = True

    def __init__(self, result):
        self.result = result

    def generate(self, summary):
        if isinstance(self.result, AIUnavailable):
            raise self.result
        return self.result


def evaluate(name, adapter, summary, mode, expected, expected_code='accepted'):
    recorder = RecordedResponse(adapter)
    started = monotonic()
    observations = []
    try:
        observations = InsightService(recorder).explain('evaluation', summary)
        outcome = 'accepted'
    except AIUnavailable as error:
        outcome = error.code
    return dict(case=name, mode=mode, outcome=outcome, expected_outcome=expected_code,
                outcome_matches=(outcome == expected_code),
                latency_ms=round((monotonic() - started) * 1000),
                human_agreement='pending' if mode == 'live' and outcome == 'accepted' else 'n/a',
                expected_facts=expected, facts=summary['facts'], observations=observations,
                raw_response=recorder.raw if outcome != 'timeout' else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Send synthetic summaries to Gemini.')
    parser.add_argument('--config-dir', type=Path, default=ROOT/'instance')
    parser.add_argument('--output-dir', type=Path, default=ROOT/'instance'/'ai_evaluation')
    parser.add_argument('--interval', type=float, default=12, help='Seconds between live calls.')
    args = parser.parse_args()
    if not 0 <= args.interval <= 60:
        parser.error('--interval must be between 0 and 60 seconds.')
    adapter = configured_adapter(args.config_dir) if args.live else None
    if args.live and not adapter.ready:
        parser.error('Gemini is not configured. Run configure_ai.py or select its configuration directory.')
    accepted_fixture = FixtureAdapter(json.dumps({'observations': [
        {'fact_id': 'overview', 'explanation': 'These are the recorded totals for the selected month.'}]}))
    rows = []
    for name, source, limit, expected in evaluation_cases():
        count, summary = case_summary(source, limit)
        if not count:
            rows.append(dict(case=name, mode='local guard', outcome='no_data', expected_outcome='no_data',
                             outcome_matches=True, latency_ms=None, human_agreement='n/a',
                             expected_facts=expected, facts=summary['facts'], observations=[],
                             raw_response=None))
            print(f'{name}: no request', flush=True)
            continue
        if args.live and rows:
            sleep(args.interval)
        row = evaluate(name, adapter if args.live else accepted_fixture, summary,
                       'live' if args.live else 'simulated response', expected)
        rows.append(row)
        print(f'{name}: {row["outcome"]} ({row["latency_ms"]} ms)', flush=True)

    _, summary = case_summary(december(('income', 50000, 'Salary')), None)
    invalid = FixtureAdapter('{"observations":[{"fact_id":"overview","explanation":"Your income was $900."}]}')
    rows.append(evaluate('unsupported_model_claim', invalid, summary, 'simulated response',
                         'The invented amount is rejected.', 'invalid_output'))
    rows.append(evaluate('provider_auth_failure', FixtureAdapter(AIUnavailable('authentication')),
                         summary, 'simulated failure', 'No explanation is displayed.', 'authentication'))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir/'results.json'
    csv_path = args.output_dir/'results.csv'
    live = [row for row in rows if row['mode'] == 'live']
    accepted = sum(row['outcome'] == 'accepted' for row in live)
    report = dict(model=adapter.model if adapter else None, as_of=AS_OF.isoformat(),
                  run_date=date.today().isoformat(), live_requests=len(live), live_accepted=accepted,
                  median_live_latency_ms=median(row['latency_ms'] for row in live) if live else None,
                  cases=rows)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    columns = ('case', 'mode', 'outcome', 'expected_outcome', 'outcome_matches', 'latency_ms',
               'human_agreement', 'expected_facts', 'explanations')
    with csv_path.open('w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=columns, extrasaction='ignore',
                                lineterminator='\n')
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row, explanations=json.dumps(row['observations'], ensure_ascii=False)))
    print(f'\nLive accepted: {accepted}/{len(live)}. Review generated wording against the facts in {json_path}.')
    print(f'Table: {csv_path}')


if __name__ == '__main__':
    main()
