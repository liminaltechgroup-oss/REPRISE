#!/bin/bash
# Every row of the evidence table in docs/AUDIT-0.3.md but the soak (soak.sh), in one run, on the code as it is now. One result line per part; exit code 0 only if
# all pass. Takes about two hours on a fast machine (116 minutes on a 32-core one, 83 of them the mutation
# check); --quick leaves the mutation check out (about 20 minutes).
# Needs Docker, ffmpeg and network access (for the Python 3.10 part only).
# Usage: bash scripts/dev/all_checks.sh [--quick]     --quick leaves out the mutation check
cd "$(dirname "$0")/../.." || exit 1
QUICK="${1:-}"
OUT=$(mktemp -d)
FAILED=0
part() {   # part "label" file-stem command...
  local label=$1 stem=$2; shift 2
  local began=$SECONDS
  if "$@" > "$OUT/$stem.txt" 2>&1; then
    printf 'PASS  %-34s %s  (%d s)\n' "$label" "$(summary "$OUT/$stem.txt")" $((SECONDS - began))
  else
    printf 'FAIL  %-34s %s  (see %s)\n' "$label" "$(summary "$OUT/$stem.txt")" "$OUT/$stem.txt"; FAILED=1
  fi
}
summary() {   # the one line worth quoting from a part's output
  local checks; checks=$(grep -c '^ *PASS  ' "$1")
  if grep -qE '^Ran [0-9]+ tests' "$1"; then grep -E '^Ran [0-9]+ tests|^OK|^FAILED' "$1" | tr '\n' ' '
  elif grep -q '^mutants:' "$1"; then grep '^mutants:' "$1"
  elif grep -q '^fuzz:' "$1"; then grep '^fuzz:' "$1"
  elif [ "$checks" -gt 0 ]; then echo "$checks checks passed, $(grep -c '^ *FAIL  ' "$1") failed"
  else tail -1 "$1"; fi
}
compiles() {
  python3 -W error -m py_compile playout/*.py tests/*.py scripts/dev/mutants.py scripts/dev/fuzz.py \
    scripts/dev/station_facts.py scripts/dev/hook_server.py scripts/dev/spell_sweep.py || return 1
  local script
  for script in scripts/run.sh scripts/dev/make_demo.sh scripts/dev/run_demo.sh scripts/dev/resilience.sh \
      scripts/dev/audit_probe.sh scripts/dev/live_run.sh scripts/dev/soak.sh scripts/dev/test_py310.sh; do
    bash -n "$script" || return 1
  done
  echo "python and shell files parse cleanly"
}
plain_text() {   # tracked files hold plain ASCII only (no characters a terminal or editor may mangle)
  local found; found=$(git ls-files | xargs grep -lP '[^\x00-\x7F]' 2>/dev/null)
  [ -z "$found" ] && echo "tracked files are plain ASCII" || { echo "non-ASCII characters in: $found"; return 1; }
}
image_tests() {
  docker image inspect playout >/dev/null 2>&1 || docker build -q -t playout . >/dev/null || return 1
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD":/playout:ro \
    -w /playout --entrypoint python3 playout -m unittest discover -s tests
}
demo() { bash scripts/dev/make_demo.sh && bash scripts/dev/run_demo.sh 100 "$1"; }

echo "commit $(git rev-parse --short HEAD)$(git diff --quiet HEAD -- . || echo ' plus uncommitted changes'), $(date '+%Y-%m-%d %H:%M %Z')"
echo "host: $(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}"), Python $(python3 -c 'import sys; print(sys.version.split()[0])'), $(ffmpeg -version | head -1 | cut -d' ' -f1-3), $(docker --version | cut -d, -f1)"
part "files parse"                      compile   compiles
part "plain text"                       ascii     plain_text
part "unit tests, this machine"         tests     python3 -m unittest discover -s tests
part "unit tests, engine image"         imgtests  image_tests
part "unit tests, Python 3.10"          py310     bash scripts/dev/test_py310.sh
part "fuzz, 600 simulated engine lives" fuzz      python3 scripts/dev/fuzz.py
part "spell sweep"                      sweep     python3 scripts/dev/spell_sweep.py
[ "$QUICK" = "--quick" ] || part "mutation check" mutants python3 scripts/dev/mutants.py
part "demo stream, overlay on"          demo1     demo 1
part "demo stream, overlay off"         demo0     demo 0
part "resilience"                       resil     bash scripts/dev/resilience.sh
part "probes"                           probes    bash scripts/dev/audit_probe.sh
part "live run"                         live      bash scripts/dev/live_run.sh
echo "outputs kept in $OUT"
[ "$FAILED" = 0 ] && echo "ALL CHECKS: PASS" || echo "ALL CHECKS: FAILURES ABOVE"
exit "$FAILED"
