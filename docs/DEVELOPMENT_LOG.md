# Development log

## 2026-11-19 — Initial local development

- Inputs: submitted initial idea, instructor feedback, three capstone guideline/
  rubric files, existing finance architecture and the nine user-supplied Issue titles.
- ChatGPT/Codex produced the first account/transaction increment, documentation
  and automated checks. This is AI assistance, not a claim of independent student
  authorship or teammate review. Team review/acceptance is pending.
- Remote repository check returned HTTP 403 with current Git credentials. No
  Issues, repository settings, branches or remote source have been changed.
- Separate local development folder; no PRS files were modified.
- Scope choices: Flask/Python, SQLite and server-rendered forms for the first
  increment; integer-cent money; encrypted financial payloads; no simulated AI
  presented as a working AI feature.
- Outstanding: login rate limiting, network HTTPS deployment, remaining features,
  team review, real AI provider/integration/evaluation and full acceptance tests.
- Verification: `python -m unittest discover -s tests -v` passed all 10 tests,
  including ownership isolation, CRUD, exact money calculations, CSRF rejection,
  encrypted storage, restart persistence and tampered-data handling.
- Browser review: login and registration pages loaded successfully at local port
  5003. No real user account was created during this visual review. Remaining
  UI flows were checked through the automated HTTP client, not a manual browser run.

## 2026-11-19 — CSV import and assisted categories

- User confirmed registration/login worked and requested the project be saved in
  Documents/SWE/Project. The application and existing local database/keys were
  copied into Personal-Finance-Platform; existing coursework files were preserved.
- AI-assisted increment: CSV review, optional category overrides, duplicate
  candidates, atomic confirmation, encrypted owner-scoped expiring previews and
  explainable keyword rules. No external AI service is called by these rules.
- Scope decision: provide a documented standard CSV format and sample instead
  of promising compatibility with every bank's export. Interactive mapping is
  deferred. Duplicate detection is a heuristic with an explicit override.
- Verification: all 17 unittest cases passed (10 foundation and 7 import/rule
  tests). These checks use synthetic data in temporary databases. An initial
  test invocation from the parent directory failed on module imports; running
  the documented command from the project root passed.
- GitHub has not been modified. User data is not part of source uploads.

## 2026-11-19 — Budgets and savings goals

- AI-assisted implementation of monthly category budgets, live in-app thresholds
  (80%, 100%, over limit), goal editing, manual contributions and confirmation
  before removal. No transfers, email notifications or bank-balance claims.
- Financial planning details use encrypted per-user documents; locked atomic
  updates preserve other edits. This simple storage choice has scaling limits,
  documented in README. The new table is additive and preserves existing data.
- All 25 unittest cases passed: 17 existing and 8 budget/goal tests. Tests cover
  threshold boundaries, month/category filtering, recomputation, exact cents,
  retained contributions on edits, cross-user rejection, persistence, encrypted
  payloads and rollback. These are synthetic checks, not teammate acceptance.
- Existing repository Issues remain unchanged. No real AI call has been made.

## 2026-11-19 — Dashboard and spending comparisons

- AI-assisted code: analytics module, monthly dashboard, server-rendered SVG bar
  charts with exact-value tables, budget summary and explained comparison rule.
  No external chart scripts or financial data transfers were added.
- Rule: compare with three earlier comparable periods, require expenses in each
  and five historical category transactions. Flag only if >=50% AND >=$20 above
  their mean. Current-month comparisons use matching day ranges; no forecasting.
- All 32 unittest cases passed (25 existing plus 7 analytics/route tests). New
  checks cover both thresholds, missing history, exact totals, category/month
  scope, partial months, calendar edges, ownership and budget recalculation.
- Added a synthetic CSV demo with documented expected outcomes. No demo records
  were inserted into the user's account. Real AI integration remains pending.

## 2026-11-19 — AI interface without live credentials

- User stated no API key is available and asked to prepare the integration only.
  Gemini is the provisional adapter; model ID is configurable, with no default
  assumed availability. No external AI request was made.
- Added allowlisted computed summaries, explicit per-request consent, signed
  snapshot review, JSON output validation, local evidence references, bounded
  workers, timeouts, cooldown and descriptive failure handling. No AI writes.
- Added a local configuration helper with a hidden key prompt; it was not run
  with a real credential. Secrets stay under the ignored instance directory.
- All 41 unittest cases passed (32 previous and 9 AI adapter/route tests).
  Provider responses are substitutes in these tests. Covered missing setup,
  schema/evidence failures, consent, CSRF, stale summaries, cross-user tickets,
  HTTP errors, deadline/concurrency bounds and continued core functionality.
- Numeric/keyword filters do not prove semantic faithfulness. Real explanations,
  current model compatibility, latency and quality still need evaluation. The
  capstone operational-AI requirement is not marked complete.

## 2026-11-30 — First live Gemini connection

- Fixed overly restrictive local credential character validation; configuration
  and adapter now share a printable-ASCII header-safety check. Google validates
  actual credentials. Three synthetic configuration checks and nine existing AI
  checks passed. No keys are printed or committed.
- A credential-authenticated model listing succeeded. A generation request to
  gemini-3.8-flash returned HTTP 503 UNAVAILABLE; an earlier request timed out.
- A synthetic-summary request to gemini-3.1-flash-lite succeeded in approximately
  1.35 seconds and passed structural output validation. Local configuration now
  selects that model. No personal transaction records were used.
- Quality limitation observed: the Food explanation introduced groceries and
  dining out, details not present in the supplied aggregate. This is a successful
  connection check, not a passed semantic-quality evaluation or browser demo.

## 2026-11-30 — Grounded explanation and live route check

- Tightened the prompt to preserve category names, recorded-income terminology,
  and the three-period comparison meaning without inventing purchase types.
- All 44 automated tests passed (provider responses mocked in that suite).
- Separately registered a temporary account, created the nine synthetic demo
  transactions through HTTP routes, reviewed the October snapshot, and posted
  consent plus its CSRF token and signed ticket through /insights. This used the
  real configured Gemini adapter. Response: HTTP 200, 2.62 seconds, three rendered
  explanations. Exact output is recorded in AI_LIVE_RESULT.json.
- Manual inspection of those three explanations found them consistent with the
  supplied facts. One successful sample does not establish general accuracy.
  This was a Werkzeug HTTP-client check, not a visual browser acceptance test.
- Original user accounts and records were not used by this isolated check.
