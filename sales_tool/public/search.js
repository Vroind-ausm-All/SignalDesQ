'use strict';
// 2.0.0-dev34 (Roadmap M10): Globale Suche – Firma, Chance, Angebot, Rechnungsnummer. Strg+K bzw. ⌘K öffnet, Pfeiltasten und
// Enter wählen, Escape schließt; der Fokus kehrt an die vorherige Stelle zurück. Nur lesend.
// 2.0.0-dev50: dazu Befehle – „Neue Firma anlegen“ öffnet das vorhandene Anlegen (der globale Knopf in der Kopfzeile entfiel).
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  let items = [], active = -1, back = null, timer = null, seq = 0, ctl = null;
  // 2.0.0-dev85 (AP20, U3): weitere Befehle aus shell.js – Sprung in jede Ansicht, Navigation, Benachrichtigungen, Filterleiste.
  // Ohne Eingabe stehen nur die angehefteten Befehle da; ab einem Zeichen alle, die passen.
  const BASE = [{kind: 'befehl', cmd: 'neue_firma', title: 'Neue Firma anlegen', detail: 'Firma oder Anfrage erfassen', words: 'neue neu firma anlegen erfassen hinzufügen lead kunde anfrage', pin: true}];
  const allCommands = () => BASE.concat(typeof window.searchCommands === 'function' ? window.searchCommands() : []);
  const NOTE = 'Mindestens zwei Zeichen. Personen werden nicht durchsucht.';
  // Befehl passt, wenn jedes eingegebene Wort am Anfang eines seiner Stichwörter steht („neu fi“, „firma anl“)
  const fits = (c, q) => q.toLowerCase().split(/\s+/).filter(Boolean).every(w => c.words.split(' ').some(k => k.startsWith(w)));
  // Symbol je Treffer: bei Befehlen das der Zielansicht, sonst das des Bereichs
  const ICON = {firma: 'firmen', chance: 'pipeline', angebot: 'angebote', rechnung: 'rechnung', filter: 'filter',
    neue_firma: 'plus', navigation: 'einklappen', benachrichtigungen: 'glocke', filterleiste: 'filter',
    dashboard: 'heute', tasks: 'aufgabe', workspace: 'termin', sichten: 'fund', finder: 'finden', datacheck: 'hochladen', center: 'bericht', workbench: 'liste',
    research: 'website', scoring: 'bewertung', signals: 'signal', signalmonitor: 'signal', report: 'bericht', geo: 'karte',
    leads: 'firmen', contacts: 'personen', pipeline: 'pipeline', compare: 'vergleich', watchlists: 'merken', quality: 'datenpflege',
    quotes: 'angebote', orders: 'auftrag', insights: 'kennzahl', kpis: 'kennzahl', accounting: 'abrechnen', expenses: 'ausgabe', revenue: 'kennzahl', tax: 'steuer',
    settings: 'einstellungen', studio: 'ki', playbook: 'hilfe'};
  const iconOf = i => ICON[String(i.cmd || i.kind).replace('gehe:', '')] || 'start';
  function option(i) {
    const n = items.push(i) - 1;
    return `<li role="option" id="gs-opt-${n}" data-gs="${n}" data-gs-kind="${esc(i.kind)}" aria-selected="false">${uiIcon(iconOf(i))}${esc(i.title)}${i.detail ? `<small>${esc(i.detail)}</small>` : ''}</li>`;
  }
  const commandGroup = list => (list.length ? '<li class="gs-group" role="presentation">Befehle</li>' + list.map(option).join('') : '');
  function showCommands(q = '') {
    items = [];
    $('#gsResults').innerHTML = commandGroup(q ? allCommands().filter(c => fits(c, q)).slice(0, 12) : allCommands().filter(c => c.pin));
    $('#gsNotice').textContent = NOTE;
    active = -1;
    select(0);
  }

  function build() {
    document.body.insertAdjacentHTML('beforeend', `<div class="gs-backdrop hidden" id="gsBackdrop"><div class="gs-dialog" role="dialog" aria-modal="true" aria-label="Suchen">
      <input id="gsInput" type="search" maxlength="80" autocomplete="off" placeholder="Firma, Chance, Angebots- oder Rechnungsnummer …" role="combobox" aria-expanded="true" aria-controls="gsResults" aria-autocomplete="list">
      <ul class="gs-results" id="gsResults" role="listbox" aria-label="Treffer"></ul><p class="muted" id="gsNotice">Mindestens zwei Zeichen. Personen werden nicht durchsucht.</p></div></div>`);
    $('#gsBackdrop').addEventListener('mousedown', e => { if (e.target.id === 'gsBackdrop') close(); });
    $('#gsInput').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 150); });
    $('#gsInput').addEventListener('keydown', e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); select(active + (e.key === 'ArrowDown' ? 1 : -1)); }
      else if (e.key === 'Enter') { e.preventDefault(); if (items[active]) go(items[active]); }
      else if (e.key === 'Escape') { e.preventDefault(); close(); }
      else if (e.key === 'Tab') e.preventDefault();  // Fokus bleibt im Dialog
    });
    $('#gsResults').addEventListener('click', e => { const o = e.target.closest('[data-gs]'); if (o) go(items[Number(o.dataset.gs)]); });
  }

  function select(i) {
    if (!items.length) return;
    active = (i + items.length) % items.length;
    $$('#gsResults [role=option]').forEach((o, n) => o.setAttribute('aria-selected', String(n === active)));
    const cur = $(`#gsResults [data-gs="${active}"]`);
    if (cur) { cur.scrollIntoView({block: 'nearest'}); $('#gsInput').setAttribute('aria-activedescendant', cur.id); }
  }

  async function run() {
    const q = $('#gsInput').value.trim(), mine = ++seq;
    ctl?.abort();  // 2.0.0-dev85 (U9): die vorige Suche wird abgebrochen, nicht nur ihre Antwort verworfen
    if (q.length < 2) { showCommands(q); return; }
    ctl = new AbortController();
    try {
      const get = path => (window.apiQuiet ? window.apiQuiet(path, {signal: ctl.signal}) : api(path, 'GET', undefined, {signal: ctl.signal}));
      const [r, fl] = await Promise.all([get('/suche?q=' + encodeURIComponent(q)), get('/suche/filter?q=' + encodeURIComponent(q)).catch(() => null)]);
      if (mine !== seq) return;  // veraltete Antwort
      items = [];
      const cmds = allCommands().filter(c => fits(c, q)).slice(0, 8);
      // 2.0.0-dev87 (AP21, U8): erkannte Filter als eigener Eintrag – sie erscheinen in der Liste als Chips und lassen sich einzeln entfernen
      const asFilter = fl && fl.recognized && window.leadList ? [{kind: 'filter', title: 'Firmenliste filtern: ' + fl.filters.map(f => f.label).join(' · '),
        detail: 'Jeder Filter erscheint in der Liste und lässt sich einzeln entfernen', run: () => window.leadList.applyFilters(fl.filters)}] : [];
      $('#gsResults').innerHTML = (asFilter.length ? '<li class="gs-group" role="presentation">Als Filter</li>' + asFilter.map(option).join('') : '')
        + r.groups.map(g => `<li class="gs-group" role="presentation">${esc(g.label)}</li>` + g.items.map(option).join('')).join('') + commandGroup(cmds);
      $('#gsNotice').textContent = r.notice || `${r.total} Treffer – Enter öffnet, Escape schließt.`;
      active = -1;
      if (items.length) select(0);
    } catch (e) { if (e.name !== 'AbortError') $('#gsNotice').textContent = e.message; }
  }

  function open() {
    if (!$('#gsBackdrop')) build();
    back = document.activeElement;
    $('#gsBackdrop').classList.remove('hidden');
    $('#gsInput').value = '';
    showCommands();
    $('#gsInput').focus();
  }

  function close(keepFocus) {
    $('#gsBackdrop')?.classList.add('hidden');
    if (!keepFocus && back && document.contains(back)) back.focus();
  }

  async function go(i) {
    close(true);
    try {
      if (i.run) await i.run();
      else if (i.kind === 'befehl' && i.cmd === 'neue_firma') await showModal();
      else if (i.kind === 'firma' || i.kind === 'chance') { switchView('leads'); await showModal(i.lead_id); }
      else if (i.kind === 'angebot') { switchView('quotes'); await window.wsOpenProposal?.(i.id); $('#quoteSaved')?.scrollIntoView({block: 'start'}); }
      else if (i.kind === 'rechnung') {  // 2.0.0-dev53: Rechnung direkt öffnen (Entwurf im Editor, sonst die geöffnete Rechnung)
        switchView('accounting');
        if (window.accOpenInvoice) await window.accOpenInvoice(i.id); else toast(`Rechnung ${i.title}: in der Rechnungsliste öffnen`);
      }
    } catch (e) { toast(e.message, true); }
  }

  window.openGlobalSearch = open;
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === 'k' || e.key === 'K')) { e.preventDefault(); open(); }
  });
  document.addEventListener('DOMContentLoaded', () => $('#gsOpen')?.addEventListener('click', open));
})();
