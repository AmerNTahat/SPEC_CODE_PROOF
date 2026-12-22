"""Operate a local report through an existing Firefox Marionette session."""
import base64
from pathlib import Path
from time import sleep

from ... import opener


class Dashboard:
    """Capture the same controls and files that a reviewer would select."""

    def __init__(self, command, page):
        self.command = command
        command("Navigate", url=Path(page).resolve(strict=True).as_uri())

    def _run(self, script, *args):
        return self.command("ExecuteScript", script=script, args=list(args),
                            newSandbox=False, sandbox=None)

    def expand(self, label):
        """Open a single named evidence row and return the detail element ID."""
        return self._run("""
            const rows = [...document.querySelectorAll('button.disclose')]
                .filter(el => el.textContent.trim() === arguments[0]);
            if (rows.length !== 1) throw Error('Expected one named row');
            const row = rows[0];
            if (row.getAttribute('aria-expanded') === 'false') row.click();
            return row.getAttribute('aria-controls');
        """, label)

    def click(self, selector):
        """Click a page control, such as a preview button or comparison tab."""
        self._run("document.querySelector(arguments[0]).click()", selector)

    def select(self, selector, value):
        """Select a date or other existing option."""
        self._run("""
            const el = document.querySelector(arguments[0]);
            if (![...el.options].some(opt => opt.value === arguments[1]))
                throw Error('Missing option');
            el.value = arguments[1];
            el.dispatchEvent(new Event('change', {bubbles:true}));
        """, selector, value)

    def comparison(self, label, *, link="a.compare", store=opener.STORE):
        """Click Compare, validate both registered files, and return them in order."""
        detail = self.expand(label)
        uri = self._run("""
            const links = document.getElementById(arguments[0])
                .querySelectorAll(arguments[1]);
            if (links.length !== 1) throw Error('Select one comparison link');
            let target;
            links[0].addEventListener('click', e => {
                e.preventDefault();
                target = e.currentTarget.href;
            }, {once:true});
            links[0].click();
            return target;
        """, detail, link)
        argv = opener.command(uri, Path(store))
        if len(argv) < 4 or argv[-3] not in {"--diff", "diff"}:
            raise ValueError("Expected a registered comparison")
        return tuple(map(Path, argv[-2:]))

    def highlight(self, selector, output, *, top=140, bottom=750):
        """Frame one control, check the caption margin and save a new PNG."""
        self._run("""
            const [selector, top, bottom] = arguments;
            document.getElementById('scp-capture-box')?.remove();
            const target = document.querySelector(selector);
            document.body.style.paddingBottom = '100vh';
            target.scrollIntoView({block:'start', behavior:'instant'});
            if (!target.closest('dialog[open]'))
                window.scrollBy({top:-top, behavior:'instant'});
            const r = target.getBoundingClientRect();
            if (!r.width || !r.height || r.top < 6 || r.bottom > bottom-6
                || r.left < 6 || r.right > innerWidth-6)
                throw Error('Choose a smaller visible target');
            const box = document.createElement('div');
            box.id = 'scp-capture-box';
            box.style.cssText = 'position:fixed;pointer-events:none;z-index:99999;'
                + 'border-radius:8px;border:4px solid #ed7606;'
                + 'box-shadow:0 0 0 1px white;box-sizing:border-box';
            Object.assign(box.style, {top:r.top-5+'px',left:r.left-5+'px',
                width:r.width+10+'px',height:r.height+10+'px'});
            (target.closest('dialog[open]') || document.body).append(box);
        """, selector, top, bottom)
        sleep(.15)
        data = self.command("TakeScreenshot", id=None, full=False)
        with Path(output).open("xb") as file:
            file.write(base64.b64decode(data, validate=True))
