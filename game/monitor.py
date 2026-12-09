"""Patientenmonitor für RTW und NEF (Minispiel).

Jeder Einsatz mit Rettungsdienst hat einen Patienten. Sein Zustand folgt der Einsatzart (Reanimation →
Kammerflimmern, Unterzuckerung, Atemnot …). Die Besatzungen von RTW und NEF vor Ort messen, behandeln und
defibrillieren; alle am Einsatz sehen denselben Patienten. Notarzt-Maßnahmen gibt es nur mit NEF vor Ort.

Die Werte sind erfunden und vereinfacht – ein Spiel, keine medizinische Anwendung.
"""
import math
import random
import time

from game import einsaetze

VERLAUF_MAX = 40

# zustand: (Name, Rhythmus, HF, SpO2, AF, RR systolisch, RR diastolisch, BZ)
ZUSTAENDE = {
    'stabil': ('Stabiler Patient', 'sr', 84, 97, 14, 132, 82, 104),
    'vf': ('Kammerflimmern (Kreislaufstillstand)', 'vf', 0, 0, 0, 0, 0, 96),
    'postrea': ('Kreislauf nach Reanimation zurück', 'sr', 112, 91, 10, 96, 58, 140),
    'hypo': ('Unterzuckerung', 'sr', 98, 97, 16, 124, 78, 36),
    'atemnot': ('Atemnot', 'st', 118, 84, 28, 152, 92, 118),
    'acs': ('Akutes Koronarsyndrom (Brustschmerz)', 'ste', 104, 94, 20, 162, 96, 126),
    'schlaganfall': ('Verdacht auf Schlaganfall', 'sr', 88, 96, 16, 188, 102, 122),
    'krampf': ('Nach Krampfanfall', 'st', 124, 90, 22, 146, 88, 112),
    'trauma': ('Schweres Trauma, Schock', 'st', 124, 91, 24, 92, 58, 128),
    'blutung': ('Starke Blutung', 'st', 112, 96, 20, 108, 68, 110),
    'bewusstlos': ('Bewusstlose Person', 'sr', 58, 89, 8, 102, 62, 98),
    'kind_atem': ('Kind mit Atemnot', 'st', 152, 88, 42, 98, 60, 96),
    'rauchgas': ('Rauchgasvergiftung', 'st', 116, 90, 26, 140, 86, 108),
}
ZUSTAND_NACH_ART = {
    'rd_rea': 'vf', 'rd_zucker': 'hypo', 'rd_atem': 'atemnot', 'rd_brust': 'acs', 'rd_schlag': 'schlaganfall',
    'rd_krampf': 'krampf', 'rd_trauma': 'trauma', 'rd_schnitt': 'blutung', 'rd_na': 'bewusstlos',
    'rd_kind_na': 'kind_atem', 'vu_p': 'trauma', 'manv': 'trauma', 'gebaeude_mig': 'rauchgas', 'abc': 'atemnot',
}

# Maßnahmen: (Name, Gruppe, läuft bis Stopp?)  Gruppe 'na' nur mit Notarzt (NEF vor Ort)
MASSNAHMEN = {
    'o2': ('Sauerstoff', 'rtw', True),
    'atemweg': ('Atemweg freimachen und unterstützen', 'rtw', True),
    'waerme': ('Wärmeerhalt', 'rtw', True),
    'cpr': ('Herzdruckmassage (CPR)', 'rtw', True),
    'lagerung': ('Lagerung', 'rtw', False),
    'zugang': ('Venöser Zugang', 'rtw', False),
    'glukose': ('Glukose geben', 'rtw', False),
    'wunde': ('Wundversorgung, Blutstillung', 'rtw', False),
    'na_analgesie': ('Notarzt: Schmerztherapie', 'na', False),
    'na_intubation': ('Notarzt: Narkose und Intubation', 'na', False),
    'na_kreislauf': ('Notarzt: Kreislauf stützen', 'na', False),
    'na_medikament': ('Notarzt: Medikament nach Befund', 'na', False),
}
MESSUNGEN = {'rr': 'Blutdruck messen', 'bz': 'Blutzucker messen'}
ROSC_CHANCE = .25          # je Schock
ROSC_CPR = .2              # mehr, wenn die Herzdruckmassage läuft
ROSC_NA = .1               # mehr nach „Kreislauf stützen“


PATIENTEN_MAX = 8
GESCHLECHTER = ('m', 'w', 'd')


def zustand_fuer(inc):
    return ZUSTAND_NACH_ART.get(einsaetze.art(inc), 'stabil')


def hat_patient(inc):
    """Einsätze mit Rettungsdienst-Bedarf haben von selbst einen Patienten."""
    need = einsaetze.bedarf(inc)
    return bool(need.get('rtw') or need.get('nef'))


def _neu(pid, name, alter, geschlecht, zustand):
    return {'id': pid, 'name': name, 'alter': alter, 'geschlecht': geschlecht, 'zustand': zustand, 'laufend': [],
            'erledigt': [], 'schocks': 0, 'messung': {}, 'verlauf': []}


def _standard(inc):
    return _neu('P1', 'Patient 1', None, None, zustand_fuer(inc))


def patienten(inc):
    """Patienten des Einsatzes; ohne angelegte bei RD-Einsätzen ein Standardpatient (noch nicht gespeichert)."""
    liste = inc.get('patienten')
    if liste is None:
        return [_standard(inc)] if hat_patient(inc) else []
    return liste


def _gespeichert(inc):
    if inc.get('patienten') is None:
        inc['patienten'] = patienten(inc)
    return inc['patienten']


def finden(inc, pid):
    p = next((x for x in _gespeichert(inc) if x['id'] == str(pid or '')), None)
    if not p:
        raise ValueError('Patient nicht gefunden')
    return p


def _stammdaten(data):
    name = str(data.get('name', '')).strip()[:40]
    alter = data.get('alter')
    if alter in (None, ''):
        alter = None
    else:
        try:
            alter = int(alter)
        except (TypeError, ValueError):
            raise ValueError('Alter bitte als Zahl') from None
        if not 0 <= alter <= 120:
            raise ValueError('Alter zwischen 0 und 120')
    geschlecht = data.get('geschlecht') or None
    if geschlecht is not None and geschlecht not in GESCHLECHTER:
        raise ValueError('Geschlecht: m, w oder d')
    zustand = str(data.get('zustand', ''))
    if zustand not in ZUSTAENDE:
        raise ValueError('Bitte einen Zustand für den Monitor wählen')
    return name, alter, geschlecht, zustand


def anlegen(inc, von, data):
    """Leitstelle legt einen Patienten an (Name, Alter, Geschlecht, Zustand am Monitor)."""
    liste = _gespeichert(inc)
    if len(liste) >= PATIENTEN_MAX:
        raise ValueError(f'Höchstens {PATIENTEN_MAX} Patienten je Einsatz')
    name, alter, geschlecht, zustand = _stammdaten(data)
    nr = max((int(x['id'][1:]) for x in liste), default=0) + 1
    p = _neu(f'P{nr}', name or f'Patient {nr}', alter, geschlecht, zustand)
    liste.append(p)
    _log(p, von, f'Patient angelegt – Monitor: {ZUSTAENDE[zustand][0]}')
    return p


def einstellen(inc, von, data):
    """Leitstelle ändert Stammdaten und den Zustand, den der Monitor zeigt."""
    p = finden(inc, data.get('patient'))
    name, alter, geschlecht, zustand = _stammdaten(data)
    p.update(name=name or p['name'], alter=alter, geschlecht=geschlecht)
    if zustand != p['zustand']:
        p['zustand'] = zustand
        if zustand != 'vf':
            p['laufend'] = [m for m in p['laufend'] if m != 'cpr']
        _log(p, von, f'Monitor eingestellt: {ZUSTAENDE[zustand][0]}')
    return p


def loeschen(inc, data):
    p = finden(inc, data.get('patient'))
    inc['patienten'] = [x for x in inc['patienten'] if x is not p]


def _log(p, von, text):
    p['verlauf'] = [*p['verlauf'], {'zeit': time.strftime('%H:%M:%S'), 'von': von, 'text': text}][-VERLAUF_MAX:]


def werte(p, now):
    """Aktuelle Werte (Rhythmus, HF, SpO2, AF, RR, BZ) aus Zustand und Maßnahmen."""
    _, rhythmus, hf, spo2, af, sys, dia, bz = ZUSTAENDE[p['zustand']]
    an = set(p['laufend']) | set(p['erledigt'])
    z = p['zustand']
    if rhythmus == 'vf':
        spo2 = 62 if 'cpr' in an else 0
        return {'rhythmus': 'cpr' if 'cpr' in p['laufend'] else 'vf', 'hf': 0, 'spo2': spo2, 'af': 0,
                'sys': 0, 'dia': 0, 'bz': bz}
    if 'glukose' in an and z == 'hypo':
        bz, hf = 112, hf - 12
    if 'o2' in an:
        spo2 += 7
    if 'atemweg' in an:
        spo2, af = spo2 + 3, (12 if af < 10 else af)
    if 'na_intubation' in an:
        spo2, af = spo2 + 5, 12
    if 'na_medikament' in an and z in ('atemnot', 'kind_atem', 'krampf', 'rauchgas'):
        af, hf = af - 6, hf - 10
    if 'na_analgesie' in an and z in ('acs', 'trauma', 'blutung'):
        hf = hf - 10
    if 'wunde' in an and z in ('blutung', 'trauma'):
        hf, sys, dia = hf - 8, sys + 8, dia + 6
    if 'na_kreislauf' in an and sys < 110:
        sys, dia = sys + 20, dia + 12
    if 'zugang' in an and z in ('trauma', 'blutung', 'postrea'):
        sys, dia = sys + 6, dia + 4
    if 'lagerung' in an and z in ('schlaganfall', 'acs', 'atemnot'):
        af = af - 2
    if 'waerme' in an and z in ('trauma', 'postrea'):
        hf = hf - 4
    # leichtes Schwanken, damit der Monitor lebt (deterministisch über die Zeit)
    t = now / 7
    hf = round(hf + 2 * math.sin(t))
    spo2 = min(100, round(spo2 + .6 * math.sin(t / 2)))
    if rhythmus == 'st' and hf < 100:
        rhythmus = 'sr'
    return {'rhythmus': rhythmus, 'hf': max(0, hf), 'spo2': max(0, spo2), 'af': max(0, round(af)),
            'sys': sys, 'dia': dia, 'bz': bz}


def transportfaehig(w):
    return (w['rhythmus'] not in ('vf', 'cpr') and w['spo2'] >= 93 and 50 <= w['hf'] <= 120 and w['sys'] >= 100
            and 60 <= w['bz'] <= 250)


def snapshot(inc, now):
    """Für das Frontend: je Patient Stammdaten, Zustand, Werte, Messungen, Maßnahmen, Verlauf."""
    liste = []
    for p in patienten(inc):
        w = werte(p, now)
        liste.append({'id': p['id'], 'name': p['name'], 'alter': p['alter'], 'geschlecht': p['geschlecht'],
                      'zustand': p['zustand'], 'zustand_name': ZUSTAENDE[p['zustand']][0],
                      'werte': {k: w[k] for k in ('rhythmus', 'hf', 'spo2', 'af')}, 'messung': p['messung'],
                      'laufend': p['laufend'], 'erledigt': p['erledigt'], 'schocks': p['schocks'],
                      'verlauf': p['verlauf'], 'transportfaehig': transportfaehig(w)})
    return liste


def aktion(inc, von, data, now, nef_vor_ort):
    """Messen, Maßnahme starten/stoppen, Schock. Gibt den Verlaufstext zurück."""
    p = finden(inc, data.get('patient'))
    art = str(data.get('art', ''))
    if art == 'messen':
        was = str(data.get('was', ''))
        if was not in MESSUNGEN:
            raise ValueError('Unbekannte Messung')
        w = werte(p, now)
        if was == 'rr':
            wert = f'{w["sys"]}/{w["dia"]} mmHg' if w['sys'] else 'nicht messbar'
        else:
            wert = f'{w["bz"]} mg/dl'
        p['messung'][was] = {'wert': wert, 'zeit': time.strftime('%H:%M:%S')}
        text = f'{"Blutdruck" if was == "rr" else "Blutzucker"}: {wert}'
    elif art in ('start', 'stopp'):
        key = str(data.get('massnahme', ''))
        if key not in MASSNAHMEN:
            raise ValueError('Unbekannte Maßnahme')
        name, gruppe, laeuft = MASSNAHMEN[key]
        if gruppe == 'na' and not nef_vor_ort:
            raise ValueError('Notarzt-Maßnahmen gibt es erst, wenn ein NEF vor Ort ist')
        if art == 'stopp':
            if key not in p['laufend']:
                raise ValueError('Diese Maßnahme läuft nicht')
            p['laufend'] = [m for m in p['laufend'] if m != key]
            text = f'{name} beendet'
        else:
            if key in p['laufend'] or key in p['erledigt']:
                raise ValueError('Diese Maßnahme läuft schon')
            if key == 'cpr' and p['zustand'] != 'vf':
                raise ValueError('Der Patient hat einen Kreislauf – keine Herzdruckmassage')
            p['laufend' if laeuft else 'erledigt'] = [*p['laufend' if laeuft else 'erledigt'], key]
            text = name + (' läuft' if laeuft else ' durchgeführt')
    elif art == 'schock':
        if p['zustand'] != 'vf':
            raise ValueError('Kein schockbarer Rhythmus – Schock nicht freigegeben')
        p['schocks'] += 1
        chance = ROSC_CHANCE + (ROSC_CPR if 'cpr' in p['laufend'] else 0) + (
            ROSC_NA if 'na_kreislauf' in p['erledigt'] else 0)
        if random.Random(f'{inc["id"]}:{p["id"]}:schock:{p["schocks"]}').random() < chance:
            p['zustand'] = 'postrea'
            p['laufend'] = [m for m in p['laufend'] if m != 'cpr']
            text = f'Schock {p["schocks"]} abgegeben – Kreislauf ist zurück (ROSC)!'
        else:
            text = f'Schock {p["schocks"]} abgegeben – weiter Kammerflimmern'
    else:
        raise ValueError('Unbekannte Aktion am Monitor')
    _log(p, von, text)
    return text


def optionen():
    """Feste Listen für das Frontend."""
    return {'massnahmen': [{'key': k, 'name': n, 'gruppe': g, 'laeuft': laeuft}
                           for k, (n, g, laeuft) in MASSNAHMEN.items()],
            'messungen': MESSUNGEN, 'zustaende': {k: z[0] for k, z in ZUSTAENDE.items()}}
