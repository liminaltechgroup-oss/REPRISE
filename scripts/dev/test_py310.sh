#!/bin/bash
# Run the unit tests on Python 3.10, the oldest version the README names, in a throwaway container, as an
# ordinary user (as the engine runs), so that the tests that need one run too.
# Needs network access (pulls python:3.10-slim, installs ffmpeg and PyYAML inside it). The repo is
# mounted read-only and copied inside the container, so nothing here is changed.
cd "$(dirname "$0")/../.." || exit 1
docker run --rm -v "$PWD":/src:ro python:3.10-slim sh -c '
  set -e
  apt-get update -qq >/dev/null && apt-get install -y -qq ffmpeg >/dev/null 2>&1
  pip install -q --root-user-action=ignore pyyaml >/dev/null 2>&1
  python --version
  useradd -m tester
  cp -r /src /home/tester/work && rm -rf /home/tester/work/demo /home/tester/work/review
  chown -R tester /home/tester/work
  su tester -c "cd /home/tester/work && python -m unittest discover -s tests" > /tmp/tests.txt 2>&1 \
    || { tail -40 /tmp/tests.txt; exit 1; }
  grep -E "^Ran |^OK" /tmp/tests.txt
'
