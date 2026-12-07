"""Tutorial, Übung Gruppenführer: Übungseinsatz anfordern (Aktion „uebungseinsatz“)."""
import pytest

from game import engine

NOW = 1_000_000.0


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


@pytest.fixture
def raum():
    r = engine.new_room('UEB000')
    r['weather_mode'] = 'manual'
    r['ai_last'] = 10 ** 12
    gf = join(r, 1, 'Anna')
    act(r, gf, 1, 'claim', vehicle='LZ3-HLF20-1')
    return r, gf


def test_uebungseinsatz_alarmiert_das_eigene_fahrzeug(raum):
    r, gf = raum
    act(r, gf, 1, 'uebungseinsatz')
    inc = r['incidents'][-1]
    v = r['vehicles']['LZ3-HLF20-1']
    assert inc['title'] == engine.UEBUNG_TITEL and inc['stichwort'] == 'B 1'
    assert v['incident'] == inc['id'] and v['phase'] == 'wache'  # wartet auf Status 3 des GF
    act(r, gf, 1, 'status', now=NOW + 5, status=3)
    assert v['status'] == 3


def test_uebungseinsatz_nur_mit_freiem_fahrzeug_und_ohne_leitstelle(raum):
    r, gf = raum
    ohne = join(r, 2, 'Ben')
    with pytest.raises(ValueError, match='Fahrzeug'):
        act(r, ohne, 2, 'uebungseinsatz')
    act(r, ohne, 2, 'take_ls')
    with pytest.raises(ValueError, match='Leitstelle ist besetzt'):
        act(r, gf, 1, 'uebungseinsatz')
    assert not r['incidents']


def test_uebungseinsatz_hoechstens_einmal_je_minute(raum):
    r, gf = raum
    act(r, gf, 1, 'uebungseinsatz')
    r['vehicles']['LZ3-HLF20-1'].update(incident=None, status=2)
    with pytest.raises(ValueError, match='warte'):
        act(r, gf, 1, 'uebungseinsatz', now=NOW + 30)
    act(r, gf, 1, 'uebungseinsatz', now=NOW + engine.UEBUNG_PAUSE)
    assert len(r['incidents']) == 2
