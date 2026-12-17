"""Capture reviewed local dashboard states using Firefox's Marionette protocol."""
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time


@contextmanager
def browser():
    """Yield a command function for a disposable headless Firefox session."""
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        Path(tmp, "user.js").write_text(
            f'user_pref("marionette.port", {port});\n'
            'user_pref("layout.css.devPixelsPerPx", "1.0");\n'
            'user_pref("datareporting.policy.dataSubmissionEnabled", false);\n')
        proc = subprocess.Popen(["firefox", "--headless", "--new-instance", "--profile",
                                 tmp, "--marionette", "about:blank"], stdout=subprocess.DEVNULL)
        try:
            for _ in range(200):
                if proc.poll() is not None:
                    raise RuntimeError("Firefox exited during startup")
                try:
                    conn = socket.create_connection(("127.0.0.1", port), timeout=20)
                    break
                except ConnectionRefusedError:
                    time.sleep(.1)
            else:
                raise TimeoutError("Firefox startup")
            with conn, conn.makefile("rb") as stream:
                def receive():
                    size = bytearray()
                    while (char := stream.read(1)) != b":":
                        if not char.isdigit() or len(size) > 9:
                            raise RuntimeError("Invalid Firefox response")
                        size.extend(char)
                    return json.loads(stream.read(int(size)))

                receive()
                seq = 0

                def command(name, **args):
                    nonlocal seq
                    seq += 1
                    payload = json.dumps([0, seq, "WebDriver:" + name, args]).encode()
                    conn.sendall(str(len(payload)).encode() + b":" + payload)
                    _, reply, error, result = receive()
                    if error or reply != seq:
                        raise RuntimeError(str(error or "Firefox reply mismatch"))
                    return result.get("value", result) if isinstance(result, dict) else result

                command("NewSession", capabilities={})
                command("SetWindowRect", width=1600, height=986)
                yield command
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


ACTION = """
const [cue, number, total] = arguments;
const select = s => document.querySelector(s);
const find = (selector, text) => Array.from(document.querySelectorAll(selector))
    .find(el => el.textContent.trim() === text);
let target;
if (cue.view === 'chart') {
    select('#plots').click();
    target = find('#charts h2', cue.focus);
} else if (cue.view === 'row' || cue.view === 'search') {
    if (cue.view === 'search') {
        const input = select('input[type=search]');
        input.value = cue.focus;
        input.dispatchEvent(new Event('input', {bubbles:true}));
    }
    const button = find('button.disclose', cue.focus);
    if (!button) throw Error('Missing row: ' + cue.focus);
    if (button.getAttribute('aria-expanded') !== 'true') button.click();
    target = button.closest('tbody');
} else {
    target = select('.metrics');
}
if (!target || !target.offsetHeight) throw Error('Missing visible target: ' + cue.focus);
if (!document.body.innerText.includes(cue.expect)) throw Error('Missing evidence: ' + cue.expect);
document.body.style.paddingBottom = '95vh';
if (cue.view !== 'overview') {
    target.scrollIntoView({block:'start', behavior:'instant'});
    window.scrollBy(0, -105);
}
target.style.outline = '3px solid #0e9483';
target.style.outlineOffset = '3px';
const box = document.createElement('div');
box.style.cssText = 'position:fixed;bottom:0;left:0;right:0;z-index:100;background:#102e47;color:white;border-top:5px solid #28b89c;padding:18px 5%;font:25px/1.33 system-ui;display:flex;gap:28px;align-items:center;min-height:120px';
const who = document.createElement('strong');
who.style.cssText = 'font-size:18px;letter-spacing:1px;color:#8cede0;min-width:200px;white-space:pre-line';
who.textContent = cue.speaker.toUpperCase() + '\\n' + number + ' / ' + total + '   ·   SCRIPTED';
const caption = document.createElement('span');
caption.textContent = cue.text;
box.append(who,caption);
document.body.append(box);
const rect = target.getBoundingClientRect();
if (rect.top < 0 || rect.top >= box.getBoundingClientRect().top) throw Error('Target off screen');
return document.title;
"""


def capture(command, page, cue, number, total, dest, layout="pilot"):
    """Load a fresh view per cue so edits to earlier scenes cannot affect later ones."""
    command("Navigate", url=page.as_uri())
    action = Path(__file__).with_name("tour.js").read_text() if layout == "tour" else ACTION
    title = command("ExecuteScript", script=action, args=[cue, number, total],
                    newSandbox=False, sandbox=None)
    if cue["view"] in ("editor", "capture"):
        # Give Firefox time to decode the embedded CodeIVE screenshot before capture.
        time.sleep(.35)
    picture = command("TakeScreenshot", id=None, full=False)
    dest.write_bytes(base64.b64decode(picture))
    return title
