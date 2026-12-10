# REPRISE engine image (named playout): Liquidsoap plus the Python the scheduler needs.
# Build:  docker build -t playout .
# The base image is pinned by digest so a rebuild cannot silently pick up a different engine.
FROM savonet/liquidsoap:v2.4.6@sha256:63966c36c5ea208ba56fac787e955502b348eb00c5c32cdd134ee5ec1d20de53
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-yaml ffmpeg fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
USER liquidsoap
WORKDIR /playout
ENTRYPOINT ["liquidsoap", "/playout/liquidsoap/playout.liq"]
