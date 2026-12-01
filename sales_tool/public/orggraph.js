'use strict';
// 2.0.0-dev74 (R4.3): Organisationsgraph in der Firmenakte (Reiter „Recherche“) – keine neue Hauptnavigation.
// Darstellung: durchgezogen = bestätigt (mit Beleg), gestrichelt = Hypothese, hohl = unbekannt, grau = historisch.
// Knoten und Kanten einzeln prüfbar (Klick im Graph oder Liste darunter). cytoscape.js liegt lokal unter /vendor
// (Prüfsumme in vendor/VENDOR.json) und wird erst geladen, wenn der Reiter geöffnet wird. Keine Abrufe nach außen.
// Die Regeln (Beleg, Sperre, Zyklen, keine Berichtslinie aus Titeln) prüft der Server, nicht diese Seite.
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const STATE = {bestaetigt: 'bestätigt', hypothese: 'Hypothese', unbekannt: 'unbekannt', historisch: 'historisch', verworfen: 'verworfen'};
  const KIND_LABEL = {lead: 'Firma', org: 'Organisation', unit: 'Abteilung', contact: 'Person (CRM)', cand: 'Kandidat (nicht im CRM)'};
  const LEVEL = {gut: 'gut', mittel: 'mittel', schwach: 'schwach', unbekannt: 'unbekannt', ausschluss: 'Ausschluss', bestaetigt: 'bestätigt', offen: 'offen'};
  let data = null, leadId = null, cy = null, loading = null;

  function loadLib() {
    if (window.cytoscape) return Promise.resolve(true);
    if (loading) return loading;
    // cytoscape legt sonst ein <style>-Element an, das die CSP (style-src 'self') verbietet – Platzhalter vorab, Regel in style.css
    if (!document.getElementById('__________cytoscape_stylesheet')) {
      const m = document.createElement('meta');
      m.id = '__________cytoscape_stylesheet'; m.name = 'cytoscape-style'; m.content = 'style.css';
      document.head.appendChild(m);
    }
    loading = new Promise(resolve => {
      const s = document.createElement('script');
      s.src = '/vendor/cytoscape.min.js';
      s.onload = () => resolve(true);
      s.onerror = () => resolve(false);
      document.head.appendChild(s);
    });
    return loading;
  }

  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#888';

  function draw() {
    const box = $('#ogCanvas');
    if (!box || !data || !window.cytoscape) return;
    const edges = data.edges.filter(e => e.status !== 'verworfen');
    const els = data.nodes.map(n => ({data: {id: n.id, label: short(n.label, 28) + (n.title ? '\n' + short(n.title, 28) : ''), kind: n.kind, state: n.state}}))
      .concat(edges.map(e => ({data: {id: 'e' + e.id, source: e.source, target: e.target, label: e.label, state: e.period === 'historisch' ? 'historisch' : e.status, cid: e.id}})));
    if (cy) cy.destroy();
    const narrow = box.clientWidth < 520;
    const ink = css('--ink'), accent = css('--accent'), muted = css('--muted'), surface = css('--surface'), line = css('--line-3');
    cy = window.cytoscape({
      container: box, elements: els, minZoom: 0.3, maxZoom: 2.5, wheelSensitivity: 0.2, boxSelectionEnabled: false,
      style: [
        {selector: 'node', style: {'label': 'data(label)', 'text-wrap': 'wrap', 'text-max-width': narrow ? 80 : 130, 'font-size': narrow ? 8 : 10, 'color': ink,
          'text-valign': 'bottom', 'text-margin-y': 4, 'text-background-color': surface, 'text-background-opacity': 0.85, 'text-background-padding': 2,
          'background-color': accent, 'border-width': 2, 'border-color': accent, 'width': 26, 'height': 26}},
        {selector: 'node[kind="lead"], node[kind="org"]', style: {'shape': 'round-rectangle', 'width': 38, 'height': 28}},
        {selector: 'node[kind="unit"]', style: {'shape': 'hexagon'}},
        {selector: 'node[kind="cand"]', style: {'shape': 'diamond'}},
        {selector: 'node[state="hypothese"]', style: {'background-color': surface, 'border-style': 'dashed'}},
        {selector: 'node[state="unbekannt"]', style: {'background-opacity': 0, 'border-style': 'dotted', 'border-color': line}},
        {selector: 'node[state="historisch"]', style: {'background-color': muted, 'border-color': muted, 'opacity': 0.6}},
        {selector: 'edge', style: {'width': 2, 'line-color': accent, 'target-arrow-color': accent, 'target-arrow-shape': 'triangle', 'curve-style': 'bezier',
          'label': '', 'font-size': 8, 'color': muted, 'text-rotation': 'autorotate', 'text-background-color': surface, 'text-background-opacity': 1}},
        {selector: 'edge:selected', style: {'label': 'data(label)', 'width': 3}},
        {selector: 'edge[state="hypothese"]', style: {'line-style': 'dashed', 'line-color': line, 'target-arrow-color': line}},
        {selector: 'edge[state="historisch"]', style: {'line-style': 'dotted', 'line-color': muted, 'target-arrow-color': muted, 'opacity': 0.6}},
        {selector: ':selected', style: {'border-width': 4, 'overlay-opacity': 0.08}},
      ],
      layout: {name: 'breadthfirst', directed: false, roots: [`lead:${data.lead_id}`], spacingFactor: narrow ? 1.25 : 1.1, padding: 16, animate: false},
    });
    cy.on('tap', 'node', ev => detail({node: ev.target.id()}));
    cy.on('tap', 'edge', ev => detail({edge: ev.target.data('cid')}));
  }

  function evidence(list) {
    if (!list || !list.length) return '<p class="muted">Kein Beleg.</p>';
    return `<ul class="og-ev">${list.map(e => `<li><b>${esc(e.field)}</b>: „${esc(short(e.quote || e.value, 160))}“ – <a href="${esc(e.source_url)}" target="_blank" rel="noopener noreferrer">${esc(short(e.source_url, 60))}</a>${e.page ? ` (Seite ${esc(e.page)})` : ''}${e.complete ? '' : ' <span class="ui-pill is-overdue">unvollständig</span>'}</li>`).join('')}</ul>`;
  }

  function edgeActions(e) {
    if (data.lock && /^(contact|cand):/.test(e.source)) return '<p class="muted">Kontaktsperre – Personenbeziehungen werden nicht bestätigt.</p>';
    const b = (d, label, cls = 'btn-ghost') => `<button type="button" class="btn ${cls}" data-og-review="${e.id}" data-og-decision="${d}">${label}</button>`;
    const acts = [];
    if (e.status !== 'bestaetigt' && e.evidence_complete) acts.push(b('confirm', 'Bestätigen', 'btn-primary'));
    if (e.status !== 'verworfen') acts.push(b('reject', 'Verwerfen'));
    if (e.status !== 'hypothese') acts.push(b('reopen', 'Wieder öffnen'));
    acts.push(`<button type="button" class="btn btn-ghost" data-og-period="${e.id}" data-og-to="${e.period === 'aktuell' ? 'historisch' : 'aktuell'}">${e.period === 'aktuell' ? 'Als historisch markieren' : 'Wieder aktuell'}</button>`);
    return `<div class="og-acts">${acts.join('')}</div>`;
  }

  function edgeText(e) {
    const n = id => (data.nodes.find(x => x.id === id) || {}).label || id;
    return `${esc(n(e.source))} <span class="muted">${esc(e.label)}</span> ${esc(n(e.target))}`;
  }

  function detail(sel) {
    const box = $('#ogDetail');
    if (!box || !data) return;
    if (sel.edge) {
      const e = data.edges.find(x => x.id === Number(sel.edge));
      if (!e) return;
      box.innerHTML = `<h4>${edgeText(e)}</h4><p><span class="ui-pill og-st-${esc(e.status)}">${esc(STATE[e.status])}</span> · ${esc(e.period)}${e.title ? ' · ' + esc(e.title) : ''}${e.exception ? ' · Meldeausnahme ' + esc(e.exception) : ''}</p>
        ${e.note ? `<p class="muted">${esc(e.note)}</p>` : ''}${e.evidence_problems.length ? `<p class="late">${esc(e.evidence_problems.join('; '))}</p>` : ''}
        ${evidence(e.evidence)}${edgeActions(e)}`;
    } else {
      const n = data.nodes.find(x => x.id === sel.node);
      if (!n) return;
      const mine = data.edges.filter(e => e.source === n.id || e.target === n.id);
      box.innerHTML = `<h4>${esc(n.label)}</h4><p>${esc(KIND_LABEL[n.kind] || n.kind)} · <span class="ui-pill og-st-${esc(n.state)}">${esc(STATE[n.state] || n.state)}</span>${n.title ? ' · ' + esc(n.title) : ''}${n.lei ? ' · LEI ' + esc(n.lei) : ''}</p>
        ${mine.length ? `<ul class="og-list">${mine.map(e => `<li><button type="button" class="ui-txt" data-og-edge="${e.id}">${edgeText(e)}</button> <small>${esc(STATE[e.status])}</small></li>`).join('')}</ul>` : '<p class="muted">Keine belegte Beziehung – Stand unbekannt.</p>'}`;
    }
  }

  function list() {
    const box = $('#ogList');
    if (!box || !data) return;
    const rows = data.edges.map(e => `<li class="og-row og-st-${esc(e.period === 'historisch' ? 'historisch' : e.status)}"><div><button type="button" class="ui-txt" data-og-edge="${e.id}">${edgeText(e)}</button>
      <small>${esc(STATE[e.status])} · ${esc(e.period)} · ${esc(e.origin)}${e.evidence_complete ? ' · Beleg vollständig' : ' · <span class="late">Beleg fehlt</span>'}</small></div>${edgeActions(e)}</li>`);
    box.innerHTML = rows.length ? `<ul class="og-list">${rows.join('')}</ul>` : '<p class="ui-empty">Noch keine Beziehungen. „Aus Recherche ableiten“ übernimmt belegte Personen als Hypothesen.</p>';
  }

  function assessments(bc) {
    const box = $('#ogAssess');
    if (!box) return;
    box.innerHTML = `<div class="og-cards">${bc.assessments.map(a => `<div class="og-card og-lv-${esc(a.level)}" data-og-assess="${esc(a.key)}"><small>${esc(a.label)}</small>
      <b>${esc(LEVEL[a.level] || a.level)}${a.grade ? ' · ' + esc(a.grade) : (a.score !== null && a.score !== undefined ? ' · ' + esc(a.score) : '')}</b><span>${esc((a.detail || []).join(' · '))}</span></div>`).join('')}</div>
      <p class="muted">${esc(bc.notice)}</p>
      <ul class="og-slots">${bc.slots.map(s => `<li class="og-slot og-slot-${esc(s.state)}"><b>${esc(s.label)}</b> <span class="ui-pill">${esc({belegt: 'bestätigt besetzt', hypothese: 'Hypothese', offen: 'offen'}[s.state])}</span>
        <small>${s.people.map(p => esc(p.name) + (p.title ? ', ' + esc(p.title) : '')).join(' · ') || esc(s.why)}</small></li>`).join('')}</ul>`;
  }

  function strategy(st) {
    const box = $('#ogStrategy');
    if (!box) return;
    const NAMES = {fakt: 'Fakt', gegenindiz: 'Gegenindiz', hypothese: 'Hypothese', frage: 'Neutrale Frage', naechster_schritt: 'Nächster Schritt', luecke: 'Lücke'};
    box.innerHTML = `<ul class="og-list">${st.statements.map(s => `<li class="og-stmt" data-og-label="${esc(s.label)}"><span class="ui-pill">${esc(s.label)}</span> <b>${esc(NAMES[s.kind] || s.kind)}:</b> ${esc(s.text)}
      ${s.evidence.length ? `<small>Beleg: <a href="${esc(s.evidence[0].source_url)}" target="_blank" rel="noopener noreferrer">${esc(short(s.evidence[0].source_url, 60))}</a>${s.evidence[0].quote ? ' „' + esc(short(s.evidence[0].quote, 120)) + '“' : ''}</small>` : ''}</li>`).join('')}</ul>`;
  }

  function formOptions() {
    const f = $('#ogForm');
    if (!f || !data) return;
    const people = data.nodes.filter(n => n.kind === 'contact' || n.kind === 'cand');
    const opts = people.map(p => `<option value="${esc(p.id)}">${esc(p.label)}${p.kind === 'cand' ? ' (Kandidat)' : ''}</option>`).join('');
    f.elements.source.innerHTML = opts || '<option value="">– keine Person –</option>';
    f.elements.target.innerHTML = opts || '<option value="">– keine Person –</option>';
    toggleForm();
  }

  function toggleForm() {
    const f = $('#ogForm');
    if (!f) return;
    const k = f.elements.kind.value;
    f.querySelector('[data-og-for="target"]').classList.toggle('hidden', k !== 'reports_to');
    f.querySelector('[data-og-for="unit"]').classList.toggle('hidden', k !== 'member_of');
  }

  async function load(id = currentLeadId) {
    if (!id || !$('#orgGraphCard')) return;
    leadId = id;
    const status = $('#ogStatus');
    try {
      const [g, bc, st] = await Promise.all([api(`/leads/${id}/graph`), api(`/leads/${id}/graph/buying-center`), api(`/leads/${id}/graph/strategy`)]);
      if (leadId !== id) return;
      data = g;
      status.textContent = g.lock ? `Kontaktsperre: ${g.lock} – keine Personenbeziehungen.` :
        `${g.edges.filter(e => e.status === 'bestaetigt').length} bestätigt · ${g.edges.filter(e => e.status === 'hypothese').length} Hypothesen · ${g.nodes.filter(n => n.state === 'unbekannt').length} unbekannt`;
      $('#ogNotice').textContent = g.notice;
      const exp = $('#ogExport');
      if (exp) exp.href = `/api/leads/${id}/graph/export`;
      assessments(bc); strategy(st); list(); formOptions();
      $('#ogDetail').innerHTML = '<p class="muted">Knoten oder Beziehung anklicken, um Beleg und Prüfung zu sehen.</p>';
      if (await loadLib()) draw();
      else $('#ogCanvas').innerHTML = '<p class="ui-empty">Graph-Ansicht nicht verfügbar – die Liste unten zeigt alle Beziehungen.</p>';
    } catch (e) { status.textContent = e.message; }
  }

  async function act(fn, ok) {
    try { await fn(); toast(ok); await load(leadId); } catch (e) { toast(e.message, true); }
  }

  function init() {
    const card = $('#orgGraphCard');
    if (!card) return;
    document.addEventListener('click', e => { if (e.target.closest('[data-lf-tab="recherche"]')) load(); });
    $('#ogDerive').addEventListener('click', () => act(() => api(`/leads/${leadId}/graph/derive`, 'POST', {}), 'Hypothesen aus der Recherche übernommen – bitte prüfen.'));
    card.addEventListener('click', e => {
      const r = e.target.closest('[data-og-review]');
      if (r) return act(() => api(`/graph/claims/${r.dataset.ogReview}/review`, 'POST', {decision: r.dataset.ogDecision}),
        {confirm: 'Beziehung bestätigt.', reject: 'Beziehung verworfen.', reopen: 'Wieder als Hypothese geöffnet.'}[r.dataset.ogDecision]);
      const p = e.target.closest('[data-og-period]');
      if (p) return act(() => api(`/graph/claims/${p.dataset.ogPeriod}/period`, 'POST', {period: p.dataset.ogTo}), 'Zeitraum geändert.');
      const ed = e.target.closest('[data-og-edge]');
      if (ed) { detail({edge: ed.dataset.ogEdge}); if (cy) { cy.elements().unselect(); cy.$id('e' + ed.dataset.ogEdge).select(); } $('#ogDetail').scrollIntoView({block: 'nearest'}); }
    });
    const f = $('#ogForm');
    f.elements.kind.addEventListener('change', toggleForm);
    f.addEventListener('submit', e => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(f).entries());
      const body = {kind: v.kind, source: v.source, source_url: v.source_url, quote: v.quote};
      if (v.kind === 'reports_to') body.target = v.target;
      if (v.kind === 'member_of') body.unit = v.unit;
      act(() => api(`/leads/${leadId}/graph/claims`, 'POST', body), 'Beziehung als Hypothese angelegt – jetzt prüfen.').then(() => { f.reset(); toggleForm(); });
    });
    window.addEventListener('resize', () => { if (cy) cy.resize(); });
  }

  window.orgGraph = {load};
  document.addEventListener('DOMContentLoaded', init);
})();
