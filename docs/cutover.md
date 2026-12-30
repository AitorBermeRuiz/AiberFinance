# From the trial to the real store

The app runs twice on the same server: first a trial, on one month that is already over, while the old system goes on as always; then the real store, from the day it takes over. This page has both, the way back, and when the old pieces can go.

The trial's store is thrown away. The real one is made on your own computer, with the history in it, and put on the server with the command that restores a backup. So nothing is loaded by hand on the server, and you see the finished store before it goes there.

What must be there before the trial:

- [ ] the server ready, with the deploy still to switch on: the first one creates the trial's store, and needs its data ([Deploying](deploy.md));
- [ ] `AIBERFINANCE_OWNER_NAME` in the server's `.env`: without it, your own transfers in a statement are read as expenses;
- [ ] the settings of the nightly backup and the reminders in that `.env` ([Backups](backups.md), [Reminders](reminders.md));
- [ ] the workflows of [the contract](workflows-contract.md) built, with the capture ones still off.

Your data (start-up files, statements, stores, backups) stays in a private folder outside this clone, so that none of it is ever committed. The commands on your computer call it `$private`; set it in each terminal you open, from the root of the clone. `umask` makes what you create there readable by you alone:

```sh
private=~/aiberfinance-private
umask 077
```

The `docker compose` commands run on the server, in the folder that holds `.env` and `deploy/`.

## The start-up data

An SQL file in the shape of [the demo's](../service/demo/startup.sql): accounts, cards, categories, caps and the flat. A new store reads it once, when it is created. You write two, the trial's and later the real one, and only the dates and the opening figures differ, plus whatever the trial taught you.

- **Start date**: the first day of a month, the same for every account and card. The app keeps balances from that day on. Anything dated before is history: it counts in its month and in no balance.
- **A credit card's opening figure**: what was bought before that day and not settled yet. **A virtual card's**: what was left on it.
- **A bank account's opening balance**: start from the bank's balance just before its first line booked on or after the start date. Among the lines booked from that date on, look for the ones that are for an earlier day, such as a card purchase of the 31st booked on the 1st or the 2nd, and add their amounts with their sign. Then subtract the credit card's opening figure and add the virtual card's. With 1,590.00 in the bank, 120.00 not settled and 30.00 on the virtual card, it is 1,500.00.

A wrong figure can be put right in the app, in Ajustes, Cuentas y tarjetas.

A transfer between your own banks that left one before the start date and reached the other after it needs care: the first bank's opening balance already lacks that money. When its line arrives, do not mark it as a transfer, which would take the money out again. Put it in an income category with «No cuenta en ningún total», which you can create in Ajustes, Categorías.

Your rules can go in it too, by the category's name:

```sql
INSERT INTO rule (kind, match_text, category_id, created_at) VALUES
  ('expense', 'SUPERMERCADO EJEMPLO', (SELECT id FROM category WHERE name = 'Alimentación'), '2026-11-01 00:00');
```

## The trial month

1. **Choose the last whole month**, once the 5th of the next one has passed: a month only squares when its statements reach that day.
2. **Create the trial's store**: write its start-up data, whose start date is the first of that month, and make the [first start](deploy.md#the-first-start) with it. The file you copy to the server needs `chmod 644`, because `umask` made it readable by you alone. If the app already started without it, its store has no accounts and will not read the file: make the trial's store on your computer and put it in place, as the real one [below](#make-the-real-store), without the history.
3. **Download the statements** of every bank account and of the credit card, **up to today**, and upload them the same day in Subir extracto.
   - A file may go back further than the start date: the app leaves out the lines the bank booked before it and says how many. Do not press «Cargar también lo anterior», which would bring movements to months that are not in the trial.
   - CaixaBank's file does not say when it was downloaded, so the app takes it to reach the day you upload it. One that stops earlier would look complete without being so.
4. **Enter what no statement holds.** Cash goes in by hand. The purchases with the virtual card only arrive as notices, and the statement shows nothing but its top-ups: if you still have those notices, send each one's text to the capture operation with its `received_at`; if not, its remainder will read too high, and that is an explained difference.
5. **Empty the Inbox** (Bandeja). Look first for a card settlement or a virtual card top-up that came in as an expense, because the app did not know the bank's words for it: it would count twice, and no check would say so. Delete that expense, and in Cuadre press «Es una liquidación» or «Es una carga de la tarjeta virtual» on its line. Money taken back from that card would come in as a refund: there the button says «Es una descarga de la tarjeta virtual».
6. **Open Cuadre on that month.** Every account and the credit card say «Cuadrado» or «Cuadrada», or you know why not. Three more things say whether the opening figures are right:
   - «La cuenta sale», under the cards. It cannot see a wrong figure of a card, because the bank's was worked out from it.
   - «Coincide con el límite menos el disponible del fichero» says «Sí», in the credit card's block.
   - What is left on the virtual card is what the bank says, less any purchase missing from step 4.
7. **Try the rest while it is only a trial**: a real notice captured by the workflow, which you then turn off again; a night's backup that leaves the server, is confirmed and [opens with your key](backups.md#test-one); a reminder on each device; and [restoring a backup](backups.md#restore-one).

Each problem becomes an issue, written with made-up data.

Before going on, write down in the private notes what you changed in the app and want to keep: accounts, categories, caps, recurring payments and rules. **Nothing in the trial's store passes to the real one**: not its movements or corrections, nor the statement formats you approved, nor the devices with reminders on.

## Make the real store

The start date is the first of the month of the cutover. Choose a day soon after the 5th: by then the bank has booked what you bought in the last days of the month before, which the opening balance and the history need. Whatever you paid in cash or with the virtual card since the 1st has to be entered again. Prepare the store in the days before, because going through the old statements takes a while, and put the final opening figures in just before the cutover.

1. **Write the real start-up data** in `$private/startup.sql`, with that start date and what you noted in the trial. The rules go in it, so that they are there before the first statement. The opening figures can be provisional.
2. **Bring the clone to the commit the server runs**, which `/api/deploy` answers. A store from another schema version would be refused, and there is no way to convert one: until the cutover, merge nothing that changes `SCHEMA_VERSION`, or the work below is lost.
3. **Create the store**, from the root of the clone. First write `$private/app.env`, with your name as the bank writes it, or your own transfers are read as expenses, and [the AI's settings](development.md#the-service), or it proposes without the AI:

   ```sh
   AIBERFINANCE_OWNER_NAME="Ana López García"
   AIBERFINANCE_AI_PROVIDER=anthropic
   AIBERFINANCE_AI_MODEL=<the model>
   AIBERFINANCE_ANTHROPIC_API_KEY=<your key>
   AIBERFINANCE_CAPTURE_TOKEN=unused
   AIBERFINANCE_BACKUP_PUBLIC_KEY=
   ```

   Then start the service on the new store:

   ```sh
   AIBERFINANCE_STORE="$private/real.db" AIBERFINANCE_STARTUP_DATA="$private/startup.sql" \
     uv run --project service --env-file "$private/app.env" uvicorn --factory aiberfinance.api:app_from_env
   ```

   In another terminal, `npm --prefix web run dev`, and look at your accounts, cards, categories and rules in <http://localhost:5173>. <kbd>Ctrl</kbd>+<kbd>C</kbd> stops each. If something is wrong, stop the service, correct the file, delete `real.db` and create it again: from the next step on, that would lose your work.
4. **Upload the old statements** in Subir extracto, in that app. [Issue 164](https://github.com/AitorBermeRuiz/AiberFinance/issues/164) says which months come from them, which from the spreadsheet, and how what is left pending is settled.
   - Download them up to the day before the start date, where the bank lets you choose. The lines from the start date on arrive on cutover day.
   - The app leaves out by default what the bank booked before the start date, which here is everything you want. Under each file, press «Cargar también lo anterior».
   - Never upload the virtual card's file: the app would take it for the credit card's.
   - A top-up of the virtual card and a cash withdrawal count here as an expense in Otros, because no statement says what that money went on. The app makes no movement of a top-up whose wording it knows: enter it by hand on the bank account, with the line's date, but only when every old statement is uploaded, because a line of the same amount uploaded later, up to three days away, would take it as its own. Look in Movimientos first: a top-up with another wording is already there as an expense, and only needs to be in Otros. Money taken back from the card (`DESCARGA TARJETA PREPAGO`) brings no movement either: take it off the top-up you enter. The app makes a withdrawal a transfer to Efectivo, already confirmed, and the screens only change what is pending: turn it into an expense with the operation below. This is for the history only.
   - Enter by hand, with its date, what is missing of the flat.

   This changes the category of a confirmed movement, whose id `/api/movements?month=2026-10` gives for its month:

   ```sh
   curl -X PUT http://127.0.0.1:8000/api/movements/<id>/splits \
     -H 'Content-Type: application/json' -d '{"category": "Otros"}'
   ```

   Go on when the Inbox is empty. With the service stopped, a copy of `real.db` at the end of each day keeps the work done so far.
5. **Load the spreadsheet's totals**, with the service stopped. They go in last, so that no refund in the statements is proposed against one. Copy the store first:

   ```sh
   cp "$private/real.db" "$private/before-history.db"
   ```

   The totals are in `$private/history.sql`, which starts with `PRAGMA foreign_keys = ON;` and `BEGIN;` and ends with `COMMIT;`. It holds one expense for each expense category and month, one income for each income category and month, all with the source `sheets`, and nothing else.

   ```sh
   sqlite3 -bail "$private/real.db" < "$private/history.sql"
   ```

   With `-bail` the first error stops it and nothing is loaded. Without it, SQLite would go on past the error and keep the rest. To load it again, always start from the copy, or everything counts twice:

   ```sh
   cp "$private/before-history.db" "$private/real.db"
   ```

   If the month before the start date comes from the spreadsheet, the statement of cutover day will bring into it each late line you added to the opening balance. Where the spreadsheet's total already counts one, take its amount off that month and category in the file, or it counts twice. Leave alone what the spreadsheet never had: CaixaBank's lines, transfers and settlements.
6. **Check what it loaded.** All of these, before going on:

   - The first command prints `ok` and nothing else. The second lists the spreadsheet's totals by month, expense or income, and category: they are the ones in your file.

     ```sh
     sqlite3 "$private/real.db" "PRAGMA integrity_check; PRAGMA foreign_key_check;"
     sqlite3 -header -column "$private/real.db" "
       SELECT substr(m.date, 1, 7) AS month, s.kind, c.name AS category,
              printf('%.2f', sum(s.amount_cents) / 100.0) AS euros
         FROM movement m JOIN split s ON s.movement_id = m.id
         JOIN category c ON c.id = s.category_id
        WHERE m.source = 'sheets' GROUP BY month, s.kind, category"
     ```

   - This one says where each month's movements came from. A month with `sheets` has nothing else, except the flat's when only those were taken from the statements.

     ```sh
     sqlite3 -header -column "$private/real.db" "
       SELECT substr(date, 1, 7) AS month, source, count(*) AS movements
         FROM movement GROUP BY month, source"
     ```

   - This one prints nothing: no movement of the history is dated on or after its account's start date, so no balance moves. Only a statement that went past that day can add lines here, and they are right: cutover day would bring them anyway.

     ```sh
     sqlite3 "$private/real.db" "
       SELECT m.id, m.date, m.source, a.name FROM movement m JOIN account a ON a.id = m.account_id
        WHERE m.date >= a.start_date"
     ```

   - Started again as in step 3, the app shows each month's total in Resumen anual. The spreadsheet's months carry a † and stay out of the figures of a year that also has others.

7. **Put the final opening figures in**, in Ajustes, Cuentas y tarjetas, just before the cutover. If the check of the dates printed nothing, «Sin liquidar» and what is left on the virtual card are in Cuadre the opening figures you wrote, because the history is all from before the start date. «La cuenta no sale» is normal until the statement of cutover day if you added late lines to the opening balance.
8. **Leave it stopped** and do not open it again until it is on the server.

## Cutover day

Merge nothing into main that day: a deploy would start the service halfway through.

1. **Make the old spreadsheet read-only**, and check that its totals are still the ones you loaded. If one changed, make the history file again and load it in place of what is there, with the commands of step 3 of [Going back](#going-back): the copy from before the load lacks the final opening figures.
2. **Take a last backup of the trial**, on the server:

   ```sh
   docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml exec service python -m aiberfinance.backups
   ```

   Copy the file it names to your computer and [test it](backups.md#test-one). Keep it apart from the others: the folder's own copy goes after seven more backups.
3. **Stop the service**, on the server:

   ```sh
   docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml stop service
   ```

4. **Put the real store in place**, from your computer, with your server and its folder:

   ```sh
   ssh <server> 'cd <folder> && docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml run --rm --no-deps -T service python -m aiberfinance.backups.restore' < "$private/real.db"
   ```

   It checks the file first and, if it refuses it, the trial's store stays. Otherwise it keeps the trial's store in the `replaced-…` folder it prints: note its name.
5. **Start it**, on the server:

   ```sh
   docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml start service
   ```

   The app shows the real accounts, the history in Resumen anual, and none of the trial's movements.
6. **Take a backup now**, with the command of step 2, and run the backup workflow so that it leaves the server and is confirmed. Until then the newest backup is the trial's.
7. **Stop the old pieces and turn on the new capture**, in that order, with the inventory in the private notes. Stop them, do not delete them. An account's or the credit card's notice lost between the two comes back with the statement. Cash and the virtual card do not: enter the cash by hand, and send that card's notice again as in the trial.
8. **Pay something, or send a notice**, and see it arrive in the Inbox. Do the same with cash from the iPhone.
9. **Upload the statements up to today**, the accounts' and the credit card's (what they bring from before the start date is left out: do not load it), and enter the cash and the virtual card's purchases made from then until the new capture was on. Look in Movimientos first: nothing warns you of one entered twice. In the month before the start date, the only new movements are the late lines you already knew, and each has its own: one with the amount of a top-up you entered by hand in the days around it may have taken that one instead. If so, enter the top-up again. For any other, correct the opening balance in Ajustes, Cuentas y tarjetas, and that month's total, if it counts it, as [below](#going-back).
10. **On each device, remove the app and install it again**, so that no screen of the trial is left to open offline. Then turn its reminders on in Ajustes, Recordatorios.
11. **Delete from your computer** `real.db`, `before-history.db` and every other copy of a store, decrypted ones too. Keep `startup.sql` and `history.sql` with the private notes.

## Going back

The old pieces are only stopped, so until the window ends you can return to them: turn the new capture off, start them again, let the spreadsheet be edited, and copy into it what came in since the cutover, which the app lists in Movimientos.

If only an opening figure is wrong, correct it in the app. If it is the category of a movement that came from a statement, use the operation of step 4 of [the real store](#make-the-real-store), at the app's address. If the spreadsheet's totals are wrong, correct them in a copy of the store as it is now, so that nothing entered since the cutover is lost:

1. Turn the new capture off. A total with a refund linked to it cannot be replaced. If step 3 finds one, turn that refund into an income with the same operation (`{"category": "Otros ingresos"}`), and at the end link it to the new total (`{"refund_of": <the total's id>}`). For a payment split in parts, note them first and send them all each time, changing only the one linked to the total: `{"parts": [{"amount_cents": 2000, "refund_of": 41}, {"amount_cents": 500, "category": "Otros ingresos"}]}`.
2. Leave the app alone from here to the end, because what enters after the backup is lost. Take a backup as on cutover day, copy it to your computer and decrypt it there:

   ```sh
   age -d -i ~/aiberfinance-backup.key -o "$private/real.db" <backup>
   ```

3. Correct `history.sql` and load it in place of what is there. This replaces the spreadsheet's totals and touches nothing else:

   ```sh
   cp "$private/real.db" "$private/before-correction.db"
   sqlite3 -bail "$private/real.db" "PRAGMA foreign_keys = ON; DELETE FROM movement WHERE source = 'sheets';" &&
     sqlite3 -bail "$private/real.db" < "$private/history.sql"
   ```

   If either fails, start again from the copy. `FOREIGN KEY constraint failed` in the first means that a refund is still linked: put the copy aside, turn it into an income as step 1 says and go back to step 2. This lists them:

   ```sh
   sqlite3 "$private/before-correction.db" "
     SELECT p.id, p.date, s.amount_cents / 100.0, e.date FROM split s
       JOIN movement p ON p.id = s.movement_id JOIN movement e ON e.id = s.refund_of_id
      WHERE e.source = 'sheets'"
   ```

4. Check it with the two commands of the first point of step 6 of [the real store](#make-the-real-store). The other points are for a store with nothing but history. This one prints nothing when no total moves a balance:

   ```sh
   sqlite3 "$private/real.db" "
     SELECT m.id, m.date, a.name FROM movement m JOIN account a ON a.id = m.account_id
      WHERE m.source = 'sheets' AND m.date >= a.start_date"
   ```

   Then note the balances in Ajustes, Cuentas y tarjetas, which must be the same afterwards, repeat steps 3 to 6 of cutover day, turn the capture on again and delete the copies from your computer.

To look at the trial again, do not put its store back on the server. Decrypt its last backup on your computer in the same way, as `trial.db`, and start the app on it as in step 3 of [the real store](#make-the-real-store), with the clone at the commit the server ran then.

## The end of the window

Once the 5th of the next month has passed, upload the statements from the last upload up to that day. Lines that repeat do no harm.

- [ ] Cuadre says «Cuadrado» for every account and «Cuadrada» for the credit card in the first month.
- [ ] The balances agree with the bank: Cuadre says «La cuenta sale» for the account with cards, and in Resumen «En el banco» and «Saldo del sistema» are equal for one without. «Cuadrado» alone does not check this. A payment captured and not booked yet explains a difference of its amount: do not correct an opening figure for it.
- [ ] The credit card says «Sí» in «Coincide con el límite menos el disponible del fichero», with the same exception, and what is left on the virtual card is what the bank says.
- [ ] «Copia sin hacer» is not in the Inbox, and a backup taken since the cutover [opens](backups.md#test-one).
- [ ] The inventory has nothing left that only the old system does.

Only then:

- [ ] Remove the old pieces and archive the old repos.
- [ ] Delete the stores that were replaced from the server. The first command lists the folders the restores kept, the trial's and any left by a correction; run the second for each:

  ```sh
  docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml exec service ls /data
  docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml exec service rm -r /data/<replaced-…>
  ```

- [ ] Delete the trial's backups, on your computer and outside the server, and `app.env`, which holds the AI's key.
