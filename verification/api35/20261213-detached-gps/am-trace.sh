#!/usr/bin/env bash
# Diagnostic only, on the same owned API35 emulator. Never an acceptance gate.
PASSENGER_AM_TRACE_ARMED=0
passenger_am_trace_start() {
  [[ "${PASSENGER_AM_TRACE:-0}" == 1 ]] || return 0
  [[ "${CI:-}/${PASSENGER_DETACHED_GPS_PROBE:-0}/${PASSENGER_RESTART_RACE_ONLY:-0}/${SERIAL:-}" == true/1/1/emulator-5556 && -n "${EMU_PID:-}" ]] || return 0
  local path="$OUT/am-trace" rc=0
  mkdir "$path" || return 0
  # A host timeout can arrive after the guest armed tracing. Always attempt stop.
  PASSENGER_AM_TRACE_ARMED=1
  timeout -k 1s 4s "$ADB" -s "$SERIAL" shell atrace --async_start -b 2048 am \
    > "$path/start.stdout" 2> "$path/start.stderr" || rc=$?
  printf '%s\n' "$rc" > "$path/start.exit-code"
  return 0
}
passenger_am_trace_stop() {
  [[ "$PASSENGER_AM_TRACE_ARMED" == 1 ]] || return 0
  PASSENGER_AM_TRACE_ARMED=0
  local path="$OUT/am-trace" rc=0 raw
  # Keep other processes' general trace records out of the retained bundle.
  raw="$(mktemp "$TEMP/passenger-atrace.XXXXXX")" || return 0
  (ulimit -f 16384; timeout -k 1s 6s "$ADB" -s "$SERIAL" shell atrace --async_stop am) \
    > "$raw" 2> "$path/stop.stderr" || rc=$?
  printf '%s\n' "$rc" > "$path/stop.exit-code"
  python3 "$ROOT/verification/api35/20261213-detached-gps/am-trace.py" "$path" "$raw" > "$path/observation.json" 2> "$path/filter.stderr" || true
  rm -f "$raw"
  return 0
}
