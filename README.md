<a id="top"></a>

<div align="center">

<img width="100%" alt="AiberFinance. A card payment slides into the logo, a pig's snout, and comes out filed under its category. Your expenses log themselves." src="docs/assets/banner-en.svg" />

<p><strong>A self-hosted record of your money that fills itself in from your bank's own notices.</strong><br/>
Pay with your card, and the expense is waiting in your inbox with a category proposed. You just confirm.</p>

<p>
<a href="https://github.com/AitorBermeRuiz/AiberFinance/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/AitorBermeRuiz/AiberFinance/ci.yml?branch=main&style=for-the-badge&labelColor=141715&color=d0ed91&label=CI" alt="CI"></a>
<img src="https://img.shields.io/badge/Python-3.13-81a58f?style=for-the-badge&labelColor=141715" alt="Python 3.13">
<img src="https://img.shields.io/badge/React-19-81a58f?style=for-the-badge&labelColor=141715" alt="React 19">
<img src="https://img.shields.io/badge/SQLite-81a58f?style=for-the-badge&labelColor=141715" alt="SQLite">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-all_rights_reserved-b0bcaf?style=for-the-badge&labelColor=141715" alt="License: all rights reserved"></a>
</p>

<p>
<a href="#features"><strong>Features</strong></a> &bull;
<a href="#how-it-works"><strong>How it works</strong></a> &bull;
<a href="#run-the-demo"><strong>Run the demo</strong></a> &bull;
<a href="#privacy"><strong>Privacy</strong></a> &bull;
<a href="#status"><strong>Status</strong></a>
</p>

<p><strong>English</strong> &bull; <a href="README.es.md">Español</a></p>

</div>

---

Writing down every expense by hand gets old, and the apps that do it for you ask for the keys to your bank. AiberFinance reads the notices your bank already sends you, so nobody gets access to your accounts. At the end of the month it checks its records against the bank's statement and tells you whether they square.

https://github.com/user-attachments/assets/58ee3e95-cc35-4516-a99d-46bac3b93cdf

<p align="center"><em>AiberFinance in two and a half minutes. The video is in Spanish; every name and amount in it is made up.</em></p>

## Features

- **Expenses that write themselves down.** A card payment's notice becomes a movement with its merchant, amount and date. Cash takes a few taps.
- **A category, and the reason for it.** Your own rules file an expense at once. Otherwise it proposes what you chose last time at that merchant, or what an optional AI suggests, and you have the last word.
- **An inbox made for the phone.** Swipe right to confirm, left to change the category.
- **Shared expenses that add up.** Link the money a friend sends you to the dinner it pays back, or split it between several expenses, and your spending shows only your share.
- **A budget with caps.** Each category has its monthly cap, and recurring payments still to come are shown apart.
- **Months that square.** Upload the bank's statement: each line joins its movement, the missing ones are created, and the app lists whatever does not match.
- **A way back.** Recent changes are listed, each with its own undo.
- **An app that opens offline.** Install it on the iPhone or the Mac: with no connection it shows the last data it saw, and to change something you need to be back online.
- **Few reminders.** At 8:00 and 18:00, if something waits in the inbox, each device that wants them says how many things, and nothing else. On the last day of the month, if money is left over, one more says how much.

It also follows a rented flat apart from your personal spending: rent collected, bills paid, result and return.

<table>
<tr>
<td width="50%"><img alt="The summary screen: the month's expenses, income and difference" src="docs/assets/summary.png" /></td>
<td width="50%"><img alt="The inbox: pending expenses, each with a proposed category and its reason" src="docs/assets/inbox.png" /></td>
</tr>
<tr>
<td align="center"><sub><strong>Understand.</strong> The month at a glance (<em>Resumen</em>)</sub></td>
<td align="center"><sub><strong>Confirm.</strong> Every proposal says why (<em>Bandeja</em>)</sub></td>
</tr>
<tr>
<td width="50%"><img alt="The budget: a bar per category against its monthly cap, red when it goes over" src="docs/assets/budget.png" /></td>
<td width="50%"><img alt="The reconciliation: the checks of each account for November, with the main account squared" src="docs/assets/reconciliation.png" /></td>
</tr>
<tr>
<td align="center"><sub><strong>Keep to it.</strong> A cap for every category (<em>Presupuesto</em>)</sub></td>
<td align="center"><sub><strong>Square it.</strong> Records against the statement (<em>Cuadre</em>)</sub></td>
</tr>
</table>

<div align="center"><sub>The real app on its demo store: every name and amount is made up. The interface is in Spanish.</sub></div>

## How it works

<img align="right" width="230" alt="The inbox on an iPhone, showing one expense at a time" src="docs/assets/inbox-phone.png" />

1. **Your bank notifies you.** An iOS Shortcut, or a workflow that receives the bank's alert emails, passes the notice on untouched.
2. **The service reads it** and stores a pending movement with a proposed category.
3. **You confirm it** in the inbox, or change it. A rule can do it for you from then on.
4. **At the end of the month** you upload the statement you download from the bank, and the month is checked against it.

| Term | Meaning |
|---|---|
| **Movement** | Money in or out: an expense, an income, a transfer or a refund. |
| **Pending** | Filed by a proposal that you have not confirmed yet. |
| **Rule** | Your order to file every match on its own. |
| **Statement line** | A row of the bank's file. It joins the movement it belongs to. |
| **Squared** | No line missing, and every line and movement matched. |

<br clear="right"/>

```mermaid
flowchart LR
  notice["Bank notice"] --> flow["iOS Shortcut or alert email<br/>+ private workflows"]
  flow --> service["Service<br/>FastAPI"]
  statement["Bank statement"] --> web["Web app<br/>React"]
  cash["Cash, by hand"] --> web
  web <--> service
  service <--> store[("SQLite")]
  service -. optional .-> ai["External AI"]
```

The service is the only owner of the data, a single SQLite file. The part that receives the notices from the phone lives in a separate private repository; [the contract between both](docs/workflows-contract.md) is public.

### What it reads

| Source | Support |
|---|---|
| Openbank notices | Card payments, transfers, Bizum and advance notices of direct debits |
| CaixaBank alert emails | Transfers made |
| Openbank and CaixaBank statements | Built in |
| Another bank's statement (CSV, Excel or HTML table) | The AI proposes how to read the columns, you approve a preview, and from then on the code reads that bank's files by itself |

## Run the demo

For the author, and for anyone with written permission (see [License](#license)). It needs [uv](https://docs.astral.sh/uv/), `make` and the Node version in [`web/.nvmrc`](web/.nvmrc). From the repo root:

```sh
make dev
```

Open <http://localhost:5173>. It starts the service and the web on about three years of made-up movements, generated anew on every start, with a made-up AI that needs no key, unless `.env` sets up the real one (see Settings below). <kbd>Ctrl</kbd>+<kbd>C</kbd> stops both.

To see an expense arrive, send it a made-up notice from another terminal and look in the inbox (*Bandeja*):

```sh
export AIBERFINANCE_CAPTURE_TOKEN=dev-token
curl -X POST http://127.0.0.1:8000/api/capture/notices \
  -H "X-Api-Token: $AIBERFINANCE_CAPTURE_TOKEN" -H 'Content-Type: application/json' \
  -d '{"source": "openbank", "raw_text": "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en SUPERMERCADO EJEMPLO ES."}'
```

The API's operations are listed at <http://127.0.0.1:8000/docs>.

<details>
<summary><b>Settings</b></summary>

| Variable | What it sets |
|---|---|
| `AIBERFINANCE_CAPTURE_TOKEN` | The token a notice must carry. The service does not start without it. |
| `AIBERFINANCE_STORE` | Path of the SQLite file. `aiberfinance.db` by default. |
| `AIBERFINANCE_STARTUP_DATA` | SQL file with the accounts, cards and categories a new store starts with. |
| `AIBERFINANCE_OWNER_NAME` | Your name as the banks write it, to tell your own transfers from expenses. |
| `AIBERFINANCE_AI_PROVIDER` | The external AI: `anthropic` today. Without it, no AI is used. |
| `AIBERFINANCE_AI_MODEL` | The model. Required with a provider. |
| `AIBERFINANCE_ANTHROPIC_API_KEY` | The provider's key. |
| `AIBERFINANCE_BACKUP_PUBLIC_KEY` | The public key that encrypts the nightly [backups](docs/backups.md). Without it, none are taken. |
| `AIBERFINANCE_BACKUP_FOLDER` | The folder they are left in. `backups` by default. |
| `AIBERFINANCE_PUSH_PRIVATE_KEY` | The key that turns the [reminders](docs/reminders.md) on. Without it, none are sent. |
| `AIBERFINANCE_PUSH_CONTACT` | Your email address, which the push services ask for. Required with that key. |
| `AIBERFINANCE_API` | Where the web looks for the service. `http://127.0.0.1:8000` by default. The containers do not use it. |
| `AIBERFINANCE_WEB_PORT` | The containers' port on the machine. `8080` by default. |

To use the real AI, keep its settings in `.env` at the repo root, which git ignores:

```sh
# .env
AIBERFINANCE_AI_PROVIDER=anthropic
AIBERFINANCE_AI_MODEL=claude-opus-5-5
AIBERFINANCE_ANTHROPIC_API_KEY=<your key>
```

</details>

## Run it in containers

This is how it runs on a server. It needs Docker 25 with Compose 2.24.4, or later, and `make`. To try it on a made-up store:

```sh
make containers-demo
```

It builds the images of the service and the web, starts them and prints the address, <http://127.0.0.1:8081>. `make containers-demo-down` stops them and deletes that store.

With your own data, write the settings in `.env` at the repo root: at least `AIBERFINANCE_CAPTURE_TOKEN` and, for the first start, `AIBERFINANCE_STARTUP_DATA`, because a new store has no accounts without it and does not take it later. Then run:

```sh
make containers-up
```

The app is then at <http://127.0.0.1:8080>, and only from that machine: publishing it inside your private network is up to a proxy of yours. The service publishes no port. The same command again rebuilds the images and restarts the app, and `make containers-down` stops it. Both keep the store, which lives in the Docker volume `aiberfinance_store`. [The development guide](docs/development.md#the-containers) has the details.

## Privacy

| Data | Where it goes |
|---|---|
| Your movements, accounts and statements' lines | One SQLite file on your own server, and on each device you open the app on, an unencrypted copy of what its screens last showed, to open offline |
| Your bank password | Nowhere: the app never asks for it and never connects to the bank |
| What the AI sees, if you turn it on | An expense's or incoming payment's texts (with the contact's name, if there is one), amount, date and time, your expense categories, and the recent expenses a payment might refund. From an unknown statement, its first rows. Long numbers, such as a card's or an account's, are masked before anything leaves. |
| A reminder, if you turn them on | Through the push service of the device's browser (Apple's, Google's, Mozilla's or Microsoft's), with your contact address. What it says travels encrypted: the number of things waiting or, at the end of the month, the surplus and the payments it counted. |

The app has no login of its own: it is meant to be reached only over a private network.

## Status

Built in six milestones. The first five are done: capture, classification, statements, budget and the flat. The sixth, still in progress, brings [deployment, backups, reminders and the installable app](https://github.com/AitorBermeRuiz/AiberFinance/issues). It already runs [in containers](#run-it-in-containers).

## Development

```sh
make check
```

runs every linter, type checker and test, end to end included. [The development guide](docs/development.md) explains each part, the git hooks and how to take these screenshots again. The design decisions are in [`docs/adr/`](docs/adr) and the domain's vocabulary in [`GLOSSARY.md`](GLOSSARY.md), both in Spanish.

## License

All rights reserved. The code is public to be read, not to be used: running, copying or reusing it needs the author's written permission. See [`LICENSE`](LICENSE).

<div align="center">
<br/>
<img src="web/public/logo.svg" width="48" alt="AiberFinance logo" />
<br/>
<sub>Your expenses log themselves · <a href="#top">back to top ↑</a></sub>
</div>
