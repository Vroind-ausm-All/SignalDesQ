'use strict';
// 2.0.0-dev85 (AP20, U3): Rahmen der Oberfläche – einklappbare Navigation, Benachrichtigungen, Befehle in Strg+K.
// - Navigation: „Einklappen“ in der Seitenleiste (ab 521 px) zeigt nur noch die Zeichen der Bereiche; die Wahl bleibt im
//   Browser gespeichert. Unter 521 px gilt weiter die Schublade (nav.js), zwischen 521 und 790 px ist die Leiste ohnehin schmal.
// - Benachrichtigungen (Glocke neben der Suche): beendete, fehlgeschlagene oder wartende Recherche-Aufträge und überfällige bzw.
//   heute fällige Aufgaben. „Gelesen“ merkt sich der Browser; Inhalte kommen nur aus vorhandenen Abfragen, nichts wird versendet.
// - Strg+K: Sprung in jede Ansicht und Befehle der Oberfläche (search.js zeigt sie unter „Befehle“).
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const store = {
    get(k, d) { try { const v = JSON.parse(localStorage.getItem(k)); return v ?? d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* ohne Speicher: nur für diese Sitzung */ } },
  };

  // ---------------------------------------------------------------- Navigation einklappen
  const NAV_KEY = 'signaldesk.nav.collapsed';
  function setCollapsed(on, save = true) {
    document.body.classList.toggle('nav-collapsed', on);
    const b = $('#navCollapse');
    if (b) {
      b.setAttribute('aria-expanded', String(!on));
      b.setAttribute('aria-label', on ? 'Navigation ausklappen' : 'Navigation einklappen');
      b.title = on ? 'Navigation ausklappen' : 'Navigation einklappen';
      b.querySelector('.nc-label').innerHTML = on ? uiIcon('ausklappen') : `${uiIcon('einklappen')} Einklappen`;
    }
    // Eingeklappt sind nur Zeichen sichtbar: der Name steht dann im Tooltip; der Bildschirmleser liest ihn weiter aus dem Knopf
    $$('#sideNav .nav[data-area], #sideNav .nav-help').forEach(n => {
      if (on) n.title = n.textContent.replace(/\s+/g, ' ').trim().replace(/^[^\wÄÖÜäöü?]+\s*/, ''); else n.removeAttribute('title');
    });
    if (save) store.set(NAV_KEY, on);
  }
  const toggleNav = () => setCollapsed(!document.body.classList.contains('nav-collapsed'));

  // ---------------------------------------------------------------- Benachrichtigungen
  const SEEN_KEY = 'signaldesk.notify.seen';
  const JOB_KIND = {sweep: 'Sammelsuche', website: 'Website-Suche', report: 'Firmen-Berichte', catalog_import: 'GLEIF-Katalog'};
  const JOB_NOTE = {done: ['fertig', 'ok'], partial: ['teilweise fertig', 'warn'], failed: ['fehlgeschlagen', 'bad'],
    quarantaene: ['wartet auf Freigabe nach Wiederherstellung', 'warn'], cancelled: ['abgebrochen', 'off']};
  let jobs = [], seen = new Set(store.get(SEEN_KEY, [])), backTo = null, pollTimer = null;

  function items() {
    const list = [];
    for (const j of jobs) {
      const n = JOB_NOTE[j.status];
      if (!n) continue;
      // Schlüssel enthält den Stand: wird ein Auftrag erneut fertig (Fehlgeschlagene erneut), erscheint er wieder als neu
      list.push({key: `job:${j.id}:${j.status}:${j.done}:${j.failed}`, tone: n[1], go: 'center',
        title: `${JOB_KIND[j.kind] || j.kind}: ${j.label}`, text: `${n[0]} · ${j.done + j.failed + j.skipped} von ${j.total}${j.failed ? ` · ${j.failed} mit Fehler` : ''}`});
    }
    const t = localIsoDate(), open = (typeof tasks !== 'undefined' ? tasks : []).filter(x => !x.done && x.due_date);
    const over = open.filter(x => x.due_date < t), due = open.filter(x => x.due_date === t);
    if (over.length) list.push({key: `tasks:over:${t}:${over.map(x => x.id).join(',')}`, tone: 'bad', go: 'tasks', title: `${over.length} ${over.length === 1 ? 'Aufgabe überfällig' : 'Aufgaben überfällig'}`, text: over.slice(0, 3).map(x => x.title).join(' · ')});
    if (due.length) list.push({key: `tasks:due:${t}:${due.map(x => x.id).join(',')}`, tone: 'warn', go: 'tasks', title: `${due.length} ${due.length === 1 ? 'Aufgabe heute fällig' : 'Aufgaben heute fällig'}`, text: due.slice(0, 3).map(x => x.title).join(' · ')});
    return list;
  }

  function render() {
    const list = items(), unread = list.filter(i => !seen.has(i.key)).length;
    const btn = $('#ntOpen');
    if (btn) {
      btn.querySelector('.nt-count').textContent = unread ? String(unread) : '';
      btn.setAttribute('aria-label', unread ? `Benachrichtigungen, ${unread} neu` : 'Benachrichtigungen');
    }
    const body = $('#ntList');
    if (!body) return;
    // Neu zeichnen nur bei Änderung, und den Fokus an derselben Stelle halten (die Liste aktualisiert sich im Hintergrund)
    const focused = body.contains(document.activeElement) ? $$('#ntList .nt-go').indexOf(document.activeElement) : -1;
    const html = list.length ? list.map((i, n) => `<li class="nt-item is-${i.tone}${seen.has(i.key) ? '' : ' is-new'}">
        <button type="button" class="nt-go" data-nt-go="${esc(i.go)}" data-nt-key="${n}"><b>${seen.has(i.key) ? '' : '<span class="ui-sr">Neu: </span>'}${esc(i.title)}</b><small>${esc(i.text)}</small></button></li>`).join('')
      : '<li class="nt-empty">Keine Benachrichtigungen. Hier erscheinen beendete Recherche-Aufträge und fällige Aufgaben.</li>';
    if (body.dataset.html !== html) {
      body.innerHTML = html;
      body.dataset.html = html;
      if (focused >= 0) ($$('#ntList .nt-go')[Math.min(focused, $$('#ntList .nt-go').length - 1)] || $('#ntTitle'))?.focus();
    }
    $('#ntReadAll').disabled = !unread;
  }

  async function poll() {
    clearTimeout(pollTimer);
    try { const r = await window.apiQuiet('/research/jobs'); jobs = r.jobs || []; } catch (e) { /* Rechte oder Verbindung: Liste bleibt */ }
    render();
    pollTimer = setTimeout(poll, jobs.some(j => ['queued', 'running'].includes(j.status)) ? 15000 : 60000);
  }

  const panelOpen = () => !$('#ntPanel').classList.contains('hidden');
  function openPanel() {
    backTo = document.activeElement;
    render();
    $('#ntPanel').classList.remove('hidden');
    $('#ntOpen').setAttribute('aria-expanded', 'true');
    ($('#ntList .nt-go') || $('#ntTitle')).focus();
    poll();
  }
  function closePanel(focus = true) {
    if (!panelOpen()) return;
    $('#ntPanel').classList.add('hidden');
    $('#ntOpen').setAttribute('aria-expanded', 'false');
    if (focus && backTo && document.contains(backTo)) backTo.focus();
  }
  function markAll() {
    items().forEach(i => seen.add(i.key));
    // Nur aktuelle Schlüssel behalten, damit die Liste im Browser nicht wächst
    seen = new Set([...seen].filter(k => items().some(i => i.key === k)));
    store.set(SEEN_KEY, [...seen]);
    render();
  }

  function buildNotify() {
    const actions = $('.topbar .top-actions');
    if (!actions || $('#ntOpen')) return;
    actions.insertAdjacentHTML('afterbegin', `<div class="nt-wrap"><button type="button" class="btn btn-ghost nt-open" id="ntOpen" aria-haspopup="dialog" aria-expanded="false" aria-controls="ntPanel" aria-label="Benachrichtigungen" title="Benachrichtigungen: Recherche-Aufträge und fällige Aufgaben">${uiIcon('glocke')}<span class="nt-count" aria-hidden="true"></span></button>
      <div class="nt-panel hidden" id="ntPanel" role="dialog" aria-modal="false" aria-labelledby="ntTitle"><div class="nt-head"><h2 id="ntTitle" tabindex="-1">Benachrichtigungen</h2><button type="button" class="ui-txt" id="ntReadAll">Alle als gelesen markieren</button></div>
      <ul class="nt-list" id="ntList"></ul><div class="nt-foot"><button type="button" class="ui-txt" data-nt-go="center">Alle Aufträge ansehen</button><button type="button" class="ui-txt" data-nt-go="tasks">Aufgaben</button></div></div></div>`);
    $('#ntOpen').addEventListener('click', () => (panelOpen() ? closePanel() : openPanel()));
    $('#ntReadAll').addEventListener('click', markAll);
    $('#ntPanel').addEventListener('click', e => {
      const g = e.target.closest('[data-nt-go]');
      if (!g) return;
      const i = g.dataset.ntKey != null ? items()[Number(g.dataset.ntKey)] : null;
      if (i) { seen.add(i.key); store.set(SEEN_KEY, [...seen]); }
      closePanel(false);
      switchView(g.dataset.ntGo);
      if (g.dataset.ntGo === 'center' && window.refreshJobs) window.refreshJobs();
    });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && panelOpen()) { e.preventDefault(); e.stopPropagation(); closePanel(); } }, true);
    document.addEventListener('mousedown', e => { if (panelOpen() && !e.target.closest('.nt-wrap')) closePanel(false); });
    // Pfeiltasten im Panel wie in einem Menü
    $('#ntPanel').addEventListener('keydown', e => {
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      const all = $$('#ntPanel button:not([disabled])'), i = all.indexOf(document.activeElement);
      e.preventDefault();
      all[(i + (e.key === 'ArrowDown' ? 1 : -1) + all.length) % all.length]?.focus();
    });
  }

  // ---------------------------------------------------------------- Befehle für Strg+K
  const VIEW_NAMES = {dashboard: 'Heute · Übersicht', tasks: 'Heute · Aufgaben', workspace: 'Heute · Kontakt & Termine',
    sichten: 'Finden · Sichten', finder: 'Finden · Neue Suche', datacheck: 'Finden · Import', center: 'Finden · Recherche & Berichte',
    research: 'Finden · URL-Recherche', scoring: 'Finden · Website-Scoring', signals: 'Finden · Kaufsignale', report: 'Finden · Firmen-Bericht',
    workbench: 'Finden · Recherche-Arbeitsplatz', signalmonitor: 'Finden · Signalverlauf', geo: 'Finden · Karte', watchlists: 'Firmen · Listen', kpis: 'Angebote · Kennzahlen',
    leads: 'Firmen · Firmenliste', contacts: 'Firmen · Kontakte', pipeline: 'Firmen · Pipeline', compare: 'Firmen · Vergleich', quality: 'Firmen · Datenpflege',
    quotes: 'Angebote · Angebote', orders: 'Angebote · Aufträge & Betreuung', insights: 'Angebote · Auswertung',
    accounting: 'Abrechnen · Rechnungen', expenses: 'Abrechnen · Ausgaben', revenue: 'Abrechnen · Auswertung', tax: 'Abrechnen · Steuer & Export',
    settings: 'Einstellungen', studio: 'Einstellungen · KI-Werkzeuge', playbook: 'Einstellungen · Hilfe & Leitfaden'};
  const words = s => s.toLowerCase().replace(/[·&/-]/g, ' ').replace(/\s+/g, ' ').trim();
  function commands() {
    const go = Object.entries(VIEW_NAMES).map(([view, name]) => ({kind: 'befehl', cmd: 'gehe:' + view, title: `Gehe zu ${name}`, detail: 'Ansicht öffnen',
      words: words(`gehe zu öffnen ansicht ${name} ${(window.signalNav?.SLUG[view] || '').replace(/[/-]/g, ' ')}`), run: () => switchView(view)}));
    return [
      {kind: 'befehl', cmd: 'navigation', title: 'Navigation ein- oder ausklappen', detail: 'Seitenleiste schmal oder breit', words: 'navigation seitenleiste einklappen ausklappen menü schmal breit', run: toggleNav, pin: true},
      {kind: 'befehl', cmd: 'benachrichtigungen', title: 'Benachrichtigungen öffnen', detail: 'Aufträge und fällige Aufgaben', words: 'benachrichtigungen glocke meldungen aufträge hinweise', run: () => openPanel(), pin: true},
      {kind: 'befehl', cmd: 'filterleiste', title: 'Filterleiste der Firmenliste ein- oder ausblenden', detail: 'Phase, Passung, Fälligkeit, Kontakterlaubnis', words: 'filter filterleiste seitenleiste facetten firmen firmenliste',
        run: () => { switchView('leads'); window.leadList?.toggleFacets(); }},
      ...go,
    ];
  }

  function init() {
    const side = $('#sideNav');
    if (side && !$('#navCollapse')) {
      side.querySelector('.side-bottom')?.insertAdjacentHTML('beforebegin', `<button type="button" class="nav-collapse" id="navCollapse" aria-controls="sideNav" aria-expanded="true"><span class="nc-label">${uiIcon('einklappen')} Einklappen</span></button>`);
      $('#navCollapse').addEventListener('click', toggleNav);
    }
    setCollapsed(!!store.get(NAV_KEY, false), false);
    buildNotify();
    render();
    window.searchCommands = commands;
    // Aufgaben kommen mit jedem reload(); die Glocke zieht nach
    document.addEventListener('signaldesk:view', () => render());
    const plainRenderAll = window.renderAll;
    if (typeof plainRenderAll === 'function') window.renderAll = function () { const r = plainRenderAll.apply(this, arguments); render(); return r; };
    setTimeout(poll, 1500);
  }

  window.shell = {setCollapsed, toggleNav, openNotifications: openPanel, closeNotifications: closePanel, notifications: items, poll};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
