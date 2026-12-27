# Data: figures, tables and charts

## Figures

- One figure per view in `--text-answer`; the ones that explain it in `--text-figure`, and the rest as text. Six figures of one size are a table without its lines.
- A figure alone says little: beside it, what it is compared to («te quedan 122 € de tu presupuesto»). An unfinished month is compared with its cap or with the same day of another month, never with a whole one.
- Cents only where they are checked: rows, details, reconciliation. A hero figure may leave them smaller.
- Negative with `-` as the app formats it, and never by colour alone.

## Status

The size of the problem shows, not only that there is one. For a cap: how much is left, or how much over, in words and with a bar where the part over the cap has its own colour, so 61 of 60 passes it by a hair and 543 of 320 by a lot. In a list, all the bars share one scale in euros, and each row writes its cap («198 de 241 €») or its bar means nothing. What is fine is quiet: no colour, or a small mark. Count how many coloured things there are; if more than a third, the colour no longer points at anything.

## Tables

- The first column names, text to the left, figures to the right, each header over its figures.
- Rows of 48px at least where they are pressed. One line under each, none between columns.
- On a phone a table of over three columns becomes rows of two lines (name and amount; category and date), or scrolls inside its panel with the first column fixed.
- Rows of one day go under one day header («Hoy», «Ayer», «Lun 21 dic»), instead of the date on every row.

## Charts

- The title is the conclusion («Noviembre fue el mes más caro»), the axis what is measured.
- A chart earns its place with four values or more that are worth comparing. One value is a figure; two or three are a sentence or a bar.
- Bars for amounts and from zero; a line for what changes over time; parts of a whole as one stacked bar or a sorted list of bars, before a donut.
- The current one in `--accent`, the others quiet. The series colours only when each must be told from the others; up to four, then «Resto».
- Name the values on the chart; a legend is for when that does not fit. Pressing a bar gives its figure and its movements, at 44px of width.
- It has a text for who cannot see it: `role="img"` with the conclusion, and its figures in a fold, unless a list beside it already has them. One that answers to the finger also takes the arrow keys and says the value it is on (`role="slider"` with `aria-valuetext`).
- Missing months are a gap with its reason, not a zero.
