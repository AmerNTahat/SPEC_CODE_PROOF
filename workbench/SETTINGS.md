# INSPECTA-SCP workspace settings

Open **Settings** to edit Learning and Project/User assistance, wall-clock seconds and token defaults. **Save settings** persists values in the current workspace SQLite/evidence store. **Cancel changes** restores the last loaded saved values. **Reset defaults** fills the form with built-in defaults; save to apply. Unsaved edits survive tab navigation but are not persisted across a browser refresh.

New setup precedence: built-in defaults → saved workspace defaults → project profile → explicit setup edits. Profiles may deliberately override saved defaults. Project setup shows the resolved configuration before preparing a run; Learning shows effective inspection limits. Existing runs, campaign time/tokens, approval records and evidence are unchanged. Saving settings never authorizes paid work, relaxes gates or changes a release.

Use the same state directory in CLI and UI. With the repository environment:

```bash
PYTHONPATH=workbench .venv/bin/python -m inspecta_scp.cli --state-dir .scp-workbench/app --json settings show
```

The result contains `revision`, `values`, `factory`, and precedence. Copy only the `values` object to a JSON file to edit. Then use the exact revision returned by `show`:

```bash
PYTHONPATH=workbench .venv/bin/python -m inspecta_scp.cli --state-dir .scp-workbench/app --json settings save --input /path/to/settings-values.json --expected-revision REVISION
PYTHONPATH=workbench .venv/bin/python -m inspecta_scp.cli --state-dir .scp-workbench/app --json settings reset --expected-revision REVISION
PYTHONPATH=workbench .venv/bin/python -m inspecta_scp.cli --state-dir .scp-workbench/app --json resolve --config workbench/profiles/isolette-upgraded.check.json
```

CLI reset applies immediately. Both UI and CLI reject stale saves so one client cannot silently overwrite another. UI preparation also rejects a changed settings revision and requires refreshing/resolving again. Settings are scoped to the selected workspace, not a global machine configuration.

Full gate evidence and golden-coverage limitations are in **Runs & results**. **Rulebooks** holds learned versions, lessons and scoped acceptance/transfer summaries. **Review & publish**, **Data assignments**, and **Repair memory** remain visible. Review and publication are distinct; scoped acceptance does not create a frozen release. Workflow source credit remains with the applicable KSU/Loonwerks guides. Storage/retention controls follow in U05; nothing is deleted by these preferences.
