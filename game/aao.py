"""Alarm- und Ausrückeordnung (AAO) der FF Westbummeln: Daten und Auflösung in Fahrzeuge.

Quelle: „Alarm- und Ausrückeordnung (AAO)“, Entwurf Stand 10.11.2026 (Stichworte in Anlehnung an NRW).
Keine Django-Abhängigkeit; die Spiellogik (game.engine) ruft `vorschlag()` auf.

Alarmierung je Stichwort als Regeltext, nah am PDF:

    'zuständig: 1 HLF/LF/TLF (LZ6: TLF 16/25); LZ1 oder LZ2 oder LZ6: 1 DLK [Rettungshöhe über 8 m]'

- Abschnitte mit „;“, je Abschnitt „Einheit: Fahrzeug, Fahrzeug“.
- Einheit: `zuständig` (LZ des Einsatzbereichs), `LZ1` … `LZ6`, `LZ1 oder LZ6` (das nächste freie), `alle LZ`.
- Fahrzeug: Anzahl und Typ (`1 DLK 23/12`) oder Typgruppe (`1 HLF/LF/TLF`, `1 DLK`, `1 RW/RW-L`); `alle` = die
  ganze Einheit.
- `(LZ6: TLF 16/25)` = Sonderfall, wenn diese Einheit zuständig ist. `[Bedingung]` = nur bei Bedarf (optional).
- `basis` = „Wie B 2 Y, zusätzlich …“: die Regeln der Basis gelten mit (Anzahlen addieren sich).
"""
import contextvars
import re
from contextlib import contextmanager
from functools import lru_cache

from game import flotte as _flotte

# ------------------------------------------------------------------ Einheiten (Abschnitt 1 und 2)

LOESCHZUEGE = ('LZ1', 'LZ2', 'LZ3', 'LZ4', 'LZ5', 'LZ6')
EINHEITEN = {k: e['name'] for k, e in _flotte.EINHEITEN.items()}
FACHGEBIETE = {k: e['fachgebiet'] for k, e in _flotte.EINHEITEN.items()}
# Fahrzeuge je Einheit als Regeltext, aus der Spielflotte (game/flotte.py); dient zum Prüfen der Regeln und als
# Testflotte.
AAO_FLOTTE = {e: ', '.join(f'{n} {typ}' for typ, n in bestand) for e, bestand in _flotte.BESTAND.items()}

# Typgruppen in Regeln („HLF/LF“, „DLK“). Reihenfolge = Vorrang bei der Auswahl.
TYPGRUPPEN = {
    'HLF': ('HLF 20',),
    'LF': ('LF 20', 'LF 20 KatS', 'TSF'),
    'TLF': ('TLF 16/25', 'TLF-W'),
    'DLK': ('DLK 23/12', 'DLK 18/12', 'DLK 12/9-LF'),
}
# Gleichwertige Fahrzeuge für den Ersatz, wenn das verlangte Fahrzeug fehlt oder nicht frei ist.
GLEICHWERTIG = (
    ('HLF 20', 'LF 20', 'LF 20 KatS', 'TLF 16/25', 'TSF'),
    ('DLK 23/12', 'DLK 18/12', 'DLK 12/9-LF'),
    ('ELW 1', 'ELW 2'),
    ('KdoW', 'KdoW Drohne'),
    ('RW', 'RW-L'),
    ('WLF', 'WLF-K'),
    ('GW-L1', 'GW-L2'),
    ('GW-Dekon P', 'GW-Dekon G'),
)
WLF = 'WLF'
WLF_TYPEN = ('WLF', 'WLF-K')  # tragen Abrollbehälter

# ------------------------------------------------------------------ Stichworte (Abschnitte 3–7)

RD_POL = ('Rettungsdienst', 'Polizei')
PRESSE = 'Kreispressesprecher'

STICHWORTE = {
    # Brand
    'B 1': dict(gruppe='Brand', name='Kleinbrand', beschreibung='Mülleimer, Kleinfeuer, Fahrzeugbrand klein',
                alarm='zuständig: 1 HLF/LF/TLF (LZ6: TLF 16/25)'),
    'B 2': dict(gruppe='Brand', name='Mittelbrand',
                beschreibung='Zimmer-/Wohnungsbrand, Dachstuhlbrand klein, Pkw-/Lkw-Brand',
                alarm='zuständig: 1 HLF 20 (LZ6: TLF 16/25), 1 LF 20 (LZ6: TSF), 1 KdoW (LZ6: KdoW Drohne); '
                      'LZ1 oder LZ2 oder LZ6: 1 DLK; LZ1 oder LZ6: 1 ELW 1'),
    'B 2 Y': dict(gruppe='Brand', name='Brand, Menschenleben in Gefahr', basis='B 2', meldungen=RD_POL,
                  alarm='LZ1: 1 HLF 20, 1 RW; LZ2: 1 GW-A/S; LZ3: 1 KdoW'),
    'B 3': dict(gruppe='Brand', name='Großbrand', beschreibung='Gewerbe-/Industriebrand, Brand mehrerer Gebäude',
                basis='B 2 Y', meldungen=(PRESSE,),
                alarm='LZ3: 1 ELW 2, 1 KRAD; LZ4: 1 HLF 20, 1 SW 2000, 1 TLF-W; LZ5: 1 HLF 20, 1 LF 20; '
                      'LZ6: 1 TLF 16/25, 1 WLF, 1 AB-Wasser; LZ1: 1 GW-L2'),
    'B 4': dict(gruppe='Brand', name='Sonderlage', beschreibung='Großschadenslage / Flächenlage', basis='B 3',
                hinweis='Alle LZ nach Anordnung der Einsatzleitung, LZ 3 (ELW 2) als Führungsstelle',
                meldungen=('Kreisbrandmeister: Nachforderung überörtlicher Kräfte',),
                alarm='alle LZ: 1 HLF/LF/TLF (LZ6: TLF 16/25); LZ1: 1 GW-L1, 1 WLF, 1 AB-Küche; '
                      'LZ5: 1 GW-L2, 1 NEA 200'),
    'BMA': dict(gruppe='Brand', name='Brandmeldeanlage', beschreibung='Brandmeldeanlage ausgelöst',
                alarm='zuständig: 1 HLF/LF/TLF (LZ6: TLF 16/25); '
                      'LZ1 oder LZ2 oder LZ6: 1 DLK [Rettungshöhe über 8 m]; LZ1 oder LZ6: 1 ELW 1 [nach Objekt]'),
    'B Container': dict(gruppe='Brand', name='Container / Großfahrzeug', beschreibung='Brand Lkw, Bus, Container',
                        alarm='zuständig: 1 HLF/LF/TLF (LZ6: TLF 16/25); LZ4: 1 TLF-W; LZ6: 1 WLF-K [Abtransport], '
                              '1 AB-Mulde [Abtransport]'),
    'B Schiene': dict(gruppe='Brand', name='Schiene', beschreibung='Brand an Bahnanlage / Schienenfahrzeug',
                      orte=('schiene',),
                      alarm='zuständig: 1 HLF/LF/TLF (LZ6: TLF 16/25); LZ4: 1 TLF-W, 1 SW 2000; '
                            'LZ1 oder LZ6: 1 RW/RW-L, 1 ELW 1'),
    # Vegetation
    'VEG 1': dict(gruppe='Vegetation', name='Kleiner Vegetationsbrand',
                  beschreibung='Kleiner Flächen-, Wiesen-, Böschungsbrand', orte=('feld', 'wald'),
                  alarm='LZ4: 1 TLF-W; zuständig: 1 HLF/LF/TLF (LZ6: TLF 16/25)'),
    'VEG 2': dict(gruppe='Vegetation', name='Flächen-/Waldbrand', beschreibung='Größerer Flächen- oder Waldbrand',
                  orte=('feld', 'wald'),
                  alarm='LZ4: 2 TLF-W, 1 LF 20 KatS, 1 SW 2000, 1 KdoW; zuständig: 1 HLF/LF; '
                        'LZ6: 1 WLF, 1 AB-Wasser; LZ1 oder LZ6: 1 ELW 1'),
    'VEG 3': dict(gruppe='Vegetation', name='Großer Waldbrand', beschreibung='Großer Waldbrand, unwegsames Gelände',
                  orte=('feld', 'wald'), basis='VEG 2', meldungen=(PRESSE,),
                  alarm='LZ4: alle; LZ6: 1 KdoW Drohne; LZ3: 1 ELW 2, 2 KRAD; LZ1: 1 GW-L1, 1 WLF, 1 AB-Küche; '
                        'LZ5: 1 LF 20, 1 MTF, 1 FwAnh E-Mobil'),
    # Technische Hilfeleistung
    'TH 1': dict(gruppe='Technische Hilfe', name='Kleine Hilfeleistung', beschreibung='Tür öffnen, Ölspur, Baum',
                 alarm='zuständig: 1 HLF/LF/TLF'),
    'TH 2': dict(gruppe='Technische Hilfe', name='Mittlere Hilfeleistung',
                 beschreibung='Verkehrsunfall mit Einklemmung, Gebäudeschaden',
                 alarm='zuständig: 1 HLF 20 (LZ6: TLF 16/25); LZ1 oder LZ6: 1 RW/RW-L, 1 ELW 1'),
    'TH Y': dict(gruppe='Technische Hilfe', name='Hilfeleistung, Menschenleben in Gefahr',
                 beschreibung='VU mit mehreren eingeklemmten Personen', basis='TH 2', meldungen=RD_POL,
                 alarm='LZ1 oder LZ6: 1 RW/RW-L; zuständig: 1 LF 20 (LZ6: TSF); LZ3: 1 KdoW'),
    'TH 3': dict(gruppe='Technische Hilfe', name='Große Hilfeleistung',
                 beschreibung='Gebäudeeinsturz, schwerer Unfall mit vielen Fahrzeugen', basis='TH Y',
                 meldungen=(PRESSE,),
                 alarm='LZ6: 1 WLF-K, 1 AB-Rüst; LZ3: 1 ELW 2; LZ1: 1 HLF 20, 1 GW-L2; '
                       'LZ5: 1 HLF 20, 1 NEA 200 [Stromausfall]'),
    'TH Öl': dict(gruppe='Technische Hilfe', name='Ölschaden',
                  beschreibung='Ölschaden, Betriebsstoffe, Gewässerverunreinigung',
                  alarm='zuständig: 1 HLF/LF/TLF; LZ6: 1 RW-L, 1 WLF [größere Menge], 1 AB-G [größere Menge]'),
    'TH Wasser': dict(gruppe='Technische Hilfe', name='Wasserschaden',
                      beschreibung='Wasserschaden, Rohrbruch, Unwetter, Überflutung',
                      alarm='zuständig: 1 HLF/LF/TLF, 1 MTF; LZ4: 1 SW 2000 [größere Lage]; '
                            'LZ5: 1 GW-L2 [größere Lage], 1 NEA 200 [Stromausfall]'),
    'TH Sturm': dict(gruppe='Technische Hilfe', name='Sturm / Unwetter',
                     beschreibung='Unwetterlage, viele Einsatzstellen',
                     hinweis='Alle LZ jeweils im eigenen Bereich', meldungen=(PRESSE,),
                     alarm='alle LZ: 1 HLF/LF/TLF; LZ3: 1 ELW 2, 2 KRAD; LZ6: 1 KdoW Drohne, 1 WLF-K; '
                           'LZ5: 1 NEA 200 [Stromausfall]'),
    'TH Tier': dict(gruppe='Technische Hilfe', name='Tierrettung', beschreibung='Tierrettung',
                    alarm='zuständig: 1 HLF/LF/TLF; LZ1 oder LZ6: 1 RW/RW-L [Großtier]'),
    'TH Bahn': dict(gruppe='Technische Hilfe', name='Unfall an der Schiene', beschreibung='Unfall an der Schiene',
                    orte=('schiene',), meldungen=(*RD_POL, 'Bahnbetreiber'),
                    alarm='zuständig: 1 HLF 20 (LZ6: TLF 16/25); LZ1 oder LZ6: 2 RW/RW-L, 1 ELW 1; LZ3: 1 ELW 2'),
    'TH Drohne': dict(gruppe='Technische Hilfe', name='Drohne',
                      beschreibung='Lageerkundung / Personensuche aus der Luft',
                      alarm='LZ6: 1 KdoW Drohne; LZ3: 1 KRAD'),
    'TH Strom': dict(gruppe='Technische Hilfe', name='Notstrom', beschreibung='Stromausfall, Notstromversorgung',
                     alarm='LZ5: 1 GW-L2, 1 NEA 200, 1 HLF 20'),
    # Gefahrstoffe
    'ABC 1': dict(gruppe='Gefahrstoffe', name='Kleiner Gefahrstoffeinsatz',
                  beschreibung='Kleiner Gefahrgutaustritt, unklare Geruchslage',
                  alarm='zuständig: 1 HLF/LF/TLF; LZ2: 1 GW-Mess, 1 KdoW; LZ1 oder LZ6: 1 ELW 1'),
    'ABC 2': dict(gruppe='Gefahrstoffe', name='Mittlerer Gefahrgutunfall', beschreibung='Gefahrgut, Personenschaden',
                  basis='ABC 1', meldungen=('Rettungsdienst',),
                  alarm='LZ2: 1 HLF 20, 1 GW-Dekon P, 1 GW-A/S; LZ6: 1 WLF, 1 AB-G; LZ3: 1 ELW 2'),
    'ABC 3': dict(gruppe='Gefahrstoffe', name='Großes Gefahrgut-/CBRN-Ereignis', beschreibung='Großes CBRN-Ereignis',
                  basis='ABC 2', meldungen=(PRESSE, 'Weitere Kräfte aus dem Kreis'),
                  alarm='LZ2: alle; LZ1: 1 GW-L1, 1 WLF, 1 AB-Küche, 1 Anh Kühlung; '
                        'LZ6: 1 WLF-K, 1 AB-Aufenthalt; LZ5: 1 GW-L2, 1 NEA 200'),
    # MANV und sonstige Lagen
    'MANV 1': dict(gruppe='MANV / Sonstiges', name='MANV bis 10 Betroffene', beschreibung='Massenanfall von Verletzten',
                   meldungen=('Rettungsdienst',),
                   alarm='zuständig: 1 HLF 20 (LZ6: TLF 16/25), 1 MTF; LZ1 oder LZ6: 1 ELW 1'),
    'MANV 2': dict(gruppe='MANV / Sonstiges', name='MANV über 10 Betroffene',
                   beschreibung='Massenanfall von Verletzten',
                   basis='MANV 1', meldungen=(PRESSE,),
                   alarm='LZ3: 1 ELW 2, 2 KRAD; LZ1: 1 HLF 20, 1 MTF, 1 GW-L1; LZ2: 1 MTF; '
                         'LZ6: 1 WLF-K, 1 AB-Aufenthalt'),
    'Verpflegung': dict(gruppe='MANV / Sonstiges', name='Verpflegung',
                        beschreibung='Einsatzverpflegung bei langen Einsätzen',
                        alarm='LZ1: 1 GW-L1, 1 WLF, 1 AB-Küche, 1 Anh Kühlung; '
                              'LZ6: 1 WLF-K [bei Bedarf], 1 AB-Aufenthalt [bei Bedarf]'),
    'Nachschub': dict(gruppe='MANV / Sonstiges', name='Nachschub / Logistik',
                      beschreibung='Material-, Wechsellader- und Atemschutznachschub',
                      alarm='LZ1: 1 GW-L2; LZ6: 1 WLF-K, 1 AB-Mulde; LZ2: 1 GW-A/S; '
                            'LZ5: 1 GW-L2 [bei Bedarf], 1 NEA 200 [Stromausfall]'),
    'Führung': dict(gruppe='MANV / Sonstiges', name='Führung / Lage', beschreibung='Führungsstelle, Lagedarstellung',
                    alarm='LZ3: 1 ELW 2, 1 KdoW, 2 KRAD; LZ6: 1 KdoW Drohne; LZ1 oder LZ6: 1 ELW 1'),
    # Sonderalarm (nicht im PDF): Vollalarm über die Sammelschleife 7, alles rollt. Die KI erzeugt ihn nie
    # (nicht im Einsatzkatalog game/einsaetze.py), nur die Leitstelle von Hand.
    'Schleife 7': dict(gruppe='Sonderalarm', name='Vollalarm – alles rollt',
                       beschreibung='Alle Löschzüge mit allen Fahrzeugen (Großschadenslage, Katastrophe)',
                       hinweis='Alle sechs Löschzüge rücken mit allen Fahrzeugen aus, LZ 3 (ELW 2) als Führungsstelle. '
                               'Für 6 Abrollbehälter gibt es nur 3 WLF – die übrigen Behälter im Pendel nachholen.',
                       meldungen=(PRESSE, 'Kreisbrandmeister: Nachforderung überörtlicher Kräfte', *RD_POL),
                       rd={'RTW': 3, 'NEF': 1},  # der ganze Rettungsdienst der Flotte
                       alarm='LZ1: alle; LZ2: alle; LZ3: alle; LZ4: alle; LZ5: alle; LZ6: alle'),
}

# Rettungsdienst nach den Einsatzstichwörtern des Rhein-Erft-Kreises (Rettungsdienstbedarfsplan, Anlage 01
# „Einsatzstichwörter Rettungsdienst“, Stand April 2016): je Notfallart Stufe 1 ohne Notarztindikation (RTW) und
# Stufe 2 mit Notarztindikation (RTW + NEF). Keine Feuerwehr, nur RTW/NEF über die Leitstelle (rd = Bedarf, siehe
# rd_bedarf); eigene Regeln in den Raumeinstellungen können Feuerwehr dazunehmen (z. B. First Responder).
RD_ARTEN = (
    ('INTERN', 'Internistischer Notfall', 'Atemnot, Brustschmerz, Krampfanfall, Unterzucker, Bewusstlosigkeit'),
    ('CHRG', 'Chirurgischer Notfall', 'Sturz, Schnittverletzung, Knochenbruch, Sturz aus Höhe'),
    ('GYN', 'Gynäkologischer Notfall', 'Einsetzende Geburt, Komplikation in der Schwangerschaft'),
    ('KIND', 'Kindernotfall', 'Verletztes oder erkranktes Kind'),
)
for _code, _name, _beispiele in RD_ARTEN:
    STICHWORTE[f'{_code} 1'] = dict(gruppe='Rettungsdienst', name=f'{_name} ohne Notarzt', beschreibung=_beispiele,
                                    meldungen=('Rettungsdienst',), rd={'RTW': 1}, alarm='')
    STICHWORTE[f'{_code} 2'] = dict(gruppe='Rettungsdienst', name=f'{_name} mit Notarzt', beschreibung=_beispiele,
                                    meldungen=('Rettungsdienst',), rd={'RTW': 1, 'NEF': 1}, alarm='')

# Stufen je Familie; „ab B 2“ heißt: B 2 und alle höheren Stufen derselben Familie.
FAMILIEN = (
    ('B 1', 'B 2', 'B 2 Y', 'B 3', 'B 4'),
    ('TH 1', 'TH 2', 'TH Y', 'TH 3'),
    ('VEG 1', 'VEG 2', 'VEG 3'),
    ('ABC 1', 'ABC 2', 'ABC 3'),
    ('MANV 1', 'MANV 2'),
    *((f'{code} 1', f'{code} 2') for code, _, _ in RD_ARTEN),
)

# Besondere Regelungen (Abschnitt 8): (Name, ab Stichworten, Einheit, Typen, Anzahl). Sie gelten mindestens –
# stehen die Fahrzeuge schon in der Alarmierung, ändert sich nichts.
BESONDERE = (
    ('Wasserversorgung', ('B 3', 'VEG 2'), 'LZ4', 'SW 2000', 1),
    ('Führungsdienst', ('B 2 Y', 'TH Y', 'VEG 2', 'ABC 2'), 'LZ1 oder LZ6', 'ELW 1', 1),
    ('Führungsdienst', ('B 3', 'TH 3', 'VEG 3', 'ABC 3', 'MANV 2'), 'LZ3', 'ELW 2', 1),
)
PRESSE_AB = ('B 3', 'VEG 3', 'TH 3', 'ABC 3', 'MANV 2')

# Alte Stichworte (vor der AAO) → neue. Gespeicherte Räume und der Maßnahmen-Katalog nutzen das.
ALT = {
    'F1': 'B 1', 'F2': 'B 2', 'F2Y': 'B 2 Y', 'F3': 'B 3', 'F4': 'B 4', 'TH': 'TH 1', 'THY': 'TH Y',
    'VU': 'TH 1', 'F': 'B 1', 'BMA': 'BMA', 'GAS': 'ABC 1', 'THWASSERSCHADEN': 'TH Wasser', 'THOEL': 'TH Öl',
    # Rettungsdienst bis Version 6 ohne Stufe, kurz danach RD 1/RD 2
    'RD': 'INTERN 1', 'RD1': 'INTERN 1', 'RD2': 'INTERN 2',
}

# ------------------------------------------------------------------ Einsatzbereiche

# Zuständiger LZ und Nachbar-LZ je Einsatzort: die zwei Löschzüge mit der kürzesten Fahrzeit über das
# Straßennetz (Fahrzeit nach Straßenart aus PR #42, Wachen-Standorte aus game/flotte.py: LZ 1 Mitte am Gebäude
# „Freiwillige Feuerwehr“, LZ 5 West an der gedruckten „LZ1“-Wache usw.). Neu berechnen mit
# `python tools/einsatzbereiche.py`. Ausgleich: Jeder LZ hat mindestens drei Orte; ein LZ mit zu wenigen
# übernimmt Orte, bei denen er höchstens 1,5 s langsamer ist (LZ 5 West: Marktplatz, Waldstraße, Am Rathauspark,
# dort ist LZ 1 Nachbar).
EINSATZBEREICHE = {
    'Hauptstraße': ('LZ1', 'LZ2'), 'Marktplatz': ('LZ5', 'LZ1'), 'Schulstraße': ('LZ6', 'LZ4'),
    'Waldstraße': ('LZ5', 'LZ1'), 'Dorfstraße': ('LZ3', 'LZ6'), 'Nelkenweg': ('LZ6', 'LZ2'),
    'Mathias-Berg-Straße': ('LZ6', 'LZ2'), 'Robin-Hof-Straße': ('LZ3', 'LZ6'), 'Werkstraße': ('LZ3', 'LZ6'),
    'Buchenstraße': ('LZ6', 'LZ3'), 'Eichenstraße': ('LZ4', 'LZ1'), 'Bachstraße': ('LZ3', 'LZ1'),
    'Flurstraße': ('LZ4', 'LZ6'), 'Tannenweg': ('LZ4', 'LZ6'), 'Ahornallee': ('LZ6', 'LZ4'),
    'Kreuzbergstraße': ('LZ4', 'LZ6'), 'Jägerstraße': ('LZ1', 'LZ2'), 'Scheunenweg': ('LZ4', 'LZ1'),
    'Blütenstraße': ('LZ4', 'LZ1'), 'Sportplatzring': ('LZ1', 'LZ4'), 'Kirchstraße': ('LZ2', 'LZ1'),
    'Rosenstraße': ('LZ2', 'LZ1'), 'Sonnenstraße': ('LZ2', 'LZ1'), 'Mozartweg': ('LZ6', 'LZ3'),
    'Uferstraße': ('LZ3', 'LZ1'), 'Mühlenweg': ('LZ3', 'LZ6'), 'Gartenweg': ('LZ3', 'LZ6'),
    'Wiesenstraße': ('LZ3', 'LZ6'), 'Bummelbachweg': ('LZ3', 'LZ6'), 'Dorflick': ('LZ3', 'LZ6'),
    'Bürgerstraße': ('LZ3', 'LZ6'), 'Forstweg': ('LZ4', 'LZ1'), 'Feldweg': ('LZ4', 'LZ6'),
    'Am Rathauspark': ('LZ5', 'LZ1'), 'Erlenstraße': ('LZ6', 'LZ3'),
}

# Merkmale der Einsatzorte für die KI (VEG nur an Feld/Wald). Eine Bahnstrecke gibt es auf der Karte nicht,
# deshalb erzeugt die KI keine Schienen-Stichworte.
ORTE = {
    'Waldstraße': ('wald',), 'Forstweg': ('wald',), 'Jägerstraße': ('wald',), 'Eichenstraße': ('wald',),
    'Kreuzbergstraße': ('wald', 'feld'), 'Feldweg': ('feld',), 'Flurstraße': ('feld',), 'Scheunenweg': ('feld',),
    'Wiesenstraße': ('feld', 'gewaesser'), 'Gartenweg': ('feld', 'gewaesser'), 'Bummelbachweg': ('feld', 'gewaesser'),
    'Dorflick': ('feld',), 'Mühlenweg': ('gewaesser',), 'Uferstraße': ('gewaesser',), 'Bachstraße': ('gewaesser',),
    'Werkstraße': ('gewerbe',),
}


# ------------------------------------------------------------------ Hilfsfunktionen

def _norm(typ):
    """Typname zum Vergleichen: Groß/klein, Leerzeichen, Bindestriche, Punkte egal („AB-Schlauch“ = „AB Schlauch“)."""
    return re.sub(r'[\s\-_.]', '', str(typ)).lower()


_GLEICH = {_norm(t): group for group in GLEICHWERTIG for t in group}
_TYPNAMEN = {_norm(t) for t in _flotte.TYPEN}
_WLF_NORM = {_norm(t) for t in WLF_TYPEN}


def einheit_von(v):
    """'LZ1', 'LZ6', 'RD' … aus einem Fahrzeug (game/flotte.py: `einheit`; alte Flotte: `unit` = Zahl)."""
    e = v.get('einheit', v.get('unit'))
    if isinstance(e, int):
        return f'LZ{e}'
    return re.sub(r'\s', '', str(e or '')).upper()


def typ_von(v):
    return v.get('typ') or v.get('kind') or ''


def kurz(e):
    """'LZ1' → 'LZ 1', sonst unverändert."""
    return f'LZ {e[2:]}' if re.fullmatch(r'LZ\d', e or '') else e


def _typen(text):
    """'HLF/LF/TLF' → ['HLF 20', 'LF 20', …]; Typnamen mit Schrägstrich ('DLK 23/12', 'GW-A/S') bleiben ein Typ."""
    text = text.strip()
    if text in TYPGRUPPEN:
        return list(TYPGRUPPEN[text])
    if '/' not in text or _norm(text) in _TYPNAMEN:
        return [text]
    return [t for part in text.split('/') for t in _typen(part)]


_ITEM = re.compile(r'^(?P<n>\d+|alle)\s*(?P<typ>[^(\[]*?)\s*(?:\((?P<sonder>[^)]*)\))?\s*(?:\[(?P<bed>[^\]]*)\])?$')


def parse_alarm(text, quelle=''):
    """Regeltext → Liste von Regeln (dict: einheiten, typen, typ_text, anzahl, optional, bedingung, sonder, quelle)."""
    regeln = []
    for abschnitt in filter(None, (a.strip() for a in text.split(';'))):
        einheit, _, items = abschnitt.partition(':')
        einheit = einheit.strip()
        for item in filter(None, (i.strip() for i in items.split(','))):
            m = _ITEM.match(item)
            if not m:
                raise ValueError(f'AAO-Regel nicht lesbar: {item!r} ({quelle})')
            sonder = {}
            if m['sonder']:
                unit, _, typ = m['sonder'].partition(':')
                sonder[unit.strip()] = _typen(typ)
            alle = m['n'] == 'alle'
            regeln.append({
                'einheit': einheit, 'typ_text': 'alle Fahrzeuge' if alle else m['typ'].strip(),
                'typen': [] if alle else _typen(m['typ']), 'anzahl': 0 if alle else int(m['n']), 'alle': alle,
                'optional': bool(m['bed']), 'bedingung': (m['bed'] or '').strip(), 'sonder': sonder,
                'quelle': quelle,
            })
    return regeln


def flotte_liste(flotte=None):
    """AAO_FLOTTE als Fahrzeugliste [{'id', 'typ', 'einheit'}] (Testflotte)."""
    fahrzeuge = []
    for einheit, text in (flotte or AAO_FLOTTE).items():
        for item in text.split(','):
            n, typ = item.strip().split(' ', 1)
            for i in range(int(n)):
                fahrzeuge.append({'id': f'{einheit}-{_norm(typ)}-{i + 1}', 'typ': typ, 'einheit': einheit,
                                  'call': f'{kurz(einheit)} {typ}' + (f' {i + 1}' if int(n) > 1 else '')})
    return fahrzeuge


# ------------------------------------------------------------------ Stichworte nachschlagen

def _compact(text):
    return re.sub(r'\s', '', str(text or '')).upper().replace('Ö', 'OE')


_KEYS = {_compact(k): k for k in STICHWORTE}

# ------------------------------------------------------------------ Eigene Stichworte eines Raums
# Die Raumverwaltung kann eigene Stichworte anlegen (Raumeinstellungen → AAO; game.engine prüft sie). Sie gelten
# nur in ihrem Raum: game.engine setzt sie für die Dauer einer Aktion bzw. eines Spieltakts mit `raum()`.
EIGENE_GRUPPE = 'Eigene Stichworte'
_EIGENE = contextvars.ContextVar('aao_eigene_stichworte', default=None)


def _eigene():
    return _EIGENE.get() or {}


def eigenes_stichwort(key, d):
    """Gespeichertes eigenes Stichwort (name, beschreibung, alarm, wie, rtw, nef) im Format von STICHWORTE."""
    rd = {typ: n for typ, n in (('RTW', d.get('rtw', 0)), ('NEF', d.get('nef', 0))) if n}
    eintrag = dict(gruppe=EIGENE_GRUPPE, name=d['name'], beschreibung=d.get('beschreibung', ''),
                   alarm=d.get('alarm', ''), wie=d.get('wie', ''), eigen=True)
    if rd:
        eintrag.update(meldungen=('Rettungsdienst',), rd=rd)
    return eintrag


@contextmanager
def raum(eigene):
    """Eigene Stichworte eines Raums ({Stichwort: gespeicherte Daten}) für die Dauer des Blocks."""
    token = _EIGENE.set({k: eigenes_stichwort(k, d) for k, d in (eigene or {}).items()})
    try:
        yield
    finally:
        _EIGENE.reset(token)


def info(stichwort):
    """Daten eines Stichworts (AAO oder eigenes des aktuellen Raums); None, wenn unbekannt."""
    return STICHWORTE.get(stichwort) or _eigene().get(stichwort)


def bekannt(stichwort):
    return info(stichwort) is not None


def alle_stichworte():
    return [*STICHWORTE, *_eigene()]


def normalisiere(text):
    """'B2Y', 'b 2 y', 'F2', 'TH1' → 'B 2 Y', 'B 2', 'TH 1'. None, wenn unbekannt (auch eigene Stichworte)."""
    compact = _compact(text)
    return (_KEYS.get(compact) or ALT.get(compact)
            or next((k for k in _eigene() if _compact(k) == compact), None))


def mit_eigenen(stichwort, eigene=()):
    """eigene (Regeltexte des Raums) plus die Regeltexte eigener Stichworte in der Kette – Schlüssel für regeln()."""
    texte = {s: info(s)['alarm'] for s in kette(stichwort) if info(s).get('eigen')}
    texte.update(dict(eigene))
    return tuple(sorted(texte.items()))


def ist_standard(text):
    """Gehört der Text zu einem Stichwort der AAO (oder einem alten Kürzel)? Eigene Stichworte zählen nicht."""
    compact = _compact(text)
    return compact in _KEYS or compact in ALT


def stichwort_aus_titel(title):
    """'B 2 · Wohnungsbrand' → 'B 2'; altes 'F1 · Kleinbrand' → 'B 1'; 'TH · Wasserschaden' → 'TH Wasser'."""
    title = str(title or '')
    head, sep, rest = title.partition('·')
    key = normalisiere(head)
    if key == 'TH 1' and re.sub(r'\s', '', head).upper() == 'TH' and 'wasser' in rest.lower():
        return 'TH Wasser'
    if key:
        return key
    # Ohne „·“: längstes bekanntes Stichwort am Anfang („B 2 Y Wohnungsbrand“).
    for k in sorted(alle_stichworte(), key=len, reverse=True):
        if re.match(re.escape(k) + r'(\b|$)', title.strip(), re.IGNORECASE):
            return k
    first = title.split()[0] if title.split() else ''
    return normalisiere(first)


def titel(stichwort, meldebild=''):
    meldebild = str(meldebild or '').strip() or info(stichwort)['name']
    return f'{stichwort} · {meldebild}'


def migriere_titel(title):
    """Alter Titel → neuer Titel mit AAO-Stichwort ('F1 · Kleinbrand' → 'B 1 · Kleinbrand'). Unbekanntes bleibt."""
    key = stichwort_aus_titel(title)
    if not key:
        return title
    head, sep, rest = str(title).partition('·')
    if sep:
        return f'{key} · {rest.strip()}' if head.strip() != key else title
    if normalisiere(title):
        return titel(key)
    return title


def stufe(stichwort):
    """Zahl der Stufe im Stichwort (B 2 Y = 2, TH Öl = 1)."""
    m = re.search(r'(\d)', stichwort or '')
    return max(1, int(m.group(1))) if m else 1


def ab(stichwort, schwellen):
    """True, wenn stichwort eine der Schwellen oder eine höhere Stufe derselben Familie ist."""
    for familie in FAMILIEN:
        if stichwort in familie:
            rang = familie.index(stichwort)
            if any(s in familie and familie.index(s) <= rang for s in schwellen):
                return True
    return False


def kette(stichwort):
    """Basis-Kette, z. B. B 3 → ['B 2', 'B 2 Y', 'B 3']."""
    result = []
    while stichwort:
        result.insert(0, stichwort)
        stichwort = info(stichwort).get('basis')
    return result


@lru_cache
def regeln(stichwort, eigene=()):
    """Alle Regeln eines Stichworts inklusive Basis-Stufen und besonderer Regelungen (nicht verändern: Cache).

    eigene: Regeltexte eines Raums, die die AAO ersetzen, als Tupel ((Stichwort, Text), …) (Raumeinstellungen).
    Eigene Stichworte stehen mit ihrem Regeltext darin, damit der Cache je Raum und Text stimmt."""
    texte = dict(eigene)
    alle = [r for s in kette(stichwort) for r in parse_alarm(texte.get(s, info(s)['alarm']), s)]
    for name, schwellen, einheit, typen, anzahl in BESONDERE:
        if not ab(stichwort, schwellen):
            continue
        wanted = {_norm(t) for t in _typen(typen)}
        if not any(r['einheit'] == einheit and not r['optional'] and wanted & {_norm(t) for t in r['typen']}
                   for r in alle):
            alle.append({'einheit': einheit, 'typ_text': typen, 'typen': _typen(typen), 'anzahl': anzahl,
                         'alle': False, 'optional': False, 'bedingung': '', 'sonder': {}, 'quelle': name})
    return tuple(alle)


# Rettungsdienst (game/flotte.py: Einheit RD mit RTW und NEF), wenn die AAO ihn „über die Leitstelle“ verlangt:
# bei Menschenleben in Gefahr mit Notarzt, beim MANV alles, was da ist; INTERN 1 … KIND 2 nennen ihren Bedarf (rd).
RD_EINHEIT = 'RD'
RD_MANV = {'RTW': 3, 'NEF': 1}
RD_MIG = {'RTW': 1, 'NEF': 1}


def rd_bedarf(stichwort):
    """RTW/NEF laut AAO ({} ohne Rettungsdienst)."""
    if not bekannt(stichwort) or 'Rettungsdienst' not in meldungen(stichwort):
        return {}
    if 'rd' in info(stichwort):
        return dict(info(stichwort)['rd'])
    return dict(RD_MANV if stichwort.startswith('MANV') else RD_MIG)


def meldungen(stichwort):
    """Virtuelle Kräfte über die Leitstelle (Rettungsdienst, Polizei, Presse …), keine Fahrzeuge."""
    result = []
    for s in kette(stichwort):
        result += [m for m in info(s).get('meldungen', ()) if m not in result]
    if ab(stichwort, PRESSE_AB) and PRESSE not in result:
        result.append(PRESSE)
    return result


def passt_zum_ort(stichwort, ort):
    """Ortsbedingung (VEG nur an Feld/Wald, Schiene nur an einer Bahnstrecke)."""
    need = (info(stichwort) or {}).get('orte')
    return not need or bool(set(need) & set(ORTE.get(ort, ())))


EINHEIT_RE = re.compile(r'zuständig|alle LZ|LZ[1-6](?: oder LZ[1-6])*')


def bekannte_typen():
    """Alle Fahrzeugtypen und Typgruppen, die in einer Regel vorkommen dürfen."""
    typen = {typ for text in AAO_FLOTTE.values() for typ in (i.strip().split(' ', 1)[1] for i in text.split(','))}
    typen |= {t for gruppe in TYPGRUPPEN.values() for t in gruppe} | {t for g in GLEICHWERTIG for t in g}
    return {_norm(t) for t in typen | set(TYPGRUPPEN) | {'RTW', 'NEF'}}


def pruefe_regel(text):
    """Eigenen Regeltext (Raumeinstellungen) prüfen; ValueError mit verständlicher Meldung."""
    text = str(text or '').strip()
    if len(text) > 600:
        raise ValueError('AAO-Regel ist zu lang (höchstens 600 Zeichen)')
    try:
        regeln_text = parse_alarm(text, 'Raumeinstellung')
    except ValueError as error:
        raise ValueError(f'{error} – Form: „Einheit: 1 Typ, 2 Typ; Einheit: …“') from None
    if not regeln_text:
        raise ValueError('AAO-Regel nicht lesbar – Form: „Einheit: 1 Typ, 2 Typ; Einheit: …“')
    erlaubt = bekannte_typen()
    for r in regeln_text:
        if not EINHEIT_RE.fullmatch(r['einheit']):
            raise ValueError(f'Unbekannte Einheit „{r["einheit"]}“ (zuständig, LZ1–LZ6, alle LZ, „LZ1 oder LZ6“)')
        for typ in r['typen'] + [t for v in r['sonder'].values() for t in v]:
            if _norm(typ) not in erlaubt:
                raise ValueError(f'Unbekannter Fahrzeugtyp „{typ}“')
    return text


def frontend_liste():
    """Stichwortliste fürs Frontend (Auswahl der Leitstelle, Raumeinstellungen)."""
    return [{'key': k, 'name': s['name'], 'gruppe': s['gruppe'], 'beschreibung': s.get('beschreibung', ''),
             'alarm': s['alarm'],
             'hinweis': s.get('hinweis', ''), 'basis': s.get('basis', ''), 'meldungen': meldungen(k)}
            for k, s in STICHWORTE.items()]


# ------------------------------------------------------------------ Einsatzbereich und Vorschlag

def einsatzbereich(ort=None, pos=None, standorte=None):
    """(zuständiger LZ, Nachbar-LZ). Bekannte Orte aus EINSATZBEREICHE, sonst die zwei nächsten LZ-Standorte."""
    text = str(ort or '').lower()
    for name, bereich in EINSATZBEREICHE.items():
        if name.lower() in text:
            return bereich
    if pos and standorte:
        lz = sorted((e for e in standorte if e in LOESCHZUEGE), key=lambda e: _dist(standorte[e], pos))
        if len(lz) >= 2:
            return lz[0], lz[1]
    return 'LZ1', 'LZ2'


def _dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5


def _slots(stichwort, zust, eigene=()):
    """Regeln in einzelne Plätze (je ein Fahrzeug) auflösen."""
    slots, alle_einheiten = [], []
    for r in regeln(stichwort, mit_eigenen(stichwort, eigene)):
        if r['alle']:
            alle_einheiten.append((r['einheit'], r))
            continue
        if r['einheit'] == 'alle LZ':
            einheiten_liste = [[lz] for lz in LOESCHZUEGE]
        elif r['einheit'] == 'zuständig':
            einheiten_liste = [[zust]]
        else:
            einheiten_liste = [[e.strip() for e in r['einheit'].split(' oder ')]]
        for einheiten in einheiten_liste:
            typen = r['typen']
            if len(einheiten) == 1 and einheiten[0] in r['sonder']:
                typen = r['sonder'][einheiten[0]]
            label = 'zuständig' if r['einheit'] == 'zuständig' else ' oder '.join(kurz(e) for e in einheiten)
            if r['einheit'] == 'zuständig':
                label += f' ({kurz(zust)})'
            for _ in range(r['anzahl']):
                slots.append({'einheiten': einheiten, 'typen': typen, 'norm': [_norm(t) for t in typen],
                              'optional': r['optional'], 'bedingung': r['bedingung'], 'quelle': r['quelle'],
                              'zustaendig': r['einheit'] == 'zuständig', 'naechste': len(einheiten) > 1,
                              'regel': f'{label}: {"/".join(typen) if len(typen) < 4 else r["typ_text"]}'})
    # Erst feste Typen, dann Gruppen; Pflicht vor optional. sorted() ist stabil: sonst Reihenfolge der AAO.
    slots.sort(key=lambda s: (s['optional'], len(s['typen']) > 1))
    return slots, alle_einheiten


def vorschlag(stichwort, fahrzeuge, *, ort=None, pos=None, frei=lambda v: True, bereits=(), bevorzugt=None, rd=None,
              eigene=()):
    """Fahrzeuge für ein Stichwort nach AAO.

    fahrzeuge: alle Fahrzeuge (dicts mit id, typ/kind, einheit/unit, base). frei(v): alarmierbar?
    bereits: IDs, die schon am Einsatz sind; sie füllen ihre Plätze (Hochstufen alarmiert nur die Differenz).
    bevorzugt(v): Spielerfahrzeuge. Sie bekommen zuerst einen Platz, auf den sie passen – auch aus einer anderen
    Einheit oder als gleichwertiger Typ (Ersatz) –, erst danach füllt die AAO die übrigen Plätze.
    rd: Rettungsdienst {'RTW': n, 'NEF': m}. Gibt es RD-Fahrzeuge, ersetzen sie die Funkmeldung „Rettungsdienst“.

    Ergebnis: {'stichwort', 'zustaendig', 'nachbar', 'fahrzeuge': [{id, call, typ, einheit, status, regel,
    optional, hinweis}], 'fehlt': [{regel, hinweis, optional}], 'meldungen': [...]}. status: 'alarmiert' (schon
    da), 'neu' (laut AAO), 'ersatz' (anderes Fahrzeug oder andere Einheit, Grund in hinweis).
    """
    if not bekannt(stichwort):
        raise ValueError('Unbekanntes Stichwort')
    fahrzeuge = list(fahrzeuge)
    by_id = {v['id']: v for v in fahrzeuge}
    standorte = {}
    for v in fahrzeuge:
        if v.get('base'):
            standorte.setdefault(einheit_von(v), v['base'])
    zust, nachbar = einsatzbereich(ort, pos, standorte)
    slots, alle_einheiten = _slots(stichwort, zust, eigene)
    for typ, n in (rd or {}).items():
        slots += [{'einheiten': [RD_EINHEIT], 'typen': [typ], 'norm': [_norm(typ)], 'optional': False,
                   'bedingung': '', 'quelle': 'Rettungsdienst', 'zustaendig': False,
                   'regel': f'Rettungsdienst: {typ}'} for _ in range(n)]
    target = pos or standorte.get(zust)
    used = set()
    ergebnis = []

    def entry(v, slot, status, hinweis=''):
        used.add(v['id'])
        ergebnis.append({'id': v['id'], 'call': v.get('call', v['id']), 'typ': typ_von(v), 'einheit': einheit_von(v),
                         'status': status, 'regel': slot['regel'], 'optional': slot['optional'],
                         'bedingung': slot['bedingung'], 'hinweis': hinweis})

    # 1. Fahrzeuge, die schon am Einsatz sind, füllen passende Plätze.
    offen = list(slots)
    schon = [by_id[i] for i in bereits if i in by_id]
    for passt in (lambda v, s: einheit_von(v) in s['einheiten'] and _norm(typ_von(v)) in s['norm'],
                  lambda v, s: _norm(typ_von(v)) in s['norm'],
                  lambda v, s: any(_GLEICH.get(_norm(typ_von(v))) is _GLEICH.get(n) is not None for n in s['norm'])):
        for v in schon:
            if v['id'] in used:
                continue
            slot = next((s for s in offen if not s['optional'] and passt(v, s)), None)
            if slot:
                offen.remove(slot)
                entry(v, slot, 'alarmiert')
    for v in schon:  # nachalarmierte Zusatzfahrzeuge ohne AAO-Platz
        if v['id'] not in used:
            used.add(v['id'])
            ergebnis.append({'id': v['id'], 'call': v.get('call', v['id']), 'typ': typ_von(v),
                             'einheit': einheit_von(v), 'status': 'alarmiert', 'regel': 'zusätzlich',
                             'optional': False, 'bedingung': '', 'hinweis': ''})

    fehlt = []

    def rang(v, slot):
        """Eignung eines Fahrzeugs für einen Platz (kleiner = besser), None = passt nicht.

        Rang 0: verlangte Einheit und Typ; 1: zuständiger LZ mit gleichwertigem Fahrzeug; 2: Typ aus anderer
        Einheit; 3/4: gleichwertig aus der Einheit bzw. von anderswo."""
        heim = slot['einheiten']
        gleich = {_norm(t) for n in slot['norm'] for t in _GLEICH.get(n, ())} - set(slot['norm'])
        e, t = einheit_von(v), _norm(typ_von(v))
        if e in heim and t in slot['norm']:
            return 0
        if slot.get('zustaendig') and e in heim and t in gleich:
            return 1  # zuständiger LZ mit gleichwertigem Fahrzeug rückt selbst aus
        if t in slot['norm']:
            return 2
        if e in heim and t in gleich:
            return 3
        if t in gleich:
            return 4
        return None

    def waehle(slot, bis_rang=9):
        """Bestes freies Fahrzeug für einen Platz: (Fahrzeug, Hinweis) oder (None, Grund). bis_rang begrenzt
        die Suche (siehe rang)."""
        heim = slot['einheiten']

        kandidaten = []
        for v in fahrzeuge:
            if v['id'] in used or not frei(v):
                continue
            rg = rang(v, slot)
            if rg is None or rg > bis_rang:
                continue
            e = einheit_von(v)
            entfernung = _dist(v['base'], target) if v.get('base') and target else 0
            # „LZ1 oder LZ6“: zuständiger LZ, dann Nachbar-LZ, dann das nächste; sonst die Reihenfolge der Regel.
            heim_rang = ((e != zust) if slot.get('naechste') else heim.index(e)) if e in heim else 9
            t = _norm(typ_von(v))
            kandidaten.append(((rg, heim_rang, not (bevorzugt and bevorzugt(v)), e != nachbar, entfernung,
                                slot['norm'].index(t) if t in slot['norm'] else 9, v['id']), v))
        eigene = [x for x in fahrzeuge if einheit_von(x) in heim and _norm(typ_von(x)) in slot['norm']]
        if not eigene:
            grund = 'nicht vorhanden'
        elif any(frei(x) for x in eigene):
            grund = 'alle schon eingeplant'
        else:
            grund = 'nicht frei'
        if not kandidaten:
            return None, grund
        (rg, *_), v = min(kandidaten, key=lambda k: k[0])
        if rg == 0:
            return v, ''
        return v, f'Ersatz für {slot["regel"]} ({grund})'

    # 2. Spielerfahrzeuge zuerst: das nächste zuerst, jeweils auf den Platz, auf den es am besten passt
    #    (Pflicht vor „bei Bedarf“). Ein Spieler soll mitfahren, statt dass die KI-Besatzung ausrückt.
    if bevorzugt:
        spieler = [v for v in fahrzeuge if v['id'] not in used and frei(v) and bevorzugt(v)]
        spieler.sort(key=lambda v: (_dist(v['base'], target) if v.get('base') and target else 0, v['id']))
        for v in spieler:
            passend = [(rg, s['optional'], i, s) for i, s in enumerate(offen) if (rg := rang(v, s)) is not None]
            if not passend:
                continue
            rg, _, _, slot = min(passend, key=lambda x: x[:3])
            offen.remove(slot)
            entry(v, slot, 'neu' if rg == 0 else 'ersatz', '' if rg == 0 else f'Spielerfahrzeug für {slot["regel"]}')

    # 3. Freie Plätze füllen: erst alle mit Fahrzeugen der eigenen Einheit, dann Ersatz. So nimmt ein Ersatz
    #    keinem späteren Platz das eigene Fahrzeug weg.
    rest = []
    for slot in offen:
        v, hinweis = waehle(slot, bis_rang=1)
        if v:
            entry(v, slot, 'ersatz' if hinweis else 'neu', hinweis)
        else:
            rest.append(slot)
    for slot in rest:
        v, hinweis = waehle(slot)
        if v:
            entry(v, slot, 'ersatz' if hinweis else 'neu', hinweis)
        else:
            fehlt.append({'regel': slot['regel'], 'hinweis': hinweis, 'optional': slot['optional']})

    # 4. „alle“: die übrigen Fahrzeuge der Einheit.
    for einheit, r in alle_einheiten:
        slot = {'regel': f'{kurz(einheit)}: alle Fahrzeuge', 'optional': r['optional'], 'bedingung': r['bedingung']}
        for v in fahrzeuge:
            if einheit_von(v) == einheit and v['id'] not in used:
                if v['id'] in bereits:
                    entry(v, slot, 'alarmiert')
                elif frei(v):
                    entry(v, slot, 'neu')
                else:
                    used.add(v['id'])
                    fehlt.append({'regel': f'{kurz(einheit)}: {typ_von(v)}', 'hinweis': 'nicht frei',
                                  'optional': r['optional']})

    # 5. Abrollbehälter nur mit WLF (besondere Regelung): je AB ein WLF, bevorzugt aus derselben Einheit.
    pflicht = [x for x in ergebnis if not x['optional']]
    for einheit in sorted({x['einheit'] for x in pflicht}):
        abs_ = sum(1 for x in pflicht if x['einheit'] == einheit and _norm(x['typ']).startswith('ab'))
        wlfs = sum(1 for x in pflicht if x['einheit'] == einheit and _norm(x['typ']) in _WLF_NORM)
        for _ in range(abs_ - wlfs):
            slot = {'einheiten': list(dict.fromkeys([einheit, _flotte.AB_POOL])), 'typen': list(WLF_TYPEN),
                    'norm': sorted(_WLF_NORM, key=len), 'optional': False,
                    'bedingung': '', 'zustaendig': False, 'regel': f'{kurz(einheit)}: WLF für Abrollbehälter'}
            v, hinweis = waehle(slot)
            if v:
                entry(v, slot, 'neu' if not hinweis and einheit_von(v) == einheit else 'ersatz',
                      hinweis or ('' if einheit_von(v) == einheit else f'WLF aus {kurz(einheit_von(v))}'))
            else:
                fehlt.append({'regel': slot['regel'], 'hinweis': hinweis, 'optional': False})

    virtuell = meldungen(stichwort)
    if rd and any(einheit_von(v) == RD_EINHEIT for v in fahrzeuge):
        virtuell = [m for m in virtuell if m != 'Rettungsdienst']  # fährt als RTW/NEF mit
    return {'stichwort': stichwort, 'name': info(stichwort)['name'], 'zustaendig': zust, 'nachbar': nachbar,
            'hinweis': info(stichwort).get('hinweis', ''), 'fahrzeuge': ergebnis, 'fehlt': fehlt,
            'meldungen': virtuell}


def soll(stichwort, fahrzeuge=None, ort=None):
    """Zahl der Pflichtfahrzeuge laut AAO (mit der AAO-Flotte, ohne Rücksicht auf frei/belegt)."""
    v = vorschlag(stichwort, fahrzeuge or flotte_liste(), ort=ort)
    return sum(1 for x in v['fahrzeuge'] if not x['optional']) + sum(1 for x in v['fehlt'] if not x['optional'])


def migriere_einsatz(inc):
    """Einsatz aus einem gespeicherten Raum auf AAO-Stichworte umstellen (F1 → B 1, TH1 → TH 1 …)."""
    inc['title'] = migriere_titel(inc.get('title', ''))
    inc['stichwort'] = normalisiere(inc.get('stichwort')) or stichwort_aus_titel(inc['title'])
    return inc
