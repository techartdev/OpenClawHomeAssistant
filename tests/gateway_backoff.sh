#!/usr/bin/env bash
set -euo pipefail
# Exercise the actual supervisor calculation without launching services or sleeping.
source <(sed -n '/^  if \[ "\$GW_UPTIME" -ge 120 \]; then$/,/^  # After a few quick failures/ p' openclaw_assistant/run.sh | sed '1i backoff() {'; echo '}')
GW_FAIL_STREAK=0
GW_UPTIME=1
for expected in 2 4 8 16 32 60 60 300 300; do
  backoff
  [[ "$GW_BACKOFF" == "$expected" ]]
done
GW_UPTIME=120
backoff
[[ "$GW_BACKOFF" == 2 && "$GW_FAIL_STREAK" == 1 ]]
