"""Build a Simple Network Guard comparison from the repository's archived evidence."""

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
GOLD = Path("HAMR-agent-configuration-experiments/evaluation-project")
STUDY = Path("experiments eval/sng_shared_supplement_2026-11-06")
MODEL = STUDY / "continuation/outputs/model-repair-6/workspace/sng"
REPAIR = STUDY / "continuation2/outputs/initialization-repair-8"
RUN = STUDY / "continuation2/runtime20"
PHASES = ["Integration", "Initialization", "Compute"]


def check(condition, path):
    if not condition:
        raise ValueError(f"Unexpected evidence in {path}")


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def at(label, path, marker):
    """Resolve a unique source anchor against the archived file."""
    hits = [i for i, line in enumerate(read(path).splitlines(), 1) if marker in line]
    check(len(hits) == 1, f"{path} ({marker})")
    return label, path, hits[0]


def row(label, golden, candidate, status, detail, *sources):
    links = []
    for name, path, *location in sources:
        if not (ROOT / path).is_file():
            raise FileNotFoundError(path)
        link = {"label": name, "href": path.as_posix()}
        if location:
            line, = location
            check(1 <= line <= len(read(path).splitlines()), path)
            link["line"] = line
        links.append(link)
    return dict(label=label, golden=golden, candidate=candidate, status=status,
                detail=detail, links=links)


def section(title, description, rows):
    return dict(title=title, description=description, rows=rows)


def clauses(path):
    check(read(path).count('language "GUMBO"') == 2, path)
    counts = [0, 0, 0]
    lines = {}
    for number, line in enumerate(read(path).splitlines(), 1):
        text = line.strip()
        if text in ("integration", "initialize", "compute"):
            phase = ("integration", "initialize", "compute").index(text)
        match = re.match(r"(?:assume|guarantee)\s+(\w+):", text)
        if match:
            counts[phase] += 1
            lines[match[1]] = number
    return counts, lines


def build():
    english = GOLD / "requirements/requirements.md"
    common = STUDY / "common_inputs/requirements.md"
    prepared = STUDY / "context-preparation/common/english/requirements.md"
    inputs = STUDY / "COMMON_INPUTS.json"
    for item in json.loads(read(inputs))["files"]:
        for key in ("source", "copy"):
            path = Path(item[key])
            check(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == item["sha256"], path)
    original = (ROOT / english).read_bytes()
    for path in (common, prepared):
        check((ROOT / path).read_bytes() == original, path)

    golden = GOLD / "sysmlv2/sng/SNG_Software.sysml"
    candidate = MODEL / "SNG_Software.sysml"
    before, old = clauses(golden)
    after, new = clauses(candidate)
    check(before == [2, 0, 0] and set(old) == {"No_Critical_Output", "No_Critical_Input"}, golden)
    check(after == [3, 2, 11] and old.keys() <= new.keys(), candidate)

    graph = STUDY / "continuation/outputs/sng-K+/evaluator_graph.json"
    mapping = json.loads(read(graph))
    check(mapping["status"] == "PASS" and mapping["names_compared"] is False
          and mapping["left_vertices"] == mapping["right_vertices"] == 35
          and mapping["left_edges"] == mapping["right_edges"] == 84
          and len(set(mapping["mapping"].values())) == len(mapping["mapping"]) == 35, graph)

    cr = GOLD / "reports/CR-001-security-level-rename.md"
    check("22 + 34 = 56 tests passed, 0 failed" in read(cr), cr)
    results = STUDY / "continuation2/report/initialization-reviewed-final/REPORT.md"
    check(all(term in read(results) for term in ("32 target verification units",
          "33 executed Rust test functions passed", "808 executed ScalaTest cases passed")), results)
    coverage = RUN / "report/requirements-coverage/REPORT.md"
    runtime = RUN / "evaluation/RUNTIME_REVIEW.json"
    release = RUN / "owner_release_2026-11-08/APPROVAL.json"
    review = json.loads(read(runtime))
    approval = json.loads(read(release))
    check(approval["human_review_status"] == "APPROVED"
          and approval["release_status"] == "APPROVED_FOR_RELEASE", release)
    check(review["source_identity"] == approval["candidate_identity"]["source_identity"]
          and review["build"]["status"] == "PASS"
          and review["observations"]["receiver_liveness_messages"] == 18
          and round(review["observation"]["observed_host_seconds_after_readiness"], 3) == 20.033, runtime)

    scala = REPAIR / "workspace/slang/src"
    suites = scala / "test/bridge/base/SNG_Software"
    utilities = scala / "test/util/base/SNG_Software"
    scala_log = REPAIR / "slang-check/stdout.log"
    output = re.sub(r"\x1b\[[0-9;]*m", "", read(scala_log))
    check("Tests: succeeded 808, failed 0" in output
          and output.count("- Example Unit Test for ") == 8, scala_log)
    scala_links = []
    names = {"Gate": "Gate_gate_gate", "Filter": "Filter_msg_filter_msg_filter"}
    for component, prefix in names.items():
        suite = suites / f"{prefix}_GumboX_UnitTests.scala"
        derived = utilities / f"{prefix}_DSC_UnitTests.scala"
        scala_links.extend([
            at(f"{component} GumboX", suite, "for (i <- 0 until c.numTests)"),
            at(f"{component} DSC", derived, f"extends {prefix}_GumboX_UnitTests"),
        ])
        for file in (suite, derived):
            _, found, remaining = output.partition(file.stem + ":")
            check(found, scala_log)
            block = re.split(r"(?m)^\w+_Test:|^\w+_UnitTests:", remaining, maxsplit=1)[0]
            for phase in ("Initialize", "Compute"):
                check(block.count(f"- Default_{phase}_Config_") == 100, scala_log)

    tests = []
    sources = {}
    for component, crate, explicit, macros, passed in [
        ("Gate", "gate_gate", 18, 4, 11),
        ("Filter", "msg_filter_msg_filter", 29, 5, 14),
        ("Sender", "test_sender_test_sender", 2, 0, 4),
        ("Receiver", "test_receiver_test_receiver", 2, 0, 4),
    ]:
        relative = Path("microkit/crates") / crate / "src/test/tests.rs"
        reference = GOLD / "hamr" / relative
        generated = REPAIR / "workspace" / relative
        log = REPAIR / "checks" / crate / "rust_gumbox/stdout.log"
        source = read(reference)
        check(len(re.findall(r"(?m)^\s*#\[test\]", source)) == explicit
              and len(re.findall(r"(?m)^\s*test\w+_macro!", source)) == macros, reference)
        check(f"test result: ok. {passed} passed; 0 failed" in read(log), log)
        sources[component] = [(f"Golden {component}", reference), (f"K+ {component}", generated)]
        example = {"Gate": "req_c_r1_p_boundaries_and_absence",
                   "Filter": "req_r1_r2_abc_p_boundaries_and_absence",
                   "Sender": "initialization_restarts_sequence",
                   "Receiver": "records_current_dispatch_and_resets"}[component]
        tests.append(row(component, f"{explicit + macros} reported passes" if macros else "2 in source",
                         f"{passed} passed", "different",
                         f"The source contains {explicit} explicit tests and {macros} macro-generated property tests."
                         if macros else "CR-001 omits this harness. Golden execution is unconfirmed.",
                         at(f"Golden {component}", reference, "fn test_GUMBOX_boundary_payloads(" if macros else "fn test_compute("),
                         at(f"K+ {component}", generated, "fn " + example + "("),
                         at("Cargo results", log, "test result: ok."), ("CR-001", cr, 185)))

    # Keep the shared Restricted condition with each of its three English cases.
    lines = original.decode("utf-8").splitlines()
    # The golden software describes compute behavior in comments.
    anchors = {
        "Req_C": (33, ["test_Req_C_drop_critical"]),
        "Req_R_1": (34, ["test_Req_R1_pass_restricted", "test_security_level_preserved_restricted"]),
        "Req_R_2.a": (62, ["test_Req_R2a_restricted_payload_101_boundary"]),
        "Req_R_2.b": (62, ["test_Req_R2b_restricted_payload_minus_1_boundary"]),
        "Req_R_2.c": (62, ["test_clamping_boundaries_comprehensive"]),
        "Req_P": (34, ["test_Req_P_pass_public", "test_Req_P_public_unchanged"]),
    }
    example = (
        "Under the recorded assumptions, the Gate forwards a Restricted message with payload 150 "
        "unchanged and the Filter converts 150 to 100. The system proof would also have to show "
        "that this input reaches the Filter and that its corresponding output reaches the egress port with payload 100."
    )
    leaves = []
    for key, number, components, evidence, reference_test, candidate_test in [
        ("Req_C", 35, ["Gate"], ["Req_C_Drop_Critical"],
         "Drops Critical at four payloads", "Drops Critical even after a successful send"),
        ("Req_R_1", 36, ["Gate", "Filter"],
         ["Req_R_1_Gate_Pass_Restricted_Unchanged", "Req_R_1_Filter_Emit_Restricted",
          "Filter_Preserve_Classification"],
         "Checks forwarding and output presence", "Checks both stages and preserves classification"),
        ("Req_R_2.a", 38, ["Filter"], ["Req_R_2_a_Clamp_Above_100"],
         "101 and INT32_MAX become 100", "Same upper bound in the Filter table"),
        ("Req_R_2.b", 39, ["Filter"], ["Req_R_2_b_Clamp_Below_0"],
         "−1 and INT32_MIN become 0", "Same lower bound in the Filter table"),
        ("Req_R_2.c", 40, ["Filter"], ["Req_R_2_c_Preserve_Closed_Range"],
         "Preserves endpoints and interior values", "Preserves 0, 1, 50, 99 and 100"),
        ("Req_P", 41, ["Gate", "Filter"],
         ["Req_P_Gate_Pass_Public_Unchanged", "Req_P_Filter_Pass_Public_Unchanged"],
         "Checks unchanged Public messages", "Both stages preserve all nine sample payloads"),
    ]:
        sentence = lines[number - 1].strip().lstrip("- ")
        if 38 <= number <= 40:
            sentence = lines[36].lstrip("- ") + " " + sentence
        check(f"[{key} / English line {number}]" in read(coverage), coverage)
        citations = ", ".join(f"{name} (line {new[name]})" for name in evidence)
        comment, functions = anchors[key]
        links = []
        for name in evidence:
            line = 61 if name == "Req_P_Filter_Pass_Public_Unchanged" else comment
            links.extend([("Golden software", golden, line), ("K+ " + name, candidate, new[name])])
        for component, function in zip(components, functions):
            (_, ref), (_, gen) = sources[component]
            target = ("req_c_r1_p_boundaries_and_absence" if component == "Gate"
                      else "req_r1_r2_abc_p_boundaries_and_absence")
            links.extend([at(f"Golden {component} test", ref, f"fn {function}("),
                          at(f"K+ {component} test", gen, f"fn {target}(")])
        for name in evidence:
            component = "Gate" if "Gate" in name or key == "Req_C" else "Filter"
            spec = scala / "main/bridge/base/SNG_Software" / (names[component] + "_GumboX.scala")
            links.append(at(f"Scala check · {name}", spec, f"def compute_spec_{name}_guarantee("))
        leaves.append(row(key, "Comments and tests. " + reference_test, citations, "extended",
                          f"K+ test evidence. {candidate_test}. Component proof covers this case under the recorded assumptions."
                          + (" " + example if key == "Req_R_2.a" else ""),
                          *links, ("English", english, number),
                          at("Proof review", coverage, f"[{key} / English line")))
        leaves[-1]["english"] = sentence

    architecture = [
        row("Directed graph", "35 vertices, 84 edges", "35 vertices, 84 edges", "match",
            "The mapping preserves types, direction and repeated connections. It ignores names and behavior.",
            at("Golden model", golden.with_name("SNG.sysml"), "part def SNG_System "),
            at("K+ model", MODEL / "SNG.sysml", "part def SNG_System "),
            at("Graph mapping", graph, '"mapping":')),
        row("Formal obligations", "2 integration clauses", "16 clauses across three phases", "extended",
            "Gate excludes Critical output and Filter assumes that condition. K+ also requires forwarding, "
            "so a Gate that drops every message would violate its contract.",
            ("Golden Gate", golden, old["No_Critical_Output"]),
            ("K+ Gate", candidate, new["No_Critical_Output"]),
            ("Golden Filter", golden, old["No_Critical_Input"]),
            ("K+ Filter", candidate, new["No_Critical_Input"])),
        row("Gate to Filter", "2 integration clauses", "3 integration clauses", "extended",
            "Logika proved one connection implication. Gate excludes Critical output as Filter requires. "
            "K+ also excludes Critical output from Filter. Delivery requires a separate check.",
            ("Golden Filter", golden, old["No_Critical_Input"]),
            ("K+ Filter", candidate, new["Filter_No_Critical_Output"]),
            at("Integration result", results, "| Logika integration |")),
    ]
    limits = [
        row("Human review", "Reference implementation", "Approved", "approved",
            "On 8 November 2026 the owner approved release of the model and six validation categories "
            "for repair 8, including the bounded observation. The decision covers the recorded assumptions.",
            at("Owner decision", release, '"human_review_status"'),
            at("Remaining checks", release, '"remaining_technical_obligations"')),
        row("Component proofs", "No comparable proof run established", "6 of 6 cases verified", "verified",
            "Two compute proofs cover six relations. The checks rely on generated API contracts and "
            "empty output slots at entry. All 32 Rust verification units passed. The C wrapper and physical buffers still need review.",
            ("Coverage", coverage, 11), ("Repair results", results, 29)),
        row("End-to-end behavior", "No paired trace comparison", "0 of 6 cases proved from ingress to egress", "open",
            "End-to-end means following each input through the whole guard to prove the required output or drop. "
            + example + " "
            "Microkit built. QEMU recorded 18 receiver activity messages in 20.033 seconds after readiness. "
            "The log records no payloads, so it cannot link an input to its output. The proof also needs to connect the component assumptions to the actual buffers and transport. This gap concerns system behavior. Human review is complete.",
            ("Runtime observations", runtime, 24), ("Coverage", coverage, 11)),
        row("Critical input at Filter", "Clamps and emits", "Produces no output", "different",
            "Both harnesses reject this input. Bypassing the Filter assumption exposes a difference "
            "that rules out unconditional equivalence.",
            at("Golden Filter", sources["Filter"][0][1].parents[1] / "component/msg_filter_msg_filter_app.rs",
               "if msg.security_level =="),
            at("K+ Filter", sources["Filter"][1][1].parents[1] / "component/msg_filter_msg_filter_app.rs",
               "SecurityLevel::Critical =>"),
            at("Golden rejection test", sources["Filter"][0][1], "fn test_GUMBOX_critical_rejected_precondition("),
            at("K+ rejection test", sources["Filter"][1][1], "fn critical_is_rejected_not_counted_as_passed(")),
    ]
    provenance = [
        row("English and design", "santoslab reference", "Identical English plus design guidance", "different",
            "The original requirements at revision fa19fa25cadcb656bcb608f85b2b49687ae41cbd match both "
            "archived copies byte for byte. Both SNG 2 arms also received a reference-derived design supplement.",
            ("Golden English", english, 35), ("K+ English", prepared, 35), ("Shared copy", common, 35),
            ("Input manifest", inputs, 3), ("Design", STUDY / "common_inputs/design_supplement.md", 1)),
        row("Execution history", "CR-001, code ebae646", "SNG 2 K+ and approved continuations", "different",
            "K+ used gpt-6-astra through Codex 0.155.1 with retained SNG experience. Model repair 6 "
            "and initialization repair 8 followed the original comparison. The later results include that work.",
            ("Change report", cr, 73), at("Protocol", STUDY / "PROTOCOL.json", '"model":'),
            ("Repair results", results, 29), ("Approved scope", release, 3)),
    ]
    return {
        "title": "Simple Network Guard",
        "subtitle": "Original golden reference and SNG 2 K+",
        "summary": "K+ preserves the architecture and adds 14 clauses that make forwarding and payload limits explicit. Proofs cover all six "
                   "cases per component activation. End-to-end verification asks whether every message entering the guard is dropped or reaches the output as the English requirements specify. That system proof is outstanding.",
        "metrics": [
            {"label": "Architecture", "value": "Match", "note": "35 vertices and 84 directed edges on each side."},
            {"label": "Named clauses", "value": "2 → 16", "note": "Both models contain two GUMBO blocks."},
            {"label": "K+ component cases", "value": "6 of 6", "note": "Two compute proofs cover the six cases."},
            {"label": "Human release review", "value": "Approved", "note": "Model and six validation categories within the reviewed scope."},
        ],
        "charts": [{"title": "Named GUMBO clauses by phase", "labels": PHASES,
                    "golden": before, "candidate": after,
                    "note": "Counts include assumptions and guarantees. Several clauses can support one requirement."}],
        "sections": [
            section("Architecture and contracts", "The same structure supports more explicit behavior.", architecture),
            section("Six functional cases", "Expand a requirement to compare the golden comments and K+ guarantees at the cited lines. Both Rust suites exercise these cases. K+ adds explicit compute "
                    "guarantees. The three Restricted payload ranges divide Req_R_2.", leaves),
            section("Test coverage", "CR-001 reports 56 Gate and Filter passes without raw logs. K+ passed "
                    "33 Rust functions (25 Gate and Filter, 8 sender and receiver) and 808 Slang/JVM cases. Suite sizes "
                    "reflect different groupings and do not measure relative coverage.", tests + [
                        row("Slang/JVM", "No matched result established", "808 cases passed", "extended",
                            "Gate and Filter each ran 200 GumboX cases and 200 inherited DSC cases. "
                            "Each suite ran 100 initialization and 100 compute cases. Eight entry-point "
                            "examples across four components bring the total to 808. The suites overlap.",
                            *scala_links,
                            at("Entry-point examples", suites / "Gate_gate_gate_Test.scala", "test(\"Example Unit Test for Initialise"),
                            at("ScalaTest totals", scala_log, "Tests: succeeded 808"))]),
            section("Approval and additional technical checks", "For example, a Restricted input of 150 must reach the output as 100. The component proofs cover forwarding and conversion. The system proof must also connect that input to its output.", limits),
            section("Provenance", "The golden implementation is the reference for this review.", provenance),
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = build()
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
