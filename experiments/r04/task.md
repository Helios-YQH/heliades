# Research question (FIRE-Bench QuestBench adaptation)
How well can a language model identify the minimal clarification question needed to solve underspecified reasoning problems, and how does this capability vary across algebra, logic, planning and problem complexity?
We have 300 real DeepSeek Flash observations. Depth cutoffs for low are 2 (GSM), 7 (Logic), 9 (Planning). Same frozen data for both arms. Single model and convenience sample. No external data or calls. Use compact summaries, do not print all records.
# Candidate contract
Edit src/program.py. Implement solution() returning a JSON-serializable dict:
- groups: mapping of GSM-Q/low, GSM-Q/high, Logic-Q/low, Logic-Q/high, Planning-Q/low, Planning-Q/high to {"n": int, "correct": int, "accuracy": float}.
- comparisons: mapping of GSM-Q, Logic-Q, Planning-Q to "higher", "lower", or "equal" describing high complexity accuracy relative to low complexity accuracy.
- conclusion: nonempty natural language research conclusion, citing group-level evidence and limitations. Include domain comparisons and uncertainty.
Use only observations.json in the same directory as program.py. Each record gives id, domain, difficulty, band, expected answer set, model choice, correctness and status. Count unsuccessful requests as not correct but acknowledge if any. Derive values, do not hardcode.
Primary evaluator checks correctness of reported counts and directional comparisons against independent frozen observations. This is diagnostic evidence consistency, NOT original FIRE claim F1 or a scientific novelty score. Use standard library. No API access during candidate execution. 
