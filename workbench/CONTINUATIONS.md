# Reviewed continuations

Approval and execution are separate actions. The browser and CLI use the same local SQLite state. “Approve only” records the exact decision and runs nothing. “Review next action” shows whether a bound continuation exists; “Approve and …” records the decision and queued job in one transaction. A receipt gives the durable job ID. A completed job may still report blocked/failed validation.

Supported next steps:

- `verify_run`: checks the existing READY snapshot using configured deterministic adapters. A paused run must be explicitly resumed first; resume does not renew its deadline.
- `validate_patch`: validates an exact reviewed provisional repair in isolation; original sources and original evidence are preserved.
- `refresh_evidence`: recalculates the recorded scope after an exclusion/acceptance decision. It runs no proofs or model.
- `development_repair`: one explicitly reviewed whole-task AI repair using the existing isolated proposal adapter, authorized campaign and shared attempt counters. It creates a new candidate/review; old exclusions do not carry and nothing is automatically accepted. The selected row supplies context; it does not restrict the model edit to that row. This implementation work made no live model calls.

The worker is a separate local process. Closing the browser or restarting the HTTP server does not erase the request. Dispatch is idempotent and each job has one owner; per-run locks prevent concurrent jobs editing run state. The worker revalidates exact approval, inputs, limits and repair history before work. Controller and campaign accounting remain authoritative. A queued job can be started or cancelled explicitly. Dead workers are marked INTERRUPTED, never automatically replayed. An interrupted controller run or unknown model reservation must first be reconciled; job recovery alone does not release reservations or reset budgets. Retrying a blocked/cancelled/interrupted request requires a fresh exact approval with a recorded reconciliation reason.

Revocation prevents future dependent starts. It does not undo completed work. Run pause/stop remains the control for an already running check. Paid generation is not a resumable broad Codex conversation: the pinned v0.155.1 proposal worker retains its original context isolation and tool restrictions. A Workbench job ID is the continuation identity.

Examples (replace identifiers):

```
./inspecta-scp --json jobs list
./inspecta-scp --json jobs show JOB_ID
./inspecta-scp --json jobs recover
./inspecta-scp --json jobs start QUEUED_JOB_ID
./inspecta-scp --json jobs retry BLOCKED_JOB_ID --reason 'Explain the correction/reconciliation'
```

`jobs start` runs in the invoking CLI process; HTTP dispatch launches the standalone worker. `jobs enqueue --run RUN_ID --request-key UNIQUE_KEY` saves a deterministic request without starting it. `jobs prepare --action reviewed-action.json` creates an exact continuation approval. `jobs approve-and-run` requires that approval's ID, digest, reviewer, unchanged action JSON and an idempotency key. Keys bind one action and cannot be reused for a different subject.

Reviewer text is attribution under the authenticated local application; it is not cryptographic proof of the person's identity. This remains a local application, not a multi-tenant authorization system.
