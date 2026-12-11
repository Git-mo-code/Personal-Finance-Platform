# Personal Finance and Budget Management Platform – AI Assisted

CSCI 4490 capstone. Wenlong Dong and Moustapha Fofana.

## Current status (December 10, 2026)

All nine feature issues (#1–#9) are closed and the final work was merged
through pull requests #10–#12. The release supports accounts, transaction
entry, CSV import with review, keyword categories, monthly budgets with
in-app alerts, savings goals, a monthly dashboard with an unusual-spending
check, and optional Google Gemini monthly explanations with consent,
validation and safe failure handling. All 54 automated tests pass.
Use synthetic data only. The interface uses USD only. Live AI requests and
reviewed outputs are recorded in [AI evaluation results](docs/AI_EVALUATION.md).
Category suggestions use keyword rules, not AI. Design diagrams are in
[docs/diagrams](docs/diagrams/).

## Install and run

Python 3.12 or newer:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5003 and choose **Create an account**. There is no default
account. Username: 3–30 letters/numbers/underscores; password: 12–128 characters.
Stop the server with Ctrl+C. Restarting does not reset saved records.

## CSV import and categories

Choose **Import CSV** on the home page and download the example. The format is
UTF-8, comma-separated, with `date,kind,amount,description` and optional
`category`. Dates are YYYY-MM-DD; kinds are `income` or `expense`; amounts are
positive USD, at most two decimals. Maximum 500 records / 1 MB. Bank exports
must first be converted to these columns; interactive bank-column mapping is
not implemented.

The preview shows row errors, editable categories and possible duplicates.
Valid nonduplicate rows are selected by default. Invalid rows cannot be saved;
fix them in the file and upload again, or save only the valid rows. Missing
categories use whole-word keyword rules; conflicting/no matches become Other.
Manual category choices take precedence. Adding an individual transaction also
offers Automatic classification; the saved result remains editable.

Duplicate comparison uses date, kind, cents and normalized description, excluding
category. It detects candidates, not guaranteed duplicates. Identical legitimate
purchases may be included by selecting them AND checking the override box. The
check runs again when saving. Selected rows save in one transaction; a preview
can be consumed only once. Cancel saves nothing. Previews are owner-scoped,
encrypted in the database and expire after 30 minutes. Expired preview rows are
removed on the next upload. Raw uploaded files are not retained.

## Budgets and savings goals

**Budgets:** choose a month and category, then save a positive USD limit. Saving
that same month/category updates its limit; budgets do not automatically repeat
into another month. Only expenses in the selected month/category count. Progress
is recalculated from current records, including CSV imports and later edits or
deletions. The Budgets page shows Near limit at 80%, Limit reached at exactly
100%, and Over budget above 100%. These are in-app indicators, not email/push
notifications. Remaining amounts can be negative when over budget. Remove a
budget through its confirmation page; removing it never deletes transactions.

**Goals:** create/edit a name, target amount and target date. Record positive
contributions dated no later than today. Removing a mistaken contribution
recalculates progress. Editing a goal preserves contributions, and a goal may
exceed 100%. An unfinished goal past its target date is marked Overdue. Goal
deletion requires confirmation and removes its contribution history.
Contributions are a manual savings ledger, not transfers or income/expenses;
they do not affect transaction totals. Do not allocate the same savings to
multiple goals. No bank balance or funds availability is verified.

Budget and goal details are encrypted in a per-user planning document in SQLite.
Updates are serialized in a database transaction to prevent lost writes. This
simple structure suits the coursework scope; large histories would require a
more granular schema. Existing accounts and transactions are preserved when the
new table is created on startup.

## Dashboard and unusual spending

Open **Dashboard** and choose the current or an earlier month. Income, expenses
and net totals are calculated from your own records. Charts show category
expenses and up to six months of income/expenses with the same vertical scale.
Exact amounts are listed beside the category chart and in an expandable monthly table. The current month is labelled month-to-date;
months without records show zero, not a claim that no real spending occurred.
Budget progress uses the existing calculation and the selected month.

The unusual-spending rule compares each category with the previous three months.
Completed months use full-month totals. The current month compares the same day
range in earlier months, capped at their last day. A category needs expenses in
all three baseline periods and at least five historical transactions. Otherwise
it shows Insufficient history. A flag requires BOTH >=50% and >=$20 above the
three-period mean. Decisions use integer arithmetic without rounding the mean;
the displayed mean is rounded to cents. This is a transparent descriptive rule,
not AI, fraud detection or financial advice. Missing records, seasonal expenses
and category edits can affect the result. No increase flag is not a guarantee
that spending is usual. There is no full-month forecast.

For a reproducible demonstration, use a separate test account, import
`examples/dashboard_demo.csv`, and select **2026-10**. Expected income $500,
expenses $100, net $400. Food has a $40 baseline average, $85 selected-period
spending and a Higher spending flag (+112%, rounded down). Transport shows
Insufficient history. This assumes no other transactions in that account.

## AI monthly explanations

Choose **AI insights** or open it from a selected dashboard month. The page shows
all facts that would be sent to Google Gemini. No request is sent on page load.
A request requires a signed-in user, CSRF token, a checked consent box and a
short-lived signed snapshot ticket. If the underlying summary changes, reopen
and review the page. Empty months are not sent. No names, usernames, raw
transaction descriptions, account identifiers or savings-goal names are sent.
Aggregated financial information is still sensitive; use synthetic data for the
demonstration and review the provider's terms before using personal records.

### Configure later, without sharing your key in chat

1. Obtain your own Gemini API key and a currently supported model ID with JSON
   structured-output support from Google AI Studio. Do not assume the free tier
   or a particular model will be available for your account.
2. In this project's folder, run `.venv/bin/python configure_ai.py`.
3. Enter the model ID and paste the key at the hidden prompt. The helper makes
   no API call. It stores a local private `instance/ai_config.json` (ignored by
   Git). Keep this file out of reports, screenshots and source uploads.
4. Restart the application. The adapter can alternatively read `GEMINI_API_KEY`
   and `GEMINI_MODEL` environment variables, which override the local file.
5. Use a synthetic test account, review its summary and explicitly request an
   explanation. Record the actual result for the capstone evaluation.

Do not run the helper until you have your credentials. There is no demo key,
preselected model, automatic request or fake AI fallback. Provider billing may
apply. Configuration format checks do not prove that a key/model works.

The adapter uses Gemini generateContent over HTTPS with a fixed destination,
no redirects, a response size limit and JSON schema. The model returns up to
three short observations with fact references. The server validates shape,
length, allowed references, and rejects numerical literals or obvious off-scope
content in the prose. Exact evidence is inserted from our calculations, never
from model-generated totals. These checks do **not** establish semantic truth:
worded numbers, misleading qualitative statements or unsupported advice can
still escape the basic filter. The UI asks users to compare prose with evidence;
real model evaluation remains required before claiming reliability.

A request has a 15-second application deadline and a 12-second socket timeout.
At most two worker calls run at once; late results are discarded. There is no
automatic retry. A per-account, per-process one-minute cooldown limits repeated
calls; it is not a distributed production rate limiter. Errors expose only safe
categories. No key, prompt, summary or raw provider response is logged. Results
are displayed for that response, not stored in the finance database. The adapter
has no storage reference and cannot change transactions or budgets.

## Account settings and recovery

**Settings** offers a display name, a page to open after sign-in, profile
avatars, password changes and a recovery email. Use your original username
to sign in. Choose a preset avatar or upload a JPG, PNG or WebP photo up to
8 MB and 24 megapixels. The app crops it to a 256×256 PNG, strips the source
metadata, and saves the resized image encrypted in the account record. The
photo is visible only in the signed-in account and stays out of AI summaries.
Selecting a preset removes the saved photo from the account record.
Use the current password when changing a password or adding/replacing a recovery
email. The address is linked only after its emailed code is verified. **Forgot
password?** sends a reset code to a verified address. Enter the code and a new
password on the reset form, then sign in again. Codes expire after 15 minutes,
can be used once, and are stored as hashes. Requests to the same address are
spaced by at least one minute. Password changes invalidate earlier sessions.
An existing account can add its recovery email from Settings after signing in.

For email delivery, set `FINANCE_SMTP_HOST`, `FINANCE_SMTP_FROM`, and, for an
authenticated SMTP relay, `FINANCE_SMTP_USERNAME` and
`FINANCE_SMTP_PASSWORD` in the local launch environment. This uses TLS from
connection start, with `FINANCE_SMTP_PORT` defaulting to 465. Use your provider's
TLS SMTP endpoint and a sender it authorizes. Without SMTP configuration the
app continues to support avatar and authenticated password changes. Unit
tests use an in-memory mailbox. Actual delivery depends on the configured relay.

## December presentation demo

On December 3, use a fresh synthetic account and import
`examples/december_demo.csv` (14 rows). The file includes December 2.
If rehearsing December 1, import the valid rows and re-import to add the last
row once its date arrives. The preview will flag already saved rows.

1. From **Budgets**, set December **Food** to **$60**.
2. Open **Dashboard**. It defaults to the current month. December shows
   income **$500**, expenses **$100**, net recorded income **$400**.
3. Food shows **$85 of $60**, **$25 over**, and **Higher spending**.
   Each September–November comparison period has $40 in Food expenses on days
   1–2, across six earlier transactions. Transport shows **Insufficient history**.
4. Open **Review summary for AI explanation**, verify the month and the displayed
   facts, consent, and generate. Configure Gemini on the demo computer in advance
   and keep a capture of a successful run.

For the failure demonstration, run `python demo_ai_failure.py` in a separate
terminal. Open the printed URL on port 5007 and sign in with the printed
disposable credentials. On AI insights, select December if necessary, review
the summary and generate an explanation. The app shows an authentication
error while the dashboard still displays the totals. This simulates a provider
failure using its own temporary database. Press Ctrl+C to stop the demo.

Budget progress reflects recorded spending and no forecast is calculated.
Savings goals show recorded contributions and remaining balance without a
suggested monthly amount. The [data model](docs/DATA_MODEL.md) distinguishes
logical entities from the four physical tables.

## Tests

```sh
python -m unittest discover -s tests -v
```

54 tests in 7 suites (`test_foundation`, `test_import`, `test_planning`,
`test_analytics`, `test_ai_insights`, `test_account_settings`,
`test_key_configuration`). Tests that need storage use a temporary database
and keys; nothing touches real data. They cover accounts and sign-in, CSRF,
ownership checks, exact cent arithmetic, validation, encryption and
tampered-data handling, CSV import (preview, duplicates, rollback, replay),
budgets and goals, dashboard and unusual-spending rules, the AI adapter
(consent, validation, timeouts and provider failures, using substitutes
instead of live calls), account settings and recovery, and pages free of
inline styles blocked by the Content Security Policy. The same command runs
automatically on GitHub Actions for every push and pull request.

## Code structure

- `finance/web.py`: Flask routes, sessions, access control and forms.
- `finance/ai_insights.py`: minimized summaries, Gemini adapter, deadlines and output validation.
- `configure_ai.py`: local hidden-key configuration helper (no API request).
- `finance/analytics.py`: monthly aggregates, chart data and explained spending comparisons.
- `finance/planning.py`: budget limits, progress, savings goals and contributions.
- `finance/services.py`: account and transaction operations.
- `finance/importing.py`: CSV parsing, validation and duplicate fingerprints.
- `finance/categorization.py`: explainable whole-word classification rules.
- `finance/models.py`: transaction record and input validation.
- `finance/storage.py`: database schema and repositories, encryption/decryption.
- `finance/templates/` and `finance/static/`: ordinary HTML forms and CSS.
- `finance/mailing.py`: TLS SMTP mailer for recovery codes.
- `finance/avatar_images.py`: avatar crop, resize and metadata removal.
- `finance/static/theme.js`: sign-in page colour themes (the only script).
- `tools/make_logo_pattern.py`: generates the sign-in logo-pattern SVGs.
- `evaluate_ai.py`, `demo_ai_failure.py`: AI evaluation and failure demo.
- `tests/`: executable checks; `docs/`: data model, AI evaluation, development log and design diagrams.

## Storage and deployment limits

The local `instance/` folder contains the SQLite database and separate encryption
and session keys. Never commit this folder. Back up database and encryption key
securely; losing the encryption key loses access to the stored transactions.
Keys are generated once, reused after restart and protected by filesystem
permissions. A missing key beside an existing database stops startup.

Transaction date, type, amount, category and description are encrypted with
Fernet before database writes. Usernames, password hashes, row IDs and owner IDs
are not encrypted. This is field/payload encryption, **not full-disk or whole-DB
encryption**. Access to both the key and database defeats this protection; a real
deployment needs separate secret management and protected backups.

Passwords are hashed by Werkzeug. Routes scope records to the signed-in user;
POSTs require a CSRF token. Cookies are HttpOnly and SameSite=Lax. The local server
uses HTTP on loopback, not HTTPS. A network deployment requires HTTPS and
`FINANCE_HTTPS=1`, an appropriate production server, login rate limiting and
deployment review before real users/data. Account recovery depends on a
previously verified address and a configured TLS SMTP relay.

Dates use the server's current local date; future transactions are rejected.
Money is stored as integer cents. Net recorded income is not an actual bank
balance. Encrypted records are decrypted for totals, so large datasets/pagination
and response-time targets still need evaluation.

The interface uses server-rendered forms, not a separate REST frontend. This
is a deliberate simplification from the early architecture diagram's REST
label; the authentication, finance and persistence boundaries are preserved.
The optional adapter targets Google Gemini; live requests through the HTTP
route have been verified.

## AI evaluation

`python evaluate_ai.py` checks the scenarios with simulated provider responses.
`python evaluate_ai.py --live` uses the configured Gemini adapter for 11 synthetic
scenarios. It also logs an empty month with no call, a simulated invalid output,
and a simulated provider authentication failure. Use `--config-dir` to point at
an existing local configuration and `--output-dir` to choose the output folder.
The script saves CSV and JSON in `instance/ai_evaluation/` by default. The CSV
marks accepted live outputs for human review. Compare each explanation with its
referenced fact; passing format checks alone does not establish factual accuracy.

See [AI evaluation results](docs/AI_EVALUATION.md) for the reviewed December 1
run. The earlier browser-route connection evidence is in `docs/AI_LIVE_RESULT.json`.

## Troubleshooting

- **AI shows a network error on macOS:** Python from python.org needs its
  certificates installed once. Run `Install Certificates.command` in
  `/Applications/Python 3.x/`, then restart the app.
- **AI shows an authentication error:** create the key in Google AI Studio for
  the Gemini API (these keys normally start with `AIza`), run
  `configure_ai.py` again and restart. Never paste the key into chat or commit it.
- **Port 5003 already in use:** another copy of the app is running; stop it
  with Ctrl+C in its terminal.

## References

- Flask security: https://flask.palletsprojects.com/en/stable/web-security/
- Fernet encryption: https://cryptography.io/en/latest/fernet/

- Gemini API: https://ai.google.dev/api/generate-content
- Structured output: https://ai.google.dev/gemini-api/docs/generate-content/structured-output
