#!/bin/sh
# Run under the restricted work service account. The private repository is data only.
set -eu
umask 077
: "${SHIXU_ACCOUNTS_REPO:?path to configured private repo required}"
: "${SHIXU_ACCOUNT_KEYS:?path to server key directory required}"
: "${SHIXU_DATA:?production data directory required}"
base=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
file=$(mktemp)
trap 'rm -f "$file"' EXIT HUP INT TERM
git -C "$SHIXU_ACCOUNTS_REPO" fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
git -C "$SHIXU_ACCOUNTS_REPO" show refs/remotes/origin/main:accounts.cms > "$file"
python3 "$base/accounts_sync.py" import --data-dir "$SHIXU_DATA" --bundle "$file" --recipient-cert "$SHIXU_ACCOUNT_KEYS/recipient.pem" --recipient-key "$SHIXU_ACCOUNT_KEYS/recipient.key" --signer-cert "$SHIXU_ACCOUNT_KEYS/signer.pem"
