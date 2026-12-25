# From the trial to the real store

The app runs twice on the same server: first a trial, on one month that is already over, while the old system goes on as always; then the real store, from the day it takes over. This page has both, the way back, and when the old pieces can go.

The trial's store is thrown away. The real one is made on your own computer, with the history in it, and put on the server with the command that restores a backup. So nothing is loaded by hand on the server, and you see the finished store before it goes there.

What must be there before the trial:

- [ ] the server ready, with the deploy still to switch on: the first one creates the trial's store, and needs its data ([Deploying](deploy.md));
- [ ] `AIBERFINANCE_OWNER_NAME` in the server's `.env`: without it, your own transfers in a statement are read as expenses;
- [ ] the settings of the nightly backup and the reminders in that `.env` ([Backups](backups.md), [Reminders](reminders.md));
- [ ] the workflows of [the contract](workflows-contract.md) built, with the capture ones still off.

Your data (start-up files, statements, stores, backups) stays in a private folder outside this clone, as the repo is public. The commands on your computer call it `$private`; set it in each terminal you open, from the root of the clone. `umask` makes what you create there readable by you alone:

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
3. **Download the statements** of every bank account and of the credit card, **from the start date, not before, up to today**, and upload them the same day in Subir extracto.
   - A line from before the start date would bring a movement to a month that is not in the trial, and an old card settlement or top-up would throw off the card's figure whatever its date.
   - CaixaBank's file does not say when it was downloaded, so the app takes it to reach the day you upload it. One that stops earlier would look complete without being so.
   - Upload the credit card's file once, whole. A second one that repeats some of its lines leaves the card «Sin cuadrar», because the app only adds up the new ones.
4. **Enter what no statement holds.** Cash goes in by hand. The purchases with the virtual card only arrive as notices, and the statement shows nothing but its top-ups: if you still have those notices, send each one's text to the capture operation with its `received_at`; if not, its remainder will read too high, and that is an explained difference.
5. **Empty the Inbox** (Bandeja). Look first for a card settlement or a virtual card top-up that came in as an expense, because the app did not know the bank's words for it: it would count twice, and no check would say so. Delete that expense, and in Cuadre press «Es una liquidación» or «Es una carga de la tarjeta virtual» on its line.
6. **Open Cuadre on that month.** Every account and the credit card say «Cuadrado» or «Cuadrada», or you know why not. Three more things say whether the opening figures are right:
   - «La cuenta sale», under the cards. It cannot see a wrong figure of a card, because the bank's was worked out from it.
   - «Coincide con el límite menos el disponible del fichero» says «Sí», in the credit card's block.
   - What is left on the virtual card is what the bank says, less any purchase missing from step 4.
7. **Try the rest while it is only a trial**: a real notice captured by the workflow, which you then turn off again; a night's backup that leaves the server, is confirmed and [opens with your key](backups.md#test-one); a reminder on each device; and [restoring a backup](backups.md#restore-one).

Each problem becomes an issue, written with made-up data.

Before going on, write down in the private notes what you changed in the app and want to keep: accounts, categories, caps, recurring payments and rules. **Nothing in the trial's store passes to the real one**: not its movements or corrections, nor the statement formats you approved, nor the devices with reminders on.

## Make the real store

The start date is the first of the month of the cutover. Choose a day soon after the 5th: by then the bank has booked what you bought in the last days of the month before, which the opening balance and the history need. Whatever you paid in cash or with the virtual card since the 1st has to be entered again. Prepare the store in the days before if you like, but finish it, with the final figures, just before the cutover.

1. **Write the real start-up data** in `$private/startup.sql`, with that start date and what you noted in the trial.
2. **Bring the clone to the commit the server runs**, which `/api/deploy` answers. A store from another schema version would be refused.
3. **Create the store**, from the root of the clone:

   ```sh
   AIBERFINANCE_STORE="$private/real.db" AIBERFINANCE_STARTUP_DATA="$private/startup.sql" \
     AIBERFINANCE_CAPTURE_TOKEN=unused AIBERFINANCE_BACKUP_PUBLIC_KEY= \
     uv run --project service uvicorn --factory aiberfinance.api:app_from_env
   ```

   In another terminal, `npm --prefix web run dev`, and look at your accounts, cards and categories in <http://localhost:5173>. Stop both with <kbd>Ctrl</kbd>+<kbd>C</kbd>. If something is wrong, correct the file, delete `real.db` and create it again.
4. **Copy it before loading the history**, with the service stopped:

   ```sh
   cp "$private/real.db" "$private/before-history.db"
   ```

5. **Load the history.** How that file is made is [issue 164](https://github.com/AitorBermeRuiz/AiberFinance/issues/164); here the spreadsheet's totals are `$private/history.sql`, which starts with `PRAGMA foreign_keys = ON;` and `BEGIN;` and ends with `COMMIT;`. It holds nothing else: whatever comes from old statements goes in a file of its own, in the same shape and loaded the same way, and the rules in the start-up data.

   ```sh
   sqlite3 -bail "$private/real.db" < "$private/history.sql"
   ```

   Its statement will bring each late line you added to the opening balance into the month before. If the spreadsheet's total already counts it, take its amount off that month and category in the file, or it counts twice. Leave alone what the spreadsheet never had: CaixaBank's lines, transfers and settlements.

   With `-bail` the first error stops it and nothing is loaded. Without it, SQLite would go on past the error and keep the rest. To load it again, always start from the copy, or everything counts twice:

   ```sh
   cp "$private/before-history.db" "$private/real.db"
   ```

6. **Check what it loaded.** All of these, before going on:

   - The first command prints `ok` and nothing else. The second lists the spreadsheet's totals by month and category: they are the ones in your file.

     ```sh
     sqlite3 "$private/real.db" "PRAGMA integrity_check; PRAGMA foreign_key_check;"
     sqlite3 -header -column "$private/real.db" "
       SELECT substr(m.date, 1, 7) AS month, c.name AS category,
              printf('%.2f', sum(s.amount_cents) / 100.0) AS euros
         FROM movement m JOIN split s ON s.movement_id = m.id
         JOIN category c ON c.id = s.category_id
        WHERE m.source = 'sheets' GROUP BY month, category"
     ```

   - This one prints nothing: no movement of the history is dated on or after its account's start date, so no balance moves.

     ```sh
     sqlite3 "$private/real.db" "
       SELECT m.id, m.date, a.name FROM movement m JOIN account a ON a.id = m.account_id
        WHERE m.date >= a.start_date"
     ```

   - Started again as in step 3, the app shows each month's total in Resumen anual, with no month counted from both the spreadsheet and the statements. In Cuadre, «Sin liquidar» and what is left on the virtual card are still the opening figures: an old settlement or top-up loaded with the history changes them. «La cuenta no sale» is normal there until the first statement is uploaded.

7. **Leave it stopped** and do not open it again until it is on the server.

## Cutover day

Merge nothing into main that day: a deploy would start the service halfway through.

1. **Make the old spreadsheet read-only**, and check that its totals are still the ones you loaded. If one changed, make the history file again and repeat the load from the copy.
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
9. **Upload the bank accounts' statements from the start date to today**, leave the credit card's for the end of the window, and enter the cash and the virtual card's purchases made from then until the new capture was on. Look in Movimientos first: nothing warns you of one entered twice. In the month before the start date, the only new movements are the late lines you already knew. For any other, correct the opening balance in Ajustes, Cuentas y tarjetas, and that month's total, if it counts it, as [below](#going-back).
10. **On each device, remove the app and install it again**, so that no screen of the trial is left to open offline. Then turn its reminders on in Ajustes, Recordatorios.
11. **Delete from your computer** `real.db`, `before-history.db` and any decrypted copy. Keep `startup.sql` and `history.sql` with the private notes.

## Going back

The old pieces are only stopped, so until the window ends you can return to them: turn the new capture off, start them again, let the spreadsheet be edited, and copy into it what came in since the cutover, which the app lists in Movimientos.

If only an opening figure is wrong, correct it in the app. If the history is wrong, correct it in a copy of the store as it is now, so that nothing entered since the cutover is lost:

1. Turn the new capture off. In Movimientos, find the refunds linked to one of the spreadsheet's totals and correct them to something else, as a total with a refund cannot be replaced; link them again at the end.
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

   If either fails, start again from the copy. `FOREIGN KEY constraint failed` in the first means that a refund is still linked: put the copy aside, correct it in the app and go back to step 2. This lists them:

   ```sh
   sqlite3 "$private/before-correction.db" "
     SELECT p.date, s.amount_cents / 100.0, e.date FROM split s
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

Once the 5th of the next month has passed, upload the statements up to that day: the bank accounts' from the last upload, and the credit card's whole, from the start date.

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

- [ ] Delete the trial's backups, on your computer and outside the server.
