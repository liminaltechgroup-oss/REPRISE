#!/bin/bash
# Run the full test suite from the repo root. Prints failures in full, then the summary.
cd "$(dirname "$0")/../.." || exit 1
python3 -m unittest discover -s tests 2>&1 | tail -60
