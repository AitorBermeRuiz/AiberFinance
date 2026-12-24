# Review instructions

Every comment costs the owner a read. **At most three Nits per review, counting both sections**: keep the three that matter most and leave the rest out without mentioning them. Important findings have no limit.

## First: does it work, and does it agree with the rest?

This is what the review is for. Spend the effort here, and report these findings first.

- **Bugs and bad behaviour**: a wrong result, lost or repeated data, a screen that shows something stale or false, a failure the owner is not told about.
- **Contradictions**: the change does not do what its pull request or ticket says, or goes against the spec, an ADR in `docs/adr/` or the glossary; the service and the web disagree; two screens or two operations treat the same case differently; a document now says something false.

## Second: will it grow, and can it be read?

Secondary: **always Nit, after the others**. Report only what will cost more to change once merged. None is a normal result.

- **It grows.** When one more of something that already comes in numbers arrives (a group, bank, account, category, year of movements), a value or a row should be enough. Report numbered settings, parameters or fields (`GROUP_ID_01` and `GROUP_ID_02` instead of `GROUP_IDS=a,b`), a branch or a copied block per item, and a query per row.
- **It is where one would look for it.** The service goes by area and file role (`docs/adr/0014-el-servicio-se-organiza-por-areas.md`), the web by screen. Report a module loose in the package root or in the wrong area, and code that reaches into another area's internals.
- **It reuses what exists.** Report a second copy of a rule, a format or a query, naming the existing one by `file:line`. Code that only looks alike is not a copy.

Each one says what goes wrong next time and the smallest change that fixes it. Do not ask for options, layers or abstractions for a second case that does not exist yet.

## Never

Style, naming taste, formatting, what `make check` already covers, generated files (`web/src/api/schema.ts`, lockfiles), or a design problem the pull request did not add.
