"""Two SNG comparisons built entirely from archived evidence."""
import csv
from io import StringIO
import json
from pathlib import Path

import sng_report
from sng_report import GOLD, MODEL, REPAIR, STUDY, at, check, read, row, section

IMPACT = Path("reports/review/impact-2026-12-15")
ATTEMPTS = IMPACT / "SNG_attempts.csv"
TRACE = IMPACT / "Knowledge_trace.csv"
REPORT = STUDY / "report/final/REPORT.md"
PROTOCOL = STUDY / "PROTOCOL.json"
OFF = STUDY / "outputs/sng-K/model-6"
ON = STUDY / "outputs/sng-K+/model-4"
SOFTWARE = "workspace/sng/SNG_Software.sysml"
REVISION = "fa19fa25cadcb656bcb608f85b2b49687ae41cbd"
CONFIG = ("The calls record gpt-6-astra with Codex 0.155.1. The call records identify "
          "the executable, sandbox, prompt and schema by SHA-256. An immutable provider "
          "model revision is unresolved.")


FIRST = STUDY / "continuation"
FINAL = STUDY / "continuation2"
RUNTIME = FINAL / "runtime20"
RELEASE = RUNTIME / "owner_release_2026-11-08/APPROVAL.json"
COVERAGE = ("The owner approved release of the K+ continuation. Repair 8 verified 6/6 functional "
            "component cases and 32/32 Verus target units. Tests passed for 33/33 Rust functions "
            "and 808/808 ScalaTest cases.")
LIMIT = "The system proof still needs to connect each input to its required output or drop."


def _original():
    doc = sng_report.build()
    doc.update(title="SNG • Evidence review", subtitle="Original Resources and SNG 2 K+ continuations",
               baseline_label="Original Resources", candidate_label="K+",
               summary=f"{COVERAGE} The suites differ, so relative simulation performance remains unknown. {LIMIT}")
    doc["metrics"][1].update(label="Named clauses • counts",
                             note="Original 2/2 integration. K+ 3/16 integration, 2/16 initialization and 11/16 compute.")
    doc["metrics"][2]["value"] = "6/6"
    for group in doc["sections"]:
        group["description"] = group["description"].replace("golden", "original")
        for item in group["rows"]:
            for key in ("golden", "candidate", "detail"):
                item[key] = item[key].replace("Golden", "Original").replace("golden", "original")
            item["detail"] = item["detail"].replace("Both SNG 2 arms", "Both SNG 2 runs")
            links = item["links"]
            for index, link in enumerate(links):
                link["label"] = link["label"].replace("Golden", "Original")
                if (index and links[index - 1]["label"].startswith("Original ")
                        and link["label"].startswith("K+ ")):
                    link["compare"] = True
            label = item["label"]
            if label in {"Gate", "Filter", "Sender", "Receiver"}:
                n = item["candidate"].split()[0]
                log = links[2]["href"]
                check(f"{n} passed; 0 failed; 0 ignored" in read(log), log)
                item["candidate"] = f"{n}/{n} passed"
                if "reported" in item["golden"]:
                    count = item["golden"].split()[0]
                    item["golden"] = f"{count}/{count} reported"
                    item["detail"] += (" K+ groups multiple payloads and missing inputs within functions. "
                                       "Function counts alone cannot rank behavioral coverage.")
                else:
                    item["golden"] = "2 in source • execution unknown"
            elif label == "Slang/JVM":
                item["candidate"] = "808/808 passed"
            elif label == "Component proofs":
                item["candidate"] = "6/6 cases verified"
                item["detail"] = item["detail"].replace("All 32 Rust verification units", "32/32 Verus target units")
            elif label == "Gate to Filter":
                item["detail"] = ("Logika proved 1/1 distinct connection implication for K+. "
                                  "If transport preserves the value, Gate’s exclusion of Critical "
                                  "output satisfies Filter’s input assumption. Delivery remains open.")
            elif label == "Critical input at Filter":
                item["detail"] += " This difference outside the assumption establishes no change in ingress policy."
            elif label == "Execution history":
                item["detail"] = (CONFIG + " K+ drew on earlier SNG experience. Model repair 6 and "
                                  "deterministic initialization repair 8 continued the K+ run. "
                                  "Their results include additional work beyond the paired checkpoint.")
                links.extend([
                    dict(label="Model repair 6", href=str(MODEL.parents[1] / "model_call.json")),
                    dict(label="Repair 8 source hashes", href=str(REPAIR / "PROGRESS.json"), line=14),
                ])
    return doc


def _learning():
    records = list(csv.DictReader(StringIO(read(ATTEMPTS))))
    off, on = ([r for r in records if r["arm"] == arm] for arm in ("K", "K+"))
    for series, terminal, outcomes in ((off, OFF, ["FAIL"] * 7), (on, ON, ["FAIL"] * 4 + ["PASS"])):
        check([r["outcome"] for r in series] == outcomes, ATTEMPTS)
        check([int(r["model_attempt_zero_based"]) for r in series] == list(range(len(series))), ATTEMPTS)
        call = json.loads(read(terminal / "model_call.json"))
        check(call["call_id"] == series[-1]["call_id"] and call["model"] == "gpt-6-astra", terminal)

    def tokens(record):
        return int(record["tokens_cumulative"])

    def cost(record):
        return f'{tokens(record):,} tokens • {record["model_and_check_seconds_cumulative"]} s'

    def pair(path):
        return (("K • " + Path(path).name, OFF / path), ("K+ • " + Path(path).name, ON / path))

    implementation = STUDY / "outputs/sng-K+/implementation-0"
    first_report = FIRST / "report/final/REPORT.md"
    results = FINAL / "report/initialization-reviewed-final/REPORT.md"
    gates = [
        row("Required checks", "0/5 confirmed", "5/5 passed", "different",
            "K had unknown parse/type status, failed Microkit generation, integration and architecture "
            "capture, and skipped JVM generation. K+ passed all five. Separate directed graph "
            "comparison was unknown for K and passed for K+.",
            *pair("Microkit_check_result.json"), ("K+ JVM", ON / "JVM_check_result.json"),
            at("Gate results", REPORT, "## Verification gates")),
        row("Model effort", cost(off[-1]), cost(on[-1]), "different",
            "K exhausted six repairs. K+ passed after four repairs. Totals include initial generation "
            "and failed attempts. Times sum model and check seconds. K never passed, so savings "
            "at equal success cannot be estimated.",
            ("Attempts", ATTEMPTS), at("Checkpoint accounting", REPORT, "## Cost at common checkpoints")),
        row("Proof scope", "Integration failed", "Logika connection check passed", "open",
            "Logika checked connection constraints. Neither run completed component checks in the "
            "paired study. The later K+ results have no paired K result.",
            at("Integration and tests", REPORT, "| K+ | Microkit | integration_constraints"),
            at("Proposal rejection", REPORT, "| K+ | Implementation | source_preservation_guard")),
        row("Initial failures", "Unresolved hasEvent", "Proposal rejected", "different",
            "K reached its repair limit with unresolved event predicates. The K+ proposal removed "
            "a generated Gate test callable, so the guard blocked it. Separate compilation found "
            "an unbound input in generated Gate and Filter Rust.",
            at("K diagnostics", REPORT, "| K | Req_R_2.a | UNKNOWN_PARSE_OR_SEMANTICS |"),
            ("Proposal receipt", implementation / "receipt.json"),
            at("Rust diagnostic", REPORT, "| gate_gate | GENERATED_SOURCE_COMPILE_CHECK |")),
        row("K+ repairs", "No continuation", "Serializer and initialization fixed", "verified",
            "After dependency recovery, Scala selected the wrong Message serializer. Gate and Filter "
            "could not prove initialization silence without empty output slots at entry. Repair 7 "
            "fixed serialization. Repair 8 used the approved entry premise.",
            ("First checks", first_report), ("Serializer repair", FINAL / "report/final/REPORT.md"),
            ("Premise approval", FINAL / "INITIALIZATION_OWNER_APPROVAL.json"), ("Recheck", results)),
        row("Final K+ coverage", "No paired result", "Human release approved", "approved",
            COVERAGE + " Microkit built and QEMU recorded 18 receiver messages in 20 seconds.",
            ("Functional cases", RUNTIME / "report/requirements-coverage/REPORT.md"),
            ("Proofs and tests", results, 29), ("Release receipt", RELEASE)),
        row("System proof", "No paired result", "Open technical obligations", "open",
            LIMIT + " The observation lacks payloads. Wrapper and buffer correspondence, delivery, "
            "non-interference, timing and full stimulus coverage remain open.",
            at("Technical limits", RELEASE, '"remaining_technical_obligations"'),
            ("Runtime review", RUNTIME / "evaluation/RUNTIME_REVIEW.json")),
    ]
    rules = on[-1]["reported_rule_ids"].split(" | ")
    knowledge = [
        row("Retained knowledge", "Ordinary workflow", "33 revisions • 24 rule IDs", "different",
            "K+ also received prior SNG experience. The passing call reported using "
            + ", ".join(rules) + ". Self-reports document use. One ordered pair cannot isolate "
            "a rule’s effect or establish transfer to new systems.",
            *pair("receipt.json"), ("Knowledge trace", TRACE), ("Study design", REPORT, 7)),
        row("Restricted payload above 100", "Plain integer bound", "Guarded signed 32-bit bound", "different",
            "K+ checks event presence before accessing payloads and uses 100 [s32]. The model "
            "credited SNG-LESSON-CONT-01 and CONT-03 for these choices. The source illustrates "
            "the reported changes without proving that they caused convergence.",
            at("K model 6", OFF / SOFTWARE, "guarantee Req_R_2_a_Clamp_Above_100"),
            at("K+ model 4", ON / SOFTWARE, "guarantee Req_R_2_a_Clamp_Above_100"),
            at("Signed bounds", TRACE, "pair,model-4,Earlier SNG,SNG-LESSON-CONT-01,"),
            at("Presence guards", TRACE, "pair,model-4,Earlier SNG,SNG-LESSON-CONT-03,")),
    ]
    provenance = [
        row("English and design", "Shared inputs", "Shared inputs", "match",
            f"The original English at {REVISION} matches the supplied copy byte for byte. "
            "Both runs received the same reference-derived design supplement and ordinary guides.",
            ("Original English", GOLD / "requirements/requirements.md", 35),
            ("Supplied English", STUDY / "context-preparation/common/english/requirements.md", 35),
            ("Common copy", STUDY / "common_inputs/requirements.md"),
            ("Supplement", STUDY / "common_inputs/design_supplement.md"),
            ("Manifest", STUDY / "COMMON_INPUTS.json")),
        row("Terminal model calls", "model-6", "model-4", "different",
            CONFIG + " Both runs started fresh with 500,000 measured tokens and six repairs each. "
            "K ran first. Attempt IDs start at zero.",
            *pair("model_call.json"), *pair("Microkit_profile.json"), ("Protocol", PROTOCOL)),
        row("Original budget", "388,726 / 500,000", "424,693 / 500,000", "different",
            "The rejected proposal added 78,469 tokens after the model checkpoint. K+ had 75,307 "
            "left, below the 100,000 reservation for another call. Together the runs used "
            "813,419 of 1,000,000 measured tokens.",
            ("Call receipt", implementation / "model_call.json"), ("Activation receipt", STUDY / "ACTIVATION_RECEIPT.json"),
            at("Balances", REPORT, "| Budget item |")),
        row("Continuation budgets", "No further calls", "576,602 / 800,000", "different",
            "Two calls added 151,909 tokens under a 600,000 K+ ceiling. The next allowance raised "
            "it to 800,000. Repairs 7 and 8 added no paid calls. The iteration used 965,328 of "
            "1,200,000 tokens. Prior charges bring the campaign to 11,316,761 of 28,000,000.",
            ("First allowance", FIRST / "OWNER_APPROVAL.json"), ("Call totals", first_report),
            ("Second allowance", FINAL / "OWNER_APPROVAL.json"), ("Accounting", results, 16)),
        row("Runtime timing", "No continuation", "Observation completed", "approved",
            "Insufficient time reserve delayed runtime checks. The owner granted one more hour "
            "and shortened observation from 320 to 20 seconds with no new tokens or repairs.",
            at("Time reserve", results, "| Execution status |"),
            ("Time approval", RUNTIME / "OWNER_APPROVAL.json"),
            ("Runtime receipt", RUNTIME / "ACTIVATION_RECEIPT.json"), ("Release", RELEASE)),
    ]
    for item in (gates[0], *knowledge, *provenance):
        item["links"][1]["compare"] = True
    provenance[1]["links"][3]["compare"] = True
    return dict(
        title="SNG 2 • Retained knowledge", subtitle="Shared design supplement • Model checkpoint",
        baseline_label="K (Rules Off)", candidate_label="K+ (Rules On)",
        summary="K+ passed on call 5. K stopped after call 7 without passing. Both used the same "
                "English and design guidance. K+ used prior SNG experience. Only K+ continued to release approval.",
        metrics=[
            dict(label="Checkpoint passes", value="0/1 → 1/1", note="One run each, K then K+."),
            dict(label="Model calls", value=f"{len(off)} → {len(on)}", note="Initial generation plus repairs."),
            dict(label="Model tokens", value=f"{tokens(off[-1]):,} → {tokens(on[-1]):,}",
                 note="Through the repair limit or first pass."),
            dict(label="K+ continuation", value="6/6", note="Functional component cases • Release approved."),
        ],
        charts=[dict(title="Convergence • Cumulative tokens by model call",
                     labels=[f"Call {i + 1}" for i in range(len(on))],
                     golden=[tokens(r) for r in off[:len(on)]], candidate=[tokens(r) for r in on],
                     note=f"Both failed calls 1–4. Only K+ passed call 5. K continued alone and failed "
                          f"at {tokens(off[5]):,} and {tokens(off[6]):,} cumulative tokens.")],
        sections=[
            section("Model checkpoint", "Both runs faced the same five checks.", gates),
            section("Knowledge use", "Compare the last model submitted by each run.", knowledge),
            section("Provenance", "The matched comparison ends at the model stage.", provenance),
        ],
    )


def build():
    """Return the original-resource review followed by the paired SNG 2 review."""
    return _original(), _learning()
