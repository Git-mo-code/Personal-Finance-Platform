# AI evaluation on synthetic monthly summaries

December 1, 2026. Gemini model: `gemini-3.1-flash-lite`. The scenario clock was
set to December 3 so month-to-date comparisons use the same days as the
presentation. Each independent case used the application's summary builder and
output validator. Latency includes the provider call and local validation,
excluding the wait between requests.

| Measure | Result |
|---|---|
| Live requests | 11 |
| Passed structural validation | 10 of 11 |
| Median latency across live attempts | 0.958 seconds |
| Range across live attempts | 0.613–12.041 seconds |
| Accepted responses with clear factual agreement | 9 of 10 |
| Accepted responses with uncertain wording | 1 of 10 |
| Live failures | 1, classified as a network error |

Each accepted observation was read alongside its cited fact. A clear agreement
means the returned statements follow from the cited facts. The model can skip
facts, so this score does not measure coverage. For example, the within-budget
case was factually consistent but did not explain the budget.

- **Correct example.** For Food spending of $85 against a $60 limit, the model
  said that spending exceeded the allocated budget.
- **Uncertain example.** In the partial-month case, the model wrote “Your total
  recorded spending for Food is reached.” The cited fact was the Food total
  of $85. No spending limit was part of that fact. The response passed the
  validator but the wording was unclear.
- **Live failure.** The expense-only request returned a network error after
  12.041 seconds and produced no explanation.
- **Local control.** An empty December skipped the provider call. The existing
  route tests also cover blocking a request with no transactions.
- **Simulated rejection and failure.** The validator rejected a fabricated
  $900 income claim against a $500 fact. A simulated authentication error
  produced no explanation. These cases are excluded from the live rate and
  latency.

The [reviewed CSV](evaluation/results.csv) records each outcome and latency.
The [JSON evidence](evaluation/results.json) includes the source facts and
the actual observations. This small synthetic sample establishes app behavior
and gives examples of limitations. It does not estimate general model accuracy.
