# Report: Minimal clarification-question selection by DeepSeek Flash

## Short answer
On the full 300-problem census (one model, DeepSeek Flash), the model is far from reliable at picking the single minimal clarification question: **174/300 correct (58.0%)**, 126 misses. Performance is overwhelmingly driven by domain: **algebra/GSM-Q 98.5% (132/134)**, **logic/Logic-Q 19.5% (16/82)**, **planning/Planning-Q 31.0% (26/84)** (chi-square 165.4, df=2, p<0.001). Complexity effects are domain-specific and modest: accuracy falls with difficulty in GSM-Q (rho=-0.17) and strongly in Logic-Q (rho=-0.38), but rises in Planning-Q (rho=+0.20, not significant). Pooled across domains, terciles are flat (62.4% / 54.0% / 57.6%).

## Design
- **Sampling:** census of all 300 catalog records (no sampling error); 134 GSM-Q, 82 Logic-Q, 84 Planning-Q.
- **Outcome:** `choice` matches `expected` (a list of acceptable minimal-question identifiers; a string choice is correct if it is in that set), and `status == "ok"`. Anything else — `not_offered`, invalid/missing choices — counts as a miss. 290/300 returned status ok; 10 `not_offered`.
- **Difficulty:** domain-specific depth (GSM 1-5, Logic 2-17, Planning 4-14), so complexity is analysed via within-domain terciles and within-domain Spearman rank correlation, not pooled raw difficulty.
- **Uncertainty:** Wilson 95% CIs for proportions, Fisher-z CIs for Spearman rho, Pearson chi-square for group differences.

## Numerical evidence

### By domain
| Domain | n | Correct | Accuracy | Wilson 95% CI | Difficulty range | Spearman rho [95% CI] |
|---|---|---|---|---|---|---|
| GSM-Q (algebra) | 134 | 132 | 0.985 | [0.947, 0.996] | 1-5 | -0.172 [-0.332, -0.003] |
| Logic-Q | 82 | 16 | 0.195 | [0.124, 0.294] | 2-17 | -0.377 [-0.549, -0.174] |
| Planning-Q | 84 | 26 | 0.310 | [0.221, 0.415] | 4-14 | +0.197 [-0.018, +0.395] |
| **All** | 300 | 174 | 0.580 | — | — | — |

Domain difference: chi2 = 165.35, df = 2 (p < 0.001). The 10 cache-missed `not_offered` records (9 Logic-Q, 1 Planning-Q) are all misses and cannot be attributed to model error versus cache coverage.

### By complexity tercile (within domain)
| Domain | Low | Mid | High |
|---|---|---|---|
| GSM-Q | 45/45 = 1.000 [0.921, 1] (d 1-2) | 45/45 = 1.000 [0.921, 1] (d 2) | 42/44 = 0.955 [0.849, 0.987] (d 2-5) |
| Logic-Q | 11/28 = 0.393 [0.236, 0.576] (d 2-6) | 3/27 = 0.111 [0.039, 0.281] (d 6-9) | 2/27 = 0.074 [0.021, 0.234] (d 9-17) |
| Planning-Q | 7/28 = 0.250 [0.127, 0.434] (d 4-8) | 6/28 = 0.214 [0.102, 0.395] (d 8-11) | 13/28 = 0.464 [0.295, 0.642] (d 11-14) |
| Pooled | 63/101 = 0.624 | 54/100 = 0.540 | 57/99 = 0.576 |

- Pooled tercile difference: chi2 = 1.46, df = 2 (n.s.).
- Domain differences persist in every tercile: chi2 = 50.2 (low), 70.3 (mid), 55.1 (high), df = 2.
- Raw-difficulty breakdown is in `results.json` under `levels`. Many high Logic-Q levels have n = 1-4, so the Level-level estimates are wide (e.g., d=13-17 each have n=1 and 0 correct); the strong Logic-Q trend is driven by the low end (d 2-5: 10/22 = 0.455) versus d >= 6 (6/60 = 0.100).

## Interpretation and caveats
- **Capability is high only for algebra.** For GSM-Q, where the minimal question is almost determined by the numeric missing quantity, the model is near ceiling even at the hardest quintuples (4/5 correct at d=5 is n=5, so weak evidence of a decline).
- **Logic-Q degrades markedly with depth** (0.393 -> 0.111 -> 0.074), consistent with the model being unable to isolate which of several candidate distinctions resolves the underspecification as more logical concepts are in play.
- **Planning-Q shows the opposite pattern** (0.464 at high vs 0.214-0.250 at low/mid); the CI includes no effect, and the high-tercile gain is concentrated around d 11-14 where many problems may have a unique "no questions needed" answer, which can inflate accuracy for a shallow reason. Treat this as a weak, exploratory signal.
- **Caveats:** single model; single response per problem (no multi-sample reliability estimates); "correct" follows the cache's accepted-answer list, so any leniency in that list propagates; `not_offered` (n=10) is a cache artifact mixed into misses; difficulty scales are not comparable across domains, so all cross-domain complexity claims are within-domain; no multivariate adjustment was needed given the perfect separation risk of a logit on these cells.
- Full observed records, per-level counts and summary tables are in `results.json`; collection/analysis code in `study.py`; design in `plan.md`.
