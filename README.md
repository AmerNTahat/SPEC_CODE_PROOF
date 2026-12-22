# INSPECTA / SCP Workbench

**Can you trace a requirement from one English sentence to a line of Rust and the proof that checks it?** INSPECTA / SCP Workbench is a reusable Python library and interactive workspace for that engineering task. Build SysML v2 models, formalize behavior with GUMBO, and inspect generated code and Verus results side by side. Run the same task with and without lessons from earlier projects to see what changed, what passed and what it cost.

[49-file guide](docs/FILE_GUIDE.md) · [Browse the six dashboard summaries](docs/dashboard/) · [Explore the reporting library](workbench/inspecta_scp/reporting/README.md) · [Manual setup](#manual-setup-and-checks)

## Workbench at a glance

**9,500 lines across 63 reusable source files** make up the core Python package and reporting library. The reporting library includes its own JavaScript and CSS. The full Workbench also includes the interface, examples, test suite and bundled helpers.

[![Workbench statistics showing 9,500 reusable lines and 17,395 total source lines across 162 files](docs/images/workbench-statistics.png)](docs/dashboard/workbench.html)

<details>
<summary>Source counts by component and how to reproduce them</summary>

| Workbench component | Files | Source lines |
| --- | ---: | ---: |
| Core Python package | 51 | 8,255 |
| Reporting library | 12 | 1,245 |
| Web interface | 3 | 790 |
| Architecture adapter and environment setup | 2 | 50 |
| Study examples | 7 | 1,111 |
| Tests and validation scripts | 84 | 5,787 |
| Bundled helpers | 3 | 157 |
| **Total** | **162** | **17,395** |

[Source snapshot d16c5de](https://github.com/AmerNTahat/SPEC_CODE_PROOF/tree/d16c5dea93f8d5d9ecb33d0d991f929680ea8c8b/workbench) · Run `python docs/count_workbench.py` after setup to count the checked-out commit, or pass `d16c5de` in a full clone to repeat this snapshot.

The [counter](docs/count_workbench.py) counts each physical line with source content once, including docstrings and excluding blank and comment-only lines. It scans tracked Python, TypeScript/TSX, JavaScript, CSS, HTML, Scala script and shell sources under `workbench/`. Documentation, configuration, generated dashboard exports and the historical experiment counter outside this directory are excluded. These figures describe software size. Proof coverage is reported separately.

</details>

## [SCP Workbench · Episode 1 · 13 min 30 s](https://raw.githubusercontent.com/AmerNTahat/SPEC_CODE_PROOF/inspecta-scp-workbench-20260922/docs/video/scp-episode-1.mp4)

[![Sage and Vera compare the guard’s GUMBO contracts side by side in CodeIVE](docs/video/scp-episode-1.png)](https://raw.githubusercontent.com/AmerNTahat/SPEC_CODE_PROOF/inspecta-scp-workbench-20260922/docs/video/scp-episode-1.mp4)

Follow a requirement from English to Rust, inspect what changed between runs, and trace a release decision to its evidence. Sage and Vera use the local Workbench dashboards in a scripted conversation with synthetic voices.

| Start | What to look for |
| --- | --- |
| 00:56 | **Simple Network Guard** — See how the guard caps a restricted payload of 150 at 100. Compare the contract, Rust implementation and boundary tests. |
| 04:26 | **Isolette** — Compare the revised model with the original material and the previous revision, then follow it into Rust. |
| 08:52 | **Producer and Consumer** — Check how the producer’s guarantee satisfies the consumer’s assumption. |
| 10:20 | **Accounting** — Read token costs alongside completed tasks, test results and runtime observations. |
| 11:42 | **Human review and release** — Trace a rule fingerprint, check who authorized testing and find the human release decision. |

[Download MP4 · 74.3 MB](docs/video/scp-episode-1.mp4) · [English captions](docs/video/captions/scp-episode-1.en.srt) · [All nine chapters](docs/video/scp-episode-1.chapters.txt)

Try asking Sage by voice while you inspect a change. “Which requirement explains this difference?” or “Who approved this release, and what did the approval cover?” A human supervisor can review the evidence, request an edit or delegate a check to another person or agent. The supervisor decides what to release.

### Approval status

The SCP Workbench Reporting and Media Agent generated Episode 1. The project owner reviewed and approved this 13:30 edition for publication on December 22, 2026.

## [Watch the dashboard demo · 7 min 16 s](https://raw.githubusercontent.com/AmerNTahat/SPEC_CODE_PROOF/inspecta-scp-workbench-20260922/docs/video/dashboard-tour.mp4)

[![Watch the tutorial showing the same SNG guarantee side by side in CodeIVE](docs/video/compare.png)](https://raw.githubusercontent.com/AmerNTahat/SPEC_CODE_PROOF/inspecta-scp-workbench-20260922/docs/video/dashboard-tour.mp4)

Where does a Restricted payload of 150 become 100? Follow a new user and a guide through the SNG dashboard. They compare GUMBO guarantees in CodeIVE, jump to the Rust assignment and check the Verus condition that requires the cap. Two scripted synthetic voices walk through the controls, proof scope and cost per completed task.

[MP4 · 10.4 MB](docs/video/dashboard-tour.mp4) · [English captions](docs/video/dashboard-tour.en.srt) · [Chapter markers](docs/video/chapters.txt) · [Create your own demo](demos/README.md)

| Start | Chapter |
| --- | --- |
| 00:00 | Choose a study and comparison |
| 00:37 | Filter findings and expand a row |
| 01:08 | Preview a guarantee and compare both files in CodeIVE |
| 03:06 | Find the English requirement for a Restricted payload above 100 |
| 03:33 | Choose **Compare** for the K+ Filter and follow Rust and Verus side by side |
| 04:58 | Check component proofs, delivery evidence and human approval |
| 05:28 | Read convergence charts and costs within budget |

If your browser downloads the video, open it in a local player. The recording shows the configured local workspace. The public dashboard includes the comparison summaries and charts. The [demo library](demos/README.md) includes an offline example for the source previews.

## Start with Codex

1. **[Install Codex CLI](https://developers.openai.com/codex/cli/)** on Linux. To match the environment used for this README, use **Codex CLI 0.178.0** if available. Check with `codex --version`. This identifies the client. Record the model revision separately for experiments.
2. **Start Codex** in the folder where you want a new checkout. Run `codex` and sign in.
3. **Paste this request** and review any installation prompts.

> Clone https://github.com/AmerNTahat/SPEC_CODE_PROOF.git using branch `inspecta-scp-workbench-20260922` into a new directory. Start at the root README’s “Manual setup and checks” and consult workbench/README.md. Reuse compatible tools. Create a Python 3.11+ virtual environment, install dependencies, build the frontend and run onboard, doctor and the reporting tests. Report the commit, versions, failures and skips. Start the Workbench and show me the private local URL. Ask before system changes. Do not start paid experiments.

**Optional voice walkthrough.** In a [supported Codex CLI session](https://developers.openai.com/codex/cli/slash-commands/), type `/voice` or press F8. Try asking, “Open the SNG dashboard. Show the K and K+ charts and explain which run reached the checkpoint.” Use `/voice stop` to finish. If audio is silent, check microphone permissions and the selected input and output devices. Device names in the local `[audio]` settings are machine-specific. The same prompts work as text.

## Three ways to evaluate the Workbench

| Goal | What to try | What to check |
| --- | --- | --- |
| Artifact availability | Open `docs/dashboard/index.html` locally, without starting an experiment. | Switch between three studies and two comparisons per study. Expand an English requirement and inspect the recorded outcome. |
| Reusability | In the Workbench, apply frozen rules in User Mode or define a training split in Learning Mode. Follow the [reporting library example](workbench/inspecta_scp/reporting/README.md) to create a dashboard for your own case. | Export HTML and ODT from the same reviewed data. Check that the new HTML displays your own comparison labels, evidence and chart values. |
| Reproducibility | Recount the Workbench source below and run the reporting tests. To repeat study results, obtain the historical input and evidence archive, pinned tools, rules and budgets. | Compare the counts, checkpoint outcomes, costs and stopping reasons. The public summaries alone cannot reproduce the full campaigns. |

## Explore the experiments

![Simple Network Guard dashboard comparing rules off and rules on, with checkpoint outcomes, calls and token counts](docs/images/sng-dashboard.png)

**Try the Simple Network Guard (SNG) example.** Both runs used the same English requirements and design guidance. K (rules off) exhausted six repairs without passing the model checkpoint. K+ (rules on) passed on call five. Only K+ continued to the approved release under additional allowances. The six component cases belong to that continuation.

### Explore the dashboard

In the downloaded artifact, open `docs/dashboard/index.html` in a browser. GitHub's source viewer displays HTML as code. The HTML reports can be read without a model call. The screenshot shows the full local workspace. Preview, Compare and editor actions require the separate evidence tree and local registration.

1. Select **SNG → K vs K+ → Show charts**. Compare completed tasks before comparing cost per task. With zero completions, the unit cost is undefined.
2. Switch to **Original Resources vs K+** and search for `Req_R_2.a`. Expand the row to read the requirement and comparison.
3. Trace a Restricted payload of 150. The Gate forwards 150 and the Filter caps it at 100. The component proof covers the transformation. The recorded receiver activity alone cannot establish delivery of that particular payload.

## Manual setup and checks

Start from a new directory. The verification profiles retain historical Sireum paths. Adjust a local copy before attempting tool checks.

```bash
git clone --branch inspecta-scp-workbench-20260922 --depth 1 https://github.com/AmerNTahat/SPEC_CODE_PROOF.git
cd SPEC_CODE_PROOF
git rev-parse HEAD
python3.11 -m venv .venv
. .venv/bin/activate
python --version
python -m pip install -r workbench/requirements.txt Pygments==2.19.2
(cd workbench/frontend && npm ci --ignore-scripts --no-audit --no-fund && npm run build)
./inspecta-scp onboard
./inspecta-scp --json doctor
PYTHONPATH=workbench python -m unittest discover -s workbench/tests -p 'test_reporting*.py'
./inspecta-scp ui
```

Substitute your Python 3.11+ executable if it has a different name. Open the private loopback URL printed by the launcher. Keep the session token private. The frontend build should create `workbench/frontend/dist/app.js`. Check the doctor output for missing engineering tools before running verification.

**Revision note.** This branch includes the original four archived scripts. The earlier `v1.0-experimental` tag omits them. The historical counter retains its original local root and the runtime scripts expect a configured campaign, Docker toolchain and generated inputs. The standalone Workbench size counter above reads Git directly.

## Verify a model offline with additional inputs

Read the [Workbench setup and tool requirements](workbench/README.md). The Producer–Consumer check needs its 16 model inputs, the matching Sireum installation and working Linux bubblewrap isolation. Resolve local tool paths against the pinned version and hash. Preserve the original profile and use a local copy in the same directory if paths differ.

```bash
./inspecta-scp --json resolve --config workbench/profiles/producer-consumer.check.json
./inspecta-scp --json check --offline --config workbench/profiles/producer-consumer.check.json
```

Use the local profile filename in both commands if applicable. This example checks parsing and types. Report missing tools and skipped gates explicitly.

## Regenerate the reports with the historical archive

The [reporting library](workbench/inspecta_scp/reporting/README.md) supports HTML and ODT exports. Rebuilding all six views requires the included `count_source_lines.py`, the separate historical evidence tree and accounting records at their expected paths. With those present, run the following from the repository root, using a new output directory.

```bash
PYTHONPATH=workbench .venv/bin/python workbench/examples/study_dashboard.py reports/rebuilt-demo --rates workbench/examples/astra-standard-2026-12-16.json
```

Open `reports/rebuilt-demo/index.html`. Compare each view with its archived counterpart. The dated rate card provides illustrative costs. A fresh model experiment requires explicit authorization, a model revision, a frozen data split, time and token allowances, and a repair limit. Record any differences from the original configuration.

**Validation status** · With the original counter present, a local isolated copy passed onboarding and 19 of 19 reporting tests using Python 3.11.11. The frontend compiled using cached npm dependencies. Clean-clone installation, offline tool execution and complete dashboard regeneration still need independent validation.

[Learning workflow](workbench/LEARNING_WORKFLOW.md) · [Data preparation](workbench/DATA_PREPARATION.md) · [Validation pipeline](workbench/VALIDATION_PIPELINE.md) · [License](LICENSE)
