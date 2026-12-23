# Cost policy and register

**Budget: zero additional cost.** No paid APIs or hosting, no billing accounts, no payment details, no trials, no promotional credits. The application must work with no external API.

Before adding an external service, check its official pages for a free option usable in Germany and record it here.

## In use or planned

Checked 2026-12-22 unless noted.

| Component | Finding | Source |
|---|---|---|
| Docker Desktop | Free for personal use, education and non-commercial open source | [Docker](https://docs.docker.com/subscription/desktop-license/) |
| GitHub Actions | Standard runners are free for public repositories. Keep this repo public and never use larger runners | [GitHub](https://docs.github.com/en/billing/concepts/product-billing/github-actions) |
| Ollama (Phase 3) | Running models on your own hardware is free. Do not use its paid cloud models; cloud features are switched off with `OLLAMA_NO_CLOUD=1` | [Ollama](https://ollama.com/pricing) |
| `bge-small-en-v1.5` search model | MIT licence, runs locally. 67 MB in the [compact version](https://huggingface.co/qdrant/bge-small-en-v1.5-onnx-q), downloaded once without an account | [Hugging Face](https://huggingface.co/BAAI/bge-small-en-v1.5) |
| PostgreSQL 17 with pgvector (`pgvector/pgvector:pg17` image) | Open source under the PostgreSQL licence, runs locally | [PostgreSQL](https://www.postgresql.org/about/licence/), [pgvector](https://github.com/pgvector/pgvector/blob/master/LICENSE) |
| Python and npm packages (Phases 1 to 5) | All open source and run locally. Mostly MIT, BSD, ISC and Apache 2.0. Exceptions: `psycopg` (LGPL 3.0), and a few build and test tools (MPL 2.0) | Licence metadata of the installed packages |

## Optional: Gemini free tier

Checked 2026-12-23. Approved by the owner as an optional mode. It is off by default, and the application works fully without it.

| Point | Finding |
|---|---|
| Price | `gemini-helium` and `gemini-4-hydrogen` input and output are [free of charge on the free tier](https://ai.google.dev/gemini-api/docs/pricing) |
| Payment details | [No billing account is needed](https://ai.google.dev/gemini-api/docs/billing). **Never link one to the project**, so usage above the free limit is refused, not charged |
| Limits | Set per project and model, and can change. On 2026-12-23, Google stopped `gemini-4-hydrogen` after 20 requests, which is about 10 questions. Current values are shown in [Google AI Studio](https://aistudio.google.com/rate-limit) |
| Verification | Some projects need a [check with a phone](https://ai.google.dev/gemini-api/docs/verification), without payment details |
| Data | For users in the EEA, [the paid-tier data terms also apply to free use](https://ai.google.dev/gemini-api/terms). This project only sends synthetic data |
| **Restriction** | In the EEA, [apps offered to users must use the paid service](https://ai.google.dev/gemini-api/terms). Use the free tier only for yourself on your own computer, never for a public website |

## Local model (Phase 3)

[`bonsai-2:4b`](https://ollama.com/library/bonsai-2) is in use: 1.6 GB, Apache 2.0. See the [evaluation](../backend/evals/README.md).

`qwen3:4b` (2.5 GB, Apache 2.0) was tried briefly and removed. It wrote long reasoning before choosing a tool, which is too slow on this laptop.

## Not approved for use

| Service | Reason |
|---|---|
| Claude API | Billed separately; [not included in Claude Pro](https://support.claude.com/en/articles/9876003) |
| Cloud hosting | Out of scope. The demo is a recorded video and a local setup |
