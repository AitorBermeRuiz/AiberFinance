# States: waiting, empty, failed, done

`states.mjs` shows a screen loading, empty and failed; `examples/states.html` shows each one right. Its empty state puts every list at none and every figure at zero, a mix the service may never give: judge how it looks, not what it says. Every read in the app goes through `useRead` (`web/src/api/service.ts`), whose `state` says which applies, and every change through `write`.

## Waiting

| It takes | Show |
|---|---|
| Under 1s | Nothing: what was there stays, and does not blink |
| 1s to 3s | Placeholders, or a small spinner inside the button pressed |
| Over 3s | What is being done, in words, and how far if it is known |

- The page's title, navigation and controls show at once; only what is being read waits.
- A placeholder has the height of what replaces it, so nothing jumps. Three rows are enough to say «a list».
- When data is read again, the old stays in view. Placeholders are for the first time.
- The region has `aria-busy="true"` while it waits: the project's scripts wait for it too.

## Empty

Three different cases, three texts:

| Case | Says |
|---|---|
| Nothing yet | What will be here, and the action that brings the first one |
| All done | That it is done, calmly. It is the reward of Bandeja and Cuadre, so give it room |
| Nothing found | What was searched, and a button that clears the filters |

## Failed

Beside what failed, with the rest of the screen working: what could not be done, what is still true, «Volver a intentarlo». What was typed stays. The colour is `--danger` on the icon or the title, not a red panel.

## Done

A change that worked shows on the item itself. A toast adds what the item cannot: that it can be undone. It has `role="status"`, leaves after 6 seconds or more, waits while the pointer or the focus is on it, and what it undoes is also in «Cambios recientes».

## Pressed, focused, selected, disabled

Selected is a filled `--soft` with text in `--accent`, and `aria-current` or `aria-pressed`: never the colour alone. Disabled dims in place and says why when asked. Focus is a 2px ring in `--accent`, seen on every surface.
