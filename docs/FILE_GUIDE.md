# Workbench file guide

[Project README](../README.md) · [Reusable reporting library](../workbench/inspecta_scp/reporting/README.md) · [Study dashboards](dashboard/)

This guide covers the 49 files added alongside the 13 reporting library files in the December 2026 release work. Each filename opens its source. The numbers follow the release inventory.

## Where to start

- **Build a comparison for another study.** Start with the reporting library example, then follow files 18 and 20 to connect a study to the dashboard.
- **Audit a result.** Use files 4 and 10 to locate the underlying evidence, file 5 to understand the review decision and files 7–8 to inspect qualification.
- **Explain unit cost.** Read file 46 for the counting rules, file 14 for the calculation and file 36 for the zero-completion case.

The public dashboards contain recorded summaries. Rebuilding the original studies requires their source and evidence archives. Read the runtime scripts before launching them. They depend on a configured campaign and can write new reports.

## Workbench modules

| # | File | What it does | When to use it |
| ---: | --- | --- | --- |
| 1 | [`application_results.py`](../workbench/inspecta_scp/application_results.py) | Reads test and browser receipts and checks their links to logs. | Investigate whether a displayed application check still matches the recorded run. |
| 2 | [`approved_comparison.py`](../workbench/inspecta_scp/approved_comparison.py) | Applies reviewed property additions to an architecture comparison. | Check which approved differences the graph comparison allows and which still fail. |
| 3 | [`browsing.py`](../workbench/inspecta_scp/browsing.py) | Builds paginated indexes for the evidence browser. | Find records without triggering qualification or changing acceptance. |
| 4 | [`engineering_progress.py`](../workbench/inspecta_scp/engineering_progress.py) | Connects model and implementation revisions to component, runtime and system results. | Check whether a changed Rust source invalidates an earlier result. |
| 5 | [`evidence_review.py`](../workbench/inspecta_scp/evidence_review.py) | Tracks review proposals, scores, exclusions, repairs and decisions. | Inspect the accepted scope and outstanding obligations after a partial review. |
| 6 | [`jobs.py`](../workbench/inspecta_scp/jobs.py) | Persists and schedules authorized continuations across browser sessions. | Inspect queued, interrupted or cancelled work before requesting a retry. |
| 7 | [`qualification.py`](../workbench/inspecta_scp/qualification.py) | Freezes a scoped evidence snapshot and records signing and verification outcomes. | Identify the exact rule bundle, scope and approvals covered by a receipt. |
| 8 | [`qualification_verify.py`](../workbench/inspecta_scp/qualification_verify.py) | Checks signed qualification envelopes and evidence bindings independently of the Workbench database. | Validate a bundle against the expected trust policy and check the scope totals. |
| 9 | [`retention.py`](../workbench/inspecta_scp/retention.py) | Measures storage and previews retention preferences and protected records. | Review space usage and dependencies without deleting evidence. |
| 10 | [`review_files.py`](../workbench/inspecta_scp/review_files.py) | Resolves review link IDs to read-only files through recorded source history. | Trace a review to English inputs, model revisions or repair files. |
| 11 | [`scoped_rulebooks.py`](../workbench/inspecta_scp/scoped_rulebooks.py) | Tracks approvals for selected rulebooks against named sets of checks. | Determine which scopes are eligible for approval and where coverage is partial. |
| 12 | [`settings.py`](../workbench/inspecta_scp/settings.py) | Validates and stores workspace defaults for future runs. | Check how a profile or explicit override affects the next setup. |

## Dashboard and study generators

| # | File | What it does | When to use it |
| ---: | --- | --- | --- |
| 13 | [`astra-standard-2026-12-16.json`](../workbench/examples/astra-standard-2026-12-16.json) | Records the dated model, tier and illustrative token rates. | Identify the pricing assumptions behind a cost comparison. |
| 14 | [`experiment_accounting.py`](../workbench/examples/experiment_accounting.py) | Reads archived receipts and builds time, token, completion and source tables. | Separate the shared model checkpoint from later continuation costs. |
| 15 | [`isolette.py`](../workbench/examples/isolette.py) | Builds Isolette views from the archived regulator models and repair history. | Distinguish inherited work from an independent baseline. |
| 16 | [`producer.py`](../workbench/examples/producer.py) | Builds the Producer–Consumer views from the archived experiment pair. | Check the stopping reason before interpreting the comparison. |
| 17 | [`sng_report.py`](../workbench/examples/sng_report.py) | Assembles the Simple Network Guard comparison from models, contracts, tests and review records. | Trace a functional case to its English source and proof evidence. |
| 18 | [`sng_views.py`](../workbench/examples/sng_views.py) | Constructs the Original Resources versus K+ and K versus K+ views. | Choose between auditing reconstruction and comparing retained knowledge. |
| 19 | [`sng_workspace.py`](../workbench/examples/sng_workspace.py) | Builds an SNG evidence workspace and local report exports. | Prepare source navigation for an IDE demonstration with the archive present. |
| 20 | [`study_dashboard.py`](../workbench/examples/study_dashboard.py) | Combines all three studies, accounting tables and navigation into six linked views. | Generate a fresh dashboard directory from the complete historical inputs. |

## Runtime and browser checks

| # | File | What it does | When to use it |
| ---: | --- | --- | --- |
| 21 | [`run_isolette_scope_runtime.py`](../workbench/tests/run_isolette_scope_runtime.py) | Builds the selected Isolette candidate and observes the QEMU console for a bounded interval. | Inspect startup and anomalies. The observation cannot establish physical timing. |
| 22 | [`run_isolette_system_verification.py`](../workbench/tests/run_isolette_system_verification.py) | Runs generated Isolette composition conditions with the offline Verus worker. | Inspect which system obligations were checked under component assumptions. |
| 23 | [`run_resumption_pc_runtime.py`](../workbench/tests/run_resumption_pc_runtime.py) | Builds the resumed Producer–Consumer candidate and records QEMU console activity. | Check execution progress. Console activity alone cannot prove payload delivery. |
| 24 | [`run_review_files_browser.py`](../workbench/tests/run_review_files_browser.py) | Exercises review file navigation in Firefox using synthetic responses. | Check the browser interface independently of a live campaign. |

## Automated tests

| # | File | What it does | When to use it |
| ---: | --- | --- | --- |
| 25 | [`test_application_results.py`](../workbench/tests/test_application_results.py) | Checks missing receipts and changed source or log fingerprints. | Confirm that stale application results lose credit. |
| 26 | [`test_approved_comparison.py`](../workbench/tests/test_approved_comparison.py) | Exercises exact approved property additions and unexpected graph changes. | Ensure approval cannot silently excuse a new edge. |
| 27 | [`test_browsing.py`](../workbench/tests/test_browsing.py) | Checks that browsing stays read-only and avoids expensive validation. | Confirm an index entry cannot count as acceptance. |
| 28 | [`test_campaign_time_supersession.py`](../workbench/tests/test_campaign_time_supersession.py) | Tests replacement time allowances and duplicate extensions. | Verify that a reissued allowance counts once. |
| 29 | [`test_engineering_progress.py`](../workbench/tests/test_engineering_progress.py) | Checks source changes and separate counts for component, dependency and test results. | Investigate apparent proof credit after a model revision. |
| 30 | [`test_evidence_review.py`](../workbench/tests/test_evidence_review.py) | Exercises partial decisions, exclusions and mandatory obligations. | Verify that partial acceptance preserves failed checks. |
| 31 | [`test_jobs.py`](../workbench/tests/test_jobs.py) | Tests approval, queueing, duplicate requests and worker claims. | Check that approval alone cannot launch a second job. |
| 32 | [`test_qualification.py`](../workbench/tests/test_qualification.py) | Exercises signatures, trust policies, modified evidence, transfer and revocation. | Verify that a modified bundle cannot retain qualification. |
| 33 | [`test_reporting.py`](../workbench/tests/test_reporting.py) | Generates reports with small synthetic inputs and invalid records. | Check export behavior without an experiment archive. |
| 34 | [`test_reporting_accounting.py`](../workbench/tests/test_reporting_accounting.py) | Tests elapsed time, token usage, pricing and physical source counts. | Check the cost per completed unit and the treatment of overlapping line counts. |
| 35 | [`test_reporting_desktop.py`](../workbench/tests/test_reporting_desktop.py) | Tests registered editor actions and file locations. | Verify that a selected line and a comparison reach the intended editor command. |
| 36 | [`test_reporting_rates.py`](../workbench/tests/test_reporting_rates.py) | Checks chart denominators and original versus approved scope. | Ensure zero completed tasks leave unit cost undefined. |
| 37 | [`test_reporting_studies.py`](../workbench/tests/test_reporting_studies.py) | Exercises report navigation, nested evidence and comparison links. | Check linked Markdown and JSON previews with synthetic files. |
| 38 | [`test_retention.py`](../workbench/tests/test_retention.py) | Tests retention preferences and protections for active or pending work. | Verify that protected records remain visible in storage previews. |
| 39 | [`test_review_files.py`](../workbench/tests/test_review_files.py) | Checks source links, read-only access and unchanged approval fingerprints. | Ensure opening evidence cannot modify an approval. |
| 40 | [`test_scoped_rulebooks.py`](../workbench/tests/test_scoped_rulebooks.py) | Tests partial counts, batch approvals, stale requests and revocation. | Check that an approval applies only to its declared scope. |
| 41 | [`test_settings.py`](../workbench/tests/test_settings.py) | Tests persistent preferences and precedence across the API and CLI. | Verify that new defaults leave existing runs unchanged. |

## Workbench guides

| # | File | What it does | When to use it |
| ---: | --- | --- | --- |
| 42 | [`CONTINUATIONS.md`](../workbench/CONTINUATIONS.md) | Explains decisions and the separate step of dispatching work. | Choose whether to approve only or continue execution. |
| 43 | [`QUALIFICATION.md`](../workbench/QUALIFICATION.md) | Describes how the Workbench qualifies a particular rule bundle and scope. | Interpret a signed snapshot and its current verification status. |
| 44 | [`RETENTION.md`](../workbench/RETENTION.md) | Explains storage measurements, protection and retention previews. | Review what the storage dashboard includes. |
| 45 | [`SETTINGS.md`](../workbench/SETTINGS.md) | Describes assistance modes, time and token defaults. | Configure a new run and understand override precedence. |

## Experiment accounting skill

| # | File | What it does | When to use it |
| ---: | --- | --- | --- |
| 46 | [`SKILL.md`](../workbench/.agents/skills/experiment-accounting/SKILL.md) | Defines the DASC accounting workflow for K, K0 and K+ experiments. | Choose matched endpoints, count verified units and handle acquisition costs. |
| 47 | [`openai.yaml`](../workbench/.agents/skills/experiment-accounting/agents/openai.yaml) | Provides the skill display name, description and default prompt. | See how a user invokes the accounting workflow in Codex. |

## Supporting files

| # | File | What it does | When to use it |
| ---: | --- | --- | --- |
| 48 | [`review-guidance.json`](../workbench/review-guidance.json) | Maps review findings to explanatory documents and historical diagnoses. | Find background on integration constraints or assumption propagation. |
| 49 | [`count_source_lines.py`](../reports/review/source-line-counts-2026-11-08/count_source_lines.py) | Counts physical lines from an experiment manifest and checks source hashes. | Reproduce the original counting method with the archived directory layout. For this repository’s own size, use [the Workbench counter](count_workbench.py). |
