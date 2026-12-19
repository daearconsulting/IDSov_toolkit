#!/usr/bin/env bash
# Called by sudo unshare --net; the actual install/run uses the invoking account.
set -euo pipefail
if [[ "$(id -u)" != "0" || -z "${SUDO_USER:-}" ]]; then
  echo 'Run through sudo unshare --net with a non-root invoking account' >&2
  exit 2
fi
ip link set lo up
exec runuser -u "$SUDO_USER" -- "$@"
