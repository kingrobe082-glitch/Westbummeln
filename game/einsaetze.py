"""Einsatzkatalog: Einsatzarten mit Stichwort, Fahrzeugbedarf, Dauer und Kartendarstellung.

Jeder Einsatz bekommt beim Anlegen eine Einsatzart (`kind`). Die KI-Leitstelle wählt sie aus KATALOG,
eigene Stichwörter der Leitstelle ordnet `einordnen` über Schlüsselwörter zu.

Bedarf je Einsatzart: fw = Löschfahrzeuge (HLF/LF), dlk = Drehleiter, rtw/nef = Rettungsdienst.
dauer: Faktor auf das Arbeitstempo (größer = schneller fertig). feuer: Brandgröße 0–3 für die Karte.
"""
import re

KLEIN, MITTEL, GROSS = 'klein', 'mittel', 'gross'

# kind: (Stichwort, Kategorie, Größe, Symbol, Bedarf, dauer, feuer, KI-Häufigkeit)
KATALOG = {
    'p_tuer': ('TH · P Tür (Person hinter Tür)', 'th', KLEIN, '🚪', {'fw': 1, 'rtw': 1}, 2.0, 0, 4),
    'tuer': ('TH · Türöffnung', 'th', KLEIN, '🔑', {'fw': 1}, 2.2, 0, 3),
    'trage': ('TH · Tragehilfe', 'th', KLEIN, '🛏️', {'fw': 1, 'rtw': 1}, 2.2, 0, 3),
    'oel': ('TH · Ölspur', 'th', KLEIN, '🛢️', {'fw': 1}, 2.0, 0, 3),
    'bma': ('BMA · Brandmeldeanlage', 'bma', KLEIN, '🔔', {'fw': 1}, 2.4, 0, 3),
    'rauchmelder': ('F · Rauchmelder (Fehlalarm)', 'brand', KLEIN, '📟', {'fw': 1}, 2.6, 0, 3),
    'wasser': ('TH · Wasserschaden', 'th', KLEIN, '💧', {'fw': 1}, 1.8, 0, 3),
    'baum': ('TH · Baum auf Fahrbahn', 'th', KLEIN, '🌳', {'fw': 1}, 1.8, 0, 3),
    'muell': ('F1 · Mülleimerbrand', 'brand', KLEIN, '🗑️', {'fw': 1}, 2.2, 1, 3),
    'klein': ('F1 · Kleinbrand', 'brand', KLEIN, '🔥', {'fw': 1}, 2.0, 1, 3),
    'gas': ('ABC · Gasgeruch', 'th', KLEIN, '⚠️', {'fw': 1}, 1.8, 0, 1),
    'fahrzeugbrand': ('F2 · Fahrzeugbrand', 'brand', MITTEL, '🚗', {'fw': 3}, 1.0, 2, 2),
    'kamin': ('F2 · Kaminbrand', 'brand', MITTEL, '🏠', {'fw': 3}, 1.0, 2, 1),
    # Verkehrsunfall: mit Patient (Rettungsdienst fährt mit) oder ohne Patient (nur Absichern, Betriebsstoffe)
    'vu': ('VU · mit Patient', 'vu', MITTEL, '💥', {'fw': 3, 'rtw': 1}, 1.0, 0, 2),
    'vu_ohne': ('VU · ohne Patient', 'vu', KLEIN, '🚗', {'fw': 1}, 1.8, 0, 2),
    # Gebäudebrand; MiG = Menschenleben in Gefahr (mehr Rettungsdienst, mit Notarzt)
    'gebaeude': ('F2 · Gebäudebrand', 'brand', GROSS, '🏢', {'fw': 4, 'dlk': 1, 'rtw': 1}, 0.55, 3, 1),
    'gebaeude_mig': ('F2 · Gebäudebrand MiG (Menschenleben in Gefahr)', 'brand', GROSS, '🆘',
                     {'fw': 4, 'dlk': 1, 'rtw': 2, 'nef': 1}, 0.5, 3, 1),
    'dachstuhl': ('F3 · Dachstuhlbrand', 'brand', GROSS, '🏚️', {'fw': 4, 'dlk': 1, 'rtw': 1}, 0.5, 3, 1),
    'vu_p': ('VU · P-Klemmt (Person eingeklemmt)', 'vu', GROSS, '🚑', {'fw': 4, 'rtw': 2, 'nef': 1}, 0.6, 0, 1),
    'rd_int': ('RD · Internistischer Notfall', 'rd', KLEIN, '❤️', {'rtw': 1}, 2.0, 0, 3),
    'rd_sturz': ('RD · Sturzverletzung', 'rd', KLEIN, '🩹', {'rtw': 1}, 2.0, 0, 2),
    'rd_na': ('RD · Notfall mit Notarzt', 'rd', MITTEL, '⚕️', {'rtw': 1, 'nef': 1}, 1.4, 0, 2),
    'sonstig': ('TH · Hilfeleistung', 'th', KLEIN, '❗', {'fw': 1}, 1.8, 0, 0),
}
ROLLEN = ('fw', 'dlk', 'rtw', 'nef')
ROLLEN_NAME = {'fw': 'Löschfahrzeug', 'dlk': 'DLK', 'rtw': 'RTW', 'nef': 'NEF'}

# Eigene Stichwörter: erstes passendes Muster gewinnt (Reihenfolge wichtig, Spezielles zuerst).
REGELN = [
    (r'p[\s-]*klemm|eingeklemmt|\bvu\W*p\b', 'vu_p'),
    (r'(\bvu\b|verkehrsunfall|unfall).*\bohne\b|\bohne\b.*(\bvu\b|verkehrsunfall|unfall)|sachschaden', 'vu_ohne'),
    (r'\bvu\b|verkehrsunfall|unfall', 'vu'),
    (r'\bmig\b|menschenleben|person(en)? in gefahr|eingeschlossen|vermisst', 'gebaeude_mig'),
    (r'\bbma\b|brandmelde', 'bma'),
    (r'rauchmelder|heimrauch', 'rauchmelder'),
    (r'wasser|rohrbruch', 'wasser'),
    (r'dachstuhl|\bf\s*[34]\b|gro(ss|ß)brand|\bb\s*[34]\b', 'dachstuhl'),
    (r'geb(ä|ae)ude|wohnung|haus(brand)?\b|kellerbrand|zimmer|\bf\s*2\b(?!.*(pkw|fahrzeug|kfz|auto))', 'gebaeude'),
    (r'kamin|schornstein', 'kamin'),
    (r'(pkw|kfz|fahrzeug|auto|lkw|bus).*brand|brand.*(pkw|kfz|fahrzeug|auto|lkw|bus)|pkw|kfz-brand', 'fahrzeugbrand'),
    (r'm(ü|ue)ll|papierkorb|container|tonne', 'muell'),
    (r'(ö|oe)l', 'oel'),
    (r'baum|ast\b|sturm', 'baum'),
    (r'\bp\s*t(ü|ue)r|person.*t(ü|ue)r|hilflose person', 'p_tuer'),
    (r't(ü|ue)r', 'tuer'),
    (r'trage', 'trage'),
    (r'notarzt|\bnef\b|\brea\b|reanimation|bewusstlos', 'rd_na'),
    (r'sturz|gest(ü|ue)rzt', 'rd_sturz'),
    (r'\brd\b|internist|atemnot|brustschmerz|notfall|rettungsdienst', 'rd_int'),
    (r'gas', 'gas'),
    (r'brand|feuer|\bf\s*1\b|\bb\s*1\b|rauch', 'klein'),
]


def einordnen(title):
    """Einsatzart zu einem (auch eigenen) Stichwort."""
    text = str(title or '').lower()
    for kind, entry in KATALOG.items():
        if text.strip() == entry[0].lower():
            return kind
    for pattern, kind in REGELN:
        if re.search(pattern, text):
            return kind
    return 'sonstig'


def art(inc):
    """Einsatzart eines Einsatzes; ältere Einsätze ohne kind werden über das Stichwort eingeordnet."""
    kind = inc.get('kind')
    return kind if kind in KATALOG else einordnen(inc.get('title'))


def bedarf(inc):
    """Fahrzeugbedarf {Rolle: Anzahl} für einen Einsatz."""
    return dict(KATALOG[art(inc)][4])


def gesamtbedarf(inc):
    return sum(bedarf(inc).values())


def dauer(inc):
    return KATALOG[art(inc)][5]


def info(inc):
    """Angaben für das Frontend: Art, Kategorie, Größe, Symbol, Brandgröße, Bedarf und Empfehlungstext."""
    title, kategorie, groesse, symbol, need, _, feuer, _ = KATALOG[art(inc)]
    teile = [f'{n}× {ROLLEN_NAME[r]}' for r in ROLLEN if (n := need.get(r))]
    return {'kind': art(inc), 'category': kategorie, 'size': groesse, 'icon': symbol, 'fire': feuer,
            'need_detail': need, 'recommendation': ' + '.join(teile)}


def ki_typen():
    """(Stichwort, Häufigkeit) für die KI-Leitstelle – vor allem kleine Einsätze."""
    return [(entry[0], entry[7]) for entry in KATALOG.values() if entry[7]]


def schnellstichwoerter():
    """Stichwörter für die Schnellauswahl der Leitstelle, nach Größe sortiert."""
    order = {KLEIN: 0, MITTEL: 1, GROSS: 2}
    items = [(kind, entry) for kind, entry in KATALOG.items() if kind != 'sonstig']
    items.sort(key=lambda item: (order[item[1][2]], item[1][1] == 'rd', item[1][0]))
    return [{'kind': kind, 'title': entry[0], 'icon': entry[3], 'size': entry[2],
             'short': entry[0].split('·')[-1].strip(), 'recommendation': info({'kind': kind})['recommendation']}
            for kind, entry in items]
