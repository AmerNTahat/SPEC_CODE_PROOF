# Workbench demo library

A Researcher asks a question and Codex answers over real dashboard screenshots. Both use scripted synthetic voices. Firefox loads a fresh page for each cue, performs the specified action and checks the expected text before taking a screenshot. The result is a sequence of narrated stills with captions. No microphone, live agent conversation, paid inference or campaign is required.

[Published tutorial](../docs/video/dashboard-tour.mp4) · [Captions](../docs/video/dashboard-tour.en.srt) · [47-cue script](scripts/dashboard-tour-v2.json)

## Render the published walkthrough from a clone

Use Linux, Python 3.11+, Firefox with Marionette, and FFmpeg with libx264 and AAC. Run from the repository root. Use a fresh output folder every time. The neural version uses Kokoro. For the lightweight Flite version see the pilot below.

1. Install the neural dependencies in a separate environment.
2. Download the two model files linked under [neural voices](#new-user-tour-with-neural-voices) into a directory outside the repository and verify their checksums. Check the upstream terms before redistributing model files.
3. Set `KOKORO_DIR` to that directory. Prepare the example and render the video.

```sh
python3.11 -m venv .venv-demo
. .venv-demo/bin/activate
python -m pip install -r demos/requirements.txt
export KOKORO_DIR=/path/to/local/model-directory
python -m unittest demos.test_demo
python -m demos.prepare reports/tour-inputs
python -m demos demos/scripts/dashboard-tour-v2.json reports/my-tour --dashboard reports/tour-inputs
```

Open `reports/my-tour/demo.mp4`. The published cut used the original local workspace. The portable example copies the public summaries and restores the two relevant SysML snippets, the CodeIVE capture and the SNG accounting CSV. Preview works in the example. The desktop buttons are inert so viewers can follow the lesson without local editor registrations. Expect differences in layout from the published video. Rendering requires no paid model calls.

For a new project, copy a script, change the pages and cues, and point `--dashboard` at your own trusted dashboard folder. The editor and budget scenes in the revised tour are specific to SNG. Replace their evidence, selectors and hashes or use the generic views instead.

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

## Production plan

1. **Pilot, about 43 seconds.** Review the voices, caption size and tempo. Follow SNG from model effort through cost per task to the Restricted 150 example.
2. **GitHub introduction, under six minutes.** Start at the study index. Compare K and K+, expand a finding, show the chart, search a requirement and explain the human-approved scope. Repeat a short example in Isolette and Producer–Consumer. Check all names and paths before publishing.
3. **Research demonstration, 15 minutes plus 5 for questions.** Use the existing Workbench voice demo guide. Allocate five minutes each to convergence, the English-to-Verus trace, and the evidence audit. Reserve questions for equivalence, denominator choices and knowledge transfer. Capture IDE comparisons separately with reviewed local sources. This renderer handles the HTML dashboard only.
4. **Review.** Check the timeline against the input revisions, watch each transition, listen to both voices and verify the captions. Keep each approved script next to its source revision. Publish only approved exports.

## New user tour with neural voices

The [dashboard tour](scripts/dashboard-tour.json) uses a new user and a guide, 35 narrated captures and five MP4 chapters. Use the prepared example above or the full local workspace for the source controls. The original pilot still works with the public pages and Flite.

In a separate Python 3.11 environment install `kokoro-onnx==0.4.9`. Place [the quantized model](https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx) and [the voice bank](https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin) in one directory. The recorded run used these SHA-256 checksums.

```text
6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb  kokoro-v1.0.int8.onnx
bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d  voices-v1.0.bin
```

```sh
export KOKORO_DIR=/path/to/local/model-directory
python -m demos demos/scripts/dashboard-tour.json reports/new-user-tour --dashboard reports/tour-inputs
```

Use the `tour` layout for this script. Set `chapter` on every cue. Change chapters to create seek points. The `overview` view accepts a CSS selector in `target`. The `filter` view uses a finding value, and `collapsed`, `action`, `preview` and `pair` use the exact name of a row as their focus. For `action`, provide a zero-based item and select preview, editor or compare. The `expand` and `impact` views open the visible rows and the engineering tables respectively.

For an instructional recording, show the control before its result. Keep one example in view across changes, pause on both versions, then ask the viewer to apply the same steps to a second case. The orange outline, captions and split view are presentation overlays. The pair view reads the first two source excerpts from the dashboard's local previews and checks for a Compare link. Editor links are highlighted without launching an external process. Check the paired revisions and caption wording against the evidence before publication.

## Revised SNG tour • 5 minutes 50 seconds

Use [the revised script](scripts/dashboard-tour-v2.json) with the same neural voice setup and local dashboard. Choose a fresh destination.

```sh
python -m demos demos/scripts/dashboard-tour-v2.json reports/revised-tour --dashboard reports/tour-inputs
```

At 01:54 the tutorial uses a [CodeIVE capture](scripts/assets/sng-codeive.png) of the dashboard's registered comparison. K model 6 appears on the left and K+ model 4 on the right. The two files are both named SNG_Software.sysml. Line 88 and line 82 begin the same guarantee. The colored frames draw attention to the condition, output obligation and signed type. This scene reuses a recorded screenshot without launching an editor during replay. Recheck the paired source revisions, screen coordinates and capture digest when updating this scene.

At 04:20 the tour reads the SNG model checkpoint from the dated accounting CSV. The cost definition follows the verified-unit approach of Tahat et al., DASC 2026, section V, equation 8. The video uses infinity as a reporting convention for no completed task within budget. The zero-completion case has no measured finite cost per completion. Recorded expenditure remains finite. The later running-image result includes extra allowances. Keep both endpoints distinct.
