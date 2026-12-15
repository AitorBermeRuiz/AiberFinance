# Contract with the workflows repo

What joins this repo to the private workflows repo (ADR 0010). The workflow engine is the only public door: it receives the iOS Shortcut calls and forwards them to the service. A change to this contract lands here first, then in the workflows repo; nothing checks it across the two.

Server details (host names, webhook paths, network layout) are not written here: they live in `.env` and the private notes.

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
