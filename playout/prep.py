#!/usr/bin/env python3
"""Library prep: turn master files into uniform stream-ready files and catalog them.

Every prepared file gets the same picture size, frame rate, keyframe spacing,
codecs and loudness, so the playout engine can join them cleanly. Loudness is
measured first and then corrected in a second pass, which leaves the dynamics
of the original mix alone.

Commands:
  add      normalize one master into the library and add it to the catalog
  standby  normalize one master into media/standby.mp4 (not cataloged)
  bumper   normalize one master into media/bumpers/ (not cataloged)
  catalog  add catalog entries for library files that are not listed yet

Master files are only read, never changed. Needs ffmpeg and ffprobe on PATH.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from playout.scheduler import ConfigError, _closed_folder, _parse_yaml, _read_text, load_settings  # noqa: E402

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".mxf"}

DEFAULT_FORMAT = {
    "width": 1920, "height": 1080, "fps": 30, "keyframe_seconds": 2,
    "video_kbps": 6000, "audio_kbps": 192, "loudness_lufs": -16,
}
MEASURED_KEYS = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")


class PrepError(Exception):
    """Prep could not finish. The message says why."""


def slug(text: str) -> str:
    plain = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    if not cleaned:
        raise PrepError(f"cannot make an id from {text!r}; pass --id")
    return cleaned


def require_tools() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise PrepError(f"{tool} is not installed or not on PATH")


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise PrepError(f"ffprobe could not read {path}: {result.stderr.strip()}")
    try:
        duration = float(json.loads(result.stdout)["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError):
        raise PrepError(f"ffprobe reported no duration for {path}") from None
    if duration <= 0:
        raise PrepError(f"{path} has zero duration")
    return duration


def probe_streams(path: Path) -> dict:
    """Stream kind ("video", "audio") -> its length in seconds, or None where the file does not say."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise PrepError(f"{path} is not a readable media file: {result.stderr.strip()[-300:]}")
    streams: dict = {}
    for line in result.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if not parts or not parts[0] or parts[0] in streams:
            continue
        try:
            streams[parts[0]] = float(parts[1])
        except (IndexError, ValueError):
            streams[parts[0]] = None
    return streams


def probe_starts(path: Path) -> dict:
    """Stream kind -> the time its first frame or sample is due, or None where the file does not say."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=False)
    starts: dict = {}
    for line in result.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if not parts or not parts[0] or parts[0] in starts:
            continue
        try:
            starts[parts[0]] = float(parts[1])
        except (IndexError, ValueError):
            starts[parts[0]] = None
    return starts


def load_format(config_path: Path) -> dict:
    data = _parse_yaml(_read_text(config_path), config_path) or {}
    chosen = data.get("format") if isinstance(data, dict) else None
    if chosen is not None and not isinstance(chosen, dict):
        raise ConfigError("format must be a mapping of settings")
    fmt = dict(DEFAULT_FORMAT)
    for key, value in (chosen or {}).items():
        if key not in fmt:
            raise ConfigError(f"unknown format setting: {key}")
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ConfigError(f"format.{key} must be a number")
        fmt[key] = value
    return fmt


def _segments(cut: tuple | None) -> list:
    """The stretches to keep, as (start, end) pairs; end None means "to the end"."""
    if cut is None:
        return []
    start, end = cut
    return ([(0, start)] if start > 0 else []) + [(end, None)]


def _loudnorm(fmt: dict, measured: dict | None) -> str:
    base = f"loudnorm=I={fmt['loudness_lufs']}:TP=-1.5:LRA=11"
    if measured is None:
        return base                    # one pass: used only when the measurement is unusable
    return (f"{base}:measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
            f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
            f":offset={measured['target_offset']}:linear=true")


def _filter_args(video: str | None, audio: str, cut: tuple | None) -> list:
    """ffmpeg arguments that apply the filter chains, removing the cut from every stream.

    Without a cut: plain -vf / -af. With a cut: each stream is trimmed into the
    kept stretches, which are joined again before the main chain runs.
    """
    if cut is None:
        args = ["-map", "0:a:0", "-af", audio]
        return (["-map", "0:v:0", "-vf", video] + args) if video else (args + ["-vn"])
    segments = _segments(cut)
    parts: list = []

    def stream(source: str, trim: str, reset: str, tag: str, concat: str, chain: str, out: str) -> None:
        labels = []
        for index, (start, end) in enumerate(segments):
            window = f"start={start}" + ("" if end is None else f":end={end}")
            parts.append(f"[{source}]{trim}={window},{reset}=PTS-STARTPTS[{tag}{index}]")
            labels.append(f"[{tag}{index}]")
        joined = labels[0]
        if len(labels) > 1:
            joined = f"[{tag}c]"
            parts.append(f"{''.join(labels)}concat=n={len(labels)}:{concat}{joined}")
        parts.append(f"{joined}{chain}[{out}]")

    maps: list = []
    if video:
        stream("0:v:0", "trim", "setpts", "v", "v=1:a=0", video, "vout")
        maps += ["-map", "[vout]"]
    stream("0:a:0", "atrim", "asetpts", "a", "v=0:a=1", audio, "aout")
    return ["-filter_complex", ";".join(parts)] + maps + ["-map", "[aout]"]


def measure_command(source: Path, fmt: dict, cut: tuple | None) -> list:
    audio = f"aresample=48000,{_loudnorm(fmt, None)}:print_format=json"
    return (["ffmpeg", "-hide_banner", "-nostdin", "-i", str(source)]
            + _filter_args(None, audio, cut) + ["-f", "null", "-"])


def parse_measurement(stderr: str) -> dict | None:
    """Pull the loudness measurement out of ffmpeg's output. None if it is missing or unusable."""
    start, end = stderr.rfind("{"), stderr.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        data = json.loads(stderr[start:end + 1])
        measured = {key: float(data[key]) for key in MEASURED_KEYS}
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(value) for value in measured.values()):
        return None                    # silence measures as -inf
    return measured


def measure_loudness(source: Path, fmt: dict, cut: tuple | None) -> dict | None:
    result = subprocess.run(measure_command(source, fmt, cut), capture_output=True, text=True, check=False)
    return parse_measurement(result.stderr) if result.returncode == 0 else None


def ffmpeg_command(source: Path, target: Path, fmt: dict, cut: tuple | None,
                   measured: dict | None = None) -> list:
    width, height, fps = int(fmt["width"]), int(fmt["height"]), int(fmt["fps"])
    gop = int(fps * fmt["keyframe_seconds"])
    video = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
             f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p")
    # apad with -shortest: the file always ends with the picture. Sound that stops early is
    # padded with silence; sound that runs long is trimmed.
    audio = f"aresample=48000,{_loudnorm(fmt, measured)},apad"
    return [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(source),
        *_filter_args(video, audio, cut),
        "-c:v", "libx264", "-preset", "medium", "-profile:v", "high",
        "-b:v", f"{int(fmt['video_kbps'])}k", "-maxrate", f"{int(fmt['video_kbps'])}k",
        "-bufsize", f"{2 * int(fmt['video_kbps'])}k",
        "-g", str(gop), "-keyint_min", str(gop), "-sc_threshold", "0",
        "-c:a", "aac", "-b:a", f"{int(fmt['audio_kbps'])}k", "-ar", "48000", "-ac", "2",
        "-shortest", "-movflags", "+faststart", "-f", "mp4", str(target),
    ]


START_TOLERANCE_S = 0.5      # how far apart picture and sound may start in a master
CUT_START_TOLERANCE_S = 0.04 # with --cut each piece restarts at zero, so even a small offset would shift the sound
LENGTH_TOLERANCE_S = 2.0     # how far the prepared file may differ from the length it should have


def normalize(source: Path, target: Path, fmt: dict, cut: tuple | None, force: bool,
              accept_length: bool = False) -> float:
    if not os.path.isfile(source):
        if _closed_folder(source):
            raise PrepError(f"master cannot be seen: this user may not enter a folder on the way to {source}")
        raise PrepError(f"master not found: {source}")
    if source.resolve() == target.resolve():
        raise PrepError("the library file would overwrite the master; refusing")
    if os.path.exists(target) and not force:
        raise PrepError(f"{target} already exists; use --force to rebuild it")
    streams = probe_streams(source)
    for needed in ("video", "audio"):
        if needed not in streams:
            raise PrepError(f"{source} has no {needed} track; the stream needs both picture and sound")
    starts = probe_starts(source)
    if starts.get("video") is not None and starts.get("audio") is not None \
            and abs(starts["video"] - starts["audio"]) > START_TOLERANCE_S:
        raise PrepError(f"in {source.name} the picture starts at {starts['video']:.1f} s and the sound at "
                        f"{starts['audio']:.1f} s. Prep cannot line those up: export the master again so that "
                        "picture and sound start together. Nothing was changed")
    picture_s = streams["video"] or probe_duration(source)
    removed = 0.0
    if cut is not None and starts.get("video") is not None and starts.get("audio") is not None \
            and abs(starts["video"] - starts["audio"]) > CUT_START_TOLERANCE_S:
        raise PrepError(f"in {source.name} picture and sound start {abs(starts['video'] - starts['audio']):.2f} s "
                        "apart. Without --cut that offset is kept as it is in the master; with --cut the "
                        "sound would slip against the picture by that much. Export the master again so "
                        "that both start together, or make the cut in your editor. Nothing was changed")
    if cut is not None:
        if cut[0] >= picture_s or cut[1] > picture_s + 0.5:
            raise PrepError(f"--cut {cut[0]:g} {cut[1]:g} runs past the end of the master, which is "
                            f"{picture_s:.1f} s long; nothing was changed")
        removed = min(cut[1], picture_s) - cut[0]
    expected = picture_s - removed
    sound_s = streams["audio"]
    if sound_s is not None and abs(sound_s - picture_s) > 1.0:
        print(f"prep: note: in {source.name} the sound is {sound_s:.1f} s and the picture {picture_s:.1f} s; "
              "the prepared file follows the picture (silence is added, or extra sound dropped)", file=sys.stderr)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not os.access(target.parent, os.W_OK | os.X_OK):     # before measuring and encoding the master
        raise PrepError(f"{target.parent} cannot be written by this user; nothing was changed")
    partial = target.with_name(target.name + ".partial")
    try:
        measured = measure_loudness(source, fmt, cut)
        if measured is None:
            print(f"prep: note: loudness of {source.name} could not be measured (silent track?); "
                  "using one-pass normalization", file=sys.stderr)
        result = subprocess.run(ffmpeg_command(source, partial, fmt, cut, measured),
                                capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise PrepError(f"ffmpeg failed on {source}: {result.stderr.strip()[-800:]}")
        # Never trust the encode blindly: the file must be as long as it should be, picture and sound.
        made = probe_streams(partial)
        tolerance = LENGTH_TOLERANCE_S
        for kind in ("video", "audio"):
            length = made.get(kind)
            if length is None or abs(length - expected) > tolerance:
                message = (f"the prepared file's {kind} came out {length} s long but should be "
                           f"{expected:.1f} s (is the master cut short or damaged?)")
                if not accept_length or length is None:
                    raise PrepError(message + "; nothing was added to the library. If the master really "
                                    "is that length, add --accept-length")
                print(f"prep: note: {message}; accepted because of --accept-length", file=sys.stderr)
        duration = probe_duration(partial)
        os.replace(partial, target)       # appears in the library only when complete
    finally:
        if os.path.exists(partial):
            partial.unlink()
    return duration


def catalog_ids_and_files(catalog_path: Path) -> tuple[set, set]:
    if not os.path.exists(catalog_path):
        return set(), set()
    entries = _parse_yaml(_read_text(catalog_path), catalog_path) or []
    if not isinstance(entries, list):
        raise ConfigError(f"{catalog_path} must be a list of episodes")
    ids = {str(e.get("id")) for e in entries if isinstance(e, dict)}
    files = {str(e.get("file")) for e in entries if isinstance(e, dict)}
    return ids, files


def append_entry(catalog_path: Path, entry: dict) -> None:
    """Append one entry as text, so hand edits and comments in the file survive."""
    block = yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, default_flow_style=None)
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    existing = catalog_path.read_text(encoding="utf-8") if os.path.exists(catalog_path) else ""
    separator = "" if existing == "" or existing.endswith("\n") else "\n"
    with open(catalog_path, "a", encoding="utf-8") as handle:
        handle.write(separator + block)


def update_duration(catalog_path: Path, episode_id: str, duration: float) -> bool:
    """Rewrite one episode's duration_s line in place, leaving every other character alone.

    Returns False when the entry or its duration line cannot be found as plain
    lines (for example a hand-written one-line entry); the caller then tells
    the person to edit it by hand.
    """
    lines = catalog_path.read_text(encoding="utf-8").split("\n")
    id_line = re.compile(r"^- id:\s*['\"]?" + re.escape(episode_id) + r"['\"]?\s*(#.*)?$")
    inside = False
    for index, line in enumerate(lines):
        if line.startswith("- "):
            inside = bool(id_line.match(line))
            continue
        match = re.match(r"^(\s+duration_s:\s*)\S+(.*)$", line) if inside else None
        if match:
            lines[index] = f"{match.group(1)}{round(duration, 3)}{match.group(2)}"
            partial = catalog_path.with_name(catalog_path.name + ".partial")
            partial.write_text("\n".join(lines), encoding="utf-8")
            os.replace(partial, catalog_path)
            return True
    return False


def make_entry(episode_id: str, title: str, file_name: str, duration: float) -> dict:
    return {"id": episode_id, "title": title, "file": file_name,
            "duration_s": round(duration, 3), "published": None, "topics": [],
            "weight": 1.0, "enabled": True}


def _cut_argument(values) -> tuple | None:
    if not values:
        return None
    start, end = values
    if not 0 <= start < end:
        raise PrepError("--cut needs START END in seconds with START before END")
    return (start, end)


def cmd_add(args) -> int:
    require_tools()
    settings = load_settings(args.config)
    fmt = load_format(args.config)
    source = Path(args.master).expanduser()
    episode_id = slug(args.id or source.stem)
    ids, _files = catalog_ids_and_files(settings.catalog_path)
    catalog = settings.catalog_path
    if not os.access(catalog if os.path.exists(catalog) else catalog.parent, os.W_OK):   # before any work
        raise PrepError(f"{catalog} cannot be written by this user; nothing was changed")
    if episode_id in ids and not args.force:
        raise PrepError(f"episode id {episode_id} is already in the catalog; use --force to rebuild the file")
    file_name = f"{episode_id}.mp4"
    duration = normalize(source, settings.library_root / file_name, fmt, _cut_argument(args.cut), args.force,
                         args.accept_length)
    if episode_id not in ids:
        append_entry(settings.catalog_path, make_entry(episode_id, args.title or source.stem, file_name, duration))
    elif not update_duration(settings.catalog_path, episode_id, duration):
        print(f"prep: set duration_s for {episode_id} to {round(duration, 3)} in {settings.catalog_path} by hand",
              file=sys.stderr)
    print(f"ready: {episode_id}  {duration / 60:.1f} min  -> {settings.library_root / file_name}")
    return 0


def cmd_standby(args) -> int:
    require_tools()
    fmt = load_format(args.config)
    target = Path(args.config).resolve().parent / "media" / "standby.mp4"
    duration = normalize(Path(args.master).expanduser(), target, fmt, None, args.force, args.accept_length)
    print(f"standby clip ready: {duration:.0f} s -> {target}")
    return 0


def cmd_bumper(args) -> int:
    require_tools()
    fmt = load_format(args.config)
    source = Path(args.master).expanduser()
    target = Path(args.config).resolve().parent / "media" / "bumpers" / f"{slug(source.stem)}.mp4"
    duration = normalize(source, target, fmt, None, args.force, args.accept_length)
    print(f"bumper ready: {duration:.0f} s -> {target}")
    return 0


def cmd_catalog(args) -> int:
    require_tools()
    settings = load_settings(args.config)
    ids, files = catalog_ids_and_files(settings.catalog_path)
    added = 0
    if not os.path.isdir(settings.library_root):
        raise PrepError(f"library folder not found: {settings.library_root}")
    try:
        names = sorted(settings.library_root.iterdir())
    except OSError as exc:
        raise PrepError(f"the library folder cannot be read by this user: {exc}") from None
    for path in names:
        if path.suffix.lower() not in VIDEO_EXTENSIONS or path.name in files:
            continue
        episode_id = slug(path.stem)
        if episode_id in ids:
            print(f"skipped {path.name}: id {episode_id} is already used", file=sys.stderr)
            continue
        append_entry(settings.catalog_path, make_entry(episode_id, path.stem, path.name, probe_duration(path)))
        ids.add(episode_id)
        added += 1
        print(f"cataloged: {episode_id}")
    print(f"{added} new entries in {settings.catalog_path}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Prepare masters for the playout library.")
    parser.add_argument("--config", default="config.yaml", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="normalize one master and catalog it")
    add.add_argument("master")
    add.add_argument("--id", help="episode id (default: from the file name)")
    add.add_argument("--title", help="title shown on the overlay (default: the file name)")
    add.add_argument("--cut", nargs=2, type=float, metavar=("START", "END"),
                     help="remove this stretch (seconds), for example a dated sponsor read")
    add.add_argument("--force", action="store_true", help="rebuild an existing library file")
    add.set_defaults(run=cmd_add)
    standby = commands.add_parser("standby", help="make the standby clip (media/standby.mp4)")
    standby.add_argument("master")
    standby.add_argument("--force", action="store_true", help="replace an existing standby clip")
    standby.set_defaults(run=cmd_standby)
    bumper = commands.add_parser("bumper", help="make a bumper clip (media/bumpers/, not cataloged)")
    bumper.add_argument("master")
    bumper.add_argument("--force", action="store_true", help="replace an existing bumper of that name")
    bumper.set_defaults(run=cmd_bumper)
    cat = commands.add_parser("catalog", help="catalog library files that are not listed yet")
    cat.set_defaults(run=cmd_catalog)
    for command in (add, standby, bumper):
        command.add_argument("--accept-length", action="store_true",
                             help="keep a prepared file whose length differs from what the master says")
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (PrepError, ConfigError, OSError) as exc:     # OSError: a folder or file this user may not use
        print(f"prep: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
