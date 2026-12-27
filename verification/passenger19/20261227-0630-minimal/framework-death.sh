#!/usr/bin/env bash
# Read an already-running chronological stream; don't start a new logcat process,
# change Android state or extend the target service's restart delay.
framework_death_state() {
  local log="$1" pkg="$2" old="$3"
  awk -v pkg="$pkg" -v pid="$old" '
    index($0,"ActivityManager") && index($0,"Process " pkg " (pid " pid ") has died") { print "death: " $0; seen=1; next }
    seen && index($0,"ActivityManager") && index($0,"Start proc ") && index($0,":" pkg "/") { print "replacement: " $0; late=1; exit }
    END { if (late) exit 2; if (!seen) exit 1 }
  ' "$log"
}

await_framework_death() {
  local log="$1" pkg="$2" old="$3" receipt="$4" i rc
  for ((i=0;i<80;i++)); do
    rc=0
    framework_death_state "$log" "$pkg" "$old" > "$receipt" || rc=$?
    case "$rc" in
      0) return 0 ;;
      2) return 2 ;;
      1) sleep .02 ;;
      *) return "$rc" ;;
    esac
  done
  printf '%s\n' 'Framework death not observed in bounded polling window' >> "$receipt"
  return 1
}
