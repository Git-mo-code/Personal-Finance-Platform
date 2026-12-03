"""Start a loopback demo with a simulated Gemini failure and disposable data."""
import csv
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from finance.ai_insights import AIUnavailable
from finance.web import create_app


class SimulatedUnavailableProvider:
    ready = True

    def generate(self, summary):
        raise AIUnavailable('authentication')


def main():
    with TemporaryDirectory(prefix='finance-failure-demo-') as directory:
        app = create_app(directory, ai_adapter=SimulatedUnavailableProvider())
        app.config.update(SESSION_COOKIE_NAME='finance_failure_demo', SESSION_COOKIE_SECURE=False)
        services = app.extensions['finance']
        user_id = services['accounts'].register('failure_demo', 'synthetic-demo-only')
        with Path(__file__).with_name('examples').joinpath('december_demo.csv').open() as file:
            for row in csv.DictReader(file):
                if row['date'] <= date.today().isoformat():
                    services['transactions'].save(user_id, row)
        services['planning'].save_budget(user_id, {'month': '2026-12', 'category': 'Food', 'amount': '60'})
        print('Simulated Gemini authentication error; no provider call.', flush=True)
        print('http://127.0.0.1:5007/insights?month=2026-12', flush=True)
        print('Disposable account: failure_demo / synthetic-demo-only', flush=True)
        app.run(host='127.0.0.1', port=5007, debug=False)


if __name__ == '__main__':
    main()
