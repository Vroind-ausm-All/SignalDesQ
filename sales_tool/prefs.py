"""2.0.0-dev86 (AP17, U5): Ansichtszustand je Konto.

Mit Login (Team- oder Mehrmandantenbetrieb) gilt jede Einstellung für das angemeldete Konto: Darstellung (Theme, Hell/Dunkel,
Dichte), Spalten, Sortierung, Seitengröße und Filterleiste der Listen sowie die eigenen Ansichten der Firmenliste. Gespeichert
wird in der Datenbank der Organisation (Mandantentrennung bleibt), unter einem Schlüssel mit der Kontonummer. Ohne Login gibt es
nur einen Nutzer – dann gilt wie bisher der Wert der Installation.

Der Wert der Installation bleibt die Vorgabe für Konten ohne eigene Wahl; so geht beim Umstieg auf den Login nichts verloren.
Gespeichert wird nur der Zustand der Ansicht, nie Daten aus der Liste (keine Firmen, Namen oder Kennungen).
"""
from .quality import get_setting, put_setting

KEY = 'ui_prefs'
# Erlaubte Werte je Liste – alles andere wird abgelehnt, damit nur Ansichtszustand und keine Daten gespeichert werden
TABLES = {
    'leads': {'cols': ('last', 'signal', 'offer'),
              'sort': ('', 'company', 'next', 'due', 'stage', 'fit', 'last', 'signal', 'offer'),
              'size': (50, 100, 250)},
    'contacts': {'cols': (),
                 'sort': ('', 'name', 'company', 'role', 'status', 'updated', 'expires'),
                 'size': (50, 100, 250)},
}


def owner(h):
    """Konto der Anfrage als Schlüsselteil ('' ohne Login)."""
    user = getattr(h, 'user', None)
    return f"user:{user['id']}" if user else ''


def scoped(base, who):
    return f'{base}@{who}' if who else base


def _clean_table(name, raw):
    spec = TABLES[name]
    if not isinstance(raw, dict) or set(raw) - {'cols', 'sort', 'dir', 'size', 'facets_open'}:
        raise ValueError(f'Ungültiger Ansichtszustand für „{name}“.')
    out = {}
    if 'cols' in raw:
        cols = raw['cols']
        if not isinstance(cols, list) or any(c not in spec['cols'] for c in cols):
            raise ValueError('Unbekannte Spalte.')
        out['cols'] = sorted(set(cols), key=spec['cols'].index)
    if 'sort' in raw:
        if raw['sort'] not in spec['sort']:
            raise ValueError('Unbekannte Sortierung.')
        out['sort'] = raw['sort']
    if 'dir' in raw:
        if raw['dir'] not in ('asc', 'desc'):
            raise ValueError('Sortierrichtung: asc oder desc.')
        out['dir'] = raw['dir']
    if 'size' in raw:
        if raw['size'] not in spec['size']:
            raise ValueError('Unbekannte Seitengröße.')
        out['size'] = raw['size']
    if 'facets_open' in raw:
        if not isinstance(raw['facets_open'], bool):
            raise ValueError('Filterleiste: ja oder nein.')
        out['facets_open'] = raw['facets_open']
    return out


def load(conn, who):
    stored = get_setting(conn, scoped(KEY, who), None)
    if not isinstance(stored, dict) and who:  # Konto ohne eigene Wahl: Vorgabe der Installation
        stored = get_setting(conn, KEY, {})
    stored = stored if isinstance(stored, dict) else {}
    out = {}
    for name in TABLES:
        try:
            out[name] = _clean_table(name, stored.get(name, {}))
        except ValueError:  # alter oder fremder Wert: still auf die Vorgabe zurück
            out[name] = {}
    return out


def save(conn, who, data):
    if not isinstance(data, dict) or not data or set(data) - set(TABLES):
        raise ValueError('Unbekannte Liste im Ansichtszustand.')
    current = load(conn, who)
    for name, raw in data.items():
        current[name] = {**current.get(name, {}), **_clean_table(name, raw)}
    put_setting(conn, scoped(KEY, who), current)
    conn.commit()
    return current


def route(h, conn, method, path):
    if path != '/api/ui/prefs':
        return False
    who = owner(h)
    if method == 'GET':
        h._send(200, {'prefs': load(conn, who), 'personal': bool(who)})
        return True
    if method in ('PUT', 'POST'):
        h._send(200, {'prefs': save(conn, who, h._body(max_len=4096)), 'personal': bool(who)})
        return True
    return False
