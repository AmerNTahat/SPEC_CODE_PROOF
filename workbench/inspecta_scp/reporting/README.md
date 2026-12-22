# Offline comparison reports

Use this package from a Workbench adapter or a separate Python process. It needs Python 3.11+ and the standard library. It reads a prepared comparison and writes a new file. It never starts a campaign, changes review decisions or serves a network endpoint.

## Rebuild the SNG example

From the repository root, choose a fresh output directory. The commands below use a temporary directory. Keep the reports at their export location for relative links to work.

```bash
export PYTHONPATH="$PWD/workbench"
out=$(mktemp -d)
.venv/bin/python workbench/examples/sng_report.py "$out/SNG.json"
.venv/bin/python -m inspecta_scp.reporting "$out/SNG.json" "$out/SNG.html"
.venv/bin/python -m inspecta_scp.reporting "$out/SNG.json" "$out/SNG.odt"
```

Open the HTML in a browser. Select a property to see its evidence or search by requirement ID, test or clause. **Show charts** displays the counts. Writer displays all details and a numeric table for each chart. Both exports refuse to overwrite an existing file.

The SNG adapter checks archived hashes, clause counts, the directed mapping, test sources, Cargo logs and release records. Its prose interprets that specific historical experiment. Review the mappings and interpretation when changing the study revision. The adapter requires the original evidence tree.

## Use another experiment

Construct a dictionary from reviewed data and use the same exporter.

```python
from pathlib import Path
from inspecta_scp.reporting import export

report = {
    "title": "Example model",
    "subtitle": "Demonstration data",
    "summary": "The example has one unresolved review.",
    "baseline_label": "Reference",
    "candidate_label": "Revision",
    "metrics": [{"label": "Reviews", "value": "1", "note": "Pending"}],
    "charts": [{"title": "Checks", "labels": ["Reviewed"],
                "golden": [1], "candidate": [0], "note": "Example only"}],
    "sections": [{
        "title": "Inputs", "description": "Revisions under review",
        "rows": [{"label": "English source", "golden": "Reviewed",
                  "candidate": "Pending", "status": "open",
                  "detail": "Verify the English revision before acceptance.",
                  "links": []}]
    }]
}
export(report, Path("example.html"), root=Path.cwd())
```

Labels default to Golden and K+. Metrics, charts and links are optional. Chart values are nonnegative integer counts with one value per label. Each section needs at least one row. The four status values describe a row within its stated scope.

| Status | Meaning |
| --- | --- |
| match | The named comparison agrees. |
| extended | The candidate adds an explicit feature or check. |
| different | The compared artifacts or conditions differ. |
| open | Evidence or a decision is outstanding. |

Use links such as `{"label":"Protocol","href":"experiments/case/protocol.json"}`. Paths must point to existing files inside the supplied evidence root. The exporter embeds the prose and chart data and references evidence by relative path. It does not embed linked files. Review paths and content before distribution. Browser handling of local files depends on the configured viewer.

Run synthetic checks with `PYTHONPATH=workbench .venv/bin/python -m unittest discover -s workbench/tests -p test_reporting.py`.

## Local SNG workspace on Linux

Run this from the project root with a fresh output directory inside the project.

```bash
PYTHONPATH=workbench .venv/bin/python workbench/examples/sng_workspace.py reports/review/sng-local --install
```

Open SNG.html and select **Open workspace**. Allow Firefox to launch INSPECTA Evidence if prompted. **Preview** uses the embedded snapshot. Source links use CodeIVE for SysML, GUMBO, Rust and Verus, and Sireum IVE for Slang and Scala. **Compare** opens the golden source on the left and K+ on the right. Keep the workspace active because CodeIVE reuses the last window. The adapter orders adjacent same-name source pairs golden first.

The optional installation registers only the scp-evidence scheme. It requires the local Sireum distribution paths defined in opener.py and desktop-file-utils. Omit --install for preview-only use. Source files and their project paths are embedded in the local review. Keep the report private. Each installed action uses a random ID in ~/.local/share/inspecta-evidence and checks file hashes before opening. Regenerate in a new directory after moving the project or changing evidence. The standalone HTML exporter remains available without desktop integration.

Run all reporting tests with `PYTHONPATH=workbench .venv/bin/python -m unittest discover -s workbench/tests -p 'test_reporting*.py'`.

## Multi-study dashboard

Run from the project root with the project virtual environment (markdown-it-py 4). Use a new output folder for every build.

```bash
PYTHONPATH=workbench .venv/bin/python workbench/examples/study_dashboard.py reports/review/studies-local --install
```

Open index.html for learning impact or SNG.html for the SNG original resources. The top tabs keep the selected comparison when switching studies. Each adapter returns two comparison dictionaries. Links with compare=True pair with the preceding evidence of the same file type. Read study opens a local HTML rendering in another tab. Markdown links resolve relative to the source document. The reader renders archived ODT paragraphs and tables and can use a companion ODT for a plain-text study. The source remains available for review. Keep all report folders together. They contain private local evidence.

Omit --install for HTML and ODT generation without activating the editor links. The local editor handler must be installed for each new report ID. The same read-only workspace serves both views of each case.

## Engineering impact

The multi-study build uses Pygments and the pinned November 8 census script and manifests. Run the accounting CLI separately with `PYTHONPATH=workbench .venv/bin/python workbench/examples/experiment_accounting.py --out reports/review/new-counts`. Use a fresh output directory. Both commands accept a dated JSON rate card via `--rates`. See `workbench/.agents/skills/experiment-accounting/SKILL.md`. The web and ODT summaries show task outcomes, elapsed time where measured, distinct token categories and the scope of proof and test counts. Select Engineering impact or append #impact to a dashboard URL. The archive keeps shared libraries, C support and generated application code separate. Source lines within verus! include executable code.

The dashboard uses the archived GPT-6 Astra Standard API illustration dated 2026-12-16 in `examples/astra-standard-2026-12-16.json`. Recheck the model page before refreshing that card. The adapter checks each call for the short-context limit and stops on cache writes that would need separate charges. The price panel leaves incomplete usage unpriced. Select **Show charts** or append #charts to the URL. DASC Table II retains its own illustrative prices.

## Video tutorials

The [video library](video/README.md) turns dashboard views, recorded editor comparisons and narration into a chaptered tutorial. Explore the [Episode 1 example](video/examples/episode_01/) for the dialogue, captions and evidence prompts.
