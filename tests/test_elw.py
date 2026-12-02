"""ELW 1 und ELW 2: ein Spieler übernimmt einen Einsatz, sofort die Gesamteinsatzleitung und die
Kommunikation mit der Leitstelle."""
import pytest

from game import engine

NOW = 1_000_000.0


@pytest.fixture
def room():
    r = engine.new_room('WB')
    r['weather_mode'] = 'manual'
    return r


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


@pytest.fixture
def lage(room):
    """Anna in der Leitstelle, Ben auf dem LF, Cleo auf dem ELW 1, ein Gebäudebrand mit alarmiertem LF."""
    ls, gf, elw = join(room, 1, 'Anna'), join(room, 2, 'Ben'), join(room, 3, 'Cleo')
    act(room, ls, 1, 'take_ls')
    act(room, gf, 2, 'claim', vehicle='WB-2-LF20')
    act(room, elw, 3, 'claim', vehicle='WB-2-ELW1')
    act(room, ls, 1, 'incident', title='F2 · Gebäudebrand', address='Hauptstraße 5')
    inc = room['incidents'][-1]
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='WB-2-LF20')
    return ls, gf, elw, inc


def test_fuhrpark_hat_elw_1_und_2(room):
    assert room['vehicles']['WB-2-ELW1']['call'] == 'Florian WB 2 ELW 1'
    assert room['vehicles']['WB-4-ELW2']['call'] == 'Florian WB 4 ELW 2'
    assert engine.rolle(room['vehicles']['WB-4-ELW2']) == 'elw'
    assert len(room['vehicles']) == 25


def test_elw_uebernimmt_einsatz_und_sofort_die_gesamtleitung(room, lage):
    ls, gf, elw, inc = lage
    act(room, elw, 3, 'elw_take', incident=inc['id'])
    v = room['vehicles']['WB-2-ELW1']
    assert inc['leitung'] == 'WB-2-ELW1' and v['incident'] == inc['id']
    assert inc['sections']['Hauptabschnitt']['leader'] == 'Florian WB 2 ELW 1'
    assert v['phase'] == 'wache'  # Leitung sofort, ausrücken wie jedes Spielerfahrzeug mit Status 3
    assert 'Übernimmt die Gesamteinsatzleitung' in room['radio'][-1]['message']
    act(room, elw, 3, 'status', status=3)
    assert v['phase'] == 'anfahrt'


def test_elw_nur_fuer_einen_einsatz(room, lage):
    ls, gf, elw, inc = lage
    act(room, ls, 1, 'incident', title='TH · Ölspur', address='Marktplatz')
    zweiter = room['incidents'][-1]
    act(room, elw, 3, 'elw_take', incident=inc['id'])
    with pytest.raises(ValueError, match='leitet bereits einen Einsatz'):
        act(room, elw, 3, 'elw_take', incident=zweiter['id'])


def test_nur_ein_elw_leitet_einen_einsatz(room, lage):
    ls, gf, elw, inc = lage
    act(room, elw, 3, 'elw_take', incident=inc['id'])
    with pytest.raises(ValueError, match='bereits eine Einsatzleitung'):
        act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='WB-4-ELW2')


def test_nur_elw_kann_einsatz_uebernehmen(room, lage):
    ls, gf, elw, inc = lage
    with pytest.raises(ValueError, match='Nur ein ELW'):
        act(room, gf, 2, 'elw_take', incident=inc['id'])


def test_leitstelle_kann_elw_alarmieren(room, lage):
    ls, gf, elw, inc = lage
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='WB-2-ELW1')
    assert inc['leitung'] == 'WB-2-ELW1'


def test_kommunikation_laeuft_ueber_den_elw(room, lage):
    ls, gf, elw, inc = lage
    act(room, elw, 3, 'elw_take', incident=inc['id'])
    act(room, gf, 2, 'status', status=5)
    with pytest.raises(ValueError, match='Kommunikation läuft über die Einsatzleitung'):
        act(room, ls, 1, 'speak', vehicle='WB-2-LF20')
    act(room, elw, 3, 'speak', vehicle='WB-2-LF20')
    lf = room['vehicles']['WB-2-LF20']
    assert 'speak' not in lf and lf['speak_ok'] == NOW
    assert room['radio'][-1]['author'] == 'Florian WB 2 ELW 1'
    # Der ELW selbst spricht mit der Leitstelle.
    act(room, elw, 3, 'status', status=5)
    act(room, ls, 1, 'speak', vehicle='WB-2-ELW1')
    assert room['radio'][-1]['author'] == 'Leitstelle'


def test_ki_leitstelle_antwortet_nicht_statt_des_elw(room):
    gf, elw = join(room, 2, 'Ben'), join(room, 3, 'Cleo')
    act(room, gf, 2, 'claim', vehicle='WB-2-LF20')
    act(room, elw, 3, 'claim', vehicle='WB-2-ELW1')
    inc = engine.new_incident('F2 · Gebäudebrand', 'Hauptstraße', [.39, .53], 'Test', NOW)
    room['incidents'].append(inc)
    engine.alarm(room, inc, room['vehicles']['WB-2-LF20'], NOW)
    act(room, elw, 3, 'elw_take', incident=inc['id'])
    act(room, gf, 2, 'status', status=5)
    engine.update(room, NOW + 10)
    assert room['vehicles']['WB-2-LF20'].get('speak') == NOW  # wartet auf den ELW


def test_elw_darf_abschnitte_seines_einsatzes_fuehren(room, lage):
    ls, gf, elw, inc = lage
    with pytest.raises(ValueError, match='Einsatzleitung'):
        act(room, elw, 3, 'section_add', incident=inc['id'], section='Brandbekämpfung')
    act(room, elw, 3, 'elw_take', incident=inc['id'])
    act(room, elw, 3, 'section_add', incident=inc['id'], section='Brandbekämpfung')
    act(room, elw, 3, 'section_assign', incident=inc['id'], vehicle='WB-2-LF20', section='Brandbekämpfung')
    assert inc['sections']['Brandbekämpfung']['vehicles'] == ['WB-2-LF20']
    with pytest.raises(ValueError, match='Einsatzleitung'):
        act(room, gf, 2, 'section_add', incident=inc['id'], section='Wasser')


def test_ki_alarmiert_keinen_elw(monkeypatch):
    r = engine.new_room('WB', seed=1)
    pid = join(r, 1, 'Solo')
    act(r, pid, 1, 'claim', vehicle='WB-2-ELW1')
    for t in range(0, 120, 4):
        r['players'][pid]['last'] = NOW + t
        engine.update(r, NOW + t)
    assert all(engine.rolle(r['vehicles'][vid]) != 'elw' for i in r['incidents'] for vid in i['assigned'])
