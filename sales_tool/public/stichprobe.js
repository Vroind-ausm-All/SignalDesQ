'use strict';
// 2.0.0-dev93 (AP08): Stichprobe der Impressum-Funde von Hand prüfen; Kosten je geprüftem Kontakt mit Zähler und Nenner.
(function () {
  const esc = v => escapeHTML(String(v ?? ''));
  const num = v => (v === null || v === undefined ? '–' : Number(v).toLocaleString('de-DE'));
  const pct = r => (r.value === null ? '–' : `${Math.round(r.value * 100)} %`);
  const ci = r => (r.ci95 ? ` (95-%-Bereich ${Math.round(r.ci95[0] * 100)}–${Math.round(r.ci95[1] * 100)} %)` : '');
  let current = null;
  let lastAction = Date.now();

  function kennzahlHtml(k, summary) {
    const z = k.zaehler, n = k.nenner, j = k.je_kontakt, d = k.je_domain;
    const prec = art => {
      const m = summary[art];
      const name = art === 'personen' ? 'Personen mit Funktion' : 'Firmenwerte';
      if (!m.praezision.n) return `<li data-sp-praezision="${art}">${name}: <span class="muted">noch nicht beurteilt</span></li>`;
      return `<li data-sp-praezision="${art}">${name}: <b>${pct(m.praezision)}</b> richtig
        <small>(${m.praezision.k} von ${m.praezision.n} beurteilt${ci(m.praezision)})</small>${m.hinweis ? ` <small class="muted">${esc(m.hinweis)}</small>` : ''}</li>`;
    };
    return `<div class="sp-cols">
      <div><h3>Kosten je geprüftem Kontakt</h3>
        ${j ? `<p class="sp-big" data-sp-je-kontakt>${num(j.abrufe)} Abrufe · ${num(j.laufzeit_s)} s Laufzeit · ${num(j.cpu_s)} s CPU${j.pruefzeit_s !== null ? ` · ${num(j.pruefzeit_s)} s Prüfung` : ''}</p>`
            : '<p class="sp-big" data-sp-je-kontakt>noch nicht berechenbar</p>'}
        <table class="sp-table"><tbody>
          <tr><th scope="row">Zähler</th><td data-sp-zaehler>${num(z.domains)} Domains · ${num(z.abrufe)} Abrufe · ${num(Math.round(z.bytes / 1024))} KB · ${num(z.laufzeit_s)} s Laufzeit · ${num(z.cpu_s)} s CPU</td></tr>
          <tr><th scope="row">Nenner</th><td data-sp-nenner>${num(n.gepruefte_kontakte)} geprüfte Kontakte (${num(n.uebernommene_kandidaten)} übernommene Kandidaten, ${num(n.in_stichprobe_bestaetigt)} in der Stichprobe bestätigt)</td></tr>
          <tr><th scope="row">Je Domain</th><td>Laufzeit p50 ${num(d.laufzeit_ms.p50)} ms / p95 ${num(d.laufzeit_ms.p95)} ms · Abrufe p50 ${num(d.abrufe.p50)} / p95 ${num(d.abrufe.p95)} · CPU p50 ${num(d.cpu_ms.p50)} ms</td></tr>
          <tr><th scope="row">Arbeitsspeicher</th><td>${k.spitzen_ram_mb === null ? 'auf diesem System nicht messbar' : `Spitze des Programms ${num(k.spitzen_ram_mb)} MB`}</td></tr>
        </tbody></table>
        <p class="muted">${esc(k.hinweis)} Laufzeit ohne Drosselpausen und Warten auf das Tagesbudget.</p></div>
      <div><h3>Präzision aus Stichproben</h3><ul class="sp-prec">${prec('personen')}${prec('werte')}</ul>
        <p class="muted">Wie viele Funde fehlen (Recall), zeigt keine Stichprobe aus den Funden – dafür braucht es die Referenzliste.</p></div>
    </div>`;
  }

  function itemHtml(i) {
    if (!i.available) return `<article class="sp-item sp-gone" data-sp-row="${i.id}"><small>Nicht mehr prüfbar: ${esc(i.reason)}</small>${i.verdict ? ` <span class="pill">${esc(i.verdict)}</span>` : ''}</article>`;
    const src = /^https?:\/\//.test(i.source_url || '') ? `<a href="${esc(i.source_url)}" target="_blank" rel="noopener noreferrer">Quelle öffnen ↗</a>` : '';
    return `<article class="sp-item ${i.verdict ? 'sp-done' : ''}" data-sp-row="${i.id}">
      <div><small>${esc(i.label)} · ${esc(i.company)} · ${esc(i.herkunft)}</small>
        <strong>${esc(i.value)}</strong>${i.detail ? ` <span class="muted">${esc(i.detail)}</span>` : ''}
        ${i.excerpt ? `<blockquote class="sp-quote">${esc(i.excerpt)}</blockquote>` : ''} ${src}</div>
      <div class="acc-btn-group" role="group" aria-label="Urteil">${['richtig', 'falsch', 'unklar'].map(v => `<button type="button" class="btn ${i.verdict === v ? 'btn-primary' : 'btn-ghost'}" data-sp-item="${i.id}" data-sp-verdict="${v}" aria-pressed="${i.verdict === v}">${v}</button>`).join('')}</div>
    </article>`;
  }

  function renderSample(v) {
    current = v;
    lastAction = Date.now();
    const m = v.metrics;
    $('#spSample').innerHTML = `<div class="sales-subhead">${esc(v.art_label)} · gezogen ${esc(String(v.created_at).slice(0, 16))}</div>
      <p data-sp-metrics><b>${pct(m.praezision)}</b> richtig (${m.praezision.k} von ${m.praezision.n}${ci(m.praezision)}) · ${m.unklar} unklar · ${m.offen} offen${m.pruefzeit_s.p50 !== null ? ` · Prüfzeit Median ${num(m.pruefzeit_s.p50)} s` : ''}${m.hinweis ? ` <small class="muted">${esc(m.hinweis)}</small>` : ''}</p>
      <div class="sales-row"><button type="button" class="text-button" id="spDelete">Stichprobe löschen</button></div>
      <div class="sp-items">${v.items.map(itemHtml).join('')}</div>`;
    $('#spDelete').addEventListener('click', async () => {
      if (!confirm('Stichprobe mit allen Urteilen löschen?')) return;
      try { await api(`/impressum-stichprobe/${v.id}`, 'DELETE'); $('#spSample').innerHTML = ''; current = null; load(); } catch (e) { toast(e.message, true); }
    });
  }

  let overviewRequest = 0;
  async function load() {
    if (!$('#spBox')) return;
    const request = ++overviewRequest;
    try {
      const o = await api('/impressum-stichprobe');
      if (request !== overviewRequest) return;
      $('#spKennzahl').innerHTML = kennzahlHtml(o.kennzahl, o.summary);
      $('#spList').innerHTML = o.samples.length ? o.samples.map(s => `<div class="sales-item"><div><strong>${esc(s.art_label)}</strong>
          <small>${esc(String(s.created_at).slice(0, 16))} · ${s.metrics.gesamt - s.metrics.offen} von ${s.metrics.gesamt} beurteilt · ${pct(s.metrics.praezision)} richtig</small></div>
          <button type="button" class="btn btn-ghost" data-sp-open="${s.id}">Öffnen</button></div>`).join('')
        : '<div class="empty">Noch keine Stichprobe. Erst einen Breitenlauf durchführen, dann hier Funde ziehen.</div>';
    } catch (e) { if (request === overviewRequest) $('#spKennzahl').textContent = e.message; }
  }

  const queue = window.uiSerial ? window.uiSerial() : fn => fn();
  function judge(id, verdict) {
    const sampleId = current.id;
    const seconds = Math.min(3600, Math.round((Date.now() - lastAction) / 100) / 10);  // Zeit seit dem letzten Urteil bzw. dem Öffnen
    lastAction = Date.now();
    return queue(async () => {
      try {
        await api(`/impressum-stichprobe/eintrag/${id}`, 'POST', {verdict, seconds});
        const [sample] = await Promise.all([api(`/impressum-stichprobe/${sampleId}`), load()]);
        if (current?.id === sampleId) {
          const y = window.scrollY;
          renderSample(sample);
          window.scrollTo(0, y);
        }
      } catch (e) { toast(e.message, true); }
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    if (!$('#spBox')) return;
    const prev = window.refreshDatacheck;
    window.refreshDatacheck = (...a) => { if (prev) prev(...a); load(); };
    $('#spRefresh').addEventListener('click', load);
    $('#spForm').addEventListener('submit', async e => {
      e.preventDefault();
      const f = e.target.elements;
      try { renderSample(await api('/impressum-stichprobe', 'POST', {art: f.art.value, groesse: Number(f.groesse.value)})); toast('Stichprobe gezogen'); load(); }
      catch (err) { toast(err.message, true); }
    });
    document.addEventListener('click', async e => {
      const o = e.target.closest('[data-sp-open]');
      if (o) { try { renderSample(await api(`/impressum-stichprobe/${o.dataset.spOpen}`)); } catch (err) { toast(err.message, true); } return; }
      const b = e.target.closest('[data-sp-verdict]');
      if (b && current) judge(Number(b.dataset.spItem), b.getAttribute('aria-pressed') === 'true' ? '' : b.dataset.spVerdict);
    });
  });
})();
