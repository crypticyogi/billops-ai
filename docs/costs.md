# Cost policy and register

**Budget: zero additional cost.** No paid APIs or hosting, no billing accounts, no payment details, no trials, no promotional credits. The application must work with no external API.

Before adding an external service, check its official pages for a free option usable in Germany and record it here.

## In use or planned

Checked 2026-12-22 unless noted.

| Component | Finding | Source |
|---|---|---|
| Docker Desktop | Free for personal use, education and non-commercial open source | [Docker](https://docs.docker.com/subscription/desktop-license/) |
| GitHub Actions | Standard runners are free for public repositories. Keep this repo public and never use larger runners | [GitHub](https://docs.github.com/en/billing/concepts/product-billing/github-actions) |
| Ollama (Phase 3) | Running models on your own hardware is free. Do not use its paid cloud models | [Ollama](https://ollama.com/pricing) |
| `bge-small-en-v1.5` embeddings (Phase 4) | MIT licence, runs locally | [Hugging Face](https://huggingface.co/BAAI/bge-small-en-v1.5) |
| PostgreSQL 17 with pgvector (`pgvector/pgvector:pg17` image) | Open source under the PostgreSQL licence, runs locally | [PostgreSQL](https://www.postgresql.org/about/licence/), [pgvector](https://github.com/pgvector/pgvector/blob/master/LICENSE) |
| Python and npm packages (Phases 1 and 2) | All open source and run locally. Mostly MIT, BSD, ISC and Apache 2.0. Exceptions: `psycopg` (LGPL 3.0), and a few build and test tools (MPL 2.0) | Licence metadata of the installed packages |

## Local LLM candidates (Phase 3)

None has been measured on the project's hardware yet.

| Model | Download | Licence |
|---|---|---|
| [`bonsai-2:4b`](https://ollama.com/library/bonsai-2) | 1.6 GB | Apache 2.0 |
| [`bonsai-2:9b`](https://ollama.com/library/bonsai-2) | 3.2 GB | Apache 2.0 |
| [`qwen3:4b`](https://ollama.com/library/qwen3) | 2.5 GB | To be confirmed before use |

## Not approved for use

| Service | Reason |
|---|---|
| Claude API | Billed separately; [not included in Claude Pro](https://support.claude.com/en/articles/9876003) |
| Gemini free tier | Possible backup for local development only, and only with the owner's approval. [No billing account needed](https://aistudio.google.com/docs/billing) and [available in Germany](https://aistudio.google.com/docs/available-regions), but some projects need verification. [Its terms](https://aistudio.google.com/docs/terms) allow review of submitted content and require paid services for apps made available to EEA users |
| Cloud hosting | Out of scope. The demo is a recorded video and a local setup |
