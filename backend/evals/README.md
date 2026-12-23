# Assistant evaluation

20 billing questions with known correct tools, arguments and facts. The expected facts come straight from the billing service.

## `bonsai-2:4b`, measured 2026-12-23

Laptop: AMD Ryzen 5 5600U, 15 GB RAM, no dedicated graphics card.

| Check | Result |
|---|---|
| Right tool | 19 of 20 |
| Right arguments | 19 of 20 |
| Correct key fact in the answer | 18 of 20 |
| No amounts missing from the tool results | 20 of 20 |
| **All four checks passed** | **18 of 20** |
| Median time on mains power | 56 s (4 questions) |
| Median time on battery | 85 s (16 questions) |

All answers are in [results/bonsai-2-4b.json](results/bonsai-2-4b.json).

**Mistakes:** it listed 5 partially paid invoices without saying that there are 27, and it asked for a customer number instead of searching by name.

**After this run**, the instructions were shortened and changed to address both mistakes. A check of three questions, including those two, was correct. The full set has not been repeated, so 18 of 20 describes the earlier instructions.

## Limits of this evaluation

- 20 questions are few, and one person wrote them. They show typical behaviour, not a precise accuracy.
- Two marking rules were corrected after reading the answers: "two" now counts as "2", and a second valid tool is accepted for one question.
- The run was interrupted. The first 15 answers were recovered from the trace tables, and one interrupted question was asked again.
- Only one model was measured, so this is not a comparison.

## Why it is slow

About two thirds of the time goes into reading the instructions and tool descriptions, not into writing. This model cannot reuse that work between questions.

## Run it

In `backend/`, with the database, demo data and Ollama running:

```powershell
uv run python -m evals.run --model bonsai-2:4b            # continues where it stopped
uv run python -m evals.run --model bonsai-2:4b --only 7,11,18
```
