'use strict';
// 2.0.0-dev102 (U4): fünf Arbeitsansichten als eigene Reiter mit eigener Adresse.
//   Finden · Analysen · Arbeitsplatz (#/finden/arbeitsplatz)   – Recherche-Schritte je Firma, Teilfehler, Fortsetzen/Abbrechen an einer Stelle
//   Finden · Analysen · Signalverlauf (#/finden/signalverlauf) – Kaufsignale je Firma über 12 Monate, Trend, Relevanz und Beleg getrennt
//   Finden · Karte (#/finden/karte)                            – Firmen an der Ortsmitte ihrer PLZ; eigenes SVG, keine Kartenkacheln
//   Firmen · Listen (#/firmen/listen?liste=ID)                 – persönliche und geteilte Firmenlisten, „Zur Liste“ aus jeder Ansicht
//   Angebote · Kennzahlen (#/angebote/kennzahlen)              – Recherche, Vertrieb, Abrechnung mit Zähler und Nenner
// Alles lesend bis auf Listen und die bestehenden Auftragsknöpfe; nichts setzt eine Kontakterlaubnis. Lade-, Fehler-, Rechte-,
// Offline- und Veraltet-Zustand kommen aus zustand.js (jede GET-Abfrage über api() zählt), den Leer-Zustand zeichnet jede Ansicht selbst.
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const num = n => new Intl.NumberFormat('de-DE').format(n || 0);
  const day = d => (d ? new Intl.DateTimeFormat('de-DE', {day: 'numeric', month: 'short', year: 'numeric'}).format(new Date(`${String(d).slice(0, 10)}T12:00:00`)) : '');
  const pill = (text, tone) => `<span class="ui-pill${tone ? ' ' + tone : ''}">${esc(text)}</span>`;
  const empty = (title, text, bild) => (window.uiState ? uiState('leer', {title, text, bild}) : `<p class="ui-empty">${esc(title)} ${esc(text || '')}</p>`);
  const lockPill = c => (c.locked ? pill('gesperrt', 'is-overdue') : '');
  const toListBtn = (id, name) => `<button type="button" class="ui-txt" data-wl-add="${id}" aria-haspopup="dialog" aria-label="${esc(name)} zu einer Liste hinzufügen">Zur Liste</button>`;
  const openBtn = (id, name) => `<button type="button" class="ui-txt" data-av-open="${id}" aria-label="Akte ${esc(name)} öffnen">Akte</button>`;
  const MONTHS = ['Jan', 'Feb', 'Mär', 'Apr', 'Mai', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dez'];
  const monthLabel = m => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`;
  const STAGE = {recherche: 'Recherche', qualifiziert: 'Qualifiziert', kontakt: 'Kontakt geprüft', antwort: 'Rückmeldung', termin: 'Termin',
    angebot: 'Angebot', gewonnen: 'Gewonnen', verloren: 'Verloren', gesperrt: 'Gesperrt'};
  const seq = {};
  const data = {};
  const filter = {workbench: {q: '', state: ''}, signalmonitor: {trend: ''}, geo: {land: '', stage: '', place: null}, watchlists: {id: null}};

  async function load(view, path) {
    const my = seq[view] = (seq[view] || 0) + 1;
    try {
      const r = await api(path);
      if (my !== seq[view]) return;
      data[view] = r;
    } catch (e) {
      if (my !== seq[view]) return;
      if (!data[view]) data[view] = null;
    }
    RENDER[view]();
  }

  // ------------------------------------------------------------ Recherche-Arbeitsplatz
  const WB_STATE = {fehler: ['Fehler', 'is-overdue'], teilfehler: ['Teilfehler', 'is-attention'], laeuft: ['läuft', 'is-underway'],
    wartet: ['wartet', 'is-underway'], pausiert: ['pausiert', 'is-attention'], fertig: ['fertig', 'is-done']};
  const TASK = {queued: 'wartet', running: 'läuft', paused: 'pausiert', done: 'fertig', failed: 'Fehler', skipped: 'übersprungen', cancelled: 'abgebrochen',
    partial: 'Teilfehler', quarantaene: 'Quarantäne'};
  function jobButtons(j) {
    const b = [];
    if (['queued', 'running'].includes(j.status)) b.push(['pause', 'Pausieren']);
    if (j.status === 'paused') b.push(['resume', 'Fortsetzen']);
    if (['queued', 'running', 'paused'].includes(j.status)) b.push(['cancel', 'Abbrechen']);
    if (j.failed && j.status !== 'quarantaene') b.push(['retry', 'Fehlgeschlagene erneut']);
    return b.map(([a, l]) => `<button type="button" class="btn btn-ghost" data-wb-job="${a}" data-id="${j.id}">${l}</button>`).join('');
  }
  function renderWorkbench() {
    const box = $('#wbBody');
    if (!box) return;
    const d = data.workbench;
    if (!d) { box.innerHTML = ''; $('#wbInfo').textContent = ''; return; }
    const f = filter.workbench, q = f.q.toLowerCase();
    const jobs = Object.fromEntries(d.jobs.map(j => [j.id, j]));
    $('#wbTabs').innerHTML = [['', 'Alle', d.companies.length], ...Object.entries(WB_STATE).map(([k, [l]]) => [k, l, d.summary[k] || 0])]
      .map(([k, l, n]) => `<button type="button" class="ui-tab${f.state === k ? ' is-active' : ''}" data-wb-state="${k}" aria-pressed="${f.state === k}">${esc(l)} <span class="ui-count">${n}</span></button>`).join('');
    const rows = d.companies.filter(c => (!f.state || c.state === f.state) && (!q || c.company.toLowerCase().includes(q)));
    const failedJobs = d.jobs.filter(j => j.failed && j.status !== 'quarantaene');
    $('#wbRetryAll').disabled = !failedJobs.length;
    $('#wbInfo').textContent = `${num(d.companies.length)} Firmen · ${num(d.tasks)} Schritte · letzte ${d.window_days} Tage`;
    if (!d.companies.length && !d.jobs.length) {
      box.innerHTML = empty('Keine Recherche in den letzten 14 Tagen.', 'Recherchen startest du unter „Recherche & Berichte“ oder in der Firmenakte. Hier siehst du dann jeden Schritt je Firma.', 'recherche');
      return;
    }
    const comp = rows.map(c => {
      const st = WB_STATE[c.state];
      const steps = c.steps.map(s => `<li><span class="ui-cut">${esc(s.label)}</span> ${pill(TASK[s.status] || s.status, s.status === 'failed' ? 'is-overdue' : s.status === 'done' ? 'is-done' : '')}
        ${s.attempts > 1 ? `<small>${s.attempts}. Versuch</small>` : ''}${s.retry_in ? `<small>neuer Versuch in ${s.retry_in} s</small>` : ''}${s.error ? `<small class="late">${esc(s.error)}</small>` : ''}</li>`).join('');
      const jb = c.jobs.map(id => jobs[id]).filter(Boolean).map(j => `<div class="wb-job"><span><b>${esc(j.label || j.kind)}</b> <small>${pill(TASK[j.status] || j.status)}</small></span>${jobButtons(j)}</div>`).join('');
      return `<details class="ui-fold wb-company" data-wb-lead="${c.lead_id}"><summary><b>${esc(c.company)}</b><span>${pill(st[0], st[1])} ${lockPill(c)}
        ${c.total - c.open - c.failed} von ${c.total} Schritten fertig${c.failed ? ` · ${c.failed} mit Fehler` : ''}${c.last_error ? ` · ${esc(c.last_error)}` : ''}</span></summary>
        <div class="ui-fold-body"><ul class="wb-steps">${steps}</ul>${c.locked ? `<p class="ui-small">Gesperrt (${esc(c.locked)}) – weitere Schritte werden übersprungen.</p>` : ''}
        <div class="wb-jobs">${jb}</div><p class="wb-links">${openBtn(c.lead_id, c.company)} ${toListBtn(c.lead_id, c.company)}</p></div></details>`;
    }).join('');
    const other = d.jobs.filter(j => j.without_company);
    box.innerHTML = `<div class="ui-list">${comp || `<p class="ui-empty">Keine Firma passt zum Filter.</p>`}</div>
      ${other.length ? `<h2 class="ui-section wb-other">Aufträge ohne Firmenbezug</h2><div class="ui-list">${other.map(j => `<div class="wb-job wb-job-row"><span><b>${esc(j.label || j.kind)}</b> <small>${j.done + j.failed + j.skipped}/${j.total} · ${pill(TASK[j.status] || j.status)}</small></span>${jobButtons(j)}</div>`).join('')}</div>` : ''}
      <p class="ui-small">${esc(d.notice)}${d.truncated ? ' Gekürzt auf die neuesten 5.000 Schritte.' : ''}</p>`;
  }

  // ------------------------------------------------------------ Signalverlauf
  const TREND = {zunehmend: ['zunehmend', 'is-attention'], neu: ['neu', 'is-underway'], gleich: ['gleich', ''], abnehmend: ['abnehmend', ''], ruhig: ['ruhig', '']};
  function bars(series, max, label) {
    return `<span class="sm-spark" role="img" aria-label="${esc(label)}">${series.map(v => `<i class="sm-bar" data-h="${max ? Math.round(100 * v / max) : 0}"></i>`).join('')}</span>`;
  }
  function renderSignals() {
    const box = $('#smBody');
    if (!box) return;
    const d = data.signalmonitor;
    if (!d) { box.innerHTML = ''; $('#smInfo').textContent = ''; return; }
    const f = filter.signalmonitor;
    $('#smInfo').textContent = `${num(d.signals)} Signale in 12 Monaten · ${num(d.companies.length)} Firmen${d.unassigned ? ` · ${num(d.unassigned)} nicht zugeordnet` : ''}`;
    $('#smTabs').innerHTML = [['', 'Alle'], ...Object.entries(TREND).map(([k, [l]]) => [k, l])].map(([k, l]) =>
      `<button type="button" class="ui-tab${f.trend === k ? ' is-active' : ''}" data-sm-trend="${k}" aria-pressed="${f.trend === k}">${esc(l)} <span class="ui-count">${k ? d.companies.filter(c => c.trend === k).length : d.companies.length}</span></button>`).join('');
    if (!d.signals) {
      box.innerHTML = empty('Noch keine Kaufsignale in den letzten 12 Monaten.', 'Signale entstehen unter „Kaufsignale“ (Register, Stellen, Website-Befunde, Ausschreibungen) und werden hier je Firma über die Zeit gezeigt.', 'signale');
      return;
    }
    const tmax = Math.max(1, ...d.timeline.map(t => t.pro + t.contra));
    const timeline = `<figure class="sm-time"><figcaption class="ui-small">Signale je Monat (Pro-Hinweise und Gegenhinweise)</figcaption>
      <div class="sm-cols" aria-hidden="true">${d.timeline.map((t, i) => `<div class="sm-col" title="${esc(monthLabel(d.months[i]))}: ${t.pro} Pro, ${t.contra} Gegen">
        <span class="sm-stack"><i class="sm-pro" data-h="${Math.round(100 * t.pro / tmax)}"></i><i class="sm-contra" data-h="${Math.round(100 * t.contra / tmax)}"></i></span><small>${esc(monthLabel(d.months[i]))}</small></div>`).join('')}</div>
      <div class="ui-sr"><table><caption>Signale je Monat</caption><tr><th>Monat</th><th>Pro</th><th>Gegen</th></tr>${d.timeline.map((t, i) => `<tr><td>${esc(monthLabel(d.months[i]))}</td><td>${t.pro}</td><td>${t.contra}</td></tr>`).join('')}</table></div></figure>`;
    const rows = d.companies.filter(c => !f.trend || c.trend === f.trend);
    const max = Math.max(1, ...rows.map(c => Math.max(...c.series)));
    const body = rows.map(c => {
      const tr = TREND[c.trend];
      const b = c.best;
      const best = b ? `<b class="ui-cut">${esc(b.title)}</b><small>Stärke ${esc(b.staerke)} · Relevanz ${esc(b.relevanz)} · Beleg ${esc(b.beleg)} · ${esc(day(b.at))}${b.dated ? '' : ' (Funddatum)'}</small>` : '<small>nur Gegenhinweise</small>';
      return `<tr class="ui-row sm-row"><td class="ui-main"><b>${esc(c.company)}</b><small>${c.pro} Pro · ${c.contra} Gegen${c.undated ? ` · ${c.undated} ohne Datum` : ''}</small></td>
        <td>${pill(tr[0], tr[1])} ${lockPill(c)}</td><td class="ui-num">${c.recent}<small>davor ${c.before}</small></td>
        <td>${bars(c.series, max, `Verlauf 12 Monate: ${c.series.join(', ')}`)}</td><td class="ui-main">${best}</td>
        <td class="sm-acts">${openBtn(c.lead_id, c.company)} ${toListBtn(c.lead_id, c.company)}</td></tr>`;
    }).join('');
    box.innerHTML = `${timeline}<table class="ui-list ui-table sm-table"><caption class="ui-sr">Signale je Firma</caption><thead><tr class="ui-row-head"><th>Firma</th><th>Trend</th><th class="ui-num">90 Tage</th><th>12 Monate</th><th>Stärkstes Signal</th><th><span class="ui-sr">Aktionen</span></th></tr></thead>
      <tbody>${body || '<tr class="ui-empty"><td>Keine Firma mit diesem Trend.</td></tr>'}</tbody></table><p class="ui-small">${esc(d.notice)}</p>`;
    applyHeights(box);
  }
  function applyHeights(box) { box.querySelectorAll('[data-h]').forEach(e => { e.style.height = Math.max(Number(e.dataset.h) ? 4 : 0, Number(e.dataset.h)) + '%'; }); }

  // ------------------------------------------------------------ Karte
  const LAT0 = Math.cos(51.2 * Math.PI / 180);
  function renderGeo() {
    const box = $('#geoBody');
    if (!box) return;
    const d = data.geo;
    if (!d) { box.innerHTML = ''; $('#geoInfo').textContent = ''; return; }
    if (!d.available) { box.innerHTML = empty('Keine Karte verfügbar.', d.notice); return; }
    const f = filter.geo;
    const lands = [...new Set(d.places.map(p => p.land).filter(Boolean))].sort();
    $('#geoLand').innerHTML = '<option value="">Alle Bundesländer</option>' + lands.map(l => `<option${l === f.land ? ' selected' : ''}>${esc(l)}</option>`).join('');
    $('#geoStage').value = f.stage;
    const places = d.places.map(p => ({...p, companies: p.companies.filter(c => !f.stage || c.stage === f.stage)}))
      .filter(p => p.companies.length && (!f.land || p.land === f.land));
    const shown = places.reduce((n, p) => n + p.companies.length, 0);
    $('#geoInfo').textContent = `${num(shown)} von ${num(d.total)} Firmen auf der Karte · ${num(d.without)} ohne PLZ oder Ort`;
    if (!d.total) { box.innerHTML = empty('Noch keine Firmen.', 'Firmen kommen über „Neue Suche“ oder „Import“ in den Bestand.', 'firmen'); return; }
    const [la0, la1] = d.bounds.lat, [lo0, lo1] = d.bounds.lon;
    const W = Math.round((lo1 - lo0) * LAT0 * 100), H = Math.round((la1 - la0) * 100);
    const xy = (lat, lon) => [((lon - lo0) * LAT0 * 100).toFixed(1), ((la1 - lat) * 100).toFixed(1)];
    const grid = [];
    for (let la = Math.ceil(la0); la <= la1; la++) { const y = ((la1 - la) * 100).toFixed(1); grid.push(`<line x1="0" x2="${W}" y1="${y}" y2="${y}"/><text x="4" y="${y - 3}">${la}° N</text>`); }
    for (let lo = Math.ceil(lo0); lo <= lo1; lo++) { const x = ((lo - lo0) * LAT0 * 100).toFixed(1); grid.push(`<line y1="0" y2="${H}" x1="${x}" x2="${x}"/><text x="${+x + 3}" y="${H - 4}">${lo}° O</text>`); }
    const pts = places.slice().sort((a, b) => b.companies.length - a.companies.length).map(p => {
      const [x, y] = xy(p.lat, p.lon), n = p.companies.length, r = (4 + Math.sqrt(n) * 2.2).toFixed(1);
      const sel = f.place === p.name + p.lat;
      return `<g class="geo-pt${sel ? ' is-selected' : ''}" role="button" tabindex="0" data-geo-place="${esc(p.name + p.lat)}" aria-pressed="${sel}" aria-label="${esc(p.name)}: ${n} ${n === 1 ? 'Firma' : 'Firmen'}"><title>${esc(p.name)}: ${n}</title><circle cx="${x}" cy="${y}" r="${r}"/></g>`;
    }).join('');
    const pick = places.find(p => f.place === p.name + p.lat);
    const list = pick ? `<h2 class="ui-section">${esc(pick.name)}${pick.land ? ` <small class="ui-small">${esc(pick.land)}</small>` : ''}</h2><ul class="geo-list">${pick.companies.map(c =>
      `<li><span class="ui-main"><b>${esc(c.company)}</b><small>${esc(STAGE[c.stage] || c.stage)}${c.zip ? ' · ' + esc(c.zip) : ''} · Lage nach ${esc(c.by)}</small></span>${lockPill(c)}<span>${openBtn(c.lead_id, c.company)} ${toListBtn(c.lead_id, c.company)}</span></li>`).join('')}</ul>`
      : `<p class="ui-small">Ort auf der Karte oder in der Tabelle wählen, um seine Firmen zu sehen.</p>`;
    const table = `<table class="ui-list ui-table geo-table"><caption class="ui-sr">Orte mit Firmen</caption><thead><tr class="ui-row-head"><th>Ort</th><th>Bundesland</th><th class="ui-num">Firmen</th></tr></thead><tbody>${
      places.slice(0, 300).map(p => `<tr class="ui-row${f.place === p.name + p.lat ? ' is-selected' : ''}" tabindex="0" data-geo-place="${esc(p.name + p.lat)}"><td class="ui-cut">${esc(p.name)}</td><td class="ui-cut">${esc(p.land || '–')}</td><td class="ui-num">${p.companies.length}</td></tr>`).join('')
      || '<tr class="ui-empty"><td>Kein Ort passt zum Filter.</td></tr>'}</tbody></table>`;
    box.innerHTML = `<div class="geo-grid"><div class="geo-map"><svg viewBox="0 0 ${W} ${H}" class="geo-svg" role="group" aria-label="Karte: Firmen je Ort (Ortsmitte)"><g class="geo-grid-lines" aria-hidden="true">${grid.join('')}</g>${pts}</svg></div>
      <div class="geo-side">${list}</div></div>${table}${d.without ? `<p class="ui-small">${num(d.without)} Firmen ohne PLZ oder Ort sind nicht auf der Karte – <button type="button" class="ui-txt" data-view-link="quality">in der Datenpflege ergänzen</button>.</p>` : ''}
      <p class="ui-small">${esc(d.notice)}</p>`;
  }

  // ------------------------------------------------------------ Kennzahlen
  function rateCard(r) {
    const val = r.pct == null ? '<b class="kz-val">–</b>' : `<b class="kz-val">${r.pct} %</b>`;
    return `<li class="kz-card"><span class="kz-label">${esc(r.label)}</span>${val}<small>${r.n ? `${num(r.k)} von ${num(r.n)} ${esc(r.basis)}` : `keine Basis (${esc(r.basis)}: 0)`}</small>${r.hint && r.n ? `<small class="ui-small">${esc(r.hint)}</small>` : ''}${r.n && r.n < 30 ? '<small class="ui-small">kleine Basis – nur als grobe Richtung lesen</small>' : ''}</li>`;
  }
  function renderKpis() {
    const box = $('#kzBody');
    if (!box) return;
    const d = data.kpis;
    if (!d) { box.innerHTML = ''; $('#kzInfo').textContent = ''; return; }
    $('#kzInfo').textContent = `${num(d.leads)} Firmen im Bestand`;
    const fmax = Math.max(1, ...d.funnel.map(s => s.count));
    const funnel = `<table class="ui-list ui-table kz-funnel"><caption class="ui-sr">Firmen je Phase</caption><thead><tr class="ui-row-head"><th>Phase</th><th class="ui-num">Firmen</th><th><span class="ui-sr">Anteil</span></th></tr></thead><tbody>${
      d.funnel.map(s => `<tr class="ui-row"><td>${esc(STAGE[s.stage] || s.stage)}</td><td class="ui-num">${num(s.count)}</td><td><span class="kz-bar" aria-hidden="true"><i data-w="${Math.round(100 * s.count / fmax)}"></i></span></td></tr>`).join('')}</tbody></table>`;
    const kk = d.kontaktkosten;
    const cost = kk.je_kontakt ? `<ul class="kz-cards">${[['Laufzeit je geprüftem Kontakt', `${String(kk.je_kontakt.laufzeit_s).replace('.', ',')} s`], ['Abrufe je Kontakt', String(kk.je_kontakt.abrufe).replace('.', ',')],
      ['Prüferzeit (Median)', kk.je_kontakt.pruefzeit_s == null ? '–' : `${String(kk.je_kontakt.pruefzeit_s).replace('.', ',')} s`]].map(([l, v]) => `<li class="kz-card"><span class="kz-label">${l}</span><b class="kz-val">${esc(v)}</b><small>Nenner: ${num(kk.nenner.gepruefte_kontakte)} geprüfte Kontakte</small></li>`).join('')}</ul>`
      : `<p class="ui-small">${esc(kk.hinweis || 'Noch kein geprüfter Kontakt.')}</p>`;
    const b = d.billing;
    box.innerHTML = `${d.leads ? '' : empty('Noch keine Firmen.', 'Kennzahlen entstehen, sobald Firmen recherchiert, angesprochen und abgerechnet werden. Ohne Basis zeigt SignalDesk keine Quote.', 'firmen')}
      <section class="kz-sec" aria-labelledby="kzResearch"><h2 class="ui-section" id="kzResearch">Recherche</h2><ul class="kz-cards">${d.research.map(rateCard).join('')}</ul>
        <h3 class="kz-sub">Kosten je geprüftem Kontakt</h3>${cost}</section>
      <section class="kz-sec" aria-labelledby="kzSales"><h2 class="ui-section" id="kzSales">Vertrieb</h2>${funnel}<ul class="kz-cards">${d.sales.map(rateCard).join('')}</ul>
        <p class="ui-small">Einzelheiten: <button type="button" class="ui-txt" data-view-link="insights">Angebote · Auswertung</button></p></section>
      <section class="kz-sec" aria-labelledby="kzBilling"><h2 class="ui-section" id="kzBilling">Abrechnung ${esc(b.year)}</h2><ul class="kz-cards">
        <li class="kz-card"><span class="kz-label">Festgeschriebene Rechnungen</span><b class="kz-val">${num(b.invoices)}</b><small>netto ${new Intl.NumberFormat('de-DE', {style: 'currency', currency: 'EUR'}).format(b.net_eur)}</small></li>${rateCard(b.paid)}</ul>
        <p class="ui-small">Einzelheiten: <button type="button" class="ui-txt" data-view-link="revenue">Abrechnen · Auswertung</button></p></section>
      <p class="ui-small">${esc(d.notice)}</p>`;
    box.querySelectorAll('[data-w]').forEach(e => { e.style.width = e.dataset.w + '%'; });
  }

  // ------------------------------------------------------------ Listen
  function renderLists() {
    const box = $('#wlBody');
    if (!box) return;
    const d = data.watchlists;
    if (!d) { box.innerHTML = ''; return; }
    const f = filter.watchlists;
    if (f.id && !d.lists.some(l => l.id === f.id)) f.id = null;
    if (!f.id && d.lists.length) f.id = d.lists[0].id;
    $('#wlShared').closest('label').classList.toggle('hidden', !d.personal);
    $('#wlInfo').textContent = d.lists.length ? `${d.lists.length} ${d.lists.length === 1 ? 'Liste' : 'Listen'}` : '';
    const nav = d.lists.map(l => `<button type="button" class="ui-menu-item${l.id === f.id ? ' is-active' : ''}" data-wl-pick="${l.id}" aria-current="${l.id === f.id ? 'true' : 'false'}"><span class="ui-cut">${esc(l.name)}</span>${l.shared ? ' <small class="ui-small">geteilt</small>' : ''}<span class="ui-sp"></span><span class="ui-count">${l.count}</span></button>`).join('');
    $('#wlNav').innerHTML = nav || '<p class="ui-small">Noch keine Liste.</p>';
    const cur = data.watchlist;
    if (!d.lists.length) {
      $('#wlDetail').innerHTML = empty('Noch keine Listen.', 'Lege links eine Liste an – z. B. „Messe März“ – und füge Firmen hinzu: hier, aus der Schnellansicht der Firmenliste, der Karte, dem Arbeitsplatz oder dem Signalverlauf.', 'listen');
      return;
    }
    if (!cur || cur.id !== f.id) { $('#wlDetail').innerHTML = ''; return; }
    const opts = typeof leads !== 'undefined' ? leads.filter(l => !cur.items.some(i => i.lead_id === l.id)).slice(0, 500) : [];
    $('#wlOptions').innerHTML = opts.map(l => `<option value="${esc(l.company)}"></option>`).join('');
    const rows = cur.items.map(i => `<tr class="ui-row"><td class="ui-main"><b>${esc(i.company)}</b><small>${esc(i.city || '–')}${i.note ? ' · ' + esc(i.note) : ''}</small></td>
      <td>${pill(STAGE[i.stage] || i.stage)} ${i.locked ? pill('gesperrt', 'is-overdue') : ''}</td>
      <td class="ui-main"><b class="ui-cut">${esc(i.next_step || '–')}</b><small>${esc(day(i.next_date))}</small></td>
      <td class="ui-main"><span class="ui-cut">${i.signal ? esc(i.signal.title) : '–'}</span><small>${i.signal ? esc(day(i.signal.at)) : ''}</small></td>
      <td class="wl-acts">${openBtn(i.lead_id, i.company)} <button type="button" class="ui-txt" data-wl-remove="${i.lead_id}" aria-label="${esc(i.company)} von der Liste entfernen">Entfernen</button></td></tr>`).join('');
    $('#wlDetail').innerHTML = `<div class="ui-head wl-head"><h2 class="ui-section">${esc(cur.name)}</h2>${cur.shared ? pill('geteilt', 'is-underway') : ''}<span class="ui-meta">${cur.count} von höchstens ${d.max_items} Firmen</span><span class="ui-sp"></span>
        <button type="button" class="btn btn-ghost" data-wl-rename>Umbenennen</button>${d.personal ? `<button type="button" class="btn btn-ghost" data-wl-share>${cur.shared ? 'Nicht mehr teilen' : 'Teilen'}</button>` : ''}<button type="button" class="btn btn-ghost" data-wl-delete>Liste löschen</button></div>
      <form class="ui-tool wl-add" id="wlAddForm"><label class="cmp-pick">Firma hinzufügen <input id="wlAdd" type="search" list="wlOptions" placeholder="Firmenname …" autocomplete="off"></label><button type="submit" class="btn btn-ghost">Hinzufügen</button></form>
      <table class="ui-list ui-table wl-table"><caption class="ui-sr">Firmen der Liste ${esc(cur.name)}</caption><thead><tr class="ui-row-head"><th>Firma</th><th>Phase</th><th>Nächster Schritt</th><th>Jüngstes Signal</th><th><span class="ui-sr">Aktionen</span></th></tr></thead>
      <tbody>${rows || '<tr class="ui-empty"><td>Noch keine Firma auf dieser Liste.</td></tr>'}</tbody></table>
      <p class="ui-small">Eine Liste ändert keine Firmendaten und erlaubt keinen Kontakt. Gesperrte Firmen bleiben sichtbar markiert.</p>`;
  }
  async function loadLists() {
    const my = seq.watchlists = (seq.watchlists || 0) + 1;
    try {
      const r = await api('/listen');
      if (my !== seq.watchlists) return;
      data.watchlists = r;
      const f = filter.watchlists;
      if (f.id && !r.lists.some(l => l.id === f.id)) f.id = null;
      if (!f.id && r.lists.length) f.id = r.lists[0].id;
      data.watchlist = f.id ? await api('/listen/' + f.id) : null;
      if (my !== seq.watchlists) return;
      writeListAddress();
    } catch (e) { if (my !== seq.watchlists) return; }
    renderLists();
  }
  function writeListAddress() {
    if (currentView !== 'watchlists') return;
    const id = filter.watchlists.id, target = '#/firmen/listen' + (id ? '?liste=' + id : '');
    if (location.hash !== target) history.replaceState(history.state, '', target);
  }
  async function listAction(fn, msg) {
    try { const r = await fn(); if (msg) toast(msg); return r; } catch (e) { toast(e.message, true); return null; } finally { await loadLists(); }
  }

  // ------------------------------------------------------------ „Zur Liste“ – aus jeder Ansicht
  let pop = null, popFor = null, popBtn = null;
  function closePop(focus = true) {
    if (!pop) return;
    pop.remove(); pop = null;
    if (focus && popBtn && document.contains(popBtn)) popBtn.focus();
    popBtn = null; popFor = null;
  }
  async function openPop(btn) {
    closePop(false);
    popBtn = btn; popFor = Number(btn.dataset.wlAdd);
    let r;
    try { r = await api('/listen?firma=' + popFor); } catch (e) { toast(e.message, true); return; }
    pop = document.createElement('div');
    pop.className = 'ui-menu-body wl-pop';
    pop.setAttribute('role', 'dialog');
    pop.setAttribute('aria-label', 'Zu einer Liste hinzufügen');
    pop.innerHTML = (r.lists.length ? r.lists.map(l => `<button type="button" class="ui-menu-item" data-wl-into="${l.id}" ${l.contains ? 'disabled aria-disabled="true"' : ''}><span class="ui-cut">${esc(l.name)}</span><span class="ui-sp"></span>${l.contains ? '<small class="ui-small">steht drauf</small>' : `<span class="ui-count">${l.count}</span>`}</button>`).join('') : '<p class="ui-small">Noch keine Liste.</p>')
      + `<form class="wl-pop-new" data-wl-new><label class="ui-menu-field">Neue Liste<input name="name" maxlength="80" required placeholder="Name der Liste"></label><button type="submit" class="btn btn-ghost">Anlegen und hinzufügen</button></form>`;
    document.body.appendChild(pop);
    const b = btn.getBoundingClientRect();
    pop.style.top = `${Math.min(window.scrollY + b.bottom + 4, window.scrollY + window.innerHeight - pop.offsetHeight - 8)}px`;
    pop.style.left = `${Math.max(8, Math.min(window.scrollX + b.left, window.scrollX + document.documentElement.clientWidth - pop.offsetWidth - 8))}px`;
    (pop.querySelector('button:not([disabled])') || pop.querySelector('input')).focus();
  }
  async function addTo(listId) {
    const lead = popFor;
    closePop();
    const r = await listAction(() => api(`/listen/${listId}/firmen`, 'POST', {lead_ids: [lead]}));
    if (r) toast(`Zur Liste „${r.name}“ hinzugefügt.`);
  }

  // ------------------------------------------------------------ Verdrahtung
  const PATHS = {workbench: '/ansichten/recherche', signalmonitor: '/ansichten/signale', geo: '/ansichten/karte', kpis: '/ansichten/kennzahlen'};
  const RENDER = {workbench: renderWorkbench, signalmonitor: renderSignals, geo: renderGeo, kpis: renderKpis, watchlists: renderLists};
  function show(view) {
    if (view === 'watchlists') {
      const m = location.hash.match(/[?&]liste=(\d+)/);
      if (m) filter.watchlists.id = Number(m[1]);
      return loadLists();
    }
    if (PATHS[view]) return load(view, PATHS[view]);
  }

  function init() {
    document.addEventListener('signaldesk:view', e => { const v = e.detail && e.detail.view; if (v in RENDER) show(v); });
    document.addEventListener('click', async e => {
      const t = e.target;
      const open = t.closest('[data-av-open]');
      if (open) { closePop(false); return window.showModal(Number(open.dataset.avOpen)); }
      const add = t.closest('[data-wl-add]');
      if (add) { e.preventDefault(); return pop && popFor === Number(add.dataset.wlAdd) ? closePop() : openPop(add); }
      const into = t.closest('[data-wl-into]');
      if (into) return addTo(Number(into.dataset.wlInto));
      if (pop && !t.closest('.wl-pop')) closePop(false);
      const st = t.closest('[data-wb-state]');
      if (st) { filter.workbench.state = st.dataset.wbState; return renderWorkbench(); }
      const job = t.closest('[data-wb-job]');
      if (job) {
        if (job.dataset.wbJob === 'cancel' && !confirm('Auftrag abbrechen? Bereits erledigte Schritte bleiben erhalten.')) return;
        try {
          await api(`/research/jobs/${job.dataset.id}/${job.dataset.wbJob}`, 'POST', {});
          toast({pause: 'Auftrag pausiert', resume: 'Auftrag läuft weiter', cancel: 'Auftrag abgebrochen', retry: 'Fehlgeschlagene Schritte laufen erneut'}[job.dataset.wbJob]);
        } catch (err) { toast(err.message, true); }
        return load('workbench', PATHS.workbench);
      }
      if (t.closest('#wbRetryAll')) {
        const ids = (data.workbench?.jobs || []).filter(j => j.failed && j.status !== 'quarantaene').map(j => j.id);
        const res = await Promise.allSettled(ids.map(id => api(`/research/jobs/${id}/retry`, 'POST', {})));
        const bad = res.filter(x => x.status === 'rejected').length;
        toast(bad ? `${ids.length - bad} von ${ids.length} Aufträgen laufen erneut.` : `${ids.length} ${ids.length === 1 ? 'Auftrag läuft' : 'Aufträge laufen'} erneut.`, !!bad);
        return load('workbench', PATHS.workbench);
      }
      const tr = t.closest('[data-sm-trend]');
      if (tr) { filter.signalmonitor.trend = tr.dataset.smTrend; return renderSignals(); }
      const place = t.closest('[data-geo-place]');
      if (place) { filter.geo.place = filter.geo.place === place.dataset.geoPlace ? null : place.dataset.geoPlace; renderGeo(); return $(`#geoBody .geo-pt[data-geo-place="${CSS.escape(place.dataset.geoPlace)}"]`)?.focus(); }
      const pick = t.closest('[data-wl-pick]');
      if (pick) { filter.watchlists.id = Number(pick.dataset.wlPick); return loadLists(); }
      const rm = t.closest('[data-wl-remove]');
      if (rm) return listAction(() => api(`/listen/${filter.watchlists.id}/firmen/${rm.dataset.wlRemove}`, 'DELETE'), 'Von der Liste entfernt.');
      const cur = data.watchlist;
      if (t.closest('[data-wl-rename]') && cur) {
        const name = prompt('Neuer Name der Liste', cur.name);
        if (name && name.trim() !== cur.name) return listAction(() => api('/listen/' + cur.id, 'PUT', {name}), 'Liste umbenannt.');
        return;
      }
      if (t.closest('[data-wl-share]') && cur) return listAction(() => api('/listen/' + cur.id, 'PUT', {shared: !cur.shared}), cur.shared ? 'Liste wird nicht mehr geteilt.' : 'Liste geteilt.');
      if (t.closest('[data-wl-delete]') && cur) {
        if (!confirm(`Liste „${cur.name}“ löschen? Die Firmen selbst bleiben erhalten.`)) return;
        filter.watchlists.id = null;
        return listAction(() => api('/listen/' + cur.id, 'DELETE'), 'Liste gelöscht.');
      }
    });
    // am Fenster in der Einfangphase: Escape schließt zuerst das Auswahlfeld, nicht die Schnellansicht darunter (leadlist.js hört am Dokument)
    window.addEventListener('keydown', e => {
      if (e.key === 'Escape' && pop) { e.preventDefault(); e.stopPropagation(); closePop(); return; }
      const g = e.target.closest && e.target.closest('[data-geo-place]');
      if (g && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); g.dispatchEvent(new MouseEvent('click', {bubbles: true})); }
    }, true);
    document.addEventListener('submit', async e => {
      if (e.target.matches('[data-wl-new]')) {
        e.preventDefault();
        const name = e.target.elements.name.value, lead = popFor;
        closePop();
        const r = await listAction(() => api('/listen', 'POST', {name}));
        if (r && lead) { await listAction(() => api(`/listen/${r.id}/firmen`, 'POST', {lead_ids: [lead]})); toast(`Liste „${r.name}“ angelegt, Firma hinzugefügt.`); }
      } else if (e.target.id === 'wlNewForm') {
        e.preventDefault();
        const f = e.target;
        const r = await listAction(() => api('/listen', 'POST', {name: f.elements.name.value, shared: !!$('#wlShared')?.checked}), 'Liste angelegt.');
        if (r) { filter.watchlists.id = r.id; f.reset(); await loadLists(); }
      } else if (e.target.id === 'wlAddForm') {
        e.preventDefault();
        const name = $('#wlAdd').value.trim().toLowerCase();
        const l = typeof leads !== 'undefined' && leads.find(x => x.company.toLowerCase() === name);
        if (!l) return toast('Bitte eine Firma aus der Liste wählen.', true);
        await listAction(() => api(`/listen/${filter.watchlists.id}/firmen`, 'POST', {lead_ids: [l.id]}), 'Firma hinzugefügt.');
        $('#wlAdd')?.focus();
      }
    });
    $('#wbSearch')?.addEventListener('input', e => { filter.workbench.q = e.target.value; renderWorkbench(); });
    $('#geoLand')?.addEventListener('change', e => { filter.geo.land = e.target.value; filter.geo.place = null; renderGeo(); });
    $('#geoStage')?.addEventListener('change', e => { filter.geo.stage = e.target.value; filter.geo.place = null; renderGeo(); });
  }

  window.arbeitsansichten = {show, data, filter};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
