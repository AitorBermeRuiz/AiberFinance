# AiberFinance

Self-hosted personal finance tracker for a single user: bank movements are captured automatically, cash is entered by hand, and every month the records are reconciled against the bank statements.

Work in progress. The domain language is in [GLOSSARY.md](GLOSSARY.md) and the design decisions in [docs/adr/](docs/adr/); both are written in Spanish.

## The service

`service/` is the Python API (FastAPI) and the only owner of the store, a single SQLite file. It needs [uv](https://docs.astral.sh/uv/), which installs the right Python by itself.

Set it up:

```sh
cd service
uv sync
```

To see it all running, `make dev` from the repo root installs what is missing, generates the demo store (`demo.db`) and starts the service and the web on it, then open http://localhost:5173; Ctrl+C stops both. The demo store is generated anew on every start, so what you change in it lasts until the next one. It runs with the made-up AI, or with the real one when the `.env` at the repo root configures it (below). The rest of this section is the same thing by hand.

Run it locally. The store is created on first start at the path in `AIBERFINANCE_STORE` (default `aiberfinance.db` in the current folder, ignored by git). A new store takes the start-up data in `AIBERFINANCE_STARTUP_DATA`: `service/demo/startup.sql` holds made-up accounts, cards and categories; the owner's real ones are private and never committed. They need one row the schema does not make: the category Piso, permanent (`permanent = 1`), pointing to the flat's asset (`asset_id`), with a planned cap row; the demo's has it. A category pointing to an asset counts as fixed whether or not it has the permanent mark. `demo/generate.py` builds the demo store on top of it: about three years of made-up card purchases that end yesterday, the most recent ones still pending. The same seed (`--seed`, 1 unless given) on the same day gives the same store, and a path that already exists is refused. `AIBERFINANCE_OWNER_NAME` (optional) is the owner's name as the banks write it: a statement line naming them is a transfer, not an expense. The service refuses to start without `AIBERFINANCE_CAPTURE_TOKEN`, the token the capture operation asks for (see `docs/workflows-contract.md`):

```sh
cd service
rm -f demo.db && uv run python demo/generate.py demo.db
AIBERFINANCE_STORE=demo.db AIBERFINANCE_CAPTURE_TOKEN=dev-token \
  uv run uvicorn --factory --app-dir demo serve:app --reload
```

`demo/serve.py` starts it with a made-up AI that needs no key: it puts any restaurant in Alimentación, so a restaurant remembered as Ocio shows Alimentación as the AI's alternative. `aiberfinance.api:app_from_env` starts it with the real AI that `AIBERFINANCE_AI_PROVIDER` names (`anthropic` today), on the model in `AIBERFINANCE_AI_MODEL` (for example `claude-opus-5-5`; no model is fixed in code), and without an AI when no provider is set (memory or Otros then propose). With a provider set, the service refuses to start without a model or with a provider it does not know; without the provider's key (`AIBERFINANCE_ANTHROPIC_API_KEY` for Anthropic) it logs a warning and runs without the AI. Keep them in `.env` at the repo root, which git ignores, and never commit the key:

```sh
# .env
AIBERFINANCE_AI_PROVIDER=anthropic
AIBERFINANCE_AI_MODEL=claude-opus-5-5
AIBERFINANCE_ANTHROPIC_API_KEY=<your key>
```

```sh
cd service
AIBERFINANCE_STORE=demo.db AIBERFINANCE_CAPTURE_TOKEN=dev-token \
  uv run --env-file ../.env uvicorn --factory aiberfinance.api:app_from_env
```

The AI receives the expense's trimmed merchant text, memo and contact, its amount, day and time, and the expense categories with their descriptions; never a card, its last four digits or an account. A capture waits up to 5 s for its answer; a failure, a refusal or no answer in time is logged as a warning and the proposal falls back to memory or Otros. Tests and the end-to-end suite never call the real API. Adding a provider is one module in `service/src/aiberfinance/ai/providers/` with its `answer`, one line in its `PROVIDERS` registry and its SDK in `service/pyproject.toml`.

Then `curl http://127.0.0.1:8000/api/inbox` answers the inbox, and `/docs` shows every operation. To capture a made-up notice, with the token the service started with:

```sh
export AIBERFINANCE_CAPTURE_TOKEN=dev-token
curl -X POST http://127.0.0.1:8000/api/capture/notices -H "X-Api-Token: $AIBERFINANCE_CAPTURE_TOKEN" -H 'Content-Type: application/json' \
  -d '{"source": "openbank", "raw_text": "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en SUPERMERCADO EJEMPLO ES."}'
```

## The web app

`web/` is the interface (React, Vite, TypeScript), with one folder per screen in `web/src/screens/`. It needs npm and the Node version that `web/.nvmrc` names. Set it up once, and again whenever `web/package-lock.json` changes:

```sh
cd web
npm ci
npx playwright install chromium
```

Run it together with the service: start the service as above in one terminal, then in a second one:

```sh
cd web
npm run dev
```

and open http://localhost:5173. The browser sees one origin: Vite forwards `/api` to the service at `http://127.0.0.1:8000` (set `AIBERFINANCE_API` to point elsewhere), so nothing configures CORS.

The web's API types in `web/src/api/schema.ts` are generated from the service's OpenAPI document. After changing the API, regenerate them from the repo root with `make api-types` and commit the result.

The web stays on TypeScript 6 for now: the type generator (openapi-typescript) needs the compiler's JavaScript API, which TypeScript 7 no longer ships. The `overrides` entry in `web/package.json` lets it run on 6 although it declares 5; move to 7, and drop the entry, once the generator supports it.

## Checks

```sh
make check
```

runs, from the repo root, everything that must pass before a change lands:

- the git hooks' size check and commit-message check (see below), with the service's linter, formatter, type checker and tests;
- the service's linter and formatter check (ruff), its strict type checker (mypy) and the API test suite (pytest);
- the web's linter and formatter check (Biome), type checker (tsc) and unit tests (Vitest);
- the contract check, which regenerates the web's API types and fails when they differ from the committed ones;
- the end-to-end suite (Playwright), which starts the service on a freshly generated demo store and the built web app, opens them in a browser at an iPhone and a Mac size, and saves a screenshot of each screen at each size in `web/screenshots/`. Every test runs on its own copy of the demo store, on the fixed day `NOW` in `web/e2e/test.ts`, so the tests run in parallel and read the same on any day; a spec imports `test` and `expect` from `./test.ts`, never from `@playwright/test`.

It installs the web's dependencies when `web/package-lock.json` changes.

When the linter or formatter check fails, `make fix` repairs what a tool can: it formats both parts and applies the linters' safe fixes.

Run `make hooks` once per clone to switch on the git hooks in `.githooks/`, which guard every commit and push from your machine:

- pre-commit refuses a staged source file over about 5,000 tokens (its size in bytes divided by four; docs, tests, lock files and generated code are exempt) and anything [gitleaks](https://github.com/gitleaks/gitleaks) takes for a secret, so gitleaks must be installed;
- commit-msg refuses a message that carries AI attribution: a `Co-Authored-By` trailer or a "Generated with" line;
- pre-push runs `make check` and refuses the push when it fails.

GitHub runs the same command on every pull request and every push to main, in the `check` job of `.github/workflows/ci.yml`, and keeps that run's screenshots as its `e2e-screenshots` artifact. Main only takes pull requests whose `check` is green. Two more jobs run beside it: gitleaks scans the new commits for secrets and zizmor lints the workflows. When a pull request opens or leaves draft, `.github/workflows/claude-review.yml` has Claude comment on its bugs and on what breaks `REVIEW.md`, the design rules `/code-review` also follows on your machine. It skips a pull request that only changes documentation, and one of up to 100 lines of code that a cheap model finds harmless; run the job again to have it reviewed anyway. It runs on the `CLAUDE_CODE_OAUTH_TOKEN` secret (`claude setup-token` makes one) and blocks nothing.
