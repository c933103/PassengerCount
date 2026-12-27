#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source ./framework-death.sh
p=$(mktemp); receipt=$(mktemp)
trap 'rm -f "$p" "$receipt"' EXIT
pkg=app.pcdiagnostic.target
printf 'ActivityManager: Start proc 1000:%s/u0a20 for service\n' "$pkg" > "$p"
rc=0; framework_death_state "$p" "$pkg" 1000 || rc=$?; [[ "$rc" == 1 ]]
printf 'ActivityManager: Process %s (pid 999) has died: prcp FGS\n' "$pkg" >> "$p"
rc=0; framework_death_state "$p" "$pkg" 1000 || rc=$?; [[ "$rc" == 1 ]]
printf 'ActivityManager: Process %s (pid 1000) has died: prcp FGS\n' "$pkg" >> "$p"
await_framework_death "$p" "$pkg" 1000 "$receipt"; grep -q 'pid 1000' "$receipt"
printf 'ActivityManager: Start proc 1002:%s/u0a20 for service\n' "$pkg" >> "$p"
rc=0; await_framework_death "$p" "$pkg" 1000 "$receipt" || rc=$?; [[ "$rc" == 2 ]]; grep -q 'replacement:' "$receipt"
echo 'four death-boundary controls passed'
