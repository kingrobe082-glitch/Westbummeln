"""Lars: „Fahrzeuge können auch im Status 1 alarmiert werden. Sind dann halt vorbelastet und ggf. weniger Wasser.“"""
import pytest

from game import engine, massnahmen


@pytest.fixture(autouse=True)
def _ki_unabhaengig_von_spielerzahl(monkeypatch):
    """Diese Tests prüfen die KI ohne Abschwächung nach Spielerzahl (siehe tests/test_ki_einstellungen.py)."""
    monkeypatch.setattr(engine, 'KI_NACH_SPIELERN', False)

NOW = 1_000_000.0
HLF = 'LZ1-HLF20-1'  # unbesetzt: fährt mit KI-Besatzung, Status kommt automatisch


@pytest.fixture
def room():
    r = engine.new_room('WB')
    r['weather_mode'] = 'manual'
    return r


def join(r, account, name, now=NOW):
    return engine.handle(r, {'action': 'join'}, account, name, False, now)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


def keep_online(r, now):
    for p in r['players'].values():
        p['last'] = now


def incident(r, ls, address, title='F1 · Kleinbrand', now=NOW):
    act(r, ls, 1, 'incident', now=now, title=title, address=address)
    return r['incidents'][-1]


def leitstelle(r):
    """Anna allein in der Leitstelle: unbesetzte Fahrzeuge fahren mit KI-Besatzung."""
    ls = join(r, 1, 'Anna')
    act(r, ls, 1, 'take_ls')
    return ls


def an_der_einsatzstelle(r, ls, vid=HLF, now=NOW):
    """vid steht an der Hauptstraße in Status 4. Liefert (Einsatz, Fahrzeug, Zeitpunkt)."""
    inc = incident(r, ls, 'Hauptstraße 5', now=now)
    act(r, ls, 1, 'dispatch', now=now, incident=inc['id'], vehicle=vid)
    v = r['vehicles'][vid]
    arrival = v['phase_until']
    keep_online(r, arrival)
    engine.update(r, arrival)
    assert v['phase'] == 'vorort' and v['status'] == 4
    return inc, v, arrival


def auf_rueckfahrt(r, ls, vid=HLF):
    """Wie an_der_einsatzstelle, dann Einsatz beendet: Fahrzeug in Status 1 auf halber Rückfahrt."""
    inc, v, now = an_der_einsatzstelle(r, ls, vid)
    act(r, ls, 1, 'close', now=now, incident=inc['id'])
    assert v['phase'] == 'rueckfahrt' and v['status'] == 1
    half = (v['phase_at'] + v['phase_until']) / 2
    keep_online(r, half)
    engine.update(r, half)
    return inc, v, half


def dispatch(r, ls, inc, vid, now):
    act(r, ls, 1, 'dispatch', now=now, incident=inc['id'], vehicle=vid)


# ------------------------------------------------------------------ Wer darf alarmiert werden

def test_alarm_aus_status_1_auf_rueckfahrt(room):
    ls = leitstelle(room)
    old, v, now = auf_rueckfahrt(room, ls)
    here = engine.vehicle_position(v, now)
    assert engine.alarmable(room, v)
    new = incident(room, ls, 'Werkstraße 3', now=now)
    dispatch(room, ls, new, v['id'], now)
    assert (v['phase'], v['status'], v['incident']) == ('anfahrt', 3, new['id'])
    # Die neue Anfahrt beginnt dort, wo das Fahrzeug gerade ist – nicht an der Wache, ohne Ausrückzeit.
    assert v['phase_route'][0] == pytest.approx(here, abs=1e-3)
    assert v['phase_route'][0] != pytest.approx(list(v['base']), abs=1e-2)
    assert v['phase_until'] == pytest.approx(now + engine.plan_trip(room, v, here, new['pos'])[1][-1], abs=.05)
    assert v['vorbelastet'] is True
    assert room['radio'][-1]['message'].endswith('Aus Status 1 alarmiert, vorbelastet.')
    # Der alte Einsatz bleibt abgeschlossen und behält seine Fahrzeugliste.
    assert old['closed'] and v['id'] in old['assigned']
    assert v['id'] in new['assigned'] and v['id'] in new['sections']['Hauptabschnitt']['vehicles']


def test_spielerfahrzeug_frei_an_der_einsatzstelle(room):
    """GF-Knöpfe: Nach Einsatzende steht das Spielerfahrzeug frei vor Ort und ist alarmierbar.
    Es rückt sofort ab der Einsatzstelle aus – die Besatzung sitzt schon, kein Warten auf Status 3."""
    ls, gf = leitstelle(room), join(room, 2, 'Ben')
    act(room, gf, 2, 'claim', vehicle='LZ2-LF20-1')
    old = incident(room, ls, 'Hauptstraße 5')
    dispatch(room, ls, old, 'LZ2-LF20-1', NOW)
    v = room['vehicles']['LZ2-LF20-1']
    act(room, gf, 2, 'status', status=3)
    now = v['phase_until']
    keep_online(room, now)
    engine.update(room, now)
    act(room, gf, 2, 'status', now=now, status=4)
    assert not engine.alarmable(room, v)  # Status 4 bei der Arbeit
    act(room, ls, 1, 'close', now=now, incident=old['id'])
    assert v['phase'] == 'vorort' and engine.released(room, v) and engine.alarmable(room, v)
    new = incident(room, ls, 'Werkstraße 3', now=now)
    dispatch(room, ls, new, v['id'], now)
    assert (v['phase'], v['status'], v['incident'], v['vorbelastet']) == ('anfahrt', 3, new['id'], True)
    assert v['phase_route'][0] == pytest.approx(old['pos'], abs=1e-3)
    assert 'released_at' not in v and 'alarmed_at' not in v
    assert room['radio'][-1]['message'].endswith('Frei an der Einsatzstelle alarmiert, vorbelastet.')


def test_spielerfahrzeug_auf_rueckfahrt_in_status_1(room):
    ls, gf = leitstelle(room), join(room, 2, 'Ben')
    act(room, gf, 2, 'claim', vehicle='LZ2-LF20-1')
    old = incident(room, ls, 'Hauptstraße 5')
    dispatch(room, ls, old, 'LZ2-LF20-1', NOW)
    v = room['vehicles']['LZ2-LF20-1']
    act(room, gf, 2, 'status', status=3)
    now = v['phase_until']
    keep_online(room, now)
    engine.update(room, now)
    act(room, gf, 2, 'status', now=now, status=4)
    act(room, ls, 1, 'close', now=now, incident=old['id'])
    act(room, gf, 2, 'return_home', now=now)
    assert (v['phase'], v['status']) == ('rueckfahrt', 1) and engine.alarmable(room, v)
    new = incident(room, ls, 'Werkstraße 3', now=now + 2)
    dispatch(room, ls, new, v['id'], now + 2)
    assert (v['phase'], v['status'], v['vorbelastet']) == ('anfahrt', 3, True)


def test_alarm_verlaesst_offenen_alten_einsatz(room):
    ls = leitstelle(room)
    old, v, now = an_der_einsatzstelle(room, ls)
    act(room, ls, 1, 'section_add', now=now, incident=old['id'], section='Nord')
    act(room, ls, 1, 'section_assign', now=now, incident=old['id'], section='Nord', vehicle=v['id'])
    old.setdefault('done', []).append(v['id'])  # Maßnahmen abgeschlossen, Einsatz läuft weiter
    v['released_at'] = now
    new = incident(room, ls, 'Werkstraße 3', now=now)
    dispatch(room, ls, new, v['id'], now)
    assert not old['closed']
    assert v['id'] not in old['assigned'] and v['id'] not in old['done']
    assert all(v['id'] not in s['vehicles'] for s in old['sections'].values())
    assert v['id'] in new['assigned']


def test_alarm_in_status_3_4_6_verboten(room):
    ls = leitstelle(room)
    inc, v, now = an_der_einsatzstelle(room, ls)
    other = incident(room, ls, 'Werkstraße 3', now=now)
    with pytest.raises(ValueError, match='nicht frei'):  # Status 4, arbeitet
        dispatch(room, ls, other, v['id'], now)
    dispatch(room, ls, other, 'LZ6-TLF1625-1', now)
    with pytest.raises(ValueError, match='nicht frei'):  # Status 3, Anfahrt
        dispatch(room, ls, inc, 'LZ6-TLF1625-1', now)
    room['vehicles']['LZ3-HLF20-1']['status'] = 6
    with pytest.raises(ValueError, match='nicht frei'):  # Status 6 auf der Wache
        dispatch(room, ls, inc, 'LZ3-HLF20-1', now)
    # Rückfahrt ohne Status 1 (Spielerfahrzeug, das von selbst heimfährt, behält Status 4)
    v.update(phase='rueckfahrt', status=4)
    assert not engine.alarmable(room, v)


# ------------------------------------------------------------------ Vorbelastung

def test_vorbelastung_und_tank_bleiben_bis_zur_wache(room):
    ls = leitstelle(room)
    old, v, now = auf_rueckfahrt(room, ls)
    v['tank'] = 845.0  # Liter, beim letzten Einsatz verbraucht
    new = incident(room, ls, 'Werkstraße 3', now=now)
    dispatch(room, ls, new, v['id'], now)
    assert v['tank'] == 845.0 and v['vorbelastet']
    keep_online(room, v['phase_until'])
    engine.update(room, v['phase_until'])
    assert v['phase'] == 'vorort' and v['tank'] == 845.0 and v['vorbelastet']
    act(room, ls, 1, 'close', now=v['phase_until'], incident=new['id'])
    keep_online(room, v['phase_until'])
    engine.update(room, v['phase_until'])
    assert v['phase'] == 'wache' and not v.get('vorbelastet')
    assert v['tank'] == massnahmen.tank_voll(v)


def test_alarm_von_der_wache_ist_nicht_vorbelastet(room):
    ls = leitstelle(room)
    inc, v, now = an_der_einsatzstelle(room, ls)
    assert not v.get('vorbelastet')
    assert not any(x['message'].endswith('vorbelastet.') for x in room['radio'])


# ------------------------------------------------------------------ Gespann

def test_gespann_auf_rueckfahrt_bleibt_gespann(room):
    ls = leitstelle(room)
    old = incident(room, ls, 'Hauptstraße 5')
    act(room, ls, 1, 'dispatch', incident=old['id'], vehicle='LZ6-AB-Wasser-1')
    ab = room['vehicles']['LZ6-AB-Wasser-1']
    wlf = room['vehicles'][ab['towed_by']]
    now = wlf['phase_until']
    keep_online(room, now)
    engine.update(room, now)
    act(room, ls, 1, 'close', now=now, incident=old['id'])
    half = (wlf['phase_at'] + wlf['phase_until']) / 2
    keep_online(room, half)
    engine.update(room, half)
    assert wlf['phase'] == ab['phase'] == 'rueckfahrt' and wlf['status'] == 1 and wlf['towing'] == ab['id']
    assert engine.alarmable(room, wlf) and not engine.alarmable(room, ab)  # Anhänger nur mit Zugfahrzeug
    new = incident(room, ls, 'Werkstraße 3', now=half)
    dispatch(room, ls, new, wlf['id'], half)
    assert wlf['phase'] == ab['phase'] == 'anfahrt' and wlf['status'] == ab['status'] == 3
    assert wlf['towing'] == ab['id'] and ab['phase_until'] == wlf['phase_until']
    assert wlf['incident'] == ab['incident'] == new['id'] and ab['vorbelastet'] and wlf['vorbelastet']
    assert {wlf['id'], ab['id']} <= set(new['assigned'])
    assert f'{wlf["call"]} mit {ab["call"]}' in room['radio'][-1]['message']


# ------------------------------------------------------------------ Anzeige

def test_snapshot_liefert_fahrzeit_fuer_alarmierbare(room):
    ls = leitstelle(room)
    old, v, now = auf_rueckfahrt(room, ls)
    new = incident(room, ls, 'Werkstraße 3', now=now)
    eta = next(i for i in engine.snapshot(room, now)['incidents'] if i['id'] == new['id'])['eta']
    assert eta[v['id']] == round(engine.alarm_eta(room, v, new['pos'], now))
    assert 'LZ6-TLF1625-1' in eta
    room['vehicles']['LZ6-TLF1625-1']['status'] = 6
    v['status'] = 4
    eta = next(i for i in engine.snapshot(room, now)['incidents'] if i['id'] == new['id'])['eta']
    assert 'LZ6-TLF1625-1' not in eta and v['id'] not in eta


# ------------------------------------------------------------------ KI-Leitstelle

def ki_mit_zwei_gf(r):
    """Zwei GF ohne Leitstelle auf den beiden HLF des LZ 1; die KI legt selbst keine Einsätze an."""
    anna, ben = join(r, 1, 'Anna'), join(r, 2, 'Ben')
    act(r, anna, 1, 'claim', vehicle='LZ1-HLF20-1')
    act(r, ben, 2, 'claim', vehicle='LZ1-LF20-1')
    r['ai_last'] = NOW + 10_000
    return r['vehicles']['LZ1-HLF20-1'], r['vehicles']['LZ1-LF20-1']


def ki_einsatz(r):
    inc = engine.new_incident('F1 · Kleinbrand', 'Kirchstraße', engine.locate('Kirchstraße'), 'KI-Leitstelle', NOW)
    r['incidents'].append(inc)
    return inc


def test_ki_bevorzugt_bei_gleicher_fahrzeit_die_wache(room, monkeypatch):
    s1, wache = ki_mit_zwei_gf(room)
    engine._start_trip(s1, 'rueckfahrt', [[.6, .6], list(s1['base'])], [0, 60], NOW - 30)
    s1['status'] = 1
    inc = ki_einsatz(room)
    # Gleiche Fahrzeit (auf volle Sekunden): die Wache gewinnt, obwohl das S1-Fahrzeug zuerst steht.
    monkeypatch.setattr(engine, 'alarm_eta', lambda r, v, pos, now: 30.2 if v is s1 else 29.8)
    engine.run_ai(room, NOW)
    assert inc['assigned'] == [wache['id']]


def test_ki_nimmt_status_1_wenn_es_schneller_ist(room):
    s1, wache = ki_mit_zwei_gf(room)
    inc = ki_einsatz(room)
    # Auf der Rückfahrt gleich neben dem Einsatzort: viel schneller dort als das Fahrzeug auf der Wache.
    near = [inc['pos'][0] + .01, inc['pos'][1]]
    engine._start_trip(s1, 'rueckfahrt', [near, list(s1['base'])], [0, 60], NOW)
    s1['status'] = 1
    assert engine.alarm_eta(room, s1, inc['pos'], NOW) < engine.alarm_eta(room, wache, inc['pos'], NOW)
    engine.run_ai(room, NOW)
    assert inc['assigned'] == [s1['id']] and s1['vorbelastet'] and s1['phase'] == 'anfahrt'
    assert room['radio'][-1]['author'] == 'KI-Leitstelle'
    assert room['radio'][-1]['message'].endswith('Aus Status 1 alarmiert, vorbelastet.')
