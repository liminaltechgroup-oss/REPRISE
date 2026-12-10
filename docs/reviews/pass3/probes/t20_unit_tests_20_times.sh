#!/bin/bash
# Run the unit tests 20 times and report any test that does not pass every time.
# Usage (from the repo root): bash docs/reviews/pass3/probes/t20_unit_tests_20_times.sh
set -u
cd "$(dirname "$0")/../../../.."
OUT=$(mktemp -d)
for i in $(seq 1 20); do
  python3 -m unittest discover -s tests > "$OUT/run$i.txt" 2>&1
  echo "run $i exit $? : $(grep -E '^(Ran|OK|FAILED)' "$OUT/run$i.txt" | tr '\n' ' ')"
done
echo "--- tests that failed or errored in any run:"
grep -hE '^(FAIL|ERROR):' "$OUT"/run*.txt | sort | uniq -c || echo "none"
rm -rf "$OUT"
