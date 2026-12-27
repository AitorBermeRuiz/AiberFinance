# Design system

What AiberFinance must look and feel like. It is a target taken from four official standards, and the app is what gets measured against it: where the two differ, the app has the defect. The `design-page` skill (`.agents/skills/design-page/`) measures the distance and closes it.

One person opens this app on an iPhone and a Mac to check figures: what was spent, what waits for review, whether the bank agrees.

## Who decides

Each standard rules its own ground, so two never argue over the same thing. Where they still do, Apple wins.

| Standard | Rules here |
|---|---|
| [Apple HIG](https://developer.apple.com/design/human-interface-guidelines) | **The experience**: what a screen asks first, navigation, touch, feedback, materials, calm |
| [IBM Carbon](https://carbondesignsystem.com) | Figures: spacing, tables, charts, forms, and how long and how motion runs |
| [Material 3](https://m3.material.io) | Adapting to the window; the strength of hover and press |
| [Fluent 2](https://fluent2.microsoft.design) | The shadow ramp; when a wait is shown |

**The owner's, and fixed**: graphite surfaces, lime, Georgia in titles, dark only, no component library. Lime stays scarce: the main action, what is selected, one figure. The standards give structure and behaviour; none of their looks (Liquid Glass everywhere, Carbon's blue and square corners, Material's tinted pills) comes with them.

## Rules

In order of weight: a screen that fails the first ones is not saved by the last. The audit reports by these names what it can measure; the rest is seen.

### Structure

- **`one-main-action`**: a view answers one question and offers one filled button, two at most. The figure that answers, in `--text-answer`, is the largest one on it and is read before anything else. *HIG, buttons.*
- **`row-is-the-target`**: a row that leads somewhere is pressed whole, and shows its selection. A button repeated on every row is the sign that the row should be the button. *HIG, lists.*
- **`few-actions-per-row`**: a row at rest shows one action, two at most. The others are in its detail or its menu, always in the same place. *HIG, buttons and menus.*
- **`one-fact-once`**: a figure is said once per view. A chart of one part, a panel of one line or a note that repeats its title goes. *HIG, charts.*
- **`navigation-in-view`**: on a phone, three to five destinations in a bar fixed at the bottom, all in view, and the rest a level below one of them. On a wider window, the side navigation. *HIG, tab bars; Material 3.*
- **`one-icon-one-meaning`**: two destinations never share an icon. *HIG, icons.*

### Feedback

- **`every-state`**: whatever is pressed has hover, pressed, focus and disabled. Pressed answers at once. *HIG: "Always include a press state".*
- **`waits-are-shaped`**: under one second, nothing. After it, placeholders in the shape of what comes, where it comes. *Fluent 2, wait; HIG, loading.*
- **`empty-says-what-next`**: an empty list says what will be there and how to fill it. A failure says what failed and offers to try again, beside what failed. *Carbon, empty states.*
- **`undo-over-confirm`**: a change is made at once, says what it did and offers to undo it. Only what cannot be undone asks first. *HIG, feedback.*
- **`dim-in-place`**: a control that does not apply now is dimmed where it stands. *Carbon, disabled states.*

### Motion

- **`motion-answers`**: motion shows where something came from, where it went or that a press was felt. What is done many times a day moves least. Nothing runs over 500ms or keeps anyone waiting. *HIG, motion; Carbon.*
- **`motion-is-optional`**: under `prefers-reduced-motion`, a movement becomes a fade or nothing. What runs on the motion tokens does it by itself. *HIG, motion.*

### Depth

- **`depth-is-light`**: on a dark page what is nearer is lighter: `--bg`, `--paper`, `--soft`. The shadow goes with it, never instead of it, as black on graphite hardly shows. *Carbon, layers; Fluent 2.*
- **`floating-is-lifted`**: what floats over the content has its shadow, and a bar the content scrolls under has the bar material. Content itself is never translucent. *HIG, materials.*

### Reading

- **`contrast`**: text at 4.5:1 at least, 3:1 from 24px. Aim at 7:1 for small text. Colour never says something alone. *HIG, colour.*
- **`attention-first`**: what needs the owner stands out from what is fine, and the size of a problem shows: 61 of 60 does not look like 543 of 320. *HIG, feedback; Carbon, status.*
- **`plain-words`**: dates as people say them («17 dic», «ayer»), one format in the whole app; no code, reference or internal name. *HIG, writing.*
- **`figures-line-up`**: amounts to the right, in `tabular-nums`. *Carbon, data table.*
- **`missing-is-named`**: data that is missing is said in words, never drawn as zero.

## Tokens

The values are in [`web/src/app/tokens.css`](web/src/app/tokens.css). `web/src/app/every-style-uses-the-design-tokens.test.ts` fails when a table here differs from it or a stylesheet writes a value of its own. A new value is a new token, in both places, and only when none fits. A line that must hold a value says why on itself: `/* raw: … */`.

### Colour

| Token | Value | For | From |
|---|---|---|---|
| `--bg` | `#141715` | The page, the inside of a field | The owner |
| `--paper` | `#202521` | A panel | The owner; one step lighter per layer, Carbon |
| `--soft` | `#303a2b` | Raised: the summary band, the active item, a proposal, what floats | The owner; one step lighter per layer, Carbon |
| `--line` | `#495747` | Borders and dividers | The owner |
| `--ink` | `#f3f6ef` | Text; income in charts, at 70 % | The owner |
| `--muted` | `#b0bcaf` | Secondary text, labels, axes | The owner |
| `--accent` | `#d0ed91` | The main action, what is selected, the figure that matters most | The owner |
| `--on` | `#202a17` | Text on `--accent` | The owner |
| `--danger` | `#ef9a92` | Over a cap, and only that | The owner |

The lowest pairs are `--danger` on `--soft` (5.5:1) and `--muted` on `--soft` (6:1). A chart takes its series in order:

| Token | Value | For | From |
|---|---|---|---|
| `--series-1` | `var(--accent)` | A chart's first series | The owner |
| `--series-2` | `#6bccf1` | Second | Colour-blind safe with the rest |
| `--series-3` | `#b88513` | Third | Colour-blind safe with the rest |
| `--series-4` | `#8882db` | Fourth | Colour-blind safe with the rest |
| `--series-5` | `#717171` | The rest, always last | Colour-blind safe with the rest |
| `--fill` | `#81a58f` | A bar that states nothing by itself | The owner |

### States

| Token | Value | For | From |
|---|---|---|---|
| `--hover` | `8%` | Over any surface that is pressed, under a pointer | Material 3, 8% |
| `--pressed` | `12%` | The same surface while it is pressed | Material 3 gives 10%; 12% tells it from hover here |

How much of the text's colour is laid over the surface, whose own colour stays. `.agents/skills/design-page/assets/board.css` has the rule.

### Motion

| Token | Value | For | From |
|---|---|---|---|
| `--fast` | `110ms` | Hover, press, a colour change | Carbon, fast-02 |
| `--moderate` | `240ms` | A fold, a menu, a row that leaves | Carbon, moderate-02 |
| `--slow` | `400ms` | A sheet, a change of screen: the longest | Carbon, slow-01 |
| `--ease` | `cubic-bezier(0.2, 0, 0.38, 0.9)` | What stays in view from start to end | Carbon, productive standard |
| `--ease-enter` | `cubic-bezier(0, 0, 0.38, 0.9)` | What appears | Carbon, productive entrance |
| `--ease-exit` | `cubic-bezier(0.2, 0, 1, 0.9)` | What leaves for good | Carbon, productive exit |

### Depth

| Token | Value | For | From |
|---|---|---|---|
| `--shadow-raised` | `inset 0 1px #f3f6ef14, 0 2px 4px #00000047, 0 0 2px #0003` | A panel or a card that is pressed | Fluent 2, shadow 4 |
| `--shadow-float` | `inset 0 1px #f3f6ef14, 0 8px 16px #00000047, 0 0 2px #0003` | A menu, a tooltip, what floats | Fluent 2, shadow 16 |
| `--shadow-modal` | `inset 0 1px #f3f6ef14, 0 32px 64px #00000047, 0 0 2px #0003` | A sheet or a dialog | Fluent 2, shadow 64 |
| `--scrim` | `#0009` | The page behind a sheet or a dialog | Fluent 2, smoke |
| `--bar` | `color-mix(in srgb, var(--bg) 78%, transparent)` | The background of a bar the content scrolls under | Apple HIG, materials |
| `--bar-blur` | `blur(20px) saturate(1.8)` | The `backdrop-filter` of that bar | Apple HIG, materials |

### Type

| Token | Value | For | From |
|---|---|---|---|
| `--font` | `system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif` | Everything but titles | Apple HIG: the system font |
| `--serif` | `Georgia, serif` | Page titles and a panel's display title | The owner |
| `--text-small` | `12px` | Eyebrows, small print, table cells: the smallest text | Carbon 12; HIG Caption |
| `--text-control` | `14px` | Labels, navigation, a row's name | Carbon 14 |
| `--text-body` | `15px` | Text, buttons, fields | HIG Subheadline |
| `--text-section` | `18px` | A panel's title | Carbon 18 |
| `--text-figure` | `20px` | A figure among others | Carbon 20; HIG Title 3 |
| `--text-figure-large` | `24px` | A chart's main figure | Carbon 24 |
| `--text-hero` | `32px` | The figures of a panel that shares its place among several | Carbon 32 |
| `--text-answer` | `48px` | The one figure that answers the screen's question | Carbon 48 |
| `--text-title` | `clamp(36px, 3.8vw, 56px)` | The page's title, one per screen | The owner; HIG Large Title starts at 34 |
| `--regular` | `400` | Text | Carbon |
| `--medium` | `500` | Labels, large figures | HIG |
| `--strong` | `600` | Titles, amounts, the main action | Carbon |

A field's text is 16px on a phone, or Safari zooms into it. No text is under 11px; a chart's is in its svg's units, larger on narrow windows. HIG's own body on an iPhone is 17px: reading text there may go up, never down.

### Space

What belongs together is closer than what does not.

| Token | Value | For | From |
|---|---|---|---|
| `--space-2` | `2px` | A name and what is under it | Carbon |
| `--space-4` | `4px` | Inside a segmented control | Carbon |
| `--space-8` | `8px` | Icon and text, a button and the next | Carbon |
| `--space-12` | `12px` | Inside a row, a button or a field | Carbon |
| `--space-16` | `16px` | A field and the next | Carbon |
| `--space-24` | `24px` | Groups inside a panel | Carbon |
| `--space-32` | `32px` | The heading and what follows | Carbon |
| `--space-40` | `40px` | The page's margin on a desktop | Carbon |
| `--space-48` | `48px` | The brand and the navigation | Carbon |

### Grid

| Token | Value | For | From |
|---|---|---|---|
| `--page-width` | `1640px` | The widest the app grows | The owner |
| `--page-margin` | `40px` | Beside the content; 24px on a tablet, 16px on a phone | Carbon scale |
| `--sidebar` | `232px` | The side navigation; 200px on a tablet, a bar on a phone | The owner |
| `--gutter` | `24px` | Between panels, in both directions; 16px on a phone | Carbon scale |
| `--panel` | `24px` | A panel's padding; 16px on a phone | Carbon scale |

Panels are parted by `--gutter` alone, from their grid's gap or their own margin, never both.

### Radius

| Token | Value | For | From |
|---|---|---|---|
| `--radius-mark` | `2px` | A legend's swatch | Fluent 2 |
| `--radius-bar` | `4px` | Bars, the navigation's count | Material 3, Fluent 2 |
| `--radius-control` | `8px` | Buttons, fields, navigation items | Material 3, Fluent 2 |
| `--radius-group` | `12px` | What holds controls or a notice: segmented control, proposal | Material 3, Fluent 2 |
| `--radius-panel` | `16px` | Panels | Material 3, Fluent 2 |

### Component size

| Token | Value | For | From |
|---|---|---|---|
| `--control` | `44px` | The least height of anything pressed | HIG: 44pt |
| `--field` | `48px` | A field | Carbon, large field |
| `--icon` | `20px` | An icon, a checkbox | Carbon icon 20 |

### Breakpoints

A media query cannot read a token, so these two are written as numbers, always with `max-width`.

| Window | Query | Layout |
|---|---|---|
| Desktop | none | Side navigation; list and detail, or work and support, in 8 and 5 parts (`.splitview`) |
| Tablet | `(max-width: 1180px)` | Narrower side navigation, one column |
| Phone | `(max-width: 780px)` | Navigation at the bottom, one column, fields one under another |

A second column that opens on demand keeps its place, so the list does not move. A wide table or chart scrolls inside its panel; the page never does.

## Components

Reuse a class of `web/src/app/shell.css` before writing another: `.primary` and `.link` buttons, `.card` panels with their `.panel-header`, `.rows` lists, `.entry` forms, `.views` segmented controls, `.page-heading` with its `.page-controls`, `details` folds, `.chart-scroll`. A shared class that breaks a rule above is fixed there, for every screen at once.
