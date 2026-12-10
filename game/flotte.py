"""Die echte Flotte der FF Westbummeln: Einheiten, Fahrzeugtypen und Fahrzeuge.

Quellen: Fahrzeugliste der FF Westbummeln (Stand 05.12.2026, sechs Löschzüge LZ 1–LZ 6, FTZ und
Gerätehäuser aufgelöst) und Funkrufnamen-Verzeichnis. Anhänger und Abrollbehälter stehen nicht im
Funkrufnamen-Verzeichnis, ihre Rufnamen folgen demselben Schema (Vorschlag).

Diese Datei ist die Datenschnittstelle für Spiellogik und AAO: Kennungen und Typnamen nur
abgestimmt ändern. Reine Daten, ohne Django.

Koordinaten wie überall im Spiel: Anteile (0–1) der vollständigen Karte static/karte.webp.
Die gedruckte Karte ist anders beschriftet als die Wachübersicht (dort steht z. B. „LZ1 FW West“).
Es gilt die Wachübersicht; die Wachen sind nach Himmelsrichtung zugeordnet, das Frontend legt
eigene Standort-Schilder über die gedruckten (`schild`).
"""
import re

# ------------------------------------------------------------------ Einheiten

EINHEITEN = {
    'LZ1': {
        'name': 'LZ 1 Stadtmitte', 'standort_nr': 1, 'fachgebiet': 'Logistik / Verpflegung',
        'wehrleitung': 'Samuel', 'stv': 'Felix', 'pos': [.41, .49],
        'karte': 'Gebäude „Freiwillige Feuerwehr Westbummeln“ (D4)', 'schild': [.395, .432],
    },
    'LZ2': {
        'name': 'LZ 2 Altstadt', 'standort_nr': 2, 'fachgebiet': 'Dekon / Messen',
        'wehrleitung': 'Jonas', 'stv': 'Sev', 'pos': [.466, .51],
        'karte': 'FW Altstadt (E4, gedruckt „LZ2“)', 'schild': [.488, .471],
    },
    'LZ3': {
        'name': 'LZ 3 Süd', 'standort_nr': 3, 'fachgebiet': 'Führung',
        'wehrleitung': 'Fynn', 'stv': 'Jonas', 'pos': [.548, .80],
        'karte': 'FW Süd (G6, gedruckt „LZ5“)', 'schild': [.573, .749],
    },
    'LZ4': {
        'name': 'LZ 4 Nord', 'standort_nr': 4, 'fachgebiet': 'Vegetation',
        'wehrleitung': 'Finn', 'stv': 'Paul', 'pos': [.565, .215],
        'karte': 'FW Nord (B6, gedruckt „LZ3“)', 'schild': [.59, .163],
    },
    'LZ5': {
        'name': 'LZ 5 West', 'standort_nr': 5, 'fachgebiet': 'Notstrom',
        'wehrleitung': 'Robin', 'stv': 'Lars', 'pos': [.235, .55],
        'karte': 'FW West (E1, gedruckt „LZ1“)', 'schild': [.26, .50],
    },
    'LZ6': {
        'name': 'LZ 6 Ost', 'standort_nr': 6, 'fachgebiet': 'Wechsellader',
        'wehrleitung': 'Benji', 'stv': 'Linnea', 'pos': [.827, .46],
        'karte': 'FW Ost (D10, gedruckt „LZ4“)', 'schild': [.85, .414],
    },
}
# Gedruckte Wache ohne Feuerwehr-Einheit (Schild „LZ6 FW Nordwest“ auf der Karte): dort steht seit 12/2026 der
# Rettungsdienst (RETTUNGSWACHE unten). Weitere freie Wachen kämen in FREIE_WACHEN.
FREIE_WACHEN = []

# ------------------------------------------------------------------ Typen

KFZ, ANHAENGER, AB = 'kfz', 'anhaenger', 'ab'


def _typ(kategorie, sitze, grafik, faehigkeiten, tank_l=0, funk=None, zug=()):
    """funk: Fahrzeugteil im Rufnamen, falls er vom Typnamen abweicht (laut Funkrufnamen-Verzeichnis).
    zug: Typen, die diesen Anhänger bzw. Abrollbehälter ziehen bzw. tragen dürfen."""
    return {'kategorie': kategorie, 'sitze': sitze, 'tank_l': tank_l, 'faehigkeiten': list(faehigkeiten),
            'grafik': grafik, 'funk': funk, 'zug': list(zug)}


# Löschfahrzeuge mit Pumpe können auch eine Wasserversorgung (Hydrant) aufbauen (Maßnahmen F1, PR #45).
_LOESCH = ('loeschen', 'pumpe', 'wasserversorgung', 'atemschutz')
_WLF = ('WLF', 'WLF-K')
TYPEN = {
    # Löschfahrzeuge
    'HLF 20': _typ(KFZ, 9, 'hlf', (*_LOESCH, 'rettungssatz'), 2000),
    'LF 20': _typ(KFZ, 9, 'lf', _LOESCH, 2000),
    'LF 20 KatS': _typ(KFZ, 9, 'lf', (*_LOESCH, 'gelaende'), 1000),
    'TLF 16/25': _typ(KFZ, 6, 'tlf', (*_LOESCH, 'wasser_transport'), 2500, funk='TLF'),
    'TLF-W': _typ(KFZ, 6, 'tlf', (*_LOESCH, 'wasser_transport', 'wald', 'gelaende'), 4000),
    'TSF': _typ(KFZ, 6, 'lf-klein', _LOESCH),
    # Hubrettung (die DLK 12/9 mit Löschgruppe zählt als Drehleiter)
    'DLK 23/12': _typ(KFZ, 3, 'dlk', ('hubrettung',), funk='DLK'),
    'DLK 18/12': _typ(KFZ, 3, 'dlk', ('hubrettung',), funk='DLK'),
    'DLK 12/9-LF': _typ(KFZ, 6, 'dlk', ('hubrettung', 'loeschen', 'pumpe'), 1000, funk='DLK'),
    # Rüst- und Gerätewagen
    'RW': _typ(KFZ, 3, 'rw', ('rettungssatz', 'heben', 'oel')),
    'RW-L': _typ(KFZ, 3, 'rw', ('rettungssatz', 'heben', 'oel', 'logistik')),
    'GW-L1': _typ(KFZ, 3, 'gw', ('logistik', 'verpflegung')),
    'GW-L2': _typ(KFZ, 3, 'gw', ('logistik', 'wasserversorgung', 'strom')),
    'GW-Dekon P': _typ(KFZ, 6, 'gw', ('dekon',)),
    'GW-Dekon G': _typ(KFZ, 3, 'gw', ('dekon', 'gefahrgut')),
    'GW-Mess': _typ(KFZ, 3, 'gw', ('messen', 'gefahrgut')),
    'GW-A/S': _typ(KFZ, 3, 'gw', ('atemschutz', 'strahlenschutz')),
    'SW 2000': _typ(KFZ, 3, 'gw', ('wasserversorgung',)),
    'WLF': _typ(KFZ, 3, 'wlf', ('wechsellader',)),
    'WLF-K': _typ(KFZ, 3, 'wlf', ('wechsellader', 'heben')),
    # Führung und Transport
    'ELW 1': _typ(KFZ, 4, 'elw1', ('fuehrung',)),
    'ELW 2': _typ(KFZ, 6, 'elw2', ('fuehrung',)),
    'KdoW': _typ(KFZ, 3, 'kdow', ('fuehrung',)),
    'KdoW Drohne': _typ(KFZ, 3, 'kdow', ('fuehrung', 'drohne'), funk='KdoW'),
    'MTF': _typ(KFZ, 9, 'kdow', ('transport',)),
    'KRAD': _typ(KFZ, 1, 'kdow', ('erkundung',)),
    # Rettungsdienst (keine Feuerwehr-Einheit, fährt im Spiel mit; siehe RETTUNGSDIENST unten)
    'RTW': _typ(KFZ, 2, 'rtw', ('rettungsdienst',)),
    'NEF': _typ(KFZ, 2, 'nef', ('rettungsdienst', 'notarzt')),
    # Anhänger: fahren nur hinter einem passenden Zugfahrzeug derselben Einheit
    'FwAnh': _typ(ANHAENGER, 0, 'anh', ('logistik',), zug=('MTF', 'KdoW', 'KdoW Drohne')),
    'FwAnh E-Mobil': _typ(ANHAENGER, 0, 'anh', ('erkundung', 'transport'), funk='FwAnh', zug=('MTF', 'KdoW')),
    'Anh Kühlung': _typ(ANHAENGER, 0, 'anh', ('verpflegung',), zug=('GW-L1', 'GW-L2', 'MTF')),
    'NEA 200': _typ(ANHAENGER, 0, 'anh', ('strom',), funk='NEA200', zug=('GW-L2', 'LF 20', 'HLF 20')),
    # Abrollbehälter: nur auf einem WLF derselben Einheit oder von LZ 6 (AB_POOL)
    'AB-Küche': _typ(AB, 0, 'ab', ('verpflegung',), zug=_WLF),
    'AB-Wasser': _typ(AB, 0, 'ab', ('wasser_transport',), 10000, zug=_WLF),
    'AB-Rüst': _typ(AB, 0, 'ab', ('heben', 'rettungssatz', 'logistik'), zug=_WLF),
    'AB-G': _typ(AB, 0, 'ab', ('gefahrgut', 'oel'), zug=_WLF),
    'AB-Mulde': _typ(AB, 0, 'ab', ('logistik',), zug=_WLF),
    'AB-Aufenthalt': _typ(AB, 0, 'ab', ('verpflegung', 'logistik'), zug=_WLF),
}
# Einheit, deren WLF Abrollbehälter aller Löschzüge tragen dürfen.
AB_POOL = 'LZ6'


def _rolle(typ, t):
    """Rolle für den Fahrzeugbedarf der Einsätze (game.einsaetze): fw = Löschfahrzeug mit Staffel/Gruppe
    (HLF, LF, TLF 16/25, TSF), dlk = Hubrettung, elw = Einsatzleitwagen (übernimmt einen Einsatz), rtw/nef =
    Rettungsdienst, kdow = alles andere (alarmiert die KI-Leitstelle nicht von selbst)."""
    if typ in ('RTW', 'NEF'):
        return typ.lower()
    if typ.startswith('ELW'):
        return 'elw'
    if 'hubrettung' in t['faehigkeiten']:
        return 'dlk'
    # TLF-W (Waldbrand-Tanker) bleibt trotz Staffelbesatzung Sonderfahrzeug: die KI schickt ihn nicht zu jedem Brand.
    if t['kategorie'] == KFZ and 'loeschen' in t['faehigkeiten'] and t['sitze'] >= 6 and typ != 'TLF-W':
        return 'fw'
    return 'kdow'


for _name, _t in TYPEN.items():
    _t['rolle'] = _rolle(_name, _t)

# ------------------------------------------------------------------ Fahrzeuge

# Bestand je Einheit in der Reihenfolge der Fahrzeugliste: (Typ, Anzahl).
_GRUND = [('HLF 20', 1), ('LF 20', 1), ('KdoW', 1), ('MTF', 1)]
BESTAND = {
    'LZ1': [*_GRUND, ('FwAnh', 1), ('DLK 23/12', 1), ('ELW 1', 1), ('RW', 1), ('GW-L1', 1), ('GW-L2', 1),
            ('WLF', 1), ('AB-Küche', 1), ('Anh Kühlung', 1)],
    'LZ2': [*_GRUND, ('FwAnh', 1), ('DLK 18/12', 1), ('GW-Dekon P', 1), ('GW-Dekon G', 1), ('GW-Mess', 1),
            ('GW-A/S', 1)],
    'LZ3': [*_GRUND, ('FwAnh', 1), ('ELW 2', 1), ('KRAD', 2)],
    'LZ4': [*_GRUND, ('FwAnh', 1), ('SW 2000', 1), ('TLF-W', 2), ('LF 20 KatS', 1)],
    # Der FwAnh von LZ 5 trägt 2 E-MTB und 2 E-Scooter.
    'LZ5': [*_GRUND, ('FwAnh E-Mobil', 1), ('GW-L2', 1), ('NEA 200', 1)],
    'LZ6': [('TLF 16/25', 1), ('TSF', 1), ('KdoW Drohne', 1), ('MTF', 1), ('FwAnh', 1), ('ELW 1', 1),
            ('DLK 12/9-LF', 1), ('RW-L', 1), ('WLF-K', 1), ('WLF', 1), ('AB-Wasser', 1), ('AB-Rüst', 1),
            ('AB-G', 1), ('AB-Mulde', 1), ('AB-Aufenthalt', 1)],
}
_ASCII = str.maketrans({'Ä': 'Ae', 'Ö': 'Oe', 'Ü': 'Ue', 'ä': 'ae', 'ö': 'oe', 'ü': 'ue', 'ß': 'ss'})


def _id_teil(typ):
    """Typname als Teil der Fahrzeug-ID: nur ASCII, ohne Leerzeichen und Schrägstriche."""
    return re.sub(r'[^A-Za-z0-9-]', '', typ.translate(_ASCII))


def _funk_teil(typ):
    """Fahrzeugteil des Rufnamens. Im Verzeichnis fehlende Anhänger/AB: Leerzeichen werden Bindestriche."""
    funk = TYPEN[typ]['funk']
    if funk:
        return funk
    return typ.replace(' ', '-') if TYPEN[typ]['kategorie'] != KFZ else typ


def _fahrzeuge():
    liste = []
    for einheit, bestand in BESTAND.items():
        standort = EINHEITEN[einheit]['standort_nr']
        laufend = {}  # die laufende Nummer zählt je Standort und Rufnamen-Teil (z. B. „KdoW“)
        for typ, anzahl in bestand:
            for nr in range(1, anzahl + 1):
                funk = _funk_teil(typ)
                laufend[funk] = laufend.get(funk, 0) + 1
                liste.append({
                    'id': f'{einheit}-{_id_teil(typ)}-{nr}', 'typ': typ, 'einheit': einheit,
                    'rufname': f'Florian Westbummeln {standort} {funk}-{laufend[funk]}', 'nr': nr,
                })
    return liste


FAHRZEUGE = _fahrzeuge()  # nur Feuerwehr (Fahrzeugliste): 62 Fahrzeuge

# Rettungsdienst: keine Einheit der FF, deshalb nicht in EINHEITEN/FAHRZEUGE. Eigene Einheit „RD“ mit allen RTW und
# dem NEF an der Rettungswache Nordwest (die gedruckte Wache ohne Feuerwehr-Einheit, Karte A2).
RETTUNGSDIENST = {'name': 'Rettungswache Nordwest', 'fachgebiet': 'Rettungsdienst · RTW und Notarzt'}
RETTUNGSWACHE = {'pos': [.276, .15], 'schild': [.282, .091], 'karte': 'Wache Nordwest (A2, gedruckt „LZ6“)'}
RD_FAHRZEUGE = [
    {'id': f'RD-{typ}-{nr}', 'typ': typ, 'einheit': 'RD', 'rufname': f'Rettung Westbummeln {typ}-{nr}', 'nr': nr,
     'pos': RETTUNGSWACHE['pos']}
    for typ, nr in (('RTW', 1), ('RTW', 2), ('RTW', 3), ('NEF', 1))
]
FAHRZEUG = {f['id']: f for f in FAHRZEUGE + RD_FAHRZEUGE}


# ------------------------------------------------------------------ Hilfsfunktionen

def kategorie(fahrzeug_id):
    return TYPEN[FAHRZEUG[fahrzeug_id]['typ']]['kategorie']


def fahrzeuge_der_einheit(einheit):
    """Alle Fahrzeuge einer Einheit (Kennung wie 'LZ2'), in der Reihenfolge der Wachübersicht."""
    return [f for f in FAHRZEUGE if f['einheit'] == einheit]


def mit_faehigkeit(faehigkeit, einheit=None):
    """Fahrzeuge mit dieser Fähigkeit, optional nur einer Einheit."""
    return [f for f in FAHRZEUGE if faehigkeit in TYPEN[f['typ']]['faehigkeiten']
            and (einheit is None or f['einheit'] == einheit)]


def zugfahrzeuge_fuer(fahrzeug_id):
    """Alle Fahrzeuge, die diesen Anhänger bzw. Abrollbehälter ziehen dürfen, in Vorzugsreihenfolge:
    erst die eigene Einheit (in der Reihenfolge von TYPEN[typ]['zug']), bei Abrollbehältern danach die
    WLF von AB_POOL (LZ 6). Leer für Kfz."""
    f = FAHRZEUG[fahrzeug_id]
    typ = TYPEN[f['typ']]
    if typ['kategorie'] == KFZ:
        return []
    einheiten = [f['einheit']] + ([AB_POOL] if typ['kategorie'] == AB and f['einheit'] != AB_POOL else [])
    return [z for e in einheiten
            for z in sorted((z for z in fahrzeuge_der_einheit(e) if z['typ'] in typ['zug']),
                            key=lambda z: typ['zug'].index(z['typ']))]


def zugfahrzeug_fuer(fahrzeug_id, frei=None):
    """Erstes passendes Zugfahrzeug für einen Anhänger/Abrollbehälter oder None.

    frei: optionale Prüfung fahrzeug_id -> bool (z. B. „steht frei auf der Wache“)."""
    return next((z for z in zugfahrzeuge_fuer(fahrzeug_id) if frei is None or frei(z['id'])), None)


def frontend_daten():
    """Feste Daten fürs Frontend (einmal mit der Seite ausgeliefert, nicht bei jeder Abfrage)."""
    return {
        'einheiten': [{'id': k, 'name': e['name'], 'fachgebiet': e['fachgebiet'], 'schild': e['schild'],
                       'standort_nr': e['standort_nr'], 'pos': e['pos']} for k, e in EINHEITEN.items()]
        + [{'id': 'RD', 'name': RETTUNGSDIENST['name'], 'fachgebiet': RETTUNGSDIENST['fachgebiet'],
            'schild': RETTUNGSWACHE['schild'], 'standort_nr': None, 'pos': RETTUNGSWACHE['pos'], 'rd': True}],
        'freie_wachen': FREIE_WACHEN,
        # Typen für eigene Fahrzeuge (Raumeinstellungen → Fahrzeuge): nur Kraftfahrzeuge
        'typen': [{'typ': typ, 'sitze': t['sitze']} for typ, t in TYPEN.items() if t['kategorie'] == KFZ],
    }
