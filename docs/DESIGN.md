# Design principles

How AiberFinance looks, reads and behaves for its one owner. Read this before changing anything the owner sees: a screen, a text, a figure, a chart or a control. What the product does is in [PRODUCT.md](PRODUCT.md); what it protects is in [SECURITY.md](SECURITY.md). The code's architecture is in the spec's `### Architecture` section (issue #3) and in [docs/adr/](adr/).

Screens and terms go by their [GLOSSARY.md](../GLOSSARY.md) English names. Spanish appears only inside «» for a label the app shows. «Owner» plus a date marks a decision the owner gave in a session. **(inferred)** marks a reading of the code that the owner has not confirmed yet.

## Where the design lives

- **The built tokens are the source.** Colours and type live in `web/src/app/tokens.css` and the base components in `web/src/app/shell.css`. Use their custom properties rather than literal values: #105 removed every old token, and a new value belongs in `tokens.css` first.
- **The boards are private pointers.** `design/` is git-ignored and holds the owner's boards: `design/system.md`, `design/recorrido-grafito-lima/` (every screen) and `design/resumen-grafito-lima/` (the Summary). Read them on this machine, and never copy them into the repo or a PR. Figures and rules come from the ticket and the spec, never from a board's sample data (#108).
- **`design/system.md` is partly out of date.** It still describes the pre-#104 production tokens and gives each category a fixed colour. Where it disagrees with `tokens.css` or with PR #179, the code wins.
- **New prototypes are static boards in `design/<slug>/`.** The owner reviews them on the gentle-design canvas. The old HTML inbox prototype is legacy (memory `prototipos-en-el-lienzo-aiber`).
- **A state no board covers copies the nearest existing component.** It does not get a new design: the advance-notice card copied the same-as card (#141) **(inferred)**.

## Visual language: graphite and lime

The owner chose it on 2026-12-17, replacing the burgundy design (#104 to #108).

- **Dark only, with no light theme.** The app stays dark even when the device is in light mode (#104, owner).
- **Lime (`--accent`) marks what matters.** It is used for the primary action, the current selection and the main figures. Secondary buttons are outlined, and minor actions are text links (`shell.css`).
- **`--danger` is used only for a category over its cap.** It colours the bar and the spent figure beside it (#148, owner 2026-12-18, `screens/budget/budget.css`). A bar below 80 % uses the neutral `--fill`, and the warning at 80 % is computed in the web from spent and cap (spec `### Web app`, `screens/budget/barState.ts`).
- **A serif for page titles, the system font for everything else** (`shell.css`).
- **A new colour notes its contrast in a comment.** `tokens.css` does this for `--danger` and the chart series **(inferred as a general rule)**.

## Layout and navigation

- **One app at two sizes, iPhone and Mac** (story 157). Every screen is built and checked at both (`web/e2e/sizes.ts`).
  - On a Mac, a side navigation.
  - On an iPhone, a top bar with the wordmark, a `+` button and a navigation that scrolls sideways (#104).
- **The app opens on the Summary.** The navigation lists the screens used every day. Categories, Recurring, Rules and Accounts and cards are tabs of «Ajustes», at the foot of the navigation (#107, #181, owner 2026-12-19).
- **Upload statement stays in the navigation.** The owner turned down moving it into Reconciliation (owner 2026-12-19).
- **Each screen's `h1` is named like its button in the navigation.** The `+` («Apuntar movimiento») stays inside the «Pantallas» navigation. The e2e tests and `web/verify` open the screens that way (#108).
- **No empty gaps.** A hole left in a layout gets one more useful figure or chart, or the block beside it widens to fill it (owner, on the Summary board and on 2026-12-19; #174 made the pace chart full width).
- **Figures line up in their columns.** Columns are the same width and figures the same size. Filter boxes share one height, with their labels on one line (owner 2026-12-19; #176, #180).
- **Fold secondary information.** The owner wants less noise without losing information. Fold detail behind a `<details>` element, closed by default, with its count always visible, and remember whether the owner left it open. «Cambios recientes» in the Inbox is the model (#175, owner 2026-12-19).
- **The dashboard puts everything in view.** That was the direction agreed for the Summary (spec `### Web app`).

## Controls

- **A control that stops applying is dimmed in place.** It is never removed or moved, so a view looks the same when the owner comes back to it. Related controls (a view toggle and its picker) sit in one group. In the five-year view of the annual Summary, the year picker is dimmed and disabled in place (owner 2026-12-19, `screens/annual/AnnualScreen.tsx`, #176). The same applies to the Piso's Month and Year views and to the Inbox's views.
- **View switches are segmented controls marked with `aria-pressed`** (`.views` in `shell.css`).
- **Swipes in the one-by-one Inbox view.**
  - Swiping right confirms; swiping left changes the category, or opens "other expense" on a refund.
  - «Saltar» is a button (story 62).
  - The other actions are buttons below the card too (owner's inbox prototype). Every gesture also having a button (#40) is **(inferred as a general rule)**.
- **A category's description shows on hover on a Mac and on a long press on an iPhone** (story 133).
- **Only one change at a time.**
  - While a change is being sent, every button that sends one is disabled.
  - A second tap sends nothing.
  - A form stays open, keeping what was typed, until the service answers.

  Each of these was a bug fixed and pinned (`a-second-tap-sends-no-second-change`, `a-form-stays-open-until-the-service-answers`, `one-change-is-sent-at-a-time.test.ts`, #182).
- **A wrong tap costs nothing.**
  - Every change answers with a one-sentence summary, shown in a `role="status"` line. Where the screen allows it, «Deshacer» sits beside that line (Inbox, Movements, Recurring, Accounts and cards, the Piso's figures).
  - «Cambios recientes» lists the earlier changes.
  - An undo cannot itself be undone, so «Deshacer» is not offered after one.
  - Undo is refused with a sentence when the item changed afterwards.

  Sources: stories 64 and 65, the `change_id` and `summary` in the spec's `### API contract`, `InboxScreen.tsx`.

## Questions to the owner: the Inbox

- **Everything waiting for a tap is in one place.** Pending movements and question cards share the Inbox, and the count in the navigation counts all of it (stories 61, 67 and 68).
- **A question card has three parts:**
  - its title is the question, in Spanish: «¿Es el que apuntaste?», «¿Se repite cada mes?», «<Banco> anuncia un cargo … ¿Se repite?»;
  - below it, the facts to decide on, side by side (who, amount, day, where it came from);
  - then the answers as short phrases, with the primary one first: «Es el mismo» / «Son dos», «Sí» / «No» / «Ignorar».

  Every answer returns a change that can be undone, and a «No» is remembered so the card does not come back (`SameAsCard.tsx`, `RepeatSuggestionCard.tsx`, `AdvanceNoticeCard.tsx`; #141, #144).
- **A proposal says why.** The movement carries `proposal.reason`, which the row shows, for example «La IA lo pone en …», so the owner can judge it (spec `### API contract`, `verifier-app`).
- **A stale card refuses with a sentence.** Answering a question that changed in another window is refused with a sentence, and nothing changes (verifier-app probe "A stale card answers only its own question").

## Words

- **Interface texts are Spanish and come from [GLOSSARY.md](../GLOSSARY.md).** Use the term and never its `_Avoid_` words (spec `### Architecture`, ADR 0008). For example, the month difference is «Diferencia», never «ahorro» (glossary, owner 2026-12-17).
- **Short, plain sentences in the informal `tú`, stating facts:** «Todavía no has cambiado nada.», «Nada que revisar.» **(inferred)**
- **A failure names what failed, in the screen's own sentence:** «No se ha podido leer el Presupuesto.», «No se ha podido confirmar.» When the service refuses, its own Spanish `detail` is shown. Technical text such as a validation list is never shown (`web/src/api/a-failure-is-told-in-the-screens-sentence.test.ts`; error shape in `### API contract`).
- **A native widget that speaks the browser's language gets the Spanish wording beside it.** For example, the month input on Movements (#145) **(inferred as a general rule)**.
- **Roles and accessible names are a contract.** Restyles keep them, because the e2e tests and `web/verify` find elements by them (#105). An icon-only button gets visible text when the owner could not tell what it does, as «+ Añadir pago» on Recurring did (#145) **(inferred as a general rule)**.

## Figures and dates

- **Money stays in integer cents until the web formats it.** It is shown with `formatCents` and read back with `parseCents` (`web/src/format/cents.ts`), never through a float (ADR 0007).
- **Amounts follow the Spanish format:** thousands grouped even with four digits, always two decimals, the euro sign after: `1.234,56 €` (`cents.test.ts`, #105).
- **Every amount uses tabular figures**, and amounts are right-aligned in rows (#105, `shell.css`).
- **Show days with `formatDay` (`DD/MM/YYYY`) and months with `spanishMonth` («diciembre de 2026»)** (`web/src/format/`). Inbox rows and the same-as card still print the API's `YYYY-MM-DD`.
- **A month or year in progress carries `*`** («Mes por completar») and is never compared as a closed one (#107, #108).
- **A missing value is never drawn as 0.**
  - A figure never written reads «Sin apuntar».
  - A month without a cap reads «Sin tope».
  - A value the store cannot know yet names what is missing and the ticket that tracks it (story 113, #108).

## Charts

- **Every chart names its series in text** (`role="img"` with a label) **and offers its figures in a table, «Ver cifras»** (#107, #108, `screens/summary/charts.tsx`).
- **Category colours go by size, not by name.** The four largest categories of the month take `--series-1` to `--series-4`, and the rest join «Otras N» in `--series-5`.
  - Renaming a category no longer changes its colour, and a big category is never hidden.
  - The owner accepted that a category's colour can change from month to month, so the legend always names each one.
  - The hues stay apart under protanopia and deuteranopia.

  Sources: #179, owner 2026-12-19, `tokens.css`.

## Empty, waiting and failed

- **An empty list says so in one sentence:** «Nada que revisar.», «Aún sin meses cerrados» **(inferred from the existing screens)**.
- **While a screen reads again, the last data and every control stay where they are.** For example, the year picker keeps the years it last read (`AnnualScreen.tsx`) **(inferred as a general rule)**.
- **A failed read puts the screen's failure sentence where the data would be**, and the rest of the screen keeps working (`reader` in `web/src/api/service.ts`) **(inferred)**.

## Decided, not built yet

- **Installable and offline (#158).** The service worker caches the shell and the last data at install time. Offline, the app opens with what it last saw and says it is offline. Writing needs a connection, and there is no queue (story 158, spec `### Web app`).
- **Reminders (#163, #165).**
  - The Inbox reminder says only the number, and the icon badge shows the same number (stories 140 and 141).
  - The month-end surplus reminder says the month, the amount and the expected payments it counted (story 142).
  - Tapping a reminder opens the Inbox or the Budget, and each device has its own switch (stories 139 and 143).

## Checking a design change

- **Look at the running app.** Load the `verifier-app` skill (`.agents/skills/verifier-app/`): `make verify-up`, then `make verify-look`, then read each changed frame in `web/screenshots/verify-*` at both sizes, then `make verify-down`. Its `features/` map lists what working looks like on each screen.
- **e2e tests pin the exact texts.** They find elements by role and name and write screenshots at iPhone and Mac size; CI uploads the screenshots (story 165). A visual change regenerates them (#104, #105).
- **The iPhone size runs in Chromium**, not WebKit or a real iPhone (`web/e2e/sizes.ts`). Say so when a change depends on Safari, gestures or installation.
- **A PR that changes what the owner sees carries screenshots of the new visuals** (owner request) **(inferred as a standing rule)**.
- **A change to the palette is shown to the owner as a screenshot before it merges.** The owner agreed to this for #179 **(inferred as a standing rule)**.
