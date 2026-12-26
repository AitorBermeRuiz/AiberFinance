## What you get

<!-- Two or three sentences on what the owner can now do or no longer suffers, then "Closes #n". -->

## Evidence

<!--
A change on a screen: one heading and one table like this per screen it changes, numbers drawn on
the pictures over what is new, and a list that says what each number is. Something new has only an After.
Anything else: delete the table and show a command and what it printed, before and after.

Take the pictures from the running app on the demo store (made-up data only), Before on main and
After on this branch, with the same data and size, cropped to what changed. Look at each one.

They go on the branch `pr-evidence`, which is never merged. From the repo root:
  git fetch origin pr-evidence && git worktree add -B pr-evidence <temp folder> origin/pr-evidence
  copy them into <temp folder>/<this branch's name>/, commit, git push origin pr-evidence, git worktree remove <temp folder>
Then check that they show in the pull request.
-->

### <Screen, and what is open in it>

| Before | After |
| --- | --- |
| ![What Before shows](https://github.com/AitorBermeRuiz/AiberFinance/blob/pr-evidence/BRANCH/before.png?raw=true) | ![What After shows](https://github.com/AitorBermeRuiz/AiberFinance/blob/pr-evidence/BRANCH/after.png?raw=true) |

- **1** <What it is, and what it was before.>

## Try it yourself

<!-- The steps from `make verify-up` to the change. Delete this section when there is nothing to open. -->

## Checked, and not

- **Checked:** <the checks that passed, and what was seen in the running app>
- **Not checked:** <what could not be seen, and why>
