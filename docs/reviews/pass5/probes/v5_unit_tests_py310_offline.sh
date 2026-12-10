#!/bin/bash
# Unit tests on the local python:3.10-slim image, no network: the repo copied inside the container,
# the host's pure-Python PyYAML mounted read-only. No ffmpeg in that image, so the prep tests skip.
cd . || exit 1
docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$PWD":/src:ro -v /usr/lib/python3/dist-packages/yaml:/opt/pyyaml/yaml:ro \
  --entrypoint sh python:3.10-slim -c \
  'mkdir /tmp/w && cd /src && tar --exclude=./demo --exclude=./review --exclude=./.git -cf - . | tar -xf - -C /tmp/w \
   && cd /tmp/w && python --version && PYTHONPATH=/opt/pyyaml python -m unittest discover -s tests 2>&1 | tail -3'
echo "docker exit $?"
