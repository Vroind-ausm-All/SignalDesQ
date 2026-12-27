'use strict';
// 2.0.0-dev91 (AP06): Abgleich der Quellen und ehrliche Abdeckungsanzeige (Einstellungen → Datenquellen) sowie der lokale
// Bestand in leeren Listen. Alles lokal: Hier wird nichts abgerufen, nichts zusammengeführt und keine Firma angelegt.
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const num = n => Number(n || 0).toLocaleString('de-DE');
  const VERDICT = {konflikt: 'Konflikte', pruefen: 'Zu prüfen', gleich: 'Gleiche Firma'};
  let kurz = null, kurzAt = 0, poll = null, abfrage = 0;

  function table(d) {
    if (!d.laender.length) {
      const state = d.lauf ? 'Der Abgleich hat keine Einträge gefunden.' : 'Kein vollständiger Bestand verfügbar.';
      return `<div class="empty">${state} Datenquellen prüfen und „Abgleich starten“ wählen.</div>`;
    }
    const rows = d.laender.map(r => `<tr data-bst-land="${esc(r.land)}"><th scope="row">${esc(r.name)}</th><td>${num(r.crm)}</td><td>${num(r.osm)}</td><td>${num(r.gleif)}</td><td><b>${num(r.eindeutig)}</b></td>
      <td class="bst-cov">${esc(r.text)}${r.anteil != null ? ` <span class="bst-share">${r.anteil} %</span>` : ''}</td>
      <td>${r.fehlende_branchen.length ? `<details class="bst-missing"><summary>${uiCount(r.fehlende_branchen.length, 'Branche fehlt', 'Branchen fehlen')}</summary><p>${r.fehlende_branchen.map(esc).join(' · ')}</p></details>` : '–'}</td></tr>`).join('');
    return `<div class="bst-wrap"><table class="bst-table" aria-label="Bekannte Betriebe je Bundesland und Quelle">
      <thead><tr><th scope="col">Bundesland</th><th scope="col">CRM</th><th scope="col">OSM</th><th scope="col">GLEIF</th><th scope="col">Eindeutig</th><th scope="col">Abdeckung</th><th scope="col">Fehlende Branchen (OSM)</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
  }

  function statBox(s) {
    if (!s) return '<p class="bst-stat-none"><b>Statistik nicht geladen.</b> Ohne Vergleichszahl zeigt SignalDesk keine Abdeckung in Prozent – nur, was bekannt ist.</p>';
    return `<p class="bst-stat"><b>Statistik:</b> ${esc(s.quelle)} · Lizenz ${esc(s.lizenz)} · Stand ${esc(s.stand)}${s.dateiname ? ` · Datei ${esc(s.dateiname)}` : ''} · geladen ${esc(fmtDate((s.geladen_am || '').slice(0, 10)))}
      <button type="button" class="ui-txt" id="bstStatDel">Statistik entfernen</button></p>`;
  }

  window.refreshBestand = async function () {
    const box = $('#bestandBox');
    if (!box) return;
    const nr = ++abfrage;  // Eine ältere, spät eintreffende Antwort darf weder die Anzeige noch das Nachladen überschreiben.
    try {
      const d = await api('/abdeckung');
      if (nr !== abfrage) return;
      const v = d.verknuepfungen || {};
      const stand = d.lauf ? `Stand ${fmtDate(d.lauf.finished_at.slice(0, 10))}: ${num(v.gleich)} gleich · ${num(v.pruefen)} zu prüfen · ${uiCount(v.konflikt, 'Konflikt', 'Konflikte')}` : 'Noch kein Abgleich vollständig verfügbar';
      $('#bstSummary').textContent = d.letzter_versuch?.status === 'abgebrochen' ? `Letzter Versuch abgebrochen. ${stand}` : stand;
      $('#bstTable').innerHTML = table(d);
      $('#bstStatState').innerHTML = statBox(d.statistik);
      $('#bstNote').textContent = `${d.hinweis} Über OpenStreetMap nicht zählbar: ${d.nicht_zaehlbar.join(', ') || '–'}.`;
      $('#bstKurz').textContent = `Lokal: ${num(d.kurz.osm)} Betriebe aus OpenStreetMap · ${num(d.kurz.gleif)} Firmen im GLEIF-Katalog · ${num(d.kurz.crm)} im CRM`;
      await loadLinks();
      if (nr !== abfrage) return;
      clearTimeout(poll);
      if ((d.jobs || []).some(j => ['queued', 'running'].includes(j.status))) poll = setTimeout(window.refreshBestand, 2000);
    } catch (e) { if (nr === abfrage) $('#bstTable').innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
  };

  async function loadLinks() {
    const art = $('#bstLinkArt').value;
    const list = await api('/abdeckung/verknuepfungen?art=' + encodeURIComponent(art) + '&limit=100');
    const side = (lab, name, ev) => `<span><small>${esc(lab)}</small> ${esc(name)}${ev.website ? ` · ${esc(ev.website)}` : ''}${ev.register_id ? ` · ${esc(ev.register_id)}` : ''}${ev.lei ? ` · LEI ${esc(ev.lei)}` : ''}${ev.zip || ev.city ? ` · ${esc([ev.zip, ev.city].filter(Boolean).join(' '))}` : ''}</span>`;
    $('#bstLinks').innerHTML = list.length ? list.map(l => `<div class="bst-link bst-${esc(l.verdict)}" data-bst-link="${l.id}"><div class="bst-link-head"><b>${esc(l.verdict_label)}</b> · ${esc(l.stufe_label)}</div>
      <p>${esc(l.reason)}</p><div class="bst-sides">${side(l.a_label, l.a_name, l.evidence.a || {})}${side(l.b_label, l.b_name, l.evidence.b || {})}</div></div>`).join('')
      : `<div class="empty">Keine Einträge der Art „${esc(VERDICT[art])}“.</div>`;
  }

  // ------------------------------------------------------------ lokaler Bestand in leeren Listen
  async function fillKurz(el) {
    try {
      if (!kurz || Date.now() - kurzAt > 60000) { kurz = await api('/abdeckung/kurz'); kurzAt = Date.now(); }
      if (!kurz.osm && !kurz.gleif) { el.innerHTML = '<small class="muted">Lokaler Bestand: noch nichts eingelesen – <button type="button" class="ui-txt" data-settings-link="datenquellen">OpenStreetMap oder GLEIF einrichten</button>.</small>'; return; }
      el.innerHTML = `<small>Im lokalen Bestand: <b>${num(kurz.osm)}</b> Betriebe aus OpenStreetMap und <b>${num(kurz.gleif)}</b> Firmen im GLEIF-Katalog – <button type="button" class="ui-txt" data-go-action='${esc(JSON.stringify({view: 'finder'}))}'>offline durchsuchen</button>.</small>`;
    } catch (_) { el.textContent = ''; }
  }

  async function fillSuche(el) {
    const q = el.dataset.bestandSuche;
    if (!q || q.length < 3) return fillKurz(el);
    try {
      const r = await api('/abdeckung/suche?q=' + encodeURIComponent(q));
      if (!r.items.length) { el.innerHTML = `<small class="muted">Auch im lokalen Bestand kein Treffer für „${esc(q)}“.</small>`; return; }
      el.innerHTML = `<div class="bst-hits"><small>Im lokalen Bestand (noch nicht im CRM): ${num(r.osm)} in OpenStreetMap, ${num(r.gleif)} im GLEIF-Katalog</small><ul>${r.items.map(i => `<li><span class="bst-src">${esc(i.label)}</span> ${esc(i.name)} <small>${esc([i.zip, i.city].filter(Boolean).join(' '))}</small></li>`).join('')}</ul>
        <button type="button" class="ui-txt" data-go-action='${esc(JSON.stringify({view: 'finder'}))}'>In der neuen Suche übernehmen</button></div>`;
    } catch (_) { el.textContent = ''; }
  }

  function scan(root) {
    (root.querySelectorAll ? root : document).querySelectorAll('[data-bestand-kurz]:not([data-bst-done]),[data-bestand-suche]:not([data-bst-done])').forEach(el => {
      el.dataset.bstDone = '1';
      if (el.hasAttribute('data-bestand-suche')) fillSuche(el); else fillKurz(el);
    });
  }

  function init() {
    new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => { if (n.nodeType === 1) scan(n.parentNode || n); }))).observe(document.body, {childList: true, subtree: true});
    scan(document);
    if (!$('#bestandBox')) return;
    $('#bestandBox').addEventListener('toggle', () => { if ($('#bestandBox').open) window.refreshBestand(); });
    $('#bstRun').addEventListener('click', async e => {
      e.target.disabled = true;
      try { await api('/abdeckung/abgleich', 'POST', {}); toast('Abgleich läuft im Hintergrund – nichts wird zusammengeführt oder angelegt'); kurz = null; window.refreshBestand(); }
      catch (err) { toast(err.message, true); } finally { e.target.disabled = false; }
    });
    $('#bstLinkArt').addEventListener('change', () => loadLinks().catch(err => toast(err.message, true)));
    $('#bstStatForm').addEventListener('submit', async e => {
      e.preventDefault();
      const f = e.target.elements, file = f.datei.files[0];
      if (!file) return toast('Bitte eine CSV-Datei wählen', true);
      if (file.size > 2000000) return toast('Datei zu groß (höchstens 2 MB)', true);
      try {
        const r = await api('/abdeckung/statistik', 'POST', {text: await file.text(), dateiname: file.name, quelle: f.quelle.value, lizenz: f.lizenz.value, stand: f.stand.value});
        toast(`Statistik für ${r.laender} Bundesland/-länder geladen`); e.target.reset(); window.refreshBestand();
      } catch (err) { toast(err.message, true); }
    });
    document.body.addEventListener('click', async e => {
      if (!e.target.closest('#bstStatDel')) return;
      try { await api('/abdeckung/statistik', 'DELETE'); toast('Statistik entfernt'); window.refreshBestand(); } catch (err) { toast(err.message, true); }
    });
  }
  init();
})();
