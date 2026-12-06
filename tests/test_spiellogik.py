"""Welle 2C: Spiellogik-Bugs. Zeit wird überall über `now` gesteuert."""
import pytest

from game import engine, strassen


@pytest.fixture(autouse=True)
def _ki_unabhaengig_von_spielerzahl(monkeypatch):
    """Diese Tests prüfen die KI ohne Abschwächung nach Spielerzahl (siehe tests/test_ki_einstellungen.py)."""
    monkeypatch.setattr(engine, 'KI_NACH_SPIELERN', False)


NOW = 1_000_000.0


@pytest.fixture
def room():
    r = engine.new_room('WB')
    r['weather_mode'] = 'manual'
    return r


def join(r, account, name, now=NOW):
    return engine.handle(r, {'action': 'join'}, account, name, False, now)['id']


def act(r, pid, account, action, now=NOW, **data):
    result = engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)
    if action == 'dispatch':
        ausruecken(r, data.get('vehicle'), now)
    return result


def ausruecken(r, vehicle, now=NOW):
    """Spielerfahrzeuge geben ihren Status selbst: nach der Alarmierung Status 3 durch den GF."""
    v = r['vehicles'].get(vehicle)
    if v and v['owner'] and v['phase'] == 'wache' and v['incident']:
        p = r['players'][v['owner']]
        engine.handle(r, {'action': 'status', 'id': p['id'], 'status': 3}, p['account'], 'x', False, now)


def leitstelle_mit_gf(r, vehicle='LZ2-LF20-1', title='F2 · Wohnungsbrand'):
    """Zwei Spieler: Anna besetzt die Leitstelle, Ben das Fahrzeug; ein Einsatz an der Hauptstraße."""
    ls = join(r, 1, 'Anna')
    gf = join(r, 2, 'Ben')
    act(r, ls, 1, 'take_ls')
    act(r, gf, 2, 'claim', vehicle=vehicle)
    act(r, ls, 1, 'incident', title=title, address='Hauptstraße 5')
    return ls, gf, r['incidents'][-1]


def keep_online(r, *pids, now):
    for pid in pids:
        r['players'][pid]['last'] = now


# ------------------------------------------------------------ Bug 1: Fahrzeit fest beim Alarm

def on_streets(pos):
    """Abstand zum nächsten Punkt auf dem Straßennetz."""
    return strassen._project(pos)[0]


def test_travel_time_is_fixed_at_alarm_despite_weather_change(room):
    room['weather'] = 'Nebel'
    ls, gf, inc = leitstelle_mit_gf(room)
    expected = engine.eta(room, room['vehicles']['LZ2-LF20-1'], inc['pos'])
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    v = room['vehicles']['LZ2-LF20-1']
    until = v['phase_until']
    assert until == pytest.approx(NOW + expected)
    room['weather'] = 'Sonnig'  # schneller – darf die laufende Fahrt nicht verkürzen
    engine.update(room, NOW + (until - NOW) * .7)
    assert v['phase'] == 'anfahrt'
    engine.update(room, until)
    assert v['phase'] == 'vorort'


def test_return_trip_uses_fixed_duration(room):
    room['weather'] = 'Regen'
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    v = room['vehicles']['LZ2-LF20-1']
    arrival = v['phase_until']
    engine.update(room, arrival)
    duration = engine.plan_trip(room, v, inc['pos'], v['base'])[1][-1]
    act(room, ls, 1, 'close', now=arrival, incident=inc['id'])
    act(room, gf, 2, 'return_home', now=arrival)
    assert (v['phase'], v['phase_at'], v['phase_until']) == ('rueckfahrt', arrival, pytest.approx(arrival + duration))
    assert v['phase_from'] == inc['pos'] and v['phase_to'] == list(v['base'])
    assert v['phase_route'][0] == inc['pos'] and v['phase_route'][-1] == list(v['base'])
    room['weather'] = 'Nebel'
    engine.update(room, arrival + duration)
    assert v['phase'] == 'wache'
    assert 'phase_route' not in v


def test_return_trip_takes_as_long_as_approach(room):
    """Lars: „Ich bin viel zu schnell wieder an einer Wache.“ Früher dauerte jede Rückfahrt vom
    Einsatzort pauschal travel_time, egal wie weit. Jetzt: gleiche Strecke, gleiche Fahrzeit
    (nur ohne die Ausrückzeit der Anfahrt)."""
    ls, gf, inc = leitstelle_mit_gf(room, vehicle='LZ1-LF20-1')
    act(room, ls, 1, 'incident', title='F1 · Kleinbrand', address='Werkstraße 3')
    far = room['incidents'][-1]
    act(room, ls, 1, 'dispatch', incident=far['id'], vehicle='LZ1-LF20-1')
    v = room['vehicles']['LZ1-LF20-1']
    approach = v['phase_until'] - v['phase_at']
    forward = strassen.length(v['phase_route'])
    engine.update(room, v['phase_until'])
    assert v['phase'] == 'vorort'
    act(room, ls, 1, 'close', now=v['phase_until'] + 30, incident=far['id'])
    act(room, gf, 2, 'return_home', now=v['phase_until'] + 30)
    assert v['phase'] == 'rueckfahrt'
    assert strassen.length(v['phase_route']) == pytest.approx(forward)
    back = approach - engine.departure_time(v)
    assert v['phase_until'] - v['phase_at'] == pytest.approx(back)
    assert approach > 15  # weit über die Karte
    engine.update(room, v['phase_at'] + back * .9)
    assert v['phase'] == 'rueckfahrt'  # nicht vorzeitig zurück
    engine.update(room, v['phase_at'] + back)
    assert v['phase'] == 'wache'


def test_vehicle_position_follows_route(room):
    room['weather'] = 'Nebel'
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'incident', title='F1 · Kleinbrand', address='Werkstraße 3')
    far = room['incidents'][-1]
    act(room, ls, 1, 'dispatch', incident=far['id'], vehicle='LZ2-LF20-1')
    v = room['vehicles']['LZ2-LF20-1']
    route, times, span = v['phase_route'], v['phase_times'], v['phase_until'] - NOW
    assert route[0] == list(v['base']) and route[-1] == far['pos']
    assert len(route) > 5  # nicht mehr die Luftlinie
    assert len(times) == len(route) and times[-1] == pytest.approx(span)
    assert engine.vehicle_position(v, NOW + engine.departure_time(v)) == list(v['base'])  # Ausrückzeit
    for share in (.25, .5, .75, .9):
        pos = engine.vehicle_position(v, NOW + span * share)
        assert pos == pytest.approx(strassen.at_time(route, times, span * share)[0])
        assert on_streets(pos) < 1e-3, share
    assert engine.vehicle_position(v, NOW + span + 5) == pytest.approx(far['pos'])


def test_snapshot_contains_server_time(room):
    pid = join(room, 1, 'Anna')
    assert act(room, pid, 1, 'state', now=NOW + 5)['state']['server_time'] == NOW + 5


def test_snapshot_contains_route(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    vehicles = {v['id']: v for v in engine.snapshot(room, NOW)['vehicles']}
    assert vehicles['LZ2-LF20-1']['phase_route'] == room['vehicles']['LZ2-LF20-1']['phase_route']


def test_closing_during_approach_returns_from_current_position(room):
    """Weiterer Fund: Abbruch während der Anfahrt ließ das Fahrzeug zum Einsatzort springen."""
    ls, gf, inc = leitstelle_mit_gf(room)  # Sonnig
    act(room, ls, 1, 'incident', title='F1 · Kleinbrand', address='Werkstraße 3')
    far = room['incidents'][-1]
    act(room, ls, 1, 'dispatch', incident=far['id'], vehicle='LZ2-LF20-1')
    v = room['vehicles']['LZ2-LF20-1']
    route, times, full = v['phase_route'], v['phase_times'], v['phase_until'] - NOW
    elapsed = full * .4
    abort = NOW + elapsed
    here = engine.vehicle_position(v, abort)
    act(room, ls, 1, 'close', now=abort, incident=far['id'])
    assert v['phase'] == 'rueckfahrt'
    assert v['phase_from'] == pytest.approx(here)
    assert v['phase_to'] == list(v['base'])
    # Zurück dauert so lange, wie das Fahrzeug schon gefahren ist (ohne die Ausrückzeit).
    back = elapsed - engine.departure_time(v)
    assert v['phase_until'] == pytest.approx(abort + back)
    # Zurück auf demselben Weg: die Rückroute ist der gefahrene Teil der Anfahrt, rückwärts.
    walked = strassen.at_time(route, times, elapsed)[1]
    assert v['phase_route'] == [pytest.approx(p) for p in walked[::-1]]
    for share in (.2, .5, .8):
        pos = engine.vehicle_position(v, abort + back * share)
        assert pos == pytest.approx(strassen.at_time(route, times, elapsed - back * share)[0], abs=1e-3)
    engine.update(room, v['phase_until'])
    # Zurück auf der Wache; Status 2 gibt der GF selbst.
    assert v['phase'] == 'wache' and v['incident'] is None


def test_vehicle_without_route_moves_linearly(room):
    """Fahrten aus Räumen von vor dem Straßennetz haben keine phase_route und laufen weiter gerade."""
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    v = room['vehicles']['LZ2-LF20-1']
    del v['phase_route'], v['phase_times']
    v['phase_until'] = NOW + 12
    base, target = v['base'], inc['pos']
    half = engine.vehicle_position(v, NOW + 6)
    assert half == pytest.approx([(base[0] + target[0]) / 2, (base[1] + target[1]) / 2])
    act(room, ls, 1, 'close', now=NOW + 6, incident=inc['id'])
    assert v['phase_route'] == [pytest.approx(half), list(base)]
    assert v['phase_until'] == pytest.approx(NOW + 12)  # halber Weg zurück = halbe Fahrzeit (12 s Sonnig)


# ------------------------------------------------------------ Bug 2: offene Einsätze bleiben sichtbar

def close_many(r, ls, count, now=NOW):
    for n in range(count):
        act(r, ls, 1, 'incident', now=now, title=f'F1 · Nr. {n}', address='Marktplatz')
        act(r, ls, 1, 'close', now=now, incident=r['incidents'][-1]['id'])


def test_old_open_incident_stays_in_snapshot(room):
    ls, gf, old = leitstelle_mit_gf(room)
    close_many(room, ls, 45)
    incidents = engine.snapshot(room, NOW)['incidents']
    assert old['id'] in [i['id'] for i in incidents]
    assert sum(i['closed'] for i in incidents) == engine.SNAPSHOT_CLOSED


def test_closed_incidents_are_limited_in_memory(room):
    ls, gf, old = leitstelle_mit_gf(room)
    close_many(room, ls, engine.KEEP_CLOSED + 10)
    closed = [i for i in room['incidents'] if i['closed']]
    assert len(closed) == engine.KEEP_CLOSED
    assert closed[-1]['title'] == f'B 1 · Nr. {engine.KEEP_CLOSED + 9}'  # F1 heißt nach der AAO B 1
    assert old in room['incidents']


# ------------------------------------------------------------ Bug 3: doppeltes Beenden

def test_closing_twice_is_refused(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    act(room, ls, 1, 'close', now=NOW + 5, incident=inc['id'])
    v = room['vehicles']['LZ2-LF20-1']
    radio = len(room['radio'])
    with pytest.raises(ValueError, match='bereits abgeschlossen'):
        act(room, ls, 1, 'close', now=NOW + 8, incident=inc['id'])
    assert v['phase_at'] == NOW + 5
    assert len(room['radio']) == radio


# ------------------------------------------------------------ Bug 4: kein doppelter Abschnittseintrag

def test_realarm_does_not_duplicate_main_section(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    act(room, ls, 1, 'section_add', incident=inc['id'], section='Brandbekämpfung')
    act(room, ls, 1, 'section_assign', incident=inc['id'], vehicle='LZ2-LF20-1', section='Brandbekämpfung')
    v = room['vehicles']['LZ2-LF20-1']
    # Fahrzeug wird z. B. nach einer Rückfahrt erneut zum selben (noch offenen) Einsatz alarmiert.
    v.update(phase='wache', status=2, incident=None)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    entries = [name for name, s in inc['sections'].items() for vid in s['vehicles'] if vid == 'LZ2-LF20-1']
    assert entries == ['Brandbekämpfung']


def test_ai_dispatch_does_not_duplicate_main_section(room):
    inc = engine.new_incident('F1', 'Marktplatz', [.41, .65], 'KI-Leitstelle', NOW)
    room['incidents'].append(inc)
    v = room['vehicles']['LZ5-LF20-1']
    engine.ai_dispatch(room, inc, v, NOW)
    v.update(phase='wache', status=2, incident=None)
    engine.ai_dispatch(room, inc, v, NOW + 1)
    assert inc['sections']['Hauptabschnitt']['vehicles'] == ['LZ5-LF20-1']


# ------------------------------------------------------------ Bug 5: verwaiste Fahrzeuge vor Ort

def test_unattended_vehicle_starts_work_in_multiplayer(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    engine.update(room, NOW + 12)
    assert room['vehicles']['LZ2-LF20-1']['phase'] == 'vorort'
    # Ben verliert die Verbindung, Anna bleibt online; ein dritter Spieler hält den Mehrspielermodus.
    third = join(room, 3, 'Carla', now=NOW + 12)
    keep_online(room, ls, third, now=NOW + 40)
    engine.clean_offline(room, NOW + 43)
    assert gf not in room['players'] and not engine.ai_mode(room)
    assert room['vehicles']['LZ2-LF20-1']['owner'] is None
    engine.update(room, NOW + 43 + engine.UNATTENDED_DELAY - 1)
    assert not inc['working']
    engine.update(room, NOW + 43 + engine.UNATTENDED_DELAY)
    assert inc['working']
    assert room['radio'][-1]['message'].startswith('KI übernimmt Florian Westbummeln 2 LF 20-1')


def test_unattended_vehicle_finishes_incident(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    engine.update(room, NOW + 12)
    room['vehicles']['LZ2-LF20-1']['owner'] = None
    room['vehicles']['LZ2-LF20-1']['unattended_since'] = NOW + 12
    engine.update(room, NOW + 32)
    engine.update(room, NOW + 200)
    assert inc['closed']


def test_owned_vehicle_on_site_waits_for_its_player(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    engine.update(room, NOW + 12)
    engine.update(room, NOW + 100)
    assert not inc['working']


def test_ai_mode_still_starts_work_immediately(room):
    join(room, 1, 'Anna')
    engine.update(room, NOW)
    inc = room['incidents'][0]
    # Der KI-Einsatzort ist zufällig, die Fahrzeit hängt von der Strecke ab: bis zur Ankunft vorspulen.
    arrival = max(room['vehicles'][vid]['phase_until'] for vid in inc['assigned'])
    engine.update(room, arrival)
    assert inc['working']


# ------------------------------------------------------------ Bug 6: Abschnitte abgeschlossener Einsätze

def test_closed_incident_releases_section_vehicles(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    act(room, ls, 1, 'close', incident=inc['id'])
    assert all(not s['vehicles'] for s in inc['sections'].values())
    shown = next(i for i in engine.snapshot(room, NOW)['incidents'] if i['id'] == inc['id'])
    assert 'sections' not in shown


def test_auto_finished_incident_releases_section_vehicles(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    engine.update(room, NOW + 12)
    act(room, gf, 2, 'status', now=NOW + 12, status=4)
    act(room, gf, 2, 'work', now=NOW + 12, incident=inc['id'])
    keep_online(room, ls, gf, now=NOW + 300)
    engine.update(room, NOW + 300)  # Gebäudebrand mit einem Fahrzeug dauert gut 100 s
    assert inc['closed']
    assert all(not s['vehicles'] for s in inc['sections'].values())


# ------------------------------------------------------------ Mehrere Fahrzeuge pro Einsatz

def test_leitstelle_alarmiert_mehrere_spielerfahrzeuge(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    carla = join(room, 3, 'Carla')
    act(room, carla, 3, 'claim', vehicle='LZ5-LF20-1')
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ5-LF20-1')
    assert inc['assigned'] == ['LZ2-LF20-1', 'LZ5-LF20-1']
    assert all(room['vehicles'][vid]['phase'] == 'anfahrt' for vid in inc['assigned'])


def test_leitstelle_allein_alarmiert_mehrere_unbesetzte_fahrzeuge(room):
    ls = join(room, 1, 'Anna')
    act(room, ls, 1, 'take_ls')
    act(room, ls, 1, 'incident', title='F3 · Großbrand', address='Hauptstraße 5')
    inc = room['incidents'][-1]
    for vid in ('LZ5-LF20-1', 'LZ1-LF20-1', 'LZ2-HLF20-1'):
        act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle=vid)
    assert inc['assigned'] == ['LZ5-LF20-1', 'LZ1-LF20-1', 'LZ2-HLF20-1']
    assert inc['sections']['Hauptabschnitt']['vehicles'] == inc['assigned']



@pytest.mark.parametrize('title, need', [
    ('F1 · Kleinbrand', 1), ('F2 · Wohnungsbrand', 6), ('F2 · Gebäudebrand', 6), ('B3 · Großbrand', 6),
    ('TH 2 · Person eingeklemmt', 7), ('VU · Verkehrsunfall', 4), ('F2 · Fahrzeugbrand', 3),
    ('BMA · Brandmeldeanlage', 1), ('Wasserschaden', 1), ('TH · P Tür (Person hinter Tür)', 2),
    ('RD · Notfall mit Notarzt', 2), ('RD · Sturzverletzung', 1),
    ('F2 · Gebäudebrand MiG (Menschenleben in Gefahr)', 8), ('Gebäude MiG', 8), ('VU mit Patient', 4),
    ('VU · ohne Patient', 1), ('TH1 · Verkehrsunfall', 4),
])
def test_fahrzeugbedarf_aus_stichwort(title, need):
    assert engine.needed_vehicles({'title': title}) == need


def test_unbesetzt_bei_kleinem_einsatz_im_mehrspielerbetrieb_gesperrt(room):
    ls, gf = join(room, 1, 'Anna'), join(room, 2, 'Ben')
    act(room, ls, 1, 'take_ls')
    act(room, gf, 2, 'claim', vehicle='LZ2-LF20-1')
    act(room, ls, 1, 'incident', title='F1 · Kleinbrand', address='Hauptstraße 5')
    inc = room['incidents'][-1]
    with pytest.raises(ValueError, match='erst freie Spielerfahrzeuge'):
        act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ5-LF20-1')
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    with pytest.raises(ValueError, match=r'Bedarf gedeckt \(1 Fahrzeug laut Stichwort\)'):
        act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ5-LF20-1')
    assert inc['assigned'] == ['LZ2-LF20-1']


def test_groesserer_einsatz_bekommt_unbesetzte_fahrzeuge_mit_ki_besatzung(room):
    ls, gf, inc = leitstelle_mit_gf(room, title='TH · P Tür (Person hinter Tür)')  # Bedarf 2 (LF + RTW)
    snap = next(i for i in engine.snapshot(room, NOW)['incidents'] if i['id'] == inc['id'])
    assert snap['need'] == 2 and snap['ai_crew_block'] == 'erst freie Spielerfahrzeuge alarmieren'
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    assert engine.ai_crew_block(room, inc) == ''
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ5-LF20-1')
    assert inc['assigned'] == ['LZ2-LF20-1', 'LZ5-LF20-1']
    assert room['vehicles']['LZ5-LF20-1']['owner'] is None
    with pytest.raises(ValueError, match='Bedarf gedeckt'):
        act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ1-LF20-1')
    # Die KI-Besatzung beginnt vor Ort nach der Wartezeit selbst mit den Maßnahmen.
    engine.update(room, NOW + 20)
    keep_online(room, ls, gf, now=NOW + 20)
    engine.update(room, NOW + 20 + engine.UNATTENDED_DELAY)
    assert inc['working']


def test_zurueckfahrendes_fahrzeug_zaehlt_nicht_zum_bedarf(room):
    ls, gf, inc = leitstelle_mit_gf(room, title='TH · P Tür (Person hinter Tür)')  # Bedarf 2
    carla = join(room, 3, 'Carla')
    act(room, carla, 3, 'claim', vehicle='LZ3-HLF20-1')
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-LF20-1')
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ3-HLF20-1')
    assert engine.ai_crew_block(room, inc).startswith('Bedarf gedeckt')
    room['vehicles']['LZ3-HLF20-1'].update(phase='rueckfahrt')
    assert engine.ai_crew_block(room, inc) == ''


# ------------------------------------------------------------ KI-Leitstelle bei unbesetzter Leitstelle

def zwei_gf_ohne_leitstelle(r):
    anna, ben = join(r, 1, 'Anna'), join(r, 2, 'Ben')
    act(r, anna, 1, 'claim', vehicle='LZ5-LF20-1')
    act(r, ben, 2, 'claim', vehicle='LZ6-TSF-1')
    return anna, ben


def test_ki_leitstelle_laeuft_mit_mehreren_spielern_ohne_leitstelle(room, monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('F1 · Kleinbrand', 1)])
    zwei_gf_ohne_leitstelle(room)
    assert engine.ai_dispatcher(room) and engine.snapshot(room, NOW)['ai_dispatcher']
    engine.update(room, NOW)
    inc = room['incidents'][0]
    assert inc['creator'] == 'KI-Leitstelle'
    # Nur Spielerfahrzeuge, und zwar das mit der kürzesten Fahrzeit zum Einsatzort.
    nearest = min(('LZ5-LF20-1', 'LZ6-TSF-1'), key=lambda vid: engine.eta(room, room['vehicles'][vid], inc['pos']))
    assert inc['assigned'] == [nearest]


def test_ki_leitstelle_verteilt_einsaetze_auf_freie_spielerfahrzeuge(room, monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('F1 · Kleinbrand', 1)])
    zwei_gf_ohne_leitstelle(room)
    engine.update(room, NOW)
    engine.update(room, NOW + 250)
    first, second = room['incidents']
    assert {*first['assigned'], *second['assigned']} == {'LZ5-LF20-1', 'LZ6-TSF-1'}


def test_ki_leitstelle_alarmiert_im_mehrspielerbetrieb_keine_unbesetzten_loeschfahrzeuge(room, monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('F1 · Kleinbrand', 1)])
    join(room, 1, 'Anna')
    join(room, 2, 'Ben')
    engine.update(room, NOW)
    assert room['incidents'][0]['creator'] == 'KI-Leitstelle'
    assert room['incidents'][0]['assigned'] == []


def test_ki_leitstelle_schickt_rettungsdienst_auch_im_mehrspielerbetrieb(room, monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('RD · Sturzverletzung', 1)])
    join(room, 1, 'Anna')
    join(room, 2, 'Ben')
    engine.update(room, NOW)
    inc = room['incidents'][0]
    assert [room['vehicles'][vid]['kind'] for vid in inc['assigned']] == ['RTW']


def test_ki_leitstelle_pausiert_bei_besetzter_leitstelle(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    assert not engine.ai_dispatcher(room)
    engine.update(room, NOW + 100)
    assert room['incidents'] == [inc] and inc['assigned'] == []


def test_ki_leitstelle_springt_ein_wenn_leitstelle_frei_wird(room):
    ls, gf, inc = leitstelle_mit_gf(room)
    act(room, ls, 1, 'leave_ls')
    engine.update(room, NOW)
    assert inc['assigned'] == ['LZ2-LF20-1']


# ------------------------------------------------------------ KI-Einsatzrate

def gf_raum(n, seed=1, leitstelle=False):
    """Raum mit n GF auf eigenen Fahrzeugen (je zwei an den sechs Wachen der alten Flotte, siehe ALT_IDS);
    optional eine Leitstelle."""
    r = engine.new_room('WB', seed=seed)
    r['weather_mode'] = 'manual'
    vehicles = [engine.ALT_IDS[f'WB-{unit}-{kind}'] for kind in ('HLF20', 'LF20') for unit in range(1, 7)]
    gfs = []
    for i in range(n):
        pid = join(r, i, f'GF{i}')
        act(r, pid, i, 'claim', vehicle=vehicles[i])
        gfs.append((pid, i, vehicles[i]))
    if leitstelle:
        ls = join(r, 99, 'Leitstelle')
        act(r, ls, 99, 'take_ls')
    return r, gfs


def gf_waehlt_massnahmen(r, pid, account, inc, now):
    """Menschlicher GF bei Katalog-Einsätzen (F1): startet, was gerade geht, in der Musterreihenfolge."""
    for key in ('erkunden', 'wasser', 'angriff', 'angriff', 'nachloeschen'):
        try:
            act(r, pid, account, 'massnahme', now=now, incident=inc['id'], key=key)
        except ValueError:
            pass


# (Phase, alarmiert/im Einsatz) -> Status, den ein GF dann gibt
STATUS_WUNSCH = {('wache', True): 3, ('vorort', True): 4, ('rueckfahrt', True): 1,
                 ('rueckfahrt', False): 1, ('wache', False): 2}


def spielen(r, gfs, seconds, arbeiten=True):
    """Sekundenweise vorspulen. Die GF geben ihre Status selbst (3 nach Alarm, 4 vor Ort, 1 auf der
    Rückfahrt, 2 auf der Wache) und starten, wenn arbeiten, die Maßnahmen, sobald sie vor Ort sind."""
    open_max = 0
    for t in range(seconds):
        now = NOW + t
        keep_online(r, *r['players'], now=now)
        engine.update(r, now)
        for pid, account, vid in gfs:
            v = r['vehicles'][vid]
            # Frei an der Einsatzstelle (Maßnahmen fertig): Status 1 heißt „zurück zur Wache“.
            wanted = 1 if engine.released(r, v) else STATUS_WUNSCH.get((v['phase'], bool(v['incident'])))
            if wanted and v['status'] != wanted and not (wanted == 2 and v['status'] == 6):
                act(r, pid, account, 'status', now=now, status=wanted)
            inc = next((i for i in r['incidents'] if i['id'] == v['incident']), None)
            if arbeiten and inc and not inc['closed'] and v['phase'] == 'vorort' and 'mn' in inc:
                gf_waehlt_massnahmen(r, pid, account, inc, now)
            elif arbeiten and inc and not inc['closed'] and not inc['working'] and v['phase'] == 'vorort':
                act(r, pid, account, 'work', now=now, incident=inc['id'])
        open_max = max(open_max, sum(not i['closed'] for i in r['incidents']))
    return open_max


def ki_einsaetze(r):
    return [i for i in r['incidents'] if i['creator'] == 'KI-Leitstelle']


def test_ki_einsatzrate_steigt_mit_mehr_spielern():
    counts = {}
    for n in (1, 3, 6):
        runs = []
        for seed in (1, 2, 3):
            r, gfs = gf_raum(n, seed=seed)
            spielen(r, gfs, 600)
            runs.append(r['ai_seq'])
        counts[n] = sum(runs) / len(runs)
    # Allein fahren auch KI-Besatzungen, darum liegen 1 und 3 Spieler etwa gleichauf (mit Fahrzeiten nach
    # Entfernung sind die 3 GF der Wachen 1–3 zu Einsätzen im Osten länger unterwegs). Mit 6 deutlich mehr.
    assert counts[3] >= counts[1] * .8
    assert counts[6] > counts[3] * 1.3


def test_ki_abstand_wird_kuerzer_je_mehr_gf_frei_sind():
    r, gfs = gf_raum(0)
    r['ai_gap'] = 40
    assert engine.ai_incident_gap(r) == 40
    r, gfs = gf_raum(3)
    r['ai_gap'] = 40
    assert engine.ai_incident_gap(r) == 16  # 40 / (1 + 3/2)
    r['vehicles'][gfs[0][2]]['phase'] = 'anfahrt'  # unterwegs = nicht frei
    assert engine.ai_incident_gap(r) == 20


def test_ki_obergrenze_offener_einsaetze_haengt_von_spielern_ab():
    # mehrere kleine Einsätze gleichzeitig: Spielerfahrzeuge + 1
    assert engine.ai_open_limit(gf_raum(0)[0]) == 2  # allein ohne Fahrzeug: höchstens 2
    assert engine.ai_open_limit(gf_raum(1)[0]) == 2
    assert engine.ai_open_limit(gf_raum(3)[0]) == 4
    assert engine.ai_open_limit(gf_raum(12)[0]) == 8


def test_ki_obergrenze_greift_auch_wenn_niemand_arbeitet():
    # Die GF fahren hin, starten aber nie Maßnahmen: Einsätze bleiben offen, die KI legt nicht endlos nach.
    r, gfs = gf_raum(3)
    assert spielen(r, gfs, 1800, arbeiten=False) == engine.ai_open_limit(r) == 4
    assert sum(not i['assigned'] for i in r['incidents']) <= engine.AI_MAX_WAITING


def test_ki_obergrenze_ist_einstellbar(monkeypatch):
    monkeypatch.setattr(engine, 'AI_MAX_OPEN', 3)
    r, gfs = gf_raum(6)
    assert spielen(r, gfs, 600, arbeiten=False) == 3


def test_keine_ki_einsaetze_bei_menschlicher_leitstelle():
    r, gfs = gf_raum(6, leitstelle=True)
    spielen(r, gfs, 900)
    assert ki_einsaetze(r) == [] and r['ai_seq'] == 0


def test_ki_zufall_ist_mit_seed_reproduzierbar():
    def verlauf(seed):
        r, gfs = gf_raum(3, seed=seed)
        spielen(r, gfs, 600)
        return [(i['title'], i['address']) for i in ki_einsaetze(r)]
    assert verlauf(7) == verlauf(7)
    assert verlauf(7) != verlauf(8)


def vorspulen(r, seconds, step=1):
    for t in range(0, seconds + 1, step):
        keep_online(r, *r['players'], now=NOW + t)
        engine.update(r, NOW + t)


def test_ki_alarmiert_passende_fahrzeugzahl(monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('F2 · Fahrzeugbrand', 1)])
    r, gfs = gf_raum(3)
    engine.update(r, NOW)
    inc = r['incidents'][0]
    assert len(inc['assigned']) == 1  # nacheinander: erst eines …
    vorspulen(r, 2 * engine.AI_DISPATCH_STEP)
    assert engine.needed_vehicles(inc) == 3 and len(inc['assigned']) == 3  # … dann bis zum Bedarf
    assert all(vid in {g[2] for g in gfs} for vid in inc['assigned'])


def test_ki_gebaeudebrand_allein_im_raum_mit_dlk_und_rtw(monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('F2 · Gebäudebrand', 1)])
    monkeypatch.setattr(engine, 'AI_INCIDENT_MIN_GAP', 10_000)
    monkeypatch.setattr(engine, 'AI_INCIDENT_MAX_GAP', 10_000)
    r, gfs = gf_raum(1)
    vorspulen(r, 6 * engine.AI_DISPATCH_STEP, step=engine.AI_DISPATCH_STEP)
    inc = r['incidents'][0]
    kinds = [engine.rolle(r['vehicles'][vid]) for vid in inc['assigned']]
    assert kinds == ['fw', 'fw', 'fw', 'fw', 'dlk', 'rtw']
    assert inc['assigned'][0] == gfs[0][2]  # zuerst das Spielerfahrzeug


def test_ki_rd_einsatz_nur_rettungsdienst(monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('RD · Notfall mit Notarzt', 1)])
    r, gfs = gf_raum(2)
    vorspulen(r, engine.AI_DISPATCH_STEP)
    inc = r['incidents'][0]
    assert [r['vehicles'][vid]['kind'] for vid in inc['assigned']] == ['RTW', 'NEF']


def test_ki_vu_p_klemmt_mit_zwei_rtw_und_nef(monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('VU · P-Klemmt (Person eingeklemmt)', 1)])
    monkeypatch.setattr(engine, 'AI_INCIDENT_MIN_GAP', 10_000)
    monkeypatch.setattr(engine, 'AI_INCIDENT_MAX_GAP', 10_000)
    r, gfs = gf_raum(1)
    vorspulen(r, 8 * engine.AI_DISPATCH_STEP, step=engine.AI_DISPATCH_STEP)
    inc = r['incidents'][0]
    kinds = sorted(engine.rolle(r['vehicles'][vid]) for vid in inc['assigned'])
    assert kinds == ['fw', 'fw', 'fw', 'fw', 'nef', 'rtw', 'rtw']


def test_drehleiter_beschleunigt_brandbekaempfung(room):
    inc = engine.new_incident('F2 · Gebäudebrand', 'Hauptstraße', [.39, .53], 'Test', NOW)
    room['incidents'].append(inc)
    inc['working'] = True
    lf = room['vehicles']['LZ2-LF20-1']
    lf.update(incident=inc['id'], phase='vorort')
    inc['assigned'] = [lf['id']]
    engine._progress_incident(room, inc, NOW + 10)
    ohne = inc['progress']
    dlk = room['vehicles']['LZ1-DLK2312-1']
    dlk.update(incident=inc['id'], phase='vorort')
    inc.update(assigned=[lf['id'], dlk['id']], progress=0, updated=NOW)
    engine._progress_incident(room, inc, NOW + 10)
    two_without_bonus = min(3.5, 1.2 + 2 * .55) * engine.einsaetze.dauer(inc) * 10
    assert inc['progress'] == pytest.approx(two_without_bonus * engine.DLK_BONUS) and inc['progress'] > ohne


def test_kleine_einsaetze_sind_schneller_fertig(room):
    klein = engine.new_incident('TH · Ölspur', 'Hauptstraße', [.39, .53], 'Test', NOW)
    gross = engine.new_incident('F2 · Gebäudebrand', 'Marktplatz', [.41, .65], 'Test', NOW)
    for inc, vid in ((klein, 'LZ1-LF20-1'), (gross, 'LZ2-LF20-1')):
        room['incidents'].append(inc)
        room['vehicles'][vid].update(incident=inc['id'], phase='vorort')
        inc.update(assigned=[vid], working=True)
        engine._progress_incident(room, inc, NOW + 10)
    assert klein['progress'] > 3 * gross['progress']


def test_ki_legt_nie_zwei_einsaetze_am_selben_ort_an():
    r, gfs = gf_raum(6)
    spielen(r, gfs, 900, arbeiten=False)
    offen = [tuple(i['pos']) for i in r['incidents'] if not i['closed']]
    assert len(offen) == len(set(offen)) and len(offen) >= 3


def test_ki_alarmiert_erst_jeden_einsatz_dann_nach(monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('F3 · Dachstuhlbrand', 1)])
    r, gfs = gf_raum(2)
    vorspulen(r, 8 * engine.AI_DISPATCH_STEP, step=engine.AI_DISPATCH_STEP)
    first = r['incidents'][0]
    # Nur zwei GF-Löschfahrzeuge da; DLK und RTW fahren im Mehrspielerbetrieb mit KI-Besatzung.
    assert sorted(engine.rolle(r['vehicles'][vid]) for vid in first['assigned']) == ['dlk', 'fw', 'fw', 'rtw']
    keep_online(r, *r['players'], now=NOW + 300)
    engine.update(r, NOW + 300)  # weitere Einsätze: kein Löschfahrzeug frei, sie warten
    assert len(r['incidents']) >= 2 and all(i['assigned'] == [] for i in r['incidents'][1:])


def test_ki_alarmiert_nicht_mehr_nach_ab_halber_arbeit(monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('F2 · Wohnungsbrand', 1)])
    r, gfs = gf_raum(1)
    engine.update(r, NOW)
    inc = r['incidents'][0]
    inc['progress'] = engine.AI_REINFORCE_BELOW
    pid = join(r, 5, 'Neu')
    act(r, pid, 5, 'claim', vehicle='LZ1-LF20-1')
    engine.update(r, NOW + 1)
    assert inc['assigned'] == [gfs[0][2]]


def test_ki_einsaetze_haben_verschiedene_stichworte():
    r, gfs = gf_raum(6)
    spielen(r, gfs, 1800)
    assert len({i['title'] for i in ki_einsaetze(r)}) >= 6


def test_ki_settings_werden_an_die_spiellogik_uebergeben():
    from django.conf import settings as django_settings
    assert all(getattr(engine, name) == getattr(django_settings, name) for name in engine.AI_SETTINGS)


@pytest.mark.parametrize('title, kind', [
    ('F2 · Wohnungsbrand', 'gebaeude'), ('F2 Wohnungsbrand MiG', 'gebaeude_mig'), ('Gebäude MiG', 'gebaeude_mig'),
    ('Wohnungsbrand, Person in Gefahr', 'gebaeude_mig'), ('TH1 · Verkehrsunfall', 'vu'), ('VU mit', 'vu'),
    ('VU ohne', 'vu_ohne'), ('Verkehrsunfall ohne Verletzte', 'vu_ohne'), ('VU P', 'vu_p'),
])
def test_stichwoerter_gebaeude_mig_und_vu_mit_ohne(title, kind):
    assert engine.einsaetze.einordnen(title) == kind
