#!@bash@/bin/bash
# Request a lock from the existing shell, and succeed only after compositor ACK.
# This is intentionally not an unlock command or a way to launch a second shell.
set -euo pipefail
if (( $# )); then
  printf 'Usage: lucid-lock\n' >&2
  exit 2
fi
if [[ ! -r /etc/pam.d/lucid-lock ]]; then
  printf 'lucid-lock: apply the NixOS lucid-lock PAM service first.\n' >&2
  exit 1
fi
end=$((SECONDS + 5))
while (( SECONDS < end )); do
  status=$(@coreutils@/bin/timeout -k 1 1 @out@/bin/lucid ipc call -- lock status 2>/dev/null) || status='{}'
  if @jq@/bin/jq -e '.enabled and .secure' <<<"$status" >/dev/null 2>&1; then
    exit 0
  fi
  if @jq@/bin/jq -e '.enabled and .pamAvailable' <<<"$status" >/dev/null 2>&1; then
    @coreutils@/bin/timeout -k 1 1 @out@/bin/lucid ipc call -- lock lock >/dev/null 2>&1 || true
  fi
  @coreutils@/bin/sleep 0.1
done
printf 'lucid-lock: the shell did not confirm a compositor-secured lock.\n' >&2
exit 1
