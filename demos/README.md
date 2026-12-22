# Dashboard demo helpers

[Watch Episode 1](../docs/video/scp-episode-1.mp4) · [Production library](../workbench/inspecta_scp/reporting/video/README.md) · [Dialogue and timing](../workbench/inspecta_scp/reporting/video/examples/episode_01/)

Use the reporting library for narrated tutorials with side-by-side editor recordings. This folder provides the Firefox browser helper and a small offline example for testing a dashboard.

> Ask Codex to run the six cues in demos/scripts/sng.json with the local public dashboards. Use a fresh output directory. Check that each cue finds the expected evidence and report the output path.

## Render a pilot

Use Python 3.11+, desktop Firefox with headless Marionette support and FFmpeg with Flite, libx264 and AAC. Run from the repository root with a new output directory. Use only trusted local dashboard files, as Firefox runs the page scripts.

```sh
python -m unittest demos.test_demo
python -m demos demos/scripts/sng.json reports/my-first-demo
```

Or call the same API from Python.

```python
from demos import render
movie = render("demos/scripts/sng.json", "reports/my-second-demo")
```

Open `demo.mp4`. The output includes numbered PNGs, speech text and WAVs, the combined dialogue, readable SRT subtitles, a copy of the script and a timeline with source filenames, SHA-256 digests and timings. Captions are already visible in the video. The SRT is for editing and accessibility. Failed builds leave partial files for diagnosis. Choose another destination when retrying.

## Adapt the conversation

Copy [the SNG script](scripts/sng.json). Choose a sibling HTML filename under `docs/dashboard/` or provide another trusted Workbench dashboard directory with `--dashboard`. Choose a Flite voice for each role. Use short, single-line captions in `text` and optionally use `spoken` for pronunciations such as “Kay plus”. Each cue lasts as long as its audio plus a short pause.

| View | What the browser does | Value for focus |
| --- | --- | --- |
| overview | Highlights the summary metrics | Omit |
| row | Expands a comparison and frames the detail | Exact row button label |
| search | Filters the report and highlights a result | Exact requirement or row label |
| chart | Opens Show charts and scrolls to a chart | Exact chart title |

Set `expect` to visible text from the selected page. A missing target or expected phrase stops rendering. These checks detect dashboard changes. Review the scientific meaning against the source evidence yourself.

## Voice files

In a separate Python 3.11 environment install `kokoro-onnx==0.4.9`. Place [the quantized model](https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx) and [the voice bank](https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin) in one directory. The recorded run used these SHA-256 checksums.

```text
6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb  kokoro-v1.0.int8.onnx
bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d  voices-v1.0.bin
```
