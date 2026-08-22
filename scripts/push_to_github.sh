#!/usr/bin/env bash
# =============================================================================
# push_to_github.sh — push the whole House Price Predictor project to GitHub
# =============================================================================
#
# SAFE, IDEMPOTENT, ONE-COMMAND GIT PUSH FOR THIS PROJECT.
#
#   - Auto-initialises the repository (branch = main) if needed
#   - Stages exactly what the project .gitignore allows (venv/, node_modules/,
#     dist/, *.env, and *.log are excluded; deployment model artifacts included)
#   - Fail-safe checks BEFORE any push:
#       * refuses to commit .env files / secrets / private keys
#       * refuses files > 100 MB (GitHub hard limit)
#       * shows a summary + asks for confirmation (disable with -y)
#   - Supports three auth modes: HTTPS + token, HTTPS + GitHub CLI, SSH keys
#   - If the GitHub repo does not exist yet and `gh` is logged in, it creates
#     it for you (private by default) and pushes.
#   - --dry-run shows everything without touching the network.
#
# USAGE EXAMPLES
# -------------
#   bash scripts/push_to_github.sh -r <owner>/<repo>                # HTTPS, uses GITHUB_TOKEN or gh, else git prompt
#   bash scripts/push_to_github.sh -r <owner>/<repo> --auth ssh     # SSH key
#   bash scripts/push_to_github.sh -r <owner>/<repo> --auth gh      # GitHub CLI (creates repo if missing)
#   bash scripts/push_to_github.sh                                 # uses the existing 'origin' remote
#   bash scripts/push_to_github.sh -r me/cool-repo --dry-run -y     # preview only
#
# TOKEN
# -----
#   export GITHUB_TOKEN=ghp_xxxx        # or GH_TOKEN (fine-grained PAT with
#                                       #  "Contents: read/write" is enough)
#
# WINDOWS: run this script inside Git Bash (bundled with Git for Windows):
#          bash scripts/push_to_github.sh -r <owner>/<repo>
# =============================================================================

set -euo pipefail

# ------------------------------------------------------------------ defaults
BRANCH=""              # current branch by default; main for a new repository
MESSAGE="Update House Price Predictor deployment configuration"
AUTH="https"            # https | ssh | gh
VISIBILITY="private"    # used only when creating the repo via `gh`
REPO=""                 # <owner>/<repo>, full URL, or a local bare path (testing)
DRY_RUN=0
ASSUME_YES=0
FORCE=0

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$SCRIPT_DIR")"        # project root (parent of scripts/)

# ------------------------------------------------------------- tiny helpers
log()  { printf '\033[1;34m[push]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[warn]\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m[error]\033[0m %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
push_to_github.sh — push this project to GitHub (safe, idempotent)

USAGE EXAMPLES
  bash scripts/push_to_github.sh -r <owner>/<repo>                # HTTPS (GITHUB_TOKEN / gh / git prompt)
  bash scripts/push_to_github.sh -r <owner>/<repo> --auth ssh     # SSH key
  bash scripts/push_to_github.sh -r <owner>/<repo> --auth gh      # GitHub CLI (creates repo if missing)
  bash scripts/push_to_github.sh                                 # uses the existing 'origin' remote
  bash scripts/push_to_github.sh -r me/cool-repo --dry-run -y     # preview only, push nothing

OPTIONS
  -r, --repo REPO      GitHub "owner/repo", full https/ssh URL, or a local bare path
  -b, --branch NAME    target branch (default: current branch; main if new)
  -m, --message MSG    commit message
  -a, --auth MODE      https | ssh | gh (default: https)
      --public / --private   visibility if the repo is created via `gh` (default: private)
      --force           allow force-push with --force-with-lease (DANGEROUS)
      --dry-run         init + stage + summarise, push NOTHING
  -y, --yes             skip the confirmation prompt (CI / unattended)
  -h, --help            show this help

ENVIRONMENT
  GITHUB_TOKEN / GH_TOKEN   personal access token for HTTPS pushes
  GIT_AUTHOR_NAME/EMAIL     used only if git user.name/email is unset
EOF
}

confirm() { # confirm "question" -> 0 if yes
  [[ "$ASSUME_YES" -eq 1 ]] && return 0
  [[ -t 0 ]] || return 1
  local answer
  printf '\033[1;36m[push]\033[0m %s [y/N] ' "$1"
  read -r answer
  [[ "$answer" =~ ^[Yy] ]]
}

require_cmd() { command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"; }

human_size() { # bytes -> human readable (numfmt when available)
  local b="${1:-0}"
  if command -v numfmt >/dev/null 2>&1; then
    numfmt --to=iec "$b" 2>/dev/null || printf '%s B' "$b"
  else
    awk -v b="$b" 'BEGIN{
      split("B KB MB GB",u," "); i=1;
      while (b>1024 && i<4) { b/=1024; i++ }
      printf "%.1f %s", b, u[i]}'
  fi
}

# ------------------------------------------------------- parse CLI arguments
while [[ $# -gt 0 ]]; do
  case "$1" in
    -r|--repo)     [[ $# -ge 2 ]] || die "$1 requires a value"; REPO="$2"; shift 2 ;;
    -b|--branch)   [[ $# -ge 2 ]] || die "$1 requires a value"; BRANCH="$2"; shift 2 ;;
    -m|--message)  [[ $# -ge 2 ]] || die "$1 requires a value"; MESSAGE="$2"; shift 2 ;;
    -a|--auth)     [[ $# -ge 2 ]] || die "$1 requires a value"; AUTH="$2"; shift 2 ;;
    --public)      VISIBILITY="public"; shift ;;
    --private)     VISIBILITY="private"; shift ;;
    --force)       FORCE=1; shift ;;
    --dry-run)     DRY_RUN=1; shift ;;
    -y|--yes)      ASSUME_YES=1; shift ;;
    -h|--help)     usage; exit 0 ;;
    *) die "unknown option: $1 (see --help)" ;;
  esac
done

case "$AUTH" in https|ssh|gh) ;; *) die "--auth must be https, ssh or gh (got: $AUTH)" ;; esac

# ------------------------------------------------------------ locate project
cd "$ROOT"
log "project root: $ROOT"

require_cmd git
[[ -d .git ]] || { log "no repository yet — initialising git…"; git init -q; }

# Use the checked-out branch unless the caller explicitly passed --branch.
# A repository without a commit starts on main.
if [[ -z "$BRANCH" ]]; then
  BRANCH="$(git branch --show-current 2>/dev/null || true)"
  [[ -n "$BRANCH" ]] || BRANCH="main"
fi

# -------------------------------------------------------- ensure target branch
if ! git rev-parse --quiet --verify HEAD >/dev/null 2>&1; then
  # Unborn HEAD: point it at the requested/default branch.
  git symbolic-ref HEAD "refs/heads/${BRANCH}"
elif [[ "$(git branch --show-current)" != "$BRANCH" ]]; then
  git branch -M "$BRANCH"
fi

# -------------------------------------------------------- resolve the remote
SLUG=""            # GitHub "owner/repo" (empty for local test remotes)
REMOTE_IS_LOCAL=0
REMOTE_URL=""

resolve_remote() { # $1 = repo spec -> sets REMOTE_URL (+ SLUG / REMOTE_IS_LOCAL)
  local spec="$1"
  case "$spec" in
    # --- full URLs (uses glob patterns; regex is used for extraction) ------
    https://*|http://*|git@*|ssh://*)
      if [[ "$spec" =~ ^https?://github\.com/([^/]+)/([^/]+?)(\.git)?/?$ ]]; then
        SLUG="${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
      elif [[ "$spec" =~ ^git@github\.com:([^/]+)/([^/]+?)(\.git)?$ ]]; then
        SLUG="${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
      fi
      REMOTE_URL="$spec" ;;
    # --- anything else containing a slash: GitHub slug OR local path -------
    */*)
      # GitHub shorthand: <owner>/<repo>  (repo names may contain dots)
      if [[ "$spec" != *.git && "$spec" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
        SLUG="$spec"
        if [[ "$AUTH" == "ssh" ]]; then
          REMOTE_URL="git@github.com:${spec}.git"
        else
          REMOTE_URL="https://github.com/${spec}.git"   # gh / token / git credential helper
        fi
      else
        REMOTE_IS_LOCAL=1
        REMOTE_URL="$spec"
      fi ;;
    *)
      die "unrecognised repository spec: '$spec' (use <owner>/<repo>, an https/ssh URL, or a path)" ;;
  esac
}

if [[ -z "$REPO" ]]; then
  REPO="$(git remote get-url origin 2>/dev/null || true)"
  [[ -n "$REPO" ]] || die "no repository given and no 'origin' remote configured.
Run:  bash scripts/push_to_github.sh -r <your-github-username>/<repo-name>"
fi

resolve_remote "$REPO"

# ---------------------------------------------------------- auth / push URL
TOKEN="${GITHUB_TOKEN:-${GH_TOKEN:-}}"
CRED_HELPER=""

if [[ "$REMOTE_IS_LOCAL" -eq 1 ]]; then
  log "using LOCAL remote (testing): $REMOTE_URL"
elif [[ "$AUTH" == "https" ]]; then
  if [[ -n "$TOKEN" ]]; then
    CRED_HELPER="!f() { echo username=x-access-token; echo password=${TOKEN}; }; f"
    log "auth: HTTPS with GITHUB_TOKEN (kept out of git config)"
  elif command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    gh auth setup-git --hostname github.com >/dev/null 2>&1 || true
    log "auth: HTTPS via GitHub CLI credentials"
  else
    warn "no GITHUB_TOKEN and no authenticated 'gh' CLI — git will prompt for credentials"
  fi
elif [[ "$AUTH" == "ssh" && -n "$SLUG" ]]; then
  REMOTE_URL="git@github.com:${SLUG}.git"
  log "auth: SSH key (git@github.com:${SLUG}.git)"
else # gh
  command -v gh >/dev/null 2>&1 || die "--auth gh requires the GitHub CLI (https://cli.github.com)"
  gh auth status >/dev/null 2>&1 || die "gh is not authenticated — run: gh auth login"
  gh auth setup-git --hostname github.com >/dev/null 2>&1 || true
  log "auth: GitHub CLI"
fi

# --------------------------------------------------- configure the git remote
if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "$REMOTE_URL"
  log "added remote 'origin' -> $REMOTE_URL"
elif [[ "$(git remote get-url origin)" != "$REMOTE_URL" ]]; then
  git remote set-url origin "$REMOTE_URL"
  log "updated remote 'origin' -> $REMOTE_URL"
fi

# ---------------------------------------------------- identity (user.name…)
if [[ -z "$(git config user.name)" || -z "$(git config user.email)" ]]; then
  GIT_NAME="${GIT_AUTHOR_NAME:-}"
  GIT_EMAIL="${GIT_AUTHOR_EMAIL:-}"
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    gh_user="$(gh api user --jq .login 2>/dev/null || true)"
    [[ -z "$GIT_NAME" && -n "$gh_user" ]] && GIT_NAME="$gh_user"
    [[ -z "$GIT_EMAIL" ]] && GIT_EMAIL="${gh_user:-noreply}@users.noreply.github.com"
  fi
  if [[ -t 0 && (-z "$GIT_NAME" || -z "$GIT_EMAIL") ]]; then
    [[ -z "$GIT_NAME" ]] && { printf 'git user.name is unset → '; read -r GIT_NAME; }
    [[ -z "$GIT_EMAIL" ]] && { printf 'git user.email is unset → '; read -r GIT_EMAIL; }
  fi
  [[ -n "$GIT_NAME" ]] || die "git user.name is not configured — run: git config --global user.name \"Your Name\""
  [[ -n "$GIT_EMAIL" ]] || die "git user.email is not configured — run: git config --global user.email \"you@example.com\""
  git config user.name "$GIT_NAME"
  git config user.email "$GIT_EMAIL"
  log "git identity set locally: $GIT_NAME <$GIT_EMAIL>"
fi

# --------------------------------------------------------------- stage files
git add -A
STAGED="$(git diff --cached --name-only)"

# ------------------------------------------- FAIL-SAFE #1: forbidden paths
# Real .env files must never be committed; .env.example templates ARE allowed.
FOUND_FORBIDDEN="$(printf '%s\n' "$STAGED" \
  | grep -E '(^|/)(\.env|\.env\.[a-z]+)$' \
  | grep -vE '\.env\.example$' || true)"
if [[ -n "$FOUND_FORBIDDEN" ]]; then
  die "REFUSING TO PUSH — real .env files must never be committed:
$(echo "$FOUND_FORBIDDEN" | sed 's/^/    /')
Remove them from tracking (git rm --cached …) or delete them, then retry.
(.env.example is allowed and is a templated, secrets-free file.)"
fi
for pattern in '(^|/)node_modules/' '(^|/)venv/' '(^|/)\.venv/' '(^|/)dist/'; do
  HITS="$(printf '%s\n' "$STAGED" | grep -E "$pattern" || true)"
  [[ -n "$HITS" ]] && die "REFUSING TO PUSH — paths ignored by .gitignore got staged:
$(echo "$HITS" | sed 's/^/    /')
(likely added with 'git add -f' — undo with: git rm --cached -r <path>)"
done

# ------------------------------------------- FAIL-SAFE #2: secrets in files
SECRET_PATTERNS=(
  'gh[pous]_[A-Za-z0-9]{20,}'
  'github_pat_[A-Za-z0-9_]{20,}'
  'AKIA[0-9A-Z]{16}'
  '-----BEGIN CERTIFICATE-----[^-]*-----END CERTIFICATE-----'
  'x-access-token:[A-Za-z0-9_]+@'
)
SCAN_TARGETS="$(printf '%s\n' "$STAGED" | grep -vE '\.(pkl|png|jpe?g|gif|ico|woff2?)$' | grep -v '^scripts/push_to_github\.sh$' || true)"
if [[ -n "$SCAN_TARGETS" ]]; then
  LEAKS="$(grep -aIl -E "$(IFS='|'; echo "${SECRET_PATTERNS[*]}")" $SCAN_TARGETS 2>/dev/null | head -5 || true)"
  if [[ -n "$LEAKS" ]]; then
    die "REFUSING TO PUSH — possible secrets detected in:
$(echo "$LEAKS" | sed 's/^/    /')
Replace the credentials with environment variables or remove them before pushing."
  fi
fi

# ------------------------------------------- FAIL-SAFE #3: file-size limits
BIG="$(git ls-files -z | xargs -0 -r du -b 2>/dev/null | awk '$1 > 104857600 {print $1"  "$2}' || true)"
if [[ -n "$BIG" ]]; then
  die "REFUSING TO PUSH — files over GitHub's 100 MB hard limit:
$(echo "$BIG" | sed 's/^/    /')
Compress or remove them (or use Git LFS: https://git-lfs.com)."
fi

# ------------------------------------------------------------- staged summary
COUNT="$(printf '%s\n' "$STAGED" | grep -c . || true)"
SIZE="$(git ls-files -z | xargs -0 -r du -cb 2>/dev/null | awk 'END{print $1}')"
log "staged files: ${COUNT:-0}  ·  total size: $(human_size "${SIZE:-0}")"
if [[ "${COUNT:-0}" -eq 0 ]]; then
  log "nothing new to commit — repository is already up to date."
fi

# --------------------------------------------------------------- the commit
if ! git diff --cached --quiet; then
  git commit -q -m "$MESSAGE"
  log "commit created: $(git log -1 --format='%h  %s')"
fi

# ---------------------------------------------------------------- dry run?
DEST="$REMOTE_URL"
[[ "$REMOTE_IS_LOCAL" -eq 1 ]] || DEST="github.com/${SLUG:-$REPO} (${AUTH})"
log "about to push ${COUNT:-0} file(s) ($(human_size "${SIZE:-0}")) -> $DEST [branch: $BRANCH]"

if [[ "$DRY_RUN" -eq 1 ]]; then
  log "DRY RUN — nothing was pushed."
  log "$ git push -u origin HEAD:refs/heads/${BRANCH}${FORCE:+ --force-with-lease}"
  exit 0
fi

confirm "Push ${COUNT:-0} file(s) to $DEST, branch '$BRANCH'?" || {
  log "aborted by user — nothing pushed."
  exit 1
}

# --------------------------------------------------------------- the push
push_cmd=(git push -u origin "HEAD:refs/heads/${BRANCH}")
[[ "$FORCE" -eq 1 ]] && push_cmd+=(--force-with-lease)

set +e
if [[ -n "$CRED_HELPER" ]]; then
  git -c credential.helper="$CRED_HELPER" "${push_cmd[@]}" 2>&1 | sed 's/^/    /'
else
  "${push_cmd[@]}" 2>&1 | sed 's/^/    /'
fi
PUSH_STATUS=${PIPESTATUS[0]}
set -e

if [[ "$PUSH_STATUS" -ne 0 && "$REMOTE_IS_LOCAL" -eq 0 && -z "$SLUG" ]]; then
  die "push failed. Check the repository URL and your credentials. (see errors above)"
fi

# --------- repo does not exist yet? offer to create it via the GitHub CLI
if [[ "$PUSH_STATUS" -ne 0 && "$REMOTE_IS_LOCAL" -eq 0 && -n "$SLUG" && "$AUTH" != "ssh" ]]; then
  if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    warn "push failed — the repository '$SLUG' probably does not exist yet."
    if confirm "Create $SLUG on GitHub ($VISIBILITY) and push?"; then
      gh repo create "$SLUG" --source=. --remote=origin --push --"$VISIBILITY"
      PUSH_STATUS=0
    fi
  else
    die "push to '$SLUG' failed. Either the repository does not exist yet, or the credentials were rejected.
  · create the repo:   https://github.com/new  (then re-run this script), or
  · fix auth:          export GITHUB_TOKEN=<pat>   /   gh auth login   /   --auth ssh
  · or let gh do both: gh auth login && gh repo create $SLUG --source=. --push"
  fi
fi

[[ "$PUSH_STATUS" -ne 0 ]] && die "push failed — see the errors above."

# ------------------------------------------------------------------- success
SHA="$(git rev-parse --short HEAD)"
log "PUSHED ✓  $SHA  $BRANCH"
if [[ -n "$SLUG" ]]; then
  log "view on GitHub: https://github.com/$SLUG"
else
  log "view locally:   $REMOTE_URL"
fi
log "next steps:      git pull (anywhere) · commit new work with git add/commit/push"
