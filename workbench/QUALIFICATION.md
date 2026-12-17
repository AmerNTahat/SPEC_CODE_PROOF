# Scoped rulebook qualification

The `qualification` service freezes a supervised evidence review for an exact
combined rule bundle and named example. Preparing a snapshot grants no approval.
It preserves the original observations, mapped obligations, assumptions, source
and tool digests, architecture snapshots, contract-feature comparison, repair
lineage, applicable curated golden disclosures, exclusions and human decisions.
An excluded obligation receives no passing credit. English-requirement coverage
remains unknown when the recorded inventory is gates or generated contracts.

Qualification requires current task/scope decisions, every included declared
check, nonempty passing formal evidence, architecture correspondence and a
configured contract-feature cosine-distance criterion (at most 0.3). The
independent adapter checks the graph's typed directed bijection and recomputes
the comparison. Similarity does not establish semantic equivalence. Mapped
partial formal evidence can qualify while preserving the original failed gate;
the entire formal gate, parser and architecture/similarity cannot be waived.

Run-record attestations retain their original protocol. Qualification uses DSSE
and in-toto Statement v1 with predicate
`urn:inspecta-scp:scoped-rulebook-qualification:v1`. Every packaged file is a
SHA-256 subject. The independent verifier needs the bundle, external policy and
external public-key trust; it does not use the controller database. It checks
source/implementation/tool freshness against accessible retained dependencies,
identity bindings, approvals/exclusions and required check arithmetic. It checks
recorded proof/test observations rather than rerunning a solver or engineering
tool. Trusted-signing provenance remains part of the trust boundary.

The CLI workflow is:

```sh
./inspecta-scp qualification prepare --review REVIEW_ID
./inspecta-scp qualification policy QUALIFICATION_ID > /trusted/policy.json
# Independently inspect the policy, then use a private key outside repo/state/source.
./inspecta-scp qualification create QUALIFICATION_ID --key /trusted/private.pem --policy /trusted/policy.json --output /trusted/bundle
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=workbench .venv/bin/python -m inspecta_scp.qualification_verify --bundle /trusted/bundle --policy /trusted/policy.json --trust /trusted/trust.json
```

`qualification create` performs a packaging self-check but does **not** authorize
publication. `qualification verify-and-record` checks independently supplied trust
and policy against the current controller snapshot and stores a content-bound
receipt. Trust JSON has `keys` and a positive integer `threshold`. There is no
HTTP signing endpoint, browser key entry or automatic production trust setup.

An incomplete signed record remains `INCOMPLETE` (standalone verifier exit 3),
invalid evidence exits 2, and accepted scoped qualification exits 0. Offline
decision freshness is relative to the externally supplied policy: an old policy
cannot discover a later revocation. Current controller inspection/publication
rechecks decisions and retained dependencies; changed/revoked evidence cannot
reuse an old receipt. This is local private trust, not certification or a SLSA
level claim.

Named transfer/regression comparisons use **two** separately attested current
qualifications. They require the same candidate bundle, reviewed training and
validation lineage, isolated generation/context receipts, exact generated output
identity and rule-application annotations. Transfer needs a distinct held-out
source and named task; regression needs the same English/reference and no loss
of included passing targets. Repeated runs, imported success labels and repaired
models without their own exact application provenance cannot qualify a pair.
An explicit comparison approval is required to reach
`ACCEPTED_AND_TRANSFERRED_FOR_NAMED_EXAMPLES` or
`ACCEPTED_REGRESSION_FOR_NAMED_EXAMPLE`. These describe named supervised examples,
not causal necessity, statistical generalization or universal transfer.

Scoped publication consumes current external verification receipts and a
separate exact release approval. It freezes a `scoped_release` with the named
examples and their retained qualification IDs. It is deliberately separate from
the unrestricted `release` consumed by User execution; existing independent
transfer requirements for that path remain enforced. Revocation does not erase
the frozen historical record, but prevents current consumption as accepted.

Retention pins qualification dependencies, verification bundles, policies, trust
and comparison/release provenance. Missing dependencies reduce current
verification availability; a summary is not a replacement for removed evidence.
Application tests use synthetic observations and ephemeral signing keys only.
They establish protocol/controller behavior, not any real rulebook qualification.
