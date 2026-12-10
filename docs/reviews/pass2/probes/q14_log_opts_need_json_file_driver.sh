#!/bin/bash
# Probe (new mechanism i, a stranger's machine): scripts/run.sh passes --log-opt max-size/max-file but
# no --log-driver, so the options are applied to whatever the Docker daemon's default driver is.
# Those two options exist only for the json-file and local drivers. On a daemon whose default driver is
# journald (as some distribution packages of Docker configure it) 'docker run' fails, and run.sh has
# already removed the engine that was on air (scripts/run.sh:46 runs before :48).
# This runs the same options against the journald driver explicitly, with the local python:3.10-slim
# image and --rm, so nothing is left behind.
set -u
echo "this machine's default log driver: $(docker info -f '{{.LoggingDriver}}')"
docker run --rm --log-driver journald --log-opt max-size=10m --log-opt max-file=3 python:3.10-slim true > /tmp/q14.$$ 2>&1
echo "docker run with journald and run.sh's log options: exit $?: $(tr '\n' ' ' < /tmp/q14.$$ | cut -c1-200)"
docker run --rm --log-driver json-file --log-opt max-size=10m --log-opt max-file=3 python:3.10-slim true > /tmp/q14.$$ 2>&1
echo "the same with json-file: exit $?"
rm -f /tmp/q14.$$
echo "run.sh order: $(grep -n 'docker rm -f "\$NAME"' "$(dirname "$0")/../../../../scripts/run.sh" | cut -d: -f1) (remove the old engine) before $(grep -n '^docker run -d' "$(dirname "$0")/../../../../scripts/run.sh" | cut -d: -f1) (create the new one)"
