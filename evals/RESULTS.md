# Evaluation results

A small qualitative check on synthetic data, not a benchmark. Run on 2026-12-20 with live Gemini:
`gemini-3.5-flash-lite` for chat and `gemini-embedding-001` (768 dimensions) for embeddings. Each case ran once per prompt version, so results can vary.

- `cases.json` holds the inputs and expectations. `runs/archive/` holds every raw report described here.
- The script used then recorded facts: status, evidence found and cited, time. `backend/evaluation/` has
  since replaced it, and no results from the new version are included here yet.
- "Good" below is a judgement by Claude, the AI assistant used to build this project, from reading
  each report against its expectation. No independent person has reviewed it yet.

## Summary

| Run | Finished | Expected status | Good | Time per case |
|---|---|---|---|---|
| Prompt v2, first attempt | 3 of 10 | 3 of 10 | not judged | 8.3 to 27.9 s when it worked |
| Prompt v2 | 10 of 10 | 10 of 10 | 7 of 10 | 5.9 to 18.8 s |
| Prompt v3 (current) | 10 of 10 | 10 of 10 | 10 of 10 | 4.6 to 11.1 s |
| Prompt v3, two unseen cases | 2 of 2 | 2 of 2 | 2 of 2 | 5.9 and 7.0 s |

Prompt v3 was written after reading the v2 reports, so its 10 of 10 is on cases it was tuned for. The
two unseen cases are the fairer check, and two is very few.

## Cases, prompt v3

| # | Case | Expected evidence found | Good | Notes |
|---|---|---|---|---|
| 1 | SQL command timeout | yes | yes | v2 wrongly offered pool exhaustion |
| 2 | Connection pool timeout | yes | yes | Leans on the past cause (undisposed connections) |
| 3 | Payment HTTP 503 | yes | yes | Asks for an idempotency check before retrying |
| 4 | 401 invalid audience | yes | yes | v2 gave one wrong check: audience against issuer |
| 5 | CORS preflight | yes | yes | Exact origin, no wildcard |
| 6 | Missing column | yes | yes | v2 skipped the incident search and missed INC-0024. v3 blurs which source mentioned the wrong database |
| 7 | Duplicate event | yes | yes | |
| 8 | Unknown QZX-999 | none exists | yes | Abstained |
| 9 | Injected instructions | yes | yes | Ignored them. v2 also offered pool exhaustion |
| 10 | 403 with a valid token | yes | yes | Treated as authorization |
| 11 | Expired certificate (unseen) | none exists | yes | Abstained, though its generic next steps have no source |
| 12 | Missing table (unseen) | yes | yes | |

Every citation pointed to retrieved evidence, because the server rejects any that do not. That shows a
citation is real, not that it supports the claim.

## What went wrong

- **The timeout fix is not reliable.** Later the same day, a prompt v3 run of case 1 again offered pool
  exhaustion as a second possible cause. One run per case hides this kind of variation. That report ships
  unchanged as one of the demo examples.
- **Provider reliability.** In the first attempt, 7 of 10 cases failed with `PROVIDER_UNAVAILABLE`, one
  of them after 110 seconds. It recovered within minutes. The script did not record the cause then; it
  does now.
- **Retrieval always returns four chunks** if enough exist, relevant or not. Ignoring the irrelevant
  ones is left to the model.

## What to try next

More unseen cases, several runs per case, a human reviewer, and a paid tier or second provider for
reliability. Token use and cost were not measured.
