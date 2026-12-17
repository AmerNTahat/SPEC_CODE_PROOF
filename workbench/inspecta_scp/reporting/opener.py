"""Linux desktop handler. URLs contain an opaque ID, never filenames or commands."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

STORE = Path.home() / ".local/share/inspecta-evidence"
CODEIVE = Path.home() / "sireum-ive-linux-amd64/Sireum/bin/linux/vscodium/bin/codeive"
IVE = Path.home() / "sireum-ive-linux-amd64/Sireum/bin/linux/idea/bin/idea.sh"
SCALA = {".scala", ".slang", ".sc"}
CODE = SCALA | {".sysml", ".sysmlv2", ".gumbo", ".rs", ".verus", ".vrs"}
DOCUMENTS = {".md", ".json", ".log", ".txt", ".csv"}


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(uri, store=STORE):
    match = re.fullmatch(r"scp-evidence://open/([0-9a-f]{32})/([0-9a-f]{32})", uri)
    if not match:
        raise ValueError("Invalid report link")
    registry = json.loads((store / (match[1] + ".json")).read_text())
    action = registry["actions"][match[2]]
    root = Path(registry["root"]).resolve(strict=True)
    paths = []
    for item in action["files"]:
        path = (root / item["path"]).resolve(strict=True)
        if root not in path.parents or not path.is_file() or fingerprint(path) != item["sha256"]:
            raise ValueError("Source changed. Review and regenerate the report.")
        paths.append(path)
    suffix = paths[0].suffix.lower()
    if action["kind"] == "workspace" and len(paths) == 1 and suffix == ".code-workspace":
        return [str(CODEIVE), str(paths[0])]
    if suffix not in CODE | DOCUMENTS:
        raise ValueError("Unsupported file type")
    if action["kind"] == "diff" and len(paths) == 2 and paths[1].suffix.lower() == suffix:
        editor = [str(IVE), "diff"] if suffix in SCALA else [str(CODEIVE), "--reuse-window", "--diff"]
        return editor + list(map(str, paths))
    if action["kind"] != "source" or len(paths) != 1:
        raise ValueError("Unexpected action")
    line = int(action["line"])
    if line < 1:
        raise ValueError("Invalid line")
    if suffix in SCALA:
        return [str(IVE), "--line", str(line), str(paths[0])]
    return [str(CODEIVE), "--reuse-window", "--goto", f"{paths[0]}:{line}:1"]


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError("Expected one evidence link")
        subprocess.run(command(sys.argv[1]), check=True, cwd=Path.home())
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        subprocess.run(["/usr/bin/notify-send", "INSPECTA evidence",
                        "Cannot open this link. Check the editor and original source revision."])
        sys.exit(1)
