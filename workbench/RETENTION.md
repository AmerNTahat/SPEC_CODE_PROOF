# Storage and retention previews

The INSPECTA-SCP storage view measures the filesystem containing the Workbench state directory. Its free-space warning uses the real partition: warning below 20 GiB free or above 85% used; critical below 10 GiB or above 95% used. A working-space estimate reports whether a proposed byte allowance fits and whether it would leave less than 10 GiB. It reserves no space and authorizes no work.

Run retention is an append-only preference in the existing SQLite/content-addressed store. Choose workspace default, 7/30/90 days, a date, or **Keep**. A date includes that entire UTC day. Relative durations begin at the run's last recorded activity; defaults are 30 days for ordinary details and 14 days for failed or blocked runs. Saving requires the last observed revision, preventing one browser from silently replacing another client's choice. A preference never changes verification evidence or a run budget.

**Expiry only affects the preview. There is no deletion, compaction or upload function in this milestone.** The preview lists eligible run IDs, a bounded sample of files and estimated recoverable allocated bytes. All SQLite records/events/decisions, content-addressed objects, rulebooks and root configuration/result/summary/input-manifest JSON remain protected. It explicitly warns that full replay would not be guaranteed if a later approved cleanup removed detailed context.

The dependency review protects active/resumable runs, workers and unknown/unsettled model usage, queued/running/interrupted jobs, pending or approved decisions, kept runs, candidate/draft/release/qualification records and curated lessons. It follows immutable record references and run IDs transitively. All releases are conservatively protected; automatic pruning to the latest three releases per family is not enabled. Referenced shared run evidence and multiply linked files are not counted as reclaimable. Symlinks are never followed. Missing, changed, unreadable or over-budget dependencies stop eligibility rather than treating evidence as dispensable.

Category totals cover only registered state-owned run folders plus the state's `objects`, `models`, `cache` and `archives` directories. They do **not** describe the entire repository, external Rust targets, tools, database files or external drives. Missing categories are marked absent. Measurements stop after 20,000 entries or two scan seconds; dependency traversal has a separate three-second/32-MiB bound. Incomplete measurements are labelled lower bounds and affected run details stay protected. Logical/allocated totals can count hard links more than once, so the reclamation estimate excludes them. The existing external private campaign backup is not automatically rediscovered or opened; without a registered verification receipt, the view truthfully reports that no verified backup is registered with this state.

The cache preview evaluates modification age against seven days and allocated size against the provisional 10-GiB cap. It separates aged bytes from unprotected age candidates; qualification/retained evidence references, shared hard links, active/resumable runs, queued/interrupted jobs, unsettled calls and incomplete dependency/inventory checks override this classification. File modification age is only an inactivity heuristic. No cache files are scheduled for removal, and cache figures are separate from the run-detail reclaim estimate.

The release preview ranks the latest three approved publications by immutable insertion order within each explicitly declared `family` or `rulebook_family`. It reports pin and retained-run/release reference overrides. Existing records without family metadata are explicitly unclassified and protected; the implementation does not invent book lineage. Every release and its qualification evidence remains protected, including older releases outside the latest-three window. Release inventory has its own three-second/32-MiB/1,000-release bound. Missing family assignment/editing and any actual release pruning remain future reviewed work.

This preview does not reclaim caches, archives, shared evidence objects or Rust targets. Actual cleanup/archive execution belongs to a later reviewed U06 action, and external storage belongs to U07.

Backend interface:

```python
retention = Retention(store)
retention.dashboard()  # observations, run policies/protections and aggregate preview
retention.save(run_id, {"mode": "days", "days": 30}, expected_revision)
retention.save(run_id, {"mode": "date", "until": "2026-12-31"}, expected_revision)
retention.preview(run_ids=[run_id])  # selected-run eligibility; no mutation
retention.working_space(required_bytes=10 * 1024 ** 3)
```

The temporary-tree tests exercise policy conflicts, defaults/date/Keep, actual partition measurements, active/pending/qualified/shared protections, hard links, symlinks, inventory limits, stale and missing dependencies, and read-only previews. These are application checks, not engineering proof results.
