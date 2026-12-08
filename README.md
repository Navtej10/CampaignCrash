# CampaignCrash

Crash-test your marketing campaign before you spend money on it.

CampaignCrash simulates how different audience personas (student, parent,
professional, price-sensitive buyer, first-time customer, existing customer)
read your ad + landing page, then clusters their reactions into named
confusion points, scores the campaign on a few dimensions with reasons
attached to each score, and proposes targeted fixes.

## Structure

```
campaigncrash/
  backend/     FastAPI service — persona simulation, clustering, scoring
  frontend/    React + Vite + TypeScript UI
```

## Quick start

### Backend

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # configure GROQ_API_KEY or GEMINI_API_KEY, or leave blank for mock mode
uvicorn app.main:app --reload --port 8000
```

> **Billing safety:** When using `LLM_PROVIDER=gemini` with `GEMINI_API_KEY`, **never enable billing on that key's Google Cloud project**. The backend enforces a strict Gemma model allowlist (`gemma-4-31b-it`, `gemma-4-26b-a4b-it`, etc. unless `ALLOW_NON_GEMMA=1`) and a free-tier rate governor (`GEMINI_RPM`, `GEMINI_TPM`, `GEMINI_RPD`).

Without an API key set for the active `LLM_PROVIDER` (or with `MOCK_MODE=1`), the engine runs in **mock mode**: it makes zero API calls and returns realistic canned personas, creative readings, and scores.

### Environment variables

- `LLM_PROVIDER`: `groq` (default) or `gemini`
- `LLM_FALLBACK`: `none` (default) or `groq` (routes to Groq on Gemini daily quota exhaustion)
- `GEMINI_API_KEY`, `GEMMA_MODEL` (default `gemma-4-31b-it`), `ALLOW_NON_GEMMA` (`0`), `GEMINI_TIMEOUT_SECONDS` (`60`)
- `GEMINI_RPM` (`10`), `GEMINI_TPM` (`10000`), `GEMINI_RPD` (`800`), `GEMINI_MAX_CONCURRENCY` (`2`), `GEMINI_MAX_WAIT_SECONDS` (`90`), `GEMINI_MAX_CALLS_PER_RUN` (`40`), `GEMINI_IMAGE_TOKEN_ESTIMATE` (`1200`), `USAGE_DB_PATH` (`./data/usage.db`)
- `MAX_RUNS_PER_IP_HOUR` (`3`), `MAX_RUNS_PER_IP_DAY` (`10`)
- `GROQ_API_KEY`, `CAMPAIGNCRASH_MODEL`, `DEV_LIGHT_MODE`, `MOCK_MODE`, `CORS_ORIGINS`

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The dev server proxies `/api` to
`http://localhost:8000`.

## Design decisions baked into this scaffold

- **Scores always carry a reason.** `DimensionScore` in `models.py` requires
  a `reason` string pulled from persona reactions — there's no bare number
  anywhere in the schema. Don't add one.
- **Disagreement is a first-class field**, not something averaged away. See
  `DisagreementPoint` and the `DisagreementPanel` component.
- **Separate, modular pipeline stages:** `generate_personas` → `generate_reactions` →
  parallel (`cluster_confusion` + `identify_strengths`) → deterministic `compute_headline_metrics`
  + anchored `score_dimensions` (low temperature) → `suggest_fixes`.
- **Platform vs. Format separation:** `CampaignInput.platform` supplies uniform
  `PLATFORM_CONTEXT` to every persona rather than per-persona platform notes.
- **Apples-to-apples re-testing via `run_id` store:** Every run is assigned a
  `run_id` and stored in an in-memory TTL store (`_RUN_STORE` in `engine.py`)
  with its generated persona roster and results. `POST /api/crash-test/retest`
  re-runs evaluation on revised copy using the exact same persona set and
  computes before/after score, headline, and cluster deltas.
- **No live URL fetching.** Landing page content is pasted as text or uploaded
  as a screenshot. Don't add a scraper unless you have real spare time.

## Next build steps (not yet done)

- Wire real prompts in `backend/app/prompts.py` — the current ones are
  starting points, not tuned.
- Add streaming so persona reactions appear one at a time in the UI instead
  of waiting for the whole batch.
- Add a screenshot-upload path for the landing page instead of text-only.
