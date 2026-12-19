(() => {
  const get = selector => document.querySelector(selector);
  const groups = [...document.querySelectorAll('tbody[data-status]')];
  for (const group of groups) {
    const titles = group.closest("table").tHead.rows[0].cells;
    for (const cell of group.rows[0].querySelectorAll("td")) cell.dataset.label = titles[cell.cellIndex].textContent;
  }
  const search = get('input'), filter = get('.controls select'), expand = get('#expand');
  const plots = get('#plots'), charts = get('#charts');
  const visible = () => groups.filter(group => !group.hidden);
  const open = (group, value) => {
    group.querySelector('.detail').hidden = !value;
    group.querySelector('button').setAttribute('aria-expanded', String(value));
  };
  const closed = group => group.querySelector('.detail').hidden;
  function update() {
    const shown = visible();
    expand.disabled = !shown.length;
    expand.textContent = shown.some(closed) ? 'Expand all' : 'Collapse all';
    get('output').textContent = shown.length + ' of ' + groups.length + ' rows';
    get('#empty').hidden = !!shown.length;
  }
  function apply() {
    const term = search.value.trim().toLowerCase();
    for (const group of groups) {
      group.hidden = !!filter.value && group.dataset.status !== filter.value ||
                     !group.textContent.toLowerCase().includes(term);
      if (term && !group.hidden) open(group, true);
    }
    for (const section of document.querySelectorAll('section')) {
      section.hidden = !section.querySelector('tbody:not([hidden])');
    }
    update();
  }
  for (const group of groups) {
    open(group, false);
    group.querySelector('button').onclick = () => { open(group, closed(group)); update(); };
  }
  expand.onclick = () => {
    const value = visible().some(closed);
    visible().forEach(group => open(group, value));
    update();
  };
  charts.hidden = true;
  plots.onclick = () => {
    charts.hidden = !charts.hidden;
    plots.textContent = charts.hidden ? 'Show charts' : 'Hide charts';
    plots.setAttribute('aria-expanded', String(!charts.hidden));
  };
  search.oninput = filter.onchange = apply;
  get('.controls').hidden = false;
  apply();
})();

(() => {
  const dialog = document.querySelector('dialog');
  if (!dialog) return;
  const templates = new Map([...document.querySelectorAll('template[data-path]')].map(t => [t.dataset.path, t]));
  const body = document.querySelector('#fileBody');
  document.querySelector('#dismiss').onclick = () => dialog.close();
  document.querySelectorAll('button.preview').forEach(button => {
    button.onclick = () => {
      const {path, line, uri, editor} = button.dataset;
      document.querySelector('#fileTitle').textContent = path;
      const source = document.querySelector('#sourceOpen');
      source.href = uri;
      source.textContent = 'Open in ' + editor + ' ↗';
      body.replaceChildren(templates.get(path).content.cloneNode(true));
      dialog.showModal();
      body.scrollTop = 0;
      const selected = body.querySelector('[data-line="' + line + '"]');
      if (selected) {
        selected.classList.add('focusLine');
        selected.scrollIntoView({block:'center'});
      }
    };
  });
})();

if (location.hash === '#impact') {
  const panel = document.getElementById('impact');
  if (panel) {
    panel.open = true;
    panel.scrollIntoView();
  }
}

if (location.hash === '#charts' && document.querySelector('#charts').hidden) {
  document.querySelector('#plots').click();
  document.querySelector('#charts').scrollIntoView();
}
