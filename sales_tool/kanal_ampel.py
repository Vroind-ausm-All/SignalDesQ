"""Kanal-Ampel und Datenschutzhinweis nach Art. 14 DSGVO im ersten Brief (AP10, 2.0.0-dev79).

- **Kanal-Ampel je Firma und Person** aus dem vorhandenen Kontaktstatus (``leads.permission`` mit Nachweis) und den
  Einschränkungen der Person (``decision_contacts.contact_restrictions``): Brief grün (Werbung per Post an Firmen ist ohne
  Widerspruch zulässig), Telefon gelb (nur mit dokumentierter mutmaßlicher Einwilligung, § 7 Abs. 2 Nr. 1 UWG), E-Mail rot
  ohne dokumentierte Einwilligung (§ 7 Abs. 2 Nr. 2, Abs. 3 UWG).
- **Telefon ist eine Empfehlung** (E8, Eigentümer 27.12.2026): Bei natürlichen Personen, Personengesellschaften und ungeklärter
  Rechtsform rät die Ampel ohne ausdrückliche Einwilligung vom Werbeanruf ab (§ 7 Abs. 2 Nr. 1 UWG, EuGH C-528/25). Sie sperrt
  nichts; ``sales_integration.review_permission`` verlangt unverändert einen dokumentierten Grund und zeigt die Empfehlung mit an.
- **Eine Sperre schlägt jede Ampel:** Sperre der Firma (``workday.contact_lock``: Widerspruch, Phase „gesperrt“, Sperrliste),
  Widerspruch der Person oder ihre E-Mail bzw. ihr Name auf der Sperrliste machen jeden Kanal rot und „gesperrt“ – unabhängig
  von einer Einwilligung. Die Ampel ist eine Anzeige: sie setzt nie ``permission``, ändert keine Phase und versendet nichts.
- **Art.-14-Hinweis im ersten Brief:** Jeder Briefentwurf bis zur bestätigten Postaufgabe mit Hinweis oder dokumentierten Information bekommt den
  Hinweis mit konkreter Quelle (Fundstelle und Abrufdatum aus den Belegen), Zweck, Rechtsgrundlage, Speicherdauer,
  Widerspruchsrecht und Verantwortlichem (eigene Firmendaten aus den Einstellungen). Die Bestätigung gilt für den jeweiligen Empfänger.
  Fehlt etwas, steht [FEHLT: …] im Text. Den Wortlaut hat der Eigentümer am 17.12.2026 freigegeben (E8); die schriftliche
  Rechtsfreigabe (R7.3) steht aus.
- **Kein Versand:** Briefentwürfe sind Text zum Ausdrucken; sie gehen auch nicht per IMAP in den Entwürfe-Ordner.
"""
from __future__ import annotations

import datetime as dt
import json
import re

from . import legal_forms
from .company_data import ART14_RIGHTS, RETENTION_DAYS_PERSON, check_suppressed

DRAFT_TYPE = 'brief'
ART14_MARKER = 'Hinweis nach Art. 14 DSGVO'
# Wortlaut vom Eigentümer freigegeben (E8, 17.12.2026). Der Vermerk entfällt erst mit der schriftlichen Rechtsfreigabe (R7.3).
ART14_VORLAEUFIG = ('Wortlaut vom Eigentümer freigegeben (17.12.2026); die schriftliche Rechtsfreigabe steht aus (R7.3). '
                    'Vor dem Versand selbst prüfen.')
ART14_TEXT = (
    ART14_MARKER + ': {daten} haben wir {quelle} entnommen. '
    'Zweck: Anbahnung einer möglichen Geschäftsbeziehung mit Ihrem Unternehmen; wir verwenden die Angaben für dieses Schreiben '
    'und um unseren Kontakt zu dokumentieren. Rechtsgrundlage: Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an der '
    'Geschäftsanbahnung). Verantwortlich: {verantwortlich}. {speicherung} '
    + ART14_RIGHTS)
COLORS = {'gruen': 'zulässig', 'gelb': 'nur mit dokumentiertem Grund', 'rot': 'nicht zulässig'}
NOTICE = ('Empfehlung nach deutschem Recht (Stand 27.12.2026) aus dem dokumentierten Kontaktstatus – keine Rechtsberatung und keine '
          'Erlaubnis. Du entscheidest und prüfst vor jedem Kontakt selbst; gefunden heißt nicht erlaubt. Die schriftliche '
          'Rechtsfreigabe steht aus (R7.3).')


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


PHONE_LAW = '§ 7 Abs. 2 Nr. 1 UWG, EuGH C-528/25 vom 19.11.2026'
_PHONE_WHY = {
    legal_forms.NATUERLICH: 'Bei Selbstständigen und Einzelunternehmen genügt eine vermutete Einwilligung nicht',
    legal_forms.PERSONENGESELLSCHAFT: 'Ob bei GbR, OHG, KG oder PartG eine vermutete Einwilligung genügt, ist nicht abschließend geklärt',
    legal_forms.UNGEKLAERT: 'Die Rechtsform ist nicht bekannt; bei Selbstständigen genügt eine vermutete Einwilligung nicht',
}


def phone_advice(lead):
    """Grund, warum vom Werbeanruf ohne ausdrückliche Einwilligung abgeraten wird, oder ''. Nur Empfehlung, keine Sperre."""
    if lead['permission'] == 'opt_in' and (lead['permission_evidence'] or '').strip():
        return ''
    why = _PHONE_WHY.get(legal_forms.holder_kind(lead['legal_form'], lead['legal_name'], lead['company']))
    return f'{why} ({PHONE_LAW}).' if why else ''


def _channel(key, label, color, reason, value='', blocked=False, state=''):
    return {'key': key, 'label': label, 'color': color, 'state': 'gesperrt' if blocked else state or COLORS[color], 'blocked': blocked,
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
    advice, tel_state = phone_advice(lead), ''
    if perm == 'opt_in' and evidence:
        tel = ('gruen', f'Einwilligung dokumentiert: „{evidence[:120]}“. Umfang und Kanal vor dem Anruf prüfen.')
    elif advice:
        tel_state = 'nicht empfohlen'
        tel = ('rot', f'Empfehlung: ohne ausdrückliche Einwilligung nicht zu Werbezwecken anrufen. {advice} Besser zuerst ein Brief.'
               + (f' Dokumentierter Einzelfall: „{evidence[:120]}“.' if perm == 'telefon_einzelfall' and evidence else ''))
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
        tel_state = ''
        tel = ('rot', 'Die Person möchte keine Anrufe.' if 'kein_telefon' in restr else 'Die Person ist nur per Brief erreichbar.')
    elif 'nur_ueber_zentrale' in restr and tel[0] != 'rot':
        tel = (tel[0], tel[1] + ' Nur über Zentrale bzw. Assistenz.')
    if 'keine_email' in restr or 'nur_post' in restr:
        mail = ('rot', 'Die Person möchte keine E-Mails.' if 'keine_email' in restr else 'Die Person ist nur per Brief erreichbar.')
    out.append(_channel('telefon', 'Telefon', tel[0], tel[1], phone, state=tel_state))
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
    pending = conn.execute("""SELECT d.id, d.subject, d.created_at, p.full_name AS recipient FROM mail_drafts d
        LEFT JOIN decision_contacts p ON p.id=d.contact_id AND p.lead_id=d.lead_id
        WHERE d.lead_id=? AND d.draft_type='brief' AND d.post_recorded_at='' ORDER BY d.id DESC""", (lead['id'],))
    return {'company': channels(conn, lead, None, lock), 'persons': persons, 'lock': lock, 'notice': NOTICE,
            'pending_letters': [dict(row) for row in pending],
            'hinted': [k or 0 for k in _hinted(conn, lead['id'])]}  # Empfänger mit vollständigem Hinweis (0 = Firma)


# ---------------------------------------------------------------- Art.-14-Hinweis

def _complete_hint(body):
    return ART14_MARKER in body and '[FEHLT' not in body[body.index(ART14_MARKER):]


def _hinted(conn, lead_id):
    """Empfänger mit bestätigter Postaufgabe samt Hinweis oder ausdrücklich dokumentierter Information."""
    rows = conn.execute("""SELECT contact_id FROM mail_drafts
        WHERE lead_id=? AND draft_type='brief' AND post_recorded_at<>'' AND posted_hint='vollstaendig'
        UNION SELECT contact_id FROM privacy_records WHERE lead_id=? AND art14_informed_at<>''
        AND (contact_id IS NOT NULL OR kind='einzelunternehmen')""", (lead_id, lead_id))
    return {r['contact_id'] for r in rows}


def _controller(conn):
    from .accounting import get_settings
    s = get_settings(conn)
    place = f"{s.get('zip') or ''} {s.get('city') or ''}".strip()
    if not all(s.get(k) for k in ('company_name', 'street', 'zip', 'city')):
        return None
    return ', '.join(x for x in (s['company_name'], s['street'], place, s.get('email') or '') if x)


def _source(conn, lead, contact):
    """Konkrete Quelle mit Abrufdatum aus den Belegen; None, wenn keine belegte Quelle vorliegt."""
    if contact:
        p = conn.execute("SELECT source_url, collected_at FROM privacy_records WHERE contact_id=? AND source_url<>'' ORDER BY id LIMIT 1",
                         (contact['id'],)).fetchone()
        url, when = (p['source_url'], p['collected_at']) if p else (contact['source_url'] or '', contact['verification_date'] or contact['created_at'])
        if not url.startswith(('http://', 'https://')) or not _de(when):
            return None
        return f'der dokumentierten Quelle ({url}, abgerufen am {_de(when)})'
    from .akte_belege import field_evidence
    fields = {f['field']: f for f in field_evidence(conn, lead)}
    for key in ('legal_name', 'street', 'city', 'register_number'):
        ev = (fields.get(key) or {}).get('evidence')
        if ev and ev['complete'] and (ev['url'] or ev['document']):
            where = f"{ev['url']}" if ev['url'] else f"Registerdokument „{ev['document']}“"
            what = 'dem Impressum Ihrer Website' if ev['url'] and 'impressum' in ev['source'].lower() else (
                'einem Registerdokument' if ev['document'] else f'der Quelle „{ev["source"]}“')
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
                         ' Eine frühere Information dieses Empfängers ist dokumentiert.')}


# ---------------------------------------------------------------- Kennzahl

def posted_letter(conn, lead_id, draft_id, data):
    """Manuelle Bestätigung für genau diesen Brief. Ein Wiederholungsversuch bewahrt den ersten Eintrag."""
    from .workday import ContactLocked, _lead, assert_contact_allowed
    if not isinstance(data, dict) or set(data) != {'confirmed', 'included_hint'} or data['confirmed'] is not True or type(data['included_hint']) is not bool:
        raise ValueError('Postaufgabe und beigefügten Hinweis ausdrücklich bestätigen.')
    own_transaction = not conn.in_transaction
    if own_transaction:
        conn.execute('BEGIN IMMEDIATE')
    try:
        row = _letter_row(conn, lead_id, draft_id)
        if not row['post_recorded_at']:
            assert_contact_allowed(conn, _lead(conn, lead_id), 'Postaufgabe dokumentieren')
            if row['contact_id'] is not None:
                contact = conn.execute('SELECT * FROM decision_contacts WHERE id=? AND lead_id=?', (row['contact_id'], lead_id)).fetchone()
                if not contact or person_lock(conn, contact):
                    raise ContactLocked('Person gelöscht oder gesperrt.')
            if data['included_hint'] and ART14_MARKER not in row['body']:
                raise ValueError('Dieser Briefentwurf enthält keinen dokumentierten Hinweis.')
            hint = 'ohne'
            if data['included_hint']:
                hint = 'vollstaendig' if _complete_hint(row['body']) else 'unvollstaendig'
            when = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f')
            conn.execute('UPDATE mail_drafts SET post_recorded_at=?, posted_hint=? WHERE id=?', (when, hint, draft_id))
            if hint == 'vollstaendig':
                notice = row['body'].split(ART14_MARKER, 1)[1]
                conn.execute("""UPDATE privacy_records SET art14_informed_at=? WHERE lead_id=? AND contact_id IS ?
                             AND (contact_id IS NOT NULL OR kind='einzelunternehmen') AND art14_informed_at=''
                             AND source_url<>'' AND instr(?, source_url || ', abgerufen am ' || strftime('%d.%m.%Y', collected_at) || ')')>0
                             AND datetime(collected_at)<=datetime(?)""",
                             (when[:10], lead_id, row['contact_id'], notice, row['created_at']))
        result = letter_detail(conn, lead_id, draft_id)
        if own_transaction:
            conn.commit()
        return result
    except Exception:
        if own_transaction:
            conn.rollback()
        raise


def _letter_row(conn, lead_id, draft_id):
    row = conn.execute("SELECT * FROM mail_drafts WHERE lead_id=? AND id=? AND draft_type='brief'", (lead_id, draft_id)).fetchone()
    if not row:
        raise ValueError('Briefentwurf für diese Firma nicht gefunden.')
    return row


def letter_detail(conn, lead_id, draft_id):
    r = _letter_row(conn, lead_id, draft_id)
    hint = ART14_MARKER in r['body']
    return {'id': r['id'], 'subject': r['subject'], 'body': r['body'], 'missing': json.loads(r['missing_json']),
            'art14': hint, 'art14_complete': _complete_hint(r['body']), 'provisional': ART14_VORLAEUFIG if hint else '',
            'post_recorded_at': r['post_recorded_at'], 'posted_hint': r['posted_hint'],
            'notice': 'Postaufgabe manuell bestätigt.' if r['post_recorded_at'] else 'Briefentwurf zur manuellen Bearbeitung.'}


def first_contact_rate(conn):
    rows = conn.execute("""SELECT posted_hint, COUNT(*) AS n FROM (
        SELECT posted_hint, ROW_NUMBER() OVER (PARTITION BY lead_id, contact_id ORDER BY post_recorded_at, id) AS pos
        FROM mail_drafts WHERE draft_type='brief' AND post_recorded_at<>''
        ) WHERE pos=1 GROUP BY posted_hint""")
    counts = {r['posted_hint']: r['n'] for r in rows}
    n = sum(counts.values())
    complete, partial = counts.get('vollstaendig', 0), counts.get('unvollstaendig', 0)
    return {'first_contacts': n, 'with_hint': complete, 'hint_incomplete': partial, 'without_hint': n - complete - partial,
            'pct': round(100 * complete / n) if n else None,
            'notice': 'Je Firma bzw. Person zählt die erste manuell bestätigte Postaufgabe und der dafür dokumentierte Hinweis.'}


def route(h, conn, method, route_):
    m = re.fullmatch(r'/api/leads/(\d+)/briefentwurf/(\d+)(/postaufgabe)?', route_)
    if m:
        lead_id, draft_id = int(m[1]), int(m[2])
        if method == 'GET' and not m[3]:
            h._send(200, letter_detail(conn, lead_id, draft_id))
            return True
        if method == 'POST' and m[3]:
            h._send(200, posted_letter(conn, lead_id, draft_id, h._body()))
            return True
    m = re.fullmatch(r'/api/leads/(\d+)/briefentwurf', route_)
    if m and method == 'POST':
        h._send(201, create_letter(conn, int(m.group(1)), h._body()))
        return True
    if route_ == '/api/datenschutz/erstkontakte' and method == 'GET':
        h._send(200, first_contact_rate(conn))
        return True
    return False
