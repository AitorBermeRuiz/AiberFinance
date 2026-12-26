# Contract with the workflows repo

What joins this repo to the private workflows repo (ADR 0010). The workflow engine is the only public door: it receives the iOS Shortcut calls and forwards them to the service. A change to this contract lands here first, then in the workflows repo; nothing checks it across the two.

Server details (host names, webhook paths, folders) are not written here: they live in `.env` and the private notes.

## Reach the service

The service publishes no port. The workflow engine's container joins the Docker network `aiberfinance`, which this repo's compose creates and the engine's own compose declares as `external`, and calls the service there by name: `http://aiberfinance-service:8000`, followed by each operation's path.

## Capture a notice

`POST /api/capture/notices`

The raw text of one bank notice, exactly as it arrived. The service reads it; the caller never parses anything.

Openbank's notices arrive as text. CaixaBank's arrive as alert emails: the workflow sends the email's HTML body as `raw_text`, without taking anything out of it, and the service reads the movement from it. Today it reads CaixaBank's alert of a transfer made; any other email answers `ignored`. The workflow forwards only the emails CaixaBank itself sends, checked by their sender: the service reads the alert where it opens the email, but it cannot tell an alert quoted in a reply or a forward from a real one.

### Header

| Header | Value |
|---|---|
| `X-Api-Token` | The capture token, the service's `AIBERFINANCE_CAPTURE_TOKEN`. Kept in `.env` on both sides, never committed. |

Without the right token the service answers `401` and stores nothing, before reading the body.

### Body (JSON)

| Field | Type | Required | Meaning |
|---|---|---|---|
| `source` | `"openbank"` or `"caixabank"` | yes | The bank that sent the notice. |
| `raw_text` | string, 1 to 100000 characters | yes | The notice text, untouched; for a CaixaBank email, its HTML body. |
| `received_at` | ISO 8601 date and time | no | When the notice arrived. Without a zone it is read as Madrid time. When missing, the service uses its own clock. |

A body that does not fit, or carries unknown fields, is refused with `422` and stores nothing.

Example, made-up:

```json
{
  "source": "openbank",
  "raw_text": "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en SUPERMERCADO EJEMPLO ES.",
  "received_at": "2026-11-03T13:45:20+01:00"
}
```

### Answers

`200` with one of:

| `status` | Meaning |
|---|---|
| `created` | The notice became a movement; `movement_id` is its id. |
| `advance_notice` | The advance notice of a direct debit: kept, with its issuer, amount and announced day, to match what is expected. No movement. |
| `duplicate` | It reads to the same data as a notice that entered less than a minute before: the iOS Shortcut fired it twice. Nothing was stored. After that minute, the same notice is a second movement. |
| `ignored` | Not a movement (the advance notice of a card settlement among them), or not one the service reads yet. Nothing was stored. |

```json
{ "status": "created", "movement_id": 1 }
```

Errors are `{"detail": "<one sentence in Spanish>"}`: `401` for the token, `422` for the body.

## Capture a cash expense

`POST /api/capture/cash`

One cash expense from the iOS Shortcut, typed while paying. The service stores it as a pending expense in the cash account, dated now on its own clock, and proposes its category from the memo.

### Header

The same `X-Api-Token` as for a notice. Without the right token the service answers `401` and stores nothing, before reading the body.

### Body (JSON)

| Field | Type | Required | Meaning |
|---|---|---|---|
| `amount_cents` | integer above 0 | yes | What was paid, in cents: 3,70 € is `370`. The caller turns the typed euros into cents. |
| `memo` | string, up to 500 characters | no | What it was for. Trimmed before it is stored, like every text. |

A body that does not fit, or carries unknown fields, is refused with `422` and stores nothing.

Example, made-up:

```json
{ "amount_cents": 350, "memo": "Café" }
```

### Answers

`200` with `{"status": "created", "movement_id": <id>}`, as for a notice. Errors as for a notice.

## Confirm a backup

`POST /api/backups/confirm`

Every night at 03:00, Madrid time, the service leaves an encrypted backup in a folder ([Backups](backups.md)). The workflow engine takes it outside the server and, only once it knows that the copy there is good, confirms it.

### The backup folder

The host folder that `AIBERFINANCE_BACKUP_FOLDER` names in this repo's `.env`, mounted **read-only** in the workflow engine's container: only the service writes to it and deletes from it. It keeps the last 7 backups, each one a file `aiberfinance-<UTC date and time>.db.age`, such as `aiberfinance-20261106T020000Z.db.age`. The names sort by age and a file appears whole or not at all; one with any other name, or that starts with a dot, is not a backup.

### What the workflow does

1. Takes the newest backup in the folder, some minutes after 03:00.
2. Uploads it as it is, encrypted.
3. Downloads it back and compares its SHA-256 with that of the file in the folder.
4. Confirms it with that digest, only when they are equal.

How many are kept outside the server is up to the workflow.

### Header

None: this operation is not part of the capture door and takes no token. Only what is inside the container network, or the owner's private one, reaches it, so no public webhook may forward to it.

### Body (JSON)

| Field | Type | Required | Meaning |
|---|---|---|---|
| `sha256` | string, 64 lowercase hexadecimal characters | yes | The SHA-256 of the encrypted file. |

Example, made-up:

```json
{ "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08" }
```

### Answers

`200` with the file it confirmed:

```json
{ "backup": "aiberfinance-20261106T020000Z.db.age" }
```

Confirming one again changes nothing, so a call that got no answer can be repeated.

Errors are `{"detail": "<one sentence in Spanish>"}`: `409`, and nothing is confirmed, when no backup in the folder has that digest, when its name is dated over a day ahead (a wrong clock took it) or when the service has its backups off; `422` for the body.

When the newest confirmed backup was taken two days ago or more, the Inbox shows «Copia sin hacer» until a newer one is confirmed.
