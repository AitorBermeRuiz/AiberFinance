# Domain Docs

How the engineering skills consume this repo's domain documentation. Single-context: one `GLOSSARY.md` and one `docs/adr/` at the repo root, both written in Spanish.

## Before exploring

- **`GLOSSARY.md`**: read the entries of the terms the task names. An entry gives the Spanish term, its definition, `_English_` (its name in code, the spec and tickets; category names are data and have none) and, where they apply, `_Totales_` (how it counts in the totals) and `_Avoid_` (synonyms the project does not use).
  - From a name in code: ``grep -n -B3 -A2 '_English_: `split`' GLOSSARY.md``
  - From a Spanish term: `grep -n -A5 '^\*\*Bandeja' GLOSSARY.md`
  - The areas the terms are grouped in: `grep -n '^###' GLOSSARY.md`
- **`docs/adr/`**: read the ADRs that touch the area you are about to work in. Each file name says what it decides.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR 0007 (money is stored in integer cents), but worth reopening because…_
