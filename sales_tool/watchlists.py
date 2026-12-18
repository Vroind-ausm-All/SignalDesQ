"""Listen (Watchlists) – U4, 2.0.0-dev102.

Eine Liste ist eine von Hand gepflegte Auswahl von Firmen, unabhängig von Filtern: „Messe März“, „Wiedervorlage Q2“,
„Mit Kollegin besprechen“. Gespeicherte Ansichten der Firmenliste (focus.py) bleiben Filter; Listen halten Firmen fest.

- Persönlich oder geteilt: Ohne Anmeldung (Einzelplatz) gehört jede Liste dem einen Nutzer. Mit Anmeldung sieht jeder seine
  eigenen Listen und die geteilten Listen der Organisation; teilen und eine geteilte Liste ändern darf, wer angemeldet ist –
  wie bei geteilten Ansichten. Fremde persönliche Listen sind nicht sichtbar, auch nicht über ihre Nummer.
- Über Ansichten hinweg: Firmen kommen aus der Firmenliste (Schnellansicht), der Akte, dem Contact Explorer, dem Vergleich und
  der Karte in eine Liste; die Liste zeigt Phase, Kontakterlaubnis, Sperre, nächsten Schritt und das jüngste Kaufsignal.
- Eine Liste ändert keine Firmendaten, legt keine Aufgabe an und setzt keine Kontakterlaubnis. Eine gesperrte Firma darf auf
  einer Liste stehen (man will sie z. B. bewusst beobachten), die Sperre steht in jeder Zeile.
- Löschen einer Firma entfernt sie aus allen Listen (ON DELETE CASCADE); das Zusammenführen zweier Firmen übernimmt die
  Einträge (duplicates.merge_leads).
"""
from __future__ import annotations

import re

MAX_LISTS = 50
MAX_ITEMS = 500
MAX_NAME = 80
MAX_NOTE = 300


def init_watchlists(conn):
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS watchlists (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, owner TEXT NOT NULL DEFAULT '', shared INTEGER NOT NULL DEFAULT 0,
        note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now'))
      );
      CREATE TABLE IF NOT EXISTS watchlist_items (
        list_id INTEGER NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
        lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
        note TEXT NOT NULL DEFAULT '', added_by TEXT NOT NULL DEFAULT '', added_at TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (list_id, lead_id)
      );
      CREATE INDEX IF NOT EXISTS idx_watchlist_items_lead ON watchlist_items(lead_id);
    ''')


def _text(value, limit, what):
    if value is None:
        return ''
    if not isinstance(value, str):
        raise ValueError(f'{what}: Text erwartet.')
    s = re.sub(r'\s+', ' ', value).strip()
    if len(s) > limit:
        raise ValueError(f'{what}: höchstens {limit} Zeichen.')
    return s


def _visible(row, who):
    return bool(row) and (row['shared'] or row['owner'] == who)


def _get(conn, list_id, who, write=False):
    row = conn.execute('SELECT * FROM watchlists WHERE id=?', (int(list_id),)).fetchone()
    if not _visible(row, who):
        raise LookupError('Liste nicht gefunden.')
    if write and row['shared'] and not who:
        raise PermissionError('Geteilte Listen ändern nur angemeldete Nutzer.')
    return row


def _summary(conn, row, who):
    n = conn.execute('SELECT COUNT(*) FROM watchlist_items WHERE list_id=?', (row['id'],)).fetchone()[0]
    return {'id': row['id'], 'name': row['name'], 'note': row['note'], 'shared': bool(row['shared']), 'mine': row['owner'] == who,
            'count': n, 'updated_at': row['updated_at']}


def lists(conn, who='', lead_id=None):
    """Sichtbare Listen; mit lead_id zusätzlich, ob die Firma darauf steht (für „Zur Liste“)."""
    rows = conn.execute('SELECT * FROM watchlists WHERE owner=? OR shared=1 ORDER BY shared, lower(name), id', (who,)).fetchall()
    out = [_summary(conn, r, who) for r in rows]
    if lead_id is not None:
        on = {r[0] for r in conn.execute('SELECT list_id FROM watchlist_items WHERE lead_id=?', (int(lead_id),))}
        for item in out:
            item['contains'] = item['id'] in on
    return {'lists': out, 'personal': bool(who), 'max_lists': MAX_LISTS, 'max_items': MAX_ITEMS}


def create(conn, who, data):
    if not isinstance(data, dict) or set(data) - {'name', 'note', 'shared'}:
        raise ValueError('Erwartet: name, optional note und shared.')
    name = _text(data.get('name'), MAX_NAME, 'Name')
    if not name:
        raise ValueError('Bitte einen Namen für die Liste angeben.')
    shared = bool(data.get('shared'))
    if shared and not who:
        raise ValueError('Geteilte Listen gibt es nur mit Anmeldung (Team-Betrieb).')
    if conn.execute('SELECT COUNT(*) FROM watchlists WHERE owner=? OR shared=1', (who,)).fetchone()[0] >= MAX_LISTS:
        raise ValueError(f'Höchstens {MAX_LISTS} Listen.')
    if conn.execute('SELECT 1 FROM watchlists WHERE (owner=? OR shared=1) AND lower(name)=lower(?)', (who, name)).fetchone():
        raise ValueError(f'Eine Liste „{name}“ gibt es schon.')
    cur = conn.execute('INSERT INTO watchlists(name, owner, shared, note) VALUES (?,?,?,?)',
                       (name, '' if shared else who, int(shared), _text(data.get('note'), MAX_NOTE, 'Notiz')))
    conn.commit()
    return view(conn, cur.lastrowid, who)


def update(conn, list_id, who, data):
    if not isinstance(data, dict) or not data or set(data) - {'name', 'note', 'shared'}:
        raise ValueError('Erlaubt: name, note, shared.')
    row = _get(conn, list_id, who, write=True)
    sets = {}
    if 'name' in data:
        name = _text(data['name'], MAX_NAME, 'Name')
        if not name:
            raise ValueError('Der Name darf nicht leer sein.')
        if conn.execute('SELECT 1 FROM watchlists WHERE (owner=? OR shared=1) AND lower(name)=lower(?) AND id<>?', (who, name, row['id'])).fetchone():
            raise ValueError(f'Eine Liste „{name}“ gibt es schon.')
        sets['name'] = name
    if 'note' in data:
        sets['note'] = _text(data['note'], MAX_NOTE, 'Notiz')
    if 'shared' in data:
        shared = bool(data['shared'])
        if shared != bool(row['shared']):
            if not who:
                raise ValueError('Geteilte Listen gibt es nur mit Anmeldung (Team-Betrieb).')
            if not shared and row['owner'] == '' and row['shared']:
                sets['owner'] = who  # Teilen beenden: Die Liste gehört dann der Person, die es beendet
            sets['shared'] = int(shared)
            if shared:
                sets['owner'] = ''
    if sets:
        conn.execute(f"UPDATE watchlists SET {', '.join(k + '=?' for k in sets)}, updated_at=datetime('now') WHERE id=?",
                     (*sets.values(), row['id']))
        conn.commit()
    return view(conn, row['id'], who)


def delete(conn, list_id, who):
    row = _get(conn, list_id, who, write=True)
    conn.execute('DELETE FROM watchlists WHERE id=?', (row['id'],))
    conn.commit()
    return {'deleted': row['id']}


def add(conn, list_id, who, data):
    if not isinstance(data, dict) or set(data) - {'lead_ids', 'note'}:
        raise ValueError('Erwartet: lead_ids und optional note.')
    row = _get(conn, list_id, who, write=True)
    ids = data.get('lead_ids')
    if not isinstance(ids, list) or not ids or len(ids) > MAX_ITEMS or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise ValueError(f'lead_ids: 1 bis {MAX_ITEMS} Firmennummern.')
    note = _text(data.get('note'), MAX_NOTE, 'Notiz')
    known = {r[0] for r in conn.execute(f'SELECT id FROM leads WHERE id IN ({",".join("?" * len(set(ids)))})', tuple(set(ids)))}
    missing = sorted(set(ids) - known)
    if missing:
        raise LookupError('Diese Firmen gibt es nicht (mehr): ' + ', '.join(map(str, missing[:10])))
    have = conn.execute('SELECT COUNT(*) FROM watchlist_items WHERE list_id=?', (row['id'],)).fetchone()[0]
    new = [i for i in dict.fromkeys(ids) if not conn.execute('SELECT 1 FROM watchlist_items WHERE list_id=? AND lead_id=?', (row['id'], i)).fetchone()]
    if have + len(new) > MAX_ITEMS:
        raise ValueError(f'Eine Liste hält höchstens {MAX_ITEMS} Firmen.')
    conn.executemany('INSERT INTO watchlist_items(list_id, lead_id, note, added_by) VALUES (?,?,?,?)', [(row['id'], i, note, who) for i in new])
    conn.execute("UPDATE watchlists SET updated_at=datetime('now') WHERE id=?", (row['id'],))
    conn.commit()
    out = view(conn, row['id'], who)
    out['added'] = len(new)
    return out


def remove(conn, list_id, who, lead_id):
    row = _get(conn, list_id, who, write=True)
    n = conn.execute('DELETE FROM watchlist_items WHERE list_id=? AND lead_id=?', (row['id'], int(lead_id))).rowcount
    if not n:
        raise LookupError('Diese Firma steht nicht auf der Liste.')
    conn.execute("UPDATE watchlists SET updated_at=datetime('now') WHERE id=?", (row['id'],))
    conn.commit()
    return view(conn, row['id'], who)


def view(conn, list_id, who=''):
    """Liste mit ihren Firmen – lesend; Sperre und Kontakterlaubnis getrennt angezeigt."""
    from .workday import contact_lock
    row = _get(conn, list_id, who)
    items = []
    for r in conn.execute('''SELECT l.*, i.lead_id, i.note AS list_note, i.added_at FROM watchlist_items i JOIN leads l ON l.id=i.lead_id
                             WHERE i.list_id=? ORDER BY lower(l.company), l.id''', (row['id'],)):
        sig = conn.execute("""SELECT title, COALESCE(NULLIF(published_at,''), found_at) AS at FROM buying_signals
                              WHERE lead_id=? AND status<>'verworfen' AND suppressed=0 ORDER BY at DESC, id DESC LIMIT 1""", (r['lead_id'],)).fetchone()
        items.append({'lead_id': r['lead_id'], 'company': r['company'], 'city': r['city'] or r['location'] or '', 'stage': r['stage'],
                      'permission': r['permission'], 'locked': contact_lock(conn, r) or '', 'next_step': r['next_step'] or '',
                      'next_date': r['next_date'] or '', 'note': r['list_note'],
                      'added_at': r['added_at'], 'signal': {'title': sig['title'], 'at': sig['at']} if sig else None})
    return {**_summary(conn, row, who), 'items': items}


def route_watchlists(h, conn, method, route):
    from .prefs import owner
    if not route.startswith('/api/listen'):
        return False
    who = owner(h)
    if route == '/api/listen':
        if method == 'GET':
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(h.path).query)
            lead = (q.get('firma') or [''])[0]
            h._send(200, lists(conn, who, int(lead) if lead.isdigit() else None))
        elif method == 'POST':
            h._send(201, create(conn, who, h._body(max_len=4096)))
        else:
            return False
        return True
    m = re.fullmatch(r'/api/listen/(\d+)', route)
    if m:
        lid = int(m.group(1))
        if method == 'GET':
            h._send(200, view(conn, lid, who))
        elif method in ('PUT', 'PATCH'):
            h._send(200, update(conn, lid, who, h._body(max_len=4096)))
        elif method == 'DELETE':
            h._send(200, delete(conn, lid, who))
        else:
            return False
        return True
    m = re.fullmatch(r'/api/listen/(\d+)/firmen', route)
    if m and method == 'POST':
        h._send(200, add(conn, int(m.group(1)), who, h._body(max_len=16384)))
        return True
    m = re.fullmatch(r'/api/listen/(\d+)/firmen/(\d+)', route)
    if m and method == 'DELETE':
        h._send(200, remove(conn, int(m.group(1)), who, int(m.group(2))))
        return True
    return False
