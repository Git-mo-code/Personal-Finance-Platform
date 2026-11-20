# Capstone project baseline

Status: planning draft, prepared 2026-11-19. No implementation or test results are claimed.

## Sources and authority

- Initial idea: /Users/wenlongdong/Documents/SWE/Project/Initial idea.docx
- Instructor feedback: quoted by the user in this conversation; project direction approved, stronger functionality and explicit privacy/security requested.
- Project guidelines: /Users/wenlongdong/Downloads/CSCI 4490_Project Guidelines.pdf
- Report guidelines: /Users/wenlongdong/Downloads/CSCI 4490_Project Report Guidelines.pdf
- Rubrics: /Users/wenlongdong/Downloads/CSCI 4490_Capstone Project Rubrics.pdf

This is a proposed implementation baseline, not a claim that the instructor individually approved every feature below. PRS coursework is a separate project.

## Identity and existing roles

Title: Personal Finance and Budget Management Platform – AI Assisted
Audience: college students managing limited budgets.
Wenlong Dong: team leader, backend developer, database engineer, AI engineer.
Moustapha Fofana: frontend developer, testing and QA lead, AI engineer.
Proposed project-board coordinator: Wenlong, consistent with existing team-leader role. Actual contributions must be recorded as performed.

## Confirmed course deliverables

- Working software (250 rubric points), report (100), presentation (100). These are raw rubric totals, not an inferred course-grade weighting.
- Source management using GitHub/GitLab; runnable code, dependencies, configuration and installation instructions, actual development history.
- Jira or similar project management: stories/tasks, ownership, iterations, deadlines, progress, blockers; designated coordinator.
- Real operational AI integration for this AI-enabled project; simulated output alone is insufficient.
- Meaningful executable tests, integration evidence, AI performance evaluation and failure handling.
- Report: title and roles, abstract <=250 words, introduction/scope/SDLC rationale, requirements, design, implementation, testing, deployment, maintenance, project management, conclusion, references; appendices optional.
- Design evidence: use case diagram or user story map; high-level architecture; class and sequence/activity diagrams; state diagram if relevant; ER diagram/schema; UI sketches, wireframes and mockups as applicable to design process.
- Test table: inputs, expected output, actual output, result. Do not invent actual results.
- Working-system screenshots and deployment/run evidence; local server is an allowed deployment environment.
- Clearly acknowledge GenAI tools and specific contributions. Explain and demonstrate the software as a team.
- GitHub Actions/Jenkins are recommendations; Docker/Kubernetes are conditional examples, not mandatory technologies. No language/framework is mandated by these three files.
- Timeline document lists potential week-based milestones, not actual calendar deadlines. Confirm current deadlines separately. Visible timeline: requirements week 5, initial design week 7, instructor check-in week 8, testing week 11, presentations weeks 12–14, report before final.

## Proposed manageable scope and acceptance criteria

| ID | Feature | Acceptance evidence to collect |
|---|---|---|
| FIN-01 | Accounts and private user data | Register/sign in/out; a second user cannot read or modify the first user's records, including by changing URLs or IDs. |
| FIN-02 | Income and expense records | Add/edit/delete own dated transactions with amount, category and description; reject invalid amounts/dates; totals update correctly. |
| FIN-03 | CSV transaction import | Supported format and mapping documented; preview before saving; invalid rows reported; suspected duplicates flagged for user decision; avoid accidental double import. |
| FIN-04 | Assisted categorization | Explainable merchant/keyword suggestions with manual correction and an uncategorized fallback. This rule-based feature is not presented as the AI model. |
| FIN-05 | Monthly category budgets and in-app alerts | Show spent/remaining/progress; display near-limit or exceeded alerts using a documented threshold. |
| FIN-06 | Spending summaries and patterns | Correct income/expense/category totals and period comparisons; explain time windows and comparisons; handle empty data and zero prior spending. |
| FIN-07 | Savings goals | User-defined target and date with explicit recorded contributions; show progress. Contributions are not assumed from account balance or automatically deducted twice. |
| FIN-08 | Real AI spending explanations | Feed calculated category/period summaries to a real model; display supporting figures; no names, account identifiers or raw descriptions in model requests; no authoritative financial/investment advice. |
| FIN-09 | AI failure handling | Handle timeout, malformed output, unsupported claims and unavailable service; core records/budgets remain usable; clearly state when insights are unavailable. |
| FIN-10 | Durable and protected storage | Records survive restart; password hashing; secrets excluded from repo; authenticated ownership checks; define DB/file permissions, backup handling and transport protection for the actual deployment. |

Proposed boundaries: one currency (USD); web interface; supported CSV rather than live bank connection; no transfers of money, investment advice, payment processing, multi-currency conversion or native mobile app. Scope choices are provisional until checked against existing capstone artifacts.

## Quality and evaluation plan

- Use precise decimal/cents arithmetic for money; ordinary code is the authority for totals and percentages.
- Unit tests: validation, money arithmetic, budgets, comparisons, deduplication and goal progress.
- Integration tests: import-to-database-to-dashboard, user isolation, AI request construction/response handling.
- System/acceptance tests: full student workflows, restart persistence, accessible labels and readable errors.
- AI evaluation: fixed synthetic summaries with known numeric facts; record provider/model/date/prompt configuration; evaluate factual numeric consistency, supported explanations and adherence to descriptive-only scope. Preserve examples of incorrect/uncertain outputs and observed failures.
- Use substitutes for repeatable failure tests, plus separate real-model checks and demonstrations. Clearly label both.
- Measure response times under a stated dataset/environment before making performance claims. Numerical acceptance thresholds remain to be agreed; no achieved benchmark is assumed.
- Record defects and fixes, actual test outputs, dated development tasks, screenshots and team contributions while working.

## Implementation sequence

1. Locate existing capstone repository, board and latest finance architecture; confirm final dates. Do not overwrite PRS.
2. Finalize stories, scope and measurable non-functional requirements; choose a small architecture consistent with existing design and team skills.
3. Create/prepare source repository and task board; record actual ownership and an initial iteration. No fabricated past commits or completed tasks.
4. Build account/user isolation and the transaction-to-database workflow; test it before expanding.
5. Add CSV preview/validation/duplicate review and assisted categorization.
6. Add budgets, alerts, summaries/comparisons and savings goals.
7. Integrate and validate the real AI service, including privacy boundary and failure handling. Requires an available provider and credentials kept out of chat/source.
8. Run full tests and AI evaluation; fix issues; verify clean installation and collect demo evidence.
9. Complete SDLC report and presentation from actual implementation/results; rehearse both members' explanations.

## Outstanding information

- Exact presentation date and final submission date, plus any newer instructor announcements.
- Existing capstone code/repo/board and latest architecture artifact.
- Available real AI provider/account and any spending limit; no paid service is authorized by this plan.
- Final technology/deployment choices after inspecting existing work.

## Schedule and repository confirmed from user screenshots

- Brightspace presentation submission deadline: December 3, 2026, 11:59 PM (as displayed; classroom presentation slot and timezone not shown).
- Brightspace report submission deadline: December 10, 2026, 11:59 PM (as displayed).
- Existing repository: https://github.com/Git-mo-code/Personal-Finance-Platform ; private in screenshot, main branch shows README.md and initial commit. Other branches have not been checked.
- Screenshot shows 9 Issues; contents and assignment status are not yet inspected. Reuse existing tasks after review, rather than duplicating them.
- No local finance repository was found in /Users/wenlongdong/Documents/SWE during the initial check. This does not exclude a clone elsewhere.
- Proposed work windows: Nov 19–20 inspect existing tasks/design and establish runnable foundation; Nov 21–25 complete transaction/import/budget/goal workflows; Nov 26–28 complete real AI integration and evaluation; Nov 29–Dec 1 fix defects, clean-install checks and prepare presentation; Dec 2 rehearsal/buffer; Dec 3 presentation submission; Dec 4–9 finish report/evidence and final corrections; Dec 10 final submission. Bring these earlier if the classroom presentation slot precedes Dec 3.
- Private repo visibility is not itself prohibited in supplied guidelines; arrange instructor access before assessment. Do not change repository visibility without user instruction.
