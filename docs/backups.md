# Backups

Every night at 03:00, Madrid time, the service takes a backup of the store and leaves it encrypted in a folder. This page says how to turn that on, how to take one by hand and how to open one.

## What the service does

1. It asks SQLite for a consistent copy of the store. The copy stays in memory: it is never on the disk without encryption.
2. It verifies the copy: SQLite's integrity check, the schema version, and the expenses and income of every month, equal to the store's.
3. It encrypts it with the public key, in the [age](https://age-encryption.org) format, and writes it to the folder as `aiberfinance-<UTC date and time>.db.age`. The file appears whole or not at all.
4. It deletes the oldest ones until 7 are left. If it cannot, the log says so and the new one stays. A backup taken by hand counts as one of the 7.

A backup holds only the SQLite file: no secret, and no original statement, as the store has neither.

When it cannot take one, nothing is left in the folder, the earlier backups stay, and the log says `The nightly backup failed` and why. The next night tries again. If the service is down at 03:00, that night has no backup.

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

## Open one

On the computer that has the private key:

```sh
age -d -i ~/aiberfinance-backup.key -o restored.db aiberfinance-20261106T020000Z.db.age
```

age warns that a future quantum computer could open it: that is the classic key, and expected.

`restored.db` is the whole store, unencrypted: delete it when you finish. At start-up the service says when a store comes from an older schema version, and refuses it without touching it.
