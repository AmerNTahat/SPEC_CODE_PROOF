"""Check media paths, editor recordings and finished tutorial streams."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess


def asset(root, name):
    path = (root / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root):
        raise ValueError(f"Asset outside project: {name}")
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_chapters",
        "-show_format", "-of", "json", str(path)
    ]))


def check_clip(path, digest, seconds):
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Changed editor capture: {path}")
    info = probe(path)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    if (video["width"], video["height"]) != (1600, 690) or float(video["duration"]) < seconds:
        raise ValueError(f"Verify clip dimensions or duration: {path}")


def check_movie(path, seconds, chapters):
    info = probe(path)
    streams = [s["codec_type"] for s in info["streams"] if s["codec_type"] != "data"]
    if sorted(streams) != ["audio", "video"] or len(info["chapters"]) != chapters:
        raise ValueError("Unexpected audio, video, subtitle or chapter count")
    if abs(float(info["format"]["duration"]) - seconds) > .15:
        raise ValueError("Export duration differs from timeline")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path,
                    "-f", "null", "-"], check=True)
