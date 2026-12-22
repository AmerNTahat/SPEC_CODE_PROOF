"""Move to requested lines and record the editor inside xvfb-run."""
import ctypes as C
import json
import os
import re
import subprocess as sp
import sys
import time


def _capture(output, duration, jumps, editor):
    """Use only the private display created by the parent."""
    process = sp.Popen(editor, stdout=sp.DEVNULL)
    try:
        time.sleep(5)
        tree = sp.check_output(["xwininfo", "-root", "-tree"], text=True)
        windows = re.findall(r'(0x\w+) ".*?" .*? (\d+)x(\d+)\+', tree)
        if not windows or process.poll() is not None:
            raise RuntimeError("Editor window unavailable")
        wid = int(max(windows, key=lambda w: int(w[1])*int(w[2]))[0], 16)
        x = C.CDLL("libX11.so.6")
        xt = C.CDLL("libXtst.so.6")
        x.XOpenDisplay.restype = C.c_void_p
        display = C.c_void_p(x.XOpenDisplay(None))
        if not display:
            raise RuntimeError("Could not open virtual display")
        x.XMoveResizeWindow(display, wid, 0, 0, 1600, 690)
        x.XSetInputFocus(display, wid, 1, 0)

        def press(*keys):
            codes = [x.XKeysymToKeycode(display, x.XStringToKeysym(k.encode())) for k in keys]
            for code in codes:
                xt.XTestFakeKeyEvent(display, code, 1, 0)
            for code in reversed(codes):
                xt.XTestFakeKeyEvent(display, code, 0, 0)
            x.XSync(display, 0)
            time.sleep(.14)

        press("Escape")
        with sp.Popen(["ffmpeg", "-loglevel", "error", "-n", "-f", "x11grab",
                       "-framerate", "10", "-video_size", "1600x690",
                       "-i", os.environ["DISPLAY"], "-t", duration, "-c:v", "libx264",
                       "-preset", "ultrafast", "-threads", "2", "-pix_fmt", "yuv420p",
                       "-crf", "12", output]) as recorder:
            start = time.monotonic()
            for at, line in jumps:
                time.sleep(max(0, start + at - time.monotonic()))
                press("Control_L", "g")
                for digit in str(line):
                    press(digit)
                press("Return")
            if recorder.wait() or process.poll() is not None:
                raise RuntimeError("Editor capture failed")
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except sp.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    _capture(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), sys.argv[4:])
