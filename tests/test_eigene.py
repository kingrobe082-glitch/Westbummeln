"""Eigene Stichworte (mit AAO) und eigene Fahrzeuge je Raum (Raumeinstellungen)."""
import pytest

from game import aao, engine, flotte, raumvorlage

NOW = 1_000_000.0
BMA_E = dict(stichwort='BMA E', name='Brandmeldeanlage Altenheim', beschreibung='BMA mit Pflegebereich',
             alarm='zuständig: 1 HLF 20, 1 LF 20; LZ1: 1 DLK 23/12', wie='B 2 Y', rtw=1, nef=0)


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


def settings(r, pid, **data):
    return act(r, pid, 1, 'settings', **data)


@pytest.fixture
def raum():
    r = engine.new_room('K7M2QX')
    r['weather_mode'] = 'manual'
    r['ai_last'] = 10 ** 12  # keine KI-Einsätze
    anna, ben = join(r, 1, 'Anna'), join(r, 2, 'Ben')
    act(r, anna, 1, 'take_ls')
    return r, anna, ben


def test_eigenes_stichwort_anlegen_und_alarmieren(raum):
    r, anna, _ = raum
    settings(r, anna, kind='stichwort_eigen', **BMA_E)
    assert r['stichworte_eigen']['BMA E']['wie'] == 'B 2 Y'
    assert engine.snapshot(r, NOW)['stichworte_eigen']['BMA E']['name'] == 'Brandmeldeanlage Altenheim'
    # Vorschlag nach der eigenen AAO, auch klein geschrieben
    v = act(r, anna, 1, 'aao', stichwort='bmae', address='Hauptstraße')['vorschlag']
    typen = sorted(x['typ'] for x in v['fahrzeuge'] if not x['optional'])
    # Feuerwehr nach der eigenen AAO; Rettungsdienst mindestens wie die Einsatzart (B 2 Y: 2 RTW, 1 NEF)
    assert [t for t in typen if t not in ('RTW', 'NEF')] == ['DLK 23/12', 'HLF 20', 'LF 20']
    assert typen.count('RTW') >= 1
    ids = [x['id'] for x in v['fahrzeuge'] if not x['optional']]
    act(r, anna, 1, 'incident', title='BMA E · Altenheim Lindenhof', address='Hauptstraße', vehicles=ids)
    inc = r['incidents'][-1]
    assert inc['stichwort'] == 'BMA E'
    assert inc['kind'] == 'gebaeude_mig'  # läuft wie B 2 Y, nicht wie „sonstig“
    assert set(ids) <= set(inc['assigned'])


def test_eigene_stichworte_gelten_nur_im_eigenen_raum(raum):
    r, anna, _ = raum
    settings(r, anna, kind='stichwort_eigen', **BMA_E)
    andere = engine.new_room('ANDERS')
    cleo = join(andere, 3, 'Cleo')
    act(andere, cleo, 3, 'take_ls')
    act(andere, cleo, 3, 'settings', kind='stichwort_eigen',
        **{**BMA_E, 'alarm': 'LZ5: 1 HLF 20', 'rtw': 0, 'wie': 'B 1'})
    eins = act(r, anna, 1, 'aao', stichwort='BMA E', address='Hauptstraße')['vorschlag']
    zwei = act(andere, cleo, 3, 'aao', stichwort='BMA E', address='Hauptstraße')['vorschlag']
    assert len(eins['fahrzeuge']) > 3
    assert [(x['typ'], x['einheit']) for x in zwei['fahrzeuge']] == [('HLF 20', 'LZ5')]
    leer = engine.new_room('LEER00')
    dora = join(leer, 4, 'Dora')
    act(leer, dora, 4, 'take_ls')
    with pytest.raises(ValueError, match='Stichwort'):
        act(leer, dora, 4, 'aao', stichwort='BMA E', address='Hauptstraße')
    assert aao.info('BMA E') is None  # außerhalb einer Aktion gilt nur die AAO


def test_eigenes_stichwort_aendern_und_loeschen(raum):
    r, anna, _ = raum
    settings(r, anna, kind='stichwort_eigen', **BMA_E)
    settings(r, anna, kind='stichwort_eigen', **{**BMA_E, 'stichwort': 'bma  e', 'name': 'BMA Schule'})
    assert list(r['stichworte_eigen']) == ['BMA E']
    assert r['stichworte_eigen']['BMA E']['name'] == 'BMA Schule'
    settings(r, anna, kind='stichwort_eigen', stichwort='BMA E', loeschen=True)
    assert r['stichworte_eigen'] == {}


@pytest.mark.parametrize('aenderung, fehler', [
    ({'stichwort': 'B 2'}, 'gibt es schon'),
    ({'stichwort': 'b2y'}, 'gibt es schon'),
    ({'stichwort': 'F1'}, 'gibt es schon'),  # altes Kürzel
    ({'stichwort': 'X · Y'}, 'Zeichen'),
    ({'name': ''}, 'Namen'),
    ({'wie': 'Quatsch'}, 'Einsatzart'),
    ({'alarm': 'LZ1: 1 Raumschiff'}, 'Fahrzeugtyp'),
    ({'alarm': '', 'rtw': 0}, 'Alarmierung'),
    ({'rtw': 9}, 'Rettungsdienst'),
    ({'nef': True}, 'Rettungsdienst'),
])
def test_eigenes_stichwort_wird_geprueft(raum, aenderung, fehler):
    r, anna, _ = raum
    with pytest.raises(ValueError, match=fehler):
        settings(r, anna, kind='stichwort_eigen', **{**BMA_E, **aenderung})
    assert not r.get('stichworte_eigen')


def test_nur_rettungsdienst_ohne_feuerwehr(raum):
    r, anna, _ = raum
    settings(r, anna, kind='stichwort_eigen', stichwort='RD Sport', name='Sportunfall', alarm='', wie='CHRG 2',
             rtw=2, nef=1)
    v = act(r, anna, 1, 'aao', stichwort='RD Sport', address='Hauptstraße')['vorschlag']
    assert sorted(x['typ'] for x in v['fahrzeuge']) == ['NEF', 'RTW', 'RTW']


def test_nur_verwaltung_darf_eigene_anlegen(raum):
    r, _, ben = raum
    with pytest.raises(ValueError, match='Raumverwaltung'):
        act(r, ben, 2, 'settings', kind='stichwort_eigen', **BMA_E)
    with pytest.raises(ValueError, match='Raumverwaltung'):
        act(r, ben, 2, 'settings', kind='fahrzeug_neu', typ='HLF 20', einheit='LZ3', call='Florian Test 1')


def test_eigenes_fahrzeug_anlegen_alarmieren_loeschen(raum):
    r, anna, _ = raum
    rev = r['fleet_rev']
    settings(r, anna, kind='fahrzeug_neu', typ='DLK 23/12', einheit='LZ5', call='Florian Westbummeln 5 DLK-1')
    vid = next(iter(r['fahrzeuge_eigen']))
    v = r['vehicles'][vid]
    assert vid.startswith(engine.EIGENE_PREFIX) and v['unit'] == 'LZ5' and v['kind'] == 'DLK 23/12'
    assert v['phase'] == 'wache' and r['fleet_rev'] > rev
    snap = engine.snapshot(r, NOW)
    assert any(x['id'] == vid and x['call'] == 'Florian Westbummeln 5 DLK-1' for x in snap['vehicles'])
    # Ein gespeicherter Raum behält das Fahrzeug (sync_fleet nach dem Laden)
    engine.sync_fleet(r)
    assert vid in r['vehicles']
    # Die AAO findet es („LZ5: alle“ bei Schleife 7)
    vorschlag = act(r, anna, 1, 'aao', stichwort='Schleife 7', address='Marktplatz')['vorschlag']
    assert vid in [x['id'] for x in vorschlag['fahrzeuge']]
    act(r, anna, 1, 'incident', title='B 2 · Zimmerbrand', address='Marktplatz', vehicles=[vid])
    with pytest.raises(ValueError, match='im Einsatz'):
        settings(r, anna, kind='fahrzeug_loeschen', vehicle=vid)
    with pytest.raises(ValueError, match='Nur eigene'):
        settings(r, anna, kind='fahrzeug_loeschen', vehicle='LZ1-HLF20-1')
    # zurück auf die Wache, dann löschen
    inc = r['incidents'][-1]
    engine.update(r, NOW + 1)
    v.update(phase='wache', status=2, incident=None)
    settings(r, anna, kind='fahrzeug_loeschen', vehicle=vid)
    assert vid not in r['vehicles'] and vid not in r['fahrzeuge_eigen']
    assert vid not in inc['assigned']


@pytest.mark.parametrize('daten, fehler', [
    ({'typ': 'Anhänger X'}, 'Fahrzeugtyp'),
    ({'typ': 'AB-Wasser'}, 'Fahrzeugtyp'),  # Abrollbehälter brauchen ein festes Zugfahrzeug
    ({'einheit': 'LZ9'}, 'Löschzug'),
    ({'call': ' '}, 'Funkrufnamen'),
])
def test_eigenes_fahrzeug_wird_geprueft(raum, daten, fehler):
    r, anna, _ = raum
    with pytest.raises(ValueError, match=fehler):
        settings(r, anna, kind='fahrzeug_neu', **{'typ': 'HLF 20', 'einheit': 'LZ3', 'call': 'Florian 3 HLF-9',
                                                  **daten})


def test_eigener_rtw_gehoert_zum_rettungsdienst(raum):
    r, anna, _ = raum
    settings(r, anna, kind='fahrzeug_neu', typ='RTW', einheit='LZ1', call='Rettung Westbummeln RTW-4')
    v = r['vehicles'][next(iter(r['fahrzeuge_eigen']))]
    assert v['unit'] == 'RD' and v['org'] == 'rd' and tuple(v['base']) == tuple(flotte.RETTUNGSWACHE['pos'])


def test_raumvorlage_uebernimmt_eigene_stichworte_und_fahrzeuge(raum):
    r, anna, _ = raum
    settings(r, anna, kind='stichwort_eigen', **BMA_E)
    settings(r, anna, kind='fahrzeug_neu', typ='HLF 20', einheit='LZ3', call='Florian 3 HLF-9')
    vid = next(iter(r['fahrzeuge_eigen']))
    settings(r, anna, kind='vehicle', vehicle=vid, call='Florian 3 HLF-10', seats=9)
    daten = raumvorlage.exportieren(r)
    assert daten['stichworte_eigen']['BMA E']['alarm'] == BMA_E['alarm']
    assert daten['fahrzeuge_eigen'] == [{'typ': 'HLF 20', 'einheit': 'LZ3', 'call': 'Florian 3 HLF-10'}]
    neu = engine.new_room('NEU000')
    # Ungültiges fällt still weg
    daten['stichworte_eigen']['B 1'] = {**BMA_E}
    daten['fahrzeuge_eigen'].append({'typ': 'Raumschiff', 'einheit': 'LZ1', 'call': 'X'})
    assert raumvorlage.anwenden(neu, daten)
    assert list(neu['stichworte_eigen']) == ['BMA E']
    eigene = [v for v in neu['vehicles'].values() if v['id'].startswith(engine.EIGENE_PREFIX)]
    assert [(v['call'], v['unit']) for v in eigene] == [('Florian 3 HLF-10', 'LZ3')]


def test_rettungsdienst_steht_an_der_rettungswache_nordwest():
    r = engine.new_room('RDW000')
    rd = [v for v in r['vehicles'].values() if v['unit'] == 'RD']
    assert sorted(v['id'] for v in rd) == ['RD-NEF-1', 'RD-RTW-1', 'RD-RTW-2', 'RD-RTW-3']
    assert all(tuple(v['base']) == tuple(flotte.RETTUNGSWACHE['pos']) for v in rd)
    assert tuple(flotte.RETTUNGSWACHE['pos']) in engine.STATIONS  # dort entstehen keine Einsätze
    assert not flotte.FREIE_WACHEN
    einheit = next(e for e in flotte.frontend_daten()['einheiten'] if e.get('rd'))
    assert einheit['name'] == 'Rettungswache Nordwest' and einheit['schild'] == flotte.RETTUNGSWACHE['schild']
