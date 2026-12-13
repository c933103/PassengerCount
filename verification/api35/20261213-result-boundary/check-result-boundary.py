"""Exercise the real shell result-footer with stubbed probes, not an Android run."""
import pathlib
import subprocess
import sys
import tempfile

source = pathlib.Path(sys.argv[1]).read_text()
anchor = "phase verify-ui-death attached\n"
assert source.count(anchor) == 1
footer = anchor + source.split(anchor, 1)[1]
for race, base, split, full, status, calls, headline in [
    (0, 0, 0, 0, 0, [], "PASS: API35 baseline controls only; full-absence probe was not requested."),
    (1, 1, 0, 0, 1, [], None),
    (1, 0, 1, 0, 1, ["split"], "INCOMPLETE:"),
    (1, 0, 2, 0, 2, ["split"], "INCOMPLETE:"),
    (1, 0, 0, 1, 1, ["split", "full"], "INCOMPLETE:"),
    (1, 0, 0, 2, 2, ["split", "full"], "INCOMPLETE:"),
    (1, 0, 0, 0, 0, ["split", "full"], "PASS: baseline controls and both requested probes passed for this sample; pre-reattachment GPS persistence is not established."),
]:
    with tempfile.TemporaryDirectory() as path:
        root = pathlib.Path(path)
        (root / "scripts").mkdir()
        (root / "scripts/android-restart-race.sh").write_text('''restart_race() {
    printf '%s\n' "${1:-full}" >> "$ROOT/calls"
    test "${1:-full}" != split || return "$SPLIT"
    return "$FULL"
}
''')
        cmd = f"""set -euo pipefail
ROOT=$1; OUT=$1; PASSENGER_RESTART_RACE={race}
BASE={base}; SPLIT={split}; FULL={full}
phase() {{ [[ "$*" == "verify-ui-death attached" ]] && return "$BASE"; return 3; }}
""" + footer
        result = subprocess.run(["bash", "-c", cmd, "fixture", path], capture_output=True, text=True, timeout=3)
        actual = (root / "result.txt").read_text() if (root / "result.txt").is_file() else None
        actual_calls = (root / "calls").read_text().splitlines() if (root / "calls").is_file() else []
        assert result.returncode == status, result
        assert actual_calls == calls, actual_calls
        assert (actual is None) if headline is None else (actual is not None and actual.startswith(headline)), (actual, headline)
        assert (root / "baseline-result.txt").is_file() == (base == 0)
        print(f"PASS race={race} baseline={base} split={split} full={full}: status {status}, probes {actual_calls}, receipt {headline}")
