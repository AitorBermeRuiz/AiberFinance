# Development guide

How each part runs by hand, what every check covers and how the README's images are made. The [README](../README.md) has the short version.

## The service

`service/` is the Python API (FastAPI) and the only owner of the store, a single SQLite file. It needs [uv](https://docs.astral.sh/uv/), which installs the right Python by itself.

Set it up:

```sh
cd service
uv sync
```

To see it all running, `make dev` from the repo root installs what is missing, generates the demo store (`demo.db`) and starts the service and the web on it, then open http://localhost:5173; Ctrl+C stops both. The demo store is generated anew on every start, so what you change in it lasts until the next one. It runs with the made-up AI, or with the real one when the `.env` at the repo root configures it (below). The rest of this section is the same thing by hand.

Run it locally. The store is created on first start at the path in `AIBERFINANCE_STORE` (default `aiberfinance.db` in the current folder, ignored by git). A new store takes the start-up data in `AIBERFINANCE_STARTUP_DATA`: `service/demo/startup.sql` holds made-up accounts, cards and categories; the owner's real ones are private and never committed. They need one row the schema does not make: the category Piso, permanent (`permanent = 1`), pointing to the flat's asset (`asset_id`), with a planned cap row; the demo's has it. A category pointing to an asset counts as fixed whether or not it has the permanent mark. `demo/generate.py` builds the demo store on top of it: about three years of made-up card purchases that end yesterday, the most recent ones still pending. The same seed (`--seed`, 1 unless given) on the same day gives the same store, and a path that already exists is refused. `AIBERFINANCE_OWNER_NAME` (optional) is the owner's name as the banks write it: a statement line naming them is a transfer, not an expense. The service refuses to start without `AIBERFINANCE_CAPTURE_TOKEN`, the token the capture operation asks for (see [the workflows contract](workflows-contract.md)):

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

The AI receives the expense's trimmed merchant text, memo and contact, its amount, day and time, and the expense categories with their descriptions; never a card, its last four digits or an account. A capture waits up to 5 s for its answer; a failure, a refusal or no answer in time is logged as a warning and the proposal falls back to memory or Otros. An upload shows its progress, so it waits up to 20 s for each answer, asks once more a question that failed and has four waiting at a time, after a first one of each kind that goes alone: the provider compiles a new JSON schema on its first request, which makes that one slower. After five questions in a row without an answer it takes the AI as down and does not ask the rest. What still has no answer falls back too, and the upload's panel, its summary and each payment's reason say so. The times are at the top of `service/src/aiberfinance/ai/port.py`. Tests and the end-to-end suite never call the real API. A payment that nothing links to an expense (no rule, expected refund, merchant, memory or answer of the AI) is left without one, as pending income in Otros ingresos, for the owner to choose; only one with neither a memo nor a shop is guessed to pay back the latest expense of the 3 days before it where it fits, and its reason says it is a guess. Adding a provider is one module in `service/src/aiberfinance/ai/providers/` with its `answer`, one line in its `PROVIDERS` registry and its SDK in `service/pyproject.toml`.

Then `curl http://127.0.0.1:8000/api/inbox` answers the inbox, and `/docs` shows every operation. The [README](../README.md#run-the-demo) captures a made-up notice.

Every night at 03:00, Madrid time, it leaves an encrypted backup of the store in a folder, once it has a public key: [Backups](backups.md) says how to turn that on, take one by hand, test one and restore one.

At 08:00 and 18:00, and on the last day of the month for the surplus, it sends the reminders over Web Push, once it has a key: [Reminders](reminders.md) says how to turn them on. The service worker that shows them is only in the built app, so under `npm run dev` the switch is dimmed. The end-to-end tests of the switch replace the browser's subscription, and the ones of the reminder itself hand it to the worker: no test reaches a real push service.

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

### Installed and offline

The built app can be installed: in Safari, Share › Add to Home Screen on the iPhone and File › Add to Dock on the Mac. Browsers only allow it over HTTPS or on `localhost`.

Its service worker, `web/src/offline/sw.ts`, keeps the app and what each screen reads as it opens, unencrypted on the device. The network goes first and the copy is shown only when the service does not answer. Removing the installed app, or the site's data in the browser, removes the copy.

- A new address that a screen reads as it opens goes in the list at the top of `sw.ts`, or that screen opens empty offline.
- A button that sends a change is a `WriteButton` (`web/src/controls/WriteButton.tsx`), which dims with no connection.
- `npm run dev` installs no service worker. To see the app open offline, run the end-to-end tests of `web/e2e/the-app-opens-offline-with-what-it-last-saw.spec.ts`, which use the built one.

## The containers

`deploy/` holds what runs the app on a server, and it runs the same on any machine with Docker:

- `compose.yaml`: two containers. The web one serves the built app and forwards `/api` to the service, so the browser sees one origin. It listens on the machine's loopback only, for a private network's proxy to publish it; the service publishes no port.
- `service.Dockerfile` and `web.Dockerfile`: their images, built from the repo root. `.dockerignore` lets in only what they need, so a new file they use must be named there.
- `compose.demo.yaml`: the changes that run them on a made-up store, in a project of its own.

`make containers-up` takes the settings from `.env` when the containers start; no image holds them. Put a value that holds a `$` in single quotes, or Compose cuts it short. Three settings mean something else there:

- `AIBERFINANCE_STORE` is ignored: the store is `/data/aiberfinance.db` in the volume `aiberfinance_store`. Rebuilding, restarting and `make containers-down` leave it alone; `docker volume rm aiberfinance_store`, once they are stopped, deletes it.
- `AIBERFINANCE_STARTUP_DATA` is the absolute path of the SQL file on the machine, which every user must be able to read. Only the first start uses it; take the line out of `.env` afterwards, because the containers do not start when the file it names is gone.
- `AIBERFINANCE_WEB_PORT` is the port on the loopback, 8080 by default (`AIBERFINANCE_DEMO_WEB_PORT`, 8081, for the demo).

`GET /api/deploy` answers the commit the service's image was built from, ending in `-dirty` when the checkout held uncommitted changes. Run from source, it answers `null`.

Containers of another compose, such as the workflow engine's, reach the service by joining the network `aiberfinance` and calling `http://aiberfinance-service:8000`.

`make containers-check` builds the images and tests all this on a made-up store: the ports, the token, the commit, the store after a rebuild, and what enters the images. It also makes a deploy to a folder of this machine, as CI makes it to the server. It needs Docker, so it is not part of `make check`; CI runs it in the `containers` job.

## Checks

```sh
make check
```

runs, from the repo root, everything that must pass before a change lands:

- the git hooks' size check and commit-message check (see below), with the service's linter, formatter, type checker and tests; the linter, formatter and type checker also read the containers' tests in `deploy/`;
- the service's linter and formatter check (ruff), its strict type checker (mypy) and the API test suite (pytest);
- the web's linter and formatter check (Biome), type checker (tsc) and unit tests (Vitest), one of which holds every stylesheet to the tokens of [`DESIGN.md`](../DESIGN.md);
- the contract check, which regenerates the web's API types and fails when they differ from the committed ones;
- the end-to-end suite (Playwright), which starts the service on a freshly generated demo store and the built web app, opens them in a browser at an iPhone and a Mac size, and saves a screenshot of each screen at each size in `web/screenshots/`. Every test runs on its own copy of the demo store, on the fixed day `NOW` in `web/e2e/test.ts`, so the tests run in parallel and read the same on any day; a spec imports `test` and `expect` from `./test.ts`, never from `@playwright/test`.

It installs the web's dependencies when `web/package-lock.json` changes.

When the linter or formatter check fails, `make fix` repairs what a tool can: it formats both parts and applies the linters' safe fixes.

Run `make hooks` once per clone to switch on the git hooks in `.githooks/`, which guard every commit and push from your machine:

- pre-commit refuses a staged source file over about 5,000 tokens (its size in bytes divided by four; docs, tests, lock files and generated code are exempt) and anything [gitleaks](https://github.com/gitleaks/gitleaks) takes for a secret, so gitleaks must be installed;
- commit-msg refuses a message that carries AI attribution: a `Co-Authored-By` trailer or a "Generated with" line;
- pre-push runs `make check` and refuses the push when it fails.

GitHub runs the same command on every pull request that is not a draft, and on a push to main unless the pull request's own run already checked it (`.github/workflows/ci.yml`). It spreads it over five machines: the `all-but-e2e` job runs every step of `make check` but the end-to-end suite, a step added later included, and four `e2e` jobs run a quarter of that suite each (`make e2e E2E_SHARD=1/4`). The `check` job is green only when all of them passed, and the run keeps the screenshots of the four as its `e2e-screenshots` artifact. Main's branch rule merges no pull request whose `check` is not green; `containers` it does not require, so look at that one yourself. The `quick` job goes first: gitleaks scans the new commits for secrets and zizmor lints the workflows. Then `containers` runs `make containers-check` beside `check`, and `bench` runs [the benchmark](#the-benchmark) and holds nothing back. On main, once `quick`, `check` and `containers` are green and deploys are switched on, a commit that changes what the server runs is deployed: [Deploying](deploy.md) says how, and how to roll back. When a pull request opens or leaves draft, `.github/workflows/claude-review.yml` has Claude comment on its bugs and on what breaks `REVIEW.md`, the design rules `/code-review` also follows on your machine. It skips a pull request that only changes documentation, and one of up to 100 lines of code that a cheap model finds harmless; run the job again to have it reviewed anyway. It runs on the `CLAUDE_CODE_OAUTH_TOKEN` secret (`claude setup-token` makes one) and blocks nothing.

A private repo has a monthly allowance of GitHub's minutes, about 2,000 on the free plan, and a full run takes about 20, as every job counts in whole minutes. When it runs out, checks and deploys stop until the next month. So the whole run happens once for each thing that can land, and no check is left out of it:

- **A draft runs only `quick`.** Open a pull request as a draft (`gh pr create --draft`) and mark it ready (`gh pr ready`) when it is finished: that starts the rest, and GitHub merges no draft. To go on working on it, `gh pr ready --undo` first.
- **A push to main whose files the pull request's own run already checked runs only `quick`** (`scripts/needs_checks.py` decides it). Bring the branch up to date with `make merge-main` before marking it ready, and main is not checked twice.

## The benchmark

```sh
make bench
```

builds the web and measures what the owner waits for: reading each screen, capturing a notice, uploading a statement of 300 lines, and the size of the JavaScript the web starts with. It prints one table with each result beside its budget and fails when any is over. Each request is timed ten times on a fresh copy of the demo store, generated on a fixed day, with the made-up AI; its result is the median.

It takes under a minute and is not part of `make check` nor of the pre-push hook: run it when a change could slow the app down. CI runs it in the `bench` job on every pull request that is not a draft, and on a push to main unless the pull request's own run already checked it, and writes the table to the run's summary. A red `bench` blocks neither a merge nor a deploy, until its timings on GitHub's machines are known.

The budgets are at the top of `service/demo/benchmark.py` and are raised only with the owner's approval. To measure something else, add an entry to `MEASUREMENTS` there.

## The README's images

The README is written twice, `README.md` in English and `README.es.md` in Spanish: change both together.

- **Logo**: `web/public/logo.svg`, one file for the app's header, the browser tab and the README.
- **Banners**: `docs/assets/banner-en.svg` and `banner-es.svg`, written by hand and animated with CSS. They differ only in their texts, and each holds a copy of the logo's path. Change them together.
- **Screenshots**: `make readme-shots` takes them all again on the end-to-end suite's demo store, on its fixed day, with the banks' names replaced by plain ones. Run it after a change they would show.
- **Video**: a file attached to a GitHub comment, since GitHub plays a video inside a README only from its own attachment addresses.
