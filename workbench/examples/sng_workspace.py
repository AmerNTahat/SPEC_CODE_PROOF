"""Create a new local evidence workspace from the archived SNG experiment."""
import argparse
import json
import os
from pathlib import Path

from inspecta_scp.reporting import desktop, export
from sng_report import ROOT, GOLD, STUDY, MODEL, REPAIR, RUN, build


def generate(out):
    data = build()
    folders = {
        "Golden · SysML and GUMBO": GOLD / "sysmlv2",
        "K+ · SysML and GUMBO": MODEL.parent,
        "Golden · Rust": GOLD / "hamr/microkit/crates",
        "K+ · Rust and Verus": REPAIR / "workspace/microkit/crates",
        "K+ · Slang": REPAIR / "workspace/slang",
        "Golden · Requirements": GOLD / "requirements",
        "K+ · Inputs": STUDY / "common_inputs",
        "K+ · Runtime": RUN / "evaluation",
        "K+ · Approval": RUN / "owner_release_2026-11-08",
    }
    config = dict(folders=[dict(name=name, path=os.path.relpath((ROOT / path).resolve(strict=True), out))
                           for name, path in folders.items()],
                  settings={"files.readonlyInclude": {"**/*": True},
                            "files.exclude": {"**/target": True, "**/.git": True}})
    out.mkdir(parents=True, exist_ok=False)
    workspace = out / "SNG.code-workspace"
    workspace.write_text(json.dumps(config, ensure_ascii=False, indent=2))
    (out / "SNG.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
    export(data, out / "SNG.odt", root=ROOT)
    return desktop.build(data, out / "SNG.html", root=ROOT, workspace=workspace)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--install", action="store_true", help="Register this report with the Linux desktop")
    args = parser.parse_args()
    registration = generate(args.output.resolve())
    if args.install:
        desktop.install(*registration)
