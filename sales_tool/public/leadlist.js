'use strict';
// 2.0.0-dev15 (Produktreview M09/U09): Firmenliste als bearbeitbare Arbeitsmenge.
// - Standardspalten: Firma, nächster Schritt mit Fälligkeit, Phase, Passung, letzter Kontakt; Kaufsignal und Leistung zuschaltbar.
// - 2.0.0-dev50: Spalten Firma · Nächster Schritt · Fällig · Phase · Passung · ›; Letzter Kontakt, Kaufsignal, Leistung unter „Spalten ▾“.
// - Arbeitsansichten als Chips (Heute fällig, Ohne nächsten Schritt, …) und eigene, gespeicherte Ansichten.
// - Aktive Filter und Trefferzahl sind immer sichtbar; ein leeres Ergebnis sagt, ob es noch keine Firmen gibt oder nur der Filter nichts liefert.
// Ersetzt renderLeads aus app.js; Filter wirken nur in der Anzeige, an den Firmendaten ändert sich nichts.
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const PRESETS = [
    {key: 'alle', label: 'Alle'},
    {key: 'heute', label: 'Heute fällig'},
    {key: 'ohne_schritt', label: 'Ohne nächsten Schritt'},
    {key: 'angebote', label: 'Angebote nachfassen'},
    {key: 'recherche', label: 'Recherche prüfen'},
    {key: 'passung_ab', label: 'Passung A/B'},
    {key: 'kunden', label: 'Bestandskunden'},
  ];
  const CLOSED = ['gewonnen', 'verloren', 'gesperrt'];
  const CONTACT = ['qualifiziert', 'kontakt', 'antwort', 'termin', 'angebot'];
  const COLS_KEY = 'signaldesk.leadlist.cols', FACETS_KEY = 'signaldesk.leadlist.facets', SIZE_KEY = 'signaldesk.leadlist.pagesize';
  let preset = 'alle', saved = [], extra = readCols();
  // 2.0.0-dev86 (AP17, U5): Ansichtszustand je Konto – Spalten, Sortierung, Seitengröße und Filterleiste liegen auf dem Server
  // (/api/ui/prefs, mit Login je Konto); localStorage ist nur die schnelle Kopie für den ersten Aufbau. Geteilte Ansichten des
  // Teams (shared) enthalten nur Filter, Spalten und Sortierung – nie Firmen.
  let shared = [], personal = false, sortKey = '', sortDir = 'asc', prefTimer = null;
  // 2.0.0-dev85 (AP20, U9): Seiten statt einer Tabelle mit allen Firmen – bei 5.000 Firmen zeichnet die Liste nur die gewählte Seite
  const SIZES = [50, 100, 250];
  let size = SIZES.includes(readNum(SIZE_KEY)) ? readNum(SIZE_KEY) : 100, page = 0, lastSig = '';
  function readNum(k) { try { return Number(localStorage.getItem(k)) || 0; } catch (e) { return 0; } }

  function readCols() { try { const v = JSON.parse(localStorage.getItem(COLS_KEY) || '[]'); return Array.isArray(v) ? v : []; } catch (e) { return []; } }
  function writeCols() { try { localStorage.setItem(COLS_KEY, JSON.stringify(extra)); } catch (e) { /* ohne Speicher: nur für diese Sitzung */ } }
  const rank = id => (window.leadGradeRank ? window.leadGradeRank(id) : 2);

  const TEST = {
    alle: () => true,
    heute: l => !!l.next_date && l.next_date <= localIsoDate() && !CLOSED.includes(l.stage),
    ohne_schritt: l => CONTACT.includes(l.stage) && !l.next_date,
    angebote: l => l.stage === 'angebot',
    recherche: l => l.stage === 'recherche',
    passung_ab: l => rank(l.id) <= 1 && !CLOSED.includes(l.stage),
    kunden: l => l.stage === 'gewonnen',
  };

  // 2.0.0-dev85 (AP20, U3): Filterleiste – innerhalb einer Gruppe „oder“, zwischen den Gruppen „und“; wirkt nur auf die Anzeige
  const GRADE_OF = ['A', 'B', '?', 'C', 'X'];
  const FACETS = {
    passung: {label: 'Passung', opts: () => [['A', 'A – passt gut'], ['B', 'B – passt'], ['?', 'Unbekannt oder abgeschlossen'], ['C', 'C – passt kaum'], ['X', 'Ausschluss']],
      test: (l, v) => v.includes(GRADE_OF[rank(l.id)] || '?')},
    faellig: {label: 'Fälligkeit', opts: () => [['ueber', 'Überfällig'], ['heute', 'Heute'], ['woche', 'In den nächsten 7 Tagen'], ['ohne', 'Ohne Datum']],
      test: (l, v) => v.includes(dueKey(l))},
    erlaubnis: {label: 'Kontakterlaubnis', opts: () => Object.entries(typeof permissionNames !== 'undefined' ? permissionNames : {}),
      test: (l, v) => v.includes(l.permission || 'unbekannt')},
  };
  let facets = {passung: [], faellig: [], erlaubnis: []}, facetsOn = (() => { try { return localStorage.getItem(FACETS_KEY) === '1'; } catch (e) { return false; } })();
  function dueKey(l) {
    const d = l.next_date || '', t = localIsoDate();
    if (!d) return 'ohne';
    if (d < t) return 'ueber';
    if (d === t) return 'heute';
    const week = addIsoDays(t, 7);
    return d <= week ? 'woche' : 'spaeter';
  }
  const facetOk = (l, skip) => skip === true || Object.entries(facets).every(([k, v]) => k === skip || !v.length || FACETS[k].test(l, v));

  function matches(l, q, stage, p, skip) {
    if (!(TEST[p](l) && (!stage || l.stage === stage) && facetOk(l, skip))) return false;
    if (!q) return true;
    // 2.0.0-dev87 (U8): jedes Wort muss vorkommen (Reihenfolge egal); dazu Branche und Ort
    const hay = [l.company, l.signal_note, l.note, l.next_step, l.industry, l.location, l.city].join(' ').toLowerCase();
    return q.split(/\s+/).every(w => hay.includes(w));
  }

  function facetPanel(q, stage) {
    return Object.entries(FACETS).map(([k, f]) => {
      const base = leads.filter(l => matches(l, q, stage, preset, k));
      return `<fieldset class="ll-facet"><legend>${esc(f.label)}</legend>${f.opts().map(([v, label]) => {
        const n = base.filter(l => f.test(l, [v])).length, on = facets[k].includes(v);
        return `<label class="ll-facet-opt"><input type="checkbox" data-ll-facet="${k}" value="${esc(v)}" ${on ? 'checked' : ''}> <span>${esc(label)}</span> <small class="ui-count">${n}</small></label>`;
      }).join('')}</fieldset>`;
    }).join('') + '<button type="button" class="ui-txt" data-ll-reset>Alle Filter zurücksetzen</button>';
  }

  // 2.0.0-dev50: häufige Ansichten als Reiter, die übrigen unter „Weitere ▾“; eigene Ansichten ebenfalls als Reiter
  const FREQUENT = ['alle', 'heute', 'ohne_schritt'];
  // Spalten der Liste: Firma · Nächster Schritt · Fällig · Phase · Passung · (zuschaltbar) · ›
  const COLS = {last: ['LETZTER KONTAKT', '120px'], signal: ['KAUFSIGNAL', 'minmax(0,1.2fr)'], offer: ['LEISTUNG', 'minmax(0,1fr)']};
  const OPTIONAL = ['last', 'signal', 'offer'];
  const shown = () => OPTIONAL.filter(k => extra.includes(k));
  const STAGE_ORDER = ['recherche', 'qualifiziert', 'kontakt', 'antwort', 'termin', 'angebot', 'gewonnen', 'verloren', 'gesperrt'];
  const txt = v => String(v || '').toLocaleLowerCase('de-DE');
  // Leere Werte stehen in beiden Richtungen am Ende
  const SORTS = {
    company: l => txt(l.company), next: l => txt(l.next_step), due: l => l.next_date || '', stage: l => STAGE_ORDER.indexOf(l.stage),
    fit: l => rank(l.id), last: l => l.last_contact || '', signal: l => txt(l.signal_type === 'kein_signal' ? '' : config.signals[l.signal_type]?.[1]),
    offer: l => txt(l.offer && config.offers[l.offer] ? config.offers[l.offer].title : ''),
  };
  function bySort(a, b) {
    const va = SORTS[sortKey](a), vb = SORTS[sortKey](b), ea = va === '' || va === -1, eb = vb === '' || vb === -1;
    if (ea !== eb) return ea ? 1 : -1;
    const c = typeof va === 'number' ? va - vb : String(va).localeCompare(String(vb), 'de-DE');
    return (sortDir === 'desc' ? -c : c) || a.id - b.id;
  }
  const shortDate = d => new Intl.DateTimeFormat('de-DE', {day: 'numeric', month: 'short'}).format(new Date(`${d}T12:00:00`));

  function nextCell(l) {
    if (!l.next_step && !l.next_date) return CONTACT.includes(l.stage) ? '<span class="ui-pill is-attention">kein nächster Schritt</span>' : '<span class="muted">–</span>';
    return `<span class="ui-cut">${esc(short(l.next_step || 'Termin ohne Beschreibung', 80))}</span>`;
  }

  // Fälligkeit als Status-Pille: rot überfällig, gelb heute, sonst das Datum ohne Farbe
  function dueCell(l) {
    const t = localIsoDate(), d = l.next_date || '';
    if (!d) return l.next_step ? '<span class="muted">ohne Datum</span>' : '<span class="muted">–</span>';
    if (d < t) return `<span class="ui-pill is-overdue" title="überfällig seit ${esc(fmtDate(d))}">überfällig</span><small>seit ${esc(shortDate(d))}</small>`;
    if (d === t) return '<span class="ui-pill is-attention">heute</span>';
    return `<span title="${esc(fmtDate(d))}">${esc(shortDate(d))}</span>`;
  }

  function stagePill(stage) {
    const tone = stage === 'gewonnen' ? ' is-done' : ['verloren', 'gesperrt'].includes(stage) ? ' is-overdue' : stage === 'angebot' ? ' is-underway' : '';
    return `<span class="ui-pill${tone}">${esc(stageNames[stage] || stage)}</span>`;
  }

  // Spaltenköpfe sortieren: erster Klick aufsteigend, zweiter absteigend, dritter zurück zur Reihenfolge der Ansicht
  function th(key, label, cls = '') {
    const on = sortKey === key, dir = on ? (sortDir === 'asc' ? 'ascending' : 'descending') : '';
    const mark = on ? (sortDir === 'asc' ? ' ↑' : ' ↓') : '';
    return `<th${cls ? ` class="${cls}"` : ''}${dir ? ` aria-sort="${dir}"` : ''}><button type="button" class="ll-sort" data-ll-sort="${key}" title="Nach ${esc(label.toLowerCase())} sortieren">${esc(label)}${mark}</button></th>`;
  }
  function head() {
    return `<tr class="ui-row-head">${th('company', 'FIRMA')}${th('next', 'NÄCHSTER SCHRITT')}${th('due', 'FÄLLIG')}${th('stage', 'PHASE', 'll-stage')}${th('fit', 'PASSUNG')}<th class="ll-source">QUELLE</th>${shown().map(k => th(k, COLS[k][0])).join('')}<th><span class="ui-sr">Schnellansicht</span></th></tr>`;
  }

  // Spaltenbreiten folgen den zugeschalteten Spalten (CSSOM, die CSP erlaubt keine style-Attribute im HTML)
  function columns() {
    // Schnellansicht offen (ab 1280 px rückt die Liste zur Seite): schmale Liste mit Firma · Phase · Knopf, der Rest steht im Panel
    const narrow = typeof peek !== 'undefined' && peek.open && peek.source === 'leads' && matchMedia('(min-width:1280px)').matches;
    const tpl = narrow ? 'minmax(0,1fr) 128px 36px' : ['minmax(0,1.4fr)', 'minmax(0,1.1fr)', '80px', '94px', 'minmax(0,1.4fr)', 'minmax(0,1fr)', ...shown().map(k => COLS[k][1]), '36px'].join(' ');
    $('#leadTable')?.style.setProperty('--ui-cols', tpl);
  }

  function row(l) {
    const cells = {
      last: () => `<td>${l.last_contact ? esc(fmtDate(l.last_contact)) : '<span class="muted">noch keiner</span>'}</td>`,
      signal: () => `<td class="ui-main"><b>${esc(short(config.signals[l.signal_type]?.[1] || '', 46))}</b><small>${l.signal_source ? '✓ Beleg vorhanden' : 'Ohne Beleg'}</small></td>`,
      offer: () => `<td class="ui-cut">${l.offer && config.offers[l.offer] ? esc(config.offers[l.offer].title) : '<span class="muted">noch nicht gewählt</span>'}</td>`,
    };
    return `<tr class="ui-row" data-lead="${l.id}" tabindex="0" title="Akte öffnen"><td class="ui-main"><b>${esc(l.company)}</b><small>${esc(l.industry || 'Branche unbekannt')} · ${l.employees || '?'} MA</small><span class="ll-source-mobile">${esc(sourceCaption(l.origin))}${l.origin ? ' · ' + esc(sourceDate(l.origin)) : ''}</span></td>
      <td class="ll-next">${nextCell(l)}</td><td class="ll-due">${dueCell(l)}</td><td class="ll-stage">${stagePill(l.stage)}</td><td class="fit-cell" title="${window.leadGradeTitle ? esc(window.leadGradeTitle(l.id)) : ''}">${window.leadGradeCell ? window.leadGradeCell(l.id) : ''}</td>
      <td class="ui-main ll-source" title="${esc(sourceCaption(l.origin))} · ${esc(sourceDate(l.origin))}"><b>${esc(sourceCaption(l.origin))}</b><small>${l.origin ? esc(sourceDate(l.origin)) : 'Kein Quelleneintrag'}</small></td>
      ${shown().map(k => cells[k]()).join('')}<td class="ll-peek-cell"><button type="button" class="ll-peek-btn" data-ll-peek="${l.id}" aria-label="Schnellansicht ${esc(l.company)}" title="Schnellansicht (Leertaste)">›</button></td></tr>`;
  }


  // 2.0.0-dev84 (AP16, U3): Schnellansicht (472 px) neben der Liste. Klick oder Enter auf die Zeile öffnet wie bisher die Firmenakte
  // (Vollansicht); die Schnellansicht öffnet der Knopf am Zeilenende oder die Leertaste auf der Zeile. Sie zeigt nur, was die Liste
  // ohnehin geladen hat – keine Abfrage, keine Änderung. Escape schließt und gibt den Fokus an die Zeile zurück; „Vorherige/Nächste“
  // folgen der sichtbaren Reihenfolge der Liste.
  // 2.0.0-dev85 (AP20, U3): auch neben der Pipeline – Quelle ist die Liste, aus der sie geöffnet wurde (Zeilen bzw. Karten)
  const peek = (function () {
    let openId = null, source = 'leads';
    const SOURCES = {
      leads: {view: '#viewLeads', items: '#leadRows tr[data-lead]', id: r => Number(r.dataset.lead), focus: r => r},
      pipeline: {view: '#viewPipeline', items: '#pipelineBoard [data-pcard]', id: r => Number(r.dataset.pcard), focus: r => r.querySelector('[data-ll-peek]') || r},
    };
    const src = () => SOURCES[source];
    const panel = () => $('#leadPeek');
    const rows = () => [...document.querySelectorAll(src().items)];
    const rowOf = id => rows().find(r => src().id(r) === id);
    const idOf = r => src().id(r);
    const fact = (label, html) => `<dt>${esc(label)}</dt><dd>${html}</dd>`;
    const text = (v, fallback) => (v ? esc(v) : `<span class="muted">${esc(fallback)}</span>`);

    function body(l) {
      const blocked = l.stage === 'gesperrt' || l.permission === 'nicht_kontaktieren';
      const idx = rows().findIndex(r => idOf(r) === l.id), n = rows().length;
      const more = source === 'leads' && (page + 1) * size < leads.filter(x => matches(x, $('#leadSearch').value.toLowerCase().trim(), $('#stageFilter').value, preset)).length;
      const signal = l.signal_type && l.signal_type !== 'kein_signal' ? `${esc(config.signals[l.signal_type]?.[1] || l.signal_type)} <small>${l.signal_source ? '✓ Beleg vorhanden' : 'ohne Beleg'}</small>` : '<span class="muted">keins erfasst</span>';
      return `<div class="ll-peek-head"><div><span class="ui-meta">Schnellansicht${n ? ` · ${idx + 1} von ${n}${source === 'leads' && (page > 0 || more) ? ` (Seite ${page + 1})` : ''}` : ''}</span><h2 id="leadPeekTitle" tabindex="-1">${esc(l.company)}</h2>
        <small class="muted">${esc([l.industry || 'Branche unbekannt', `${l.employees || '?'} MA`, l.location].filter(Boolean).join(' · '))}</small></div>
        <button type="button" class="icon-close" data-ll-peek-close aria-label="Schnellansicht schließen">${uiIcon('schliessen')}</button></div>
        ${blocked ? '<p class="ll-peek-block" role="note"><b>Keine Kontaktaufnahme.</b> Diese Firma ist gesperrt bzw. hat widersprochen.</p>' : ''}
        <dl class="ll-peek-facts">
          ${fact('Quelle', esc(sourceCaption(l.origin)) + (l.origin ? '<small>' + esc(sourceDate(l.origin)) + '</small>' : ''))}
          ${fact('Phase', stagePill(l.stage))}
          ${fact('Nächster Schritt', nextCell(l))}
          ${fact('Fällig', dueCell(l))}
          ${fact('Passung', window.leadGradeCell ? window.leadGradeCell(l.id) : '<span class="muted">–</span>')}
          ${fact('Kontakterlaubnis', text(permissionNames[l.permission], 'ungeklärt'))}
          ${fact('Kontaktweg', text(routeNames[l.contact_route], 'noch offen'))}
          ${fact('Kaufsignal', signal)}
          ${fact('Leistung', text(l.offer && config.offers[l.offer] ? config.offers[l.offer].title : '', 'noch nicht gewählt'))}
          ${fact('Letzter Kontakt', text(l.last_contact ? fmtDate(l.last_contact) : '', 'noch keiner'))}
          ${fact('Website', text(l.website, 'unbekannt'))}
        </dl>
        ${l.note ? `<p class="ll-peek-note">${esc(short(l.note, 300))}</p>` : ''}
        <div class="ll-peek-actions"><button type="button" class="btn btn-primary" data-ll-peek-open>Akte öffnen</button>
          ${compareButtons(l)}
          <button type="button" class="btn btn-ghost" data-ll-peek-step="-1" ${idx <= 0 && !(source === 'leads' && page > 0) ? 'disabled' : ''}>‹ Vorherige</button>
          <button type="button" class="btn btn-ghost" data-ll-peek-step="1" ${idx < 0 || (idx >= n - 1 && !more) ? 'disabled' : ''}>Nächste ›</button></div>
        <p class="ui-small">Nur Anzeige. Ändern, Kontakt planen und Belege prüfen in der Firmenakte.</p>`;
    }

    // 2.0.0-dev86 (AP17): Firma in den Vergleich (Company Compare, vergleich.js) – höchstens vier
    function compareButtons(l) {
      const cv = window.compareView;
      if (!cv) return '';
      const n = cv.ids.length, has = cv.ids.includes(l.id);
      return `<button type="button" class="btn btn-ghost" data-ll-compare="${l.id}" ${has || n >= 4 ? 'disabled' : ''}>${has ? 'Im Vergleich' : 'Vergleichen'}</button>`
        + (n ? `<button type="button" class="btn btn-ghost" data-ll-compare-open>Vergleich öffnen (${n})</button>` : '')
        // 2.0.0-dev102 (U4): auf eine Firmenliste setzen – das Auswahlfeld kommt aus ansichten.js
        + `<button type="button" class="btn btn-ghost" data-wl-add="${l.id}" aria-haspopup="dialog">Zur Liste</button>`;
    }

    function show(id, focus = true, from) {
      if (from && from !== source) { if (openId) close(false); source = from; }
      const l = leads.find(x => x.id === id), p = panel();
      if (!l || !p) return close(false);
      openId = id;
      p.innerHTML = body(l);
      p.removeAttribute('aria-label');
      p.setAttribute('aria-labelledby', 'leadPeekTitle');  // nur solange es die Überschrift gibt
      p.classList.remove('hidden');
      Object.values(SOURCES).forEach(x => $(x.view)?.classList.toggle('has-peek', x === src()));
      columns();
      rows().forEach(r => r.classList.toggle('is-peek', idOf(r) === id));
      if (focus) $('#leadPeekTitle')?.focus();
    }

    function close(back = true) {
      const id = openId, p = panel();
      openId = null;
      if (p) { p.classList.add('hidden'); p.innerHTML = ''; p.removeAttribute('aria-labelledby'); p.setAttribute('aria-label', 'Schnellansicht'); }
      Object.values(SOURCES).forEach(x => $(x.view)?.classList.remove('has-peek'));
      columns();
      rows().forEach(r => r.classList.remove('is-peek'));
      if (back && id) { const r = rowOf(id); (r && src().focus(r))?.focus(); }
    }

    function step(d) {
      const list = rows(), i = list.findIndex(r => idOf(r) === openId), next = list[i + d];
      if (next) return show(idOf(next));
      // Firmenliste: über den Seitenrand hinaus blättern
      if (source !== 'leads' || i < 0) return;
      const pages = Math.ceil(leads.filter(x => matches(x, $('#leadSearch').value.toLowerCase().trim(), $('#stageFilter').value, preset)).length / size);
      if (page + d < 0 || page + d >= pages) return;
      page += d;
      openId = null;
      window.renderLeads();
      const fresh = rows(), target = d > 0 ? fresh[0] : fresh[fresh.length - 1];
      if (target) show(idOf(target));
    }

    return {
      show, close, step,
      get open() { return openId; },
      get source() { return source; },
      // Liste neu gezeichnet: Schnellansicht mit den neuen Daten zeigen, ohne den Fokus zu ziehen; Firma nicht mehr sichtbar → schließen
      refresh(from) { if (from && from !== source) return; if (openId && rowOf(openId)) show(openId, false); else if (openId) close(false); },
    };
  })();

  const sameFacets = v => Object.keys(facets).every(k => JSON.stringify([...(v.facets?.[k] || [])].sort()) === JSON.stringify([...facets[k]].sort()));
  const isSaved = (v, q, stage) => v.preset === preset && v.q === q && v.stage === stage && sameFacets(v);

  const allViews = () => saved.map((v, i) => ({v, attr: `data-ll-view="${i}"`, mark: uiIcon('merken'), kind: 'eigene'}))
    .concat(shared.map((v, i) => ({v, attr: `data-ll-shared="${i}"`, mark: uiIcon('personen'), kind: 'Team'})));
  function tabs(q, stage) {
    const count = p => leads.filter(l => matches(l, '', '', p, true)).length;
    const savedOn = allViews().some(x => isSaved(x.v, q, stage));
    const pre = PRESETS.filter(p => FREQUENT.includes(p.key)).map(p => {
      const on = p.key === preset && !savedOn;
      return `<button type="button" class="ui-tab ${on ? 'is-active' : ''}" data-ll-preset="${p.key}" aria-pressed="${on}">${esc(p.label)} <small class="ui-count">${count(p.key)}</small></button>`;
    }).join('');
    const own = allViews().map(({v, attr, mark, kind}) => `<button type="button" class="ui-tab ${isSaved(v, q, stage) ? 'is-active' : ''}" ${attr} aria-pressed="${isSaved(v, q, stage)}" title="${kind === 'Team' ? 'Ansicht des Teams' : 'Eigene Ansicht'}">${mark} ${esc(v.name)}</button>`).join('');
    return pre + own;
  }

  function more(q, stage) {
    const count = p => leads.filter(l => matches(l, '', '', p, true)).length;
    const savedOn = allViews().some(x => isSaved(x.v, q, stage));
    const rest = PRESETS.filter(p => !FREQUENT.includes(p.key)).map(p => {
      const on = p.key === preset && !savedOn;
      return `<button type="button" class="ui-menu-item ${on ? 'is-active' : ''}" data-ll-preset="${p.key}" aria-pressed="${on}">${esc(p.label)} <small class="ui-count">${count(p.key)}</small></button>`;
    }).join('');
    const del = (saved.length ? `<div class="ui-menu-sep">Eigene Ansichten</div>` + saved.map((v, i) => `<div class="ui-menu-item ui-menu-split"><span>${uiIcon('merken')} ${esc(v.name)}</span><button type="button" class="ui-txt" data-ll-del="${i}" aria-label="Ansicht ${esc(v.name)} löschen">Löschen</button></div>`).join('') : '')
      + (shared.length ? `<div class="ui-menu-sep">Ansichten des Teams</div>` + shared.map((v, i) => `<div class="ui-menu-item ui-menu-split"><span>${uiIcon('personen')} ${esc(v.name)}</span><button type="button" class="ui-txt" data-ll-del-shared="${i}" aria-label="Team-Ansicht ${esc(v.name)} löschen">Löschen</button></div>`).join('') : '');
    return `${rest}<div class="ui-menu-sep"></div><button type="button" class="ui-menu-item" data-ll-save>＋ Ansicht speichern</button>${del}`;
  }

  // 2.0.0-dev87 (AP21, U8): jeder aktive Filter als Chip mit „entfernen“ – auch die aus der Suche übersetzten
  function chips(q, stage) {
    const out = [];
    if (preset !== 'alle') out.push({id: 'preset', label: PRESETS.find(p => p.key === preset).label});
    if (stage) out.push({id: 'phase', label: 'Phase ' + (stageNames[stage] || stage)});
    if (q) out.push({id: 'suche', label: `Suche „${$('#leadSearch').value.trim()}“`});
    for (const [k, vs] of Object.entries(facets)) {
      for (const v of vs) out.push({id: `${k}:${v}`, label: `${FACETS[k].label}: ${(FACETS[k].opts().find(o => o[0] === v) || [v, v])[1]}`});
    }
    return out;
  }
  function dropChip(id) {
    const all = [...document.querySelectorAll('[data-ll-chip]')].map(b => b.dataset.llChip), i = all.indexOf(id);
    if (id === 'preset') preset = 'alle';
    else if (id === 'phase') $('#stageFilter').value = '';
    else if (id === 'suche') $('#leadSearch').value = '';
    else { const cut = id.indexOf(':'), k = id.slice(0, cut), v = id.slice(cut + 1); if (facets[k]) facets[k] = facets[k].filter(x => x !== v); }
    window.renderLeads();
    document.dispatchEvent(new CustomEvent('signaldesk:leadfilter'));
    const rest = [...document.querySelectorAll('[data-ll-chip]')];
    (rest[Math.min(i, rest.length - 1)] || $('#leadSearch'))?.focus();
  }
  // Übersetzte Suche anwenden: ersetzt die bisherigen Filter, damit die Liste genau das zeigt, was dasteht
  function applyFilters(list) {
    facets = {passung: [], faellig: [], erlaubnis: []};
    $('#leadSearch').value = '';
    $('#stageFilter').value = '';
    preset = 'alle';
    for (const f of list || []) {
      if (f.key === 'suche') $('#leadSearch').value = f.value;
      else if (f.key === 'phase') { if (!$('#stageFilter').value) $('#stageFilter').value = f.value; }
      else if (facets[f.key] && FACETS[f.key].opts().some(o => o[0] === f.value) && !facets[f.key].includes(f.value)) facets[f.key].push(f.value);
    }
    if (typeof currentView === 'undefined' || currentView !== 'leads') window.switchView('leads');
    window.renderLeads();
    document.dispatchEvent(new CustomEvent('signaldesk:leadfilter'));
    $('[data-ll-chip]')?.focus();
  }

  window.renderLeads = function () {
    const q = $('#leadSearch').value.toLowerCase().trim(), stage = $('#stageFilter').value;
    let list = leads.filter(l => matches(l, q, stage, preset));
    // Andere Filter → wieder Seite 1; Neuladen derselben Liste behält die Seite
    const sig = JSON.stringify([q, stage, preset, facets, size, sortKey, sortDir]);
    if (sig !== lastSig) { page = 0; lastSig = sig; }
    const pages = Math.max(1, Math.ceil(list.length / size));
    page = Math.min(page, pages - 1);
    list.sort(SORTS[sortKey] ? bySort : preset === 'heute' ? (a, b) => (a.next_date || '').localeCompare(b.next_date || '') || rank(a.id) - rank(b.id)
      : (a, b) => rank(a.id) - rank(b.id) || b.score - a.score || b.id - a.id);
    $('#leadViews').innerHTML = tabs($('#leadSearch').value.trim(), stage);
    if ($('#leadMoreBody')) $('#leadMoreBody').innerHTML = more($('#leadSearch').value.trim(), stage);
    // „Weitere ▾“ nennt die gewählte Ansicht, wenn sie dort liegt – so bleibt sichtbar, was gerade filtert
    const inMore = !FREQUENT.includes(preset) && !allViews().some(x => isSaved(x.v, $('#leadSearch').value.trim(), stage));
    if ($('#leadMoreBtn')) { $('#leadMoreBtn').textContent = inMore ? `${PRESETS.find(p => p.key === preset).label} ▾` : 'Weitere ▾'; $('#leadMoreBtn').classList.toggle('is-active', inMore); }
    $('#leadHead').innerHTML = head();
    columns();
    const chipList = chips(q, stage), active = chipList.map(c => c.label);
    $('#leadFilterInfo').innerHTML = active.length ? `<b>${list.length} von ${leads.length} Firmen</b> <span class="ll-chips" role="list" aria-label="Aktive Filter">${chipList.map(c =>
      `<span class="ui-chip" role="listitem">${esc(c.label)}<button type="button" data-ll-chip="${esc(c.id)}" aria-label="Filter ${esc(c.label)} entfernen">${uiIcon('schliessen')}</button></span>`).join('')}</span> <button type="button" class="ui-txt" data-ll-reset>Filter zurücksetzen</button>`
      : `<b>${leads.length} ${leads.length === 1 ? 'Firma' : 'Firmen'}</b>`;
    const from = page * size, shownList = list.slice(from, from + size);
    const stockSearch = q ? `<div data-bestand-suche="${esc(q)}"></div>` : '';
    $('#leadRows').innerHTML = shownList.map(row).join('') || (leads.length
      ? `<tr class="ui-empty"><td class="ll-empty">${uiBild('suche-leer')}<b>Keine Firma passt zu diesen Filtern.</b> ${active.map(esc).join(' · ')} <button type="button" class="btn btn-ghost" data-ll-reset>Filter zurücksetzen</button>${stockSearch}</td></tr>`
      : `<tr class="ui-empty"><td class="ll-empty">${uiBild('firmen')}<b>Noch keine Firmen im CRM.</b> Finde Firmen in offenen Quellen oder erfasse eine Anfrage direkt. <button type="button" class="btn btn-ghost" data-go-action='${esc(JSON.stringify({view: 'finder'}))}'>Firmen finden</button> <button type="button" class="btn btn-ghost" data-go-action='${esc(JSON.stringify({view: 'new_lead'}))}'>Firma erfassen</button>${stockSearch || '<div data-bestand-kurz></div>'}</td></tr>`);
    document.querySelectorAll('[data-ll-col]').forEach(c => { c.checked = extra.includes(c.dataset.llCol); });
    pager(list.length, pages);
    facetView(q, stage);
    peek.refresh('leads');
  };

  function pager(total, pages) {
    const box = $('#leadPager');
    if (!box) return;
    const from = total ? page * size + 1 : 0, to = Math.min(total, (page + 1) * size);
    const fmt = n => n.toLocaleString('de-DE');
    box.classList.toggle('hidden', total <= SIZES[0] && size >= total);
    box.innerHTML = `<span class="ll-pager-info" role="status">Firmen ${fmt(from)}–${fmt(to)} von ${fmt(total)}${pages > 1 ? ` · Seite ${page + 1} von ${pages}` : ''}</span>
      <button type="button" class="btn btn-ghost" data-ll-page="-1" ${page <= 0 ? 'disabled' : ''} aria-label="Vorherige Seite">‹ Vorherige</button>
      <button type="button" class="btn btn-ghost" data-ll-page="1" ${page >= pages - 1 ? 'disabled' : ''} aria-label="Nächste Seite">Nächste ›</button>
      <label class="ll-pager-size">Je Seite <select data-ll-size aria-label="Firmen je Seite">${SIZES.map(n => `<option value="${n}" ${n === size ? 'selected' : ''}>${n}</option>`).join('')}</select></label>`;
  }

  function facetView(q, stage) {
    const box = $('#leadFacets'), btn = $('#leadFacetsBtn');
    $('#viewLeads')?.classList.toggle('has-facets', facetsOn);
    if (btn) { btn.setAttribute('aria-expanded', String(facetsOn)); const n = Object.values(facets).reduce((a, v) => a + v.length, 0); btn.textContent = `Filterleiste${n ? ` (${n})` : ''}`; }
    if (!box) return;
    box.classList.toggle('hidden', !facetsOn);
    if (!facetsOn) return;
    // Fokus im Panel halten, wenn ein Kästchen neu gezeichnet wird
    const f = document.activeElement?.closest?.('#leadFacets') ? [document.activeElement.dataset.llFacet, document.activeElement.value] : null;
    box.innerHTML = `<h2 class="ll-facets-title">Filter</h2>${facetPanel(q, stage)}`;
    if (f && f[0]) box.querySelector(`[data-ll-facet="${f[0]}"][value="${CSS.escape(f[1])}"]`)?.focus();
  }

  function toggleFacets(on = !facetsOn) {
    facetsOn = on;
    savePrefs();
    if (typeof leads !== 'undefined') window.renderLeads();
    if (on) $('#leadFacets input')?.focus();
  }

  function setFacets(params) {
    for (const k of Object.keys(facets)) {
      const allowed = FACETS[k].opts().map(o => o[0]);
      facets[k] = String(params.get(k) || '').split(',').filter(v => allowed.includes(v));
    }
  }
  function facetParams(p) {
    for (const [k, v] of Object.entries(facets)) if (v.length) p.set(k, v.join(','));
    return p;
  }

  function setPreset(p, sync = true) {
    preset = TEST[p] ? p : 'alle';
    if (typeof leads !== 'undefined') window.renderLeads();
    if (sync) document.dispatchEvent(new CustomEvent('signaldesk:leadfilter'));
  }

  async function storeViews(views, team = false) {
    const r = await api('/lead-views', 'PUT', team ? {shared: views} : {views});
    takeViews(r);
    window.renderLeads();
  }
  function takeViews(r) { saved = r.views || []; shared = r.shared || []; personal = !!r.personal; }

  // Ansichtszustand je Konto: verzögert speichern (mehrere Klicks → eine Anfrage); ohne Server bleibt die Kopie im Browser
  // touched: Nach der ersten Änderung durch den Nutzer überschreibt eine späte Server-Antwort nichts mehr.
  let touched = false;
  function savePrefs() {
    touched = true;
    writeCols();
    try { localStorage.setItem(SIZE_KEY, String(size)); localStorage.setItem(FACETS_KEY, facetsOn ? '1' : '0'); } catch (e) { /* nur für diese Sitzung */ }
    clearTimeout(prefTimer);
    prefTimer = setTimeout(() => api('/ui/prefs', 'PUT', {leads: {cols: extra, sort: sortKey, dir: sortDir, size, facets_open: facetsOn}}).catch(() => {}), 300);
  }
  function takePrefs(p) {
    if (!p || touched) return;
    if (Array.isArray(p.cols)) extra = p.cols.filter(c => OPTIONAL.includes(c));
    if (typeof p.sort === 'string') sortKey = SORTS[p.sort] ? p.sort : '';
    if (p.dir === 'asc' || p.dir === 'desc') sortDir = p.dir;
    if (SIZES.includes(p.size)) size = p.size;
    if (typeof p.facets_open === 'boolean') facetsOn = p.facets_open;
  }
  // Spalten und Sortierung einer gespeicherten Ansicht übernehmen (ältere Ansichten haben keine – dann bleibt der Stand)
  function applyLayout(v) {
    if (Array.isArray(v.cols)) extra = v.cols.filter(c => OPTIONAL.includes(c));
    if ('sort' in v) { sortKey = SORTS[v.sort] ? v.sort : ''; sortDir = v.dir === 'desc' ? 'desc' : 'asc'; }
    savePrefs();
  }

  function reset() {
    $('#leadSearch').value = '';
    $('#stageFilter').value = '';
    facets = {passung: [], faellig: [], erlaubnis: []};
    setPreset('alle');
  }

  function init() {
    if (!$('#leadViews')) return;
    // Schnellansicht: in der Einfangphase, damit der Zeilenklick (öffnet die Akte, app.js) nicht zusätzlich auslöst
    document.addEventListener('click', e => {
      const b = e.target.closest('[data-ll-peek]');
      if (b) { e.preventDefault(); e.stopPropagation(); return peek.show(Number(b.dataset.llPeek), true, b.closest('#pipelineBoard') ? 'pipeline' : 'leads'); }
      if (!e.target.closest('#leadPeek')) return;
      if (e.target.closest('[data-ll-peek-close]')) return peek.close();
      const s = e.target.closest('[data-ll-peek-step]');
      if (s) return peek.step(Number(s.dataset.llPeekStep));
      if (e.target.closest('[data-ll-peek-open]')) { const id = peek.open; peek.close(false); showModal(id); }
    }, true);
    document.addEventListener('keydown', e => {
      if (e.key === ' ' && e.target.matches?.('#leadRows tr[data-lead]')) { e.preventDefault(); e.stopPropagation(); return peek.show(Number(e.target.dataset.lead), true, 'leads'); }
      if (!peek.open) return;
      if (e.key === 'Escape' && !document.querySelector('details.ui-menu[open]') && !document.querySelector('.modal-backdrop:not(.hidden)')) { e.preventDefault(); return peek.close(); }
      if (e.target.closest?.('#leadPeek') && !e.target.matches('input,select,textarea') && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) { e.preventDefault(); peek.step(e.key === 'ArrowDown' ? 1 : -1); }
    }, true);
    // Ansicht verlassen (Akte, anderer Bereich): Schnellansicht schließen, ohne Fokus zu setzen
    window.addEventListener('hashchange', () => { if (peek.open) peek.close(false); });
    window.addEventListener('resize', () => { if (peek.open) columns(); });
    document.addEventListener('click', async e => {
      const p = e.target.closest('[data-ll-preset]');
      if (p) return setPreset(p.dataset.llPreset);
      const v = e.target.closest('[data-ll-view]');
      const sh = e.target.closest('[data-ll-shared]');
      const s0 = v ? saved[Number(v.dataset.llView)] : sh ? shared[Number(sh.dataset.llShared)] : null;
      if (s0) { const s = s0; applyLayout(s); $('#leadSearch').value = s.q; $('#stageFilter').value = s.stage; facets = {passung: [...(s.facets?.passung || [])], faellig: [...(s.facets?.faellig || [])], erlaubnis: [...(s.facets?.erlaubnis || [])]}; return setPreset(s.preset); }
      if (e.target.closest('[data-ll-reset]') || e.target.closest('#resetFilter')) return reset();
      const ch = e.target.closest('[data-ll-chip]');
      if (ch) return dropChip(ch.dataset.llChip);
      const ds = e.target.closest('[data-ll-del-shared]');
      if (ds) {
        const s = shared[Number(ds.dataset.llDelShared)];
        if (!confirm(`Team-Ansicht „${s.name}“ für alle löschen? Die Firmen bleiben unverändert.`)) return;
        try { await storeViews(shared.filter((_, i) => i !== Number(ds.dataset.llDelShared)), true); toast('Team-Ansicht gelöscht'); } catch (err) { toast(err.message, true); }
        return;
      }
      const d = e.target.closest('[data-ll-del]');
      if (d) {
        const s = saved[Number(d.dataset.llDel)];
        if (!confirm(`Ansicht „${s.name}“ löschen? Die Firmen bleiben unverändert.`)) return;
        try { await storeViews(saved.filter((_, i) => i !== Number(d.dataset.llDel))); toast('Ansicht gelöscht'); } catch (err) { toast(err.message, true); }
        return;
      }
      if (e.target.closest('[data-ll-save]')) {
        const name = (prompt('Name der Ansicht (z. B. „Heute fällig in Stuttgart“):') || '').trim();
        if (!name) return;
        const view = {name, preset, stage: $('#stageFilter').value, q: $('#leadSearch').value.trim(), facets: JSON.parse(JSON.stringify(facets)), cols: [...extra], sort: sortKey, dir: sortDir};
        // Mit Login: wahlweise für das Team freigeben – geteilt werden nur Filter, Spalten und Sortierung, keine Firmen
        const team = personal && confirm(`Ansicht „${name}“ für das ganze Team freigeben?\n\nOK: Team-Ansicht (alle sehen Filter, Spalten und Sortierung – keine Firmen).\nAbbrechen: nur für dich.`);
        try { await storeViews(team ? [...shared, view] : [...saved, view], team); toast(team ? `Team-Ansicht „${name}“ gespeichert` : `Ansicht „${name}“ gespeichert`); }
        catch (err) { toast(err.message, true); }
      }
    });
    document.addEventListener('click', e => {
      if (e.target.closest('#leadFacetsBtn')) return toggleFacets();
      const so = e.target.closest('[data-ll-sort]');
      if (so) {
        const k = so.dataset.llSort;
        if (sortKey !== k) { sortKey = k; sortDir = 'asc'; } else if (sortDir === 'asc') sortDir = 'desc'; else sortKey = '';
        savePrefs();
        window.renderLeads();
        $(`[data-ll-sort="${k}"]`)?.focus();
        return;
      }
      const pg = e.target.closest('[data-ll-page]');
      if (pg) {
        const dir = Number(pg.dataset.llPage);
        page += dir;
        window.renderLeads();
        $('#leadTable')?.scrollIntoView({block: 'start'});
        const same = $(`[data-ll-page="${dir}"]`);
        (same && !same.disabled ? same : $(`[data-ll-page="${-dir}"]`))?.focus();
      }
    });
    document.addEventListener('change', e => {
      const f = e.target.closest('[data-ll-facet]');
      if (f) {
        const k = f.dataset.llFacet;
        facets[k] = facets[k].filter(v => v !== f.value).concat(f.checked ? [f.value] : []);
        window.renderLeads();
        document.dispatchEvent(new CustomEvent('signaldesk:leadfilter'));
        return;
      }
      const sz = e.target.closest('[data-ll-size]');
      if (sz) {
        size = Number(sz.value);
        savePrefs();
        window.renderLeads();
        $('[data-ll-size]')?.focus();
        return;
      }
      const c = e.target.closest('[data-ll-col]');
      if (!c) return;
      extra = extra.filter(x => x !== c.dataset.llCol).concat(c.checked ? [c.dataset.llCol] : []);
      savePrefs();
      window.renderLeads();
    });
    const quiet = window.apiQuiet || api;  // Hintergrund: zählt nicht in den Ladezustand der Ansicht
    quiet('/lead-views').then(r => { takeViews(r); if (typeof leads !== 'undefined' && leads.length) window.renderLeads(); }).catch(() => {});
    quiet('/ui/prefs').then(r => { takePrefs(r.prefs && r.prefs.leads); if (typeof leads !== 'undefined' && leads.length) window.renderLeads(); }).catch(() => {});
  }

  window.leadList = {PRESETS, get preset() { return preset; }, setPreset, peek, setFacets, facetParams, toggleFacets, applyFilters,
    get page() { return page; }, set page(n) { page = n; }, get size() { return size; }, get sort() { return [sortKey, sortDir]; }};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
