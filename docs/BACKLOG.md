# Working backlog

Final status as of December 10, 2026. All issues were closed on December 2 with evidence comments.

| Existing issue | Work and acceptance outline | Current status |
|---|---|---|
| #1 Login and accounts | Registration/login/logout, hashing, CSRF, ownership; add rate limiting before network deployment | Done (closed Dec 2). Login rate limiting is still required before any network deployment. |
| #2 Add, edit and delete transactions | Validate dates/cents/category; owner-scoped CRUD; totals and persistence | Done (closed Dec 2) |
| #3 CSV import | Preview, row validation, duplicate confirmation, atomic save; standard CSV format (mapping deferred) | Done (closed Dec 2). Interactive bank-column mapping deferred. |
| #4 Automatic categories | Explainable keyword rules, manual correction and fallback | Done (closed Dec 2) |
| #5 Budgets with alerts | Monthly category limits, progress, near/exceeded in-app messages | Done (closed Dec 2) |
| #6 Saving goals | Target/date and explicit contributions, progress without double counting | Done (closed Dec 2) |
| #7 Dashboard with charts | Period filters, category totals/charts, income and expenses | Done (closed Dec 2) |
| #8 Unusual-spending check | Explain fixed-rule comparisons, minimum baseline and no-history/zero handling | Done (closed Dec 2) |
| #9 AI monthly insight | Gemini adapter on minimized summaries, consent and validation | Done (closed Dec 2). Live Gemini evaluation on Dec 1 (docs/AI_EVALUATION.md). |

Additional work to track alongside features: meaningful tests and AI evaluation;
installation/deployment; requirements and design updates; report evidence; demo
and team rehearsal; privacy/storage/ownership checks.
