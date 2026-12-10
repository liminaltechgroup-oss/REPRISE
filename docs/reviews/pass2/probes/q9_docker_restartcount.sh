#!/bin/bash
# Probe (new mechanism h): which restarts change Docker's .RestartCount, which the watchdog now adds
# to its own restart list. If 'docker restart' or 'docker start' (the watchdog's own actions) also
# raised it, each watchdog restart would be counted twice and the loop alert would come early.
# Also: what .State.Running reports between the restarts of a crash-looping container, which decides
# whether the watchdog sees "running" (count path) or "stopped" (start path).
# Uses a throwaway container named playout-review from the local python:3.10-slim image; removes it.
set -u
docker rm -f playout-review >/dev/null 2>&1
docker run -d --name playout-review --restart unless-stopped python:3.10-slim sleep 600 >/dev/null
rc() { docker inspect -f '{{.RestartCount}} running={{.State.Running}} restarting={{.State.Restarting}}' playout-review; }
echo "fresh:                 $(rc)"
docker restart -t 1 playout-review >/dev/null; echo "after docker restart:  $(rc)"
docker stop -t 1 playout-review >/dev/null; docker start playout-review >/dev/null; echo "after stop + start:    $(rc)"
docker rm -f playout-review >/dev/null
docker run -d --name playout-review --restart unless-stopped python:3.10-slim sh -c "sleep 1; exit 1" >/dev/null
for i in 1 2 3 4 5 6 7 8; do sleep 2; echo "crash loop, t=$((i * 2)) s: $(rc)"; done
docker rm -f playout-review >/dev/null
echo "removed: $(docker container inspect playout-review >/dev/null 2>&1 && echo still-there || echo gone)"
