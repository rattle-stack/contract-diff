#!/usr/bin/env bash
# Run the reader shipped with this action. Treat the checkout only as Git data.
set -euo pipefail

if [[ -z ${RATTLE_BASE:-} || -z ${RATTLE_HEAD:-} ]]; then
    echo "Provide both base and head outside a pull_request event." >&2
    exit 2
fi
case "${RATTLE_FAIL_ON_CHANGE:-false}" in
    true)  set -- --fail-on-change ;;
    false) set -- ;;
    *) echo "fail-on-change must be true or false." >&2; exit 2 ;;
esac

# Resolve inputs to object IDs before passing them to the reporter. Do not
# consult replacement objects or fetch missing objects from a partial clone.
export GIT_NO_REPLACE_OBJECTS=1 GIT_NO_LAZY_FETCH=1 GIT_TERMINAL_PROMPT=0
if ! base=$(git rev-parse --verify --quiet --end-of-options "$RATTLE_BASE^{commit}") ||
   ! head=$(git rev-parse --verify --quiet --end-of-options "$RATTLE_HEAD^{commit}") ||
   ! git merge-base "$base" "$head" >/dev/null; then
    echo "Both commits and their common ancestor must be available locally. Check base, head and fetch-depth: 0." >&2
    exit 2
fi

# Ignore PYTHONPATH and site customizations, including files from the checkout.
python3 -B -E -S -X utf8 "$GITHUB_ACTION_PATH/contracts/pull_request.py" \
    "$base" "$head" "$@" >> "$GITHUB_STEP_SUMMARY"
