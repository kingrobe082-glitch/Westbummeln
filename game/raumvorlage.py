"""Raumeinstellungen am Konto merken und in neue eigene Räume übernehmen.

Was die Raumverwaltung unter „Raumeinstellungen“ ändert (AAO, eigene Stichworte, Stichworte, Fahrzeuge
und eigene Fahrzeuge, Funkkanäle,
Wetter, Rollen, Discord-Alarmkanal), speichert game/views.py nach jeder Änderung im Konto des
Raumbesitzers (accounts.User.raum_einstellungen). rooms.create_room übernimmt es in jeden neuen Raum
dieses Kontos. Der öffentliche Raum hat keinen Besitzer und speichert nichts.

Gespeichert wird nur, was vom Standard abweicht. Beim Übernehmen wird alles wie in engine._settings
geprüft; Ungültiges (z. B. ein Fahrzeug, das es nicht mehr gibt) fällt still weg.
"""
from game import aao, engine

KEYS = ('aao', 'stichworte_eigen', 'stichwort_faktor', 'channels', 'roles', 'weather', 'vehicles', 'fahrzeuge_eigen',
        'discord_alarm_webhook')


def _standard():
    return engine.new_room('-')


def exportieren(r):
    """Abweichungen vom Standard als JSON-taugliches dict."""
    std = _standard()
    daten = {}
    if r.get('aao'):
        daten['aao'] = dict(r['aao'])
    if r.get('stichworte_eigen'):
        daten['stichworte_eigen'] = {k: dict(d) for k, d in r['stichworte_eigen'].items()}
    if r.get('stichwort_faktor'):
        daten['stichwort_faktor'] = dict(r['stichwort_faktor'])
    for key in ('ki_leitstelle', 'ki_gf', 'ki_nach_spielern', 'notrufe_an'):
        if r.get(key, True) is False:
            daten[key] = False
    if r.get('einsatz_haeufigkeit', 1) != 1:
        daten['einsatz_haeufigkeit'] = r['einsatz_haeufigkeit']
    if r['channels'] != std['channels']:
        daten['channels'] = list(r['channels'])
    if r['roles'] != std['roles']:
        daten['roles'] = dict(r['roles'])
    if r.get('weather_mode') == 'manual':
        daten['weather'] = r['weather']
    fahrzeuge = {}
    for vid, v in r['vehicles'].items():
        base = std['vehicles'].get(vid)
        if base and (v['call'] != base['call'] or v.get('seats') != base.get('seats')):
            fahrzeuge[vid] = {'call': v['call'], 'seats': v.get('seats')}
    if fahrzeuge:
        daten['vehicles'] = fahrzeuge
    # Eigene Fahrzeuge mit dem aktuellen Rufnamen (in der Reihenfolge, in der sie angelegt wurden).
    eigene = [{**d, 'call': r['vehicles'][vid]['call']} for vid, d in (r.get('fahrzeuge_eigen') or {}).items()
              if vid in r['vehicles']]
    if eigene:
        daten['fahrzeuge_eigen'] = eigene
    if r.get('discord_alarm_webhook'):
        daten['discord_alarm_webhook'] = r['discord_alarm_webhook']
    return daten


def anwenden(r, daten):
    """Gespeicherte Einstellungen in den Raum übernehmen. Liefert True, wenn etwas übernommen wurde."""
    if not isinstance(daten, dict) or not daten:
        return False
    changed = False
    for stichwort, text in (daten.get('aao') or {}).items():
        if stichwort in aao.STICHWORTE:
            try:
                r.setdefault('aao', {})[stichwort] = aao.pruefe_regel(text)
                changed = True
            except ValueError:
                pass
    for key, werte in list((daten.get('stichworte_eigen') or {}).items())[:engine.EIGENE_STICHWORTE_MAX]:
        try:
            key, werte = engine.pruefe_eigenes_stichwort({**werte, 'stichwort': key}, r.get('stichworte_eigen', {}))
        except (ValueError, TypeError, AttributeError):
            continue
        r.setdefault('stichworte_eigen', {})[key] = werte
        changed = True
    erlaubt = {entry['key'] for entry in engine.ki_stichworte()}
    gespeichert = engine.rd_faktoren_umstellen(dict(daten.get('stichwort_faktor') or {}))
    faktoren = {k: f for k, f in gespeichert.items()
                if k in erlaubt and not isinstance(f, bool) and f in engine.STICHWORT_FAKTOREN and f != 1}
    if faktoren and erlaubt - {k for k, f in faktoren.items() if f == 0}:
        r['stichwort_faktor'] = faktoren
        changed = True
    for key in ('ki_leitstelle', 'ki_gf', 'ki_nach_spielern', 'notrufe_an'):
        if isinstance(daten.get(key), bool):
            r[key] = daten[key]
            changed = True
    h = daten.get('einsatz_haeufigkeit')
    if not isinstance(h, bool) and h in engine.EINSATZ_HAEUFIGKEITEN:
        r['einsatz_haeufigkeit'] = h
        changed = True
    channels = daten.get('channels')
    if (isinstance(channels, list) and 1 <= len(channels) <= 8
            and all(isinstance(c, str) and c.strip() for c in channels) and len(set(channels)) == len(channels)):
        r['channels'] = [c.strip()[:35] for c in channels]
        changed = True
    for role, enabled in (daten.get('roles') or {}).items():
        if role in r['roles'] and isinstance(enabled, bool):
            r['roles'][role] = enabled
            changed = True
    if daten.get('weather') in engine.WEATHER:
        r['weather_mode'] = 'manual'
        r['weather'] = daten['weather']
        changed = True
    fleet = False
    for vid, werte in (daten.get('vehicles') or {}).items():
        v = r['vehicles'].get(vid)
        if not v or not isinstance(werte, dict):
            continue
        call = str(werte.get('call') or '').strip()[:55]
        seats = werte.get('seats')
        if call:
            v['call'] = call
            fleet = True
        if engine.is_kfz(v) and isinstance(seats, int) and not isinstance(seats, bool) and 1 <= seats <= 12:
            v['seats'] = seats
            fleet = True
    eigene = daten.get('fahrzeuge_eigen')
    for werte in (eigene if isinstance(eigene, list) else [])[:engine.EIGENE_FAHRZEUGE_MAX]:
        try:
            werte = engine.pruefe_eigenes_fahrzeug(werte)
        except (ValueError, TypeError, AttributeError):
            continue
        r['fahrzeug_seq'] = r.get('fahrzeug_seq', 0) + 1
        vid = f'{engine.EIGENE_PREFIX}{r["fahrzeug_seq"]}'
        r.setdefault('fahrzeuge_eigen', {})[vid] = werte
        r['vehicles'][vid] = engine.new_vehicle(r, vid)
        fleet = True
    if fleet:
        r['fleet_rev'] = r.get('fleet_rev', 0) + 1
        changed = True
    webhook = daten.get('discord_alarm_webhook')
    if isinstance(webhook, str) and engine.DISCORD_WEBHOOK_RE.fullmatch(webhook):
        r['discord_alarm_webhook'] = webhook
        changed = True
    return changed
