"""Einsatzkatalog: Einsatzarten mit Stichwort, Fahrzeugbedarf, Dauer und Kartendarstellung.

Jeder Einsatz bekommt beim Anlegen eine Einsatzart (`kind`). Die KI-Leitstelle wählt sie aus KATALOG,
eigene Stichwörter der Leitstelle ordnet `einordnen` über Schlüsselwörter zu.

Die Stichwörter folgen der AAO (game/aao.py): Der Titel beginnt mit dem AAO-Stichwort ('B 2 Y · …'); die AAO
bestimmt die Alarmierung der Feuerwehr, die Einsatzart Kartenbild, Dauer und den Bedarf für die KI mit
Spielerfahrzeugen. Reine RD-Einsätze laufen unter den Stichwörtern des Rhein-Erft-Kreises: INTERN, CHRG, GYN,
KIND, jeweils 1 (RTW) oder 2 (RTW mit Notarzt).

Bedarf je Einsatzart: fw = Löschfahrzeuge (HLF/LF), dlk = Drehleiter, rtw/nef = Rettungsdienst.
dauer: Faktor auf das Arbeitstempo (größer = schneller fertig). feuer: Brandgröße 0–3 für die Karte.
"""
import re

from game import aao

KLEIN, MITTEL, GROSS = 'klein', 'mittel', 'gross'

# kind: (Stichwort, Kategorie, Größe, Symbol, Bedarf, dauer, feuer, KI-Häufigkeit)
KATALOG = {
    'p_tuer': ('TH 1 · P Tür (Person hinter Tür)', 'th', KLEIN, '🚪', {'fw': 1, 'rtw': 1}, 2.0, 0, 4),
    'tuer': ('TH 1 · Türöffnung', 'th', KLEIN, '🔑', {'fw': 1}, 2.2, 0, 3),
    'trage': ('TH 1 · Tragehilfe', 'th', KLEIN, '🛏️', {'fw': 1, 'rtw': 1}, 2.2, 0, 3),
    'oel': ('TH 1 · Ölspur', 'th', KLEIN, '🛢️', {'fw': 1}, 2.0, 0, 3),
    'bma': ('BMA · Brandmeldeanlage', 'bma', KLEIN, '🔔', {'fw': 1}, 2.4, 0, 3),
    'rauchmelder': ('B 1 · Heimrauchmelder', 'brand', KLEIN, '📟', {'fw': 1}, 2.6, 0, 3),
    'wasser': ('TH Wasser · Wasserschaden', 'th', KLEIN, '💧', {'fw': 1}, 1.8, 0, 3),
    'baum': ('TH 1 · Baum auf Fahrbahn', 'th', KLEIN, '🌳', {'fw': 1}, 1.8, 0, 3),
    'muell': ('B 1 · Mülleimerbrand', 'brand', KLEIN, '🗑️', {'fw': 1}, 2.2, 1, 3),
    'klein': ('B 1 · Kleinbrand', 'brand', KLEIN, '🔥', {'fw': 1}, 2.0, 1, 3),
    'gas': ('ABC 1 · Gasgeruch', 'th', KLEIN, '⚠️', {'fw': 1}, 1.8, 0, 1),
    'tier': ('TH Tier · Tier in Notlage', 'th', KLEIN, '🐈', {'fw': 1}, 2.0, 0, 1),
    'veg': ('VEG 1 · Böschungsbrand', 'brand', KLEIN, '🌾', {'fw': 1}, 2.0, 1, 1.5),
    'fahrzeugbrand': ('B 2 · Fahrzeugbrand', 'brand', MITTEL, '🚗', {'fw': 3}, 1.0, 2, 2),
    'kamin': ('B 2 · Kaminbrand', 'brand', MITTEL, '🏠', {'fw': 3}, 1.0, 2, 1),
    # Verkehrsunfall: mit Patient (Rettungsdienst fährt mit) oder ohne Patient (nur Absichern, Betriebsstoffe)
    'vu': ('TH 1 · VU mit Patient', 'vu', MITTEL, '💥', {'fw': 3, 'rtw': 1}, 1.0, 0, 2),
    'vu_ohne': ('TH 1 · VU ohne Patient', 'vu', KLEIN, '🚗', {'fw': 1}, 1.8, 0, 2),
    # Gebäudebrand; MiG = Menschenleben in Gefahr (mehr Rettungsdienst, mit Notarzt)
    'gebaeude': ('B 2 · Gebäudebrand', 'brand', GROSS, '🏢', {'fw': 4, 'dlk': 1, 'rtw': 1}, 0.55, 3, 1),
    'gebaeude_mig': ('B 2 Y · Gebäudebrand MiG (Menschenleben in Gefahr)', 'brand', GROSS, '🆘',
                     {'fw': 4, 'dlk': 1, 'rtw': 2, 'nef': 1}, 0.5, 3, 1),
    'dachstuhl': ('B 3 · Dachstuhlbrand', 'brand', GROSS, '🏚️', {'fw': 4, 'dlk': 1, 'rtw': 1}, 0.5, 3, .3),
    'gewerbe': ('B 3 · Gewerbebrand', 'brand', GROSS, '🏭', {'fw': 4, 'dlk': 1, 'rtw': 1}, 0.45, 3, .3),
    'wald': ('VEG 2 · Waldbrand', 'brand', GROSS, '🌲', {'fw': 3}, 0.6, 3, .4),
    'vu_p': ('TH 2 · VU P-Klemmt (Person eingeklemmt)', 'vu', GROSS, '🚑', {'fw': 4, 'rtw': 2, 'nef': 1}, 0.6, 0, 1),
    'abc': ('ABC 2 · Gefahrgutunfall', 'th', GROSS, '☣️', {'fw': 3, 'rtw': 1}, 0.6, 0, .15),
    # Vollalarm (Schleife 7): alles rollt, die Arbeit dauert entsprechend. Häufigkeit 0: nie von der KI.
    'vollalarm': ('Schleife 7 · Vollalarm', 'brand', GROSS, '🚨', {'fw': 10, 'dlk': 3, 'rtw': 3, 'nef': 1}, 0.25, 3,
                  0),
    'manv': ('MANV 1 · Busunfall', 'vu', GROSS, '🚌', {'fw': 2, 'rtw': 3, 'nef': 1}, 0.6, 0, .15),
    # Rettungsdienst (Stichwörter Rhein-Erft-Kreis): Stufe 1 ohne, Stufe 2 mit Notarzt
    'rd_int': ('INTERN 1 · Internistischer Notfall', 'rd', KLEIN, '❤️', {'rtw': 1}, 2.0, 0, 3),
    'rd_atem': ('INTERN 1 · Atemnot', 'rd', KLEIN, '🫁', {'rtw': 1}, 2.0, 0, 2),
    'rd_krampf': ('INTERN 1 · Krampfanfall', 'rd', KLEIN, '⚡', {'rtw': 1}, 2.0, 0, 1),
    'rd_zucker': ('INTERN 1 · Unterzuckerung', 'rd', KLEIN, '🍬', {'rtw': 1}, 2.2, 0, 1),
    'rd_na': ('INTERN 2 · Bewusstlose Person', 'rd', MITTEL, '⚕️', {'rtw': 1, 'nef': 1}, 1.4, 0, 1.5),
    'rd_brust': ('INTERN 2 · Brustschmerz', 'rd', MITTEL, '💔', {'rtw': 1, 'nef': 1}, 1.4, 0, 1.5),
    'rd_rea': ('INTERN 2 · Reanimation', 'rd', MITTEL, '💓', {'rtw': 1, 'nef': 1}, 1.2, 0, 1),
    'rd_schlag': ('INTERN 2 · Schlaganfall', 'rd', MITTEL, '🧠', {'rtw': 1, 'nef': 1}, 1.4, 0, 1),
    'rd_sturz': ('CHRG 1 · Sturzverletzung', 'rd', KLEIN, '🩹', {'rtw': 1}, 2.0, 0, 2),
    'rd_schnitt': ('CHRG 1 · Schnittverletzung', 'rd', KLEIN, '🩸', {'rtw': 1}, 2.2, 0, 1),
    'rd_trauma': ('CHRG 2 · Sturz aus großer Höhe', 'rd', MITTEL, '🧗', {'rtw': 1, 'nef': 1}, 1.2, 0, .7),
    'rd_geburt': ('GYN 1 · Einsetzende Geburt', 'rd', KLEIN, '🤰', {'rtw': 1}, 1.8, 0, .5),
    'rd_gyn': ('GYN 2 · Blutung in der Schwangerschaft', 'rd', MITTEL, '🚼', {'rtw': 1, 'nef': 1}, 1.4, 0, .3),
    'rd_kind': ('KIND 1 · Verletztes Kind', 'rd', KLEIN, '🧸', {'rtw': 1}, 2.0, 0, 1),
    'rd_kind_na': ('KIND 2 · Kind mit Atemnot', 'rd', MITTEL, '👶', {'rtw': 1, 'nef': 1}, 1.4, 0, .5),
    'sonstig': ('TH 1 · Hilfeleistung', 'th', KLEIN, '❗', {'fw': 1}, 1.8, 0, 0),
}
# Stichwörter von vor der AAO (gespeicherte Räume, Version 5): alter Titel → Einsatzart.
ALTE_TITEL = {
    'TH · P Tür (Person hinter Tür)': 'p_tuer', 'TH · Türöffnung': 'tuer', 'TH · Tragehilfe': 'trage',
    'TH · Ölspur': 'oel', 'F · Rauchmelder (Fehlalarm)': 'rauchmelder', 'TH · Wasserschaden': 'wasser',
    'TH · Baum auf Fahrbahn': 'baum', 'F1 · Mülleimerbrand': 'muell', 'F1 · Kleinbrand': 'klein',
    'ABC · Gasgeruch': 'gas', 'F2 · Fahrzeugbrand': 'fahrzeugbrand', 'F2 · Kaminbrand': 'kamin',
    'VU · mit Patient': 'vu', 'VU · ohne Patient': 'vu_ohne', 'F2 · Gebäudebrand': 'gebaeude',
    'F2 · Gebäudebrand MiG (Menschenleben in Gefahr)': 'gebaeude_mig', 'F3 · Dachstuhlbrand': 'dachstuhl',
    'VU · P-Klemmt (Person eingeklemmt)': 'vu_p', 'TH · Hilfeleistung': 'sonstig',
    # Rettungsdienst bis Version 6 ohne Stufe, kurz danach RD 1/RD 2
    'RD · Internistischer Notfall': 'rd_int', 'RD · Sturzverletzung': 'rd_sturz', 'RD · Notfall mit Notarzt': 'rd_na',
    'RD 1 · Internistischer Notfall': 'rd_int', 'RD 1 · Sturzverletzung': 'rd_sturz', 'RD 1 · Atemnot': 'rd_atem',
    'RD 1 · Krampfanfall': 'rd_krampf', 'RD 2 · Notfall mit Notarzt': 'rd_na', 'RD 2 · Reanimation': 'rd_rea',
    'RD 2 · Schlaganfall': 'rd_schlag',
}
# Einsatzart zu einem AAO-Stichwort, wenn das Meldebild nichts Genaueres hergibt.
AAO_ART = {
    'B 1': 'klein', 'B 2': 'gebaeude', 'B 2 Y': 'gebaeude_mig', 'B 3': 'gewerbe', 'B 4': 'gewerbe', 'BMA': 'bma',
    'B Container': 'fahrzeugbrand', 'B Schiene': 'fahrzeugbrand', 'VEG 1': 'veg', 'VEG 2': 'wald', 'VEG 3': 'wald',
    'TH 1': 'sonstig', 'TH 2': 'vu_p', 'TH Y': 'vu_p', 'TH 3': 'vu_p', 'TH Öl': 'oel', 'TH Wasser': 'wasser',
    'TH Sturm': 'baum', 'TH Tier': 'tier', 'TH Bahn': 'vu_p', 'TH Drohne': 'sonstig', 'TH Strom': 'sonstig',
    'ABC 1': 'gas', 'ABC 2': 'abc', 'ABC 3': 'abc', 'MANV 1': 'manv', 'MANV 2': 'manv', 'Verpflegung': 'sonstig',
    'Nachschub': 'sonstig', 'Führung': 'sonstig', 'Schleife 7': 'vollalarm',
    'INTERN 1': 'rd_int', 'INTERN 2': 'rd_na', 'CHRG 1': 'rd_sturz', 'CHRG 2': 'rd_trauma',
    'GYN 1': 'rd_geburt', 'GYN 2': 'rd_gyn', 'KIND 1': 'rd_kind', 'KIND 2': 'rd_kind_na',
}
# Bei diesen Stichwörtern gilt immer AAO_ART (Menschenleben, viele Verletzte, Gefahrgut): Das Meldebild
# („Kellerbrand“, „Busunfall“) soll die Lage nicht kleiner machen.
AAO_VORRANG = {'B 2 Y', 'B 4', 'TH Y', 'TH 3', 'VEG 2', 'VEG 3', 'ABC 2', 'ABC 3', 'MANV 1', 'MANV 2'}
_FAMILIE = {'brand': 'f', 'bma': 'f', 'th': 'th', 'vu': 'th', 'rd': 'rd'}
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
    (r'geburt|entbindung|blasensprung|\bwehen\b|schwanger', 'rd_geburt'),
    (r'wasser|rohrbruch', 'wasser'),
    (r'dachstuhl|\bf\s*[34]\b|gro(ss|ß)brand|\bb\s*[34]\b', 'dachstuhl'),
    (r'geb(ä|ae)ude|wohnung|haus(brand)?\b|kellerbrand|zimmer|\bf\s*2\b(?!.*(pkw|fahrzeug|kfz|auto))', 'gebaeude'),
    (r'kamin|schornstein', 'kamin'),
    (r'(pkw|kfz|fahrzeug|auto|lkw|bus).*brand|brand.*(pkw|kfz|fahrzeug|auto|lkw|bus)|pkw|kfz-brand', 'fahrzeugbrand'),
    (r'm(ü|ue)ll|papierkorb|container|tonne', 'muell'),
    (r'(ö|oe)l', 'oel'),
    (r'katze|\btier|pferd|\bhund|vogel', 'tier'),
    (r'baum|ast\b|sturm', 'baum'),
    # Tür, aber nicht „gestürzt“/„abgestürzt“
    (r'\bp\s*t(ü|ue)r|person.*t(ü|ue)r(?!z)|hilflose person', 'p_tuer'),
    (r't(ü|ue)r(?!z)', 'tuer'),
    (r'trage', 'trage'),
    (r'\brea\b|reanimation|herzstillstand|kreislaufstillstand', 'rd_rea'),
    (r'schlaganfall|apoplex|\bstroke\b', 'rd_schlag'),
    (r'brustschmerz|herzinfarkt|\bacs\b|stenokard', 'rd_brust'),
    (r'notarzt|\bnef\b|bewusstlos', 'rd_na'),
    (r'absturz|aus (gro(ss|ß)er )?h(ö|oe)he|polytrauma|schwer verletzt', 'rd_trauma'),
    (r'sturz|gest(ü|ue)rzt', 'rd_sturz'),
    (r'schnitt|platzwunde|blutend', 'rd_schnitt'),
    (r'atemnot|luftnot|asthma', 'rd_atem'),
    (r'krampf|epilep', 'rd_krampf'),
    (r'unterzucker|hypoglyk|diabet', 'rd_zucker'),
    (r'\brd\b|internist|atemnot|brustschmerz|notfall|rettungsdienst', 'rd_int'),
    (r'gas', 'gas'),
    (r'brand|feuer|\bf\s*1\b|\bb\s*1\b|rauch', 'klein'),
    (r'\bkind|s(ä|ae)ugling|\bbaby', 'rd_kind'),  # zuletzt: „Brand im Kindergarten“ bleibt ein Brand
]


def einordnen(title):
    """Einsatzart zu einem (auch eigenen) Stichwort.

    Mit AAO-Stichwort ('B 2 · Küchenbrand') zählt das Meldebild nur, wenn es zur selben Familie (Brand,
    Hilfeleistung) gehört und genauer ist als der allgemeine Kleinbrand; sonst gilt AAO_ART."""
    text = str(title or '').lower()
    for kind, entry in KATALOG.items():
        if text.strip() == entry[0].lower():
            return kind
    if str(title or '').strip() in ALTE_TITEL:
        return ALTE_TITEL[str(title).strip()]
    stichwort = aao.stichwort_aus_titel(title)
    if stichwort and '·' in text:
        text = text.split('·', 1)[1]  # nur das Meldebild; 'B 3' selbst soll keine Regel auslösen
    regel = next((kind for pattern, kind in REGELN if re.search(pattern, text)), None)
    # Eigenes Stichwort (Raumeinstellungen): Einsatzart „wie“ ein Stichwort der AAO.
    wie = (aao.info(stichwort) or {}).get('wie') if stichwort else None
    standard = AAO_ART.get(stichwort) or AAO_ART.get(wie)
    if standard and (stichwort in AAO_VORRANG or wie in AAO_VORRANG or regel in (None, 'klein', 'sonstig')
                     or _FAMILIE[KATALOG[regel][1]] != _FAMILIE[KATALOG[standard][1]]):
        return standard
    return regel or 'sonstig'


def migriere_titel(title):
    """Titel eines Katalog-Einsatzes von vor der AAO → neuer Titel ('F2 · Gebäudebrand' → 'B 2 · Gebäudebrand')."""
    kind = ALTE_TITEL.get(str(title or '').strip())
    return KATALOG[kind][0] if kind else title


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
