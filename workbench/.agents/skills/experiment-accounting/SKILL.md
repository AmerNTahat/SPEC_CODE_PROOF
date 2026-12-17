---
name: experiment-accounting
description: Account for Workbench K, K0 and K+ experiments, DASC productivity, token repricing, elapsed engineering time, tests and source-line inventories.
---

# Experiment accounting

Start at the SPEC_CODE_PROOF root. Run the existing offline Python adapter with the project environment.

```bash
PYTHONPATH=workbench .venv/bin/python workbench/examples/experiment_accounting.py --out <new-directory>
```

For all six interactive views use the same environment and run workbench/examples/study_dashboard.py with a fresh directory under reports/review. Keep archived campaigns read-only. Regeneration requires no model calls. Use the local desktop registration option only when editor activation is requested.

## Compare a fixed endpoint

Read the current experiment protocol and ledger. Preserve original arm identifiers. Compare matched English inputs, checkpoints, revision and allowances. Label inherited repairs, changes in inputs, provider interruptions and human assistance. A candidate rejected by a parser can still contain source lines. Keep implementation, proof, tests, runtime observation and human approval separate. Count distinct requirements and disclose splits, assumptions and outstanding claims. Never total overlapping denominators.

Apply DASC 2026 section V, equations 6–8. Coverage is verified units divided by declared targets. Throughput is verified units per elapsed wall minute. Divide full measured context tokens or USD by verified units. Keep failed attempts. For zero completions leave unit cost undefined. Record acquisition cost once in a complete adjusted run. For separately recorded costs label any amortization horizon and add acquisition divided by that horizon to use cost. Compare partial successes on common units.

## Pricing and time

When asked to update prices or price a specified model, check official OpenAI model and Codex pricing documentation at https://openai.com/api/pricing/ and https://developers.openai.com/codex/pricing/ for that model, date, billing basis, tier and long-context thresholds. Distinguish API-equivalent estimates, Codex credits and subscription charges. Preserve DASC Table II's historical illustration separately. Record rate provenance. If rates are unsupported or usage incomplete, leave full cost unknown. Never silently substitute a model. For a single uniform USD per million tier, pass --rates with a JSON object containing model, source, as_of, tier, uncached, cached and output. Use per-call pricing for mixed tiers. Workbench input includes the cached subset. Do not add reasoning tokens a second time.

For each candidate record English input start, SysML/GUMBO, generation, verification, repairs, build, first readiness and observation end. Use linked, timezone-aware timestamps from the same trajectory for full elapsed time. Include waits in wall time and identify them separately. Sum active stages only when nonoverlapping. Never add nested intervals, reused prefixes, unrelated continuations or post-readiness observation to time-to-ready. Report known stages and missing timestamps. Use the archived November source census and its hashes. GUMBO and verus! are overlapping source subsets, not proof coverage.

The dashboard adapter defaults to the dated 2026-12-16 GPT-6 Astra example. Verify the selected model and refresh the card on request. Record max_input_per_request and cache_write alongside the three rates. Do not reuse the short-context card for a long-context request. The adapter stops if a receipt includes separate cache writes. Reconcile those categories before pricing a future run.
