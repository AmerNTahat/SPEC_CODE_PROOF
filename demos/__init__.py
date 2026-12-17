"""Render a scripted, two-speaker Workbench walkthrough from local dashboard pages."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import wave

from .browser import browser, capture
from .inserts import enrich


def load(script, dashboard):
    """Validate local inputs before creating an output directory."""
    data = json.loads(Path(script).read_text(encoding="utf-8"))
    root = Path(dashboard).resolve(strict=True)
    if not data["cues"] or len(set(data["voices"].values())) != 2:
        raise ValueError("Provide cues and two distinct voices")
    neural = data.get("engine") == "kokoro"
    if data.get("engine", "flite") not in ("kokoro", "flite"):
        raise ValueError("Unsupported speech engine")
    views = {"overview", "chart", "row", "search"}
    if data.get("layout") == "tour":
        views.update({"collapsed", "action", "pair", "preview", "expand", "filter", "impact", "budget", "editor", "capture"})
    for voice in data["voices"].values():
        if neural:
            if not voice.startswith(("af_", "am_", "bf_", "bm_")):
                raise ValueError("Expected an English Kokoro voice")
            continue
        if voice not in {"slt", "rms", "awb", "kal", "kal16"}:
            raise ValueError("Unknown Flite voice")
    for cue in data["cues"]:
        page = (root / cue["page"]).resolve(strict=True)
        if page.parent != root or page.suffix != ".html" or Path(cue["page"]).name != cue["page"]:
            raise ValueError("Use a sibling HTML filename")
        if cue["view"] not in views:
            raise ValueError("Unsupported view")
        if cue["view"] not in {"overview", "expand", "impact"} and not cue.get("focus"):
            raise ValueError("Missing focus")
        if cue["speaker"] not in data["voices"] or not cue["expect"].strip():
            raise ValueError("Missing speaker or evidence")
        if not 1 <= len(cue["text"].strip()) <= 180 or '\n' in cue["text"]:
            raise ValueError("Use a single short caption per cue")
    return data


def stamp(ms):
    """Format an integer time in milliseconds for SubRip subtitles."""
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def ffmpeg(out, *args):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-n", *args],
                   cwd=out, check=True)


def render(script, output, dashboard="docs/dashboard"):
    """Create a fresh video folder with stills, voices, captions and source receipts."""
    data = load(script, dashboard)
    root, out = Path(dashboard).resolve(), Path(output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "script.json").write_text(json.dumps(data, indent=2) + "\n")
    titles = []
    with browser() as command:
        for i, cue in enumerate(data["cues"], 1):
            titles.append(capture(command, root / cue["page"], enrich(data, cue, root, script), i, len(data["cues"]),
                                  out / f"{i:03}.png", data.get("layout", "pilot")))
    if data.get("engine") == "kokoro":
        from .speech import synthesize
        synthesize(data, out)
    else:
        for i, cue in enumerate(data["cues"], 1):
            voice = data["voices"][cue["speaker"]]
            base = f"{i:03}"
            (out / (base + ".txt")).write_text(cue.get("spoken", cue["text"]), encoding="utf-8")
            ffmpeg(out, "-f", "lavfi", "-i", f"flite=textfile={base}.txt:voice={voice}",
                   "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", base + ".wav")
    return assemble(data, root, out, titles)


def assemble(data, root, out, titles):
    """Mix numbered WAVs and frames. Each cue starts on a tenth of a second."""
    records, captions, images = [], [], []
    chapters = []
    rate = 24000 if data.get("engine") == "kokoro" else 16000
    chunk = rate * 2 // 10
    elapsed = 0
    with wave.open(str(out / "dialogue.wav"), "wb") as mix:
        mix.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        for i, cue in enumerate(data["cues"], 1):
            base = f"{i:03}"
            page = root / cue["page"]
            chapter = cue.get("chapter", "Walkthrough")
            if not chapters or chapters[-1][0] != chapter:
                chapters.append((chapter, elapsed))
            with wave.open(str(out / (base + ".wav")), "rb") as wav:
                if wav.getparams()[:3] != (1, 2, rate):
                    raise ValueError(f"Invalid audio format at cue {i}")
                samples = wav.readframes(wav.getnframes())
            frames = (len(samples) + chunk - 1) // chunk + 6
            mix.writeframes(samples.ljust(frames * chunk, b"\0"))
            end = elapsed + frames * 100
            captions.append(f"{i}\n{stamp(elapsed)} --> {stamp(end)}\n{cue['speaker']}: {cue['text']}\n\n")
            images.append(f"file '{base}.png'\nduration {frames / 10:.1f}\n")
            records.append(dict(cue=i, start_ms=elapsed, end_ms=end, page=cue["page"],
                                title=titles[i-1], sha256=sha256(page.read_bytes()).hexdigest()))
            elapsed = end
    limit = data.get("max_seconds")
    if limit is not None and elapsed > limit * 1000:
        raise ValueError(f"Walkthrough lasts {elapsed / 1000:.1f}s. Shorten the script to fit {limit}s.")
    metadata = [";FFMETADATA1"]
    for (chapter, start), (_, end) in zip(chapters, chapters[1:] + [("", elapsed)]):
        label = "".join(c for c in chapter if c.isalnum() or c in " -")
        metadata.append(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={start}\nEND={end}\ntitle={label}")
    (out / "chapters.txt").write_text("\n".join(metadata) + "\n")
    (out / "timeline.json").write_text(json.dumps(records, indent=2) + "\n")
    (out / "captions.srt").write_text("".join(captions), encoding="utf-8")
    (out / "frames.txt").write_text("".join(images) + f"file '{base}.png'\n")
    ffmpeg(out, "-f", "concat", "-safe", "1", "-i", "frames.txt", "-i", "dialogue.wav",
           "-f", "ffmetadata", "-i", "chapters.txt", "-map_chapters", "2", "-vf", "fps=10,scale=1600:900:force_original_aspect_ratio=decrease,pad=1600:900:(ow-iw)/2:(oh-ih)/2:color=0x102e47",
           "-c:v", "libx264", "-threads", "4", "-pix_fmt", "yuv420p", "-crf", "16",
           "-c:a", "aac", "-movflags", "+faststart", "-t", f"{elapsed / 1000:.1f}", "demo.mp4")
    return out / "demo.mp4"
