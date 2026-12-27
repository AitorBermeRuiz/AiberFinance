---
name: design-page
description: Raise a screen of AiberFinance to its design system, built on Apple HIG, Carbon, Material 3 and Fluent 2, by measuring, proposing, building and looking. Use before creating or changing anything a screen shows (layout, CSS, a component, a chart, an animation), when asked to redesign or modernise the app or make it nicer, and when asked to audit how it looks or feels.
---

# Design a page

`DESIGN.md` is the target and the app is what is measured against it. What a screen does today is evidence of what the owner needs, never of how it should look.

Scripts measure, eyes judge. The scripts find what can be counted; a screen with no findings can still be a poor screen.

Read `DESIGN.md` whole, then take the branch:

- **Audit**: asked how the app looks, or what to improve. Steps 1 and 2, then report.
- **Redesign**: a new screen, or one whose structure changes. All the steps.
- **Touch**: a change that keeps the structure (a field, a colour, a text). Steps 1, 4, 5 and 6, on that screen.

## The scripts

Run them from the repo root with the app up (`make verify-up`; how it works is in the `verifier-app` skill). They are in `.agents/skills/design-page/scripts/`; the head of each says its options. Every picture lands in `web/screenshots/`.

| Script | Tells |
|---|---|
| `node …/audit.mjs [--screen <slug>] [--save <name>] [--against <name>]` | Which rules each screen breaks at the three sizes; `--file` takes a board |
| `node …/states.mjs --screen <slug>` | The screen loading, empty and failed |
| `node …/film.mjs --screen <slug> --click "<name>"` | A movement in five frames, with its times |
| `node …/sheet.mjs <slug> [--against <name>]` | The three sizes side by side, or before and after, with a line where the first window ends; `--keep <name>` keeps the current pictures; `--changed <name>` names the screens that differ from them; `--file` takes a board |
| `make verify-look` | Fails on a broken layout, a small target or text, a console error |

## 1. See it as it is

`make verify-look`, then `audit.mjs --save before`, `sheet.mjs --keep before`, and `sheet.mjs` and `states.mjs` for each screen in question. Open every picture with `Read`.

Done when every screen in question was seen at the three sizes and in its three states, and you can say what holds each one back most.

## 2. Judge it

Go through DESIGN.md's rules in order, the ones the audit cannot measure too, and note each one the screen breaks. Merge what has one cause: forty buttons and a wall of lime are one missing detail view.

For an audit, fill in [assets/findings.md](assets/findings.md) and stop: which finding to build is the owner's choice.

Done when every rule has been held against every screen in question.

## 3. Propose the structure

Read [references/structure.md](references/structure.md) and write the screen's brief. Then make two boards that differ in structure, not in colour: copy [assets/board.html](assets/board.html) to `design/<screen>/<option>.html`, with made-up data in the real shape. [examples/after.html](examples/after.html) is a finished one; [examples/before.html](examples/before.html) is the same screen done wrong.

Check each board with `audit.mjs --file` and `sheet.mjs --file`, correct it, and show the owner both sheets with the brief, what each option costs and which you would choose. Without an owner to ask, take yours and say so in the report.

Done when a board has no findings at any size, reaches the main action with fewer presses or less scrolling than today, and was chosen.

## 4. Build it

- Compose first, then states, then depth, then motion. Each layer is seen right before the next.
- What is shared is fixed in the shared place: a state for every button goes in `web/src/app/shell.css`, a format for every date in `web/src/format/`.
- Every stylesheet is global, and some screens use another's classes: `grep` a class before changing it.
- What the screen could do before, it still can. List its actions before starting, and tick each one off after.
- Behaviour that changes goes test-first. An existing end-to-end test changes only when the owner agrees that the journey did: show with the boards which ones the new structure makes wrong, and ask once for all of them. Keep the names of the controls that stay, as those tests find them by name.

| When the change has | Read |
|---|---|
| Something that moves, floats or is raised | [references/motion.md](references/motion.md) |
| Something that is read, written, empty or can fail | [references/states.md](references/states.md) |
| Figures, a table or a chart | [references/data.md](references/data.md) |
| A case no rule covers | [references/sources.md](references/sources.md) |

Done when every action of the list has its place and the token test passes: `npm --prefix web run test -- every-style`.

## 5. Look, correct, look again

`make verify-look`, `audit.mjs --against before`, `sheet.mjs <slug> --against before`, `states.mjs`, and `film.mjs` for each movement. Open every picture. `sheet.mjs --changed before` names every screen whose picture changed: open those too, as a shared style reaches screens nobody meant to touch.

Ask of each: does it answer its question before anything else is read? What is the weakest thing here? Does it still look like AiberFinance? Then correct the weakest, and look again.

Three rounds at most. What still fails after them is a problem of structure: go back to step 3, or tell the owner what stays.

Done when no finding is left on the screen that the change could have solved, the last pictures were taken after the last edit, and the weakest thing left is one you would defend.

## 6. Close

Run the `verifier-app` skill for the change's flows and `make web-check`, and `make readme-shots` if the README shows the screen. Then `make verify-down`.

Report, in the owner's language: the before-and-after sheet, the presses for the main action before and after, the findings before and after, what you decided alone, and what was not seen (these scripts run Chromium, so real Safari never is).

## Keeping the skill true

A new rule, or a changed one, goes in `DESIGN.md` with its source. If it can be counted, it also goes in `scripts/rules.mjs` under the same name and is broken in `examples/before.html`; `node …/self-test.mjs` then proves the audit sees it there and nowhere in the good examples.
