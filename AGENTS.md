# AiberFinance

Self-hosted personal finance system for a single owner, built in this public repo: bank movements come in automatically, cash is entered by hand, and each month the records reconcile with the bank statements. It is still being designed: the domain lives in `GLOSSARY.md` and the decisions in `docs/adr/`.

## Private data

`.scratch/` and `design/` are git-ignored and hold real bank data, planning notes and design boards; `.gitignore` is the only thing keeping them out of this public repo. They stay on this machine: never add them to git or copy their contents anywhere.

Everything committed or published to GitHub (code, tests, docs, issues, PRs) uses made-up data in the real shape: invented people ("Ana López G."), card `**0000`, generic merchants ("Supermercado Ejemplo"), invented amounts. Nothing about the server goes in either (domain, webhook path, network layout): point to `.env` or the private notes instead.

## Language

Code, commits, PRs, the spec and tickets are in English. `GLOSSARY.md` and `docs/adr/` are in Spanish; when writing in English, use each glossary term's `_English_` name.

## Decisions

`docs/adr/` holds the accepted decisions. The detail behind each one lives in `.scratch/finanzas-automaticas/map.md`, the planning map, and its tickets in `issues/` next to it.

## Code navigation

CodeGraph indexes this repo into `.codegraph/`, which is git-ignored, so each machine builds its own with `codegraph init`. Where that folder exists, reach for CodeGraph first whenever it gets you there faster than reading files: locating a symbol, tracing callers and callees, sizing what a change touches. `codegraph explore "<symbol names or question>"` returns the relevant source with the call paths between them; the `codegraph_explore` MCP tool gives the same output.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues, which are public: tickets carry only made-up data. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default triage labels, unchanged (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root, both written in Spanish. See `docs/agents/domain.md`.
