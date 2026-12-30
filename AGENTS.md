# AiberFinance

Self-hosted personal finance system for a single owner, built in this repo: bank movements come in automatically, cash is entered by hand, and each month the records reconcile with the bank statements. `service/` is the Python API, `web/` the React app that shows it and `deploy/` the containers that run both on a server; `README.md` says how to run them and `docs/development.md` covers each part in detail.

## Private data

`.scratch/` and `design/` are git-ignored and hold real bank data, planning notes and design boards; `.gitignore` keeps them out of this repo, and the pre-commit hook refuses a file staged past it. They stay on this machine: never add them to git or copy their contents anywhere. `.claude/settings.json` denies the git commands that discard what no commit holds (`git clean`, `--hard`, `git checkout --`, `git stash drop`): `git clean -x` would delete these folders for good, and the others lose uncommitted work.

The repo is private on GitHub, and still everything committed or published there (code, tests, docs, issues, PRs) uses made-up data in the real shape: invented people ("Ana López G."), card `**0000`, generic merchants ("Supermercado Ejemplo"), invented amounts. The pre-commit hook, and a Claude Code hook on every `gh` command, refuse a value that appears in a private sample. Nothing about the server goes in either (domain, webhook path, network layout): point to `.env` or the private notes instead. `.env` holds the server's secrets, so reading it is denied too; `README.md` shows its shape.

## Building

- **Spec**: GitHub issue #3, built one milestone at a time. A ticket's `Spec:` line names the sections and user stories it implements. The spec is 60 KB, so save it once (`gh issue view 3 --json body -q .body > <temp file>`) and read those by heading or story number. Its `### Architecture` and `## Testing Decisions` sections hold the rules every change follows.
- **Principles**: read `docs/PRODUCT.md` before adding a feature, changing what confirms a movement or what a figure counts, or proposing scope; `docs/DESIGN.md` before changing anything the owner sees; `docs/SECURITY.md` before touching capture, trimming, the AI's questions, the hooks or access, and before proposing a security measure.
- **Progress**: `.scratch/finanzas-automaticas/hitos.md`. Its first two sections are what a ticket needs: «De un vistazo» says which milestone is in progress, and the table «Dónde está cada cosa» locates the private planning material (drafts, real samples and the reasoning behind each decision).
- **Layout**: the service is organised by area (ADR 0014): one package per area under `service/src/aiberfinance/`, where `routes.py` adds the area's endpoints, `schemas.py` holds the models they take and give (every model the OpenAPI document shows), and the other modules hold its logic; `shared/` holds what every area uses and `api.py` builds the app. Three rules the folders do not state. Inside the service, only the `store/` package touches SQLite. A service test drives its behaviour through the HTTP API with the fixtures in `conftest.py`, one file per behaviour. `service/demo/` holds made-up data only (the start-up data, and the three years of movements `generate.py` builds on it for `make dev` and the end-to-end tests): the owner's own start-up data is private.
- **Checks**: while you work, run the test file you are changing (`uv run --locked --directory service pytest tests/<file>.py`, `npm --prefix web run test -- <file>`), then the check of the area you changed (`make service-check`, `make web-check`, `make e2e`). `make check` runs everything that must pass before a change lands, so run it once, before the change lands; it stops at the first failing step, and `make -k check` runs every step and shows every failure. Run `make fix` before it: it formats, applies the linters' safe fixes, and runs the pre-commit's size and private-value checks over the working tree. After changing the API, `make api-types` regenerates the web's types. After bumping `SCHEMA_VERSION`, `make schema-hash` records the schema's hash. After changing what a change records or undoes, `make hunt` runs the undo property test with 2,000 sequences (3 to 5 min). After a change that could slow a screen, a capture or an upload, `make bench` measures them against their budgets. `make merge-main` brings a branch up to date with main. Open a PR as a draft and mark it ready (`gh pr ready`) once it is finished and up to date: GitHub's minutes are limited, and only a ready PR runs the whole CI. After changing `deploy/`, `.dockerignore` or what the service or the web needs to build or start, `make containers-check` (it needs Docker). After changing the notice reader or `trim`, `make private-check` runs both over the private samples and prints counts you can report.
- **README**: `README.es.md` is its Spanish translation, so change both together. After a change its screenshots would show, run `make readme-shots`. The logo, the banners and the video are in the last section of `docs/development.md`.
- **Design**: before creating or changing anything a screen shows, and to audit or redesign one, use the `design-page` skill (`.agents/skills/design-page/`). `DESIGN.md` is the target, taken from four official standards; where the app differs from it, the app is what changes.
- **Parallel worktrees**: before handing tickets to agents in worktrees, or when working in one, read `docs/agents/worktrees.md`.
- **Cloud sessions**: when `CLAUDE_CODE_REMOTE` is `true`, read `docs/agents/cloud.md` first: the private folders are missing and `gh issue` and `gh pr` fail there.
- **Seeing it run**: before reporting a change done, verify it in the running app with the `verifier-app` skill (`.agents/skills/verifier-app/`): `make verify-up` starts the app beside `make dev`, `make verify-look` looks at every screen and runs the flows written for the change, `make verify-down` stops it.

## Language

Code, commits, PRs, the spec and tickets are in English; the interface's texts are in Spanish. `GLOSSARY.md` and `docs/adr/` are in Spanish; when writing in English, use each glossary term's `_English_` name.

## Decisions

`docs/adr/` holds the accepted decisions; where the spec and an ADR disagree, the ADR wins. The reasoning behind each one is in the planning map, which the table in `hitos.md` locates.

## CodeGraph

`.codegraph/` is git-ignored: the post-checkout hook builds it in a new clone or worktree, and wherever it is missing, run `codegraph init -y` before exploring the code.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues. Read one with `gh issue view <n> --json title,body,comments`; `--comments` alone prints the comments without the body. See `docs/agents/issue-tracker.md` to create, link or close one.

### Triage labels

The five default triage labels, unchanged (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. Find a term by its name in code with ``grep -n -B3 -A2 '_English_: `split`' GLOSSARY.md``. See `docs/agents/domain.md`.
