# Capture a dashboard comparison

Use a trusted local report that has registered file pairs. The example uses Firefox with the repository's Marionette helper. Run Python from the repository root with `workbench` on the module search path. Supply an HTML file as `page`, a new output directory as `out`, and the absolute path to the CodeIVE or VSCodium desktop executable as `editor`.

```python
from demos.browser import browser
from inspecta_scp.reporting.video.capture.dashboard import Dashboard
from inspecta_scp.reporting.video.capture.editor import record

out.mkdir()
with browser() as command:
    view = Dashboard(command, page)
    view.highlight(".metrics", out / "summary.png")
    pair = view.comparison("Regulate.sysml")
record(editor, pair, out / "revisions.mp4", 20, [(1, 309), (11, 333)])
```

Choose an exact dashboard row label. If a row contains several comparisons, pass a CSS selector that matches one link using `link=`. The evidence registry checks both file fingerprints. The left file comes first. Use `expand`, `select` and `click` to navigate, then `highlight` to frame a visible control and capture a PNG. Leave the bottom of the viewport clear for captions.

The recorder uses Linux, xvfb-run, Xvfb, xauth, xwininfo, libX11, libXtst and FFmpeg with x11grab and libx264. It creates a temporary editor profile with syntax colors and a 1600 × 690 display. Each jump gives seconds since recording began and the destination line. Review the captured file for legibility, sensitive data and the correct comparison before publication.
