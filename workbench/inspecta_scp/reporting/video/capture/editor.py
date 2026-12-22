"""Record an editor diff on an isolated Linux display, with timed line jumps."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from .grammar import install


def record(editor, pair, output, duration, jumps=()):
    """Capture a pair of files with an Electron editor and xvfb-run."""
    left, right = (Path(f).resolve(strict=True) for f in pair)
    output = Path(output).absolute()
    if output.exists():
        raise FileExistsError(output)
    jumps = list(jumps)
    previous = -1
    if not 0 < duration < float("inf"):
        raise ValueError("Expected a positive duration")
    for at, line in jumps:
        if not previous < at < duration or at < 0 or type(line) is not int or line < 1:
            raise ValueError("Expected increasing timestamps and positive line numbers")
        previous = at
    env = os.environ.copy()
    for key in ("WAYLAND_DISPLAY", "VSCODE_IPC_HOOK_CLI", "ELECTRON_RUN_AS_NODE"):
        env.pop(key, None)
    env["XDG_SESSION_TYPE"] = "x11"
    # Keep display access and keystrokes inside the temporary process.
    with TemporaryDirectory() as tmp:
        target = Path(tmp)
        settings = json.loads(Path(__file__).with_name("settings.json").read_text())
        extensions = install(target, settings)
        user = target / "isolated/user-data/User"
        user.mkdir(parents=True)
        (user / "settings.json").write_text(json.dumps(settings))
        env["VSCODE_PORTABLE"] = str(target / "isolated")
        argv = [str(Path(editor).resolve(strict=True)), "--ozone-platform=x11",
                "--user-data-dir", str(user.parent), "--extensions-dir", str(extensions),
                "--disable-gpu", "--skip-welcome", "--skip-release-notes",
                "--new-window", "--diff", str(left), str(right)]
        sp.run(["xvfb-run", "-a", "-s", "-screen 0 1600x690x24 -nolisten tcp",
                sys.executable, "-I", "-B", str(Path(__file__).with_name("_display.py")),
                str(output), str(duration),
                json.dumps(list(jumps)), *argv], env=env, check=True)
