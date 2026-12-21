# Plan: Minimal clarification-question selection by DeepSeek Flash

## Question
How accurately does DeepSeek Flash pick the single minimal clarification question for underspecified problems, by domain (algebra/GSM-Q, logic/Logic-Q, planning/Planning-Q) and complexity (difficulty)?

## Sampling
- Census: probe all 300 catalog records (within the 300-id cap), so no sampling variance; only cache-miss/no-response invalidity.
- Domains: GSM-Q (n=134, algebra), Logic-Q (n=82), Planning-Q (n=84).
- Difficulty is domain-specific depth and not comparable in raw units across domains (GSM 1-5, Logic 2-17, Planning 4-14). Comparisons use within-domain terciles (low/mid/high) and within-domain Spearman correlation of correctness with difficulty; pooled raw-difficulty trends are reported only as secondary.

## Outcomes
- Primary: `correct` from probe output, counting any non-correct/invalid/status-failure choice as a miss (0).
- Also report counts of statuses and correctness by domain, domain x difficulty tercile, and domain x raw difficulty.

## Analysis
- Accuracy with Wilson 95% CIs per domain and per domain x tercile.
- Chi-square test for domain differences; logistic regression (correct ~ domain + within-domain difficulty) if statsmodels/numpy available, otherwise pure-Python logistic fit; permutation or chi-square trend checks.
- Spearman correlation of difficulty vs correctness within each domain.
- Save raw observed records and summary tables to results.json.
