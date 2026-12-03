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
