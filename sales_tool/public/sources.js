'use strict';
// 2.0.0-dev69 (R1.1): Source Registry unter Einstellungen → Datenquellen – je Quelle Prüfstand, Lizenz, Rechtsgrundlage,
// Grenzen, letzter Abruf; erlaubte Quellen kann die Verwaltung je Organisation aus- und wieder einschalten. Gesperrte oder
// nicht eingetragene Quellen ruft SignalDesk nie ab; das prüft der Server, nicht diese Seite.
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const REVIEW = {freigegeben: ['fertig', 'freigegeben'], vorlaeufig: ['retry', 'vorläufig – Freigabe offen (E2)'],
    ungeprueft: ['fehler', 'ungeprüft – aus'], gesperrt: ['fehler', 'nur manuell – nie abgerufen']};
  const day = t => (t ? fmtDate(String(t).slice(0, 10)) : '–');

  function row(s) {
    const [cls, label] = REVIEW[s.review] || ['', s.review];
    const who = s.review === 'freigegeben' && s.approved_by ? ` · ${esc(s.approved_by)}` : '';
    const state = s.switchable ? (s.enabled ? 'an' : 'aus') : 'aus';
    const btn = s.switchable ? `<button type="button" class="text-button" data-src-toggle="${esc(s.id)}" data-src-on="${s.enabled ? '0' : '1'}">${s.enabled ? 'Ausschalten' : 'Einschalten'}</button>` : '';
    const m = s.measured || {};
    // AP18: Lizenzquellen nur mit eigenem Schlüssel; Speicherrecht „nur ID“; HVD-Adapter aus, solange der Endpunkt nicht live ist
    const extra = (s.live === false ? ' · <span class="late" data-src-notlive>Endpunkt noch nicht live – Adapter aus</span>' : '')
      + (s.key ? ` · Schlüssel ${s.key_stored ? 'hinterlegt' : '<span class="late">fehlt – ohne Schlüssel kein Abruf</span>'}` : '')
      + (s.store_mode === 'nur_id' ? ' · Speicherrecht: nur die ID beim Anbieter' : '');
    return `<div class="sw-src ${s.enabled ? cls : 'fehler'}" data-src-row="${esc(s.id)}"><b>${esc(s.title)}</b><span class="sw-st ${cls}">${esc(label)}</span>
      <small>${state === 'an' ? 'an' : '<span class="late">aus</span>'} · ${esc(s.license)} · Stand ${esc(s.checked)} · ${esc(s.legal_basis)}
      ${who} · ${esc(s.rate)}${s.access === 'api' && s.live !== false ? ` · letzter Erfolg ${day(m.last_success)} · letzter Fehler ${day(m.last_failure)}` : ''}${extra} ${btn}</small></div>`;
  }

  async function load() {
    const box = $('#srcRows');
    if (!box) return;
    try {
      const r = await api('/sources');
      const on = r.sources.filter(s => s.enabled).length;
      $('#srcSummary').textContent = `${on} von ${r.sources.length} Quellen an` + (r.pending_approval.length ? ` · ${r.pending_approval.length} vorläufig, Freigabe offen` : '');
      $('#srcNotice').textContent = r.notice || '';
      box.innerHTML = r.sources.map(row).join('');
    } catch (e) { $('#srcSummary').textContent = e.message; }
  }

  // AP18: Lizenzen der Organisation – Schlüssel hinterlegen oder entfernen (nur Verwaltung; der Server prüft das)
  function licRow(p) {
    return `<div class="sw-src ${p.key_stored && p.enabled ? 'fertig' : 'fehler'}" data-lic-provider="${esc(p.id)}"><b>${esc(p.title)}</b>
      <span class="sw-st ${p.key_stored ? 'fertig' : 'fehler'}">${p.key_stored ? 'Schlüssel hinterlegt' + (p.key_remembered ? ' (gemerkt)' : ' (bis zum Neustart)') : 'kein Schlüssel – kein Abruf'}</span>
      <small>${p.enabled ? 'an' : '<span class="late">aus</span>'} · ${esc(p.license)} · Speicherrecht: ${p.store_mode === 'nur_id' ? 'nur die ID beim Anbieter' : 'erlaubte Felder mit Fundstelle'} · ${p.links} Firmen verknüpft · höchstens ${p.daily_limit} Abrufe je Tag</small>
      <form class="sw-lic-form" data-lic-form="${esc(p.id)}"><input type="password" name="key" autocomplete="off" maxlength="500" aria-label="Schlüssel für ${esc(p.title)}" placeholder="Eigener Schlüssel der Organisation">
        <label class="ui-small"><input type="checkbox" name="remember"> merken</label><button type="submit" class="text-button">Speichern</button>
        ${p.key_stored ? `<button type="button" class="text-button" data-lic-forget="${esc(p.id)}">Schlüssel entfernen</button>` : ''}</form></div>`;
  }

  async function loadLic() {
    const box = $('#licRows');
    if (!box) return;
    try {
      const r = await api('/lizenzen');
      $('#licSummary').textContent = r.providers.length ? `${r.providers.filter(p => p.key_stored).length} von ${r.providers.length} mit Schlüssel` : 'kein Anbieter eingetragen';
      $('#licNotice').textContent = r.notice || (r.store?.notice || '');
      box.innerHTML = r.providers.map(licRow).join('');
    } catch (e) { $('#licSummary').textContent = e.message; }
  }

  function init() {
    if ($('#licBox')) {
      $('#licBox').addEventListener('toggle', () => { if ($('#licBox').open) loadLic(); });
      $('#licRows').addEventListener('submit', async e => {
        const f = e.target.closest('[data-lic-form]');
        if (!f) return;
        e.preventDefault();
        const key = f.elements.key.value;
        try { await api(`/lizenzen/${f.dataset.licForm}/schluessel`, 'PUT', {key, remember: f.elements.remember.checked}); toast('Schlüssel gespeichert – er wird nie angezeigt'); }
        catch (err) { toast(err.message, true); }
        f.elements.key.value = '';
        loadLic(); load();
      });
      $('#licRows').addEventListener('click', async e => {
        const b = e.target.closest('[data-lic-forget]');
        if (!b || !confirm('Schlüssel entfernen? Danach ruft SignalDesk bei diesem Anbieter nichts mehr ab.')) return;
        try { await api(`/lizenzen/${b.dataset.licForget}/schluessel`, 'DELETE'); toast('Schlüssel entfernt'); } catch (err) { toast(err.message, true); }
        loadLic(); load();
      });
    }
    if (!$('#srcBox')) return;
    $('#srcBox').addEventListener('toggle', () => { if ($('#srcBox').open) load(); });
    document.addEventListener('signaldesk:view', e => { if (e.detail.view === 'settings') { load(); if ($('#licBox')?.open) loadLic(); } });
    $('#srcRows').addEventListener('click', async e => {
      const b = e.target.closest('[data-src-toggle]');
      if (!b) return;
      b.disabled = true;
      try { await api('/sources/' + b.dataset.srcToggle, 'PUT', {enabled: b.dataset.srcOn === '1'}); toast('Gespeichert.'); }
      catch (err) { toast(err.message, true); }
      load();
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
