# Working in parallel worktrees

An orchestrating agent may hand tickets to agents that each work in a git worktree of their own (`.claude/worktrees/<name>/`). This is what each of them needs; a brief points here instead of repeating it.

- **Tests take turns by themselves.** The end-to-end suite's ports are fixed (8010 and 4180), so `make e2e`, and `make check` through it, wait for a lock in the git folder every worktree shares. Run them as they are: a `make` you wrap in `lockf` on the same lock file waits forever.
- **The verify app's ports are fixed too** (8020 and 5190). `make verify-up` refuses a taken port; in a second worktree, set `VERIFY_SERVICE_PORT` and `VERIFY_WEB_PORT` on every verify target.
- **Temp files carry the ticket number** (`pr-body-78.md`, `spec-78.md`): the agents of one session share its temp folder, and a shared name once put one PR's body on another.
- **Private notes are read from the main checkout.** `.scratch/` and `design/` are git-ignored, so a worktree has none: read them by absolute path from the main checkout, the first path `git worktree list` prints. The CodeGraph index (`.codegraph/`) is built by the post-checkout hook when the worktree is created.
- **Git config is shared.** `make hooks` in any worktree enables the hooks and `rerere` in all of them.
- **The orchestrator publishes.** An agent in a worktree commits locally and writes its PR body to `pr-body-<ticket>.md`; the orchestrator pushes, opens the PR as a draft, marks it ready when it is finished and merges. The owner's machine may refuse a push or a PR from a subagent.
- **A stacked branch catches up with `make merge-main`.** It merges `origin/main`, generates the API types again, records the schema hash again when both sides changed the schema, runs `make fix` and commits. It lists any other conflict for you to resolve; then `git add` those files and run it again.
