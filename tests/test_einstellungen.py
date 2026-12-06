"""Raumeinstellungen der Raumverwaltung: AAO je Raum, Fahrzeuge, Funkkanäle, Wetter."""
import pytest

from game import aao, engine

NOW = 1_000_000.0


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


@pytest.fixture
def raum():
    r = engine.new_room('K7M2QX')
    r['weather_mode'] = 'manual'
    anna, ben = join(r, 1, 'Anna'), join(r, 2, 'Ben')
    assert r['admin'] == anna
    return r, anna, ben


def test_alle_standardregeln_sind_gueltig():
    for key, s in aao.STICHWORTE.items():
        if not s['alarm']:  # INTERN 1 … KIND 2: nur Rettungsdienst, keine Feuerwehr
            assert s['rd'] and 'Rettungsdienst' in aao.meldungen(key), key
            continue
        assert aao.pruefe_regel(s['alarm']) == s['alarm'], key


@pytest.mark.parametrize('text, fehler', [
    ('LZ9: 1 HLF 20', 'Unbekannte Einheit'),
    ('LZ1: 1 Raumschiff', 'Unbekannter Fahrzeugtyp'),
    ('quatsch', 'nicht lesbar'),
    ('LZ1: viele HLF', 'nicht lesbar'),
])
def test_ungueltige_regeln_werden_verstaendlich_abgelehnt(text, fehler):
    with pytest.raises(ValueError, match=fehler):
        aao.pruefe_regel(text)


def test_eigene_aao_aendert_den_vorschlag():
    standard = aao.vorschlag('B 1', aao.flotte_liste())
    eigen = aao.vorschlag('B 1', aao.flotte_liste(), eigene=(('B 1', 'LZ1: 2 HLF 20, 1 DLK 23/12'),))
    assert len(standard['fahrzeuge']) == 1
    assert sorted(x['typ'] for x in eigen['fahrzeuge']) == ['DLK 23/12', 'HLF 20', 'HLF 20']


def test_verwaltung_passt_aao_an_und_setzt_zurueck(raum):
    r, anna, ben = raum
    act(r, anna, 1, 'settings', kind='aao', stichwort='B 1', alarm='LZ1: 2 HLF 20')
    assert r['aao'] == {'B 1': 'LZ1: 2 HLF 20'}
    assert engine.snapshot(r, NOW)['aao_eigen'] == {'B 1': 'LZ1: 2 HLF 20'}
    v = engine.aao_vorschlag(r, None, 'B 1', 'Hauptstraße', 'B 1 · Kleinbrand')
    assert [x['typ'] for x in v['fahrzeuge']].count('HLF 20') == 2
    act(r, anna, 1, 'settings', kind='aao', stichwort='B 1', alarm='')
    assert r['aao'] == {}
    # Standardtext gilt als „nicht angepasst“
    act(r, anna, 1, 'settings', kind='aao', stichwort='B 1', alarm=aao.STICHWORTE['B 1']['alarm'])
    assert r['aao'] == {}


def test_aao_nur_verwaltung_und_nur_gueltig(raum):
    r, anna, ben = raum
    with pytest.raises(ValueError, match='Raumverwaltung'):
        act(r, ben, 2, 'settings', kind='aao', stichwort='B 1', alarm='LZ1: 2 HLF 20')
    with pytest.raises(ValueError, match='Unbekanntes Stichwort'):
        act(r, anna, 1, 'settings', kind='aao', stichwort='X 9', alarm='LZ1: 1 HLF 20')
    with pytest.raises(ValueError, match='Unbekannter Fahrzeugtyp'):
        act(r, anna, 1, 'settings', kind='aao', stichwort='B 1', alarm='LZ1: 1 Raumschiff')
    assert 'B 1' not in r.get('aao', {})


def test_fahrzeug_funk_und_wetter(raum):
    r, anna, ben = raum
    vid = next(v['id'] for v in r['vehicles'].values() if v['seats'] > 0)
    act(r, anna, 1, 'settings', kind='vehicle', vehicle=vid, call='Florian Test 1', seats=6)
    assert (r['vehicles'][vid]['call'], r['vehicles'][vid]['seats']) == ('Florian Test 1', 6)
    act(r, anna, 1, 'settings', kind='channels', channels=['Leitstelle', 'Einsatz 1'])
    assert r['channels'] == ['Leitstelle', 'Einsatz 1']
    act(r, anna, 1, 'settings', kind='weather', mode='manual', weather='Nebel')
    assert (r['weather_mode'], r['weather']) == ('manual', 'Nebel')


# ------------------------------------------------------------ Stichworte: Häufigkeit für die KI-Leitstelle

def ki_stichworte_erzeugt(r, n=200):
    found = set()
    for _ in range(n):
        r['incidents'] = []
        assert engine._ai_new_incident(r, NOW)
        found.add(engine.ki_stichwort(r['incidents'][-1]['title']))
    return found


def test_stichwortliste_deckt_alle_ki_typen_ab():
    keys = {e['key'] for e in engine.ki_stichworte()}
    assert {'B 1', 'TH 1', 'INTERN 1', 'INTERN 2', 'CHRG 1', 'GYN 1', 'KIND 2', 'B 3'} <= keys
    assert all(e['beispiele'] and e['gewicht'] > 0 for e in engine.ki_stichworte())


def test_ausgeschaltete_stichworte_erzeugt_die_ki_nicht(raum):
    r, anna, ben = raum
    alle = {e['key'] for e in engine.ki_stichworte()}
    aus = {k: 0 for k in alle - {'B 1', 'INTERN 1'}}
    act(r, anna, 1, 'settings', kind='stichworte', faktoren={**aus, 'B 1': 4})
    assert r['stichwort_faktor'] == {**aus, 'B 1': 4}
    assert engine.snapshot(r, NOW)['stichwort_faktor']['B 1'] == 4
    assert ki_stichworte_erzeugt(r) == {'B 1', 'INTERN 1'}


def test_normal_wird_nicht_gespeichert_und_setzt_zurueck(raum):
    r, anna, ben = raum
    act(r, anna, 1, 'settings', kind='stichworte', faktoren={'B 1': 0})
    act(r, anna, 1, 'settings', kind='stichworte', faktoren={'B 1': 1, 'TH 1': 0.5})
    assert r['stichwort_faktor'] == {'TH 1': 0.5}


@pytest.mark.parametrize('faktoren, fehler', [
    ({'B 1': 3}, 'Häufigkeit'),
    ({'B 1': True}, 'Häufigkeit'),
    ({'X 9': 1}, 'Unbekanntes Stichwort'),
    ('B 1', 'fehlt'),
])
def test_ungueltige_stichwort_einstellung(raum, faktoren, fehler):
    r, anna, ben = raum
    with pytest.raises(ValueError, match=fehler):
        act(r, anna, 1, 'settings', kind='stichworte', faktoren=faktoren)


def test_nicht_alle_stichworte_ausschalten_und_nur_verwaltung(raum):
    r, anna, ben = raum
    alle = {e['key']: 0 for e in engine.ki_stichworte()}
    with pytest.raises(ValueError, match='Mindestens ein Stichwort'):
        act(r, anna, 1, 'settings', kind='stichworte', faktoren=alle)
    with pytest.raises(ValueError, match='Raumverwaltung'):
        act(r, ben, 2, 'settings', kind='stichworte', faktoren={'B 1': 0})
    assert 'stichwort_faktor' not in r


def test_ohne_passendes_stichwort_kein_ki_einsatz(raum):
    r, anna, ben = raum
    r['stichwort_faktor'] = {e['key']: 0 for e in engine.ki_stichworte()}  # z. B. aus altem Speicherstand
    r['incidents'] = []
    assert engine._ai_new_incident(r, NOW) is False
    assert r['incidents'] == []


# ------------------------------------------------------------ Pause für neue Einsätze

def test_pause_stoppt_neue_ki_einsaetze_laufende_gehen_weiter(raum):
    r, anna, ben = raum
    r['ai_last'] = NOW - 10_000
    act(r, anna, 1, 'settings', kind='pause', paused=True)
    assert r['einsatz_pause'] is True and engine.snapshot(r, NOW)['einsatz_pause'] is True
    assert any('pausiert' in m['message'] for m in r['radio'][-3:])
    vorher = len(r['incidents'])
    for t in range(0, 3000, 30):
        engine.update(r, NOW + t)
    assert len(r['incidents']) == vorher
    act(r, anna, 1, 'settings', now=NOW + 3000, kind='pause', paused=False)
    assert r['einsatz_pause'] is False and r['ai_last'] == NOW + 3000
    assert any('wieder' in m['message'] for m in r['radio'][-3:])
    for t in range(3000, 6000, 30):
        engine.update(r, NOW + t)
    assert len(r['incidents']) > vorher  # ohne Pause erzeugt die KI wieder Einsätze


def test_pause_nur_verwaltung_und_nur_ja_nein(raum):
    r, anna, ben = raum
    with pytest.raises(ValueError, match='Raumverwaltung'):
        act(r, ben, 2, 'settings', kind='pause', paused=True)
    with pytest.raises(ValueError, match='ja oder nein'):
        act(r, anna, 1, 'settings', kind='pause', paused='ja')
    assert not r.get('einsatz_pause')


def test_alte_rd_schalter_gelten_fuer_die_rd_stichwoerter():
    assert engine.stichwort_faktor({'RD': 0}, 'KIND 2') == 0
    assert engine.stichwort_faktor({'RD': 0, 'RD 1': 2}, 'CHRG 1') == 2
    assert engine.stichwort_faktor({'RD 2': 4}, 'INTERN 2') == 4 and engine.stichwort_faktor({'RD 2': 4}, 'GYN 1') == 1
    assert engine.stichwort_faktor({'RD': 0}, 'B 1') == 1


def test_alte_rd_schalter_stoeren_beim_speichern_nicht(raum):
    r, anna, ben = raum
    act(r, anna, 1, 'settings', kind='stichworte', faktoren={'RD 1': 0, 'B 1': 2})
    assert r['stichwort_faktor'] == {'B 1': 2}
