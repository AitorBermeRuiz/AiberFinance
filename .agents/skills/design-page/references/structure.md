# Structure: composing a screen

Contents: the brief · which shape · the phone's navigation · where the other actions go · before calling it done

Structure decides whether a screen feels good; shadows and motion only finish it. Compose before opening the stylesheet.

## The brief

Answer in writing, from the screen's code and its screenshot:

1. **The question** the owner opens this screen with, in their words («¿qué me queda por revisar?»). One. Two questions are two views.
2. **The answer**: the figure, list or sentence that settles it. A figure is the largest one, in `--text-answer`. It sits in the first window, without scrolling, on the iPhone.
3. **The main action**: what they do most often here. Count the presses and the scrolled windows it takes today, for one item and for all that wait. The new structure has to lower the presses, or the scrolling where it is already one press.
4. **What leaves**: every element that does not serve 1 to 3. Go one by one through the screenshot: stays, moves to the detail, moves to another screen, or goes.
5. **What is true only sometimes**: nothing waiting, one item, a hundred, a name of 40 letters, an amount of 7 figures, one category only.

## Which shape

| The screen is for | Shape | Main action |
|---|---|---|
| Clearing what waits (Bandeja, Cuadre) | A list whose rows open; the first is open; a done row leaves and the next opens | In the open row |
| Finding one thing (Movimientos) | Search first, filters folded with their count; rows by day; the detail beside on a wide window, over on a phone | The row |
| Knowing how it goes (Resumen, Presupuesto, Piso) | One hero figure with what it is compared to; then what is off; then the rest, folded | What is off leads to its movements |
| Comparing (Resumen anual) | One chart with its conclusion as the title; the table under a fold | Pressing a period |
| Entering (Apuntar, Subir extracto) | Only the fields that always apply, the likely value already in; the rest under one fold | Save, at the thumb |
| Configuring (Ajustes) | Rows with their current value; pressing one edits it | The row |

HIG, "Lists and tables" and "Split views", and Material 3's canonical layouts (list-detail, supporting pane, feed) are where these come from. Wide windows gain a second pane, not longer lines.

## The phone's navigation

HIG: a tab bar is for moving between top-level places, stays in view, and holds few enough tabs that none hides behind an overflow. Material 3 says three to five. The app has more destinations than that, so some become a level below another. Choose by how often each is opened on the phone, and keep the ones that go together under one:

- a place opened daily has its own tab;
- a yearly or monthly view of the same figures is a view inside the daily one;
- set-up and occasional tasks go under the last one, «Más», a normal screen with rows, not a menu;
- adding a movement is an action, so it is a button on the screens where it is needed, not a tab.

Which destinations lose their tab is the owner's decision: propose, do not settle it.

## Where the other actions go

By how often they are used on that item:

| Used | Goes |
|---|---|
| Almost always | The filled button of the open row |
| Often | A plain button beside it |
| Sometimes | A «Más» menu in the open row: `popover` with its items at 44px, the destructive one last and in `--danger` |
| Rarely, or for many items at once | The item's own detail, or Ajustes |

A swipe may repeat an action that is also in view; it is never the only way to it.

## Before calling it done

- Squint at the sheet (or shrink it to 25%): the answer and the main action are what is left.
- Cover the title: the screen still says what it is for.
- The count from the brief went down. Say both numbers.
