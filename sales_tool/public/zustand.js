'use strict';
// 2.0.0-dev84 (AP16, U9): Zustände je Ansicht – zentral, damit jede der Ansichten sie gleich zeigt.
// Jeder Ansichtswechsel (Ereignis „signaldesk:view“, auch beim Start und bei „Erneut versuchen“) eröffnet einen Ladezyklus. Alle
// GET-Abfragen über api(), die in diesem Zyklus starten, werden gezählt. Ergebnis, sobald nichts mehr läuft:
//   laden     – dauert länger als 400 ms: Hinweis „Wird geladen …“, aria-busy an der Ansicht
//   fehler    – keine Abfrage gelungen: Meldung und „Erneut versuchen“
//   teil      – einige gelungen, einige nicht: angezeigt wird, was da ist, dazu „Erneut versuchen“
//   rechte    – Server antwortet 403: „Für deine Rolle nicht freigegeben“ (ohne Wiederholen, das ändert nichts)
//   offline   – keine Verbindung zum Programm (Netzfehler, auch bei Speichern oder Abfragen im Hintergrund)
//   veraltet  – Stand der Ansicht älter als 10 Minuten oder nach einer Unterbrechung: Stand mit Uhrzeit und „Aktualisieren“
//   abgebrochen – 2.0.0-dev85 (AP20): „Abbrechen“ im Ladehinweis hält das Laden an (AbortController in reload()); der vorige Stand bleibt
// Hintergrundabfragen (Benachrichtigungen, shell.js) laufen über window.apiQuiet und zählen nicht zur Ansicht.
// Der Leer-Zustand bleibt Sache der Ansicht (sie kennt den Grund und die nächste Handlung); uiState('leer', …) zeichnet ihn einheitlich.
// Der Zustand steht in einem Streifen oben in der Ansicht (role="status" bzw. "alert"); die Daten der Ansicht bleiben stehen.
(function () {
  const STALE_MS = 10 * 60 * 1000, SLOW_MS = 400, SETTLE_MS = 250;
  // Hauptdaten je Ansicht: scheitert eine davon, ist die Ansicht nicht „teilweise“, sondern gar nicht geladen
  const PRIMARY = {leads: ['/leads'], dashboard: ['/leads', '/tasks'], pipeline: ['/leads'], tasks: ['/tasks']};
  const primary = (view, path) => (PRIMARY[view] || []).includes(String(path).split('?')[0]);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const clock = t => new Intl.DateTimeFormat('de-DE', {hour: '2-digit', minute: '2-digit'}).format(new Date(t));
  const ago = t => { const m = Math.round((Date.now() - t) / 60000); return m < 1 ? 'gerade eben' : m === 1 ? 'vor 1 Minute' : `vor ${m} Minuten`; };

  // Einheitliche Darstellung; auch für Ansichten, die ihren Leer-Zustand selbst zeichnen
  const TEXT = {
    laden: () => ({title: 'Wird geladen …', role: 'status', cancel: typeof cancelLoad === 'function'}),
    abgebrochen: () => ({title: 'Laden abgebrochen.', text: 'Angezeigt wird der vorige Stand.', retry: 'Erneut laden', role: 'status'}),
    leer: o => ({title: o.title || 'Noch nichts vorhanden.', text: o.text || '', role: 'status'}),
    teil: o => ({title: 'Teilweise geladen.', text: `${o.failed} von ${o.total} Abfragen sind fehlgeschlagen${o.message ? ` (${o.message})` : ''}. Angezeigt wird, was geladen werden konnte.`, retry: 'Erneut versuchen', role: 'alert'}),
    fehler: o => ({title: 'Diese Ansicht konnte nicht geladen werden.', text: o.message || '', retry: 'Erneut versuchen', role: 'alert'}),
    rechte: () => ({title: 'Für deine Rolle nicht freigegeben.', text: 'Dieser Bereich oder ein Teil davon ist der Administration vorbehalten. Was deine Rolle sehen darf, bleibt sichtbar; für mehr Rechte wende dich an die Administration deiner Organisation.', role: 'status'}),
    offline: o => ({title: 'Keine Verbindung zu SignalDesk.', text: `Läuft das Programm noch? Angezeigt wird der Stand${o.since ? ` von ${clock(o.since)} Uhr` : ''}; Änderungen werden erst nach der Verbindung gespeichert.`, retry: 'Erneut versuchen', role: 'alert'}),
    veraltet: o => ({title: `Stand von ${clock(o.since)} Uhr (${ago(o.since)}).`, text: o.reason || 'Andere können inzwischen etwas geändert haben.', retry: 'Aktualisieren', role: 'status'}),
  };

  const ICON = {laden: 'uhr', abgebrochen: 'stopp', leer: 'info', teil: 'teilweise', fehler: 'fehler', rechte: 'schloss', offline: 'offline', veraltet: 'veraltet'};

  window.uiState = function (kind, opts = {}) {
    // Leere Ansicht: Bild, Grund und nächster Schritt in der Mitte statt eines Streifens
    if (kind === 'leer' && opts.bild) return `<div class="ui-state is-leer is-bild" data-ui-state="leer" role="status">${uiBild(opts.bild)}<div class="ui-state-text"><b>${esc(opts.title || 'Noch nichts vorhanden.')}</b>${opts.text ? ` <span>${esc(opts.text)}</span>` : ''}</div>${opts.actions ? `<div class="ui-state-actions">${opts.actions}</div>` : ''}</div>`;
    const t = TEXT[kind](opts);
    const actions = (opts.actions || '') + (t.cancel ? '<button type="button" class="btn btn-ghost" data-ui-cancel>Abbrechen</button>' : '') + (t.retry && opts.retry !== false ? `<button type="button" class="btn btn-ghost" data-ui-retry>${esc(t.retry)}</button>` : '');
    return `<div class="ui-state is-${kind}" data-ui-state="${kind}" role="${t.role}"${kind === 'laden' ? ' aria-busy="true"' : ''}>
      ${uiIcon(ICON[kind])}<div class="ui-state-text"><b>${esc(t.title)}</b>${t.text ? ` <span>${esc(t.text)}</span>` : ''}</div>${actions ? `<div class="ui-state-actions">${actions}</div>` : ''}</div>`;
  };

  const viewEl = v => (v ? document.getElementById('view' + v[0].toUpperCase() + v.slice(1)) : null);
  const current = () => (typeof currentView !== 'undefined' ? currentView : null);
  const loadedAt = {};          // Ansicht → Zeit des letzten vollständigen Ladens
  let cycle = null, offlineSince = 0, shown = {view: null, kind: null};

  function slot(view) {
    const el = viewEl(view);
    if (!el) return null;
    let s = el.querySelector(':scope > .ui-state-slot');
    if (!s) { s = document.createElement('div'); s.className = 'ui-state-slot'; el.prepend(s); }
    return s;
  }

  function show(view, kind, opts) {
    const s = slot(view);
    if (!s) return;
    // Fokus nicht verlieren: Steht er auf dem Knopf des alten Streifens, wandert er auf den neuen
    const hadFocus = s.contains(document.activeElement);
    s.innerHTML = kind ? window.uiState(kind, opts) : '';
    viewEl(view)?.setAttribute('aria-busy', kind === 'laden' ? 'true' : 'false');
    shown = {view, kind};
    if (hadFocus) (s.querySelector('[data-ui-retry]') || viewEl(view))?.focus?.();
  }

  function begin(view) {
    if (cycle?.timer) clearTimeout(cycle.timer);
    if (cycle?.slow) clearTimeout(cycle.slow);
    // Läuft noch ein Zyklus (Start: reload() aus app.js, dann wählt die Adresse die Ansicht), geht er in die neue Ansicht über –
    // sonst fielen die schon laufenden Abfragen aus der Zählung
    if (cycle && !cycle.done) cycle.view = view;
    else cycle = {view, ok: 0, fail: [], pending: 0, timer: null, slow: null, done: false, initial: !cycle};
    // Nur den Ladehinweis zeigen, wenn es wirklich dauert; ein alter Fehlerstreifen bleibt bis zum Ergebnis stehen
    cycle.slow = setTimeout(() => { if (cycle && !cycle.done && cycle.pending && !offlineSince) show(view, 'laden'); }, SLOW_MS);
    settleSoon();
  }

  function settleSoon() {
    if (!cycle) return;
    clearTimeout(cycle.timer);
    cycle.timer = setTimeout(settle, SETTLE_MS);
  }

  function settle() {
    const c = cycle;
    if (!c || c.pending || c.done) return;
    c.done = true;
    clearTimeout(c.slow);
    if (c.view !== current()) return;
    // Start: alle Module laden zugleich, auch für andere Bereiche – ein 403 dort gehört nicht zur gezeigten Ansicht
    if (c.initial) c.fail = c.fail.filter(f => f.status !== 403 || primary(c.view, f.path));
    const total = c.ok + c.fail.length;
    if (c.fail.some(f => f.kind === 'abgebrochen')) return show(c.view, 'abgebrochen');
    const offline = c.fail.find(f => f.kind === 'offline'), denied = c.fail.filter(f => f.status === 403);
    if (offline) return goOffline();
    if (offlineSince) offlineSince = 0;
    if (!c.fail.length) {
      if (total) loadedAt[c.view] = Date.now();
      else if (!loadedAt[c.view]) loadedAt[c.view] = Date.now();  // Ansicht ohne Abfragen (z. B. Hilfe): gilt als frisch
      return show(c.view, null);
    }
    if (denied.length === c.fail.length) return show(c.view, 'rechte');
    const main = c.fail.find(f => primary(c.view, f.path) && f.status !== 403);
    if (main) return show(c.view, 'fehler', {message: main.message});
    if (c.ok) { loadedAt[c.view] = Date.now(); return show(c.view, 'teil', {failed: c.fail.length, total, message: c.fail.find(f => f.status !== 403)?.message}); }
    show(c.view, 'fehler', {message: c.fail[0].message});
  }

  function goOffline() {
    if (!offlineSince) offlineSince = loadedAt[current()] || Date.now();
    show(current(), 'offline', {since: offlineSince});
  }

  async function retry() {
    const view = current();
    if (!view) return;
    // Ansicht neu öffnen (eröffnet den Zyklus und lädt ihre eigenen Daten), im selben Zyklus Firmen, Aufgaben und Zahlen neu holen
    if (cycle && !cycle.done) return;  // lädt schon
    if (typeof window.switchView === 'function') window.switchView(view); else begin(view);
    try { if (typeof reload === 'function') await reload(); } catch (e) { /* zählt über api() im Zyklus */ }
  }

  // api() ummanteln: zählt GET-Abfragen im laufenden Zyklus; Netzfehler (fetch wirft TypeError) heißen „offline“
  function wrap() {
    if (typeof window.api !== 'function' || window.api.uiWrapped) return;
    const plain = window.api;
    const wrapped = async function (path, method = 'GET', body, extra) {
      const counted = method === 'GET' && cycle && !cycle.done;
      if (counted) {
        cycle.pending++; clearTimeout(cycle.timer);
        // „Abbrechen“ hält alle Abfragen dieses Ladens an, auch die der einzelnen Module – nicht nur reload()
        cycle.ctl = cycle.ctl || new AbortController();
        const own = extra && extra.signal;
        extra = {...(extra || {}), signal: own && AbortSignal.any ? AbortSignal.any([own, cycle.ctl.signal]) : (own || cycle.ctl.signal)};
      }
      const c = cycle;
      try {
        const r = await plain(path, method, body, extra);
        if (counted && c === cycle) c.ok++;
        if (offlineSince && !counted) { offlineSince = 0; stale(current(), 'Die Verbindung war unterbrochen.'); }
        return r;
      } catch (e) {
        const kind = e.name === 'AbortError' ? 'abgebrochen' : e instanceof TypeError ? 'offline' : 'fehler';
        // Abgebrochen, weil ein neueres Laden es ersetzt: zählt weder als Erfolg noch als Fehler
        if (kind === 'abgebrochen' && !(c && c.cancelled)) throw e;
        if (counted && c === cycle) c.fail.push({kind, status: e.status || 0, message: e.message, path});
        else if (kind === 'offline') goOffline();
        throw e;
      } finally {
        if (counted && c === cycle) { c.pending--; settleSoon(); }
      }
    };
    wrapped.uiWrapped = true;
    window.api = wrapped;
    // Hintergrund: nicht gezählt, aber ein Netzfehler heißt auch hier „offline“
    window.apiQuiet = async (path, extra) => {
      try { return await plain(path, 'GET', undefined, extra); } catch (e) { if (e instanceof TypeError) goOffline(); throw e; }
    };
  }

  function stale(view, reason) {
    if (!view || shown.kind === 'fehler' || shown.kind === 'rechte' || offlineSince) return;
    show(view, 'veraltet', {since: loadedAt[view] || Date.now(), reason});
  }

  function checkStale() {
    const view = current();
    if (!view || !loadedAt[view] || (cycle && !cycle.done) || shown.kind) return;
    if (Date.now() - loadedAt[view] > STALE_MS) stale(view);
  }

  function init() {
    wrap();
    begin(current());  // Start: reload() in app.js läuft schon oder gleich
    document.addEventListener('signaldesk:view', e => { if (shown.view && shown.view !== e.detail.view) show(shown.view, null); begin(e.detail.view); });
    document.addEventListener('click', e => {
      if (e.target.closest('[data-ui-retry]')) retry();
      if (e.target.closest('[data-ui-cancel]') && cycle && !cycle.done) {
        cycle.cancelled = true;
        cycle.ctl?.abort(new DOMException('Laden abgebrochen.', 'AbortError'));
        if (typeof cancelLoad === 'function') cancelLoad();
      }
    });
    window.addEventListener('offline', goOffline);
    window.addEventListener('online', () => { if (offlineSince) retry(); });
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') checkStale(); });
    setInterval(checkStale, 60 * 1000);
  }

  // Für Tests und Werkzeuge: Zustand der aktuellen Ansicht, Alter erzwingen
  window.uiStates = {
    get shown() { return {...shown}; },
    get busy() { return !!(cycle && !cycle.done); },
    loadedAt,
    ageView(view, ms) { if (loadedAt[view]) loadedAt[view] -= ms; checkStale(); },
    retry,
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
