# Deploying

A push to main deploys itself. Once every job of `.github/workflows/ci.yml` but `bench` is green, or was skipped because the pull request's own run passed it, two more run:

- `changes` compares main with the last commit deployed. It goes on only when `service/`, `web/`, `deploy/` or `.dockerignore` changed since then, or when the last deploy failed. A change whose own run never deployed goes with the next one.
- `deploy` joins the private network as a temporary Tailscale node tagged `tag:ci`, and `scripts/ship_commit.py` sends the commit's files to the server over SSH. There, `deploy/on_server.sh` replaces the code, builds the images and starts them. The server fetches no code: only the images' base layers and packages come from the internet.

The job then asks the service for its commit through the web container, and fails when it is not the one just sent. GitHub emails whoever merged about a failed run, as long as their notification settings include Actions.

## When a deploy fails

The job says which step failed and nothing about the server, so that nothing about it is ever in GitHub's logs. The rest is in `deploy.log`, in the server's folder. If the images did not build, the app before it is still running. If they did, the new one may be running and broken.

To try again, for example after the server was off, re-run the failed job. Once main has moved on, the job refuses, and the newer commit's own run is the one that deploys.

## Rolling back

**Rolling back is a revert on main**: revert the pull request on GitHub and merge the revert. It deploys like any other change, even when the deploy it undoes had failed. Re-running an old run does not take the server back.

A revert brings back the code, not the data: the store stays as it is. The service refuses to start on a store of another schema version, so a change of `SCHEMA_VERSION`, and its revert too, also needs a store of the version it goes to.

## Setting it up

Until this is done, both jobs are skipped. The real names belong in the repository's secrets and the private notes, never in this repo.

1. **On the server**, create a user for deploys that can run Docker, and a folder it owns with the app's `.env` inside. The [settings](../README.md#run-the-demo) say what goes in it, and a new store needs one of them before the first deploy ([below](#the-first-start)). Being able to run Docker makes that user as powerful as root there. The server needs `bash`, `tar` and `flock`, and Docker Compose 2.24 or later.
2. **In the tailnet's policy**, let `tag:ci` reach that user and nothing else. The rules add up, so the default one that lets everything reach everything (`"src": ["*"]`) has to be narrowed to your own devices, as here. The first `ssh` rule keeps your own way in: once a server has a tag, the default one no longer covers it.

   ```json
   "tagOwners": { "tag:ci": ["autogroup:admin"], "tag:server": ["autogroup:admin"] },
   "grants": [
     { "src": ["autogroup:member"], "dst": ["*"], "ip": ["*"] },
     { "src": ["tag:ci"], "dst": ["tag:server"], "ip": ["tcp:22"] }
   ],
   "ssh": [
     { "action": "check", "src": ["autogroup:member"], "dst": ["tag:server"], "users": ["autogroup:nonroot"] },
     { "action": "accept", "src": ["tag:ci"], "dst": ["tag:server"], "users": ["<deploy user>"] }
   ]
   ```

   If the server also starts connections to other devices of yours, it needs a grant of its own: a tagged machine is no longer one of `autogroup:member`.
3. **On the server, after that**, give it the tag `tag:server` and turn on Tailscale SSH (`tailscale set --ssh`). Keep a session open until a new one gets in.

4. **In Tailscale's trust credentials**, add an OpenID Connect one for GitHub, with the `auth_keys` write scope and the tag `tag:ci`. Its subject is `repo:<owner>@<owner id>/<repo>@<repo id>:environment:production`, so only the deploy job can use it. `gh api repos/<owner>/<repo> --jq '.owner.id, .id'` prints both ids. A repository created before 15 July 2026 [has no ids in it](https://github.blog/changelog/2026-04-23-immutable-subject-claims-for-github-actions-oidc-tokens): `repo:<owner>/<repo>:environment:production`. Add the custom claim `ref` with the value `refs/heads/main`: any branch can name that environment, and in a private repo on GitHub's free plan nothing else limits it to main.
5. **On GitHub**, add these secrets to the repository (Settings, Secrets and variables, Actions). Those of an environment do not reach a job in a private repo on the free plan:

   | Secret | What it holds |
   |---|---|
   | `TS_OAUTH_CLIENT_ID` | The credential's client id |
   | `TS_AUDIENCE` | The credential's audience |
   | `DEPLOY_HOST` | The server's name in the tailnet |
   | `DEPLOY_USER` | The deploy user |
   | `DEPLOY_PATH` | The folder's absolute path |

6. **Switch it on** with the repository variable `DEPLOY_ENABLED` set to `true` (Settings, Secrets and variables, Actions, Variables). The next push to main deploys, whatever it changes.

### The first start

The first deploy creates the store, and only then does the service read the start-up data: your accounts, cards and categories. **Put `AIBERFINANCE_STARTUP_DATA` in `.env` before switching the deploy on.** It is the absolute path of the SQL file on the server, which every user there must be able to read. Without it the store has no accounts, and the only way to add them is to delete it and start again.

Once the app shows your accounts, take the line out of `.env`, apply it as [below](#by-hand-on-the-server) and only then delete the file: the containers do not start when the file they were given is gone.

### Publish the web

The web listens on the server's loopback only. Tailscale Serve publishes it inside the tailnet, over HTTPS, which installing the app and its reminders need.

1. In Tailscale's admin console, on the DNS page, turn on MagicDNS and [HTTPS certificates](https://tailscale.com/docs/how-to/set-up-https-certificates). The names of the server and the tailnet go to a public register of certificates, so choose first a server name that says nothing: changing it later means installing the app again on every device.
2. On the server, with the port of `AIBERFINANCE_WEB_PORT` if `.env` sets one:

   ```sh
   sudo tailscale serve --bg 8080
   ```

   It keeps running after a restart, and `tailscale serve status` prints the address. Never use `tailscale funnel`: it publishes to the whole internet, and the app has no login.
3. Open that address on a device of yours: the app loads, and `/api/deploy` answers the commit deployed.

## By hand on the server

The deploy sends only what the app runs on, so there is no `Makefile` on the server. After changing `.env`, run this in its folder:

```sh
docker compose -p aiberfinance --env-file .env -f deploy/compose.yaml up --detach --wait
```

It starts again what the change affects, from the images already built. With `stop` in place of `up --detach --wait` it stops the app, and the store stays.
