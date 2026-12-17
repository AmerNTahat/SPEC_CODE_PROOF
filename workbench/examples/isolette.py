"""Compare the archived Isolette Regulator models and the November repair history."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL = Path("experiments eval")
STUDY = EVAL / "isolette_report_2026-11-06"
OFF = EVAL / "rule_off_2026-11-05"
ASSIST = EVAL / "rulebook7_assisted_2026-11-05"
ADAPTED = ASSIST / "isolette_abstract"
IMPACT = Path("reports/review/impact-2026-12-15/Consolidated_statistics.csv")
ENGLISH = OFF / "inputs/isolette/generator/english.txt"
CONTEXT = OFF / "outputs_continued/attempts/isolette/6/context.json"
ORIGINAL = Path("isolette/sysml/Regulate.sysml")
FAILED = OFF / "outputs_continued/workspaces/isolette/6/Regulate.sysml"
REPAIRED = ADAPTED / "workspace/Regulate.sysml"
GRAPH = ASSIST / "evaluation/isolette-3cbdfd9ed2dc477aac563244d5264a86-GRAPH.json"
REVISED = Path(".scp-workbench/app/objects/8216e9e360502f8ca1887d2b05b063f0bb480fa54b0114b715e53a8bcae90f95.json")


def _verify():
    for path, phase in [(ORIGINAL, "a"), (FAILED, "off"), (REPAIRED, "a")]:
        digest = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        if digest not in (ROOT / STUDY / f"phase_{phase}.txt").read_text():
            raise ValueError(f"Unexpected Regulator revision in {path}")
    context = json.loads((ROOT / CONTEXT).read_bytes())
    result = json.loads((ROOT / ADAPTED / "RESULT.json").read_bytes())
    english = (ROOT / ENGLISH).read_bytes()
    if (context["rules"] or context["english_requirements"].encode() != english
            or hashlib.sha256(english).hexdigest() != result["english_sha256"]):
        raise ValueError("November English or rule context changed")


def _link(label, path, line=None, *, compare=False):
    link = dict(label=label, href=path.as_posix())
    if line:
        link["line"] = line
    if compare:
        link["compare"] = True
    return link


def _row(label, golden, candidate, status, detail, *links):
    return dict(label=label, golden=golden, candidate=candidate, status=status,
                detail=detail, links=list(links))


def _view(learning):
    baseline = "K (Rules Off)" if learning else "Original Resources"
    model = FAILED if learning else ORIGINAL
    rows = [
        _row("Regulate.sysml", "Final OFF repair" if learning else "Local reference",
             "Assisted repair", "different",
             "Book7 guidance, prior experience and diagnostics informed port repairs. Those edits alone "
             "passed 0/2 checks. With approval, the sensor, operator interface and heat source changed "
             "from Device to Abstract. Their physical obligations remain open.",
             _link(baseline, model), _link("K+ source", REPAIRED, compare=True),
             _link("Repair stages", ASSIST / "report/REPORT.md", 16),
             _link("Approval", ADAPTED / "APPROVAL.json")),
        _row("Parse/type and capture", "0/2 passed" if learning else "Reference model",
             "2/2 passed", "different",
             "HAMR checked the full Isolette.sysml system under the JVM profile. Each checkpoint "
             "represents one candidate. The two checks cover syntax, types and architecture capture.",
             _link("OFF checks", CONTEXT.with_name("check_result.json")),
             _link("Assisted checks", ADAPTED / "check_result.json", compare=True)),
        _row("Directed graph", "Unavailable" if learning else "1,162 vertices · 3,164 edges",
             "960 vertices · 2,304 edges", "open",
             "OFF failed before graph comparison. K+ failed against the approved port-compatible "
             "copy of the reference. Counts include repeated instances across exported roots.",
             _link("Graph comparison", GRAPH), _link("Counting method", ASSIST / "report/REPORT.md", 28)),
        _row("Behavioral proof", "0 GUMBO blocks" if learning else "3 GUMBO blocks",
             "0 GUMBO blocks", "open",
             "Counts cover Regulate.sysml only. Neither November checkpoint ran component proofs, "
             "Rust tests or system verification. Contract counts alone establish no proof.",
             _link("Study scope", STUDY / "engineering_scopes.csv"),
             _link("November results", STUDY / "phase_a.txt", 7)),
    ]
    evidence = [
        _row("English input", "FAA A.5.1 extract", "Same text", "match",
             "The final OFF prompt used the frozen Regulate Temperature Function extract from "
             "DOT/FAA/AR-08/32 with an empty rule list. The assisted edits retained that English.",
             _link("Supplied English", ENGLISH), _link("OFF prompt context", CONTEXT),
             _link("Assisted receipt", ADAPTED / "RESULT.json")),
        _row("Revision and configuration", "gpt-6-astra" if learning else "SHA-256 6828c7fe…",
             "SHA-256 b3a671b3…", "different",
             "Codex 0.155.1 with gpt-6-astra produced the OFF checkpoint a3b8da1d… after six repairs. "
             "K+ inherited it. The phase records identify the full model and launcher hashes. "
             "The original upstream commit and November Sireum release remain unconfirmed.",
             _link("OFF revision", STUDY / "phase_off.txt", 11),
             _link("K+ revision", STUDY / "phase_a.txt", 11, compare=True),
             _link("Source audit", STUDY / "isolette_audit_snapshot.json", 12),
             _link("Check profile", ADAPTED / "CHECK_PROFILE.json")),
        _row("Knowledge impact", "237,127 tokens" if learning else "No generation baseline",
             "Unmetered assistance", "open",
             "The corrected OFF trajectory includes one generation and six repairs, counting its "
             "continued prefix once. K+ used no new campaign call. Its 31.37 seconds cover checks "
             "only. Human review and source edits prevent a cost or rule-only effect estimate.",
             _link("Study", STUDY / "report.txt"), _link("Impact data", IMPACT, 14),
             _link("Assisted study", ASSIST / "report/REPORT.md", 32)),
    ]
    continuation = _row(
        "September proof scope", "No matched baseline", "Outside November K+",
        "open", "Phase R inherited revised English with reference-derived architecture clauses. "
        "Under approved assumptions, 62/62 conditional obligations and 11/11 component proof/test "
        "pairs passed, with 29/29 GumboX and 23/23 other tests. These counts overlap. A separate "
        "Verus composition probe verified 5/7 conditions. The initialization and step postconditions failed. Integration returned Unknown.",
        _link("Verus composition log", Path("reports/demo/isolette-rust/system-verification-unique-aliases.log")),
        _link("Revised prompt", REVISED), _link("September input history", STUDY / "phase_h2.txt", 17),
        _link("Phase R configuration", STUDY / "phase_r.txt", 11),
        _link("Proof review", Path("reports/demo/isolette-rust/RESULTS_UI_REPORT.md")),
        _link("Denominators", IMPACT, 16))
    return dict(
        title="Isolette", subtitle=f"{baseline} vs K+ · November 5 assisted continuation",
        baseline_label=baseline, candidate_label="K+ (assisted)",
        summary=("Assisted repair took the OFF candidate from zero to two passing checks. "
                 "There was no matched Rules On run." if learning else
                 "The assisted Regulator passed both structural checks but differed from the "
                 "compatibility reference and contained no behavioral contracts."),
        metrics=[
            dict(label="Structural checks", value="0/2 → 2/2" if learning else "2/2",
                 note="Parse/type and architecture capture per candidate."),
            dict(label="K+ graph", value="Failed", note="960 vertices versus 1,162 in the reference."),
            dict(label="K+ proofs", value="Not run", note="Zero Regulator GUMBO blocks."),
        ],
        charts=[dict(title="Structural checks passed", labels=["Passed out of 2 checks"],
                     golden=[0], candidate=[2],
                     note="The assisted continuation passed parse/type and architecture capture after an approved adaptation. No independent Rules On run was recorded.")
                if learning else dict(title="Architecture comparison", labels=["Typed vertices", "Directed edges"],
                     golden=[1162, 3164], candidate=[960, 2304],
                     note="The comparison used a port-compatible copy of the reference. Counts include repeated instances across exported roots. The graphs did not match.")],
        sections=[
            dict(title="Regulator reconstruction", description="November checkpoints in the full thermostat model.", rows=rows),
            dict(title="Inputs and knowledge", description="The assisted repair reused the final OFF model.", rows=evidence),
            dict(title="Separate Phase R continuation", description="September Microkit/Rust development used revised requirements.", rows=[continuation]),
        ])


def build():
    """Return the original-resource and learning views, in that order."""
    _verify()
    return _view(False), _view(True)
