# AiberFinance

Self-hosted personal finance system for a single owner, built in this public repo: bank movements come in automatically, cash is entered by hand, and each month the records reconcile with the bank statements. `service/` is the Python API and `web/` the React app that shows it; `README.md` says how to run both.

## Private data

`.scratch/` and `design/` are git-ignored and hold real bank data, planning notes and design boards; `.gitignore` is the only thing keeping them out of this public repo. They stay on this machine: never add them to git or copy their contents anywhere.

Everything committed or published to GitHub (code, tests, docs, issues, PRs) uses made-up data in the real shape: invented people ("Ana López G."), card `**0000`, generic merchants ("Supermercado Ejemplo"), invented amounts. Nothing about the server goes in either (domain, webhook path, network layout): point to `.env` or the private notes instead.

## Building

- **Spec**: GitHub issue #3, built one milestone at a time. A ticket's `Spec:` line names the sections and user stories it implements. The spec is 60 KB, so save it once (`gh issue view 3 --json body -q .body > <temp file>`) and read those by heading or story number. Its `### Architecture` and `## Testing Decisions` sections hold the rules every change follows.
- **Progress**: `.scratch/finanzas-automaticas/hitos.md`. Its first two sections are what a ticket needs: «De un vistazo» says which milestone is in progress, and the table «Dónde está cada cosa» locates the private planning material (drafts, real samples and the reasoning behind each decision).
- **Layout**: `service/src/aiberfinance/` has one module per area, and the `store/` package is the only code that touches SQLite (one module per area, gathered by its `Store`). `service/tests/` has one file per behaviour, driven through the HTTP API with the fixtures in `conftest.py`. `service/demo/startup.sql` is the made-up start-up data, and `service/demo/generate.py` builds the demo store on top of it (three years of made-up movements) for `make dev` and the end-to-end tests. `web/src/screens/` has one folder per screen, and `web/e2e/` holds the end-to-end tests.
- **Checks**: while you work, run the test file you are changing (`uv run --locked --directory service pytest tests/<file>.py`, `npm --prefix web run test -- <file>`), then the check of the area you changed (`make service-check`, `make web-check`, `make e2e`). `make check` runs everything that must pass before a change lands, so run it once, before the change lands. Run `make fix` before it: it formats and applies the linters' safe fixes. After changing the API, `make api-types` regenerates the web's types. After changing the notice reader or `trim`, `make private-check` runs both over the private samples and prints counts you can report.
- **Seeing it run**: before reporting a change done, verify it in the running app with the `verifier-app` skill (`.agents/skills/verifier-app/`): `make verify-up` starts the app beside `make dev`, `make verify-look` looks at every screen and runs the flows written for the change, `make verify-down` stops it.

## Language

Code, commits, PRs, the spec and tickets are in English; the interface's texts are in Spanish. `GLOSSARY.md` and `docs/adr/` are in Spanish; when writing in English, use each glossary term's `_English_` name.

## Decisions

`docs/adr/` holds the accepted decisions; where the spec and an ADR disagree, the ADR wins. The reasoning behind each one is in the planning map, which the table in `hitos.md` locates.

## CodeGraph

`.codegraph/` is git-ignored, so each machine builds its own index with `codegraph init`.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues, which are public. Read one with `gh issue view <n> --json title,body,comments`; `--comments` alone prints the comments without the body. See `docs/agents/issue-tracker.md` to create, link or close one.

### Triage labels

The five default triage labels, unchanged (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. Find a term by its name in code with ``grep -n -B3 -A2 '_English_: `split`' GLOSSARY.md``. See `docs/agents/domain.md`.
