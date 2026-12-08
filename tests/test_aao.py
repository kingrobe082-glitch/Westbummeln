"""Alarm- und Ausrückeordnung (game/aao.py) und ihre Anbindung an die Spiellogik."""
import json
from collections import Counter

import pytest

from game import aao, einsaetze, engine, flotte, persistence

NOW = 1_000_000.0
FLOTTE = aao.flotte_liste()


def pflicht(stichwort, ort='Schulstraße', fahrzeuge=FLOTTE):
    """Pflichtfahrzeuge als Multimenge (Einheit, Typ)."""
    v = aao.vorschlag(stichwort, fahrzeuge, ort=ort)
    return Counter((x['einheit'], aao._norm(x['typ'])) for x in v['fahrzeuge'] if not x['optional'])


def enthaelt(gross, klein):
    return not (klein - gross)


# ------------------------------------------------------------------ Daten

def test_alle_regeln_sind_lesbar_und_typen_gibt_es_in_der_einheit():
    bestand = {e: {aao._norm(t) for t in [x['typ'] for x in FLOTTE if x['einheit'] == e]} for e in aao.AAO_FLOTTE}
    for stichwort, daten in aao.STICHWORTE.items():
        for regel in aao.parse_alarm(daten['alarm'], stichwort):
            if regel['alle'] or regel['einheit'] in ('zuständig', 'alle LZ'):
                continue
            for einheit in regel['einheit'].split(' oder '):
                assert {aao._norm(t) for t in regel['typen']} & bestand[einheit], (stichwort, einheit, regel)


def test_alle_stichworte_aus_dem_pdf():
    assert set(aao.STICHWORTE) == {
        'B 1', 'B 2', 'B 2 Y', 'B 3', 'B 4', 'BMA', 'B Container', 'B Schiene', 'VEG 1', 'VEG 2', 'VEG 3',
        'TH 1', 'TH 2', 'TH Y', 'TH 3', 'TH Öl', 'TH Wasser', 'TH Sturm', 'TH Tier', 'TH Bahn', 'TH Drohne',
        'TH Strom', 'ABC 1', 'ABC 2', 'ABC 3', 'MANV 1', 'MANV 2', 'Verpflegung', 'Nachschub', 'Führung',
        'INTERN 1', 'INTERN 2', 'CHRG 1', 'CHRG 2', 'GYN 1', 'GYN 2', 'KIND 1', 'KIND 2', 'Schleife 7'}


def test_schleife_7_alarmiert_alle_fahrzeuge():
    alle = {v['id'] for v in FLOTTE}
    result = aao.vorschlag('Schleife 7', FLOTTE, ort='Marktplatz')
    assert {f['id'] for f in result['fahrzeuge']} == alle
    # Nur die WLF für die übrigen Abrollbehälter fehlen: 6 AB, 3 WLF.
    assert [f['regel'] for f in result['fehlt']] == ['LZ 6: WLF für Abrollbehälter'] * 3
    assert 'Kreisbrandmeister: Nachforderung überörtlicher Kräfte' in result['meldungen']
    # Was schon an anderen Einsätzen ist, fehlt („nicht frei“), alles andere rollt.
    besetzt = next(iter(alle))
    result = aao.vorschlag('Schleife 7', FLOTTE, ort='Marktplatz', frei=lambda v: v['id'] != besetzt)
    assert {f['id'] for f in result['fahrzeuge']} == alle - {besetzt}
    assert 'nicht frei' in [f['hinweis'] for f in result['fehlt']]
    assert aao.stichwort_aus_titel('Schleife 7 · Vollalarm') == 'Schleife 7'
    assert aao.rd_bedarf('Schleife 7') == {'RTW': 3, 'NEF': 1}
    # Eigene Einsatzart: groß und lange Arbeit, nicht „TH 1 · Hilfeleistung“ (war nach gut 20 s abgearbeitet).
    inc = {'title': 'Schleife 7 · Vollalarm – alles rollt'}
    assert einsaetze.art(inc) == 'vollalarm' and einsaetze.info(inc)['size'] == einsaetze.GROSS
    assert einsaetze.dauer(inc) < einsaetze.dauer({'title': 'B 3 · Gewerbebrand'})
    assert 'Schleife 7' not in {aao.stichwort_aus_titel(t) for t, _ in einsaetze.ki_typen()}


def test_regeltext_mit_gruppe_sonderfall_und_bedingung():
    b1, = aao.parse_alarm('zuständig: 1 HLF/LF (LZ6: TSF)')
    assert b1['typen'] == ['HLF 20', 'LF 20', 'LF 20 KatS', 'TSF'] and b1['sonder'] == {'LZ6': ['TSF']}
    dlk, = aao.parse_alarm('LZ1: 1 DLK 23/12 [Rettungshöhe über 8 m]')
    assert dlk['typen'] == ['DLK 23/12'] and dlk['optional'] and dlk['bedingung'] == 'Rettungshöhe über 8 m'
    # Typnamen mit Schrägstrich bleiben ein Typ, „RW/RW-L“ und „DLK“ sind Gruppen.
    assert aao.parse_alarm('LZ6: 1 TLF 16/25')[0]['typen'] == ['TLF 16/25']
    assert aao.parse_alarm('LZ2: 1 GW-A/S')[0]['typen'] == ['GW-A/S']
    assert aao.parse_alarm('LZ1 oder LZ6: 1 RW/RW-L')[0]['typen'] == ['RW', 'RW-L']
    assert aao.parse_alarm('zuständig: 1 DLK')[0]['typen'] == ['DLK 23/12', 'DLK 18/12', 'DLK 12/9-LF']


def test_aao_flotte_ist_die_spielflotte():
    assert set(aao.AAO_FLOTTE) == set(aao.LOESCHZUEGE)
    assert 'FTZ' not in aao.EINHEITEN and not any(e.startswith('GH') for e in aao.EINHEITEN)
    assert aao.FACHGEBIETE == {'LZ1': 'Logistik / Verpflegung', 'LZ2': 'Dekon / Messen', 'LZ3': 'Führung',
                               'LZ4': 'Vegetation', 'LZ5': 'Notstrom', 'LZ6': 'Wechsellader'}


def test_einsatzbereiche_decken_alle_orte_ab():
    assert {name for name, _, _ in engine.PLACES} == set(aao.EINSATZBEREICHE)
    for zust, nachbar in aao.EINSATZBEREICHE.values():
        assert zust != nachbar and {zust, nachbar} <= set(aao.LOESCHZUEGE)
    assert aao.einsatzbereich('Kirchstraße 5') == ('LZ2', 'LZ1')
    assert aao.einsatzbereich('Flurstraße') == ('LZ4', 'LZ6')


def test_jeder_loeschzug_hat_ein_wachgebiet():
    for lz in aao.LOESCHZUEGE:
        assert sum(1 for zust, _ in aao.EINSATZBEREICHE.values() if zust == lz) >= 3, lz
    assert aao.einsatzbereich('Marktplatz 3') == ('LZ5', 'LZ1')


# ------------------------------------------------------------------ Vererbung und Sonderfälle

def test_stufen_bauen_aufeinander_auf():
    assert aao.kette('B 3') == ['B 2', 'B 2 Y', 'B 3']
    b2, b2y, b3 = pflicht('B 2'), pflicht('B 2 Y'), pflicht('B 3')
    assert enthaelt(b3, b2y) and enthaelt(b2y, b2) and sum(b3.values()) > sum(b2y.values()) > sum(b2.values())
    assert enthaelt(pflicht('TH 3'), pflicht('TH Y')) and enthaelt(pflicht('TH Y'), pflicht('TH 2'))
    assert enthaelt(pflicht('ABC 3'), pflicht('ABC 2')) and enthaelt(pflicht('MANV 2'), pflicht('MANV 1'))
    assert enthaelt(pflicht('VEG 3'), pflicht('VEG 2'))


def test_zusaetzlich_heisst_mehr_fahrzeuge():
    # B 2: 1x HLF 20 vom zuständigen LZ 2, B 2 Y zusätzlich 1x HLF 20 und den RW aus LZ 1.
    b2, b2y = pflicht('B 2', 'Kirchstraße'), pflicht('B 2 Y', 'Kirchstraße')
    assert b2[('LZ2', 'hlf20')] == 1 and b2[('LZ1', 'hlf20')] == 0 and b2[('LZ1', 'rw')] == 0
    assert b2y[('LZ2', 'hlf20')] == 1 and b2y[('LZ1', 'hlf20')] == 1 and b2y[('LZ1', 'rw')] == 1


def test_lz6_schickt_bei_b1_ein_eigenes_fahrzeug():
    v = aao.vorschlag('B 1', FLOTTE, ort='Schulstraße')  # Einsatzbereich LZ 6 (ohne HLF/LF 20)
    assert v['zustaendig'] == 'LZ6'
    # Bei Bränden das TLF 16/25 (Wasser an Bord), nicht das TSF ohne Tank.
    assert [(x['einheit'], x['typ'], x['status']) for x in v['fahrzeuge']] == [('LZ6', 'TLF 16/25', 'neu')]
    v = aao.vorschlag('TH 1', FLOTTE, ort='Schulstraße')
    assert [(x['einheit'], x['typ']) for x in v['fahrzeuge']] == [('LZ6', 'TSF')]
    v = aao.vorschlag('B 1', FLOTTE, ort='Flurstraße')  # Einsatzbereich LZ 4
    assert [(x['einheit'], x['typ']) for x in v['fahrzeuge']] == [('LZ4', 'HLF 20')]


def test_wasserversorgung_ab_b3_und_veg2():
    for stichwort in ('B 3', 'B 4', 'VEG 2', 'VEG 3'):
        assert pflicht(stichwort)[('LZ4', 'sw2000')] == 1, stichwort
    for stichwort in ('B 1', 'B 2', 'B 2 Y'):
        assert not pflicht(stichwort)[('LZ4', 'sw2000')], stichwort


def test_besondere_regel_ergaenzt_fehlende_wasserversorgung(monkeypatch):
    b3 = dict(aao.STICHWORTE['B 3'], alarm='LZ5: 1 HLF 20')
    monkeypatch.setitem(aao.STICHWORTE, 'B 3', b3)
    aao.regeln.cache_clear()
    try:
        regel = [r for r in aao.regeln('B 3') if r['einheit'] == 'LZ4']
        assert regel and regel[0]['quelle'] == 'Wasserversorgung' and regel[0]['typen'] == ['SW 2000']
    finally:
        aao.regeln.cache_clear()


@pytest.mark.parametrize('stichwort', ['B 2 Y', 'TH Y', 'VEG 2', 'ABC 2', 'B 3', 'TH 3', 'VEG 3', 'ABC 3'])
def test_elw1_aus_lz1_oder_lz6_ab_b2y(stichwort):
    p = pflicht(stichwort)
    assert p[('LZ1', 'elw1')] + p[('LZ6', 'elw1')] >= 1


@pytest.mark.parametrize('stichwort, elw2', [('B 3', 1), ('TH 3', 1), ('B 4', 1), ('MANV 2', 1), ('B 2 Y', 0),
                                             ('TH Y', 0)])
def test_elw2_von_lz3_ab_b3_und_th3(stichwort, elw2):
    assert min(pflicht(stichwort)[('LZ3', 'elw2')], 1) == elw2


@pytest.mark.parametrize('stichwort', ['B 3', 'VEG 3', 'TH 3', 'ABC 3', 'MANV 2'])
def test_presse_ab_b3(stichwort):
    assert aao.PRESSE in aao.meldungen(stichwort)
    assert aao.PRESSE not in aao.meldungen('B 2 Y')


def test_oder_regel_nimmt_das_naechste_fahrzeug():
    # „LZ1 oder LZ2 oder LZ6: 1 DLK“: zuständiger LZ zuerst, dann der Nachbar-LZ, sonst die nächste DLK.
    standorte = {e: e_daten['pos'] for e, e_daten in flotte.EINHEITEN.items()}
    mit_base = [{**x, 'base': standorte[x['einheit']]} for x in FLOTTE]
    for ort, (pos, dlk) in {'Hauptstraße': ([.39, .53], 'LZ1'), 'Kirchstraße': ([.45, .5], 'LZ2'),
                            'Flurstraße': ([.6, .3], 'LZ6'), 'Dorfstraße': ([.575, .832], 'LZ6'),
                            'Uferstraße': ([.4, .7], 'LZ1')}.items():
        v = aao.vorschlag('B 2', mit_base, ort=ort, pos=pos)
        assert [x['einheit'] for x in v['fahrzeuge'] if x['typ'].startswith('DLK')] == [dlk], ort


def test_rettungsdienst_und_polizei_sind_virtuell():
    assert aao.meldungen('B 2 Y') == ['Rettungsdienst', 'Polizei']
    assert 'Bahnbetreiber' in aao.meldungen('TH Bahn')
    typen = {x['typ'] for x in aao.vorschlag('B 2 Y', FLOTTE, ort='Schulstraße')['fahrzeuge']}
    assert not typen & {'Rettungsdienst', 'Polizei'}


def test_abrollbehaelter_nur_mit_wlf():
    v = aao.vorschlag('VEG 2', FLOTTE, ort='Flurstraße')
    lz6 = [x['typ'] for x in v['fahrzeuge'] if x['einheit'] == 'LZ6']
    assert 'AB-Wasser' in lz6 and 'WLF' in lz6
    # Eigener Regeltext ohne WLF: der WLF der eigenen Einheit kommt dazu.
    v = aao.vorschlag('TH 1', FLOTTE, ort='Flurstraße', eigene=(('TH 1', 'LZ1: 1 AB-Küche'),))
    assert [(x['einheit'], x['typ']) for x in v['fahrzeuge']] == [('LZ1', 'AB-Küche'), ('LZ1', 'WLF')]


def test_optionale_fahrzeuge_sind_markiert():
    v = aao.vorschlag('BMA', FLOTTE, ort='Schulstraße')
    optional = {x['typ'] for x in v['fahrzeuge'] if x['optional']}
    assert optional == {'DLK 12/9-LF', 'ELW 1'}  # Schulstraße: LZ 6 zuständig


def test_ersatz_mit_hinweis_wenn_fahrzeug_belegt():
    busy = {x['id'] for x in FLOTTE if x['typ'] == 'GW-A/S'}
    v = aao.vorschlag('B 2 Y', FLOTTE, ort='Schulstraße', frei=lambda x: x['id'] not in busy)
    # Den GW-A/S gibt es nur einmal und ohne gleichwertiges Fahrzeug → er fehlt.
    assert not [x for x in v['fahrzeuge'] if x['typ'] == 'GW-A/S']
    assert any(f['regel'] == 'LZ 2: GW-A/S' and f['hinweis'] == 'nicht frei' for f in v['fehlt'])
    busy = {x['id'] for x in FLOTTE if x['einheit'] == 'LZ4'}
    v = aao.vorschlag('B 1', FLOTTE, ort='Flurstraße', frei=lambda x: x['id'] not in busy)
    (x,) = v['fahrzeuge']
    assert x['status'] == 'ersatz' and x['einheit'] == 'LZ6' and 'nicht frei' in x['hinweis']  # Nachbar-LZ


def test_ersatz_nimmt_spaeteren_plaetzen_nichts_weg():
    busy = {x['id'] for x in FLOTTE if x['typ'] == 'TLF 16/25'}
    v = aao.vorschlag('B 3', FLOTTE, ort='Schulstraße', frei=lambda x: x['id'] not in busy)
    eigene = {(x['einheit'], x['status']) for x in v['fahrzeuge'] if x['typ'] == 'HLF 20' and x['regel'] != 'zusätzlich'
              and x['regel'].startswith(('LZ 4', 'LZ 5'))}
    assert eigene == {('LZ4', 'neu'), ('LZ5', 'neu')}


def test_hochstufen_schlaegt_nur_die_differenz_vor():
    b2 = aao.vorschlag('B 2', FLOTTE, ort='Schulstraße')
    ids = [x['id'] for x in b2['fahrzeuge']]
    b3 = aao.vorschlag('B 3', FLOTTE, ort='Schulstraße', bereits=ids, frei=lambda x: x['id'] not in ids)
    assert {x['id'] for x in b3['fahrzeuge'] if x['status'] == 'alarmiert'} == set(ids)
    neu = [x for x in b3['fahrzeuge'] if x['status'] != 'alarmiert']
    assert not {x['id'] for x in neu} & set(ids)
    assert len(neu) == sum(pflicht('B 3').values()) - len(ids)


# ------------------------------------------------------------------ Alte Stichworte

@pytest.mark.parametrize('alt, neu', [
    ('F1 · Kleinbrand', 'B 1'), ('F2 · Wohnungsbrand', 'B 2'), ('F3 · Dachstuhlbrand', 'B 3'),
    ('TH1 · Ölspur', 'TH 1'), ('TH2 · Verkehrsunfall', 'TH 2'), ('BMA · Brandmeldeanlage', 'BMA'),
    ('ABC1 · Gasgeruch', 'ABC 1'), ('TH · Wasserschaden', 'TH Wasser'), ('F1', 'B 1'), ('B 2 Y', 'B 2 Y'),
    ('b2y · klein geschrieben', 'B 2 Y'), ('Übung', None),
])
def test_alte_stichworte_werden_abgebildet(alt, neu):
    assert aao.stichwort_aus_titel(alt) == neu


def test_titel_alter_einsaetze_werden_umgeschrieben():
    assert aao.migriere_titel('F2 · Wohnungsbrand') == 'B 2 · Wohnungsbrand'
    assert aao.migriere_titel('TH1 · Ölspur') == 'TH 1 · Ölspur'
    assert aao.migriere_titel('F1') == 'B 1 · Kleinbrand'
    assert aao.migriere_titel('Übung Feuerwehrfest') == 'Übung Feuerwehrfest'


def test_gespeicherter_raum_bekommt_neue_stichworte():
    r = engine.new_room('ALT')
    r['incidents'].append({**engine.new_incident('x', 'Marktplatz', [.41, .65], 'Anna', NOW),
                           'title': 'F2 · Wohnungsbrand', 'stichwort': 'F2'})
    persistence.rooms.rooms['ALT'] = r
    try:
        text = persistence.dumps(NOW)
    finally:
        del persistence.rooms.rooms['ALT']
    loaded, _ = persistence.parse(text, NOW + 5)
    inc = loaded['ALT']['incidents'][0]
    assert (inc['title'], inc['stichwort']) == ('B 2 · Wohnungsbrand', 'B 2')
    assert json.dumps(loaded['ALT'])  # bleibt JSON-speicherbar


# ------------------------------------------------------------------ Spiellogik mit der echten Flotte (game/flotte.py)

def join(r, account, name, now=NOW):
    return engine.handle(r, {'action': 'join'}, account, name, False, now)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


def aao_raum():
    """Raum mit der echten Flotte; Anna besetzt die Leitstelle (die KI-Leitstelle ruht dann)."""
    r = engine.new_room('AAO', seed=1)
    r['weather_mode'] = 'manual'
    ls = join(r, 1, 'Anna')
    act(r, ls, 1, 'take_ls')
    return r, ls


def vorschlag(r, ls, stichwort, ort='Flurstraße', **data):
    return act(r, ls, 1, 'aao', stichwort=stichwort, address=ort, **data)['vorschlag']


def pflicht_ids(v):
    return [x['id'] for x in v['fahrzeuge'] if not x['optional'] and x['status'] != 'alarmiert']


def anlegen(r, ls, stichwort, ort='Flurstraße', meldebild='Test'):
    v = vorschlag(r, ls, stichwort, ort, title=meldebild)
    ids = pflicht_ids(v)
    act(r, ls, 1, 'incident', title=f'{stichwort} · {meldebild}', address=ort, vehicles=ids)
    return r['incidents'][-1], ids, v


@pytest.mark.parametrize('stichwort', ['B 1', 'B 2 Y', 'B 3', 'TH 2'])
def test_leitstelle_legt_an_und_alarmiert_mit_einem_klick(stichwort):
    r, ls = aao_raum()
    inc, ids, v = anlegen(r, ls, stichwort)
    assert inc['stichwort'] == stichwort
    assert set(ids) <= set(inc['assigned'])  # dazu evtl. mitgekoppelte Zugfahrzeuge
    assert all(r['vehicles'][i]['incident'] == inc['id'] for i in ids)
    assert engine.needed_vehicles(inc) == len(ids) + sum(1 for f in v['fehlt'] if not f['optional'])
    assert any(x['message'].startswith(f'Alarm {stichwort} · Test, Flurstraße – ') for x in r['radio'])


def test_lz2_schickt_bei_b1_sein_hlf_auch_in_der_spiellogik():
    r, ls = aao_raum()
    v = vorschlag(r, ls, 'B 1', 'Kirchstraße')
    assert [(x['einheit'], x['typ']) for x in v['fahrzeuge']] == [('LZ2', 'HLF 20')]


def test_rettungsdienst_faehrt_bei_menschenleben_mit_statt_funkmeldung():
    r, ls = aao_raum()
    inc, ids, v = anlegen(r, ls, 'B 2 Y', meldebild='Wohnungsbrand, Kind vermisst')
    rd = [x['typ'] for x in v['fahrzeuge'] if x['einheit'] == 'RD']
    assert sorted(rd) == ['NEF', 'RTW', 'RTW']  # Einsatzart Gebäudebrand MiG: 2 RTW + NEF
    assert v['meldungen'] == ['Polizei'] and 'Rettungsdienst' not in v['meldungen']
    assert {'RD-NEF-1'} <= set(inc['assigned'])
    assert r['radio'][-1]['message'].endswith('über die Leitstelle verständigt – Polizei.')


@pytest.mark.parametrize('stichwort, meldebild, rd', [
    ('CHRG 1', 'Sturz in der Wohnung', ['RD-RTW-1']),  # alle RD an der Rettungswache: RTW 1 zuerst
    ('INTERN 2', 'Bewusstlose Person', ['RD-NEF-1', 'RD-RTW-1']),
    ('INTERN 1', 'Reanimation', ['RD-NEF-1', 'RD-RTW-1']),  # Meldebild verlangt den Notarzt, auch unter Stufe 1
    ('GYN 1', 'Einsetzende Geburt', ['RD-RTW-1']),
    ('KIND 2', 'Kind mit Atemnot', ['RD-NEF-1', 'RD-RTW-1']),
])
def test_leitstelle_legt_rettungsdiensteinsatz_an(stichwort, meldebild, rd):
    r, ls = aao_raum()
    inc, ids, v = anlegen(r, ls, stichwort, ort='Werkstraße', meldebild=meldebild)
    assert inc['stichwort'] == stichwort
    assert sorted(ids) == rd and all(x['einheit'] == 'RD' for x in v['fahrzeuge'])  # keine Feuerwehr
    assert v['meldungen'] == [] and v['fehlt'] == []
    assert sorted(inc['assigned']) == rd


def test_rd_stichworte_in_der_auswahl_der_leitstelle():
    liste = {s['key']: s for s in aao.frontend_liste()}
    rd = [key for key, s in liste.items() if s['gruppe'] == 'Rettungsdienst']
    assert rd == ['INTERN 1', 'INTERN 2', 'CHRG 1', 'CHRG 2', 'GYN 1', 'GYN 2', 'KIND 1', 'KIND 2']  # Rhein-Erft-Kreis
    assert liste['INTERN 2']['name'] == 'Internistischer Notfall mit Notarzt'
    assert aao.rd_bedarf('CHRG 1') == {'RTW': 1} and aao.rd_bedarf('KIND 2') == {'RTW': 1, 'NEF': 1}


@pytest.mark.parametrize('title, kind', [
    ('INTERN 1 · Atemnot', 'rd_atem'), ('INTERN 1 · Krampfanfall', 'rd_krampf'),
    ('INTERN 2 · Reanimation', 'rd_rea'), ('INTERN 2 · Schlaganfall', 'rd_schlag'),
    ('INTERN 2 · Herzinfarkt', 'rd_brust'), ('INTERN 1 · Bauchschmerzen', 'rd_int'),
    ('INTERN 1 · Diabetiker unterzuckert', 'rd_zucker'), ('CHRG 1 · Sturz von der Leiter', 'rd_sturz'),
    ('CHRG 1 · Person gestürzt', 'rd_sturz'), ('CHRG 2 · Absturz vom Gerüst', 'rd_trauma'),
    ('CHRG 1 · Platzwunde', 'rd_schnitt'), ('GYN 1 · Wehen', 'rd_geburt'), ('KIND 1 · Säugling', 'rd_kind'),
    ('Kind atmet schwer', 'rd_kind'), ('Brand im Kindergarten', 'klein'), ('Türöffnung', 'tuer'),
])
def test_rd_meldebilder(title, kind):
    assert einsaetze.einordnen(title) == kind


def test_manv_alarmiert_den_ganzen_rettungsdienst():
    r, ls = aao_raum()
    v = vorschlag(r, ls, 'MANV 1')
    assert sorted(x['id'] for x in v['fahrzeuge'] if x['einheit'] == 'RD') == [
        'RD-NEF-1', 'RD-RTW-1', 'RD-RTW-2', 'RD-RTW-3']


def test_ohne_freien_rtw_bleibt_er_als_fehlend_stehen():
    r, ls = aao_raum()
    for vid in ('RD-RTW-1', 'RD-RTW-2', 'RD-RTW-3', 'RD-NEF-1'):
        r['vehicles'][vid]['status'] = 6
    v = vorschlag(r, ls, 'B 2 Y')
    assert [f['regel'] for f in v['fehlt'] if f['regel'].startswith('Rettungsdienst')] == [
        'Rettungsdienst: RTW', 'Rettungsdienst: RTW', 'Rettungsdienst: NEF']


def test_nur_ein_elw_je_einsatz_elw2_bevorzugt():
    r, ls = aao_raum()
    v = vorschlag(r, ls, 'B 3')
    elw = [x for x in v['fahrzeuge'] if x['typ'] in ('ELW 1', 'ELW 2')]
    assert len(elw) >= 2
    assert [x['typ'] for x in elw if not x['optional']] == ['ELW 2']
    assert all('nur ein ELW' in x['bedingung'] for x in elw if x['optional'])
    inc, ids, _ = anlegen(r, ls, 'B 3')
    assert engine.leader(r, inc)['kind'] == 'ELW 2'


def test_hochstufen_alarmiert_nur_die_differenz():
    r, ls = aao_raum()
    inc, ids, _ = anlegen(r, ls, 'B 2')
    vorher = list(inc['assigned'])
    v = act(r, ls, 1, 'aao', incident=inc['id'], stichwort='B 3')['vorschlag']
    neu = pflicht_ids(v)
    assert neu and not set(neu) & set(vorher)
    act(r, ls, 1, 'stufe', incident=inc['id'], stichwort='B 3', vehicles=neu)
    assert inc['title'] == 'B 3 · Test' and inc['stichwort'] == 'B 3'
    assert inc['assigned'][:len(vorher)] == vorher and set(neu) <= set(inc['assigned'])
    assert any('hochgestuft B 2 → B 3' in x['message'] for x in r['radio'])
    # Schon vorhandener ELW 1 bleibt Einsatzleitung, der ELW 2 aus B 3 ist nur noch „bei Bedarf“.
    assert all(x['optional'] for x in v['fahrzeuge'] if x['typ'] == 'ELW 2')
    v = act(r, ls, 1, 'aao', incident=inc['id'], stichwort='B 3')['vorschlag']
    assert pflicht_ids(v) == []


def test_standard_meldebild_wechselt_beim_hochstufen_mit():
    r, ls = aao_raum()
    act(r, ls, 1, 'incident', title='B 1', address='Marktplatz', vehicles=[])
    inc = r['incidents'][-1]
    assert inc['title'] == 'B 1 · Kleinbrand'
    act(r, ls, 1, 'stufe', incident=inc['id'], stichwort='B 2', vehicles=[])
    assert inc['title'] == 'B 2 · Mittelbrand' and inc['kind'] == 'gebaeude'


def test_herabstufen_alarmiert_nichts():
    r, ls = aao_raum()
    inc, ids, _ = anlegen(r, ls, 'B 2')
    vorher = list(inc['assigned'])
    act(r, ls, 1, 'stufe', incident=inc['id'], stichwort='B 1', vehicles=[])
    assert inc['stichwort'] == 'B 1' and inc['assigned'] == vorher
    assert any('herabgestuft B 2 → B 1' in x['message'] for x in r['radio'])


def test_vorschlag_nur_fuer_die_leitstelle():
    r, ls = aao_raum()
    gf = join(r, 2, 'Ben')
    with pytest.raises(ValueError, match='Nur die besetzte Leitstelle'):
        act(r, gf, 2, 'aao', stichwort='B 1', address='Marktplatz')
    with pytest.raises(ValueError, match='Stichwort aus der AAO'):
        act(r, ls, 1, 'aao', stichwort='F9', address='Marktplatz')


def test_vorschlag_veraendert_den_raum_nicht():
    r, ls = aao_raum()
    rev = r['rev']
    vorschlag(r, ls, 'B 3', 'Marktplatz')
    assert r['rev'] == rev and r['incidents'] == []


def test_spielerfahrzeug_wird_bevorzugt():
    r, ls = aao_raum()
    gf = join(r, 2, 'Ben')
    act(r, gf, 2, 'claim', vehicle='LZ4-LF20KatS-1')
    v = vorschlag(r, ls, 'B 1', 'Flurstraße')
    assert [x['id'] for x in v['fahrzeuge']] == ['LZ4-LF20KatS-1']


def test_spielerfahrzeug_aus_anderem_lz_kommt_vor_dem_eigenen():
    r, ls = aao_raum()
    gf = join(r, 2, 'Ben')
    act(r, gf, 2, 'claim', vehicle='LZ1-HLF20-1')
    v = vorschlag(r, ls, 'B 1', 'Flurstraße')  # zuständig LZ 4
    assert [(x['id'], x['status']) for x in v['fahrzeuge']] == [('LZ1-HLF20-1', 'ersatz')]
    assert v['fahrzeuge'][0]['hinweis'].startswith('Spielerfahrzeug')


def test_spielerfahrzeuge_besetzen_die_passenden_plaetze():
    r, ls = aao_raum()
    for konto, (name, fahrzeug) in enumerate([('Ben', 'LZ3-LF20-1'), ('Cleo', 'LZ6-DLK129-LF-1')], start=2):
        act(r, join(r, konto, name), konto, 'claim', vehicle=fahrzeug)
    v = vorschlag(r, ls, 'B 2', 'Marktplatz')
    ids = [x['id'] for x in v['fahrzeuge'] if not x['optional']]
    assert 'LZ3-LF20-1' in ids and 'LZ6-DLK129-LF-1' in ids
    regel = {x['id']: x['regel'] for x in v['fahrzeuge']}
    assert 'DLK' in regel['LZ6-DLK129-LF-1'] and 'LF' in regel['LZ3-LF20-1']
    # Die übrigen Plätze füllt die AAO wie gewohnt; nichts doppelt.
    assert len(ids) == len(set(ids)) and v['fehlt'] == []


def test_leitstelle_darf_aao_mit_ki_besatzung_alarmieren_im_mehrspieler():
    r, ls = aao_raum()
    gf = join(r, 2, 'Ben')
    act(r, gf, 2, 'claim', vehicle='LZ5-GW-L2-1')  # freies Spielerfahrzeug, nicht in der AAO
    inc, ids, _ = anlegen(r, ls, 'B 2', 'Schulstraße')
    assert set(ids) <= set(inc['assigned']) and all(not r['vehicles'][i]['owner'] for i in ids)


def test_abrollbehaelter_faehrt_mit_dem_geplanten_wlf():
    r, ls = aao_raum()
    inc, ids, v = anlegen(r, ls, 'VEG 2')
    ab, wlf = r['vehicles']['LZ6-AB-Wasser-1'], r['vehicles']['LZ6-WLF-1']
    assert {'LZ6-AB-Wasser-1', 'LZ6-WLF-1'} <= set(ids)
    assert wlf['towing'] == ab['id'] and ab['towed_by'] == wlf['id']
    assert [vid for vid in inc['assigned'] if r['vehicles'][vid]['kind'] == 'WLF'] == ['LZ6-WLF-1']


def test_anhaenger_und_abrollbehaelter_der_verpflegung():
    r, ls = aao_raum()
    inc, ids, v = anlegen(r, ls, 'Verpflegung', meldebild='Langer Einsatz')
    assert r['vehicles']['LZ1-GW-L1-1']['towing'] == 'LZ1-AnhKuehlung-1'
    assert r['vehicles']['LZ1-WLF-1']['towing'] == 'LZ1-AB-Kueche-1'
    assert [vid for vid in inc['assigned'] if r['vehicles'][vid]['kind'] == 'GW-L1'] == ['LZ1-GW-L1-1']


# ------------------------------------------------------------------ Einsatzkatalog (#53) und AAO

def test_katalog_stichworte_sind_aao_stichworte():
    for kind, entry in einsaetze.KATALOG.items():
        stichwort = aao.stichwort_aus_titel(entry[0])
        if entry[1] == 'rd':
            assert aao.STICHWORTE[stichwort]['gruppe'] == 'Rettungsdienst', kind
            assert aao.regeln(stichwort) == (), kind  # reine Rettungsdienst-Einsätze: Feuerwehr nicht beteiligt
        else:
            assert stichwort in aao.STICHWORTE, kind


@pytest.mark.parametrize('title, kind', [
    ('B 2 Y · Gebäudebrand MiG (Menschenleben in Gefahr)', 'gebaeude_mig'), ('B 2 Y · Kellerbrand', 'gebaeude_mig'),
    ('B 2 · Küchenbrand', 'gebaeude'), ('B 2 · Fahrzeugbrand', 'fahrzeugbrand'), ('B 1 · Mülltonnenbrand', 'muell'),
    ('TH 1 · VU mit Patient', 'vu'), ('TH 1 · VU ohne Patient', 'vu_ohne'), ('TH 2 · Person eingeklemmt', 'vu_p'),
    ('TH 2 · Gebäudeschaden', 'vu_p'), ('TH Tier · Katze auf Baum', 'tier'), ('VEG 2 · Waldbrand', 'wald'),
    ('B 3 · Lagerhalle brennt', 'gewerbe'), ('MANV 1 · Busunfall', 'manv'), ('BMA · ausgelöst', 'bma'),
    ('RD · Sturzverletzung', 'rd_sturz'),
])
def test_einsatzart_zu_aao_titeln(title, kind):
    assert einsaetze.einordnen(title) == kind


@pytest.mark.parametrize('alt, neu', [
    ('F2 · Gebäudebrand MiG (Menschenleben in Gefahr)', 'B 2 Y · Gebäudebrand MiG (Menschenleben in Gefahr)'),
    ('VU · mit Patient', 'TH 1 · VU mit Patient'), ('VU · ohne Patient', 'TH 1 · VU ohne Patient'),
    ('VU · P-Klemmt (Person eingeklemmt)', 'TH 2 · VU P-Klemmt (Person eingeklemmt)'),
    ('F · Rauchmelder (Fehlalarm)', 'B 1 · Heimrauchmelder'), ('TH · Wasserschaden', 'TH Wasser · Wasserschaden'),
    ('RD · Internistischer Notfall', 'INTERN 1 · Internistischer Notfall'),
    ('RD · Notfall mit Notarzt', 'INTERN 2 · Bewusstlose Person'),
    ('RD 1 · Sturzverletzung', 'CHRG 1 · Sturzverletzung'), ('RD 2 · Reanimation', 'INTERN 2 · Reanimation'),
])
def test_stichworte_aus_version_5_werden_umgeschrieben(alt, neu):
    inc = engine.new_incident(alt, 'Marktplatz', [.41, .65], 'Test', NOW)
    assert inc['title'] == neu and inc['kind'] == einsaetze.ALTE_TITEL.get(alt, inc['kind'])


# ------------------------------------------------------------------ KI-Leitstelle

def test_ki_alarmiert_allein_nach_aao():
    r = engine.new_room('KI', seed=3)
    r['weather_mode'] = 'manual'
    join(r, 1, 'Anna')
    r['ai_last'] = NOW
    inc = engine.new_incident('B 2 · Wohnungsbrand', 'Flurstraße', engine.locate('Flurstraße'), 'Test', NOW)
    r['incidents'].append(inc)
    expected = pflicht_ids(engine.aao_vorschlag(r, inc, 'B 2', 'Flurstraße'))
    engine.run_ai(r, NOW)
    assert set(expected) <= set(inc['assigned'])
    engine.run_ai(r, NOW + 30)  # nichts doppelt
    assert len(inc['assigned']) == len(set(inc['assigned']))
    assert sum(1 for x in r['radio'] if x['message'].startswith('Alarm B 2 · Wohnungsbrand')) == 1


def test_ki_rd_einsatz_bleibt_beim_bedarf_der_einsatzart():
    r = engine.new_room('KI', seed=3)
    join(r, 1, 'Anna')
    r['ai_last'] = NOW
    inc = engine.new_incident('RD · Sturzverletzung', 'Flurstraße', engine.locate('Flurstraße'), 'Test', NOW)
    r['incidents'].append(inc)
    engine.run_ai(r, NOW)
    assert [engine.rolle(r['vehicles'][vid]) for vid in inc['assigned']] == ['rtw']


def ki_stichworte(n, seed=5):
    r = engine.new_room('KI', seed=seed)
    result = []
    for _ in range(n):
        r['incidents'] = []
        engine._ai_new_incident(r, NOW)
        inc = r['incidents'][0]
        result.append((inc['stichwort'], inc['address']))
    return result


def test_ki_stichworte_sind_gewichtet_und_reproduzierbar():
    sample = ki_stichworte(3000)
    assert sample == ki_stichworte(3000)
    feuerwehr = [s for s, _ in sample if s]  # ohne reine RD-Einsätze
    counts = Counter(feuerwehr)
    assert all(s in aao.STICHWORTE for s in counts)
    haeufig = counts['B 1'] + counts['TH 1'] + counts['BMA']
    assert haeufig > .5 * len(feuerwehr)
    for selten in ('B 3', 'ABC 2', 'ABC 3', 'MANV 1', 'MANV 2', 'TH 3', 'VEG 3'):
        assert counts[selten] < .02 * len(feuerwehr), selten
    assert counts['B 1'] > counts['B 2'] > counts['B 3']


def test_ki_stichworte_passen_zum_ort():
    sample = ki_stichworte(3000)
    veg = {ort for s, ort in sample if s and s.startswith('VEG')}
    assert veg and all(set(aao.ORTE[o]) & {'feld', 'wald'} for o in veg)
    assert not {s for s, _ in sample} & {'B Schiene', 'TH Bahn'}  # keine Bahnstrecke auf der Karte
