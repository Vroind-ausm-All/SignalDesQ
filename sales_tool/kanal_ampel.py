"""Kanal-Ampel und Datenschutzhinweis nach Art. 14 DSGVO im ersten Brief (AP10, 2.0.0-dev79).

- **Kanal-Ampel je Firma und Person** aus dem vorhandenen Kontaktstatus (``leads.permission`` mit Nachweis) und den
  Einschränkungen der Person (``decision_contacts.contact_restrictions``): Brief grün (Werbung per Post an Firmen ist ohne
  Widerspruch zulässig), Telefon gelb (nur mit dokumentierter mutmaßlicher Einwilligung, § 7 Abs. 2 Nr. 1 UWG), E-Mail rot
  ohne dokumentierte Einwilligung (§ 7 Abs. 2 Nr. 2, Abs. 3 UWG). Die Regeln entsprechen ``sales_integration.review_permission``.
- **Eine Sperre schlägt jede Ampel:** Sperre der Firma (``workday.contact_lock``: Widerspruch, Phase „gesperrt“, Sperrliste),
  Widerspruch der Person oder ihre E-Mail bzw. ihr Name auf der Sperrliste machen jeden Kanal rot und „gesperrt“ – unabhängig
  von einer Einwilligung. Die Ampel ist eine Anzeige: sie setzt nie ``permission``, ändert keine Phase und versendet nichts.
- **Art.-14-Hinweis im ersten Brief:** Der erste Briefentwurf an eine Firma bzw. Person (je Firma und Person einmal) bekommt den
  Hinweis mit konkreter Quelle (Fundstelle und Abrufdatum aus den Belegen), Zweck, Rechtsgrundlage, Speicherdauer,
  Widerspruchsrecht und Verantwortlichem (eigene Firmendaten aus den Einstellungen). Folgebriefe bekommen ihn nicht noch einmal.
  Fehlt etwas, steht [FEHLT: …] im Text. Der Wortlaut ist vorläufig, bis die Rechtsprüfung (Entscheidung E8) vorliegt.
- **Kein Versand:** Briefentwürfe sind Text zum Ausdrucken; sie gehen auch nicht per IMAP in den Entwürfe-Ordner.
"""
from __future__ import annotations

import datetime as dt
import json
import re

from .company_data import RETENTION_DAYS_PERSON, check_suppressed

DRAFT_TYPE = 'brief'
ART14_MARKER = 'Hinweis nach Art. 14 DSGVO'
# Vorläufig bis zur Rechtsprüfung (Entscheidung E8, Plan R7.3). Erst danach darf dieser Vermerk entfallen.
ART14_VORLAEUFIG = 'Wortlaut vorläufig – die rechtliche Prüfung steht aus (Entscheidung E8). Vor dem Versand selbst prüfen.'
ART14_TEXT = (
    ART14_MARKER + ': {daten} haben wir {quelle} entnommen. '
    'Zweck: Anbahnung einer möglichen Geschäftsbeziehung mit Ihrem Unternehmen; wir verwenden die Angaben für dieses Schreiben '
    'und um unseren Kontakt zu dokumentieren. Rechtsgrundlage: Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an der '
    'Geschäftsanbahnung). Verantwortlich: {verantwortlich}. {speicherung} '
    'Sie können der Verarbeitung jederzeit widersprechen (Art. 21 DSGVO); eine kurze Nachricht an die genannte Anschrift genügt, '
    'dann sprechen wir Sie nicht mehr an. Außerdem haben Sie das Recht auf Auskunft, Berichtigung und Löschung sowie ein '
    'Beschwerderecht bei einer Datenschutzaufsichtsbehörde.')
COLORS = {'gruen': 'zulässig', 'gelb': 'nur mit dokumentiertem Grund', 'rot': 'nicht zulässig'}
NOTICE = ('Einschätzung aus dem dokumentierten Kontaktstatus – keine Rechtsberatung und keine Erlaubnis. Gefunden heißt nicht '
          'erlaubt; vor jedem Kontakt selbst prüfen. Regeln und Wortlaut vorläufig bis zur Rechtsprüfung (E8).')


def _de(ts):
    try:
        return dt.date.fromisoformat(str(ts or '')[:10]).strftime('%d.%m.%Y')
    except ValueError:
        return ''


def _restrictions(contact):
    r = set(json.loads(contact['contact_restrictions'] or '[]')) if contact and 'contact_restrictions' in contact.keys() else set()
    if contact and 'do_not_call' in contact.keys() and contact['do_not_call']:
        r.add('kein_telefon')
    return r


def person_lock(conn, contact):
    """Grund, warum diese Person gar nicht angesprochen wird, oder ''."""
    if not contact:
        return ''
    if 'widerspruch' in _restrictions(contact):
        return 'Widerspruch der Person dokumentiert'
    mails = {contact[k] for k in ('business_email', 'business_channel') if k in contact.keys() and contact[k] and '@' in contact[k]}
    hits = [h for m in mails for h in check_suppressed(conn, email=m)] + check_suppressed(conn, name=contact['full_name'])
    if hits:
        return 'Person auf der Sperrliste (' + ', '.join(f"{h['kind']} „{h['display']}“" for h in hits[:2]) + ')'
    return ''


def _channel(key, label, color, reason, value='', blocked=False):
    return {'key': key, 'label': label, 'color': color, 'state': 'gesperrt' if blocked else COLORS[color], 'blocked': blocked,
            'reason': reason, 'value': value}


def channels(conn, lead, contact=None, lock=None):
    """Ampel für Brief, Telefon und E-Mail. lock: Sperrgrund der Firma (schon berechnet) oder None."""
    from .workday import contact_lock
    lock = contact_lock(conn, lead) if lock is None else lock
    plock = person_lock(conn, contact)
    address = ', '.join(x for x in (lead['street'], f"{lead['zip'] or ''} {lead['city'] or ''}".strip()) if x)
    phone = (contact['business_phone'] if contact else '') or ('' if contact else lead['business_phone'] or '')
    email = ((contact['business_email'] or '') if contact else lead['business_email'] or '')
    values = {'brief': address, 'telefon': phone, 'email': email}
    labels = {'brief': 'Brief', 'telefon': 'Telefon', 'email': 'E-Mail'}
    if lock or plock:  # Sperre schlägt jede Ampel – auch eine dokumentierte Einwilligung
        why = f'Kontaktsperre: Firma ist {lock}.' if lock else f'Kontaktsperre: {plock}.'
        return [_channel(k, labels[k], 'rot', why + ' Kein Kontakt auf diesem Weg.', values[k], True) for k in ('brief', 'telefon', 'email')]
    perm, evidence = lead['permission'], (lead['permission_evidence'] or '').strip()
    restr = _restrictions(contact)
    out = [_channel('brief', 'Brief', 'gruen', 'Werbung per Brief an Firmen ist zulässig, solange kein Widerspruch vorliegt. '
                    + ('Anschrift im Firmenprofil.' if lead['street'] and lead['zip'] else 'Anschrift fehlt noch im Firmenprofil.'), address)]
    if perm == 'opt_in' and evidence:
        tel = ('gruen', f'Einwilligung dokumentiert: „{evidence[:120]}“. Umfang und Kanal vor dem Anruf prüfen.')
    elif perm == 'telefon_einzelfall' and evidence:
        tel = ('gelb', f'Mutmaßliche Einwilligung im Einzelfall dokumentiert: „{evidence[:120]}“. Vor dem Anruf konkret bewerten '
                       '(§ 7 Abs. 2 Nr. 1 UWG).')
    else:
        tel = ('gelb', 'Werbeanruf bei Firmen nur mit mutmaßlicher Einwilligung (§ 7 Abs. 2 Nr. 1 UWG). Den konkreten Grund im '
                       'Kontaktstatus dokumentieren – ohne Grund kein Anruf.')
    if perm == 'opt_in' and evidence:
        mail = ('gruen', f'Einwilligung dokumentiert: „{evidence[:120]}“. Umfang prüfen.')
    elif perm == 'bestandskunde_pruefen' and evidence:
        mail = ('gelb', f'Bestandskunden-Ausnahme dokumentiert: „{evidence[:120]}“. Voraussetzungen nach § 7 Abs. 3 UWG prüfen.')
    else:
        mail = ('rot', 'Werbliche E-Mail nur mit dokumentierter ausdrücklicher Einwilligung (§ 7 Abs. 2 Nr. 2 UWG). '
                       'Eine gefundene Adresse ist keine Einwilligung.')
    if 'kein_telefon' in restr or 'nur_post' in restr:
        tel = ('rot', 'Die Person möchte keine Anrufe.' if 'kein_telefon' in restr else 'Die Person ist nur per Brief erreichbar.')
    elif 'nur_ueber_zentrale' in restr and tel[0] != 'rot':
        tel = (tel[0], tel[1] + ' Nur über Zentrale bzw. Assistenz.')
    if 'keine_email' in restr or 'nur_post' in restr:
        mail = ('rot', 'Die Person möchte keine E-Mails.' if 'keine_email' in restr else 'Die Person ist nur per Brief erreichbar.')
    out.append(_channel('telefon', 'Telefon', tel[0], tel[1], phone))
    out.append(_channel('email', 'E-Mail', mail[0], mail[1], email))
    return out


def ampel(conn, lead, lock=None):
    """Ampel der Firma und je eingetragener Person (nur CRM-Kontakte, keine Kandidaten)."""
    from .workday import contact_lock
    lock = contact_lock(conn, lead) if lock is None else lock
    persons = []
    for c in conn.execute('SELECT * FROM decision_contacts WHERE lead_id=? ORDER BY id', (lead['id'],)):
        persons.append({'id': c['id'], 'name': c['full_name'], 'role': c['job_title'] or '', 'lock': person_lock(conn, c),
                        'channels': channels(conn, lead, c, lock)})
    return {'company': channels(conn, lead, None, lock), 'persons': persons, 'lock': lock, 'notice': NOTICE,
            'hinted': [k or 0 for k in _hinted(conn, lead['id'])]}  # Empfänger mit vollständigem Hinweis (0 = Firma)


# ---------------------------------------------------------------- Art.-14-Hinweis

def _complete_hint(body):
    return ART14_MARKER in body and '[FEHLT' not in body[body.index(ART14_MARKER):]


def _hinted(conn, lead_id):
    """Empfänger (contact_id, None = Firma), deren Brief schon einen vollständigen Art.-14-Hinweis enthält: {contact_id: draft_id}."""
    out = {}
    for r in conn.execute('SELECT id, contact_id, body FROM mail_drafts WHERE lead_id=? AND draft_type=? ORDER BY id', (lead_id, DRAFT_TYPE)):
        if _complete_hint(r['body']):
            out.setdefault(r['contact_id'], r['id'])
    return out


def _controller(conn):
    from .accounting import get_settings
    s = get_settings(conn)
    place = f"{s.get('zip') or ''} {s.get('city') or ''}".strip()
    if not (s.get('company_name') and s.get('street') and place):
        return None
    return ', '.join(x for x in (s['company_name'], s['street'], place, s.get('email') or '') if x)


def _source(conn, lead, contact):
    """Konkrete Quelle mit Abrufdatum aus den Belegen; None, wenn keine belegte Quelle vorliegt."""
    if contact:
        p = conn.execute("SELECT source_url, collected_at FROM privacy_records WHERE contact_id=? AND source_url<>'' ORDER BY id LIMIT 1",
                         (contact['id'],)).fetchone()
        url, when = (p['source_url'], p['collected_at']) if p else (contact['source_url'] or '', contact['verification_date'] or contact['created_at'])
        if not url.startswith(('http://', 'https://')):
            return None
        return f'der Website Ihres Unternehmens ({url}, abgerufen am {_de(when)})' if _de(when) else f'der Website Ihres Unternehmens ({url})'
    from .akte_belege import field_evidence
    fields = {f['field']: f for f in field_evidence(conn, lead)}
    for key in ('legal_name', 'street', 'city', 'register_number'):
        ev = (fields.get(key) or {}).get('evidence')
        if ev and ev['complete'] and (ev['url'] or ev['document']):
            where = f"{ev['url']}" if ev['url'] else f"Registerdokument „{ev['document']}“"
            what = 'dem Impressum Ihrer Website' if ev['url'] and 'impressum' in ev['source'].lower() else (
                'einem Registerdokument' if ev['document'] else 'der Website Ihres Unternehmens')
            return f'{what} ({where}, abgerufen am {_de(ev["found_at"])})'
    if lead['imprint_url'] and lead['imprint_checked_at']:
        return f"dem Impressum Ihrer Website ({lead['imprint_url']}, abgerufen am {_de(lead['imprint_checked_at'])})"
    p = conn.execute("SELECT source_url, collected_at FROM privacy_records WHERE lead_id=? AND kind='einzelunternehmen' AND source_url<>''",
                     (lead['id'],)).fetchone()
    if p and p['source_url'].startswith(('http://', 'https://')):
        return f"öffentlich zugänglichen Betriebsangaben ({p['source_url']}, abgerufen am {_de(p['collected_at'])})"
    return None


def art14_hint(conn, lead, contact=None):
    """Hinweistext für den ersten Brief und die Liste fehlender Angaben."""
    missing = []
    quelle = _source(conn, lead, contact)
    if not quelle:
        missing.append('Quelle der Daten')
    verantwortlich = _controller(conn)
    if not verantwortlich:
        missing.append('Verantwortlicher (Einstellungen → eigene Firmendaten)')
    rec = None
    if contact:
        rec = conn.execute('SELECT retention_until FROM privacy_records WHERE contact_id=? ORDER BY id LIMIT 1', (contact['id'],)).fetchone()
    else:
        rec = conn.execute("SELECT retention_until FROM privacy_records WHERE lead_id=? AND kind='einzelunternehmen'", (lead['id'],)).fetchone()
    speicherung = (f"Wir speichern die Angaben höchstens bis {_de(rec['retention_until'])}, sofern daraus keine Geschäftsbeziehung entsteht."
                   if rec and _de(rec['retention_until']) else
                   f'Wir speichern die Angaben höchstens {RETENTION_DAYS_PERSON // 365} Jahre, sofern daraus keine Geschäftsbeziehung entsteht.')
    text = ART14_TEXT.format(daten='Ihren Namen und Ihre berufliche Funktion' if contact else 'Name und Anschrift Ihres Unternehmens',
                             quelle=quelle or '[FEHLT: Quelle der Daten]',
                             verantwortlich=verantwortlich or '[FEHLT: Verantwortlicher]', speicherung=speicherung)
    return {'text': text, 'missing': missing, 'complete': not missing, 'provisional': ART14_VORLAEUFIG}


# ---------------------------------------------------------------- Briefentwurf

def create_letter(conn, lead_id, data):
    """Briefentwurf an die Firma oder eine eingetragene Person. Der erste Brief je Firma/Person enthält den Art.-14-Hinweis."""
    if not isinstance(data, dict) or set(data) - {'contact_id', 'subject', 'basis'}:
        raise ValueError('Briefentwurf: contact_id, subject, basis.')
    from .messages import values
    from .workday import ContactLocked, _lead, assert_contact_allowed
    lead = _lead(conn, lead_id)
    assert_contact_allowed(conn, lead, 'Briefentwurf anlegen')
    cid = data.get('contact_id')
    if cid in ('', None):
        cid, contact = None, None
    else:
        if type(cid) is not int:
            raise ValueError('contact_id: Zahl.')
        contact = conn.execute('SELECT * FROM decision_contacts WHERE id=? AND lead_id=?', (cid, lead['id'])).fetchone()
        if not contact:
            raise ValueError('Die Person gehört nicht zu dieser Firma.')
        plock = person_lock(conn, contact)
        if plock:
            raise ContactLocked(f'Kontaktsperre: {plock} – Briefentwurf nicht möglich.')
    subject = str(data.get('subject') or '').strip()[:200] or '[Betreff eintragen]'
    basis = str(data.get('basis') or '').strip()[:500] or 'Brief (Werbung per Post, kein Widerspruch dokumentiert)'
    vals = values(conn, lead, None, cid, channel='brief')
    missing = []
    addr = [lead['legal_name'] or lead['company']]
    if contact:
        addr.append(f"z. Hd. {contact['full_name']}")
    if lead['street'] and lead['zip'] and lead['city']:
        addr += [lead['street'], f"{lead['zip']} {lead['city']}"]
    else:
        addr.append('[FEHLT: Anschrift]')
        missing.append('Anschrift')
    sign = [v for v in (vals['mein_name'][0], vals['meine_firma'][0]) if v]
    if not sign:
        missing.append('Dein Name (Stammdaten)')
    first = cid not in _hinted(conn, lead['id'])  # bis ein vollständiger Hinweis vorliegt, kommt er in jeden Brief
    hint = art14_hint(conn, lead, contact) if first else None
    salutation = vals['anrede'][0] if contact else 'Sehr geehrte Damen und Herren,'
    body = '\n'.join(addr) + f"\n\n{subject}\n\n{salutation}\n\n[Anlass und Text eintragen]\n\nFreundliche Grüße\n" \
        + ('\n'.join(sign) if sign else '[FEHLT: Dein Name]')
    if hint:
        body += '\n\n' + hint['text']
        missing += [m for m in hint['missing'] if m not in missing]
    cur = conn.execute('INSERT INTO mail_drafts(lead_id,draft_type,subject,body,contact_basis,missing_json,contact_id) VALUES (?,?,?,?,?,?,?)',
                       (lead['id'], DRAFT_TYPE, subject, body, basis, json.dumps(missing, ensure_ascii=False), cid))
    conn.commit()
    return {'id': cur.lastrowid, 'subject': subject, 'body': body, 'missing': missing, 'complete': not missing,
            'first_letter': first, 'art14': bool(hint), 'art14_complete': bool(hint and hint['complete']),
            'provisional': ART14_VORLAEUFIG if hint else '',
            'notice': 'Briefentwurf, nicht versendet – ausdrucken und selbst per Post senden.'
                      + (' Erster Brief: mit Hinweis nach Art. 14 DSGVO.' if hint else
                         ' Folgebrief: der vollständige Art.-14-Hinweis stand schon in einem früheren Brief an diesen Empfänger.')}


# ---------------------------------------------------------------- Kennzahl

def first_contact_rate(conn):
    """Anteil Erstkontakte mit vollständigem Art.-14-Hinweis. Erstkontakt = erster schriftlicher Entwurf (Brief oder E-Mail)
    je Firma und Person. Gezählt werden Entwürfe – ob versendet wurde, weiß SignalDesk nicht."""
    first = {}
    for r in conn.execute('SELECT id, lead_id, contact_id, draft_type, body FROM mail_drafts ORDER BY id'):
        first.setdefault((r['lead_id'], r['contact_id']), r)
    n = len(first)
    complete = partial = 0
    for r in first.values():
        if _complete_hint(r['body']):
            complete += 1
        elif ART14_MARKER in r['body']:
            partial += 1
    return {'first_contacts': n, 'with_hint': complete, 'hint_incomplete': partial, 'without_hint': n - complete - partial,
            'pct': round(100 * complete / n) if n else None,
            'notice': 'Erstkontakt = erster Brief- oder E-Mail-Entwurf je Firma bzw. Person. Gezählt wird der vollständige Hinweis '
                      '(Quelle und Verantwortlicher eingetragen); ob versendet wurde, weiß SignalDesk nicht. Wortlaut vorläufig (E8).'}


def route(h, conn, method, route_):
    m = re.fullmatch(r'/api/leads/(\d+)/briefentwurf', route_)
    if m and method == 'POST':
        h._send(201, create_letter(conn, int(m.group(1)), h._body()))
        return True
    if route_ == '/api/datenschutz/erstkontakte' and method == 'GET':
        h._send(200, first_contact_rate(conn))
        return True
    return False
