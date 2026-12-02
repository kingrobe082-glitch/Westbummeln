"""Spiellogik ohne Django: gleiche Abläufe und Meldungen wie im alten server.py."""
import pytest

from game import engine, strassen

NOW = 1_000_000.0


@pytest.fixture
def room():
    r = engine.new_room('WB')
    r['weather_mode'] = 'manual'  # kein Wetterwechsel, damit Fahrzeiten fest 12 s sind
    return r


def join(r, account, name, now=NOW):
    return engine.handle(r, {'action': 'join'}, account, name, False, now)['id']


def act(r, pid, account, action, now=NOW, developer=False, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', developer, now)


def test_fleet_has_82_vehicles_on_station(room):
    # 78 Feuerwehrfahrzeuge (game/flotte.py), dazu der Rettungsdienst mit 3 RTW und 1 NEF
    assert len(room['vehicles']) == 82
    assert room['vehicles']['LZ5-LF20Wald-1']['call'] == 'Florian Westbummeln 5 LF 20-1'
    assert room['vehicles']['LZ1-DLK2312-1']['call'] == 'Florian Westbummeln 1 DLK-1'
    assert [v['kind'] for v in room['vehicles'].values() if v['org'] == 'rd'] == ['RTW', 'RTW', 'RTW', 'NEF']
    assert all(v['phase'] == 'wache' and v['status'] == 2 for v in room['vehicles'].values())


def test_join_makes_first_player_admin(room):
    pid = join(room, 1, 'Anna')
    assert room['admin'] == pid
    assert room['radio'][-1]['message'] == 'Anna ist beigetreten.'
    assert room['rev'] == 1


def test_foreign_player_id_is_rejected(room):
    pid = join(room, 1, 'Anna')
    with pytest.raises(ValueError, match='Sitzung abgelaufen – bitte neu beitreten'):
        act(room, pid, 2, 'state')


def test_full_mission_flow(room):
    ls = join(room, 1, 'Anna')
    gf = join(room, 2, 'Ben')
    act(room, ls, 1, 'take_ls')
    assert room['dispatcher'] == ls
    with pytest.raises(ValueError, match='Leitstelle ist bereits besetzt'):
        act(room, gf, 2, 'take_ls')
    act(room, gf, 2, 'claim', vehicle='LZ2-MLF-2')
    act(room, ls, 1, 'incident', title='F2 · Wohnungsbrand', address='Hauptstraße 5')
    inc = room['incidents'][-1]
    assert inc['pos'] == [.39, .53]
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ2-MLF-2')
    vehicle = room['vehicles']['LZ2-MLF-2']
    # Spielerfahrzeug: alarmiert, rückt aber erst mit Status 3 aus.
    assert (vehicle['phase'], vehicle['status'], vehicle['incident']) == ('wache', 2, inc['id'])
    engine.update(room, NOW + 5)
    assert vehicle['phase'] == 'wache'
    act(room, gf, 2, 'status', now=NOW + 5, status=3)
    assert (vehicle['phase'], vehicle['status']) == ('anfahrt', 3)

    arrival = vehicle['phase_until']
    engine.update(room, arrival)
    assert (vehicle['phase'], vehicle['status']) == ('vorort', 3)
    with pytest.raises(ValueError, match='Zuerst Status 4'):
        act(room, gf, 2, 'work', now=arrival, incident=inc['id'])
    act(room, gf, 2, 'status', now=arrival, status=4)
    act(room, gf, 2, 'work', now=arrival, incident=inc['id'])
    engine.update(room, arrival + 300)
    assert inc['closed'] and inc['progress'] == 100
    assert vehicle['phase'] == 'vorort' and engine.released(room, vehicle)  # wartet auf den GF
    act(room, gf, 2, 'return_home', now=arrival + 300)
    assert (vehicle['phase'], vehicle['status']) == ('rueckfahrt', 1)
    engine.update(room, arrival + 400)
    assert (vehicle['phase'], vehicle['status'], vehicle['incident']) == ('wache', 1, None)
    act(room, gf, 2, 'status', now=arrival + 400, status=2)
    assert vehicle['status'] == 2


def test_take_ls_twice_does_not_change_revision(room):
    ls = join(room, 1, 'Anna')
    act(room, ls, 1, 'take_ls')
    rev = room['rev']
    act(room, ls, 1, 'take_ls')
    assert room['rev'] == rev


def test_developer_can_replace_dispatcher(room):
    ls = join(room, 1, 'Anna')
    dev = join(room, 2, 'Dev')
    act(room, ls, 1, 'take_ls')
    act(room, dev, 2, 'take_ls', developer=True, replace_dispatcher=ls)
    assert room['dispatcher'] == dev
    assert room['players'][ls]['role'] == 'none'


def test_incident_at_station_is_refused(room):
    ls = join(room, 1, 'Anna')
    act(room, ls, 1, 'take_ls')
    with pytest.raises(ValueError, match='Straße nicht bekannt'):
        act(room, ls, 1, 'incident', title='F1', address='Mondweg')


def test_only_dispatcher_creates_incidents(room):
    pid = join(room, 1, 'Anna')
    with pytest.raises(ValueError, match='Nur die besetzte Leitstelle'):
        act(room, pid, 1, 'incident', title='F1', address='Marktplatz')


def test_radio_rate_limit(room):
    pid = join(room, 1, 'Anna')
    for _ in range(5):
        act(room, pid, 1, 'radio', message='Hallo')
    with pytest.raises(ValueError, match='Bitte warte kurz'):
        act(room, pid, 1, 'radio', message='Hallo')
    act(room, pid, 1, 'radio', now=NOW + 11, message='Wieder da')
    assert room['radio'][-1]['kind'] == 'funk'


def test_ai_creates_and_dispatches_incident_for_single_player(room, monkeypatch):
    monkeypatch.setattr(engine, 'AI_INCIDENT_TYPES', [('F1 · Kleinbrand', 1)])
    join(room, 1, 'Anna')
    engine.update(room, NOW)
    assert len(room['incidents']) == 1
    inc = room['incidents'][0]
    assert inc['creator'] == 'KI-Leitstelle'
    assert len(inc['assigned']) == 1


def test_offline_players_are_removed(room):
    pid = join(room, 1, 'Anna')
    engine.clean_offline(room, NOW + 31)
    assert pid not in room['players']
    assert room['admin'] is None
    assert 'Verbindungsverlust' in room['radio'][-1]['message']


def test_voice_signal_roundtrip(room):
    a = join(room, 1, 'Anna')
    b = join(room, 2, 'Ben')
    assert act(room, a, 1, 'voice_signal', to=b, signal={'type': 'offer'}) == {'ok': True}
    polled = act(room, b, 2, 'voice_poll', since=0)
    assert polled['messages'][0]['from'] == a
    with pytest.raises(ValueError, match='Ungültiges Funksignal'):
        act(room, a, 1, 'voice_signal', to=b, signal={'type': 'hack'})


def test_settings_only_for_admin(room):
    admin = join(room, 1, 'Anna')
    other = join(room, 2, 'Ben')
    with pytest.raises(ValueError, match='Nur die Raumverwaltung'):
        act(room, other, 2, 'settings', kind='weather', mode='manual', weather='Regen')
    act(room, admin, 1, 'settings', kind='weather', mode='manual', weather='Nebel')
    assert engine.snapshot(room)['travel_time'] == 20


def test_unknown_action(room):
    pid = join(room, 1, 'Anna')
    with pytest.raises(ValueError, match='Unbekannte Aktion'):
        act(room, pid, 1, 'fly')


def test_radio_hook_receives_entries(room, monkeypatch):
    seen = []
    monkeypatch.setattr(engine, 'radio_hook', lambda code, entry: seen.append((code, entry['message'])))
    join(room, 1, 'Anna')
    assert seen == [('WB', 'Anna ist beigetreten.')]


# ------------------------------------------------------------ Straßennetz

def test_street_network_is_connected():
    seen, todo = {0}, [0]
    while todo:
        for other, _ in strassen.NEIGHBOURS[todo.pop()]:
            if other not in seen:
                seen.add(other)
                todo.append(other)
    assert len(seen) == len(strassen.NODES)


def test_every_station_reaches_every_place_over_streets():
    for base in engine.BASE.values():
        for name, x, y in engine.PLACES:
            route = strassen.route(base, (x, y))
            assert route[0] == list(base) and route[-1] == [x, y], name
            # Nur Hofeinfahrt und letzter Meter liegen neben der Straße, alles dazwischen auf dem Netz.
            for point in route[1:-1]:
                assert strassen._project(point)[0] < 1e-3, (name, point)
            assert strassen.distance(route[0], route[1]) < .08, name
            assert strassen.distance(route[-2], route[-1]) < .08, name


def test_route_uses_streets_instead_of_straight_line():
    lz5, werkstrasse = engine.BASE['LZ5'], engine.locate('Werkstraße')
    route = strassen.route(lz5, werkstrasse)
    assert strassen.length(route) > strassen.distance(lz5, werkstrasse) * 1.2
    # Die Luftlinie führt mitten durch die Häuser am Marktplatz; die Route meidet das Zentrum.
    assert all(strassen._project(p)[0] < 1e-3 for p in route[1:-1])


def test_route_is_shortest_path():
    """Von FW Altstadt zur Kirchstraße geht es über die Gasse, nicht außen herum."""
    route = strassen.route(engine.BASE['LZ2'], engine.locate('Kirchstraße'))
    assert list(strassen.JUNCTIONS['kirch_w']) in route
    assert list(strassen.JUNCTIONS['schul_o']) not in route


def test_along_route_interpolates_by_length():
    route = [[0, 0], [0, .3], [.2, .3]]  # 0,3 nach unten, dann 0,2 × 1,5 = 0,3 nach rechts
    assert strassen.length(route) == pytest.approx(.6)
    assert strassen.along(route, .25)[0] == pytest.approx([0, .15])
    assert strassen.along(route, .75)[0] == pytest.approx([.1, .3])
    point, walked = strassen.along(route, .75)
    assert walked == [[0, 0], [0, .3], point]
    assert strassen.along(route, 0)[0] == [0, 0]
    assert strassen.along(route, 1)[0] == pytest.approx([.2, .3])


def test_trip_duration_grows_with_route_length(room):
    short = [[0, 0], [0, engine.ROUTE_REFERENCE * .8]]
    medium = [[0, 0], [0, engine.ROUTE_REFERENCE]]
    tiny = [[0, 0], [0, .01]]
    huge = [[0, 0], [0, 5]]
    assert engine.trip_duration(room, medium) == 12
    assert engine.trip_duration(room, short) == pytest.approx(12 * .8)
    assert engine.trip_duration(room, tiny) == 12 * engine.ROUTE_FACTOR[0]
    assert engine.trip_duration(room, huge) == 12 * engine.ROUTE_FACTOR[1]
