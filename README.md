# Personal Finance and Budget Management Platform – AI Assisted

CSCI 4490 capstone. Wenlong Dong and Moustapha Fofana.

## Current implementation

First development increment: register/sign in/sign out; add, view, edit and delete
your own income and expense records; all-time income, expense and net totals.
Use synthetic examples during development. The interface uses USD only.

CSV preview/import and explainable keyword categories are now available. Monthly budgets with in-app alerts and savings goals with manual contributions
are available. The monthly dashboard and rule-based unusual-spending checks are also available.
The Gemini insight adapter and consent/review flow are implemented, but live AI
requests have now succeeded on synthetic data using gemini-3.1-flash-lite.
One live route check is recorded in docs/AI_LIVE_RESULT.json; broader explanation
quality evaluation remains pending. Rule-based categories are not presented as generative AI.
The initial application, tests and documentation have been uploaded to GitHub.
Issue completion still requires team review.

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

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests use temporary storage and synthetic data. They cover account validation,
sign-in/out, CSRF rejection, transaction CRUD, exact cent arithmetic, validation,
cross-user access rejection, persistence, encrypted payloads, missing/tampered
keys/data, HTML escaping and the login/favicon regression. Import tests cover previews, atomic saves, duplicates, overrides,
replay rejection, expiry, account isolation, encryption and malformed CSV. They
do not test AI. Budget/goal checks cover thresholds, month/category filters,
updates, contributions, owner isolation, persistence, encryption and validation.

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
- `tests/`: executable checks; `docs/`: scope and implementation planning.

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
deployment review before real users/data. Account recovery is not implemented.

Dates use the server's current local date; future transactions are rejected.
Money is stored as integer cents. Net recorded income is not an actual bank
balance. Encrypted records are decrypted for totals, so large datasets/pagination
and response-time targets still need evaluation.

The first interface uses server-rendered forms, not a separate REST frontend.
This is an explicit simplification from the diagram's REST label; the logical
authentication, finance and persistence boundaries are preserved. Final diagrams
must reflect the actual interface. The optional adapter targets Google Gemini; a live synthetic request and HTTP route flow have been verified.

## Live AI evaluation still required

Offline adapter and route tests use explicitly named substitutes. A separate
live synthetic route check succeeded; see docs/AI_LIVE_RESULT.json. This single
sample does not establish general reliability. After configuration, evaluate at least: the
synthetic historical demo, incomplete history, an over-budget month, no records,
provider unavailability and a rejected response. For each live case record the
model ID, date, summary facts, actual explanation, evidence agreement, latency
and pass/fail with a reason. Never include the key. Do not claim test results
until you have observed them. The capstone's operational-AI requirement is still
pending at this stage.

## References

- Flask security: https://flask.palletsprojects.com/en/stable/web-security/
- Fernet encryption: https://cryptography.io/en/latest/fernet/

- Gemini API: https://ai.google.dev/api/generate-content
- Structured output: https://ai.google.dev/gemini-api/docs/generate-content/structured-output
