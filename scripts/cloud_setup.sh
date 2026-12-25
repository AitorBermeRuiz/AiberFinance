#!/bin/bash
# Installs what `make check` and the git hooks need on a Claude cloud machine (Ubuntu x86_64, as
# root). A cloud environment's setup script downloads and runs it; docs/agents/cloud.md says how.
# The versions come from the repository's own files, so there is no second place to bump them.
# A step that fails is reported and the rest go on: a non-zero exit would stop the session from
# starting.
set -o pipefail
gitleaks=8.30.1
gitleaks_sha256=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb

# Prints a file of the repository: the checkout's own when run inside one, so a branch that bumps a
# version gets that version, and main's when the machine has no clone yet.
checkout=$(git rev-parse --show-toplevel 2>/dev/null)
repo_file() {
  if [ -f "$checkout/web/.nvmrc" ]; then
    cat "$checkout/$1"
  else
    curl -fsSL "https://raw.githubusercontent.com/AitorBermeRuiz/AiberFinance/main/$1"
  fi
}

# Makes `name` run `target`, also where the machine has its own copy earlier in PATH.
use() {
  local name=$1 target=$2 found
  ln -sfn "$target" "/usr/local/bin/$name" && hash -r && found=$(command -v "$name") || return 1
  [ "$found" = "/usr/local/bin/$name" ] || ln -sfn "$target" "$found"
}

node_js() {
  local version
  version=$(repo_file web/.nvmrc) && rm -rf /opt/node && mkdir -p /opt/node &&
    curl -fsSL "https://nodejs.org/dist/v$version/node-v$version-linux-x64.tar.gz" |
    tar -xz -C /opt/node --strip-components 1 &&
    use node /opt/node/bin/node && use npm /opt/node/bin/npm && use npx /opt/node/bin/npx
}

uv_and_python() {
  local range
  range=$(repo_file service/pyproject.toml | sed -n 's/^required-version = "\(.*\)"/\1/p') &&
    [ -n "$range" ] &&
    python3 -m pip install --quiet --upgrade --break-system-packages --root-user-action=ignore \
      --target /opt/uv "uv$range" &&
    use uv /opt/uv/bin/uv &&
    uv python install "$(repo_file service/.python-version)"
}

# The pre-commit hook refuses to commit without it. The cloud's GitHub proxy can refuse files of
# other repositories: then Go builds it from its module registry.
secret_scanner() {
  local archive=/tmp/gitleaks.tar.gz
  curl -fsSL -o "$archive" "https://github.com/gitleaks/gitleaks/releases/download/v$gitleaks/gitleaks_${gitleaks}_linux_x64.tar.gz" &&
    echo "$gitleaks_sha256  $archive" | sha256sum --check --quiet &&
    tar -xz -C /usr/local/bin -f "$archive" gitleaks ||
    GOBIN=/usr/local/bin go install "github.com/zricethezav/gitleaks/v8@v$gitleaks"
}

# Needs cdn.playwright.dev among the environment's allowed domains.
browser() {
  local version
  version=$(repo_file web/package-lock.json |
    jq -er '.packages["node_modules/@playwright/test"].version') &&
    npx --yes "playwright@$version" install --with-deps chromium
}

code_index() {
  npm install --global --silent @colbymchenry/codegraph &&
    use codegraph /opt/node/bin/codegraph
}

# For the whole machine, so the hooks run from the first commit and not from the first `make check`.
git_hooks() {
  git config --system core.hooksPath .githooks
}

for step in node_js uv_and_python secret_scanner browser code_index git_hooks; do
  if $step; then echo "cloud_setup: $step ready"; else echo "cloud_setup: $step FAILED" >&2; fi
done
exit 0
