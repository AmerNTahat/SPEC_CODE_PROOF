# Workbench video production

The reporting agent can turn dialogue, dashboard captures and editor recordings into a chaptered MP4 with one visible caption layer. The renderer writes the transcript separately. A new output directory protects earlier editions.

## Approval status

See the [current review status](../../../../README.md#approval-status) for the production library and the separate approval for Episode 1.

## Ask Codex

Try voice when available or type the same prompt.

> Prepare a tutorial in a fresh local review folder. Start with a result, show the comparison and follow its evidence. Use the recorded dashboard actions and editor clips. Check the captions, timing and chapters. Show me the draft and wait for approval.

See [Capture a dashboard comparison](capture/) to record a new example. Each export includes a review README with the MP4 fingerprint and review status.

## Reproduce a local edition

Run from the repository root with Python 3.11, Pillow, DejaVu Sans, FFmpeg and FFprobe. The test creates a small example with synthetic fixtures and requires no study archive.

```sh
export PYTHONPATH=workbench
python -m unittest inspecta_scp.reporting.video.test_video
```

[Episode 1](examples/episode_01/) supplies the production instructions. Its private source recordings and audio stay in the local media kit. Set KIT to the parent of its assets folder. Check the saved assets before rendering.

```sh
PROJECT=workbench/inspecta_scp/reporting/video/examples/episode_01
MANIFEST="$PWD/$PROJECT/SHA256SUMS"
(cd "$KIT" && sha256sum -c "$MANIFEST")
python -m inspecta_scp.reporting.video "$PROJECT" reports/video-review --assets "$KIT"
```

Review tutorial.mp4, transcript/english.srt, transcript/chapters.txt and transcript/timeline.json in the new folder. The renderer checks the finished streams and decodes the video. Review the highlighted lines against the dialogue before approving publication.

## Adapt a tutorial

See [capture instructions](capture/README.md) to prepare new dashboard and editor views. Copy the three JSON files into your own project. Asset paths resolve under the project directory by default. Pass `--assets` to use a separate media directory.

- **episode.json** orders the cues. Each has a scene and chapter. Use pause in seconds for silent cards. Give a spoken cue a speaker, text and audio path to a mono 24 kHz 16-bit WAV. For dashboard views, provide a 1600 × 900 frame. The optional sequence lists pairs of the fraction of cue time elapsed and the replacement image path. The lower 148 pixels are reserved for captions.
- **cards.json** maps scene names under cards to title, category and up to four short lines. Use hints for prompts. The optional footer, credit and prompt fields set the series and speaker labels.
- **clips.json** maps each editor scene to file, sha256, two labels and marks. Each mark contains the start and end seconds within the clip followed by x, y, width and height in pixels. Keep the cues for one recording together. Use 1600 × 690 footage at 10 frames per second. Supply an empty object for a tutorial without editor footage.

For new synthetic voices, install kokoro-onnx 0.4.9 and set KOKORO_DIR to the local directory containing kokoro-v1.0.int8.onnx and voices-v1.0.bin. Add `--synthesize` to generate WAV files. The optional spoken field controls pronunciation. Set voices and speed in cards.json to override the defaults. Check the timing again when the dialogue changes.
