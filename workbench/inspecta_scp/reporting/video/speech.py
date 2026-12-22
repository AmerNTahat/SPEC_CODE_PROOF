"""Synthesize the full conversation locally using optional Kokoro ONNX voices."""
import os
from pathlib import Path
import wave


def synthesize(data, out):
    import numpy as np
    import onnxruntime
    from kokoro_onnx import Kokoro

    root = Path(os.environ["KOKORO_DIR"])
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 4
    session = onnxruntime.InferenceSession(str(root / "kokoro-v1.0.int8.onnx"), options,
                                           providers=["CPUExecutionProvider"])
    engine = Kokoro.from_session(session, str(root / "voices-v1.0.bin"))
    for i, cue in enumerate(data["cues"], 1):
        if "pause" in cue:
            continue
        voice = data["voices"][cue["speaker"]]
        audio, rate = engine.create(cue.get("spoken", cue["text"]), voice=voice,
                                    speed=data.get("speed", 1.04),
                                    lang="en-gb" if voice.startswith("b") else "en-us")
        if rate != 24000 or not np.isfinite(audio).all() or np.max(np.abs(audio)) < .001:
            raise ValueError(f"Invalid audio for cue {i}")
        audio = audio * (0.85 / np.max(np.abs(audio)))
        with wave.open(str(out / f"{i:03}.wav"), "wb") as file:
            file.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            file.writeframes((audio * 32767).astype("<i2").tobytes())
        print(i, round(len(audio) / rate, 2), flush=True)
