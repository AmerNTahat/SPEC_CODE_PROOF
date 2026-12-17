# INSPECTA / SCP Workbench

**Experimental milestone · v1.0-experimental** — Includes six interactive summaries. Three historical runtime and verification scripts and the source-line counter are deferred for portability review. The original campaign data, local credentials and machine-specific editor registrations are excluded.

Follow an English requirement into a SysML v2 model, a GUMBO contract, generated code and verification evidence. Compare two runs of the same task to see whether retained engineering knowledge helped the model reach its checkpoint within budget.

![Simple Network Guard dashboard comparing rules off and rules on, with checkpoint outcomes, calls and token counts](docs/images/sng-dashboard.png)

**Try the Simple Network Guard (SNG) example.** Both runs used the same English requirements and design guidance. K (rules off) exhausted six repairs without passing the model checkpoint. K+ (rules on) passed on call five. Only K+ continued to the approved release under additional allowances. The six component cases belong to that continuation.

**Video walkthrough** · Planned 15-minute demonstration of the dashboard, source comparison and proof audit.

## Choose your evaluation

| Goal | What to do | Evidence of success |
| --- | --- | --- |
| Inspect the artifact | Open the local dashboard and select SNG, Isolette or Producer–Consumer. | Inspect six comparison views and expand requirements to read the recorded findings. |
| Reuse the software | Build the Workbench and run the reporting tests. | Open the UI, select User Mode for frozen knowledge or Learning Mode for training and validation. |
| Reproduce results | Use the recorded inputs, revisions, tool versions, budgets and rules for each study. | Compare regenerated checkpoint outcomes, proof counts, token totals and stopping reasons with the archived results. |

## Explore the dashboard

In the downloaded artifact, open `docs/dashboard/index.html` in a browser. GitHub's source viewer displays HTML as code. The HTML reports can be read without a model call. The screenshot shows the full local workspace. Preview, Compare and editor actions require the separate evidence tree and local registration.

1. Select **SNG → K vs K+ → Show charts**. Compare completed tasks before comparing cost per task. With zero completions, the unit cost is undefined.
2. Switch to **Original Resources vs K+** and search for `Req_R_2.a`. Expand the row to read the requirement and comparison.
3. Trace a Restricted payload of 150. The Gate forwards 150 and the Filter caps it at 100. The component proof covers the transformation. The recorded receiver activity alone cannot establish delivery of that particular payload.

## Set up with Codex

Use Linux with Git, Python 3.11 or newer, Node.js and npm. Reuse an existing working Codex CLI or follow the [official Codex CLI installation guide](https://developers.openai.com/codex/cli/). Run `codex --version` and record the CLI version separately from the experiment model ID.

Start Codex in a parent directory where you can create a new checkout. Sign in if prompted and give it this instruction.

> Clone https://github.com/AmerNTahat/SPEC_CODE_PROOF.git at tag v1.0-experimental into a fresh directory. Confirm the tag and commit before setup. If the tag is missing, stop and report it. Read the root README and workbench/README.md. Reuse compatible tools. Show me any missing prerequisites. Follow the manual setup below in an isolated environment. Run onboard, doctor, the reporting tests and the frontend build. Report each result and any skipped checks. Start the local UI and show me its private URL. Do not publish the URL, change system tools or launch a paid experiment.

## Manual setup and checks

Start from a new directory. The verification profiles retain historical Sireum paths. Adjust a local copy before attempting tool checks.

```bash
git clone --branch v1.0-experimental --depth 1 https://github.com/AmerNTahat/SPEC_CODE_PROOF.git
cd SPEC_CODE_PROOF
git rev-parse HEAD
python3.11 -m venv .venv
. .venv/bin/activate
python --version
python -m pip install -r workbench/requirements.txt
(cd workbench/frontend && npm ci --ignore-scripts --no-audit --no-fund && npm run build)
./inspecta-scp onboard
./inspecta-scp --json doctor
PYTHONPATH=workbench python -m unittest discover -s workbench/tests -p 'test_reporting*.py'
./inspecta-scp ui
```

Substitute your Python 3.11+ executable if it has a different name. Open the private loopback URL printed by the launcher. Keep the session token private. The frontend build should create `workbench/frontend/dist/app.js`. Check the doctor output for missing engineering tools before running verification.

Two source-count tests skip when the archived counter is absent. Restore the hash-matched counter to run them.

## Verify a model offline with additional inputs

Read the [Workbench setup and tool requirements](workbench/README.md). The Producer–Consumer check needs its 16 model inputs, the matching Sireum installation and working Linux bubblewrap isolation. Resolve local tool paths against the pinned version and hash. Preserve the original profile and use a local copy in the same directory if paths differ.

```bash
./inspecta-scp --json resolve --config workbench/profiles/producer-consumer.check.json
./inspecta-scp --json check --offline --config workbench/profiles/producer-consumer.check.json
```

Use the local profile filename in both commands if applicable. This example checks parsing and types. Report missing tools and skipped gates explicitly.

## Regenerate the reports with the historical archive

The [reporting library](workbench/inspecta_scp/reporting/README.md) supports HTML and ODT exports. Rebuilding all six views requires the original count_source_lines.py, historical evidence tree and accounting records at their expected paths. With those present, run the following from the repository root, using a new output directory.

```bash
PYTHONPATH=workbench .venv/bin/python workbench/examples/study_dashboard.py reports/rebuilt-demo --rates workbench/examples/astra-standard-2026-12-16.json
```

Open `reports/rebuilt-demo/index.html`. Compare each view with its archived counterpart. The dated rate card provides illustrative costs. A fresh model experiment requires explicit authorization, a model revision, a frozen data split, time and token allowances, and a repair limit. Record any differences from the original configuration.

**Validation status** · With the original counter present, a local isolated copy passed onboarding and 19 of 19 reporting tests using Python 3.11.11. The public snapshot omits that counter. The frontend compiled using cached npm dependencies. Clean-clone installation, offline tool execution and complete dashboard regeneration still need independent validation.

[Learning workflow](workbench/LEARNING_WORKFLOW.md) · [Data preparation](workbench/DATA_PREPARATION.md) · [Validation pipeline](workbench/VALIDATION_PIPELINE.md) · [License](LICENSE)
