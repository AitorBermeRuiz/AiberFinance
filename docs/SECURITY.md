# Security: threat model

What this system protects, from whom, and what is deliberately out of scope. It is written for coding agents and the owner, so that a change is as careful as the real risks require and no more. Product principles are in [PRODUCT.md](PRODUCT.md), interface principles in [DESIGN.md](DESIGN.md).

The access model below is the decided deployment; its code is built (#157, #160), and the server and the workflows are still to be set up (#167, #168), so each control names its status.

The system has one trusted user, the owner, who builds and runs it alone (ADR 0001). The risks that matter are real bank data reaching a public place, and the service being reachable from the internet. Most of the work is keeping data in the right place. Access control is a small part of it.

## Assets

| Asset | Where it lives | Why it matters |
|---|---|---|
| The store: one SQLite file with every movement, contact, memo and amount | The server, and its backups | It is the owner's financial life. Even trimmed, it stays private (ADR 0009). |
| Card last four digits | Only the cards table of the store (ADR 0009) | They tell which card paid. They never leave the API or appear in the repo or tracker, and are never put in an AI question (but see the masking row below). |
| Real samples, planning notes, design boards | `.scratch/` and `design/`, git-ignored, on the owner's Mac only | Real notices, statements, amounts and merchants, plus the reasoning behind each decision. |
| The capture token (`AIBERFINANCE_CAPTURE_TOKEN`) | `.env` on both sides, never committed | It is the only key to the two capture operations, the only ones reachable from outside. |
| The AI provider key (`AIBERFINANCE_<PROVIDER>_API_KEY`) | `.env` | Money, and the expenses sent with it (ADR 0011). |
| The review's subscription token (`CLAUDE_CODE_OAUTH_TOKEN`) | A GitHub Actions secret | Whoever holds it spends the owner's Claude subscription. |
| The reminders' private key (`AIBERFINANCE_PUSH_PRIVATE_KEY`) | `.env` | Whoever holds it can sign a reminder as this service. A new one makes every device turn its switch on again ([reminders.md](reminders.md)). |
| The deploy's access to the server (`TS_*` and `DEPLOY_*`) | Secrets of GitHub's `production` environment, which takes only `main` | They name the server and the way in, and the deploy user can run Docker, which is as powerful as root there ([deploy.md](deploy.md)). |
| Server details: domain, webhook path, network layout | `.env` and the private notes | Knowing them is the first step of every outside attack. |
| The owner's start-up data and name (`AIBERFINANCE_OWNER_NAME`) | Private start-up file, `.env` | They are real data. `service/demo/` holds the made-up equivalent. |

## Actors and boundaries

- **The owner's devices** (iPhone, Mac) reach the web app over a private network only. The app has no login of its own: the network is the door (ADR 0001, spec story 155). Nothing in the code may depend on the network product's identity features, so the network product can be replaced by configuration alone (ADR 0001).
- **The workflow engine** lives in the private workflows repo and is the only public door (ADR 0010, story 156). It receives the iOS Shortcut calls and the bank alert emails and forwards them to the two capture operations with the token. The service has no public name. [workflows-contract.md](workflows-contract.md) is the whole interface. Nothing checks the contract across the two repos.
- **The banks' notices and emails** are untrusted text. The service reads them, trims them and stores only what it read. A malformed body gets a `422`, and that answer names the fields, never their values (`api.py`).
- **The external AI provider** receives a trimmed, masked question for each of its three uses (`ai/port.py`):
  - classify an expense: merchant, memo, contact, amount, day and time, and the expense categories with their descriptions;
  - propose a refund: the payment's contact, memo and amount, and the expenses of the 30 days before it with something left;
  - propose a statement template: the first rows of an unknown file, every cell masked.

  In merchant, memo, contact and template cells, runs of four or more digits become `####` before they leave, except a lone year-like group (see the masking row). Category names and descriptions go as written. The provider never receives an account number or a card number. The provider's address is explicit in code (overridden only by `AIBERFINANCE_ANTHROPIC_BASE_URL`, for tests), so a shell's `ANTHROPIC_BASE_URL` cannot redirect the key and the expenses (`ai/providers/anthropic.py`).
- **GitHub** is treated as public. The repo is private now, but code, history, issues, PRs, comments, CI logs and artifacts leave the owner's machines, and what reaches them can stay there even after a fix. The rule of made-up data only (ADR 0010) stays.
- **Coding agents**, Claude Code among them, work on the owner's Mac with read access to `.scratch/` and `design/`. They are trusted to read private data and are the most likely way for it to leak by accident: a real value copied into a fixture, a commit message or an issue.

## Threats and their controls

| Threat | Control | Where | What it does not catch |
|---|---|---|---|
| A real value from a sample reaches git | The private-values check refuses any amount, any number of six or more digits, or any notice merchant or contact found in a sample | `scripts/check_private_values.py` in pre-commit and commit-msg; `make fix` runs it over the working tree | Times of day, amounts written in cents, names that appear only in statements, names under four characters, planning prose. It passes in silence where `.scratch/` is missing (CI, another clone). |
| A real value reaches an issue, PR or comment | The same check over a `gh` command's text and the files it reads (`--body-file`, `--input`, `-F key=@file`) | `scripts/check_published_text.py`, a Claude Code PreToolUse hook in `.claude/settings.json` | Text brought in by `$(cat …)`. The hook exists only in Claude Code, not in other agents. |
| A private folder or `.env` gets committed | `.gitignore`, plus a check that refuses a staged file that `.gitignore` ignores (`git add --force`) | `scripts/check_ignored_files.py` in pre-commit | `--no-verify`. |
| A secret gets committed | gitleaks on the staged changes, and again in CI on every new commit | pre-commit, `secrets` job in `.github/workflows/ci.yml` | Values that do not look like secrets. |
| An agent deletes the private folders or uncommitted work | `git clean`, `--hard`, `git checkout --` and `git stash drop` are denied | `.claude/settings.json` | Other agents, and `rm`. |
| An agent reads the server's secrets | Reading `.env` is denied | `.claude/settings.json` | The deny is configured only for Claude Code; `README.md` shows the file's shape. |
| A stranger posts made-up movements | Every path under `/api/capture/` requires the token, compared in constant time, before the body is read; an empty token never matches | `api.py` (middleware and dependency), `capture/routes.py` | A leaked token: rotate it in both `.env` files. |
| The store's data is published by a network mistake | The service has no public name; only the workflow engine is public; the web app is reachable only over the private network | ADR 0001, ADR 0010; `deploy/compose.yaml` publishes only the web's port, on the server's loopback (#157) | A rule set wrong on the server itself. |
| A card or account number sits in the store or its backups | `trim()` cuts account, card, tax-id and mandate numbers out of every bank text before it is stored. An unknown statement file waits for approval in memory only, never in the store | `shared/trimming.py` (ADR 0009, also applied to hand-typed memos), `statements/statement_formats.py` | Numbers under ten digits, and card numbers written with hyphens (`0000-1111-2222-3333` stays). |
| The AI sees a card or account number | `_masked()` on the merchant, memo and contact of every question and on every template cell | `ai/port.py` | A lone four-digit group that reads as a year (1900 to 2099) passes, so a card's last four written alone can too. This is an accepted shortcut, commented in the code. |
| A prompt or an answer ends up in the log | Failures log the use and the error kind, never the question or the answer | `ai/port.py` `_failed` | |
| A second real payment is swallowed as a duplicate | A notice and a hand entry that could be the same are asked about («¿Es el que apuntaste?»), never joined silently. Only a re-fire within one minute counts as a duplicate | `capture/same_as.py` (the question), `capture/capture.py` (`RecentNotices`, the re-fire), story 18, the contract's `duplicate` | Two identical real purchases within one minute: an accepted risk (spec `## Further Notes`). |
| A wrong tap or a wrong automatic guess loses data | Every private operation that changes data returns `change_id` and can be undone; undo answers `409` rather than overwrite newer work. Exceptions: capture answers `movement_id`, a hand entry answers the movement (taken back with «No existió»), adding an asset answers the asset, turning a device's reminders on or off answers the reminders, and the workflow engine's backup confirmation answers the backup | `changes/`, `store/undoing.py`, stories 64-65, `make hunt` | |
| A forwarded alert email books a movement twice | The workflow forwards only the emails CaixaBank itself sends, checked by sender | Workflows repo, planned in #67 | Until #67 is done, nothing checks it. |
| Someone who breaks into the server reads the backups | Each backup is encrypted to a public key whose private half never touches the server | `backups/` (#159), [backups.md](backups.md) | It is off until the owner sets the public key. The store itself is not encrypted on the server. |
| Server details reach the repo or GitHub | The written rule only: no automated check looks for a host name or webhook path | `CLAUDE.md`, `docs/workflows-contract.md` | Everything: review each diff and issue body for it. |
| The CI pipeline is abused | Actions are pinned by SHA, permissions are minimal, credentials are not persisted, there is no `pull_request_target`, and zizmor lints the workflows. The review job can comment but not push, and skips pull requests from forks | `.github/workflows/ci.yml`, `.github/workflows/claude-review.yml` | |

The hooks are a safety net. The rule itself is "made-up data in the real shape": of a sample, copy the wording, separators and the format of dates, times and amounts, and invent every value, amounts and times included ("Ana López G.", card `**0000`, "Supermercado Ejemplo"). An amount with its time identifies a real movement even with no name. Before committing a fixture built from a sample, run `check_private_values.py <file>` on it.

## Not a threat here

Agents spend no effort on these and propose nothing for them:

- **Other users.** There is one user: no login, roles, permissions, multi-tenancy, per-user data or audit trail by user (ADR 0001, spec `## Out of Scope`). An endpoint without authentication outside `/api/capture/` is correct by design.
- **CORS.** The browser sees one origin; nothing configures CORS (ADR 0001).
- **The owner as an attacker** (inferred). Input from the owner's own app is validated for correctness (`422`, `409`), not as hostile input.
- **Losing a notice while the workflow engine restarts.** The movement comes in later with the statement (ADR 0010).
- **Offline writes.** There is no write queue to protect; writing needs a connection (ADR 0001).
- **Rate limiting, brute force against the private API, DoS hardening, account lockout, session handling.** (inferred) None applies without public exposure or login. The capture door's protection is a long random token.
- **What the AI is meant to see.** Merchants, contacts, memos, amounts, days and times reaching the AI is decided (spec `### Architecture`). Mask only long numbers; masking more would cost proposal quality for no decided benefit.
- **Local development.** `dev-token`, the demo store, `localhost` without TLS (inferred) and the made-up AI in `service/demo/` are fine as they are. Tests and the e2e suite never call the real AI (`README.md`).
- **Reading the private folders.** Agents may read `.scratch/` and `design/` freely to understand a case. The care is in what gets written elsewhere: mask long numbers when printing a sample, and never paste its values outside them (`scripts/private_samples.py`).

## Open and known

- **Concurrency is real even with one user.** A capture can arrive during a long write, so a write holding the store's lock never waits for the AI (ADR 0013).
- **Not in place yet**: the sender filter (#67). Encrypted backups (#159, #161), the containers (#157) and deploy from main (#160) are built, and protect nothing until the server is set up (#167, #168).

## When you touch security-relevant code

You must:

- Keep every new capture operation under `/api/capture/` (`CAPTURE_DOOR`), so the token covers it. Keep every private operation out of it, and keep the workflow engine limited to the operations in [workflows-contract.md](workflows-contract.md).
- Pass every bank text through `trim()` before it is stored, and leave its output unchanged: statement lines are recognised by their trimmed text (ADR 0009).
- Send the AI only questions built in `ai/port.py`, through `_masked()`, and keep a fallback for every use (ADR 0011, ADR 0013).
- Keep last four digits, account numbers, tax ids and mandates out of every response (spec `### API contract`), and the question and answer texts out of logs and error messages.
- Write server details only as "see `.env` and the private notes" (`docs/workflows-contract.md`).
- Return `change_id` and `summary` from every private operation that changes data, so it can be undone (spec `### API contract`). Run `make hunt` after changing what a change records or undoes. After changing the notice reader or `trim`, run `make private-check` and report its counts.

You need not:

- Add authentication, authorisation, CSRF tokens, rate limits or security headers to the private API as part of an unrelated change.
- Ask before reading the private samples, before using the demo store and `dev-token`, or before running the real AI on the demo store when `.env` configures it (inferred). Private samples never go to the real AI.
- Treat a value in `service/demo/` or a test fixture as sensitive: they are made up, and the checks above guard the real ones.
