# Working in a Claude cloud session

A cloud session runs on a fresh Ubuntu machine that holds a clone of this repo and nothing else from the owner's Mac. `CLAUDE_CODE_REMOTE` is `true` there.

## What differs from the Mac

- **No private data.** `.scratch/`, `design/` and `.env` are not there, and they stay on the Mac. So `hitos.md` is missing: take the state from the ticket, the comments on issue #3 and the merged PRs. A task that needs a real sample, `make private-check` or a private note belongs in a session on the Mac: say so and stop.
- **The guard against real values is off.** The hooks compare what you write with the private samples, and with no samples they pass everything. Use only made-up data, and take a value the owner pastes in the chat as real: it goes in no file, commit, issue or PR.
- **`gh issue` and `gh pr` fail**, because GitHub's GraphQL is blocked there. Use the session's built-in GitHub tools, or the REST form: `gh api repos/AitorBermeRuiz/AiberFinance/issues/<n>` (add `/comments`, `/sub_issues` or `/dependencies/blocked_by`), `gh api repos/AitorBermeRuiz/AiberFinance/pulls`. The spec: `gh api repos/AitorBermeRuiz/AiberFinance/issues/3 --jq .body > <temp file>`.
- **`git push` takes minutes.** The pre-push hook runs `make check`: give the push, and `make check` itself, a timeout of 15 minutes. A tag or a branch deletion is refused; the owner does those.
- **Something is not installed.** `node --version`, `uv --version` and `gitleaks version` say what the setup left. To repeat it, also after a branch changes one of those versions: `bash scripts/cloud_setup.sh` from the repo, which then reads the branch's own files.

## Setting up the environment

The owner does this once at [claude.ai/code](https://claude.ai/code), in the environment selector, **New environment**:

- **Network access**: Limited, with **Allow package managers** checked and `cdn.playwright.dev` in **Allowed domains** (the end-to-end tests' browser comes from there).
- **Environment variables**: `BASH_DEFAULT_TIMEOUT_MS=900000` and `BASH_MAX_TIMEOUT_MS=1800000`, so `make check` is not cut at two minutes.
- **Setup script**, which can also write the owner's own instructions to `~/.claude/CLAUDE.md`:

  ```bash
  #!/bin/bash
  (cd /home/user/AiberFinance && bash scripts/cloud_setup.sh)
  exit 0  # without the clone the line above fails, and that would stop the session from starting
  ```

  It runs the clone's own copy: the repo is private, so downloading the script with `curl` gets a 404.

No secret goes in the environment: the checks need none, and whoever uses it can read its variables. The result is cached for about two days, so a new version in the repo reaches the sessions after that, or at once when the setup script is edited.

Plugins and skills come from the owner's claude.ai account, not from the Mac.
