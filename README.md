# INSPECTA / SCP Workbench

**Can you trace a requirement from one English sentence to a line of Rust and the proof that checks it?** INSPECTA / SCP Workbench is a reusable Python library and interactive workspace for that engineering task. Build SysML v2 models, formalize behavior with GUMBO, and inspect generated code and Verus results side by side. Run the same task with and without lessons from earlier projects to see what changed, what passed and what it cost.

[49-file guide](docs/FILE_GUIDE.md) · [Browse the six dashboard summaries](docs/dashboard/) · [Explore the reporting library](workbench/inspecta_scp/reporting/README.md) · [Start with Codex](#start-with-codex)

## Workbench at a glance

At the linked source snapshot, **9,500 lines across 63 reusable source files** made up the core Python package and reporting library. The reporting library includes its own JavaScript and CSS. The full Workbench also includes the interface, examples, test suite and bundled helpers.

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

## Start with Codex

Use [Codex CLI](https://developers.openai.com/codex/cli/) on Linux. For a fresh checkout, open Codex in the parent folder and give it this prompt.

> Clone https://github.com/AmerNTahat/SPEC_CODE_PROOF.git on branch `inspecta-scp-workbench-20260922` into a new folder. Follow workbench/README.md. Check for compatible tools, set up Python 3.11 or later, build the frontend, and run onboarding, diagnostics and reporting tests. Ask before changing system software. Report the commit, tool versions, failures and skipped checks. Start the Workbench and open its private local URL. Use existing examples and avoid paid experiments.

For an existing checkout, start Codex in the repository and ask it to resume your review.

> Start the SCP Workbench from this checkout. Show me the available dashboards, then open Simple Network Guard and explain the first checkpoint.

### Use voice or type the same prompt

**We strongly recommend voice when available.** Speaking lets you keep your place in the model or code as you ask follow-up questions. Use [voice mode](https://developers.openai.com/codex/cli/slash-commands/) in a supported Codex session, or type any prompt below directly into Codex.

## Explore the experiments

![Simple Network Guard dashboard with checkpoint outcomes, calls and token counts](docs/images/sng-dashboard.png)

Start with the [public dashboard summaries](docs/dashboard/). K uses the agreed task inputs. K+ also draws on selected lessons. In the shared SNG comparison, K reached the repair limit after seven calls. K+ passed on call five with 42,502 fewer model tokens. An authorized continuation completed six more stages.

| Goal | Ask Codex |
| --- | --- |
| Read a result | “Open docs/dashboard/index.html locally. Show the K and K+ charts for SNG. Which checkpoint did each run reach, and what did each spend?” |
| Trace a requirement | “Find Req_R_2.a in Original Resources versus K+. Trace a restricted payload of 150 through the Gate and Filter. Which guarantee limits it to 100?” |
| Check a connection | “In Producer and Consumer, compare the producer’s output range with the consumer’s input range. What does the connection proof assume?” |
| Review an evolution cycle | “For [system], compare [earlier date] with [later date]. Show which lessons changed and which checks passed.” |
| Audit a decision | “Look up [fingerprint]. Show the rule revision, who authorized testing, and which human approved the release. Give me the source records.” |
| Delegate a check | “Ask a verification agent to investigate [finding]. Bring back the evidence for my review before changing the model.” |

The dated Isolette history, source previews, editor comparisons and approval lookups in Episode 1 use a local evidence workspace. For these tasks, ask Codex to identify the available records and any additional files it needs. A supervisor can review a change, edit it or delegate a check to a person or agent. The human supervisor decides what to release.

## Create reports and tutorials

The [reporting library](workbench/inspecta_scp/reporting/README.md) builds HTML dashboards and editable ODT reports. The [video library](workbench/inspecta_scp/reporting/video/README.md) combines narration, dashboard views, editor recordings, captions and chapters. The [Episode 1 example](workbench/inspecta_scp/reporting/video/examples/episode_01/) includes the dialogue and timing settings. Full reproduction requires the matching local media.

> Prepare a dashboard and an ODT report for [system] using [evidence folder]. Compare [baseline] with [revision]. Link each result to its source and list any checks that still need review.

> Draft a tutorial for [audience] using the Episode 1 example. Show [requirement] in the dashboard and compare the two source files. Give me the dialogue and a list of missing assets before recording.

## Approval status

**Episode 1 · Human-reviewed and approved.** The SCP Workbench Reporting and Media Agent generated the 13:30 tutorial. The project owner reviewed and approved this edition for publication on December 22, 2026.

**Video library and documentation update · Human-guided · Final human review is ongoing.** The [review convention](CONTRIBUTING.md) records the scope and status of each revision.

## Acknowledgments

Collins Aerospace, an RTX business, developed this work under INSPECTA in the DARPA PROVERS program. DARPA funded the work under contract FA8750-24-9-1000. The views expressed are those of the authors.

[Learning workflow](workbench/LEARNING_WORKFLOW.md) · [Data preparation](workbench/DATA_PREPARATION.md) · [Validation pipeline](workbench/VALIDATION_PIPELINE.md) · [License](LICENSE)
