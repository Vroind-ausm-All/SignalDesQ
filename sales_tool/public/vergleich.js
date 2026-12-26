'use strict';
// 2.0.0-dev86 (AP17, U4): Company Compare – zwei bis vier Firmen nebeneinander. Nur Anzeige aus der Akte (Phase, Kontaktsperre,
// Prüfsiegel, Kanal-Ampel, Datenstand, Chancen, Ansprechpartner); nichts wird abgerufen oder geändert. Die Auswahl steht in der
// Adresse (#/firmen/vergleich?firmen=1,2,3) und kommt aus der Schnellansicht („Vergleichen“) oder dem Feld „Firma hinzufügen“.
// „Nur Unterschiede“ blendet Zeilen aus, in denen alle Firmen gleich sind. Schmale Bildschirme: die Tabelle rollt in ihrem Rahmen,
// die Seite selbst nie seitlich.
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const MAX = 4;
  let ids = [], data = null, seq = 0;
  const CH = {gruen: 'is-done', gelb: 'is-attention', rot: 'is-overdue'};

  const dash = '<span class="muted">–</span>';
  const pill = (text, tone) => `<span class="ui-pill${tone ? ' ' + tone : ''}">${esc(text)}</span>`;
  const day = d => (d ? new Intl.DateTimeFormat('de-DE', {day: 'numeric', month: 'short', year: 'numeric'}).format(new Date(`${String(d).slice(0, 10)}T12:00:00`)) : '');
  // Jede Zeile: Beschriftung, HTML je Firma und ein Vergleichswert (für „Nur Unterschiede“)
  const ROWS = [
    ['Phase', c => pill(stageNames[c.stage] || c.stage, ['verloren', 'gesperrt'].includes(c.stage) ? 'is-overdue' : c.stage === 'gewonnen' ? 'is-done' : ''), c => c.stage],
    ['Kontaktsperre', c => (c.lock ? `${pill('gesperrt', 'is-overdue')}<small>${esc(c.lock)}</small>` : '<span>keine</span>'), c => c.lock],
    ['Kontakterlaubnis', c => esc(permissionNames[c.permission] || 'ungeklärt'), c => c.permission],
    ['Kanal-Ampel', c => `<span class="cmp-lights">${c.channels.map(ch => `<span class="ui-pill ${CH[ch.color] || ''}" title="${esc(ch.reason)}">${esc(ch.label)}: ${esc(ch.state)}</span>`).join('')}</span>`, c => c.channels.map(ch => ch.state).join()],
    ['Passung', c => (window.leadGradeCell ? window.leadGradeCell(c.id) : dash), c => (window.leadGradeRank ? window.leadGradeRank(c.id) : '')],
    ['Identität', c => `${pill(c.identity.label, c.identity.sealed ? 'is-done' : '')}<small>${esc((c.identity.sealed ? c.identity.basis : c.identity.missing).join(' · '))}</small>`, c => c.identity.sealed],
    ['Ansprechpartner', c => `${pill(c.people.label, c.people.sealed ? 'is-done' : '')}<small>${c.people.crm} im CRM · ${uiCount(c.people.candidates, 'Kandidat', 'Kandidaten')} zur Prüfung</small>`, c => [c.people.sealed, c.people.crm, c.people.candidates].join()],
    ['Offene Chancen', c => (c.chances.open ? `${c.chances.open}<small>${c.chances.need_confirmed ? 'Bedarf bestätigt' : 'Bedarf noch nicht bestätigt'}</small>` : '<span>keine</span>'), c => [c.chances.open, c.chances.need_confirmed].join()],
    ['Nächster Schritt', c => (c.next_step ? `${esc(short(c.next_step, 80))}<small>${c.next_date ? esc(day(c.next_date)) : 'ohne Datum'}</small>` : dash), c => [c.next_step, c.next_date].join()],
    ['Offene Aufgaben', c => (c.tasks_open ? `${c.tasks_open}${c.next_task ? `<small>${esc(short(c.next_task.title, 60))}${c.next_task.due ? ' · ' + esc(day(c.next_task.due)) : ''}</small>` : ''}` : '<span>keine</span>'), c => c.tasks_open],
    ['Kaufsignal', c => (c.signal_type && c.signal_type !== 'kein_signal' ? `${esc(config.signals[c.signal_type]?.[1] || c.signal_type)}<small>${c.signal_source ? '✓ Beleg vorhanden' : 'ohne Beleg'}</small>` : '<span>keins erfasst</span>'), c => c.signal_type],
    ['Leistung', c => (c.offer && config.offers[c.offer] ? esc(config.offers[c.offer].title) : '<span>noch nicht gewählt</span>'), c => c.offer],
    ['Datenstand', c => `${esc(c.fresh.detail)}${c.fresh.checked_at ? `<small>zuletzt ${esc(day(c.fresh.checked_at))}</small>` : ''}`, c => c.fresh.state],
    ['Branche', c => esc(c.industry || 'unbekannt'), c => c.industry],
    ['Mitarbeitende', c => esc(c.employees || '?'), c => c.employees],
    ['Ort', c => esc(c.location || c.city || 'unbekannt'), c => c.location || c.city],
    ['Website', c => esc(c.website || 'unbekannt'), c => c.website],
  ];

  function params() {
    const p = new URLSearchParams();
    if (ids.length) p.set('firmen', ids.join(','));
    return p;
  }
  function setParams(p) {
    ids = String(p.get('firmen') || '').split(',').map(Number).filter((x, i, a) => x > 0 && a.indexOf(x) === i).slice(0, MAX);
    load();
  }
  function writeAddress() {
    if (typeof currentView === 'undefined' || currentView !== 'compare') return;
    const q = params().toString();
    history.replaceState(history.state, '', '#/firmen/vergleich' + (q ? '?' + q : ''));
  }

  function add(id) {
    id = Number(id);
    if (!id) return false;
    if (ids.includes(id)) { toast('Diese Firma ist schon im Vergleich.'); return false; }
    if (ids.length >= MAX) { toast(`Höchstens ${MAX} Firmen vergleichen – erst eine entfernen.`, true); return false; }
    ids.push(id);
    return true;
  }

  async function load() {
    const my = ++seq;
    if (!ids.length) { data = {companies: [], missing: []}; return render(); }
    try {
      const r = await api('/explorer/compare?firmen=' + ids.join(','));
      if (my !== seq) return;
      data = r;
      if (r.missing.length) { ids = ids.filter(x => !r.missing.includes(x)); writeAddress(); }
    } catch (e) {
      if (my !== seq) return;
    }
    render();
  }

  function render() {
    if (!$('#viewCompare')) return;
    const opts = typeof leads !== 'undefined' ? leads.filter(l => !ids.includes(l.id)) : [];
    $('#cmpOptions').innerHTML = opts.slice(0, 500).map(l => `<option value="${esc(l.company)}"></option>`).join('');
    const cs = (data && data.companies) || [];
    $('#cmpInfo').textContent = cs.length ? `${cs.length} von höchstens ${MAX} Firmen` : '';
    if (!cs.length) {
      $('#cmpBody').innerHTML = `<div class="cmp-empty">${uiBild('vergleich')}<b>Noch keine Firmen im Vergleich.</b> Wähle oben bis zu ${MAX} Firmen oder öffne in der Firmenliste die
        Schnellansicht und klicke „Vergleichen“.${data && data.missing && data.missing.length ? ' <span class="muted">Nicht mehr vorhandene Firmen wurden entfernt.</span>' : ''}</div>`;
      return;
    }
    const diff = $('#cmpDiff').checked;
    const rows = ROWS.filter(([, , key]) => !diff || cs.length < 2 || new Set(cs.map(c => JSON.stringify(key(c) ?? ''))).size > 1);
    const head = `<tr><th scope="col" class="cmp-label"><span class="ui-sr">Merkmal</span></th>${cs.map(c => `<th scope="col"><div class="cmp-firm"><button type="button" class="ui-txt cmp-open" data-lead="${c.id}">${esc(c.company)}</button>
      <button type="button" class="icon-close" data-cmp-remove="${c.id}" aria-label="${esc(c.company)} aus dem Vergleich entfernen">${uiIcon('schliessen')}</button></div></th>`).join('')}</tr>`;
    const body = rows.map(([label, cell]) => `<tr><th scope="row" class="cmp-label">${esc(label)}</th>${cs.map(c => `<td>${cell(c)}</td>`).join('')}</tr>`).join('')
      || `<tr><td colspan="${cs.length + 1}" class="muted">In allen Merkmalen gleich.</td></tr>`;
    $('#cmpBody').innerHTML = `<div class="cmp-wrap" role="region" aria-label="Vergleichstabelle" tabindex="0"><table class="cmp-table cmp-n${cs.length}"><caption class="ui-sr">Vergleich von ${cs.length} Firmen</caption><thead>${head}</thead><tbody>${body}</tbody></table></div>
      <p class="ui-small">${esc(data.notice)} Klick auf den Firmennamen öffnet die Akte.</p>`;
  }

  function addFromInput() {
    const name = $('#cmpAdd').value.trim().toLocaleLowerCase('de-DE');
    if (!name) return $('#cmpAdd').focus();
    const hit = typeof leads !== 'undefined' && (leads.find(l => l.company.toLocaleLowerCase('de-DE') === name) || leads.find(l => l.company.toLocaleLowerCase('de-DE').includes(name)));
    if (!hit) { toast('Keine Firma mit diesem Namen gefunden.', true); return $('#cmpAdd').focus(); }
    if (add(hit.id)) { $('#cmpAdd').value = ''; writeAddress(); load().then(() => $('#cmpAdd').focus()); }
  }

  function init() {
    if (!$('#viewCompare')) return;
    $('#cmpAddBtn').addEventListener('click', addFromInput);
    $('#cmpAdd').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); addFromInput(); } });
    $('#cmpDiff').addEventListener('change', render);
    document.addEventListener('click', e => {
      const r = e.target.closest('[data-cmp-remove]');
      if (r) {
        const id = Number(r.dataset.cmpRemove), i = ids.indexOf(id);
        ids = ids.filter(x => x !== id);
        writeAddress();
        load().then(() => ($$('[data-cmp-remove]')[Math.min(i, ids.length - 1)] || $('#cmpAdd')).focus());
        return;
      }
      // Schnellansicht: „Vergleichen“ fügt hinzu, „Vergleich öffnen“ wechselt in die Ansicht
      const c = e.target.closest('[data-ll-compare]');
      if (c) {
        if (add(c.dataset.llCompare)) { toast(`Zum Vergleich hinzugefügt (${ids.length} von ${MAX}).`); window.leadList?.peek.refresh(); $('#leadPeek [data-ll-compare-open]')?.focus(); }
        return;
      }
      if (e.target.closest('[data-ll-compare-open]')) { window.leadList?.peek.close(false); window.switchView('compare'); load(); }
    });
    document.addEventListener('signaldesk:view', e => { if (e.detail && e.detail.view === 'compare') load(); });
  }

  window.compareView = {params, setParams, add, load, get ids() { return [...ids]; }};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
