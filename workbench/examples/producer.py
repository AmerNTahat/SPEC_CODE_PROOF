"""Producer–Consumer dashboard views from the archived November pair."""

import csv
import hashlib
import json
from pathlib import Path

from sng_report import ROOT, check, read, row, section

EVAL = Path("experiments eval")
PAIR = EVAL / "paired_ksu_knowledge_2026-11-05"
CASE = EVAL / "producer_consumer_report_2026-11-06"
GOLD = Path("HAMR-agent-configuration-experiments/hamr-claude-training/examples/"
            "HAMR-SysMLv2-Rust-seL4-P-EDP-Prod-Cons-Example/sysmlv2/prod-cons/ProdCons.sysml")
IMPACT = Path("reports/review/impact-2026-12-15/Consolidated_statistics.csv")


def build():
    english = PAIR / "preparation/common/model_context/english.txt"
    provenance = EVAL / "experiment_provenance_2026-11-06/REPORT_TEXT.txt"
    trials = PAIR / "report/per_trial.csv"
    study = PAIR / "report/REPORT.md"
    review = PAIR / "evaluation/ENGLISH_REVIEW.md"
    release = CASE / "owner_release_2026-11-08/APPROVAL.json"
    graph = PAIR / "outputs/pair1-K+/evaluator_graph.json"
    off = PAIR / "outputs/pair1-K0/attempt-0/workspace/prod-cons/ProdCons.sysml"
    on = PAIR / "outputs/pair1-K+/attempt-2/workspace/prod-cons/ProdCons.sysml"
    data = {r["arm"]: r for r in csv.DictReader(read(trials).splitlines())}
    approval = json.loads(read(release))
    check(approval["release_status"] == "APPROVED_FOR_RELEASE" and
          approval["candidate_identity"]["model"]["sha256"] == data["K+"]["candidate_sha256"], release)
    for path, digest in [
        (GOLD, "3a644a6a465df26167cd8a5be4c4604120ee203309134b6b951620907be3ffcf"),
        (english, "d1ee2ff1ad6edbabaccd0b12f3f69ffbb932642b9e5541136febad43efb8de06"),
        (off, data["K0"]["candidate_sha256"]), (on, data["K+"]["candidate_sha256"]),
    ]:
        check(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path)
    mapping = json.loads(read(graph))
    check(mapping["status"] == "PASS" and mapping["left_vertices"] == mapping["right_vertices"] == 15
          and mapping["left_edges"] == mapping["right_edges"] == 32 and not mapping["names_compared"], graph)

    def view(learning):
        baseline = "K (Rules Off)" if learning else "Original Resources"
        model = row("SysML sources", "K0 attempt 0" if learning else "KSU reference",
                    "K+ attempt 2", "different" if learning else "match",
                    ("K0’s signed literals and function syntax failed parsing. K+ uses typed literals "
                     "and qualified processor bindings. K0’s graph remains unknown." if learning else
                     "The directed graphs match across 15 typed vertices and 32 edges. The comparison "
                     "ignores names and checks structure only."),
                    (baseline, off if learning else GOLD, 48 if learning else 68),
                    ("K+ model", on, 52), ("Graph", graph, 28), ("Source review", review, 12))
        model["links"][1]["compare"] = True
        results = [
            model,
            row("Model checkpoint", "4 failed, 1 unrun" if learning else "Reference only",
                "5/5 passed", "verified",
                "K+ passed parsing and typing, Slang/JVM generation, Logika integration, architecture "
                "capture and effective processor bindings. Graph comparison was separate.",
                ("Gate results", study, 18), ("Trials", trials, 2)),
            row("Connection proof", "0 verified" if learning else "No paired proof run",
                "1/1 verified", "verified",
                "Given equal output and input messages, Logika proved that 0–90 satisfies the "
                "consumer’s 0–100 assumption. Delivery, timing and implementation remain unproved.",
                ("Claim", PAIR / "report/integration_units.csv", 2), ("Scope", release, 22)),
            row("English checklist", "30/36 model · 1/2 workflow" if learning else "Source of the task",
                "36/36 model · 2/2 workflow", "approved",
                ("K0 had three failed and three unknown model items. Its textual matches lack typed semantics. "
                 if learning else "") +
                "The owner approved K+ source conformance on 8 November 2026. Checklist items overlap "
                "and count source evidence separately from proofs.",
                ("Checklist", review, 5), ("Owner decision", release, 36)),
        ]
        context = [
            row("English and revision", "Shared transcription" if learning else "KSU ProdCons.sysml",
                "Reconstructed task", "match" if learning else "different",
                "The controller transcribed KSU revision fa19fa25cadcb656bcb608f85b2b49687ae41cbd. "
                "Both configurations received the same English with the reference withheld. Later computation "
                "is unspecified.",
                ("Supplied English", english, 1), ("Revision and hashes", provenance, 195),
                ("Reference", GOLD, 27)),
            row("Knowledge available", "0 retained entries" if learning else "Previously seen example",
                "9 retained entries", "different",
                "Both configurations used gpt-6-astra via Codex 0.155.1, Slang/JVM, cvc5, 15 libraries and nine "
                "KSU guides. K+ reported five seed rules initially and named none in either repair. "
                "The study cannot isolate a rule’s effect or establish transfer to an unseen task.",
                ("Protocol and tool hashes", PAIR / "PROTOCOL.json", 7), ("Rule use", study, 45),
                ("Context", PAIR / "report/context_comparison.json")),
        ]
        if learning:
            context.append(row("Observed effort", "48,236 tokens · 57.86 s", "179,515 tokens · 210.19 s",
                               "open", "K+ ran first and completed two repairs. HTTP 429 blocked K0’s first "
                               "repair, leaving usage incomplete. The separate K0 follow-up also stopped "
                               "after five completed repairs and 305,087 measured tokens.",
                               ("Impact study", IMPACT, 8), ("Pair and follow-up", CASE / "REPORT.md", 26)))
        return {
            "title": "Producer–Consumer",
            "subtitle": "K vs K+ · Rules Off vs On" if learning else "Original Resources vs K+",
            "baseline_label": baseline, "candidate_label": "K+ (Rules On)" if learning else "K+",
            "summary": ("K+ reached the model checkpoint. HTTP 429 interrupted K0 before its first "
                        "repair completed. This single pair cannot establish savings or a causal benefit."
                        if learning else
                        "K+ matches the reference architecture and proves payload compatibility. "
                        "Owner approval covers the model and source review. Runtime behavior remains open."),
            "metrics": [
                dict(label="Checkpoint" if learning else "Architecture",
                     value="0/1 → 1/1" if learning else "Match",
                     note="One run per configuration. K0 was interrupted." if learning else
                          "15 vertices and 32 directed edges per model."),
                dict(label="K+ gates", value="5/5", note="Passed after two repairs."),
                dict(label="K+ source review", value="38/38", note="36 model and two workflow items."),
                dict(label="K+ proof", value="1/1", note="One distinct connection implication."),
            ],
            "charts": [dict(title="Satisfied source items", labels=["Model (36)", "Workflow (2)"],
                            golden=[30, 1], candidate=[36, 2], note="K0 counts include textual matches in rejected source.")
                       ] if learning else [dict(title="Architecture comparison", labels=["Typed vertices", "Directed edges"],
                            golden=[mapping["left_vertices"], mapping["left_edges"]],
                            candidate=[mapping["right_vertices"], mapping["right_edges"]],
                            note="The directed graph comparison passed. These counts describe structure. Delivery and timing require separate evidence.")],
            "sections": [
                section("Model and evidence", "Compare the archived SysML files and inspect the proof boundary.", results),
                section("Study design", "The November pair tested access to retained repairs from generation onward.", context),
            ],
        }

    return view(False), view(True)
