#!/usr/bin/env liquidsoap
# 24/7 playout engine.
#
# Asks the scheduler for the next episode, plays optional bumpers between
# episodes, falls back to a standby clip if anything upstream fails, draws a
# "now playing" line, and sends one continuous stream out. It tells the
# scheduler when it starts and each time an episode goes on air.
#
# Settings come from environment variables (see .env.example):
#   PLAYOUT_STATION    folder holding config.yaml, library/, media/, state/
#   PLAYOUT_CODE       folder holding this repository (default /playout)
#   STREAM_URL         ingest address, for example rtmp://a.rtmp.youtube.com/live2
#   STREAM_KEY         stream key (never write it into a file in the repository)
#   OVERLAY            1 to draw the now-playing line, 0 to leave the picture clean
#   VIDEO_KBPS         video bitrate (default 6000)
#   PLAYOUT_TEST_FILE  write the stream to this file instead of sending it out

settings.log.stdout := true
settings.log.file := false
settings.log.level := 3
settings.frame.video.width := 1920
settings.frame.video.height := 1080
settings.frame.video.framerate := 30
settings.frame.audio.samplerate := 48000

code = environment.get(default="/playout", "PLAYOUT_CODE")
station = environment.get(default="/station", "PLAYOUT_STATION")
stream_url = environment.get(default="", "STREAM_URL")
stream_key = environment.get(default="", "STREAM_KEY")
test_file = environment.get(default="", "PLAYOUT_TEST_FILE")
overlay = environment.get(default="1", "OVERLAY") == "1"
video_kbps = int_of_string(default=6000, environment.get(default="6000", "VIDEO_KBPS"))

standby_file = "#{station}/media/standby.mp4"
bumper_dir = "#{station}/media/bumpers"
scheduler = "python3 #{process.quote(code)}/playout/scheduler.py --config #{process.quote(station)}/config.yaml"

if not file.exists(standby_file) then
  log.critical("standby clip missing: #{standby_file}")
  shutdown()
end

# Tell the scheduler the engine (re)started, so picks fetched by the previous
# run but never played are not counted as aired.
ignore(process.run(timeout=30., "#{scheduler} engine-start"))

# ---- episodes: one scheduler call per episode --------------------------------
def next_episode() =
  result = process.run(timeout=30., "#{scheduler} next")
  uri = string.trim(result.stdout)
  if result.status == "exit" and result.status.code == 0 and uri != "" then
    log.important("scheduler: #{uri}")
    note = string.trim(result.stderr)
    if note != "" then log.important("scheduler note: #{note}") end
    request.create(uri)
  else
    log.severe("scheduler failed (#{result.status}): #{string.trim(result.stderr)}")
    null
  end
end

episodes = request.dynamic(id="episodes", retry_delay=10., next_episode)

# Report each episode to the scheduler the moment it goes on air.
def report_aired(m) =
  episode_id = m["episode_id"]
  if episode_id != "" then
    command = "#{scheduler} aired #{process.quote(episode_id)}"
    result = process.run(timeout=30., command)
    if result.status != "exit" or result.status.code != 0 then
      # One more try: a report lost for good makes the scheduler assume the worst about this airing.
      again = process.run(timeout=30., command)
      if again.status != "exit" or again.status.code != 0 then
        log.severe("aired report failed for #{episode_id}: #{string.trim(again.stderr)}")
      end
    end
  end
end
episodes.on_track(synchronous=false, report_aired)

# ---- bumpers: optional short clips between episodes --------------------------
has_bumpers = file.is_directory(bumper_dir) and list.length(file.ls(bumper_dir)) > 0
program =
  if has_bumpers then
    bumpers = playlist(id="bumpers", mode="randomize", reload_mode="watch", bumper_dir)
    rotate(id="rotation", weights=[1, 1], [episodes, bumpers])
  else
    episodes
  end

# ---- safety net: the standby clip plays only while nothing else is ready -----
# track_sensitive=false: leave the standby clip the moment an episode is ready,
# instead of waiting for the clip to finish.
standby = single(id="standby", standby_file)
program = fallback(id="program", track_sensitive=false, [program, standby])

# ---- overlay ------------------------------------------------------------------
now_playing = ref("")
program.on_metadata(
  synchronous=true,
  fun (m) -> begin
    title = m["title"]
    now_playing :=
      if title == "" or m["episode_id"] == "" then "" else "Now playing: #{title}" end
  end
)
program =
  if overlay then
    video.add_text(
      color=0xFFFFFF,
      size=30,
      x=48,
      y=1020,
      font="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
      {now_playing()},
      program
    )
  else
    program
  end

# ---- output --------------------------------------------------------------------
stream_encoder =
  %ffmpeg(
    format = "flv",
    %audio(codec = "aac", b = "160k", ar = 48000, channels = 2),
    %video(
      codec = "libx264",
      preset = "veryfast",
      tune = "zerolatency",
      b = "#{video_kbps}k",
      maxrate = "#{video_kbps}k",
      bufsize = "#{2 * video_kbps}k",
      g = 60
    )
  )

if test_file != "" then
  log.important("test mode: writing the stream to #{test_file}")
  output.file(id="out", fallible=false, stream_encoder, test_file, program)
elsif stream_url == "" or stream_key == "" then
  log.critical("STREAM_URL and STREAM_KEY must both be set")
  shutdown()
else
  output.url(id="out", fallible=false, url="#{stream_url}/#{stream_key}", stream_encoder, program)
end
