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

**After this run**, the instructions were shortened and changed to address both mistakes. A check of three questions, including those two, was correct. The full set has not been repeated, so 18 of 20 describes the earlier instructions. Two tools were also added later: policy search in Phase 4 and reminder drafts in Phase 6.

## `gemini-4-hydrogen` (optional mode), partly measured 2026-12-23

The free tier stopped after 20 requests, so only 7 questions were measured. All 7 passed all four checks, with a median time of 5.8 s. They are mostly the easier questions at the start of the list and used the newer instructions, so **this must not be compared directly with 18 of 20 above**.

Answers are in [results/gemini-4-hydrogen.json](results/gemini-4-hydrogen.json).

## Limits of this evaluation

- 20 questions are few, and one person wrote them. They show typical behaviour, not a precise accuracy.
- Two marking rules were corrected after reading the answers: "two" now counts as "2", and a second valid tool is accepted for one question.
- The run was interrupted. The first 15 answers were recovered from the trace tables, and one interrupted question was asked again.
- Only one model answered all 20 questions, so this is not a full comparison.

## Why it is slow

About two thirds of the time goes into reading the instructions and tool descriptions, not into writing. This model cannot reuse that work between questions.

## Run it

In `backend/`, with the database, demo data and Ollama running:

```powershell
uv run python -m evals.run --model bonsai-2:4b            # continues where it stopped
uv run python -m evals.run --model bonsai-2:4b --only 7,11,18
uv run python -m evals.run --model gemini-4-hydrogen --pause 25  # needs GEMINI_API_KEY
```

# Policy search evaluation

20 questions with a known correct policy section and 5 off-topic questions, measured 2026-12-23. The questions were written before the search was built. The language model is not involved, so this shows how good the search is on its own.

| Method | Right section first | Right section in the top 3 |
|---|---|---|
| Matching words only | 10 of 20 | 15 of 20 |
| Words and meaning combined | 13 of 20 | 17 of 20 |
| **Meaning only (used in the application)** | **15 of 20** | **18 of 20** |

- **Speed:** about 23 ms per search on the laptop.
- **Off-topic questions:** 4 of 5 returned nothing. "How many vacation days do employees have?" returned unsuitable sections, because its similarity (0.57) is close to that of a covered question (0.58). The model has to reject such sections.
- **Missed:** "What must they send us?" about a wrong price, and "Can a customer pay in instalments?". Both found other sections of the right policy.
- **Limits:** the set is small, and the same person wrote the policies and the questions. The minimum similarity of 0.55 was chosen after seeing these results.

**With `bonsai-2:4b`:** two policy questions, one off-topic question, one billing question and one policy with hidden instructions were all handled correctly, in 44 to 62 s. One of the two policy answers did not name its source in the text. The API returned the sources anyway. Five questions are a quick check, not a measurement.

**After Phase 6 (2026-12-24):** with the seventh tool, the model answered "When do we send the second reminder?" with a wrong source and without searching. The instructions were made clearer, and the backend now sends such an answer back once. Afterwards, three policy questions, two billing questions and one reminder draft were all correct, in 61 to 76 s. The model searched on its own each time, so the backend rule has only been tested with a simulated model. Six questions are a quick check, not a measurement.

```powershell
uv run python -m evals.retrieval
```
