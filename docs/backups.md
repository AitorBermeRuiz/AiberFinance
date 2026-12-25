# Backups

Every night at 03:00, Madrid time, the service takes a backup of the store and leaves it encrypted in a folder. This page says how to turn that on, how to take one by hand, how to test one and how to restore one.

## What the service does

1. It asks SQLite for a consistent copy of the store. The copy stays in memory: it is never on the disk without encryption.
2. It verifies the copy: SQLite's integrity check, the schema version, and the expenses and income of every month, equal to the store's.
3. It encrypts it with the public key, in the [age](https://age-encryption.org) format, and writes it to the folder as `aiberfinance-<UTC date and time>.db.age`. The file appears whole or not at all.
4. It deletes the oldest ones until 7 are left. A backup taken by hand counts as one of the 7.

A backup holds only the SQLite file: no secret, and no original statement, as the store has neither.

When a step fails, nothing is left in the folder, the earlier backups stay, and the log says `The nightly backup failed` and why. The next night tries again. If the service is down at 03:00, that night has no backup.

## Turn it on

On your own computer, never on the server, install age (`brew install age`) and create the key pair:

```sh
age-keygen -pq=false -o aiberfinance-backup.key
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

Every three months, to know that the private key still opens the backups. On the computer that has the key and a clone of this repo, with a backup downloaded from where they are kept outside the server:

```sh
uv run --project service python scripts/open_backup.py aiberfinance-20261106T020000Z.db.age aiberfinance-backup.key
```

It prints last month's expenses and income, by category and in total: compare them with the Summary (Resumen) of that month in the app. They differ only if you changed that month after the backup. Last month is the one before the backup was taken, as its name says, so an old backup shows a month it holds whole.

The decrypted copy stays in memory and is never written to the disk, so nothing is left behind. With another key, a damaged file or a backup from another schema version it says so in one sentence and exits with 1. For a backup from another schema version, run it from the commit the service ran when it took it.

## Restore one

This replaces the store with the backup: whatever came in after it is lost, unless a newer backup has it. The commands are for the containers and run from the repo root.

1. **Test the backup** as above, and keep the totals it prints.
2. **Decrypt it on your own computer.** The private key never goes to the server.

   ```sh
   age -d -i aiberfinance-backup.key -o restored.db aiberfinance-20261106T020000Z.db.age
   ```

   age warns that a future quantum computer could open it: that is the classic key, and expected. `restored.db` is the whole store, unencrypted: copy it to the server over SSH and nowhere else.
3. **Stop the service**, on the server:

   ```sh
   docker compose --env-file .env -f deploy/compose.yaml stop service
   ```

4. **Put the file in place.** This writes it as the service's own user, and moves the store it replaces to a `replaced-…` folder beside it, so you can go back:

   ```sh
   docker compose --env-file .env -f deploy/compose.yaml run --rm --no-deps -T service sh -euc '
     cd /data
     cat > restored.partial
     old=replaced-$(date +%Y%m%dT%H%M%S)
     mkdir "$old"
     [ ! -e aiberfinance.db ] || mv aiberfinance.db* "$old"
     mv restored.partial aiberfinance.db
   ' < restored.db
   ```

5. **Start it**, and look at that month's Summary: it shows the totals of step 1.

   ```sh
   docker compose --env-file .env -f deploy/compose.yaml start service
   ```

   When the backup has an older schema version the service does not start, leaves the file as it is and its log says so (`logs service` in place of `start service`): deploy the commit it ran when it took the backup.
6. **Delete `restored.db`** from your computer and from the server. The `replaced-…` folder can stay until you are sure you do not want to go back.

On a new server, do step 4 before the service first starts, and `make containers-up` in place of step 5. Without containers, the file goes where `AIBERFINANCE_STORE` says, with the service stopped; move away the old one and any `-journal` file beside it.
