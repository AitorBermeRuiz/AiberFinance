# Backups

Every night at 03:00, Madrid time, the service takes a backup of the store and leaves it encrypted in a folder. This page says how to turn that on, how to take one by hand, how to test one and how to restore one.

## What the service does

1. It asks SQLite for a consistent copy of the store. The copy stays in memory: it is never on the disk without encryption.
2. It verifies the copy: SQLite's integrity check, the schema version, and the expenses and income of every month, equal to the store's.
3. It encrypts it with the public key, in the [age](https://age-encryption.org) format, and writes it to the folder as `aiberfinance-<UTC date and time>.db.age`. The file appears whole or not at all.
4. It deletes the oldest ones until 7 are left. If it cannot, the log says so and the new one stays. A backup taken by hand counts as one of the 7.

A backup holds only the SQLite file: no secret, and no original statement, as the store has neither.

When it cannot take one, nothing is left in the folder, the earlier backups stay, and the log says `The nightly backup failed` and why. The next night tries again. If the service is down at 03:00, that night has no backup.

## What the Inbox says

- **Copia sin hacer**: the newest backup confirmed outside the server was taken two days ago or more, or none was in the two days after the backups were first turned on. The workflow engine confirms each one after uploading it ([contract](workflows-contract.md#confirm-a-backup)), and the next confirmation removes the card. Look first for a backup of last night in the folder: when there is none, the service's log says why; when there is, look at the workflow.
- **Toca probar una copia**: three months since the last test, or since the backups were first turned on. [Test one](#test-one) and press «Ya la he probado», which can be undone.

A store where the backups were never on shows neither. Once they have been, turning them off does not silence the cards.

## Turn it on

On your own computer, never on the server, install age (`brew install age`) and create the key pair:

```sh
age-keygen -pq=false -o ~/aiberfinance-backup.key
```

`-pq=false` asks for a classic key: the service cannot encrypt with the post-quantum ones that age now makes by default. It prints the public key, `age1…`, 62 characters long. The file holds the private one: keep it somewhere safe outside the server, and a second copy elsewhere. **Without it no backup can ever be opened.**

Then give the service these settings:

| Variable | What it sets |
|---|---|
| `AIBERFINANCE_BACKUP_PUBLIC_KEY` | The public key, `age1…`. Without it the service starts, takes no backups and logs `Backups are off`. With a value that is not a classic age public key it does not start. |
| `AIBERFINANCE_BACKUP_FOLDER` | The folder for the backups. `backups` by default, in the folder the service runs in. |

In the containers, both go in `.env`, and there `AIBERFINANCE_BACKUP_FOLDER` is the absolute path of a folder on the server. Create it first, owned by the user the service runs as: `sudo install -d -o 10001 /path/to/backups`. Without it the backups go to the Docker volume `aiberfinance_backups`, which `docker compose down --volumes` deletes together with the store.

## Take one by hand

Before a schema change, and before loading the history. The service may be running. With the same settings as the service, `AIBERFINANCE_STORE` included:

```sh
cd service
uv run python -m aiberfinance.backups
```

In the containers, from the repo root:

```sh
docker compose --env-file .env -f deploy/compose.yaml exec service python -m aiberfinance.backups
```

It prints the file it wrote, or why it took none and exits with 1. Take the one before a schema change **before** deploying it: the new version refuses a store with the older schema, and so does its backup command.

## Test one

Every three months, when the Inbox says «Toca probar una copia», to know that the private key still opens the backups. On the computer that has the key and a clone of this repo, with a backup downloaded from where they are kept outside the server:

```sh
uv run --project service python scripts/open_backup.py aiberfinance-20261106T020000Z.db.age ~/aiberfinance-backup.key
```

It prints last month's expenses and income, by category and in total: compare them with the Summary (Resumen) of that month in the app. They differ only if you changed that month after the backup. Last month is the one before the backup was taken, as its name says, so an old backup shows a month it holds whole.

The decrypted copy stays in memory and is never written to the disk, so nothing is left behind. With another key, a damaged file or a backup from another schema version it says so in one sentence and exits with 1. Keep the key outside the clone, so it can never be committed. For a backup from another schema version, run it from the commit the service ran when it took it.

## Restore one

This replaces the store with the backup: whatever came in after it is lost, unless a newer backup has it. The `docker compose` commands run on the server, in the folder that holds `.env` and `deploy/`. They name the project with `-p`, because a `COMPOSE_PROJECT_NAME` in `.env` or in the shell would take them to another, empty store.

1. **Test the backup** as above, and keep the totals it prints.
2. **Decrypt it on your own computer.** The private key never goes to the server.

   ```sh
   (umask 077 && age -d -i ~/aiberfinance-backup.key -o restored.db aiberfinance-20261106T020000Z.db.age)
   ```

   age warns that a future quantum computer could open it: that is the classic key, and expected. `restored.db` is the whole store, unencrypted: `umask 077` keeps it readable by you alone.
3. **Stop the service**, on the server:

   ```sh
   docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml stop service
   ```

4. **Put the file in place**, from your own computer. It goes through SSH straight into the store's volume, so no other copy stays on the server. Write your server and that folder:

   ```sh
   ssh <server> 'cd <folder> && docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml run --rm --no-deps -T service python -m aiberfinance.backups.restore' < restored.db
   ```

   It checks the file first: when it did not arrive whole, or has another schema version, it says so and the store stays as it was. It cannot tell that the service is running, unless it is writing at that moment, so do not skip step 3. For another schema version, deploy the commit the service ran when it took the backup and repeat this step. The store it replaces is kept in a `replaced-…` folder beside the new one, so you can go back.
5. **Start it**, on the server, and look at that month's Summary: it shows the totals of step 1.

   ```sh
   docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml start service
   ```

6. **Delete `restored.db`** from your computer.

On a new server, do step 4 before the service first starts, and this in place of step 5:

```sh
docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml up --build --detach --wait
```

Without containers, step 4 is `uv run python -m aiberfinance.backups.restore < restored.db`, in `service/`, with the service stopped and its same `AIBERFINANCE_STORE`.
