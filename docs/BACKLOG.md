# Working backlog

These are local plans, not changes to GitHub Issues. Existing Issue bodies have
not been read; only their titles were supplied. Preserve them until reviewed.

| Existing issue | Work and acceptance outline | Current status |
|---|---|---|
| #1 Login and accounts | Registration/login/logout, hashing, CSRF, ownership; add rate limiting before network deployment | First local increment; review pending |
| #2 Add, edit and delete transactions | Validate dates/cents/category; owner-scoped CRUD; totals and persistence | First local increment; review pending |
| #3 CSV import | Preview, row validation, duplicate confirmation, atomic save; standard CSV format (mapping deferred) | Implemented locally; 7 new tests pass |
| #4 Automatic categories | Explainable keyword rules, manual correction and fallback | Implemented locally; team review pending |
| #5 Budgets with alerts | Monthly category limits, progress, near/exceeded in-app messages | Implemented locally; team review pending |
| #6 Saving goals | Target/date and explicit contributions, progress without double counting | Implemented locally; team review pending |
| #7 Dashboard with charts | Period filters, category totals/charts, income and expenses | Implemented locally; team review pending |
| #8 Unusual-spending check | Explain fixed-rule comparisons, minimum baseline and no-history/zero handling | Implemented locally; team review pending |
| #9 AI monthly insight | Gemini adapter on minimized summaries, consent and validation | Connection code implemented; API key and live model evaluation pending |

Additional work to track alongside features: meaningful tests and AI evaluation;
installation/deployment; requirements and design updates; report evidence; demo
and team rehearsal; privacy/storage/ownership checks. Do not mark issues complete
from generated code alone. Record actual contributors and verification results.

Suggested ownership follows the initial idea: Wenlong leads backend/database;
Moustapha leads frontend/QA; AI integration and final review are shared. These are
proposals, not claims that either member has already done the work.
