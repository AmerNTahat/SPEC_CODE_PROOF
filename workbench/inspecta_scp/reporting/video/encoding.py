"""Join dashboard views, marked editor recordings, chapter metadata and speech."""
import math
import subprocess

from .validation import asset, check_clip


def highlights(marks):
    for start, end, x, y, w, h in marks:
        if not all(isinstance(v, (int, float)) and math.isfinite(v)
                   for v in (start, end, x, y, w, h)):
            raise ValueError("Rectangle coordinates and times must be numbers")
        if not (0 <= start < end and 0 <= x < x+w <= 1600 and 0 <= y < y+h <= 690):
            raise ValueError("Invalid rectangle or time range")
        for d, color, thickness in [(3, "white", 3), (0, "0xff9c35", 4)]:
            yield (f"drawbox=x={x-d}:y={y-d}:w={w+2*d}:h={h+2*d}:c={color}:"
                   f"t={thickness}:enable='between(t,{start},{end})'")


def encode(root, studio, timeline, clips, movie):
    args = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-filter_complex_threads", "4",
            "-f", "concat", "-i", "frames.txt", "-i", "dialogue.wav",
            "-f", "ffmetadata", "-i", "chapters.txt"]
    graph = ["[0:v]fps=10,format=yuv420p[bg]"]
    last = "bg"
    for i, (name, clip) in enumerate(clips.items(), 3):
        indices = [j for j, cue in enumerate(timeline) if cue["title"] == name]
        if not indices or len(indices) != indices[-1] - indices[0] + 1:
            raise ValueError(f"Each clip requires one consecutive block of cues: {name}")
        start = timeline[indices[0]]["start_ms"] / 1000
        end = timeline[indices[-1]]["end_ms"] / 1000
        src = asset(root, clip["file"])
        check_clip(src, clip["sha256"], end-start)
        args.extend(["-threads", "1", "-i", str(src)])
        filters = list(highlights(clip.get("marks", [])))
        filters.append(f"setpts=PTS-STARTPTS+{start}/TB")
        graph.append(f"[{i}:v]" + ",".join(filters) + f"[clip{i}]")
        graph.append(f"[{last}][clip{i}]overlay=0:64:enable='gte(t,{start})*lt(t,{end})'[v{i}]")
        last = f"v{i}"
    args.extend(["-filter_complex", ";".join(graph), "-map", f"[{last}]", "-map", "1:a",
                 "-map_chapters", "2", "-c:v", "libx264", "-threads", "8", "-preset",
                 "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "aac",
                 "-movflags", "+faststart", "-t", str(timeline[-1]["end_ms"]/1000), movie])
    subprocess.run(args, cwd=studio, check=True)
