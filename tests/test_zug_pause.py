"""Fahrzeuge derselben Wache fahren als Zug (ZUG_ABSTAND); Maßnahmen eines Einsatzes pausieren."""
import pytest

from game import engine
from tests.test_massnahmen import act, f1_vor_ort, join, laufen, starten

NOW = 1_000_000.0


@pytest.fixture
def room():
    r = engine.new_room('WB', seed=1)
    r['weather_mode'] = 'manual'
    return r


def zwei_von_einer_wache(r):
    """Zwei Kfz derselben Wache (gleicher Standort)."""
    by_base = {}
    for v in r['vehicles'].values():
        if engine.is_kfz(v):
            by_base.setdefault(tuple(v['base']), []).append(v)
    return next(vs[:2] for vs in by_base.values() if len(vs) >= 2)


def leitstelle_einsatz(r):
    ls = join(r, 1, 'Anna')
    act(r, ls, 1, 'take_ls')
    act(r, ls, 1, 'incident', title='B 2 · Wohnungsbrand', address='Hauptstraße 5')
    return ls, r['incidents'][-1]


# ------------------------------------------------------------ Zug

def test_fahrzeuge_einer_wache_fahren_mit_zehn_sekunden_abstand(room):
    ls, inc = leitstelle_einsatz(room)
    a, b = zwei_von_einer_wache(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle=a['id'])
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle=b['id'], now=NOW + 2)
    assert a['phase'] == b['phase'] == 'anfahrt'
    assert b['phase_route'] == a['phase_route']
    # b fährt mindestens 10 s hinter a an jedem Punkt des Wegs, überholt also nie
    a_abs = [a['phase_at'] + t for t in a['phase_times']]
    b_abs = [b['phase_at'] + t for t in b['phase_times']]
    assert all(tb >= ta + engine.ZUG_ABSTAND - 1e-6 for ta, tb in zip(a_abs, b_abs, strict=True))
    assert b['phase_until'] >= a['phase_until'] + engine.ZUG_ABSTAND - 1e-6


def test_ohne_vorderfahrzeug_kein_verzug(room):
    ls, inc = leitstelle_einsatz(room)
    a, _ = zwei_von_einer_wache(room)
    expected = engine.eta(room, a, inc['pos'])
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle=a['id'])
    assert a['phase_until'] == pytest.approx(NOW + expected)


def test_nach_ankunft_des_vorderen_faehrt_das_naechste_allein(room):
    ls, inc = leitstelle_einsatz(room)
    a, b = zwei_von_einer_wache(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle=a['id'])
    spaeter = a['phase_until'] + 1  # a ist schon vor Ort: b fährt seine normale Zeit
    expected = engine.eta(room, b, inc['pos'])
    engine.update(room, spaeter)
    room['players'][ls]['last'] = spaeter
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle=b['id'], now=spaeter)
    assert b['phase_until'] == pytest.approx(spaeter + expected)


# ------------------------------------------------------------ Maßnahmen pausieren

def test_pause_friert_massnahmen_und_lage_ein(room):
    ls, gf, inc, v, da = f1_vor_ort(room)
    starten(room, gf, inc, 'erkunden', da)
    instanz = inc['mn']['m'][-1]
    rest = instanz['ende'] - da
    act(room, gf, 2, 'massnahmen_pause', now=da + 2, incident=inc['id'], paused=True)
    assert inc['pause_seit'] == da + 2
    brand = inc['mn']['brand']
    laufen(room, da + 2, da + 500)
    assert inc['mn']['brand'] == brand and instanz['status'] == 'laeuft'
    snap = engine.snapshot(room, da + 500)['incidents'][0]
    assert snap['pause_seit'] == da + 2
    assert snap['massnahmen']['laufend'][0]['ende'] == pytest.approx(instanz['ende'] + 498)
    with pytest.raises(ValueError, match='pausiert'):
        starten(room, gf, inc, 'erkunden', da + 500)
    act(room, ls, 1, 'massnahmen_pause', now=da + 500, incident=inc['id'], paused=False)
    assert 'pause_seit' not in inc
    assert instanz['ende'] - (da + 500) == pytest.approx(rest - 2)  # Restzeit wie vor der Pause
    assert any('pausiert' in m['message'] for m in room['radio'])
    assert any('laufen weiter' in m['message'] for m in room['radio'])


def test_pause_nur_leitstelle_oder_gf_vor_ort(room):
    ls, gf, inc, v, da = f1_vor_ort(room)
    gast = join(room, 3, 'Carla', now=da)
    with pytest.raises(ValueError, match='Pausieren können'):
        act(room, gast, 3, 'massnahmen_pause', now=da, incident=inc['id'], paused=True)
    with pytest.raises(ValueError, match='ja oder nein'):
        act(room, ls, 1, 'massnahmen_pause', now=da, incident=inc['id'], paused='ja')
    assert 'pause_seit' not in inc


def test_pause_haelt_einfachen_einsatz_an(room):
    ls = join(room, 1, 'Anna')
    act(room, ls, 1, 'take_ls')
    act(room, ls, 1, 'incident', title='RD · Sturzverletzung', address='Hauptstraße 5')
    inc = room['incidents'][-1]
    inc.update(working=True, progress=40)
    act(room, ls, 1, 'massnahmen_pause', incident=inc['id'], paused=True)
    laufen(room, NOW, NOW + 300)
    assert inc['progress'] == 40 and not inc['closed']
