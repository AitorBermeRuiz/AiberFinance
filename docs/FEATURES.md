<div align="center">

<img src="../web/public/logo.svg" width="48" alt="AiberFinance logo" />

# What AiberFinance does

<p>A tour of the app in the order its owner lives a month: a purchase arrives, gets reviewed, counts in the budget and ends up squared with the bank.</p>

<p><strong>English</strong> &bull; <a href="FEATURES.es.md">Español</a></p>

<p><a href="../README.md">README</a> &bull; <strong>Features</strong> &bull; <a href="ARCHITECTURE.md">Architecture</a></p>

</div>

---

The images are the real app on its demo store: every name and amount is made up. The interface is in Spanish, so each section gives the name of its screen in italics. The [README](../README.md#how-it-works) explains the five words used everywhere: movement, pending, rule, statement line and squared.

**The month:** [capture](#capture) · [review](#review) · [shared expenses](#shared-expenses) · [rules](#rules) · [movements](#movements) · [budget](#budget) · [the flat](#the-flat) · [recurring payments](#recurring-payments) · [reconciliation](#reconciliation) · [the year](#the-year) · [settings](#settings) · [undo](#undo) · [phone, offline and reminders](#phone-offline-and-reminders)

## Capture

**A card payment enters by itself.** The bank sends its usual notice, a phone automation or an email workflow passes it on, and the app turns it into an expense with its merchant, amount, date and card. The [README](../README.md#what-it-reads) lists the notices it understands.

Cash has no notice, so you type it, on the phone as you pay or in *Apuntar un movimiento*. If you choose a category it is saved as confirmed; if you leave it blank, the app proposes one and the movement waits for you.

<p align="center"><img width="560" alt="The form to enter a movement by hand: 3.50 € in cash for a coffee, filed under Ocio (leisure)" src="assets/new-movement.png" /></p>

- The same notice twice within a minute is one expense, because the phone sometimes sends it twice.
- A notice that is not about a movement is ignored. So is one that names a card or account the app does not know: the statement will bring that expense later.

## Review

**Everything that needs you is in one place**, the inbox (*Bandeja*). Each pending movement shows a proposed category and the reason for it, such as "the last time at this merchant was Transport". In the one-by-one view (*Una a una*), swipe right to confirm and left to choose another. The view it opens on uses buttons.

<p align="center"><img width="300" alt="On a phone, a swipe right confirms a metro ticket; a swipe left on the hairdresser opens the categories, and another one is chosen and saved" src="assets/confirm.gif" /></p>

For an expense, the first of these that applies makes the proposal:

1. **A rule** of yours files it and confirms it, so it never waits.
2. **Memory**: what you confirmed last time at that merchant.
3. **The AI**, if you turned it on. It is asked whenever no rule applies: if memory answered too and they disagree, the AI's category appears as a second button.
4. ***Otros*** (other), when nothing is known.

Memory and the AI never confirm. Apart from your rules, only a statement does, in clear cases such as a transfer seen from both banks or a charge the shop cancelled the same day. Meanwhile, a pending expense already counts in the month under its proposed category.

The inbox also asks a few questions:

<p align="center"><img width="560" alt="Three questions in the inbox: whether an announced charge repeats, whether a gym paid two months in a row repeats, and whether a notice is the purchase already entered by hand" src="assets/questions.png" /></p>

- **Is it the one you entered?** You typed an expense, and a notice of the same account and amount is dated within three days of it. Both count until you say whether they are one or two.
- **Does it repeat?** The bank announces a direct debit you have not registered, or the same merchant charges the same amount two months in a row.
- **Backup missing, or time to test one**, if you use [backups](backups.md).

Money between your own accounts is not spending. *Es un traspaso* turns a movement into a transfer, and the app creates the other side in the account you choose. When the bank's own line for that side arrives, it joins the one created.

## Shared expenses

**Your spending shows only your share.** You pay for dinner and the drinks, and a friend sends their part by Bizum, the instant payment between phones that Spanish banks share. That money is not income: it is a refund, and it lowers the expenses it pays back, in the month of those expenses.

The app looks for the expense: a merchant named in the message, even misspelled, or an expense you marked as owed to you (*Por cobrar*), among other clues. When the payment does not fit in the last expense of a night out, it proposes a split among them. You can change any part, and what is left over is income.

<p align="center"><img width="720" alt="A 41 € Bizum arrives already split between a bar and a restaurant; the bar's part is changed to 12 €, the restaurant takes the rest, and it is confirmed" src="assets/split.gif" /></p>

- A refund never exceeds what its expense has left.
- When the message gives no usable clue, the payment says it does not know which expense it pays back and counts as *Otros ingresos* (other income) until you choose one. With no message at all, the app may guess the latest expense of the last three days where it fits, and says that it is a guess.
- Only money coming in is split. An expense has one category, even when a purchase mixes things.

## Rules

**A rule is your order to file every match on its own.** Create it from an expense in the inbox or in *Ajustes › Reglas*: "every expense at this merchant is Groceries". It also confirms the pending expenses that already match.

<p align="center"><img width="720" alt="The rules screen: saved rules written as sentences, and the form for a new one" src="assets/rules.png" /></p>

There are rules for expenses, by merchant, and for income and refunds, by who pays. When two expense rules match, one with an exact amount wins, then the one with the longer text. Correcting a movement never creates one.

Two rules come built in and act on statement lines: a cash withdrawal is a transfer to your cash, and a Bizum you send whose message names a category goes to it.

## Movements

**Every movement can be found and explained.** *Movimientos* filters by month, account, category, state and text. The detail says where each one came from, such as its statement line or the refunds it received.

<p align="center"><img width="720" alt="The movements of November at a restaurant, with the detail of one: its card, its category and the bank statement line it is joined to" src="assets/movements.png" /></p>

From there you can also create a rule, mark that it repeats, or delete a movement that never happened (*No existió*). A confirmed expense has no button to change its category: you undo the confirmation first. Amount and date cannot be edited.

## Budget

**The first screen answers what is left to spend.** *Resumen* (summary) opens with the month's expenses against the budget, and then shows income, spending by category, the balance of each account and the year so far.

<p align="center"><img width="720" alt="The summary: the month's expenses, what is left of the budget, income, difference and spending by category" src="assets/summary.png" /></p>

*Presupuesto* (budget) puts each category against its cap, the most you want to spend in it each month. The bar warns from 80% and turns red above the cap. Opened, a category shows its year so far against the sum of its caps.

<p align="center"><img width="720" alt="The budget: one bar per category against its cap, one of them red, and a dotted stretch for a payment still expected" src="assets/budget.png" /></p>

- A new cap applies from the month you choose. Earlier months keep theirs, so their budgets do not change.
- Nothing carries over from one month to the next.
- Recurring payments still to come are a dotted stretch. They are not spent yet, but the surplus (*Excedente*), what is left of the budget, already takes them off.

## The flat

**A rented flat is counted apart, so its tax bill does not spoil your month.** *Piso* (flat) shows what was collected, what was paid, what is still expected and the result, by month or by year.

<p align="center"><img width="720" alt="The flat in November: 640 € of rent collected, loan, insurance and community fees paid, and the result" src="assets/flat.png" /></p>

- The flat's expenses, those in its own category, are in neither your monthly expenses nor your budget. Only its result, collected minus paid, enters your income, and it subtracts when it is negative.
- It measures money in and out of the bank: the whole loan payment is a cost, and a yearly tax counts in the month it is paid.
- From the 10th, a month with no rent says so.
- The return divides the result of the last twelve complete months by what you put in of your own money. With fewer, it says how many are missing.

What you put in, the loan balance and the tenant's deposit are figures you write. They change no month: the first serves the return, and the first two the net worth.

## Recurring payments

**You see what has still to leave the bank.** Loans, subscriptions and insurance live in *Ajustes › Recurrentes*, each with its amount, its day and its state this month: expected, arrived or did not arrive.

<p align="center"><img width="720" alt="The recurring payments of December: the loan and a streaming service arrived, an academy did not" src="assets/recurring.png" /></p>

You create one from an expense (*Se repite*), by answering the inbox's question or by typing it. It is a rule too, so its charges are filed by themselves. Afterwards it follows reality: amount and day come from the last charge, or from the bank's advance notice when there is one.

Only a statement can say that a payment did not arrive, once it covers five days past the due day. *Ya no lo pago* stops expecting it and keeps its rule.

## Reconciliation

**Once the month is over, the records are checked against the bank.** You download the statement and choose it in *Subir extracto*. While it uploads, which may take minutes, nothing else can be changed. Each line joins its movement, and one that matches nothing becomes a new movement, proposed like any other. Uploading the same file twice adds nothing.

A bank the app does not know is fine too, if the AI is on and the file is a CSV, an `.xls` or an HTML table. The AI sees only the first rows, with long numbers masked, and says which column is which. Code reads the file, and you approve a preview before anything is saved. The next file of that bank needs no AI to be read.

<p align="center"><img width="720" alt="An unknown bank's file: the columns the AI recognised, the lines read with them, and the steps still to come after approval" src="assets/new-format.png" /></p>

*Cuadre* (reconciliation) then runs four checks per bank account, and the month is squared when they all pass in every one:

1. No line is missing: each balance follows from the one before.
2. Every line has its movement, except the two kinds below.
3. No movement of that month or earlier lacks its line.
4. The statements reach the 5th of the next month, since banks book late.

A credit card has the same checks, but for the first its lines must sum the file's total.

When a movement of an account still has no line five days on, you decide there: it did not exist, it is this line, or it belongs to another account.

<p align="center"><img width="720" alt="A dinner typed as 16.14 € is joined with the bank's 18.14 € line, and the main account goes from not squared to squared in November" src="assets/square.gif" /></p>

- The line has the last word on the amount: a tip missing from the notice is corrected, and the screen lists it with a button to separate them.
- Squared is never stored: if a line or a movement is left without its match, the month stops being squared.
- Two kinds of line have no movement: the credit card's monthly settlement, whose purchases are already recorded one by one, and money loaded onto the virtual card, a prepaid one for paying online. So your balance differs from the bank's, and the screen shows the sum that explains it.
- Lines from before the day an account starts in the app are left out, unless you ask for them.

## The year

***Resumen anual* compares complete months.** It shows income, expenses and the difference month by month, each category against its cap, and the same months of the year before. Another view compares up to five closed years.

<p align="center"><img width="720" alt="The year 2026: income, expenses, difference, the month with most spending, and bars month by month" src="assets/annual.png" /></p>

- The month in progress carries an asterisk and stays out of the figures.
- Months marked † hold totals from an old spreadsheet. They are shown but never compared with the app's own.
- Net worth is at cost: the balances of your accounts, what you put into the flat and how much of the loan is repaid. What the flat is worth today is shown as missing.

## Settings

***Ajustes* gathers what you touch now and then**: categories, recurring payments, rules, accounts and cards, and reminders.

<p align="center"><img width="720" alt="Settings open on the categories: each with its cap, and the form for a new one" src="assets/settings.png" /></p>

- A category's description is what the AI reads to choose.
- A category is never deleted, it is retired into another: its movements and rules move there, and its past caps stay.

## Undo

**A wrong tap costs nothing.** Confirming, correcting, splitting, adding a rule, changing a cap or uploading a whole statement leaves an entry in *Cambios recientes* (recent changes), each with its *Deshacer* (undo).

<p align="center"><img width="720" alt="An expense is confirmed and leaves the inbox; its undo in the recent changes brings it back" src="assets/undo.gif" /></p>

- Any recent change can be undone, not only the last one. If later work depends on it, the app refuses and says why.
- Undoing a statement takes back all its lines and movements in one go. A new bank's format and account, once approved, stay.
- A movement typed by hand does not appear there: you delete it from its detail, and that deletion can be undone.

## Phone, offline and reminders

**It installs like an app on the iPhone and the Mac.** With no connection it opens on the last data it saw and says so. The buttons that change something are dimmed until you are back online: nothing is queued.

<p align="center"><img width="260" alt="The summary on an iPhone with no connection: the last figures, and a notice at the foot" src="assets/offline-phone.png" /></p>

Each device can ask for [reminders](reminders.md). Twice a day, only if something waits, it says how many things are in the inbox, with no names or amounts. On the last day of the month, if there is a surplus, one more says how much.

---

Next: [how it is built and why](ARCHITECTURE.md).
