"""Mix chaptered dialogue with dashboard actions and editor clips at ten frames per second."""
from functools import lru_cache
from hashlib import file_digest
import json
from pathlib import Path
import wave

from PIL import Image, ImageDraw, ImageFont

from .encoding import encode
from .speech import synthesize as create_voices
from .validation import asset, check_movie

NAVY = "#102e47"
MINT = "#83ecce"


@lru_cache(None)
def font(size, bold=False):
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)


def write(draw, x, y, text, width, size, color="white", bold=False):
    while size >= 17 and draw.textlength(text, font=font(size, bold)) > width:
        size -= 1
    if size < 17:
        raise ValueError(f"Text exceeds available width: {text}")
    draw.text((x, y), text, font=font(size, bold), fill=color, anchor="lt")


def wrap(draw, text):
    lines = [""]
    for word in text.split():
        line = (lines[-1] + " " + word).strip()
        if draw.textlength(line, font=font(26)) > 1170:
            lines.append(word)
        else:
            lines[-1] = line
    if len(lines) > 3:
        raise ValueError(f"Split this caption: {text}")
    return lines


def slide(root, cue, i, total, design, clips, frame):
    scene = cue["scene"]
    image = Image.new("RGB", (1600, 900), NAVY)
    g = ImageDraw.Draw(image)
    if scene in clips:
        for j, label in enumerate(clips[scene]["labels"]):
            write(g, 38+800*j, 20, label, 735, 24, MINT if j else "white", True)
    elif scene in design["cards"]:
        title, category, lines = design["cards"][scene]
        write(g, 90, 82, category, 1400, 23, MINT, True)
        write(g, 90, 162 if lines else 290, title, 1410, 63, "white", True)
        y = 284 if lines else 410
        g.rectangle((90, y, 1505, y+3), fill="#448981")
        for j, line in enumerate(lines):
            y = 338 + 94*j
            g.rounded_rectangle((92, y+6, 102, y+28), radius=4, fill="#ffbf63" if j == 0 else MINT)
            write(g, 135, y, line, 1360, 32, MINT if j == 0 else "white", j == 0)
    else:
        with Image.open(asset(root, frame)) as pic:
            image.paste(pic.crop((0, 0, 1600, 752)), (0, 0))
    if scene in design.get("hints", {}):
        g.rounded_rectangle((142, 665, 1458, 735), radius=15, fill=NAVY, outline=MINT, width=3)
        write(g, 168, 689, design.get("prompt", "ASK SAGE BY VOICE"), 290, 20, MINT, True)
        write(g, 470, 687, design["hints"][scene], 955, 24)
    g.rectangle((0, 752, 1600, 756), fill=MINT)
    g.rectangle((0, 752, int(1600*i/total), 756), fill="#ffbf63")
    if cue.get("speaker"):
        color = MINT if cue["speaker"] == "Sage" else "#ffd789"
        write(g, 46, 785, cue["speaker"].upper(), 280, 23, color, True)
        write(g, 46, 824, cue["chapter"], 280, 18)
        write(g, 46, 857, design.get("credit", "SCRIPTED  ·  AI VOICES"), 270, 17, "#c7e1eb")
        lines = wrap(g, cue["text"])
        for n, line in enumerate(lines):
            write(g, 365, 815-(len(lines)-1)*18+36*n, line, 1180, 26)
    else:
        write(g, 90, 814, design.get("footer", "SCP WORKBENCH    /    EPISODE 01"), 1180, 21, MINT, True)
    return image


def stamp(ms):
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def audio(cue, root, generated):
    if "pause" in cue:
        return bytes(round(cue["pause"] * 10) * 4800)
    with wave.open(str(generated or asset(root, cue["audio"])), "rb") as wav:
        if wav.getparams()[:3] != (1, 2, 24000):
            raise ValueError("Expected 24 kHz mono 16-bit WAV")
        samples = wav.readframes(wav.getnframes())
    # Each 100 ms frame needs 4800 bytes. Leave six frames for a natural pause.
    return samples.ljust(((len(samples)+4799)//4800+6)*4800, b"\0")


def render(project, output, assets=None, synthesize=False):
    """Create an offline MP4 and separate transcript. Refuse existing destinations."""
    project = Path(project).resolve()
    output = Path(output).resolve()
    root = Path(assets or project).resolve()
    rows = json.loads((project/"episode.json").read_text())
    design = json.loads((project/"cards.json").read_text())
    clips = json.loads((project/"clips.json").read_text())
    if not rows:
        raise ValueError("Empty episode")
    output.mkdir(parents=True)
    studio = output/"studio"
    studio.mkdir()
    transcript = output/"transcript"
    transcript.mkdir()
    if synthesize:
        create_voices(dict(cues=rows, speed=design.get("speed", .96),
                           voices=design.get("voices", {"Sage": "bm_george", "Vera": "af_heart"})), studio)
    timeline, captions, images, chapters = [], [], [], []
    elapsed = 0
    with wave.open(str(studio/"dialogue.wav"), "wb") as mix:
        mix.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        for i, cue in enumerate(rows, 1):
            chapter = cue["chapter"]
            if not chapters or chapters[-1][0] != chapter:
                chapters.append((chapter, elapsed))
            samples = audio(cue, root, studio/f"{i:03}.wav" if synthesize else None)
            mix.writeframes(samples)
            frames = len(samples)//4800
            end = elapsed + frames*100
            if cue.get("speaker"):
                captions.append(f"{len(captions)+1}\n{stamp(elapsed)} --> {stamp(end)}\n"
                                f"{cue['speaker']}: {cue['text'].strip()}\n")
            sequence = cue.get("sequence", [])
            cuts = [0] + [round(t*frames) for t, _ in sequence] + [frames]
            for j, (a, b) in enumerate(zip(cuts, cuts[1:])):
                if a >= b:
                    raise ValueError(f"Invalid frame timing in cue {i}")
                still = f"{i:03}-{j}.png"
                frame = sequence[j-1][1] if j else cue.get("frame")
                slide(root, cue, i, len(rows), design, clips, frame).save(studio/still, compress_level=2)
                images.append(f"file '{still}'\nduration {(b-a)/10:.1f}\n")
            timeline.append(dict(cue=i, start_ms=elapsed, end_ms=end, title=cue["scene"]))
            elapsed = end
    metadata = [";FFMETADATA1"]
    for (chapter, start), (_, end) in zip(chapters, chapters[1:] + [("", elapsed)]):
        label = "".join(c for c in chapter if c.isalnum() or c in " -")
        metadata.append(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={start}\nEND={end}\ntitle={label}")
    (studio/"chapters.txt").write_text("\n".join(metadata)+"\n")
    (studio/"frames.txt").write_text("".join(images)+f"file '{still}'\n")
    (transcript/"timeline.json").write_text(json.dumps(timeline, indent=2))
    (transcript/"english.srt").write_text("\n".join(captions))
    (transcript/"chapters.txt").write_text("".join(f"{stamp(t)}  {name}\n" for name, t in chapters))
    movie = output/"tutorial.mp4"
    encode(root, studio, timeline, clips, movie)
    check_movie(movie, elapsed/1000, len(chapters))
    with movie.open("rb") as stream:
        fingerprint = file_digest(stream, "sha256").hexdigest()
    (output / "README.md").write_text(
        "# Tutorial review\n\n## Approval status\n\n"
        "**Human-guided · Final human review is ongoing**\n\n"
        "Generated during an evolution cycle by the SCP Workbench video library.\n\n"
        "[Watch this cut](tutorial.mp4) · [Read captions](transcript/english.srt) · "
        "[View chapters](transcript/chapters.txt)\n\n"
        f"MP4 SHA-256 `{fingerprint}`\n\n"
        "Before publication, record the human reviewer, date, approved scope "
        "and decision for this exact cut.\n", encoding="utf-8"
    )
    return movie
