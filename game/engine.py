"""Reine Spiellogik der Leitstelle, ohne Django.

Ein Raum ist ein dict (siehe new_room). Alle Funktionen hier erwarten, dass der Aufrufer die
Raumsperre hält (game.rooms.lock). Fehler im Spiel werden als ValueError mit deutscher Meldung
gemeldet; die Meldungen gehen unverändert an das Frontend.

Die Logik stammt aus dem alten server.py; Welle 2C hat Fahrzeiten, Einsatzliste und KI-Übernahme korrigiert.
"""
import itertools
import json
import random
import re
import secrets
import time
from collections import deque

from game import aao, einsaetze, flotte, massnahmen, monitor, statistik, strassen, telefon
from game.parsing import to_int

# Die Flotte steht in game/flotte.py (Einheiten, Typen, Fahrzeuge der FF Westbummeln).
# Koordinaten beziehen sich auf die vollständige Originalkarte inklusive Legende.
BASE = {kennung: tuple(e['pos']) for kennung, e in flotte.EINHEITEN.items()}
# Felder eines Fahrzeugs, die sich im Spiel nicht ändern (außer Rufname/Sitze über die Raumeinstellungen).
# Sie gehen nur an das Frontend, wenn es sie noch nicht hat (siehe snapshot, fleet_rev).
STATIC_KEYS = ('call', 'unit', 'kind', 'kategorie', 'grafik', 'seats', 'base', 'org')


def _fleet_entry(f):
    typ = flotte.TYPEN[f['typ']]
    rd = f['einheit'] == 'RD'
    return {'id': f['id'], 'call': f['rufname'], 'unit': f['einheit'], 'kind': f['typ'],
            'kategorie': typ['kategorie'], 'grafik': typ['grafik'], 'seats': typ['sitze'],
            'base': tuple(f['pos']) if rd else BASE[f['einheit']], 'org': 'rd' if rd else 'fw'}


# Feuerwehr (game/flotte.py) und Rettungsdienst (3 RTW, 1 NEF). DLK und ELW der Flotte nutzen die Rollen
# aus game.einsaetze: die KI schickt DLK zu größeren Bränden, ein ELW übernimmt die Einsatzleitung (_elw_take).
FLEET = [_fleet_entry(f) for f in flotte.FAHRZEUGE + flotte.RD_FAHRZEUGE]
# Rolle für Fahrzeuge ohne Eintrag in flotte.TYPEN (ältere Räume): erstes Wort des Typs.
ROLLE = {'HLF': 'fw', 'LF': 'fw', 'DLK': 'dlk', 'RTW': 'rtw', 'NEF': 'nef', 'ELW': 'elw'}
# Fahrzeug-IDs älterer Flotten → neue IDs, möglichst an derselben Wache und mit derselben Rolle (umbenannte
# Fahrzeuge behalten Besatzung und Status). Die alten Wachen 1–5 („WB-1-HLF20“ …) lagen dort, wo heute LZ 5, LZ 2,
# LZ 4, LZ 6 und LZ 3 stehen; die alte Wache 6 (Nordwest) geht an LZ 1. Danach die Flotte bis 12/2026 (mit FTZ und
# Gerätehäusern): nur Fahrzeuge, die in derselben Einheit einen Nachfolger haben; der Rest fällt weg.
ALT_IDS = {
    'WB-1-HLF20': 'LZ5-HLF20-1', 'WB-1-LF20': 'LZ5-LF20-1', 'WB-1-KdoW': 'LZ5-KdoW-1',
    'WB-2-HLF20': 'LZ2-HLF20-1', 'WB-2-LF20': 'LZ2-LF20-1', 'WB-2-KdoW': 'LZ2-KdoW-1',
    'WB-3-HLF20': 'LZ4-HLF20-1', 'WB-3-LF20': 'LZ4-LF20-1', 'WB-3-KdoW': 'LZ4-KdoW-1',
    'WB-4-HLF20': 'LZ6-TLF1625-1', 'WB-4-LF20': 'LZ6-TSF-1', 'WB-4-KdoW': 'LZ6-KdoWDrohne-1',
    'WB-5-HLF20': 'LZ3-HLF20-1', 'WB-5-LF20': 'LZ3-LF20-1', 'WB-5-KdoW': 'LZ3-KdoW-1',
    'WB-6-HLF20': 'LZ1-HLF20-1', 'WB-6-LF20': 'LZ1-LF20-1', 'WB-6-KdoW': 'LZ1-KdoW-1',
    # Erweiterungen aus #53/#54 (Drehleiter, Rettungsdienst, Einsatzleitwagen)
    'WB-2-DLK23': 'LZ1-DLK2312-1', 'WB-2-ELW1': 'LZ1-ELW1-1', 'WB-4-ELW2': 'LZ3-ELW2-1',
    'WB-1-RTW': 'RD-RTW-1', 'WB-4-RTW': 'RD-RTW-2', 'WB-5-RTW': 'RD-RTW-3', 'WB-2-NEF': 'RD-NEF-1',
    # Flotte mit FTZ und Gerätehäusern (bis 12/2026)
    'LZ1-MTW-1': 'LZ1-MTF-1',
    'LZ2-MLF-1': 'LZ2-HLF20-1', 'LZ2-MLF-2': 'LZ2-LF20-1', 'LZ2-MTW-1': 'LZ2-MTF-1',
    'LZ3-MZF-1': 'LZ3-MTF-1',
    'LZ4-HLF10-1': 'LZ4-HLF20-1', 'LZ4-HLF10-2': 'LZ4-LF20-1',
    'LZ5-TLF3000-1': 'LZ5-HLF20-1', 'LZ5-LF20Wald-1': 'LZ5-LF20-1', 'LZ5-KdoWWald-1': 'LZ5-KdoW-1',
    'LZ6-HLF20-1': 'LZ6-TLF1625-1', 'LZ6-MTW-1': 'LZ6-MTF-1', 'LZ6-KdoWLage-1': 'LZ6-KdoWDrohne-1',
}
# Straßenpositionen wurden anhand der vom Spieler gelieferten Karte bestimmt.
PLACES = [
    ('Hauptstraße', .39, .53), ('Marktplatz', .41, .65), ('Schulstraße', .59, .38),
    ('Waldstraße', .28, .19), ('Dorfstraße', .575, .832), ('Nelkenweg', .77, .51),
    ('Mathias-Berg-Straße', .75, .59), ('Robin-Hof-Straße', .77, .69), ('Werkstraße', .86, .86),
    ('Buchenstraße', .92, .52), ('Eichenstraße', .37, .23), ('Bachstraße', .335, .765),
    ('Flurstraße', .69, .26), ('Tannenweg', .87, .32), ('Ahornallee', .91, .39),
    ('Kreuzbergstraße', .82, .20), ('Jägerstraße', .215, .36), ('Scheunenweg', .51, .25),
    ('Blütenstraße', .35, .29), ('Sportplatzring', .32, .39), ('Kirchstraße', .56, .58),
    ('Rosenstraße', .49, .65), ('Sonnenstraße', .55, .68), ('Mozartweg', .91, .69),
    ('Uferstraße', .43, .818), ('Mühlenweg', .29, .87), ('Gartenweg', .32, .94),
    ('Wiesenstraße', .34, .985), ('Bummelbachweg', .51, .93), ('Dorflick', .69, .94),
    ('Bürgerstraße', .63, .92), ('Forstweg', .38, .09), ('Feldweg', .74, .10),
    ('Am Rathauspark', .32, .70), ('Erlenstraße', .92, .60),
]
# Feuerwachen und Gerätehäuser dürfen keine Einsatzorte sein (auch die gedruckte Wache ohne Einheit).
STATIONS = list(dict.fromkeys([*BASE.values(), tuple(flotte.RETTUNGSWACHE['pos']),
                               *(tuple(w['pos']) for w in flotte.FREIE_WACHEN)]))
OFFLINE_TIMEOUT = 30
UNATTENDED_DELAY = 20  # Sekunden, bis die KI ein unbesetztes Fahrzeug vor Ort übernimmt
# „Maßnahmen abschließen“ (GF): erst ab COMPLETE_MIN % Fortschritt, damit niemand einen Einsatz bei 0 % beendet.
# Ab COMPLETE_ALL % ist der Einsatz damit abgearbeitet, auch wenn andere GF noch arbeiten.
COMPLETE_MIN = 50
COMPLETE_ALL = 80
# So lange wartet ein freies Spielerfahrzeug an der Einsatzstelle auf „Zurück zur Wache“, dann fährt es selbst.
RETURN_DELAY = 60
SNAPSHOT_CLOSED = 20  # so viele abgeschlossene Einsätze sieht das Frontend
KEEP_CLOSED = 50  # so viele abgeschlossene Einsätze bleiben im Speicher
WEATHER = ['Sonnig', 'Bewölkt', 'Regen', 'Nebel', 'Windig']
# Fahrzeit = Ausrückzeit + Summe(Abschnittslänge / Geschwindigkeit der Straßenklasse) × Wetterfaktor.
# Geschwindigkeiten je Klasse: game.strassen.SPEED. Weg und Fahrzeit stehen beim Alarm fest.
DEPARTURE_TIME = 3  # Sekunden vom Alarm bis zur Abfahrt (nur Anfahrt, nicht Rückfahrt)
ZUG_ABSTAND = 10  # Sekunden Abstand, mit dem Fahrzeuge derselben Wache zum selben Einsatz hintereinander fahren
WEATHER_SLOWDOWN = {'Sonnig': 1, 'Bewölkt': 1.05, 'Regen': 1.25, 'Nebel': 1.4, 'Windig': 1.1}
MUD_SLOWDOWN = 1.5  # Feld- und Schotterwege bei Regen zusätzlich (matschig)
# Tempo je Fahrzeugart (Grafik aus game/flotte.py): kleine Führungs- und Notarztfahrzeuge sind wendiger,
# schwere Tank- und Wechselladerfahrzeuge etwas langsamer. Alle anderen 1.
KIND_SPEED = {'kdow': 1.15, 'nef': 1.15, 'rtw': 1.1, 'elw1': 1.1, 'tlf': .9, 'wlf': .9, 'atv': .8}
TOW_SLOWDOWN = 1.15  # Gespann (Zugfahrzeug mit Anhänger oder Abrollbehälter) fährt langsamer
LEGACY_TRAVEL_TIME = 12  # Fahrten aus sehr alten Räumen ohne phase_until
WORK_FACTOR = {'Sonnig': 1, 'Bewölkt': 1, 'Regen': .85, 'Nebel': .8, 'Windig': .9}
# KI-Leitstelle (ohne menschliche Leitstelle). Die AI_*-Werte überschreibt westbummeln/settings.py per Env.
# Abstand zwischen zwei Einsätzen: Zufall zwischen MIN und MAX Sekunden, geteilt durch (1 + freie GF-Fahrzeuge / 2).
AI_INCIDENT_MIN_GAP = 90
AI_INCIDENT_MAX_GAP = 240
# Gleichzeitig offene KI-Einsätze: besetzte Fahrzeuge × PER_PLAYER + EXTRA, höchstens AI_MAX_OPEN.
AI_MAX_OPEN_PER_PLAYER = 1
AI_MAX_OPEN_EXTRA = 1
AI_MAX_OPEN = 8
AI_MAX_WAITING = 2  # kein neuer Einsatz, solange so viele noch ganz ohne Fahrzeug warten
AI_SETTINGS = ('AI_INCIDENT_MIN_GAP', 'AI_INCIDENT_MAX_GAP', 'AI_MAX_OPEN_PER_PLAYER', 'AI_MAX_OPEN_EXTRA',
               'AI_MAX_OPEN', 'AI_MAX_WAITING')
AI_REINFORCE_BELOW = 35  # weitere Fahrzeuge alarmiert die KI nur, solange der Einsatz unter 35 % ist
AI_DISPATCH_STEP = 10  # Sekunden zwischen zwei Nachalarmierungen zum selben Einsatz (nacheinander)
DLK_BONUS = 1.4  # Brandbekämpfung mit Drehleiter vor Ort geht so viel schneller
# Stichworte der KI-Leitstelle: (Stichwort, Häufigkeit) aus dem Einsatzkatalog (game.einsaetze),
# vor allem kleine Einsätze. Fahrzeugbedarf, Dauer und Kartendarstellung stehen ebenfalls dort.
AI_INCIDENT_TYPES = einsaetze.ki_typen()
# Raumeinstellung „Stichworte“: Faktor auf die Häufigkeit, mit der die KI-Leitstelle ein Stichwort erzeugt.
STICHWORT_FAKTOREN = (0, 0.5, 1, 2, 4)  # aus, selten, normal, oft, sehr oft
RD_STICHWORT = 'RD'  # reine Rettungsdienst-Einsätze ohne AAO-Stichwort (bis Version 6)
# Alte Schalter für Rettungsdienst-Einsätze in den Raumeinstellungen: 'RD' (bis Version 6) für alle, kurz danach
# 'RD 1'/'RD 2' je Stufe. Sie gelten für die Stichwörter des Rhein-Erft-Kreises (INTERN 1 … KIND 2) weiter.
RD_ALT = (RD_STICHWORT, 'RD 1', 'RD 2')


def ki_stichwort(title):
    """Stichwort eines KI-Einsatztyps für die Raumeinstellung; reine RD-Einsätze → 'RD'."""
    return aao.stichwort_aus_titel(title) or RD_STICHWORT


def _rd_alt(faktoren, key):
    """Wert eines alten RD-Schalters für ein RD-Stichwort ('INTERN 2' → 'RD 2', sonst 'RD'), sonst None."""
    if aao.STICHWORTE.get(key, {}).get('gruppe') != 'Rettungsdienst':
        return None
    for alt in (f'RD {key[-1]}', RD_STICHWORT):
        if alt in faktoren:
            return faktoren[alt]
    return None


def stichwort_faktor(faktoren, key):
    """Häufigkeit eines Stichworts aus den Raumeinstellungen; alte RD-Schalter gelten für die RD-Stichwörter."""
    if key in faktoren:
        return faktoren[key]
    alt = _rd_alt(faktoren, key)
    return 1 if alt is None else alt


def rd_faktoren_umstellen(faktoren):
    """Gespeicherte Faktoren mit alten RD-Schaltern auf die RD-Stichwörter umstellen (neue Kopie)."""
    neu = {k: f for k, f in faktoren.items() if k not in RD_ALT}
    for key in aao.STICHWORTE:
        if key not in neu and (alt := _rd_alt(faktoren, key)) is not None:
            neu[key] = alt
    return neu


def ki_stichworte():
    """Stichworte, die die KI-Leitstelle erzeugen kann, mit Beispielen (fürs Einstellungsfenster)."""
    result = {}
    for title, weight in AI_INCIDENT_TYPES:
        key = ki_stichwort(title)
        entry = result.setdefault(key, {
            'key': key, 'name': aao.STICHWORTE[key]['name'] if key in aao.STICHWORTE else 'Rettungsdienst',
            'beispiele': [], 'gewicht': 0})
        entry['beispiele'].append(title.split('·', 1)[-1].strip())
        entry['gewicht'] += weight
    return list(result.values())
VOICE_SIGNALS = ('offer', 'answer', 'candidate', 'bye', 'channel')
DISPATCHER_ONLY = 'Nur die besetzte Leitstelle darf diese Aktion ausführen'
UNCHANGED = object()  # Rückgabe einer Aktion, die den Raum nicht verändert hat (rev bleibt gleich)
NACHFORDERUNG_KI_DELAY = 25  # so lange nach einer Nachforderung alarmiert die KI-Leitstelle nach


def _radio_noop(room_code, entry):
    pass


# Wird beim Start auf integrations.discord.post_radio gesetzt (siehe game.rooms).
radio_hook = _radio_noop


def _alarm_noop(room_code, event):
    pass


# Alarm-Kanal: wird beim Start auf integrations.discord.post_alarm gesetzt (siehe game.rooms).
alarm_hook = _alarm_noop


def _announce(r, kind, inc, **extra):
    """Ereignis für den Discord-Alarmkanal: kind 'incident' (neuer Einsatz) oder 'vehicle' (alarmiert)."""
    info = einsaetze.info(inc)
    alarm_hook(r.get('code'), {
        'type': kind, 'incident': inc['id'], 'title': inc['title'], 'address': inc['address'],
        'creator': inc.get('creator', ''), 'icon': info['icon'], 'size': info['size'],
        'recommendation': info['recommendation'], 'webhook': r.get('discord_alarm_webhook', ''), **extra})


# Discord-Webhook-Adresse für den Alarm-Kanal eines Raums (Raumeinstellungen)
DISCORD_WEBHOOK_RE = re.compile(r'https://(?:discord|discordapp)\.com/api/webhooks/\d{5,25}/[\w-]{20,120}')


def _fresh_vehicle(entry):
    return {**entry, 'owner': None, 'status': 2, 'incident': None, 'phase': 'wache', 'phase_at': 0,
            'towing': None, 'towed_by': None, 'tank': float(massnahmen.tank_voll(entry))}


# Eigene Fahrzeuge eines Raums (Raumeinstellungen → Fahrzeuge): r['fahrzeuge_eigen'] = {ID: {typ, einheit, call}}.
# Nur Kraftfahrzeuge (Anhänger brauchen ein festes Zugfahrzeug aus game/flotte.py). RTW/NEF gehören zum
# Rettungsdienst und stehen an der Rettungswache (die gewählte Wache zählt für sie nicht).
EIGENE_PREFIX = 'EIGEN-'
EIGENE_FAHRZEUGE_MAX = 30
EIGENE_STICHWORTE_MAX = 30
RD_TYPEN = ('RTW', 'NEF')
EIGENE_TYPEN = [typ for typ, t in flotte.TYPEN.items() if t['kategorie'] == flotte.KFZ]


def _eigenes_fleet_entry(vid, d):
    typ = flotte.TYPEN[d['typ']]
    rd = d['typ'] in RD_TYPEN
    return {'id': vid, 'call': d['call'], 'unit': 'RD' if rd else d['einheit'], 'kind': d['typ'],
            'kategorie': typ['kategorie'], 'grafik': typ['grafik'], 'seats': typ['sitze'],
            'base': tuple(flotte.RETTUNGSWACHE['pos']) if rd else BASE[d['einheit']], 'org': 'rd' if rd else 'fw'}


def new_vehicle(r, vid):
    """Frisches eigenes Fahrzeug (auf der Wache) aus r['fahrzeuge_eigen']."""
    return _fresh_vehicle(_eigenes_fleet_entry(vid, r['fahrzeuge_eigen'][vid]))


def fleet_of(r):
    """Flotte des Raums: feste Flotte (FLEET) und eigene Fahrzeuge aus den Raumeinstellungen."""
    eigene = [_eigenes_fleet_entry(vid, d) for vid, d in (r.get('fahrzeuge_eigen') or {}).items()
              if d.get('typ') in flotte.TYPEN and d.get('einheit') in BASE]
    return FLEET + eigene


def pruefe_eigenes_fahrzeug(data):
    """Typ, Löschzug und Funkrufname eines neuen eigenen Fahrzeugs prüfen; liefert die zu speichernden Daten."""
    typ = str(data.get('typ', ''))
    einheit = str(data.get('einheit', ''))
    call = re.sub(r'\s+', ' ', str(data.get('call', ''))).strip()[:55]
    if typ not in EIGENE_TYPEN:
        raise ValueError('Bitte einen Fahrzeugtyp wählen')
    if einheit not in BASE:
        raise ValueError('Bitte einen Löschzug (Wache) wählen')
    if len(call) < 3:
        raise ValueError('Bitte einen Funkrufnamen eingeben (mindestens 3 Zeichen)')
    return {'typ': typ, 'einheit': einheit, 'call': call}


def pruefe_eigenes_stichwort(data, vorhanden=()):
    """Eigenes Stichwort prüfen (Raumeinstellungen, Raumvorlage). Liefert (Stichwort, Daten).

    vorhanden: schon angelegte eigene Stichworte; gleich geschrieben (ohne Leerzeichen/Groß-Klein) = dasselbe."""
    key = re.sub(r'\s+', ' ', str(data.get('stichwort', ''))).strip()
    if not re.fullmatch(r'[A-Za-zÄÖÜäöü0-9][A-Za-zÄÖÜäöüß0-9 ./+-]{0,15}', key):
        raise ValueError('Stichwort: 1–16 Zeichen, Buchstaben, Ziffern, Leerzeichen und . / + -')
    if aao.ist_standard(key):
        raise ValueError(f'„{key}“ gibt es schon in der AAO – bitte ein anderes Stichwort (z. B. „{key} E“)')
    key = next((k for k in vorhanden if aao._compact(k) == aao._compact(key)), key)
    name = re.sub(r'\s+', ' ', str(data.get('name', ''))).strip()[:40]
    if not name:
        raise ValueError('Bitte einen Namen (Meldebild) eingeben')
    beschreibung = re.sub(r'\s+', ' ', str(data.get('beschreibung', ''))).strip()[:120]
    wie = str(data.get('wie', ''))
    if wie not in einsaetze.AAO_ART:
        raise ValueError('Bitte wählen, wie der Einsatz abläuft (Einsatzart wie …)')
    rtw, nef = data.get('rtw', 0), data.get('nef', 0)
    if any(isinstance(n, bool) or not isinstance(n, int) for n in (rtw, nef)) or not (0 <= rtw <= 5 and 0 <= nef <= 2):
        raise ValueError('Rettungsdienst: 0–5 RTW und 0–2 NEF')
    alarm = str(data.get('alarm', '')).strip()
    if alarm:
        alarm = aao.pruefe_regel(alarm)
    elif not rtw and not nef:
        raise ValueError('Bitte eine Alarmierung eingeben (oder Rettungsdienst wählen)')
    return key, {'name': name, 'beschreibung': beschreibung, 'alarm': alarm, 'wie': wie, 'rtw': rtw, 'nef': nef}


def new_room(code, seed=None):
    """Neuer Raum. seed macht den Zufall der KI-Leitstelle reproduzierbar (Tests, Simulation)."""
    return {
        'code': code,
        'players': {},
        'vehicles': {v['id']: _fresh_vehicle(v) for v in FLEET},
        'fleet_rev': 1,  # zählt hoch, wenn sich Rufname oder Sitze eines Fahrzeugs ändern
        'incidents': [],
        'radio': [],
        'rev': 0,
        'dispatcher': None,
        'ai_last': 0,
        'ai_seq': 0,
        'ai_gap': AI_INCIDENT_MIN_GAP,
        # Nur der Seed liegt im Raum (der Raum muss JSON-speicherbar bleiben, siehe game/persistence.py).
        'ai_seed': secrets.randbits(32) if seed is None else seed,
        'voice_messages': [],
        'voice_seq': 0,
        'admin': None,
        'channels': ['Leitstelle', 'Einsatzstelle', 'Abschnitt 1', 'Abschnitt 2', 'Abschnitt 3'],
        'roles': {'leitstelle': True, 'gf': True},
        'weather_mode': 'auto',
        'weather': 'Sonnig',
        'weather_at': 0,
        'weather_history': [],
        'sitze_stand': SITZE_STAND,
    }


# Geänderte Standard-Besatzungen: (Typ, alter Standard). Gespeicherte Räume mit dem alten Wert stellt
# sync_fleet einmalig um (Raumfeld 'sitze_stand'); selbst eingestellte andere Werte bleiben.
SITZE_STAND = 2
SITZE_ALT = {2: (('KdoW', 4), ('KdoW Drohne', 4), ('TLF-W', 3))}


def _sitze_umstellen(r, vehicles):
    stand = r.get('sitze_stand', 1)
    if stand >= SITZE_STAND:
        return False
    for s in range(stand + 1, SITZE_STAND + 1):
        for typ, alt in SITZE_ALT.get(s, ()):
            for v in vehicles.values():
                if v.get('kind') == typ and v.get('seats') == alt:
                    v['seats'] = flotte.TYPEN[typ]['sitze']
    r['sitze_stand'] = SITZE_STAND
    return True


def sync_fleet(r):
    """Fahrzeuge eines gespeicherten Raums auf die aktuelle Flotte (FLEET) umstellen.

    Alte IDs (ALT_IDS) werden umbenannt und behalten Besatzung, Status und laufende Fahrt; fehlende
    Fahrzeuge kommen frisch auf ihre Wache; unbekannte fallen weg, auch aus Einsätzen und von Spielern.
    Liefert (umbenannt, entfernt, neu) als Listen von IDs."""
    vehicles = r.get('vehicles') or {}
    renamed = {}
    for old, new in ALT_IDS.items():
        if old in vehicles and new not in vehicles:
            vehicles[new] = {**vehicles.pop(old), 'id': new}
            renamed[old] = new
    known = {f['id']: f for f in fleet_of(r)}
    removed = [vid for vid in vehicles if vid not in known]
    added = [vid for vid in known if vid not in vehicles]
    changed = bool(renamed or removed or added)
    for vid, entry in known.items():
        v = vehicles.get(vid)
        if v is None:
            vehicles[vid] = _fresh_vehicle(entry)
            continue
        # Rufname und Sitze aus den Raumeinstellungen bleiben, außer das Fahrzeug wurde umbenannt.
        keep = () if vid in renamed.values() else ('call', 'seats')
        fresh = {k: entry[k] for k in STATIC_KEYS if k not in keep or k not in v}
        if any(plain(v.get(k)) != plain(value) for k, value in fresh.items()):
            v.update(fresh)
            changed = True
        v.setdefault('towing', None)
        v.setdefault('towed_by', None)
    r['vehicles'] = {vid: vehicles[vid] for vid in known}
    changed = _sitze_umstellen(r, r['vehicles']) or changed
    ok = r['vehicles']

    def ref(vid):
        vid = renamed.get(vid, vid)
        return vid if vid in ok else None

    for p in r.get('players', {}).values():
        if p.get('vehicle'):
            p['vehicle'] = ref(p['vehicle'])
            if not p['vehicle'] and p.get('role') == 'gf':
                p['role'] = 'none'
    owners = {p['vehicle']: pid for pid, p in r.get('players', {}).items() if p.get('vehicle')}
    for vid, v in ok.items():
        if v.get('owner') and owners.get(vid) != v['owner']:
            v['owner'] = None
        if v.get('towing') not in ok or ok[v['towing']].get('towed_by') != vid:
            v['towing'] = None
        if v.get('towed_by') not in ok or ok[v['towed_by']].get('towing') != vid:
            v['towed_by'] = None
    for inc in r.get('incidents', []):
        inc['assigned'] = list(dict.fromkeys(filter(None, map(ref, inc.get('assigned', [])))))
        for section in inc.get('sections', {}).values():
            section['vehicles'] = list(dict.fromkeys(filter(None, map(ref, section.get('vehicles', [])))))
    if changed:
        r['fleet_rev'] = r.get('fleet_rev', 0) + 1
    return list(renamed), removed, added


def plain(value):
    """Tupel als Listen, wie nach dem Speichern als JSON (zum Vergleichen)."""
    return list(value) if isinstance(value, tuple) else value


def emit(r, author, message, kind='auto', call=None):
    entry = {'time': time.strftime('%H:%M:%S'), 'author': author, 'message': message[:400], 'kind': kind}
    if call:
        entry['call'] = call
    r['radio'].append(entry)
    r['radio'] = r['radio'][-100:]
    if kind != 'discord' and author != 'Wetterdienst':
        radio_hook(r.get('code'), entry)


def default_sections():
    return {'Hauptabschnitt': {'leader': 'KI-Einsatzleitung', 'vehicles': []}}


def new_incident(title, address, pos, creator, now, seed=None):
    title = aao.migriere_titel(einsaetze.migriere_titel(title))
    inc = {
        'id': secrets.token_hex(4), 'title': title, 'stichwort': aao.stichwort_aus_titel(title), 'address': address,
        'pos': pos, 'creator': creator,
        'created': time.strftime('%H:%M:%S'), 'closed': False, 'assigned': [], 'working': False,
        'progress': 0, 'updated': now, 'sections': default_sections(), 'done': [],
        'kind': einsaetze.einordnen(title),
    }
    # Stichworte aus dem Katalog (bisher B 1) bekommen Maßnahmen und Lage, alle anderen den Fortschrittsbalken.
    massnahmen.init_einsatz(inc, now, seed)
    return inc


def clean_offline(r, now):
    changed = False
    for pid, p in list(r['players'].items()):
        if now - p['last'] <= OFFLINE_TIMEOUT:
            continue
        if r['dispatcher'] == pid:
            r['dispatcher'] = None
        if r['admin'] == pid:
            r['admin'] = next((other for other in r['players'] if other != pid), None)
        if p['vehicle'] and p['vehicle'] in r['vehicles']:
            vehicle = r['vehicles'][p['vehicle']]
            vehicle['owner'] = None
            vehicle['unattended_since'] = now
        del r['players'][pid]
        r['voice_messages'] = [m for m in r['voice_messages'] if m['from'] != pid and m['to'] != pid]
        emit(r, 'System', f'{p["name"]} wegen Verbindungsverlust entfernt (30 Sekunden offline).')
        changed = True
    if changed:
        r['rev'] += 1


def locate(address):
    a = address.lower()
    for name, x, y in PLACES:
        if name.lower() in a:
            return [x, y]
    raise ValueError('Straße nicht bekannt – bitte einen Ort aus der Karte wählen')


def safe_location(pos):
    return all((pos[0] - x) ** 2 + (pos[1] - y) ** 2 >= .027 ** 2 for x, y in STATIONS)


def is_solo(r):
    return len(r['players']) == 1


def ai_mode(r):
    """Unbesetzte Fahrzeuge dürfen alarmiert werden; eine KI-Besatzung fährt sie."""
    return is_solo(r)


# Sekunden, bis die KI-Leitstelle einen Sprechwunsch (Status 5) beantwortet
AI_SPEAK_DELAY = 3


def ai_dispatcher(r):
    """Ohne Spieler in der Leitstelle entstehen neue Einsätze automatisch (Einsatzgenerierung) – auch im
    Mehrspielerbetrieb. Ob die KI sie auch alarmiert, entscheidet ki_leitstelle_aktiv."""
    return bool(r['players']) and not r['dispatcher']


# KI nach Spielerzahl (Raumeinstellungen „KI & Einsätze“): allein volle KI, ab 2 Spielern abgeschwächt
# (langsamer), ab 5 Spielern keine KI. Sie springt nur ein, solange niemand den Platz besetzt.
KI_SCHWACH_AB = 2
KI_AUS_AB = 5
KI_SCHWACH_FAKTOR = 2  # abgeschwächt: Wartezeiten der KI doppelt so lang
KI_SCHWACH_ERSTALARM = 15  # abgeschwächt: so viele Sekunden nach einem neuen Einsatz alarmiert die KI
# Häufigkeit neuer Einsätze (Regler): Faktor auf die Einsatzrate, 1 = normal.
EINSATZ_HAEUFIGKEITEN = (0.5, 0.75, 1, 1.5, 2)
HAEUFIGKEIT_NAME = dict(zip(EINSATZ_HAEUFIGKEITEN, ('sehr selten', 'selten', 'normal', 'oft', 'sehr oft'),
                            strict=True))


KI_NACH_SPIELERN = True  # Standard für neue Räume; Raumeinstellung „ki_nach_spielern“


def ki_stufe(r):
    """'voll', 'schwach' oder 'aus' – nach Zahl der Spieler im Raum (abschaltbar: dann immer 'voll')."""
    if not r.get('ki_nach_spielern', KI_NACH_SPIELERN):
        return 'voll'
    n = len(r['players'])
    if n >= KI_AUS_AB:
        return 'aus'
    return 'schwach' if n >= KI_SCHWACH_AB else 'voll'


def ki_faktor(r):
    """Wartezeiten der KI: 1 bei voller KI, KI_SCHWACH_FAKTOR abgeschwächt."""
    return KI_SCHWACH_FAKTOR if ki_stufe(r) == 'schwach' else 1


def ki_leitstelle_aktiv(r):
    """Die KI-Leitstelle alarmiert, solange die Leitstelle frei ist, sie eingeschaltet ist und weniger als
    KI_AUS_AB Spieler im Raum sind."""
    return ai_dispatcher(r) and r.get('ki_leitstelle', True) and ki_stufe(r) != 'aus'


def ki_gf_aktiv(r):
    """KI-Gruppenführer übernehmen unbesetzte Fahrzeuge vor Ort (eingeschaltet, weniger als KI_AUS_AB Spieler)."""
    return r.get('ki_gf', True) and ki_stufe(r) != 'aus'


def _free(v):
    """Fahrzeug steht einsatzbereit auf der Wache (Status 1 oder 2, kein Einsatz)."""
    return v['phase'] == 'wache' and v['status'] in (1, 2) and not v['incident']


def alarmable(r, v):
    """Darf alarmiert werden: frei auf der Wache, Status 1 auf der Rückfahrt oder frei an der Einsatzstelle.

    Lars: „Fahrzeuge können auch im Status 1 alarmiert werden. Sind dann halt vorbelastet und ggf. weniger
    Wasser.“ Frei an der Einsatzstelle heißt: Maßnahmen abgeschlossen oder Einsatz beendet (released).
    Unterwegs nur Kraftfahrzeuge; ein angehängter Anhänger kommt als Gespann mit seinem Zugfahrzeug.
    Nie während der Anfahrt, bei der Arbeit, in Status 3, 4 (ohne Freigabe) oder 6."""
    if _free(v):
        return True
    if not is_kfz(v) or v['status'] == 6:
        return False
    if v['phase'] == 'rueckfahrt':
        return v['status'] == 1
    return v['phase'] == 'vorort' and released(r, v)


def alarm_eta(r, v, pos, now):
    """Voraussichtliche Fahrzeit in Sekunden ab der aktuellen Position (auf der Wache = eta, mit Ausrückzeit).

    Unterwegs ohne Ausrückzeit: Das Fahrzeug dreht einfach um, ein Gespann fährt als Gespann."""
    if v['phase'] == 'wache':
        return eta(r, v, pos)
    return plan_trip(r, v, vehicle_position(v, now), pos)[1][-1]


def alarm_note(v):
    """Zusatz zur Alarmmeldung für ein Fahrzeug, das nicht von der Wache kommt (vor alarm() aufrufen)."""
    if v['phase'] == 'wache':
        return ''
    if v['phase'] == 'rueckfahrt':
        return ' Aus Status 1 alarmiert, vorbelastet.'
    return ' Frei an der Einsatzstelle alarmiert, vorbelastet.'


def _manual(v):
    """Sitzt ein Spieler auf dem Fahrzeug, gibt er den FMS-Status selbst (keine Automatik)."""
    return bool(v['owner'])


def is_kfz(v):
    """Kraftfahrzeug (fährt selbst, ein GF kann es übernehmen) – kein Anhänger oder Abrollbehälter."""
    return v.get('kategorie', flotte.KFZ) == flotte.KFZ


def _faehigkeiten(v):
    return flotte.TYPEN.get(v.get('kind'), {}).get('faehigkeiten', [])


def _kfz_count(r, ids):
    return sum(1 for vid in ids if vid in r['vehicles'] and is_kfz(r['vehicles'][vid]))


# ------------------------------------------------------------------ Gespanne

def zug_candidates(r, v):
    """Fahrzeuge im Raum, die Anhänger/Abrollbehälter v ziehen dürfen (Vorzugsreihenfolge aus game/flotte.py)."""
    if is_kfz(v) or v['id'] not in flotte.FAHRZEUG:
        return []
    return [r['vehicles'][z['id']] for z in flotte.zugfahrzeuge_fuer(v['id']) if z['id'] in r['vehicles']]


def free_zug(r, v):
    """Freies Zugfahrzeug für v: zuerst eines mit Spieler-GF, sonst das erste freie; None, wenn keins frei ist."""
    free = [z for z in zug_candidates(r, v) if _free(z) and not z.get('towing')]
    return next((z for z in free if z['owner']), None) or next(iter(free), None)


def _zug_types(v):
    return ' oder '.join(flotte.TYPEN.get(v.get('kind'), {}).get('zug', [])) or 'Zugfahrzeug'


def _follow(towed, zug):
    """Der Anhänger fährt dieselbe Fahrt wie sein Zugfahrzeug (eine Route, gleiche Ankunft)."""
    for key in ('phase', 'phase_at', 'phase_until', 'phase_from', 'phase_to', 'phase_route', 'phase_times'):
        if key in zug:
            towed[key] = zug[key]
        else:
            towed.pop(key, None)


def _coupled(r, v):
    """Anhänger, der gerade an seinem Zugfahrzeug hängt (fährt mit dem Zugfahrzeug, nicht allein)."""
    zug = r['vehicles'].get(v.get('towed_by') or '')
    return bool(zug and zug.get('towing') == v['id'])


def _decouple(r, zug, now):
    """Gespann auf der Wache lösen. Ein Anhänger, der noch unterwegs ist, steht danach auf seiner Wache."""
    towed = r['vehicles'].get(zug.get('towing') or '')
    zug['towing'] = None
    if towed and towed.get('towed_by') == zug['id']:
        towed['towed_by'] = None
        if towed['phase'] != 'wache':
            _stop(towed, 'wache', towed['base'], now)
        towed.update(status=2, incident=None)


def rolle(v):
    """fw, dlk, elw, rtw, nef – oder kdow (wird von der KI nicht alarmiert). Siehe flotte._rolle."""
    typ = flotte.TYPEN.get(v.get('kind'))
    return typ['rolle'] if typ else ROLLE.get(str(v.get('kind', '')).split(' ')[0], 'kdow')


def needed_vehicles(inc):
    """Fahrzeugbedarf insgesamt: nach einem AAO-Alarm die Pflichtfahrzeuge laut AAO (aao_soll), sonst laut
    Einsatzart (game.einsaetze), z. B. Gebäudebrand 4 + DLK + RTW = 6."""
    if inc.get('aao_soll'):
        return inc['aao_soll']
    return einsaetze.gesamtbedarf(inc)


def _assigned_roles(r, inc):
    """Wie viele Fahrzeuge je Rolle zu einem Einsatz alarmiert sind."""
    count = {}
    for vid in inc['assigned']:
        if vid in r['vehicles']:
            role = rolle(r['vehicles'][vid])
            count[role] = count.get(role, 0) + 1
    return count


def missing_roles(r, inc):
    """Rollen, die laut Bedarf noch fehlen, in Alarmierungsreihenfolge (erst Löschfahrzeuge, dann DLK, RD)."""
    need, have = einsaetze.bedarf(inc), _assigned_roles(r, inc)
    return [role for role in einsaetze.ROLLEN for _ in range(max(0, need.get(role, 0) - have.get(role, 0)))]


def ai_crew_block(r, inc):
    """Warum die Leitstelle gerade kein unbesetztes Fahrzeug (KI-Besatzung) alarmieren darf; '' = sie darf.

    Allein im Raum immer erlaubt. Im Mehrspielerbetrieb nur, wenn der Einsatz laut Stichwort mehr
    Fahrzeuge braucht als schon alarmiert sind und kein Spielerfahrzeug mehr frei ist."""
    if ai_mode(r):
        return ''
    if massnahmen.offene_nachforderungen(inc, r['vehicles']):
        return ''  # Nachforderungen dürfen mit KI-Besatzung fahren
    need = needed_vehicles(inc)
    active = sum(1 for vid in inc['assigned'] if vid in r['vehicles'] and is_kfz(r['vehicles'][vid])
                 and r['vehicles'][vid]['incident'] == inc['id']
                 and r['vehicles'][vid]['phase'] in ('anfahrt', 'vorort')
                 and not released(r, r['vehicles'][vid]))
    if active >= need:
        return f'Bedarf gedeckt ({need} Fahrzeug{"e" if need > 1 else ""} laut Stichwort)'
    if any(v['owner'] and alarmable(r, v) for v in r['vehicles'].values()):
        return 'erst freie Spielerfahrzeuge alarmieren'
    return ''


def leader(r, inc):
    """ELW, der die Gesamteinsatzleitung dieses Einsatzes hat (oder None)."""
    v = r['vehicles'].get(inc.get('leitung') or '')
    return v if v and v['incident'] == inc['id'] else None


def _take_command(r, inc, v):
    """ELW übernimmt sofort die Gesamteinsatzleitung und die Kommunikation mit der Leitstelle."""
    inc['leitung'] = v['id']
    sections = inc.setdefault('sections', default_sections())
    sections['Hauptabschnitt']['leader'] = v['call']
    emit(r, v['call'], f'Übernimmt die Gesamteinsatzleitung: {inc["title"]}, {inc["address"]}. '
                       f'Kommunikation mit der Leitstelle über {v["call"]}.')


def _assign(inc, v):
    if v['id'] not in inc['assigned']:
        inc['assigned'].append(v['id'])
    sections = inc.setdefault('sections', default_sections())
    if not any(v['id'] in section['vehicles'] for section in sections.values()):
        sections['Hauptabschnitt']['vehicles'].append(v['id'])


def alarm(r, inc, v, now, zug=None):
    """Fahrzeug zum Einsatz schicken (gemeinsam für Leitstelle und KI).

    Anhänger und Abrollbehälter brauchen ein freies Zugfahrzeug zug (siehe free_zug): Es wird
    mitalarmiert, holt den Anhänger an dessen Standort ab, und beide fahren als ein Gespann.
    Ein ELW übernimmt sofort die Einsatzleitung (höchstens einer je Einsatz).
    Ein Spielerfahrzeug bleibt alarmiert auf der Wache, bis der GF Status 3 gibt (_status).
    Ein Fahrzeug unterwegs (siehe alarmable) fährt sofort ab seiner Position los, siehe _alarm_unterwegs."""
    if is_kfz(v) and v['phase'] != 'wache':
        return _alarm_unterwegs(r, inc, v, now)
    if is_kfz(v):
        zug, towed = v, None
    else:
        if zug is None:
            raise ValueError(f'{v["call"]} braucht ein freies Zugfahrzeug ({_zug_types(v)})')
        towed = v
    if rolle(zug) == 'elw' and (other := leader(r, inc)) and other is not zug:
        raise ValueError(f'Einsatz hat bereits eine Einsatzleitung ({other["call"]})')
    _assign(inc, zug)
    zug['incident'] = inc['id']
    if massnahmen.ist_katalog(inc):
        inc['mn']['zeiten'].setdefault('alarm', now)
    if towed:
        _assign(inc, towed)
        zug['towing'] = towed['id']
        towed.update(incident=inc['id'], towed_by=zug['id'])
    if rolle(zug) == 'elw':
        _take_command(r, inc, zug)
    _announce(r, 'vehicle', inc, vehicle=f'{zug["call"]} mit {towed["call"]}' if towed else zug['call'])
    if _manual(zug):
        zug['alarmed_at'] = now
        return
    _depart(r, zug, inc, now)


def _alarm_unterwegs(r, inc, v, now):
    """Alarm für ein Fahrzeug in Status 1 auf der Rückfahrt oder frei an der Einsatzstelle.

    Es verlässt seinen alten Einsatz, behält seinen Zustand (Tank, angehängter Anhänger) und gilt bis zur
    Ankunft auf der Wache als vorbelastet. Keine Ausrückzeit und auch bei Spielerfahrzeugen kein Warten auf
    Status 3: Die Besatzung sitzt schon im Fahrzeug und dreht einfach um."""
    if rolle(v) == 'elw' and (other := leader(r, inc)) and other is not v:
        raise ValueError(f'Einsatz hat bereits eine Einsatzleitung ({other["call"]})')
    towed = r['vehicles'].get(v.get('towing') or '')
    for x in filter(None, (v, towed)):
        _leave_incident(r, x, inc)
        _assign(inc, x)
        x.update(incident=inc['id'], vorbelastet=True)
    if massnahmen.ist_katalog(inc):
        inc['mn']['zeiten'].setdefault('alarm', now)
    if rolle(v) == 'elw':
        _take_command(r, inc, v)
    _announce(r, 'vehicle', inc, vehicle=alarm_name(v, r=r))
    _depart(r, v, inc, now)


def _leave_incident(r, v, new):
    """Fahrzeug aus seinem bisherigen, noch offenen Einsatz austragen (Zuordnung, Abschnitte, Erledigt-Liste).

    Ein abgeschlossener Einsatz bleibt unverändert, damit seine Fahrzeugliste erhalten bleibt."""
    old = next((i for i in r['incidents'] if i['id'] == v.get('incident')), None)
    if not old or old is new or old['closed']:
        return
    for listed in (old['assigned'], old.get('done', [])):
        if v['id'] in listed:
            listed.remove(v['id'])
    for section in old.get('sections', {}).values():
        if v['id'] in section['vehicles']:
            section['vehicles'].remove(v['id'])


def _depart(r, v, inc, now):
    """Ausrücken zur Einsatzstelle mit Status 3 über den schnellsten Weg; ein angekoppelter Anhänger fährt mit.

    Steht der Anhänger an einem anderen Standort, holt das Zugfahrzeug ihn dort ab (ab da als Gespann).
    Unterwegs (Alarm aus Status 1) geht es ab der aktuellen Position los, ohne Ausrückzeit."""
    towed = r['vehicles'].get(v.get('towing') or '')
    on_station = v['phase'] == 'wache'
    start = list(v['base']) if on_station else vehicle_position(v, now)
    if towed and towed['phase'] != 'wache':
        legs = [(start, inc['pos'], True)]  # Gespann ist schon unterwegs
    elif towed:
        legs = [(start, towed['base'], False), (towed['base'], inc['pos'], True)]
    else:
        legs = [(start, inc['pos'], False)]
    route, times = plan_legs(r, v, legs, departure_time(v) if on_station else 0)
    if on_station:
        times = _im_zug(r, v, inc, route, times, now)
    _start_trip(v, 'anfahrt', route, times, now)
    v['status'] = 3
    v.pop('alarmed_at', None)
    if towed:
        _follow(towed, v)
        towed['status'] = 3


def _im_zug(r, v, inc, route, times, now):
    """Fahrzeuge derselben Wache zum selben Einsatz fahren als Zug: jedes ZUG_ABSTAND Sekunden hinter dem
    vorderen, auf demselben Weg ohne zu überholen (das langsamere gibt das Tempo vor). Liefert die Zeiten."""
    vorne = [o for o in r['vehicles'].values()
             if o is not v and o['phase'] == 'anfahrt' and o.get('incident') == inc['id'] and is_kfz(o)
             and list(o['base']) == list(v['base']) and o.get('phase_times') and now < o.get('phase_until', 0)
             and o.get('phase_from') == list(route[0])]
    if not vorne:
        return times
    vorne = max(vorne, key=lambda o: o['phase_at'] + o['phase_times'][0])  # das zuletzt abgefahrene
    seine = [vorne['phase_at'] + t - now + ZUG_ABSTAND for t in vorne['phase_times']]
    if [list(p) for p in vorne['phase_route']] == [list(p) for p in route]:
        return [round(max(t, s), 2) for t, s in zip(times, seine, strict=True)]
    verzug = max(0, seine[0] - times[0])  # anderer Weg (z. B. Anhänger abholen): nur später losfahren
    return [round(t + verzug, 2) for t in times]


def departure_time(v):
    """Ausrückzeit: Bei Spielerfahrzeugen rückt der GF selbst aus (Status 3), dann geht es sofort los."""
    return 0 if _manual(v) else DEPARTURE_TIME


def drive_slowdown(r):
    """Wetterfaktor auf alle Fahrzeiten (1 = sonnig)."""
    return WEATHER_SLOWDOWN.get(r['weather'], 1)


def kind_speed(v):
    """Tempofaktor der Fahrzeugart (1 = Löschfahrzeug)."""
    return KIND_SPEED.get(flotte.TYPEN.get(v.get('kind'), {}).get('grafik'), 1)


def drive_speeds(r, v=None, towing=False):
    """Meter pro Sekunde je Straßenklasse für dieses Fahrzeug beim aktuellen Wetter (towing: als Gespann)."""
    factor = (kind_speed(v) if v else 1) / drive_slowdown(r) / (TOW_SLOWDOWN if towing else 1)
    speeds = {road: speed * factor for road, speed in strassen.SPEED.items()}
    if r['weather'] == 'Regen':
        speeds['weg'] /= MUD_SLOWDOWN
    return speeds


def plan_legs(r, v, legs, departure=0):
    """Schnellster Weg über mehrere Etappen [(start, ziel, als_gespann), …]: (Punkte, Sekunden ab Alarm je Punkt).

    So holt ein Zugfahrzeug einen Anhänger an dessen Standort ab und fährt ab dort langsamer weiter."""
    legs = [leg for leg in legs if tuple(leg[0]) != tuple(leg[1])] or legs[:1]
    route, times = [], []
    for start, target, towing in legs:
        points, seconds = strassen.plan(start, target, drive_speeds(r, v, towing))
        offset = times[-1] if times else departure
        if route:
            points, seconds = points[1:], seconds[1:]
        route += points
        times += [round(offset + t, 2) for t in seconds]
    return route, times


def plan_trip(r, v, start, target, departure=0):
    """Schnellster Weg von start nach target: (Punkte, Sekunden ab Alarm je Punkt); mit Anhänger als Gespann."""
    return plan_legs(r, v, [(start, target, bool(v and v.get('towing')))], departure)


def eta(r, v, target):
    """Voraussichtliche Fahrzeit in Sekunden von der Wache zu target (inklusive Ausrückzeit).

    Für Anhänger und Abrollbehälter die Fahrt des Zugfahrzeugs, das sie abholen würde; None ohne freies."""
    if is_kfz(v):
        return plan_trip(r, v, v['base'], target, departure_time(v))[1][-1]
    zug = free_zug(r, v)
    if not zug:
        return None
    legs = [(zug['base'], v['base'], False), (v['base'], target, True)]
    return plan_legs(r, zug, legs, departure_time(zug))[1][-1]


def _start_trip(v, phase, route, times, now):
    """Fahrt entlang route beginnen. times[i]: Sekunden ab now, zu denen route[i] erreicht wird.

    Weg, Tempo je Abschnitt und Ankunftszeit stehen ab jetzt fest; ein Wetterwechsel ändert sie nicht."""
    v.pop('released_at', None)
    v.update(phase=phase, phase_at=now, phase_until=now + times[-1], phase_from=list(route[0]),
             phase_to=list(route[-1]), phase_route=route, phase_times=times)


def _stop(v, phase, pos, now):
    v.update(phase=phase, phase_at=now, phase_until=now, phase_from=list(pos), phase_to=list(pos))
    v.pop('phase_route', None)
    v.pop('phase_times', None)


def _timeline(v):
    """Weg und Zeitplan (Sekunden ab phase_at) der laufenden Fahrt.

    Fahrten aus älteren Räumen ohne phase_times laufen gleichmäßig über die Strecke, ganz alte ohne
    Route gerade von phase_from nach phase_to."""
    route = v.get('phase_route')
    if not route or len(route) < 2:
        start = v.get('phase_from') or list(v['base'])
        route = [start, v.get('phase_to') or start]
    times = v.get('phase_times')
    if times and len(times) == len(route):
        return route, times
    span = max(0, v.get('phase_until', v['phase_at']) - v['phase_at'])
    total = strassen.length(route)
    times, walked = [0], 0
    for a, b in itertools.pairwise(route):
        walked += strassen.distance(a, b)
        times.append(span * walked / total if total else span)
    return route, times


def vehicle_position(v, now):
    """Position auf der Karte (0–1) zum Zeitpunkt now, entlang des Wegs mit dem Tempo je Abschnitt."""
    route, times = _timeline(v)
    return strassen.at_time(route, times, now - v['phase_at'])[0]


def _distance(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5


def _aktiv(r, inc):
    """Fahrzeuge, die gerade für den Einsatz alarmiert, unterwegs oder vor Ort sind."""
    return [vid for vid in inc['assigned'] if vid in r['vehicles'] and r['vehicles'][vid]['incident'] == inc['id']
            and not released(r, r['vehicles'][vid])]


def rd_bedarf(stichwort, kind):
    """Rettungsdienst für einen Einsatz: das Größere aus AAO (Menschenleben in Gefahr, MANV) und Einsatzart."""
    need = einsaetze.KATALOG.get(kind, einsaetze.KATALOG['sonstig'])[4]
    rd = aao.rd_bedarf(stichwort)
    return {typ: n for typ in ('RTW', 'NEF') if (n := max(rd.get(typ, 0), need.get(typ.lower(), 0)))}


def aao_vorschlag(r, inc, stichwort, address, title='', alle_bisherigen=False):
    """AAO-Vorschlag für einen neuen (inc=None) oder laufenden Einsatz; None ohne AAO-Stichwort.

    Bei einem laufenden Einsatz zählen die Fahrzeuge am Einsatz mit; vorgeschlagen wird nur die Differenz.
    alle_bisherigen: auch schon heimgeschickte Fahrzeuge zählen (die KI alarmiert nicht ständig nach).
    Rettungsdienst (RTW/NEF) steht mit im Vorschlag. Höchstens ein ELW je Einsatz (Einsatzleitung): weitere
    ELW aus der AAO sind nur „bei Bedarf“ markiert."""
    if not aao.bekannt(stichwort):
        return None
    if inc:
        bereits = inc['assigned'] if alle_bisherigen else _aktiv(r, inc)
        kind = einordnen_mit_stichwort(stichwort, inc['title'])
    else:
        bereits = ()
        kind = einordnen_mit_stichwort(stichwort, title)
    v = aao.vorschlag(stichwort, r['vehicles'].values(), ort=address, pos=inc['pos'] if inc else None,
                      frei=_free, bereits=bereits,
                      bevorzugt=lambda x: bool(x['owner']), rd=rd_bedarf(stichwort, kind),
                      eigene=tuple(sorted(r.get('aao', {}).items())))
    _nur_ein_elw(r, inc, v)
    return v


def einordnen_mit_stichwort(stichwort, title):
    """Einsatzart (game.einsaetze) für einen Titel mit AAO-Stichwort, z. B. 'B 2 Y · Kellerbrand'."""
    title = str(title or '')
    if stichwort and aao.stichwort_aus_titel(title) != stichwort:
        title = aao.titel(stichwort, title.split('·', 1)[-1].strip() if title else '')
    return einsaetze.einordnen(title)


def _nur_ein_elw(r, inc, v):
    """Ein Einsatz hat höchstens einen ELW (er übernimmt die Einsatzleitung). Bevorzugt ELW 2, sonst der erste."""
    elws = [x for x in v['fahrzeuge'] if x['status'] != 'alarmiert' and x['id'] in r['vehicles']
            and rolle(r['vehicles'][x['id']]) == 'elw']
    if not elws:
        return
    keep = None
    if inc and (chef := leader(r, inc)):
        grund = f'Einsatzleitung hat schon {chef["call"]}'
    else:
        pflicht = [x for x in elws if not x['optional']]
        keep = next((x for x in pflicht if x['typ'] == 'ELW 2'), pflicht[0] if pflicht else None)
        grund = f'Einsatzleitung übernimmt {keep["call"]}' if keep else ''
    for x in elws:
        if x is not keep and not x['optional']:
            x['optional'] = True
            x['bedingung'] = 'nur ein ELW je Einsatz (Einsatzleitung)'
            x['hinweis'] = ' – '.join(filter(None, [x['hinweis'], f'nur ein ELW je Einsatz, {grund}']))


def alarm_batch(r, inc, ids, now, author):
    """Mehrere Fahrzeuge auf einmal alarmieren (AAO). Eine Funkmeldung, gruppiert nach Einheit.

    Anhänger und Abrollbehälter zuerst, jeweils mit dem Zugfahrzeug aus derselben Auswahl, wenn eines passt
    (sonst ein freies passendes, siehe free_zug). Nicht freie Fahrzeuge werden übersprungen, ebenso ein
    zweiter ELW (nur eine Einsatzleitung je Einsatz). Rückgabe: alle neu alarmierten Fahrzeuge."""
    before = set(inc['assigned'])
    wanted = [r['vehicles'][vid] for vid in dict.fromkeys(str(i) for i in ids) if vid in r['vehicles']]
    planned = [v['id'] for v in wanted if is_kfz(v)]
    for v in sorted(wanted, key=is_kfz):
        if not _free(v):
            continue
        zug = None
        if not is_kfz(v):
            passend = [z for z in zug_candidates(r, v) if _free(z) and not z.get('towing')]
            zug = next((z for vid in planned for z in passend if z['id'] == vid), None) or free_zug(r, v)
            if not zug:
                emit(r, author, f'{v["call"]}: kein freies Zugfahrzeug ({_zug_types(v)}).')
                continue
        try:
            alarm(r, inc, v, now, zug)
        except ValueError as error:  # z. B. zweiter ELW
            emit(r, author, f'{v["call"]} nicht alarmiert: {error}.')
    done = [r['vehicles'][vid] for vid in inc['assigned'] if vid not in before and vid in r['vehicles']]
    if done:
        groups = {}
        for v in done:
            groups.setdefault(aao.kurz(aao.einheit_von(v)), []).append(aao.typ_von(v))
        units = '; '.join(f'{unit}: {", ".join(kinds)}' for unit, kinds in groups.items())
        emit(r, author, f'Alarm {inc["title"]}, {inc["address"]} – {units}.')
    return done


def _emit_meldungen(r, inc, v, author):
    """Kräfte ohne Fahrzeug im Spiel (Polizei, Bahnbetreiber, Presse …) gibt es nur als Funkmeldung."""
    if v and v['meldungen']:
        emit(r, author, f'{inc["title"]}: über die Leitstelle verständigt – {", ".join(v["meldungen"])}.')


def ai_dispatch(r, inc, v, now):
    if not alarmable(r, v):
        return False
    zug = None
    if not is_kfz(v):
        zug = free_zug(r, v)
        if not zug:
            return False
    name, note = alarm_name(v, zug), alarm_note(v)
    alarm(r, inc, v, now, zug)
    emit(r, 'KI-Leitstelle', f'Alarm {name}: {inc["title"]}, {inc["address"]}.{note}')
    return True


def alarm_name(v, zug=None, r=None):
    """Rufname für die Alarmmeldung; bei einem Gespann das Zugfahrzeug vorneweg.

    Mit r auch für ein Gespann, das schon unterwegs ist (v zieht noch seinen Anhänger)."""
    if not zug and r and (towed := r['vehicles'].get(v.get('towing') or '')) and v['phase'] != 'wache':
        return f'{v["call"]} mit {towed["call"]}'
    return f'{zug["call"]} mit {v["call"]}' if zug else v['call']


def _crews(r):
    """Fahrzeuge, die ein Spieler als GF besetzt hat (ohne Status 6 – außer Dienst)."""
    vehicles = [r['vehicles'][p['vehicle']] for p in r['players'].values() if p['vehicle'] in r['vehicles']]
    return [v for v in vehicles if v['status'] != 6]


def _ai_vehicle(r, inc, now, role='fw'):
    """Fahrzeug für die KI-Leitstelle: das alarmierbare Fahrzeug der Rolle mit der kürzesten Fahrzeit.

    Alarmierbar sind auch Fahrzeuge in Status 1 (siehe alarmable). Bei gleicher Fahrzeit (volle Sekunden)
    gewinnt eines von der Wache (voller Tank, ausgeruht). Zuerst Spielerfahrzeuge. Unbesetzte Fahrzeuge
    (KI-Besatzung) allein im Raum immer; im Mehrspielerbetrieb nur Drehleiter und Rettungsdienst,
    Löschfahrzeuge bleiben den Spielern vorbehalten."""
    def fastest(vehicles):
        return min(vehicles, key=lambda v: (round(alarm_eta(r, v, inc['pos'], now)), not _free(v)), default=None)

    crew = fastest([v for v in _crews(r) if is_kfz(v) and alarmable(r, v) and rolle(v) == role])
    if crew or not (ai_mode(r) or role != 'fw'):
        return crew
    return fastest([v for v in r['vehicles'].values()
                    if not v['owner'] and is_kfz(v) and alarmable(r, v) and rolle(v) == role])


def _ai_next_vehicle(r, inc, now):
    """Nächstes fehlendes Fahrzeug für einen Einsatz.

    Das erste Fahrzeug kommt immer aus der Hauptrolle (Löschfahrzeug, bei reinen RD-Einsätzen RTW);
    danach die erste fehlende Rolle, für die gerade ein Fahrzeug frei ist."""
    roles = list(dict.fromkeys(missing_roles(r, inc)))
    if not inc['assigned']:
        roles = roles[:1]
    for role in roles:
        v = _ai_vehicle(r, inc, now, role)
        if v:
            return v
    return None


def _ai_alarm_aao(r, inc, now):
    """KI alarmiert die noch fehlenden Pflichtfahrzeuge laut AAO (ein Alarm, eine Funkmeldung)."""
    v = aao_vorschlag(r, inc, inc['stichwort'], inc['address'], alle_bisherigen=True)
    ids = [x['id'] for x in v['fahrzeuge'] if x['status'] != 'alarmiert' and not x['optional']]
    if not ids:
        return False
    first = not inc['assigned']
    if not alarm_batch(r, inc, ids, now, 'KI-Leitstelle'):
        return False
    if first:
        _emit_meldungen(r, inc, v, 'KI-Leitstelle')
    return True


def ai_open_limit(r):
    """Höchstzahl gleichzeitig offener Einsätze, die die KI-Leitstelle anlegt."""
    limit = max(1, len(_crews(r))) * AI_MAX_OPEN_PER_PLAYER + AI_MAX_OPEN_EXTRA
    return max(1, min(AI_MAX_OPEN, limit))


def ai_incident_gap(r):
    """Sekunden bis zum nächsten KI-Einsatz: der ausgeloste Abstand, etwas kürzer je mehr GF-Fahrzeuge frei sind."""
    free = sum(1 for v in _crews(r) if _free(v))
    return r.get('ai_gap', AI_INCIDENT_MIN_GAP) / (1 + free / 2) / r.get('einsatz_haeufigkeit', 1)


def _ai_rng(r):
    """Zufall für den nächsten KI-Einsatz, abgeleitet aus Seed und Einsatzzähler des Raums.

    Kein random.Random im Raum ablegen: Räume werden als JSON gespeichert. So bleibt der Ablauf mit
    gleichem Seed reproduzierbar, auch über ein Speichern und Laden hinweg."""
    seed = r.setdefault('ai_seed', secrets.randbits(32))
    return random.Random(f'{seed}:{r["ai_seq"]}')


def _ki_szenario(r, rng):
    """Zufälliger Einsatz für KI-Leitstelle und Übungsnotrufe: (Titel, Ort, x, y) oder None."""
    taken = {tuple(i['pos']) for i in r['incidents'] if not i['closed']}
    taken |= {tuple(n['pos']) for n in r.get('notrufe', []) if n['state'] != 'beendet'}
    locations = [(name, x, y) for name, x, y in PLACES if safe_location((x, y)) and (x, y) not in taken]
    if not locations:
        return None
    name, x, y = rng.choice(locations)
    # Ortsbedingung der AAO: VEG nur an Feld/Wald, Schiene nur an einer Bahnstrecke (gibt es nicht).
    faktoren = r.get('stichwort_faktor', {})
    types = [(title, weight * stichwort_faktor(faktoren, ki_stichwort(title))) for title, weight in AI_INCIDENT_TYPES
             if aao.passt_zum_ort(aao.stichwort_aus_titel(title), name)]
    types = [t for t in types if t[1] > 0]
    if not types:
        return None  # alle passenden Stichworte in den Raumeinstellungen abgeschaltet
    title, _ = rng.choices(types, weights=[t[1] for t in types])[0]
    return title, name, x, y


def _ai_new_incident(r, now):
    rng = _ai_rng(r)
    szenario = _ki_szenario(r, rng)
    if not szenario:
        return False
    title, name, x, y = szenario
    inc = new_incident(title, name, [x, y], 'KI-Leitstelle', now, seed=f'{r["ai_seed"]}:{r["ai_seq"]}')
    r['incidents'].append(inc)
    statistik.zaehle('einsaetze_ki')
    _announce(r, 'incident', inc)
    r['ai_last'] = now
    r['ai_seq'] += 1
    r['ai_gap'] = rng.uniform(AI_INCIDENT_MIN_GAP, AI_INCIDENT_MAX_GAP)
    emit(r, 'KI-Leitstelle', f'Neuer Einsatz: {title} – {name}.')
    return True


# Übungsnotrufe (Spieler in der Leitstelle): Abstand in Sekunden, erster Anruf kurz nach dem Besetzen.
NOTRUF_ABSTAND = (70, 160)
NOTRUF_ERSTER = 15


def notrufe_aktiv(r):
    return bool(r['dispatcher']) and r.get('notrufe_an', True) and not r.get('einsatz_pause')


def _notrufe(r, now):
    """Mit Spieler in der Leitstelle gehen Übungsnotrufe ein (statt dass Einsätze von selbst entstehen)."""
    changed = False
    for n in [n for n in r.get('notrufe', []) if n['state'] != 'beendet']:
        if not r['dispatcher'] or (n['state'] == 'gespraech' and n['bei'] != r['dispatcher']):
            telefon.notruf_beenden(r, n, 'leitstelle_frei', now)
            changed = True
        elif n['state'] == 'klingelt' and now - n['seit'] > telefon.NOTRUF_WARTEN:
            telefon.notruf_beenden(r, n, 'nicht_angenommen', now)
            emit(r, 'Leitstelle', f'📞 Notruf auf Leitung {n["leitung"]} nicht angenommen – der Anrufer hat '
                                  'aufgelegt.', kind='telefon')
            changed = True
    if not notrufe_aktiv(r):
        r.pop('notruf_next', None)
        return changed
    naechster = r.setdefault('notruf_next', now + NOTRUF_ERSTER)
    aktiv = [n for n in r.get('notrufe', []) if n['state'] != 'beendet']
    if now < naechster or len(aktiv) >= telefon.NOTRUF_LEITUNGEN:
        return changed
    r['notruf_seq'] = r.get('notruf_seq', 0) + 1
    rng = random.Random(f'{r.setdefault("ai_seed", secrets.randbits(32))}:notruf:{r["notruf_seq"]}')
    r['notruf_next'] = now + rng.uniform(*NOTRUF_ABSTAND) / r.get('einsatz_haeufigkeit', 1)
    szenario = _ki_szenario(r, rng)
    if not szenario:
        return changed
    telefon.notruf_neu(r, szenario, rng, now)
    return True


def run_ai(r, now):
    # Ohne menschliche Leitstelle übernimmt die KI neue Einsätze und die Alarmierung.
    if not ai_dispatcher(r):
        return False
    changed = False
    open_incidents = [i for i in r['incidents'] if not i['closed']]
    waiting = sum(1 for i in open_incidents if not i['assigned'])
    # Pause (Raumeinstellung): keine neuen KI-Einsätze; laufende werden weiter bearbeitet.
    if (not r.get('einsatz_pause') and now - r['ai_last'] >= ai_incident_gap(r)
            and len(open_incidents) < ai_open_limit(r) and waiting < AI_MAX_WAITING):
        changed = _ai_new_incident(r, now)
    if not ki_leitstelle_aktiv(r):
        return changed  # KI-Leitstelle aus: Einsätze entstehen, alarmieren müssen die Spieler
    faktor = ki_faktor(r)
    open_incidents = [i for i in r['incidents'] if not i['closed']]
    if faktor > 1:
        # Abgeschwächt: Erstalarm erst KI_SCHWACH_ERSTALARM Sekunden nach dem neuen Einsatz.
        for inc in open_incidents:
            if not inc['assigned'] and 'ai_next' not in inc:
                inc['ai_next'] = now + KI_SCHWACH_ERSTALARM
    if not _crews(r) and ai_mode(r):
        # Allein ohne eigenes Fahrzeug: Feuerwehr-Einsätze bekommen die volle Alarmierung nach AAO
        # (KI-Besatzungen, Rettungsdienst inklusive). Reine RD-Einsätze laufen unten über den Bedarf.
        for inc in open_incidents:
            if aao.bekannt(inc.get('stichwort')):
                if inc['progress'] < AI_REINFORCE_BELOW and _ai_alarm_aao(r, inc, now):
                    changed = True
        open_incidents = [i for i in open_incidents if not aao.bekannt(i.get('stichwort'))]
    # Erst bekommt jeder offene Einsatz ein Fahrzeug, dann werden Einsätze bis zum Bedarf aufgefüllt –
    # nacheinander (höchstens eines je AI_DISPATCH_STEP Sekunden) und jeweils das nächstgelegene freie.
    for inc in open_incidents:
        if not inc['assigned'] and (faktor == 1 or now >= inc.get('ai_next', 0)):
            v = _ai_next_vehicle(r, inc, now)
            if v and ai_dispatch(r, inc, v, now):
                inc['ai_next'] = now + AI_DISPATCH_STEP * faktor
                changed = True
    for inc in open_incidents:
        if massnahmen.ist_katalog(inc) and inc['mn']['nachforderungen']:
            if _ai_nachforderung(r, inc, now):
                changed = True
            continue
        if (inc['assigned'] and inc['progress'] < AI_REINFORCE_BELOW and now >= inc.get('ai_next', 0)
                and missing_roles(r, inc)):
            v = _ai_next_vehicle(r, inc, now)
            if v and ai_dispatch(r, inc, v, now):
                inc['ai_next'] = now + AI_DISPATCH_STEP * faktor
                changed = True
    return changed


def _ai_nachforderung(r, inc, now):
    """KI-Leitstelle erfüllt eine Nachforderung nach NACHFORDERUNG_KI_DELAY Sekunden: Fahrzeug mit der
    geforderten Fähigkeit (game/flotte.py), zuerst Spielerfahrzeuge, sonst mit KI-Besatzung (auch im
    Mehrspielerbetrieb), jeweils das nächstgelegene."""
    if now - inc['mn'].get('nachgefordert', now) < NACHFORDERUNG_KI_DELAY * ki_faktor(r):
        return False
    changed = False
    for faehigkeit in massnahmen.offene_nachforderungen(inc, r['vehicles']):
        free = [v for v in r['vehicles'].values()
                if _free(v) and is_kfz(v) and v.get('org') != 'rd' and faehigkeit in _faehigkeiten(v)]
        free.sort(key=lambda v: (not v['owner'], _distance(v['base'], inc['pos'])))
        if free and ai_dispatch(r, inc, free[0], now):
            changed = True
    return changed


def ai_group_leaders(r, now):
    """KI-Fahrzeugführer starten Maßnahmen, wenn kein menschlicher GF am Fahrzeug sitzt.

    Im KI-Modus sofort. Im Mehrspielermodus erst nach UNATTENDED_DELAY Sekunden ohne Besitzer vor Ort
    (z. B. weil der GF die Verbindung verloren hat), damit der Einsatz nicht ewig offen bleibt."""
    if not ki_gf_aktiv(r):
        return False
    solo = is_solo(r)
    warten = UNATTENDED_DELAY * ki_faktor(r)
    changed = False
    for inc in r['incidents']:
        if inc['closed'] or inc['working'] or massnahmen.ist_katalog(inc):
            continue
        on_site = [r['vehicles'][vid] for vid in inc['assigned']
                   if vid in r['vehicles'] and r['vehicles'][vid]['phase'] == 'vorort'
                   and not r['vehicles'][vid]['owner'] and not released(r, r['vehicles'][vid])
                   and is_kfz(r['vehicles'][vid])]
        if solo and on_site:
            emit(r, 'KI-Gruppenführer', f'{inc["title"]}: Mannschaft beginnt Maßnahmen.')
        else:
            waited = [v for v in on_site
                      if now - max(v['phase_at'], v.get('unattended_since', 0)) >= warten]
            if not waited:
                continue
            emit(r, 'KI-Gruppenführer', f'KI übernimmt {waited[0]["call"]}: {inc["title"]} – '
                                        'Mannschaft beginnt Maßnahmen.')
        inc['working'] = True
        inc['updated'] = now
        changed = True
    return changed


def weather_work_factor(r):
    return WORK_FACTOR.get(r['weather'], 1)


def ensure_fleet(r):
    """Fehlende Fahrzeuge der Flotte nachrüsten (Sicherheitsnetz; gespeicherte Räume stellt sync_fleet um)."""
    for v in fleet_of(r):
        if v['id'] not in r['vehicles']:
            r['vehicles'][v['id']] = _fresh_vehicle(v)
        else:
            r['vehicles'][v['id']].setdefault('org', v['org'])


def update(r, now=None):
    """Spieltakt. Eigene Stichworte des Raums gelten währenddessen (game.aao.raum)."""
    with aao.raum(r.get('stichworte_eigen')):
        return _update(r, now)


def _update(r, now=None):
    now = time.time() if now is None else now
    ensure_fleet(r)
    changed = run_ai(r, now)
    if _notrufe(r, now):
        changed = True
    if r['weather_mode'] == 'auto' and now - r['weather_at'] > 150:
        r['weather'] = WEATHER[int(now // 150) % len(WEATHER)]
        r['weather_at'] = now
        emit(r, 'Wetterdienst', f'Wetterwechsel: {r["weather"]}.')
        changed = True
    for v in r['vehicles'].values():
        if v['phase'] not in ('anfahrt', 'rueckfahrt'):
            continue
        # Fahrten aus sehr alten Räumen ohne phase_until enden nach der alten Pauschale.
        if now < v.get('phase_until', v['phase_at'] + LEGACY_TRAVEL_TIME):
            continue
        # Anhänger und Abrollbehälter melden sich nicht selbst; sie kommen mit ihrem Zugfahrzeug an.
        talk = is_kfz(v)
        if v['phase'] == 'anfahrt':
            _stop(v, 'vorort', v.get('phase_to') or v['base'], now)
            if _manual(v):
                emit(r, v['call'], 'Einsatzstelle erreicht – bitte Status 4 geben.')
            else:
                v['status'] = 4
                if talk:
                    emit(r, v['call'], 'Status 4 – Einsatzstelle erreicht.')
        else:
            _stop(v, 'wache', v['base'], now)
            v['incident'] = None
            v['tank'] = float(massnahmen.tank_voll(v))  # auf der Wache wieder voll
            v.pop('vorbelastet', None)  # ausgeruht (siehe _alarm_unterwegs)
            if v.get('towing'):
                _decouple(r, v, now)
            if _coupled(r, v):
                # Abgestellt an der eigenen Wache; das Zugfahrzeug fährt allein weiter heim.
                r['vehicles'][v['towed_by']]['towing'] = None
            v['towed_by'] = None
            if _manual(v):
                emit(r, v['call'], 'Auf der Wache angekommen – bitte Status 2 geben.')
            else:
                v['status'] = 2
                if talk:
                    emit(r, v['call'], 'Status 2 – wieder einsatzbereit auf Wache.')
        changed = True
    if _return_waiting(r, now):
        changed = True
    # Alarmiertes Fahrzeug ohne Spieler (z. B. Verbindung verloren): KI-Besatzung rückt aus.
    for v in r['vehicles'].values():
        if v['phase'] == 'wache' and v['incident'] and not _manual(v) and not _coupled(r, v):
            inc = next((i for i in r['incidents'] if i['id'] == v['incident'] and not i['closed']), None)
            if inc:
                _depart(r, v, inc, now)
                emit(r, v['call'], 'Status 3 – KI-Besatzung rückt aus.')
            else:
                v['incident'] = None
                v.pop('alarmed_at', None)
            changed = True
    # Sprechwunsch ohne Spieler in der Leitstelle: die KI-Leitstelle antwortet nach kurzer Zeit.
    if ai_dispatcher(r):
        for v in r['vehicles'].values():
            if v.get('speak') and now - v['speak'] >= AI_SPEAK_DELAY and not _speaks_to_elw(r, v):
                v.pop('speak')
                v['speak_ok'] = now
                emit(r, 'KI-Leitstelle', f'{v["call"]}: Sprechaufforderung (J) – bitte sprechen.')
                changed = True
    if ai_group_leaders(r, now):
        changed = True
    for inc in r['incidents']:
        if inc['closed']:
            continue
        if inc.get('pause_seit'):
            inc['updated'] = now  # Maßnahmen pausiert: Lage und Fortschritt stehen still
            continue
        if massnahmen.ist_katalog(inc):
            _progress_katalog(r, inc, now)
            changed = True
        elif inc['working'] and _progress_incident(r, inc, now):
            changed = True
    if changed:
        _prune_incidents(r)
        r['rev'] += 1


def _prune_incidents(r):
    """Alle offenen Einsätze behalten, von den abgeschlossenen nur die zuletzt beendeten."""
    keep = {id(i) for i in _latest_closed(r['incidents'], KEEP_CLOSED)}
    r['incidents'] = [i for i in r['incidents'] if not i['closed'] or id(i) in keep]


def _latest_closed(incidents, count):
    closed = [i for i in incidents if i['closed']]
    closed.sort(key=lambda i: i.get('closed_at', 0))
    return closed[-count:] if count else []


def _progress_incident(r, inc, now):
    changed = False
    # Gearbeitet wird mit Löschfahrzeugen/DLK; reine RD-Einsätze mit RTW/NEF.
    working_roles = {'fw', 'dlk'} if einsaetze.bedarf(inc).get('fw') else {'rtw', 'nef'}
    active = [r['vehicles'][vid] for vid in inc['assigned']
              if vid in r['vehicles'] and r['vehicles'][vid]['phase'] == 'vorort'
              and not released(r, r['vehicles'][vid])
              and rolle(r['vehicles'][vid]) in working_roles]
    if active:
        elapsed = now - inc.get('updated', now)
        # Kleine Einsätze sind schnell erledigt, große dauern länger; mit Drehleiter löscht es sich schneller.
        speed = min(3.5, 1.2 + len(active) * .55) * weather_work_factor(r) * einsaetze.dauer(inc)
        if any(rolle(v) == 'dlk' for v in active) and einsaetze.info(inc)['category'] == 'brand':
            speed *= DLK_BONUS
        inc['progress'] = min(100, inc['progress'] + elapsed * speed)
        changed = True
        for section in inc.get('sections', {}).values():
            present = sum(1 for vid in section['vehicles']
                          if vid in r['vehicles'] and r['vehicles'][vid]['phase'] == 'vorort'
                          and not released(r, r['vehicles'][vid]))
            if present:
                section_speed = min(3, 0.8 + present * .55) * weather_work_factor(r)
                section['progress'] = min(100, section.get('progress', 0) + elapsed * section_speed)
    inc['updated'] = now
    if inc['progress'] >= 100:
        _finish_incident(r, inc, now, 'abgearbeitet')
        changed = True
    return changed


def _ki_fahrzeuge(r, inc, now):
    """Unbesetzte Fahrzeuge vor Ort, für die der KI-GF Maßnahmen wählt (wie ai_group_leaders)."""
    if not ki_gf_aktiv(r):
        return []
    on_site = [v for v in massnahmen.vor_ort(inc, r['vehicles']) if not v['owner']]
    if is_solo(r):
        return on_site
    warten = UNATTENDED_DELAY * ki_faktor(r)
    waited = [v for v in on_site if now - max(v['phase_at'], v.get('unattended_since', 0)) >= warten]
    for v in waited:
        if v['id'] not in inc['mn']['ki_fz']:
            inc['mn']['ki_fz'].append(v['id'])
            emit(r, 'KI-Gruppenführer', f'KI übernimmt {v["call"]}: {inc["title"]}.')
    return waited


def _progress_katalog(r, inc, now):
    """Katalog-Einsatz: Lage und Maßnahmen fortschreiben, KI-GF entscheiden lassen, bei Erfolg abschließen."""
    for author, message in massnahmen.tick(inc, r['vehicles'], now, r['weather'], weather_work_factor(r)):
        # Meldungen der Einsatzleitung nennen den Ort, Fahrzeugmeldungen erkennt man am Funkrufnamen.
        emit(r, author, f'{inc["address"]}: {message}' if author == 'Einsatzleitung' else message)
    if not massnahmen.fertig(inc):
        for author, message in massnahmen.ki_waehlen(inc, _ki_fahrzeuge(r, inc, now), now,
                                                     weather_work_factor(r)):
            emit(r, author, message)
        inc['progress'] = massnahmen.fortschritt(inc)
    if massnahmen.fertig(inc):
        _finish_incident(r, inc, now, 'abgearbeitet')
        emit(r, 'Leitstelle', massnahmen.bilanz_text(inc))


def _finish_incident(r, inc, now, word, abgebrochen=False):
    """Einsatz abschließen, Abschnitte leeren, Fahrzeuge freigeben und „Einsatz … {word}“ melden.

    Fahrzeuge auf Anfahrt und mit KI-Besatzung fahren sofort heim. Spielerfahrzeuge an der Einsatzstelle
    bleiben dort frei stehen, bis ihr GF „Zurück zur Wache“ (oder Status 1) meldet; nach RETURN_DELAY
    Sekunden fahren sie von selbst (siehe _return_waiting)."""
    if massnahmen.ist_katalog(inc):
        # Katalog-Einsätze bekommen ihre Einsatzbilanz; der Maßnahmen-Zustand wird danach nicht mehr gebraucht.
        inc['bilanz'] = massnahmen.bilanz(inc, now, abgebrochen)
        del inc['mn']
    inc.update(closed=True, progress=100, closed_at=now)
    for section in inc.get('sections', {}).values():
        section['vehicles'] = []
    waiting = False
    for vid in inc['assigned']:
        v = r['vehicles'].get(vid)
        if not v or v['incident'] != inc['id'] or _coupled(r, v):
            continue
        if v['phase'] == 'wache':
            # Alarmiert, aber noch nicht ausgerückt (Status 3 fehlt): bleibt einfach auf der Wache.
            v['incident'] = None
            v.pop('alarmed_at', None)
            if v.get('towing'):
                _decouple(r, v, now)
            continue
        if v['phase'] not in ('anfahrt', 'vorort'):
            continue
        if v['phase'] == 'vorort' and v['owner']:
            v.setdefault('released_at', now)
            waiting = True
        else:
            _send_home(r, v, now)
    tail = 'Einsatzstelle frei, Fahrzeuge melden Rückfahrt.' if waiting else 'Rückfahrt eingeleitet.'
    emit(r, 'Leitstelle', f'Einsatz {inc["title"]} {word} – {tail}')


def released(r, v):
    """Steht das Fahrzeug frei an der Einsatzstelle (Maßnahmen abgeschlossen oder Einsatz beendet)?"""
    if v['phase'] != 'vorort':
        return False
    if v.get('released_at') is not None:
        return True
    inc = next((i for i in r['incidents'] if i['id'] == v['incident']), None)
    return inc is None or inc['closed']


def _return_waiting(r, now):
    """Freie Fahrzeuge an der Einsatzstelle fahren heim, wenn kein Spieler sie führt oder der GF zu lange wartet.
    Ein angekoppelter Anhänger fährt mit seinem Zugfahrzeug (_send_home), nicht allein."""
    changed = False
    for v in r['vehicles'].values():
        if not released(r, v) or _coupled(r, v):
            continue
        since = v.get('released_at', v['phase_at'])
        if v['owner'] and now - since < RETURN_DELAY:
            continue
        _send_home(r, v, now)  # Spielerfahrzeuge behalten ihren Status, den gibt der GF selbst
        emit(r, v['call'], 'Einsatzstelle verlassen, Rückfahrt zur Wache.' if _manual(v)
             else 'Status 1 – Einsatzstelle verlassen, Rückfahrt zur Wache.')
        changed = True
    return changed


def _send_home(r, v, now):
    """Rückfahrt ab der aktuellen Position.

    Bricht die Anfahrt ab, fährt das Fahrzeug den bisherigen Weg zurück, mit demselben Tempo je
    Abschnitt, braucht also so lange, wie es schon gefahren ist. Vom Einsatzort aus geht es über
    den schnellsten Weg heim (ohne Ausrückzeit)."""
    towed = r['vehicles'].get(v.get('towing') or '')
    if v['phase'] == 'anfahrt':
        route, times = _timeline(v)
        elapsed = min(times[-1], max(times[0], now - v['phase_at']))
        here, walked = strassen.at_time(route, times, elapsed)
        passed = times[:len(walked) - 1]  # Zeitpunkte der schon erreichten Wegpunkte
        back = walked[::-1]
        back_times = [0] + [round(elapsed - t, 2) for t in reversed(passed)]
        if len(back) == 1:
            back, back_times = [here, here], [0, 0]
    else:
        start = vehicle_position(v, now)
        if towed and tuple(towed['base']) != tuple(v['base']):
            # Fremder Anhänger (Abrollbehälter eines LZ auf dem WLF von LZ 6): erst dort abstellen, dann heim.
            drop = plan_legs(r, v, [(start, towed['base'], True)])
            _start_trip(towed, 'rueckfahrt', *drop, now)
            towed['status'] = 1
            back, back_times = plan_legs(r, v, [(start, towed['base'], True), (towed['base'], v['base'], False)])
            towed = None
        else:
            back, back_times = plan_trip(r, v, start, v['base'])
    _start_trip(v, 'rueckfahrt', back, back_times, now)
    if not _manual(v):
        v['status'] = 1
    if towed:
        _follow(towed, v)
        towed['status'] = 1


def _snapshot_incident(r, inc, now):
    if not inc['closed']:
        shown = {key: value for key, value in inc.items() if key != 'mn'}  # Variante erst nach dem Erkunden
        if massnahmen.ist_katalog(inc):
            shown['massnahmen'] = massnahmen.snapshot(inc, r['vehicles'], now)
        # Voraussichtliche Fahrzeit je alarmierbarem Fahrzeug (auch Status 1 ab seiner Position), damit die
        # Leitstelle beim Alarmieren abwägen kann.
        etas = {v['id']: round(t) for v in r['vehicles'].values() if alarmable(r, v)
                and (t := alarm_eta(r, v, inc['pos'], now)) is not None}
        return {**shown, **einsaetze.info(inc), 'need': needed_vehicles(inc), 'ai_crew_block': ai_crew_block(r, inc),
                'eta': etas, 'patienten': monitor.snapshot(inc, now), 'notarzt': nef_vor_ort(r, inc)}
    return {**{key: value for key, value in inc.items() if key not in ('sections', 'patienten')}, **einsaetze.info(inc)}


# Felder, die das Frontend für ein Fahrzeug auf der Wache nicht braucht (Position = Wache).
_AT_STATION = ('phase_at', 'phase_from', 'phase_to', 'phase_until', 'phase_route', 'phase_times',
               'unattended_since')
# Ein angehängter Anhänger fährt die Route seines Zugfahrzeugs; das Frontend zeichnet ihn am Zugfahrzeug.
_TOWED = ('phase_from', 'phase_to', 'phase_route', 'phase_times')


def _snapshot_vehicle(v, full):
    """Fahrzeug für das Frontend: leere Felder und Wegdaten, die es nicht braucht, fallen weg.
    Die festen Felder (STATIC_KEYS) nur, wenn full – sonst hat das Frontend sie schon."""
    skip = set() if full else set(STATIC_KEYS)
    if v.get('phase') == 'wache':
        skip.update(_AT_STATION)
    if v.get('towed_by'):
        skip.update(_TOWED)
    shown = {key: value for key, value in v.items() if key not in skip and value is not None}
    # Tank (Liter): nur wenn nicht voll, gerundet – das Frontend nimmt sonst „voll“ an (state.tank_voll).
    if 'tank' in shown:
        if shown['tank'] >= massnahmen.tank_voll(v):
            del shown['tank']
        else:
            shown['tank'] = round(shown['tank'])
    return shown


def snapshot(r, now=None, fleet_rev=None):
    """Zustand für das Frontend. fleet_rev: Stand der festen Fahrzeugdaten, den das Frontend schon hat.
    Stimmt er mit dem Raum überein, fehlen Rufname, Typ, Wache usw. (spart bei 78 Fahrzeugen viel pro Abfrage)."""
    now = time.time() if now is None else now
    shown = {id(i) for i in _latest_closed(r['incidents'], SNAPSHOT_CLOSED)}
    full = fleet_rev != r.get('fleet_rev', 0)
    return {
        'server_time': now,
        'players': [{'id': p['id'], 'name': p['name'], 'vehicle': p['vehicle'], 'role': p['role']}
                    for p in r['players'].values()],
        'vehicles': [_snapshot_vehicle(v, full) for v in r['vehicles'].values()],
        'fleet_rev': r.get('fleet_rev', 0),
        'fleet_full': full,
        'incidents': [_snapshot_incident(r, i, now) for i in r['incidents'] if not i['closed'] or id(i) in shown],
        'radio': r['radio'][-100:],
        'rev': r['rev'],
        'dispatcher': r['dispatcher'],
        'ai_mode': ai_mode(r),
        'ai_dispatcher': ai_dispatcher(r),
        'admin': r['admin'],
        'discord_alarm': bool(r.get('discord_alarm_webhook')),
        'channels': r['channels'],
        'aao_eigen': r.get('aao', {}),
        'stichworte_eigen': r.get('stichworte_eigen', {}),
        'stichwort_faktor': rd_faktoren_umstellen(r.get('stichwort_faktor', {})),
        'einsatz_pause': bool(r.get('einsatz_pause')),
        'ki_leitstelle': r.get('ki_leitstelle', True), 'ki_gf': r.get('ki_gf', True), 'ki_stufe': ki_stufe(r),
        'ki_nach_spielern': r.get('ki_nach_spielern', KI_NACH_SPIELERN),
        'ki_leitstelle_aktiv': ki_leitstelle_aktiv(r), 'einsatz_haeufigkeit': r.get('einsatz_haeufigkeit', 1),
        'roles': r['roles'],
        'notrufe': telefon.notrufe_snapshot(r, now, {pid: p['name'] for pid, p in r['players'].items()}),
        'notrufe_an': r.get('notrufe_an', True),
        'weather': r['weather'],
        'tank_voll': {kind: tank for kind in {v['kind'] for v in r['vehicles'].values()}
                      if (tank := massnahmen.tank_voll({'kind': kind}))},
        'weather_mode': r['weather_mode'],
        'drive_slowdown': drive_slowdown(r),
        'work_factor': weather_work_factor(r),
        'complete_min': COMPLETE_MIN,
        'complete_all': COMPLETE_ALL,
        'return_delay': RETURN_DELAY,
    }


# ------------------------------------------------------------------ Aktionen

def handle(r, data, account_id, account_name, is_developer, now):
    """Führt eine /api-Aktion aus und liefert die Antwort als dict.

    Der Aufrufer hat clean_offline und update bereits ausgeführt. Eigene Stichworte des Raums gelten."""
    with aao.raum(r.get('stichworte_eigen')):
        return _handle(r, data, account_id, account_name, is_developer, now)


def _handle(r, data, account_id, account_name, is_developer, now):
    action = data.get('action')
    if action == 'join':
        return _join(r, account_id, account_name, now)
    pid = str(data.get('id', ''))
    p = r['players'].get(pid)
    if not p or p['account'] != account_id:
        raise ValueError('Sitzung abgelaufen – bitte neu beitreten')
    p['last'] = now
    fleet_rev = data.get('fleet_rev')
    if action == 'state':
        return {'state': snapshot(r, now, fleet_rev)}
    if action == 'settings':
        _settings(r, pid, data, now)
        emit(r, 'System', 'Raumeinstellungen aktualisiert.')
        r['rev'] += 1
        return {'state': snapshot(r, now, fleet_rev)}
    if action == 'voice_signal':
        return _voice_signal(r, pid, data)
    if action == 'aao':
        return _aao(r, pid, data)
    if action == 'voice_poll':
        since = max(0, to_int(data.get('since', 0), 'Nachrichtennummer'))
        messages = [m for m in r['voice_messages'] if m['to'] == pid and m['seq'] > since]
        return {'messages': messages, 'seq': r['voice_seq'], 'players': snapshot(r, now)['players']}
    handler = ACTIONS.get(action)
    if handler is None:
        raise ValueError('Unbekannte Aktion')
    if handler(r, pid, p, data, now, is_developer) is not UNCHANGED:
        r['rev'] += 1
    return {'state': snapshot(r, now, fleet_rev)}


def _join(r, account_id, name, now):
    pid = secrets.token_urlsafe(18)
    if not r['admin']:
        r['admin'] = pid
    r['players'][pid] = {'id': pid, 'account': account_id, 'name': name, 'vehicle': None, 'role': 'none',
                         'last': now}
    emit(r, 'System', f'{name} ist beigetreten.')
    r['rev'] += 1
    return {'id': pid, 'state': snapshot(r, now)}


def _settings(r, pid, data, now):
    if pid != r['admin']:
        raise ValueError('Nur die Raumverwaltung darf Einstellungen ändern')
    kind = str(data.get('kind', ''))
    if kind == 'vehicle':
        v = r['vehicles'].get(str(data.get('vehicle', '')))
        if not v:
            raise ValueError('Fahrzeug fehlt')
        call = str(data.get('call', '')).strip()[:55]
        # Anhänger und Abrollbehälter haben keine Sitzplätze.
        seats = to_int(data.get('seats', 9), 'Sitzplätze') if is_kfz(v) else 0
        if not call or (is_kfz(v) and not 1 <= seats <= 12):
            raise ValueError('Ungültige Fahrzeugdaten')
        v['call'] = call
        v['seats'] = seats
        r['fleet_rev'] = r.get('fleet_rev', 0) + 1
    elif kind == 'aao':
        # Eigene AAO-Regel für ein Stichwort in diesem Raum; leer oder gleich dem Standard = Standard.
        stichwort = aao.normalisiere(data.get('stichwort'))
        if stichwort not in aao.STICHWORTE:
            raise ValueError('Unbekanntes Stichwort')
        text = str(data.get('alarm', '')).strip()
        eigene = r.setdefault('aao', {})
        if not text or text == aao.STICHWORTE[stichwort]['alarm']:
            eigene.pop(stichwort, None)
        else:
            eigene[stichwort] = aao.pruefe_regel(text)
    elif kind == 'stichwort_eigen':
        eigene = r.setdefault('stichworte_eigen', {})
        if data.get('loeschen') is True:
            key = next((k for k in eigene if aao._compact(k) == aao._compact(data.get('stichwort'))), None)
            if not key:
                raise ValueError('Eigenes Stichwort nicht gefunden')
            del eigene[key]
            emit(r, 'System', f'Eigenes Stichwort {key} gelöscht.')
        else:
            key, werte = pruefe_eigenes_stichwort(data, eigene)
            if key not in eigene and len(eigene) >= EIGENE_STICHWORTE_MAX:
                raise ValueError(f'Höchstens {EIGENE_STICHWORTE_MAX} eigene Stichworte je Raum')
            neu = key not in eigene
            eigene[key] = werte
            emit(r, 'System', f'Eigenes Stichwort {key} · {werte["name"]} {"angelegt" if neu else "geändert"}.')
    elif kind == 'fahrzeug_neu':
        eigene = r.setdefault('fahrzeuge_eigen', {})
        if len(eigene) >= EIGENE_FAHRZEUGE_MAX:
            raise ValueError(f'Höchstens {EIGENE_FAHRZEUGE_MAX} eigene Fahrzeuge je Raum')
        werte = pruefe_eigenes_fahrzeug(data)
        r['fahrzeug_seq'] = r.get('fahrzeug_seq', 0) + 1
        vid = f'{EIGENE_PREFIX}{r["fahrzeug_seq"]}'
        eigene[vid] = werte
        r['vehicles'][vid] = new_vehicle(r, vid)
        r['fleet_rev'] = r.get('fleet_rev', 0) + 1
        emit(r, 'System', f'Neues Fahrzeug {werte["call"]} ({werte["typ"]}, {aao.kurz(werte["einheit"])}) in Dienst.')
    elif kind == 'fahrzeug_loeschen':
        vid = str(data.get('vehicle', ''))
        eigene = r.get('fahrzeuge_eigen') or {}
        v = r['vehicles'].get(vid)
        if vid not in eigene or not v:
            raise ValueError('Nur eigene Fahrzeuge lassen sich löschen')
        if not _free(v) or v.get('owner'):
            raise ValueError('Das Fahrzeug ist im Einsatz oder besetzt – erst wenn es frei auf der Wache steht')
        del eigene[vid]
        sync_fleet(r)  # nimmt es auch aus abgeschlossenen Einsätzen heraus
        emit(r, 'System', f'Fahrzeug {v["call"]} außer Dienst gestellt.')
    elif kind == 'pause':
        paused = data.get('paused')
        if not isinstance(paused, bool):
            raise ValueError('Pause: ja oder nein fehlt')
        if paused != bool(r.get('einsatz_pause')):
            r['einsatz_pause'] = paused
            if not paused:
                r['ai_last'] = now  # nach dem Fortsetzen nicht sofort einen Einsatz nachholen
            emit(r, 'System', 'Neue Einsätze sind pausiert. Laufende Einsätze gehen weiter.' if paused
                 else 'Neue Einsätze laufen wieder.')
    elif kind == 'ki':
        # KI-Leitstelle und KI-Gruppenführer an/aus, Häufigkeit neuer Einsätze (Regler).
        neu = {}
        for key in ('ki_leitstelle', 'ki_gf', 'ki_nach_spielern', 'notrufe_an'):
            if key in data:
                if not isinstance(data[key], bool):
                    raise ValueError('KI: an oder aus fehlt')
                neu[key] = data[key]
        if 'haeufigkeit' in data:
            h = data['haeufigkeit']
            if isinstance(h, bool) or h not in EINSATZ_HAEUFIGKEITEN:
                raise ValueError('Ungültige Einsatz-Häufigkeit')
            neu['einsatz_haeufigkeit'] = h
        if not neu:
            raise ValueError('KI-Einstellung fehlt')
        texte = []
        for key, an, aus in (('ki_leitstelle', 'KI-Leitstelle an', 'KI-Leitstelle aus'),
                             ('ki_gf', 'KI-Gruppenführer an', 'KI-Gruppenführer aus'),
                             ('ki_nach_spielern', 'KI passt sich der Spielerzahl an',
                              'KI immer voll, unabhängig von der Spielerzahl'),
                             ('notrufe_an', 'Übungsnotrufe für die Leitstelle an',
                              'Übungsnotrufe für die Leitstelle aus')):
            if key in neu and neu[key] != r.get(key, KI_NACH_SPIELERN if key == 'ki_nach_spielern' else True):
                r[key] = neu[key]
                texte.append(an if neu[key] else aus)
        if 'einsatz_haeufigkeit' in neu and neu['einsatz_haeufigkeit'] != r.get('einsatz_haeufigkeit', 1):
            r['einsatz_haeufigkeit'] = neu['einsatz_haeufigkeit']
            texte.append(f'Häufigkeit neuer Einsätze: {HAEUFIGKEIT_NAME[neu["einsatz_haeufigkeit"]]}')
        if texte:
            emit(r, 'System', ' · '.join(texte) + '.')
    elif kind == 'stichworte':
        # Häufigkeit je Stichwort für die KI-Leitstelle; 1 (normal) wird nicht gespeichert.
        faktoren = data.get('faktoren')
        if not isinstance(faktoren, dict):
            raise ValueError('Stichwort-Einstellung fehlt')
        erlaubt = {entry['key'] for entry in ki_stichworte()}
        neu = {}
        for key, faktor in faktoren.items():
            if key in RD_ALT:
                continue  # alter Schalter aus einem gespeicherten Raum; die RD-Stichwörter stehen einzeln dabei
            if key not in erlaubt:
                raise ValueError(f'Unbekanntes Stichwort „{str(key)[:20]}“')
            if isinstance(faktor, bool) or faktor not in STICHWORT_FAKTOREN:
                raise ValueError('Ungültige Häufigkeit')
            if faktor != 1:
                neu[key] = faktor
        if len(erlaubt - {k for k, f in neu.items() if f == 0}) == 0:
            raise ValueError('Mindestens ein Stichwort muss eingeschaltet bleiben.')
        r['stichwort_faktor'] = neu
    elif kind == 'channels':
        channels = data.get('channels')
        if not isinstance(channels, list) or not 1 <= len(channels) <= 8:
            raise ValueError('1–8 Kanäle erforderlich')
        channels = [str(c).strip()[:35] for c in channels]
        if not all(channels) or len(set(channels)) != len(channels):
            raise ValueError('Kanalnamen ungültig')
        r['channels'] = channels
    elif kind == 'roles':
        role = str(data.get('role', ''))
        enabled = data.get('enabled')
        if role not in r['roles'] or not isinstance(enabled, bool):
            raise ValueError('Rolle ungültig')
        r['roles'][role] = enabled
    elif kind == 'discord_alarm':
        # Webhook für den Discord-Alarmkanal dieses Raums; leer = entfernen. Die Adresse bleibt auf dem Server,
        # der Snapshot zeigt nur, ob eine eingetragen ist.
        url = str(data.get('url', '')).strip()
        if not url:
            r.pop('discord_alarm_webhook', None)
        elif DISCORD_WEBHOOK_RE.fullmatch(url):
            r['discord_alarm_webhook'] = url
        else:
            raise ValueError('Das ist keine Discord-Webhook-Adresse (https://discord.com/api/webhooks/…)')
    elif kind == 'discord_test':
        if not r.get('discord_alarm_webhook'):
            raise ValueError('Zuerst eine Webhook-Adresse speichern')
        alarm_hook(r.get('code'), {'type': 'test', 'incident': 'test', 'title': 'Testalarm', 'address': '',
                                   'creator': r['players'][pid]['name'], 'icon': '✅', 'size': 'klein',
                                   'recommendation': '', 'webhook': r['discord_alarm_webhook']})
    elif kind == 'weather':
        mode = str(data.get('mode', ''))
        weather = str(data.get('weather', ''))
        if mode not in ('auto', 'manual') or weather not in WEATHER:
            raise ValueError('Wetter ungültig')
        r['weather_mode'] = mode
        r['weather'] = weather
        r['weather_at'] = now
    else:
        raise ValueError('Unbekannte Einstellung')


def _voice_signal(r, pid, data):
    target = str(data.get('to', ''))
    payload = data.get('signal')
    if target not in r['players'] or target == pid:
        raise ValueError('Empfänger nicht online')
    if not isinstance(payload, dict) or payload.get('type') not in VOICE_SIGNALS:
        raise ValueError('Ungültiges Funksignal')
    if len(json.dumps(payload)) > 9000:
        raise ValueError('Signal zu groß')
    r['voice_seq'] += 1
    r['voice_messages'].append({'seq': r['voice_seq'], 'from': pid, 'to': target, 'signal': payload})
    r['voice_messages'] = r['voice_messages'][-350:]
    return {'ok': True}


def _require_dispatcher(r, pid, message=DISPATCHER_ONLY):
    if r['dispatcher'] != pid:
        raise ValueError(message)


def _open_incident(r, data):
    inc = _find_incident(r, data)
    if not inc or inc['closed']:
        raise ValueError('Einsatz nicht verfügbar')
    return inc


def _find_incident(r, data):
    wanted = str(data.get('incident', ''))
    return next((x for x in r['incidents'] if x['id'] == wanted), None)


def _take_ls(r, pid, p, data, now, is_developer):
    if not r['roles']['leitstelle']:
        raise ValueError('Leitstellenrolle gesperrt')
    if p['role'] == 'gf':
        raise ValueError('Bitte zuerst das Fahrzeug verlassen')
    previous_id = r['dispatcher']
    if previous_id == pid:
        return UNCHANGED
    if previous_id:
        if not is_developer or data.get('replace_dispatcher') != previous_id:
            raise ValueError('Leitstelle ist bereits besetzt')
        previous = r['players'][previous_id]
        previous['role'] = 'none'
        message = f'{p["name"]} übernimmt die Leitstelle von {previous["name"]}.'
    else:
        message = f'{p["name"]} übernimmt die Leitstelle.'
    r['dispatcher'] = pid
    p['role'] = 'ls'
    emit(r, 'System', message)


def _leave_ls(r, pid, p, data, now, is_developer):
    if r['dispatcher'] != pid:
        raise ValueError('Du besetzt die Leitstelle nicht')
    r['dispatcher'] = None
    p['role'] = 'none'
    emit(r, 'System', f'{p["name"]} verlässt die Leitstelle.')


def _claim(r, pid, p, data, now, is_developer):
    if not r['roles']['gf']:
        raise ValueError('GF-Rolle gesperrt')
    if p['role'] == 'ls':
        raise ValueError('Leitstelle zuerst verlassen')
    v = r['vehicles'].get(str(data.get('vehicle', '')))
    if not v:
        raise ValueError('Fahrzeug fehlt')
    if not is_kfz(v):
        raise ValueError('Anhänger und Abrollbehälter fahren nur mit einem Zugfahrzeug – bitte ein Kfz übernehmen')
    if v['owner'] and v['owner'] != pid:
        raise ValueError('Fahrzeug ist bereits besetzt')
    if p['vehicle'] and r['vehicles'][p['vehicle']]['phase'] != 'wache':
        raise ValueError('Wechsel nur auf Wache möglich')
    if v['phase'] != 'wache':
        raise ValueError('Fahrzeug ist unterwegs')
    if p['vehicle']:
        r['vehicles'][p['vehicle']]['owner'] = None
    v['owner'] = pid
    p['vehicle'] = v['id']
    p['role'] = 'gf'
    emit(r, 'System', f'{p["name"]} besetzt {v["call"]}.')


def _release(r, pid, p, data, now, is_developer):
    if not p['vehicle']:
        return
    v = r['vehicles'][p['vehicle']]
    if v['phase'] != 'wache' or v['incident']:
        raise ValueError('Im Einsatz nicht aussteigen')
    v['owner'] = None
    p['vehicle'] = None
    p['role'] = 'none'
    emit(r, 'System', f'{p["name"]} verlässt {v["call"]}.')


def _status(r, pid, p, data, now, is_developer):
    if p['role'] != 'gf' or not p['vehicle']:
        raise ValueError('Bitte Fahrzeug übernehmen')
    v = r['vehicles'][p['vehicle']]
    status = to_int(data.get('status', 0), 'Status')
    if status not in range(1, 7):
        raise ValueError('Ungültiger Status')
    if status == 5:
        # Sprechwunsch: ändert den Fahrzeugstatus nicht, die Leitstelle antwortet mit Sprechaufforderung.
        v['speak'] = now
        v.pop('speak_ok', None)
        emit(r, v['call'], f'Status 5 – Sprechwunsch ({p["name"]}).')
        return
    alarmed = v['phase'] == 'wache' and v['incident']
    if status == 3 and not (v['incident'] and v['phase'] in ('wache', 'anfahrt')):
        raise ValueError('Status 3 nur nach einer Alarmierung')
    if status == 4 and v['phase'] != 'vorort':
        raise ValueError('Status 4 erst an der Einsatzstelle')
    if status in (2, 6) and (v['phase'] != 'wache' or v['incident']):
        raise ValueError(f'Status {status} nur auf der Wache ohne Einsatz')
    if status == 1 and (v['phase'] == 'anfahrt' or alarmed):
        raise ValueError('Status 1 nicht während der Anfahrt')
    if v['phase'] == 'vorort' and status == 1:
        # „Frei über Funk“ an der Einsatzstelle heißt: Einsatzstelle verlassen, zurück zur Wache.
        return _return_home(r, pid, p, data, now, is_developer)
    v['status'] = status
    if status == 3 and v['phase'] == 'wache':
        inc = next((i for i in r['incidents'] if i['id'] == v['incident'] and not i['closed']), None)
        if not inc:
            v['incident'] = None
            raise ValueError('Einsatz ist bereits beendet')
        _depart(r, v, inc, now)
        emit(r, v['call'], f'Status 3 – rückt aus ({p["name"]}).')
        return
    emit(r, v['call'], f'Status {status} – {p["name"]}.')


def _speaks_to_elw(r, v):
    """ELW mit Spieler, der für dieses Fahrzeug die Kommunikation führt (nicht für den ELW selbst)."""
    inc = next((i for i in r['incidents'] if i['id'] == v.get('incident') and not i['closed']), None)
    elw = leader(r, inc) if inc else None
    return elw if elw and elw is not v and elw['owner'] else None


def _is_leader(r, p, inc):
    """Spieler sitzt auf dem ELW, der diesen Einsatz leitet."""
    elw = leader(r, inc)
    return bool(elw and p.get('vehicle') == elw['id'] and elw['owner'] == p['id'])


def _speak(r, pid, p, data, now, is_developer):
    """Sprechaufforderung (J) auf einen Sprechwunsch (Status 5).

    Führt ein ELW die Gesamteinsatzleitung, sprechen die Fahrzeuge seines Einsatzes mit ihm, und er
    beantwortet ihre Sprechwünsche. Die Leitstelle beantwortet alle übrigen (auch den des ELW)."""
    v = r['vehicles'].get(str(data.get('vehicle', '')))
    if not v or not v.get('speak'):
        raise ValueError('Kein Sprechwunsch von diesem Fahrzeug')
    elw = _speaks_to_elw(r, v)
    if elw:
        if p.get('vehicle') != elw['id']:
            raise ValueError(f'Kommunikation läuft über die Einsatzleitung ({elw["call"]})')
        author = elw['call']
    else:
        _require_dispatcher(r, pid)
        author = 'Leitstelle'
    v.pop('speak', None)
    v['speak_ok'] = now
    emit(r, author, f'{v["call"]}: Sprechaufforderung (J) – bitte sprechen.')


def _elw_take(r, pid, p, data, now, is_developer):
    """GF auf einem ELW übernimmt einen offenen Einsatz – immer nur einen."""
    if p['role'] != 'gf' or not p['vehicle']:
        raise ValueError('Zuerst einen ELW übernehmen')
    v = r['vehicles'][p['vehicle']]
    if rolle(v) != 'elw':
        raise ValueError('Nur ein ELW kann die Einsatzleitung übernehmen')
    if not _free(v):
        raise ValueError('Der ELW leitet bereits einen Einsatz – erst nach dessen Ende ein neuer')
    inc = _open_incident(r, data)
    alarm(r, inc, v, now)


def _incident(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid)
    title = str(data.get('title', '')).strip()[:90]
    address = str(data.get('address', '')).strip()[:120]
    if not title or not address:
        raise ValueError('Stichwort und Einsatzort erforderlich')
    pos = locate(address)
    if not safe_location(pos):
        raise ValueError('An dieser Stelle liegt eine Feuerwache oder ein Gerätehaus – anderen Einsatzort wählen')
    notruf = telefon.notruf_finden(r, data['notruf'], 'gespraech') if data.get('notruf') else None
    if notruf and notruf['bei'] != pid:
        raise ValueError('Dieses Gespräch führt jemand anderes')
    inc = new_incident(title, address, pos, p['name'], now)
    if notruf:
        telefon.notruf_ins_tagebuch(notruf, inc, p['name'], data.get('notiz'))
        telefon.notruf_beenden(r, notruf, 'einsatz', now)
    r['incidents'].append(inc)
    statistik.zaehle('einsaetze_spieler')
    _announce(r, 'incident', inc)
    emit(r, 'Leitstelle', f'Neuer Einsatz: {inc["title"]} – {address}.')
    _alarm_aao_auswahl(r, inc, data.get('vehicles'), now)


def _alarm_aao_auswahl(r, inc, ids, now):
    """Von der Leitstelle übernommene AAO-Auswahl alarmieren; Bedarf und virtuelle Kräfte laut AAO.

    Die Leitstelle wählt bewusst aus: Unbesetzte Fahrzeuge (KI-Besatzung) sind hier ohne die Sperre aus
    ai_crew_block erlaubt. Danach gilt die Zahl der AAO-Pflichtfahrzeuge als Bedarf."""
    v = aao_vorschlag(r, inc, inc.get('stichwort'), inc['address'])
    if v:
        inc['aao_soll'] = len(_aktiv(r, inc)) + sum(
            1 for x in v['fahrzeuge'] + v['fehlt'] if not x['optional'] and x.get('status') != 'alarmiert')
    if ids is None:
        return
    if not isinstance(ids, list) or len(ids) > len(r['vehicles']):
        raise ValueError('Fahrzeugauswahl ungültig')
    alarm_batch(r, inc, ids, now, 'Leitstelle')
    _emit_meldungen(r, inc, v, 'Leitstelle')


def _aao(r, pid, data):
    """Nur lesen: AAO-Vorschlag für Stichwort und Ort bzw. für das neue Stichwort eines laufenden Einsatzes."""
    _require_dispatcher(r, pid)
    stichwort = aao.normalisiere(data.get('stichwort'))
    if not stichwort:
        raise ValueError('Bitte ein Stichwort aus der AAO wählen')
    inc = None
    address = str(data.get('address', '')).strip()[:120]
    if data.get('incident'):
        inc = _open_incident(r, data)
        address = inc['address']
    elif not address:
        raise ValueError('Bitte zuerst den Einsatzort wählen')
    else:
        locate(address)
    title = str(data.get('title', '')).strip()[:90]
    return {'vorschlag': aao_vorschlag(r, inc, stichwort, address, title=title)}


def _stufe(r, pid, p, data, now, is_developer):
    """Stichwort eines laufenden Einsatzes ändern (Hoch-/Herabstufung) und die Differenz nachalarmieren."""
    _require_dispatcher(r, pid)
    inc = _open_incident(r, data)
    neu = aao.normalisiere(data.get('stichwort'))
    if not neu:
        raise ValueError('Bitte ein Stichwort aus der AAO wählen')
    alt = inc.get('stichwort') or aao.stichwort_aus_titel(inc['title'])
    if neu != alt:
        rest = inc['title'].split('·', 1)[1].strip() if '·' in inc['title'] else ''
        if not rest or rest == (aao.info(alt) or {}).get('name'):
            rest = aao.info(neu)['name']  # Standard-Meldebild mitwechseln (Kleinbrand → Mittelbrand)
        inc['title'] = f'{neu} · {rest}'[:90]
        inc['stichwort'] = neu
        inc['kind'] = einordnen_mit_stichwort(neu, inc['title'])
        richtung = 'hochgestuft' if aao.stufe(neu) >= aao.stufe(alt) else 'herabgestuft'
        emit(r, 'Leitstelle', f'Einsatz {inc["address"]}: {richtung} {alt or "?"} → {neu}.')
    _alarm_aao_auswahl(r, inc, data.get('vehicles', []), now)


def _require_command(r, pid, p, inc, message):
    """Leitstelle oder der ELW, der diesen Einsatz leitet."""
    if r['dispatcher'] != pid and not _is_leader(r, p, inc):
        raise ValueError(message)


def _dispatch(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid)
    inc = _find_incident(r, data)
    v = r['vehicles'].get(str(data.get('vehicle', '')))
    if not inc or inc['closed'] or not v:
        raise ValueError('Einsatz oder Fahrzeug nicht verfügbar')
    if not alarmable(r, v):
        raise ValueError('Fahrzeug ist nicht frei')
    zug = _dispatch_zug(r, v, data)
    crew = zug or v  # ein Gespann fährt mit der Besatzung des Zugfahrzeugs
    if not crew['owner'] and (reason := ai_crew_block(r, inc)):
        raise ValueError(f'Unbesetztes Fahrzeug nicht alarmierbar: {reason}')
    name, note = alarm_name(v, zug, r), alarm_note(v)
    alarm(r, inc, v, now, zug)
    emit(r, 'Leitstelle', f'Alarm {name}: {inc["title"]}, {inc["address"]}.{note}')


def _dispatch_zug(r, v, data):
    """Zugfahrzeug für einen Anhänger/Abrollbehälter: das gewählte (data['zug']) oder ein freies passendes."""
    if is_kfz(v):
        return None
    wanted = str(data.get('zug') or '')
    if wanted:
        zug = next((z for z in zug_candidates(r, v) if z['id'] == wanted), None)
        if not zug:
            raise ValueError(f'{v["call"]} kann nur mit {_zug_types(v)} fahren')
        if not _free(zug) or zug.get('towing'):
            raise ValueError(f'{zug["call"]} ist nicht frei')
        return zug
    zug = free_zug(r, v)
    if not zug:
        raise ValueError(f'Kein freies Zugfahrzeug ({_zug_types(v)}) für {v["call"]}')
    return zug


def _section_add(r, pid, p, data, now, is_developer):
    inc = _open_incident(r, data)
    _require_command(r, pid, p, inc, 'Nur die Leitstelle oder die Einsatzleitung (ELW) kann Einsatzabschnitte anlegen')
    name = str(data.get('section', '')).strip()[:35]
    if not name:
        raise ValueError('Abschnittsname fehlt')
    sections = inc.setdefault('sections', default_sections())
    if name in sections or len(sections) >= 6:
        raise ValueError('Abschnitt existiert bereits oder Maximum erreicht')
    sections[name] = {'leader': 'KI-Abschnittsleitung', 'vehicles': [], 'progress': 0}
    emit(r, 'Einsatzleitung', f'{inc["title"]}: Abschnitt {name} eingerichtet.')


def _section_assign(r, pid, p, data, now, is_developer):
    inc = _open_incident(r, data)
    _require_command(r, pid, p, inc, 'Nur die Leitstelle oder die Einsatzleitung (ELW) kann Fahrzeuge zuweisen')
    vid = str(data.get('vehicle', ''))
    name = str(data.get('section', ''))
    sections = inc.setdefault('sections', default_sections())
    if name not in sections or vid not in inc['assigned']:
        raise ValueError('Abschnitt oder Fahrzeug nicht verfügbar')
    for section in sections.values():
        if vid in section['vehicles']:
            section['vehicles'].remove(vid)
    sections[name]['vehicles'].append(vid)
    emit(r, 'Einsatzleitung', f'{r["vehicles"][vid]["call"]} Abschnitt {name} zugewiesen.')


def _section_leader(r, pid, p, data, now, is_developer):
    inc = _open_incident(r, data)
    _require_command(r, pid, p, inc, 'Nur die Leitstelle oder die Einsatzleitung (ELW) darf Abschnittsleiter bestimmen')
    sections = inc.setdefault('sections', default_sections())
    name = str(data.get('section', ''))
    leader = str(data.get('leader', ''))
    if name not in sections:
        raise ValueError('Abschnitt nicht vorhanden')
    if leader != 'KI-Abschnittsleitung' and not any(
            player['name'] == leader and player['role'] == 'gf' for player in r['players'].values()):
        raise ValueError('Nur aktive Gruppenführer können Abschnittsleiter sein')
    sections[name]['leader'] = leader
    emit(r, 'Einsatzleitung', f'Abschnitt {name}: Leitung {leader}.')


def _work(r, pid, p, data, now, is_developer):
    if p['role'] != 'gf' or not p['vehicle']:
        raise ValueError('Nur ein GF am Einsatzort kann Maßnahmen starten')
    inc = _open_incident(r, data)
    if p['vehicle'] not in inc['assigned'] or r['vehicles'][p['vehicle']]['phase'] != 'vorort':
        raise ValueError('Zuerst muss ein Fahrzeug die Einsatzstelle erreichen')
    if massnahmen.ist_katalog(inc):
        raise ValueError('Bei diesem Einsatz wählst du die Maßnahmen unter „Meine Einsatzstelle“')
    if r['vehicles'][p['vehicle']]['status'] != 4:
        raise ValueError('Zuerst Status 4 geben (Einsatzstelle erreicht)')
    if inc.get('pause_seit'):
        raise ValueError(MASSNAHMEN_PAUSIERT)
    inc['working'] = True
    inc['updated'] = now
    emit(r, 'Einsatzleitung', f'{inc["title"]}: Maßnahmen eingeleitet.')


def _close(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid)
    inc = _find_incident(r, data)
    if not inc:
        raise ValueError('Einsatz nicht gefunden')
    if inc['closed']:
        raise ValueError('Einsatz ist bereits abgeschlossen')
    _finish_incident(r, inc, now, 'beendet', abgebrochen=True)
    _prune_incidents(r)
    if inc.get('bilanz'):
        emit(r, 'Leitstelle', massnahmen.bilanz_text(inc))


def _gf_vor_ort(r, p, data):
    """Einsatz und eigenes Fahrzeug für Maßnahmen-Aktionen: nur der GF eines Fahrzeugs vor Ort."""
    if p['role'] != 'gf' or not p['vehicle']:
        raise ValueError('Nur ein GF am Einsatzort kann Maßnahmen starten')
    inc = _open_incident(r, data)
    if not massnahmen.ist_katalog(inc):
        raise ValueError('Für diesen Einsatz gibt es keine Maßnahmenliste')
    v = r['vehicles'][p['vehicle']]
    if v['id'] not in inc['assigned'] or v['incident'] != inc['id'] or v['phase'] != 'vorort':
        raise ValueError('Zuerst muss dein Fahrzeug die Einsatzstelle erreichen')
    if v['status'] != 4:
        raise ValueError('Zuerst Status 4 geben (Einsatzstelle erreicht)')
    return inc, v


def _massnahme(r, pid, p, data, now, is_developer):
    inc, v = _gf_vor_ort(r, p, data)
    if inc.get('pause_seit'):
        raise ValueError(MASSNAHMEN_PAUSIERT)
    emit(r, v['call'], massnahmen.starten(inc, v, str(data.get('key', '')), now, weather_work_factor(r)))


def _massnahme_stop(r, pid, p, data, now, is_developer):
    inc, v = _gf_vor_ort(r, p, data)
    emit(r, v['call'], massnahmen.abbrechen(inc, v, str(data.get('key', ''))))


MASSNAHMEN_PAUSIERT = 'Die Maßnahmen an diesem Einsatz sind pausiert – zuerst fortsetzen.'


def _massnahmen_pause(r, pid, p, data, now, is_developer):
    """Maßnahmen eines Einsatzes pausieren oder fortsetzen (Leitstelle oder GF mit Fahrzeug vor Ort).

    Während der Pause stehen Fortschritt, Brand und Tanks still; laufende Maßnahmen frieren ein und
    laufen beim Fortsetzen mit ihrer Restzeit weiter. Fahrten laufen normal weiter."""
    inc = _open_incident(r, data)
    v = r['vehicles'].get(p['vehicle'] or '')
    gf_vor_ort = (p['role'] == 'gf' and v and v['id'] in inc['assigned'] and v.get('incident') == inc['id']
                  and v['phase'] == 'vorort')
    if r['dispatcher'] != pid and not gf_vor_ort:
        raise ValueError('Pausieren können die Leitstelle und GF mit Fahrzeug an der Einsatzstelle')
    paused = data.get('paused')
    if not isinstance(paused, bool):
        raise ValueError('Pause: ja oder nein fehlt')
    if paused == bool(inc.get('pause_seit')):
        return
    wer = v['call'] if gf_vor_ort and r['dispatcher'] != pid else 'Leitstelle'
    if paused:
        inc['pause_seit'] = now
        emit(r, wer, f'{inc["title"]} – {inc["address"]}: Maßnahmen pausiert.')
    else:
        pause = now - inc.pop('pause_seit')
        if massnahmen.ist_katalog(inc):
            massnahmen.verschieben(inc, pause)
        inc['updated'] = now
        emit(r, wer, f'{inc["title"]} – {inc["address"]}: Maßnahmen laufen weiter.')


def _own_vehicle(r, p, message):
    if p['role'] != 'gf' or not p['vehicle'] or p['vehicle'] not in r['vehicles']:
        raise ValueError(message)
    return r['vehicles'][p['vehicle']]


def _complete(r, pid, p, data, now, is_developer):
    """GF meldet: Maßnahmen seines Fahrzeugs abgeschlossen, Einsatzstelle übergeben.

    Danach steht das Fahrzeug frei an der Einsatzstelle (Zurück zur Wache). Der Einsatz ist abgearbeitet,
    wenn er mindestens COMPLETE_ALL % erreicht hat oder kein anderes Spielerfahrzeug mehr daran arbeitet
    (KI-Besatzungen zählen als fertig). Sonst arbeiten die übrigen Kräfte weiter."""
    v = _own_vehicle(r, p, 'Nur der GF des Fahrzeugs kann Maßnahmen abschließen')
    inc = _open_incident(r, data)
    if inc.get('mn'):
        # Katalog-Einsätze (docs/KONZEPT-MASSNAHMEN.md, Zustand in inc['mn']) werden über ihre Maßnahmen
        # abgeschlossen. Nicht an inc['stichwort'] erkennen: Das AAO-Stichwort hat seit #51 jeder Einsatz.
        raise ValueError('Bei diesem Einsatz über die Maßnahmen im Panel abschließen')
    if v['id'] not in inc['assigned'] or v['incident'] != inc['id'] or v['phase'] != 'vorort':
        raise ValueError('Dein Fahrzeug ist nicht an dieser Einsatzstelle')
    if released(r, v):
        raise ValueError('Maßnahmen sind bereits abgeschlossen')
    if not inc['working']:
        raise ValueError('Zuerst Maßnahmen starten')
    if inc['progress'] < COMPLETE_MIN:
        raise ValueError(f'Noch zu früh: Abschließen ab {COMPLETE_MIN} % Fortschritt '
                         f'(jetzt {int(inc["progress"])} %)')
    inc.setdefault('done', []).append(v['id'])
    v['released_at'] = now
    emit(r, v['call'], 'Maßnahmen abgeschlossen, Einsatzstelle übergeben.')
    still_working = [o for o in (r['vehicles'].get(vid) for vid in inc['assigned'])
                     if o and o['owner'] and o['incident'] == inc['id']
                     and o['phase'] in ('anfahrt', 'vorort') and not released(r, o)]
    if inc['progress'] >= COMPLETE_ALL or not still_working:
        _finish_incident(r, inc, now, 'abgearbeitet')
        _prune_incidents(r)


def _return_home(r, pid, p, data, now, is_developer):
    """GF schickt sein freies Fahrzeug von der Einsatzstelle zurück: Status 1, an der Wache Status 2."""
    v = _own_vehicle(r, p, 'Nur der GF des Fahrzeugs kann es zurückschicken')
    if v['phase'] != 'vorort':
        raise ValueError('Dein Fahrzeug steht nicht an einer Einsatzstelle')
    if not released(r, v):
        raise ValueError('Fahrzeug ist noch im Einsatz – erst „Maßnahmen abschließen“')
    _send_home(r, v, now)
    v['status'] = 1  # Spielerfahrzeuge setzt _send_home nicht selbst auf Status 1
    emit(r, v['call'], 'Status 1 – Einsatzstelle verlassen, Rückfahrt zur Wache.')


def _radio(r, pid, p, data, now, is_developer):
    msg = str(data.get('message', '')).strip()[:400]
    if not msg:
        raise ValueError('Funkspruch leer')
    sent = p.setdefault('radio_times', deque())
    while sent and now - sent[0] > 10:
        sent.popleft()
    if len(sent) >= 5:
        raise ValueError('Bitte warte kurz, bevor du den nächsten Funkspruch sendest.')
    sent.append(now)
    vehicle = r['vehicles'].get(p['vehicle']) if p['vehicle'] else None
    emit(r, p['name'], msg, kind='funk', call=vehicle['call'] if vehicle else None)


# Tutorial, Übung Gruppenführer: Übungseinsatz anfordern, wenn keine Spieler-Leitstelle alarmiert.
UEBUNG_TITEL = 'B 1 · Mülleimerbrand'
UEBUNG_PAUSE = 60  # Sekunden je Spieler zwischen zwei Übungseinsätzen


def _uebungseinsatz(r, pid, p, data, now, is_developer):
    """Kleinbrand in der Nähe der Wache des eigenen Fahrzeugs; das Fahrzeug wird sofort alarmiert."""
    if r['dispatcher']:
        raise ValueError('Die Leitstelle ist besetzt – sie alarmiert dich. Frag dort nach einem Einsatz.')
    v = r['vehicles'].get(p['vehicle']) if p.get('vehicle') else None
    if not v or not _free(v):
        raise ValueError('Übernimm zuerst ein freies Fahrzeug, das auf der Wache steht')
    if now - p.get('uebung_at', -UEBUNG_PAUSE) < UEBUNG_PAUSE:
        raise ValueError('Bitte warte eine Minute bis zum nächsten Übungseinsatz')
    taken = {tuple(i['pos']) for i in r['incidents'] if not i['closed']}
    base = v.get('base') or BASE.get(aao.einheit_von(v), (0.5, 0.5))
    orte = sorted(((name, x, y) for name, x, y in PLACES if safe_location((x, y)) and (x, y) not in taken),
                  key=lambda o: (o[1] - base[0]) ** 2 + (o[2] - base[1]) ** 2)
    if not orte:
        raise ValueError('Gerade ist kein freier Einsatzort da – bitte gleich noch einmal')
    name, x, y = orte[min(2, len(orte) - 1)]  # nicht direkt vor der Wache, aber in der Nähe
    inc = new_incident(UEBUNG_TITEL, name, [x, y], 'KI-Leitstelle', now)
    r['incidents'].append(inc)
    _announce(r, 'incident', inc)
    emit(r, 'KI-Leitstelle', f'Übungseinsatz für {p["name"]}: {UEBUNG_TITEL} – {name}.')
    alarm(r, inc, v, now)
    p['uebung_at'] = now


def _anruf(r, pid, p, data, now, is_developer):
    """Telefon: Leitstelle oder ein Gruppenführer dieses Einsatzes ruft einen Gesprächspartner an."""
    inc = _open_incident(r, data)
    if r['dispatcher'] != pid and p.get('vehicle') not in inc['assigned']:
        raise ValueError('Telefonieren können die Leitstelle und die Gruppenführer dieses Einsatzes')
    eintrag = telefon.anrufen(r, p, inc, str(data.get('kontakt', '')), str(data.get('frage', '')), now)
    if eintrag['auftrag']:
        emit(r, p['name'], f'📞 {eintrag["name"]} ({inc["address"]}): {eintrag["frage"]} – {eintrag["antwort"]}',
             kind='telefon')


def _notruf_annehmen(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid, 'Notrufe nimmt nur die Leitstelle an')
    telefon.notruf_annehmen(r, pid, data.get('notruf'), now)


def _notruf_frage(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid, 'Notrufe nimmt nur die Leitstelle an')
    telefon.notruf_fragen(r, pid, data.get('notruf'), str(data.get('frage', '')))


def _notruf_auflegen(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid, 'Notrufe nimmt nur die Leitstelle an')
    n = telefon.notruf_finden(r, data.get('notruf'), 'klingelt', 'gespraech')
    if n['state'] == 'gespraech' and n['bei'] != pid:
        raise ValueError('Dieses Gespräch führt jemand anderes')
    telefon.notruf_beenden(r, n, 'aufgelegt', now)
    emit(r, p['name'], f'📞 Notruf auf Leitung {n["leitung"]} ohne Einsatz beendet.', kind='telefon')


# Patientenmonitor (game/monitor.py): Leitstelle legt Patienten an und stellt den Monitor ein; Leitstelle und die
# Besatzungen von RTW/NEF vor Ort messen und behandeln.
def nef_vor_ort(r, inc):
    return any((v := r['vehicles'].get(vid)) and v['kind'] == 'NEF' and v['phase'] == 'vorort'
               for vid in inc['assigned'])


def _darf_behandeln(r, pid, p, inc):
    if r['dispatcher'] == pid:
        return
    v = r['vehicles'].get(p.get('vehicle')) if p.get('vehicle') else None
    if not v or v['id'] not in inc['assigned'] or v.get('org') != 'rd' or v['phase'] != 'vorort':
        raise ValueError('Den Monitor bedienen die Besatzungen von RTW und NEF an der Einsatzstelle')


def _patient(r, pid, p, data, now, is_developer):
    inc = _open_incident(r, data)
    _darf_behandeln(r, pid, p, inc)
    monitor.aktion(inc, p['name'], data, now, nef_vor_ort(r, inc))


def _patient_neu(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid, 'Patienten legt die Leitstelle an')
    inc = _open_incident(r, data)
    neu = monitor.anlegen(inc, p['name'], data)
    emit(r, 'Leitstelle', f'{inc["title"]}: {neu["name"]} angelegt.')


def _patient_einstellen(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid, 'Den Monitor stellt die Leitstelle ein')
    monitor.einstellen(_open_incident(r, data), p['name'], data)


def _patient_loeschen(r, pid, p, data, now, is_developer):
    _require_dispatcher(r, pid, 'Patienten entfernt die Leitstelle')
    monitor.loeschen(_open_incident(r, data), data)


ACTIONS = {
    'take_ls': _take_ls,
    'patient': _patient,
    'patient_neu': _patient_neu,
    'patient_einstellen': _patient_einstellen,
    'patient_loeschen': _patient_loeschen,
    'notruf_annehmen': _notruf_annehmen,
    'notruf_frage': _notruf_frage,
    'notruf_auflegen': _notruf_auflegen,
    'anruf': _anruf,
    'uebungseinsatz': _uebungseinsatz,
    'leave_ls': _leave_ls,
    'claim': _claim,
    'release': _release,
    'status': _status,
    'speak': _speak,
    'elw_take': _elw_take,
    'incident': _incident,
    'dispatch': _dispatch,
    'stufe': _stufe,
    'section_add': _section_add,
    'section_assign': _section_assign,
    'section_leader': _section_leader,
    'work': _work,
    'massnahme': _massnahme,
    'massnahme_stop': _massnahme_stop,
    'massnahmen_pause': _massnahmen_pause,
    'complete': _complete,
    'return_home': _return_home,
    'close': _close,
    'radio': _radio,
}
