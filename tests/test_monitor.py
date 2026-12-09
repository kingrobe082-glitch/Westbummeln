"""Patientenmonitor: Leitstelle legt Patienten an und stellt den Monitor ein, RTW/NEF behandeln."""
import pytest

from game import engine, monitor

NOW = 1_000_000.0


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


@pytest.fixture
def raum():
    r = engine.new_room('MON000')
    r['weather_mode'] = 'manual'
    r['ai_last'] = 10 ** 12
    r['notrufe_an'] = False
    ls, rtw, gf = join(r, 1, 'Anna'), join(r, 2, 'Ben'), join(r, 3, 'Cleo')
    act(r, ls, 1, 'take_ls')
    act(r, rtw, 2, 'claim', vehicle='RD-RTW-1')
    act(r, gf, 3, 'claim', vehicle='LZ3-HLF20-1')
    act(r, ls, 1, 'incident', title='INTERN 2 · Reanimation', address='Hauptstraße',
        vehicles=['RD-RTW-1', 'LZ3-HLF20-1'])
    inc = r['incidents'][-1]
    for vid in ('RD-RTW-1', 'LZ3-HLF20-1'):
        r['vehicles'][vid].update(phase='vorort', status=4)
    return r, ls, rtw, gf, inc


def patienten(r, inc):
    return next(i for i in engine.snapshot(r, NOW)['incidents'] if i['id'] == inc['id'])['patienten']


def test_rd_einsatz_hat_einen_patienten_nach_der_einsatzart(raum):
    r, *_, inc = raum
    p = patienten(r, inc)
    assert [x['zustand'] for x in p] == ['vf'] and p[0]['werte']['rhythmus'] == 'vf'
    assert 'patienten' not in inc  # erst beim ersten Zugriff gespeichert


def test_leitstelle_legt_an_und_stellt_ein(raum):
    r, ls, rtw, _, inc = raum
    act(r, ls, 1, 'patient_neu', incident=inc['id'], name='Beifahrerin', alter=34, geschlecht='w', zustand='blutung')
    liste = patienten(r, inc)
    assert [(x['id'], x['name']) for x in liste] == [('P1', 'Patient 1'), ('P2', 'Beifahrerin')]
    act(r, ls, 1, 'patient_einstellen', incident=inc['id'], patient='P2', name='Beifahrerin', alter=34,
        geschlecht='w', zustand='hypo')
    p2 = patienten(r, inc)[1]
    assert p2['zustand'] == 'hypo' and 'Monitor eingestellt' in p2['verlauf'][-1]['text']
    with pytest.raises(ValueError, match='Leitstelle'):
        act(r, rtw, 2, 'patient_neu', incident=inc['id'], zustand='stabil')
    with pytest.raises(ValueError, match='Zustand'):
        act(r, ls, 1, 'patient_neu', incident=inc['id'], zustand='quatsch')
    act(r, ls, 1, 'patient_loeschen', incident=inc['id'], patient='P2')
    assert [x['id'] for x in patienten(r, inc)] == ['P1']


def test_messen_und_behandeln_unterzuckerung(raum):
    r, ls, rtw, _, inc = raum
    act(r, ls, 1, 'patient_einstellen', incident=inc['id'], patient='P1', zustand='hypo')
    act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='messen', was='bz')
    assert patienten(r, inc)[0]['messung']['bz']['wert'] == '36 mg/dl'
    assert not patienten(r, inc)[0]['transportfaehig']
    act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='start', massnahme='glukose')
    act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='messen', was='bz')
    p = patienten(r, inc)[0]
    assert p['messung']['bz']['wert'] == '112 mg/dl' and p['transportfaehig']


def test_reanimation_mit_cpr_und_schock(raum):
    r, _, rtw, _, inc = raum
    with pytest.raises(ValueError, match='Notarzt'):
        act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='start', massnahme='na_kreislauf')
    act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='start', massnahme='cpr')
    assert patienten(r, inc)[0]['werte']['rhythmus'] == 'cpr'
    for _ in range(30):
        act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='schock')
        if patienten(r, inc)[0]['zustand'] == 'postrea':
            break
    p = patienten(r, inc)[0]
    assert p['zustand'] == 'postrea' and 'cpr' not in p['laufend'] and 'ROSC' in p['verlauf'][-1]['text']
    with pytest.raises(ValueError, match='schockbar'):
        act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='schock')


def test_notarzt_massnahmen_mit_nef_vor_ort(raum):
    r, ls, rtw, _, inc = raum
    inc['assigned'].append('RD-NEF-1')
    r['vehicles']['RD-NEF-1'].update(phase='vorort', status=4, incident=inc['id'])
    act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='start', massnahme='na_kreislauf')
    assert 'na_kreislauf' in patienten(r, inc)[0]['erledigt']


def test_nur_rd_vor_ort_und_leitstelle_bedienen_den_monitor(raum):
    r, ls, rtw, gf, inc = raum
    with pytest.raises(ValueError, match='RTW und NEF'):
        act(r, gf, 3, 'patient', incident=inc['id'], patient='P1', art='messen', was='rr')
    r['vehicles']['RD-RTW-1']['phase'] = 'anfahrt'
    with pytest.raises(ValueError, match='RTW und NEF'):
        act(r, rtw, 2, 'patient', incident=inc['id'], patient='P1', art='messen', was='rr')
    act(r, ls, 1, 'patient', incident=inc['id'], patient='P1', art='messen', was='rr')
    assert patienten(r, inc)[0]['messung']['rr']['wert'] == 'nicht messbar'


@pytest.mark.parametrize('zustand', monitor.ZUSTAENDE)
def test_alle_zustaende_und_massnahmen_liefern_werte(zustand):
    p = monitor._neu('P1', 'X', None, None, zustand)
    p['erledigt'] = [k for k, m in monitor.MASSNAHMEN.items() if not m[2]]
    w = monitor.werte(p, NOW)
    assert 0 <= w['spo2'] <= 100 and w['hf'] >= 0
