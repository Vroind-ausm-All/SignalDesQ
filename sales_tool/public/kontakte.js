'use strict';
// 2.0.0-dev86 (AP17, U4): Contact Explorer – Personen über alle Firmen, getrennt nach „Im CRM“ (bestätigte, eingetragene Kontakte)
// und „Kandidaten“ (gefunden, aber noch nicht von einem Menschen geprüft – Regel 5). Nur Anzeige: Prüfen, Übernehmen und Kontakt
// planen bleiben in der Firmenakte (Zeile öffnet sie). Kontaktwege werden nicht gezeigt; jede Zeile nennt die Kontaktsperre der
// Firma bzw. Person – gefunden ist nicht erlaubt (Regel 3). Sortierung und Seitengröße gelten je Konto (/api/ui/prefs, U5).
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const ROLES = {unbekannt: 'Rolle unklar', fachlich: 'Fachlich zuständig', budget: 'Budgetverantwortung', entscheidung: 'Entscheidung'};
  const VERIFY = {ungeprueft: 'Noch nicht geprüft', quelle_geprueft: 'Quelle geprüft', rolle_bestaetigt: 'Rolle bestätigt', veraltet: 'Quelle veraltet'};
  const CAND = {kandidat: 'Zur Prüfung', widerspruechlich: 'Widersprüchlich'};
  const SIZES = [50, 100, 250];
  let data = null, tab = 'crm', sortKey = '', sortDir = 'asc', size = 100, page = 0, lastSig = '', prefTimer = null, seq = 0;

  const txt = v => String(v || '').toLocaleLowerCase('de-DE');
  const SORTS = {
    name: c => txt(c.full_name), company: c => txt(c.company), role: c => txt(tab === 'crm' ? ROLES[c.decision_role] : c.role_hint || c.job_title),
    status: c => txt(tab === 'crm' ? VERIFY[c.verification_status] : CAND[c.status]), updated: c => c.updated_at || '', expires: c => c.expires_at || '',
  };
  const COLS = {
    crm: [['name', 'PERSON', 'minmax(0,1.6fr)'], ['company', 'FIRMA', 'minmax(0,1.3fr)'], ['role', 'ROLLE', '150px'], ['status', 'PRÜFSTATUS', '150px'],
      ['', 'KONTAKTWEG', 'minmax(0,1fr)'], ['updated', 'GEÄNDERT', '96px']],
    kandidaten: [['name', 'PERSON', 'minmax(0,1.6fr)'], ['company', 'FIRMA', 'minmax(0,1.3fr)'], ['status', 'STATUS', '150px'],
      ['', 'BELEG', 'minmax(0,1.2fr)'], ['expires', 'FRIST', '96px']],
  };
  const list = () => (data ? (tab === 'crm' ? data.contacts : data.candidates) : []);
  const day = d => (d ? new Intl.DateTimeFormat('de-DE', {day: 'numeric', month: 'short', year: 'numeric'}).format(new Date(`${d}T12:00:00`)) : '');

  function filtered() {
    const q = txt($('#ctSearch').value.trim()), role = $('#ctRole').value, status = $('#ctStatus').value, hide = $('#ctHideLocked').checked;
    const rows = list().filter(c => (!q || txt([c.full_name, c.job_title, c.company, c.role_hint].join(' ')).includes(q))
      && (tab !== 'crm' || !role || c.decision_role === role)
      && (!status || (tab === 'crm' ? c.verification_status : c.status) === status)
      && (!hide || !(c.lock || c.person_lock)));
    if (SORTS[sortKey]) {
      rows.sort((a, b) => {
        const va = SORTS[sortKey](a), vb = SORTS[sortKey](b);
        if (!va !== !vb) return va ? -1 : 1;  // leere Werte ans Ende
        const c = String(va).localeCompare(String(vb), 'de-DE');
        return (sortDir === 'desc' ? -c : c) || a.id - b.id;
      });
    }
    return rows;
  }

  function lockPill(c) {
    const why = c.lock ? `Firma ist ${c.lock}` : c.person_lock;
    return why ? ` <span class="ui-pill is-overdue" title="Kontaktsperre: ${esc(why)}">Kontaktsperre</span>` : '';
  }
  function roleText(c) {
    if (c.decision_role === 'entscheidung' && c.verification_status !== 'rolle_bestaetigt') return 'Entscheidung unbestätigt';
    return ROLES[c.decision_role] || 'Rolle unklar';
  }
  function row(c) {
    // geprüft und Kandidat unterscheiden sich in der Form, nicht nur im Text der Statusspalte
    const person = `<td class="ui-main ct-person">${tab === 'crm' ? uiIcon('person-geprueft') : uiIcon('person-kandidat')}<b>${esc(c.full_name)}</b><small>${esc(c.job_title || 'Funktion ungeklärt')}</small></td>`;
    const firm = `<td class="ui-main"><b class="ui-cut">${esc(c.company)}</b><small>${esc(stageNames[c.stage] || c.stage)}${lockPill(c)}</small></td>`;
    if (tab === 'crm') {
      const way = c.do_not_call ? 'nicht anrufen' : c.has_phone ? 'Durchwahl hinterlegt' : '–';
      return `<tr class="ui-row" data-lead="${c.lead_id}" tabindex="0" title="Akte öffnen">${person}${firm}<td>${esc(roleText(c))}</td>
        <td><span class="ui-pill${c.verification_status === 'rolle_bestaetigt' ? ' is-done' : c.verification_status === 'veraltet' ? ' is-attention' : ''}">${esc(VERIFY[c.verification_status] || 'Noch nicht geprüft')}</span></td>
        <td class="ui-main"><span>${esc(way)}</span><small>${c.source_host ? 'Quelle ' + esc(c.source_host) : 'ohne Quelle'}</small></td><td>${esc(day(c.updated_at))}</td></tr>`;
    }
    const ev = c.evidence_v2 ? '✓ Name und Funktion mit Fundstelle' : 'Beleg unvollständig';
    return `<tr class="ui-row" data-lead="${c.lead_id}" tabindex="0" title="In der Akte prüfen">${person}${firm}
      <td class="ui-main"><span class="ui-pill${c.status === 'widerspruechlich' ? ' is-attention' : ''}">${esc(CAND[c.status] || c.status)}</span>${c.status_reason ? `<small>${esc(c.status_reason)}</small>` : ''}</td>
      <td class="ui-main"><span>${esc(ev)}</span><small>${c.source_host ? 'Fundstelle auf ' + esc(c.source_host) : 'ohne Quelle'}</small></td>
      <td>${c.expires_at ? `<span title="Ohne Prüfung wird der Kandidat dann gelöscht">bis ${esc(day(c.expires_at))}</span>` : '–'}</td></tr>`;
  }

  function head() {
    return `<tr class="ui-row-head">${COLS[tab].map(([k, label]) => {
      if (!k) return `<th>${label}</th>`;
      const on = sortKey === k, mark = on ? (sortDir === 'asc' ? ' ↑' : ' ↓') : '';
      return `<th${on ? ` aria-sort="${sortDir === 'asc' ? 'ascending' : 'descending'}"` : ''}><button type="button" class="ll-sort" data-ct-sort="${k}">${label}${mark}</button></th>`;
    }).join('')}</tr>`;
  }

  function options() {
    const role = $('#ctRole').value, status = $('#ctStatus').value;
    $('#ctRoleBox').classList.toggle('hidden', tab !== 'crm');
    $('#ctRole').innerHTML = '<option value="">Alle Rollen</option>' + Object.entries(ROLES).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('');
    const st = tab === 'crm' ? VERIFY : CAND;
    $('#ctStatus').innerHTML = '<option value="">Alle</option>' + Object.entries(st).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('');
    $('#ctRole').value = role; $('#ctStatus').value = st[status] ? status : '';
  }

  function render() {
    if (!$('#viewContacts')) return;
    const all = list(), rows = filtered();
    const sig = JSON.stringify([tab, $('#ctSearch').value, $('#ctRole').value, $('#ctStatus').value, $('#ctHideLocked').checked, sortKey, sortDir, size]);
    if (sig !== lastSig) { page = 0; lastSig = sig; }
    const pages = Math.max(1, Math.ceil(rows.length / size));
    page = Math.min(page, pages - 1);
    const n = k => (data ? data[k].length : 0);
    $('#ctTabs').innerHTML = [['crm', 'Im CRM', n('contacts')], ['kandidaten', 'Kandidaten zur Prüfung', n('candidates')]].map(([k, label, c]) =>
      `<button type="button" class="ui-tab ${tab === k ? 'is-active' : ''}" data-ct-tab="${k}" aria-pressed="${tab === k}">${label} <small class="ui-count">${c}</small></button>`).join('');
    $('#ctTable').style.setProperty('--ui-cols', COLS[tab].map(c => c[2]).join(' '));
    $('#ctHead').innerHTML = head();
    const active = rows.length !== all.length;
    $('#ctInfo').innerHTML = data ? `<b>${rows.length}${active ? ` von ${all.length}` : ''} ${tab === 'crm' ? (rows.length === 1 ? 'Kontakt' : 'Kontakte') : 'Kandidaten'}</b>${data.truncated ? ` · gekürzt auf ${data.limit} je Liste` : ''}` : '';
    $('#ctNotice').textContent = tab === 'crm'
      ? 'Kontakte im CRM: eingetragen oder nach Prüfung übernommen. Eine Rolle ist keine Erlaubnis – Kontaktwege und Sperren prüft die Firmenakte.'
      : 'Kandidaten sind gefunden, aber nicht geprüft. Sie zählen erst nach der Übernahme in der Firmenakte und werden nach Ablauf der Frist gelöscht.';
    const from = page * size;
    $('#ctRows').innerHTML = rows.slice(from, from + size).map(row).join('') || `<tr class="ui-empty"><td class="ll-empty">${!data ? 'Lädt …'
      : all.length ? `${uiBild('suche-leer')}<b>Keine Person passt zu diesen Filtern.</b> <button type="button" class="btn btn-ghost" data-ct-reset>Filter zurücksetzen</button>`
        : tab === 'crm' ? uiBild('kontakte') + '<b>Noch keine Kontakte im CRM.</b> Kontakte entstehen in der Firmenakte – von Hand eingetragen oder als geprüfter Kandidat übernommen.'
          : uiBild('kontakte') + '<b>Keine Kandidaten warten auf Prüfung.</b> Kandidaten entstehen bei der Kontaktrecherche in der Firmenakte.'}</td></tr>`;
    pager(rows.length, pages);
  }

  function pager(total, pages) {
    const box = $('#ctPager'), fmt = x => x.toLocaleString('de-DE');
    box.classList.toggle('hidden', total <= SIZES[0] && size >= total);
    box.innerHTML = `<span class="ll-pager-info" role="status">Personen ${fmt(total ? page * size + 1 : 0)}–${fmt(Math.min(total, (page + 1) * size))} von ${fmt(total)}${pages > 1 ? ` · Seite ${page + 1} von ${pages}` : ''}</span>
      <button type="button" class="btn btn-ghost" data-ct-page="-1" ${page <= 0 ? 'disabled' : ''} aria-label="Vorherige Seite">‹ Vorherige</button>
      <button type="button" class="btn btn-ghost" data-ct-page="1" ${page >= pages - 1 ? 'disabled' : ''} aria-label="Nächste Seite">Nächste ›</button>
      <label class="ll-pager-size">Je Seite <select data-ct-size aria-label="Personen je Seite">${SIZES.map(x => `<option value="${x}" ${x === size ? 'selected' : ''}>${x}</option>`).join('')}</select></label>`;
  }

  let touched = false;  // nach einer Änderung durch den Nutzer überschreibt eine späte Server-Antwort nichts mehr
  function savePrefs() {
    touched = true;
    clearTimeout(prefTimer);
    prefTimer = setTimeout(() => api('/ui/prefs', 'PUT', {contacts: {sort: sortKey, dir: sortDir, size}}).catch(() => {}), 300);
  }

  async function load() {
    const my = ++seq;
    try {
      const r = await api('/explorer/contacts');
      if (my !== seq) return;
      data = r;
    } catch (e) {
      if (my !== seq) return;
      data = data || null;  // Fehlerzustand zeigt zustand.js oben in der Ansicht; die Tabelle bleibt beim letzten Stand
    }
    options();
    render();
  }

  function init() {
    if (!$('#viewContacts')) return;
    options();
    document.addEventListener('signaldesk:view', e => { if (e.detail && e.detail.view === 'contacts') load(); });
    // Neu laden (z. B. nach „Erneut versuchen“ oder Rückkehr aus der Akte), solange die Ansicht sichtbar ist
    const plainRender = window.renderAll;
    if (typeof plainRender === 'function') window.renderAll = function () { const r = plainRender.apply(this, arguments); if (typeof currentView !== 'undefined' && currentView === 'contacts') load(); return r; };
    $('#ctSearch').addEventListener('input', render);
    ['#ctRole', '#ctStatus', '#ctHideLocked'].forEach(s => $(s).addEventListener('change', render));
    document.addEventListener('click', e => {
      const t = e.target.closest('[data-ct-tab]');
      if (t) { tab = t.dataset.ctTab; options(); render(); $(`[data-ct-tab="${tab}"]`)?.focus(); return; }
      const so = e.target.closest('[data-ct-sort]');
      if (so) {
        const k = so.dataset.ctSort;
        if (sortKey !== k) { sortKey = k; sortDir = 'asc'; } else if (sortDir === 'asc') sortDir = 'desc'; else sortKey = '';
        savePrefs(); render(); $(`[data-ct-sort="${k}"]`)?.focus();
        return;
      }
      if (e.target.closest('[data-ct-reset]')) {
        $('#ctSearch').value = ''; $('#ctRole').value = ''; $('#ctStatus').value = ''; $('#ctHideLocked').checked = false;
        render(); $('#ctSearch').focus();
        return;
      }
      const pg = e.target.closest('[data-ct-page]');
      if (pg) { const d = Number(pg.dataset.ctPage); page += d; render(); const same = $(`[data-ct-page="${d}"]`); (same && !same.disabled ? same : $(`[data-ct-page="${-d}"]`))?.focus(); }
    });
    document.addEventListener('change', e => {
      const sz = e.target.closest('[data-ct-size]');
      if (sz) { size = Number(sz.value); savePrefs(); render(); $('[data-ct-size]')?.focus(); }
    });
    (window.apiQuiet || api)('/ui/prefs').then(r => {
      if (touched) return;
      const p = (r.prefs && r.prefs.contacts) || {};
      if (SORTS[p.sort]) { sortKey = p.sort; sortDir = p.dir === 'desc' ? 'desc' : 'asc'; }
      if (SIZES.includes(p.size)) size = p.size;
      if (data) render();
    }).catch(() => {});
  }

  window.contactExplorer = {load, get data() { return data; }, get tab() { return tab; }};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
