# Motion and depth: recipes

Contents: what deserves motion · press · fold · a row that leaves · a sheet · changing screen · bars and depth · judging it

The tokens and their meaning are in `DESIGN.md`; here is how to use them. `examples/after.html` has the press, the fold and the bar working; `examples/states.html` the toast and the placeholders.

## What deserves motion

| Happens | Motion |
|---|---|
| Many times a day (press, hover, change tab) | `--fast`, colour or `scale` only |
| When the owner acts on an item (open, confirm, undo) | `--moderate`, from the thing pressed |
| When something comes over the page (sheet, dialog) | `--slow` in, `--moderate` out |
| By itself (figures, charts, the page loading) | None. A figure that counts up is a figure that cannot be read yet |

Animate `transform`, `translate`, `scale`, `opacity` and colours, which do not lay the page out again. The fold's height is the exception. A new press while something moves takes over from where it is: transitions do this by themselves, keyframes do not.

## Press

Once, in `shell.css`, for every `button`, link that looks like one and `summary`: see the rule in `assets/board.css`. The layer goes over any background without a rule for each, and its strength is a registered number (`@property`) because a gradient by itself changes with a cut. Set a surface with `background-color`: the shorthand `background` wipes the layer, and nothing warns. Rows get the layer without the `scale`: a whole row that shrinks looks broken.

## Fold

`interpolate-size: allow-keywords` with `::details-content`, as in `examples/after.html`. Safari and Firefox may open it at once, which is right as it is.

## A row that leaves

Confirming an item removes it from the list, and the owner must see which one went. Three parts, in this order:

1. the row fades (`--fast`, `--ease-exit`);
2. its height closes and the ones under it come up (`--moderate`, `--ease`);
3. a toast says what was done, with «Deshacer».

```css
.leaving { opacity: 0; block-size: 0; transition: opacity var(--fast) var(--ease-exit), block-size var(--moderate) var(--ease); }
```

React takes the row out of the page at once, so either keep it until `transitionend`, or wrap the change in `document.startViewTransition(() => flushSync(change))` with a `view-transition-name` per row, where the browser moves the rest by itself. Guard it: `document.startViewTransition ? … : change()`. Focus goes to the next row.

## A sheet

On a phone, a detail comes from the bottom over the page; on a wide window it is the second pane and nothing covers anything. Use `<dialog>` with `showModal()`: it brings the focus trap, Escape and the `::backdrop`.

```css
dialog { translate: 0 100%; box-shadow: var(--shadow-modal); transition: translate var(--moderate) var(--ease-exit), overlay var(--moderate) allow-discrete, display var(--moderate) allow-discrete; }
dialog[open] { translate: 0; transition: translate var(--slow) var(--ease-enter), overlay var(--slow) allow-discrete, display var(--slow) allow-discrete; }
@starting-style { dialog[open] { translate: 0 100%; } }
dialog::backdrop { background: var(--scrim); }
```

## Changing screen

A quick fade of the content (`--fast`), with the navigation still. Sliding whole screens sideways says «one goes after another», which is only true between a list and its detail.

## Bars and depth

- Three surfaces, from far to near: `--bg`, `--paper`, `--soft`. A fourth level means the structure nests too much.
- `--shadow-raised` on what is pressed or stands alone; a panel that only groups needs no shadow. If everything is raised, nothing is.
- The bar material (`--bar` with `--bar-blur`) is for what the content scrolls under. Add `env(safe-area-inset-bottom)` to a bar at the bottom, and as much space under the content as the bar takes.

## Judging it

`film.mjs` shows five moments of one movement and prints its times. Look for: something that jumps between two frames, text that is cut half way, two things that move without relation, the end reached before 75%. Then once at real speed, with the count of times a day it will be seen in mind.
