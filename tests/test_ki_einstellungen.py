"""Raumeinstellungen „KI & Einsätze“: KI nach Spielerzahl, KI-Schalter, Häufigkeit neuer Einsätze."""
import pytest

from game import engine, raumvorlage

NOW = 1_000_000.0


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


def raum(spieler=1):
    r = engine.new_room('KI', seed=2)
    r['weather_mode'] = 'manual'
    ids = [join(r, n + 1, f'S{n + 1}') for n in range(spieler)]
    r['admin'] = ids[0]
    return r, ids


def einsatz(r, ort='Flurstraße'):
    inc = engine.new_incident('B 1 · Kleinbrand', ort, engine.locate(ort), 'Test', NOW)
    r['incidents'].append(inc)
    r['ai_last'] = NOW  # keinen eigenen KI-Einsatz dazu
    return inc


@pytest.mark.parametrize('spieler, stufe', [(1, 'voll'), (2, 'schwach'), (4, 'schwach'), (5, 'aus'), (7, 'aus')])
def test_ki_stufe_nach_spielerzahl(spieler, stufe):
    r, _ = raum(spieler)
    assert engine.ki_stufe(r) == stufe
    assert engine.ki_leitstelle_aktiv(r) == (stufe != 'aus')
    assert engine.ki_gf_aktiv(r) == (stufe != 'aus')
    snap = engine.snapshot(r, NOW)
    assert snap['ki_stufe'] == stufe and snap['ki_leitstelle'] and snap['ki_gf']


def test_volle_ki_alarmiert_sofort():
    r, _ = raum(1)
    inc = einsatz(r)
    engine.run_ai(r, NOW)
    assert inc['assigned']


def test_abgeschwaechte_ki_alarmiert_spaeter():
    r, ids = raum(2)
    act(r, ids[1], 2, 'claim', vehicle='LZ4-HLF20-1')  # im Mehrspieler alarmiert die KI Spielerfahrzeuge
    inc = einsatz(r)
    engine.run_ai(r, NOW)
    assert not inc['assigned']
    engine.run_ai(r, NOW + engine.KI_SCHWACH_ERSTALARM - 1)
    assert not inc['assigned']
    engine.run_ai(r, NOW + engine.KI_SCHWACH_ERSTALARM)
    assert inc['assigned']


def test_ab_5_spielern_keine_ki_aber_neue_einsaetze():
    r, _ = raum(5)
    inc = einsatz(r)
    r['ai_last'] = 0
    engine.run_ai(r, NOW)
    assert not inc['assigned']
    assert len(r['incidents']) == 2  # die Einsatzgenerierung läuft weiter
    assert not engine.ai_group_leaders(r, NOW + 999)


def test_ki_leitstelle_aus_legt_nur_an():
    r, ids = raum(1)
    act(r, ids[0], 1, 'settings', kind='ki', ki_leitstelle=False)
    assert 'KI-Leitstelle aus.' in [x['message'] for x in r['radio'][-3:]]
    einsatz(r)
    r['ai_last'] = 0
    engine.run_ai(r, NOW)
    assert len(r['incidents']) == 2 and not any(i['assigned'] for i in r['incidents'])


def test_ki_gf_aus_uebernimmt_keine_fahrzeuge():
    r, ids = raum(1)
    act(r, ids[0], 1, 'settings', kind='ki', ki_gf=False)
    assert not engine.ki_gf_aktiv(r) and engine.ki_leitstelle_aktiv(r)
    inc = einsatz(r)
    engine.run_ai(r, NOW)
    for vid in inc['assigned']:
        r['vehicles'][vid]['phase'] = 'vorort'
    assert engine._ki_fahrzeuge(r, inc, NOW + 999) == []


def test_haeufigkeit_verkuerzt_den_abstand():
    r, ids = raum(1)
    normal = engine.ai_incident_gap(r)
    act(r, ids[0], 1, 'settings', kind='ki', haeufigkeit=2)
    assert engine.ai_incident_gap(r) == pytest.approx(normal / 2)
    assert 'Häufigkeit neuer Einsätze: sehr oft.' in [x['message'] for x in r['radio'][-3:]]
    act(r, ids[0], 1, 'settings', kind='ki', haeufigkeit=0.5)
    assert engine.ai_incident_gap(r) == pytest.approx(normal * 2)


@pytest.mark.parametrize('data', [{}, {'haeufigkeit': 3}, {'haeufigkeit': True}, {'ki_gf': 'ja'}])
def test_ungueltige_ki_einstellung(data):
    r, ids = raum(1)
    with pytest.raises(ValueError):
        act(r, ids[0], 1, 'settings', kind='ki', **data)


def test_nur_die_raumverwaltung():
    r, ids = raum(2)
    with pytest.raises(ValueError, match='Raumverwaltung'):
        act(r, ids[1], 2, 'settings', kind='ki', ki_gf=False)


def test_ki_einstellungen_in_der_raumvorlage():
    r, ids = raum(1)
    act(r, ids[0], 1, 'settings', kind='ki', ki_leitstelle=False, ki_gf=False, haeufigkeit=1.5)
    daten = raumvorlage.exportieren(r)
    assert daten['ki_leitstelle'] is False and daten['ki_gf'] is False and daten['einsatz_haeufigkeit'] == 1.5
    neu, _ = raum(1)
    assert raumvorlage.anwenden(neu, daten)
    assert neu['ki_leitstelle'] is False and neu['ki_gf'] is False and neu['einsatz_haeufigkeit'] == 1.5
    assert 'ki_gf' not in raumvorlage.exportieren(raum(1)[0])


def test_abschwaechung_nach_spielerzahl_abschaltbar():
    r, ids = raum(5)
    assert engine.ki_stufe(r) == 'aus'
    act(r, ids[0], 1, 'settings', kind='ki', ki_nach_spielern=False)
    assert engine.ki_stufe(r) == 'voll' and engine.ki_leitstelle_aktiv(r)
    assert engine.snapshot(r, NOW)['ki_nach_spielern'] is False
    assert raumvorlage.exportieren(r)['ki_nach_spielern'] is False
