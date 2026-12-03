"""Discord-Alarmkanal (DISCORD_ALARM_WEBHOOK_URL): Ereignisse aus dem Spiel und Alarmkarten."""
import pytest

from game import engine
from integrations import discord

NOW = 1_000_000.0


@pytest.fixture
def events(monkeypatch):
    seen = []
    monkeypatch.setattr(engine, 'alarm_hook', lambda code, event: seen.append((code, event)))
    return seen


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


def test_leitstelle_meldet_neuen_einsatz_und_alarmierung(events):
    r = engine.new_room('WB')
    r['weather_mode'] = 'manual'
    ls = join(r, 1, 'Anna')
    join(r, 2, 'Ben')
    act(r, ls, 1, 'take_ls')
    act(r, ls, 1, 'incident', title='F2 · Gebäudebrand', address='Hauptstraße 5')
    inc = r['incidents'][-1]
    code, first = events[0]
    assert code == 'WB'
    assert first['type'] == 'incident' and first['incident'] == inc['id']
    assert first['title'] == inc['title'] and first['address'] == 'Hauptstraße 5'
    assert first['recommendation'] and first['icon']
    vid = next(v['id'] for v in r['vehicles'].values() if engine._free(v) and engine.rolle(v) == 'fw')
    act(r, ls, 1, 'dispatch', incident=inc['id'], vehicle=vid)
    assert any(e['type'] == 'vehicle' and e['vehicle'] == r['vehicles'][vid]['call'] for _, e in events)


def test_ki_leitstelle_meldet_neuen_einsatz(events):
    r = engine.new_room('WB', seed=1)
    join(r, 1, 'Solo')
    engine.update(r, NOW)
    assert r['incidents'] and events[0][1]['type'] == 'incident'
    assert events[0][1]['creator'] == 'KI-Leitstelle'


def test_alarmkarte_mit_empfehlung_und_fahrzeugen(monkeypatch):
    monkeypatch.setattr(discord, 'ROOM', 'WESTBUMMELN')
    base = {'room': 'WESTBUMMELN', 'incident': 'a1', 'title': 'F2 · Gebäudebrand', 'address': 'Hauptstraße 5',
            'creator': 'Anna', 'icon': '🏢', 'size': 'gross', 'recommendation': '4× Löschfahrzeug + 1× DLK', 'at': NOW}
    bodies = discord.alarm_payloads([
        {**base, 'type': 'incident'},
        {**base, 'type': 'vehicle', 'vehicle': 'Florian WB 2 LF 20'},
        {**base, 'type': 'vehicle', 'vehicle': 'Florian WB 2 DLK 23'},
    ])
    assert len(bodies) == 1
    body = bodies[0]
    assert body['username'] == 'Westbummeln Alarm' and body['allowed_mentions'] == {'parse': []}
    [card] = body['embeds']
    assert card['title'] == '🏢 F2 · Gebäudebrand'
    assert 'Hauptstraße 5' in card['description']
    assert card['color'] == discord.ALARM_COLORS['gross']
    fields = {f['name']: f['value'] for f in card['fields']}
    assert fields['Empfehlung'] == '4× Löschfahrzeug + 1× DLK'
    assert fields['Alarmiert'] == '🚒 Florian WB 2 LF 20\n🚒 Florian WB 2 DLK 23'
    assert card['footer']['text'] == 'Angelegt von Anna'


def test_nachalarmierung_und_raumkennung_ohne_festen_raum(monkeypatch):
    monkeypatch.setattr(discord, 'ROOM', '')
    event = {'room': 'K7M2QX', 'incident': 'b2', 'title': 'TH · Ölspur', 'address': 'Marktplatz',
             'creator': 'KI-Leitstelle', 'icon': '🛢️', 'size': 'klein', 'type': 'vehicle',
             'vehicle': 'Florian WB 1 LF 20', 'at': NOW}
    [body] = discord.alarm_payloads([event])
    [card] = body['embeds']
    assert card['title'].startswith('🛢️ Nachalarmierung · TH · Ölspur')
    assert card['footer']['text'].startswith('[K7M2QX] ')
    assert 'Empfehlung' not in {f['name'] for f in card['fields']}


def test_hoechstens_zehn_karten_je_nachricht():
    events = [{'room': 'R', 'incident': str(i), 'title': f'E{i}', 'address': 'X', 'type': 'incident',
               'size': 'klein', 'at': NOW} for i in range(12)]
    bodies = discord.alarm_payloads(events)
    assert [len(b['embeds']) for b in bodies] == [10, 2]


def test_post_alarm_nur_mit_gueltigem_webhook_und_raum(monkeypatch):
    monkeypatch.setattr(discord, '_alarm_queue', discord.deque(maxlen=300))
    monkeypatch.setattr(discord, 'ALARM_OK', False)
    discord.post_alarm('WESTBUMMELN', {'type': 'incident'})
    assert not discord._alarm_queue
    monkeypatch.setattr(discord, 'ALARM_OK', True)
    monkeypatch.setattr(discord, 'ROOM', 'WESTBUMMELN')
    discord.post_alarm('ANDERER', {'type': 'incident'})
    assert not discord._alarm_queue
    discord.post_alarm('WESTBUMMELN', {'type': 'incident'})
    assert len(discord._alarm_queue) == 1


def test_markdown_und_erwaehnungen_werden_entschaerft():
    event = {'room': 'R', 'incident': 'c', 'title': 'X', 'address': '@everyone **fett**', 'type': 'incident',
             'size': 'klein', 'at': NOW}
    [body] = discord.alarm_payloads([event])
    desc = body['embeds'][0]['description']
    assert '@everyone' not in desc and '\\*\\*fett\\*\\*' in desc


# ------------------------------------------------------------ Raumeinstellungen: Alarmkanal je Raum

HOOK = 'https://discord.com/api/webhooks/123456789012345678/abcdefghijklmnopqrstuvwxyz_ABCDEF-123'


def raum_mit_verwaltung():
    r = engine.new_room('K7M2QX')
    r['weather_mode'] = 'manual'
    anna, ben = join(r, 1, 'Anna'), join(r, 2, 'Ben')
    assert r['admin'] == anna
    return r, anna, ben


def test_verwaltung_speichert_webhook_snapshot_zeigt_nur_ja_nein(events):
    r, anna, ben = raum_mit_verwaltung()
    act(r, anna, 1, 'settings', kind='discord_alarm', url=HOOK)
    assert r['discord_alarm_webhook'] == HOOK
    snap = engine.snapshot(r, NOW)
    assert snap['discord_alarm'] is True
    assert HOOK not in str(snap)
    act(r, anna, 1, 'settings', kind='discord_alarm', url='')
    assert 'discord_alarm_webhook' not in r and engine.snapshot(r, NOW)['discord_alarm'] is False


def test_nur_verwaltung_und_nur_echte_webhooks(events):
    r, anna, ben = raum_mit_verwaltung()
    with pytest.raises(ValueError, match='Raumverwaltung'):
        act(r, ben, 2, 'settings', kind='discord_alarm', url=HOOK)
    for bad in ('https://example.com/api/webhooks/1/abc', 'http://discord.com/api/webhooks/123456/x' * 2, 'kein link'):
        with pytest.raises(ValueError, match='keine Discord-Webhook-Adresse'):
            act(r, anna, 1, 'settings', kind='discord_alarm', url=bad)


def test_einsatz_traegt_raum_webhook_und_testalarm(events):
    r, anna, ben = raum_mit_verwaltung()
    with pytest.raises(ValueError, match='Zuerst eine Webhook-Adresse'):
        act(r, anna, 1, 'settings', kind='discord_test')
    act(r, anna, 1, 'settings', kind='discord_alarm', url=HOOK)
    act(r, anna, 1, 'settings', kind='discord_test')
    assert events[-1][1]['type'] == 'test' and events[-1][1]['webhook'] == HOOK
    act(r, anna, 1, 'take_ls')
    act(r, anna, 1, 'incident', title='TH · Ölspur', address='Marktplatz')
    assert events[-1][1]['type'] == 'incident' and events[-1][1]['webhook'] == HOOK


def test_raum_webhook_geht_auch_ohne_server_webhook(monkeypatch):
    monkeypatch.setattr(discord, '_alarm_queue', discord.deque(maxlen=300))
    monkeypatch.setattr(discord, '_ensure_alarm_sender', lambda: None)
    monkeypatch.setattr(discord, 'ALARM_OK', False)
    monkeypatch.setattr(discord, 'ROOM', 'WESTBUMMELN')
    discord.post_alarm('K7M2QX', {'type': 'incident', 'webhook': HOOK})
    assert discord._alarm_queue[0]['webhook'] == HOOK
    discord.post_alarm('K7M2QX', {'type': 'incident', 'webhook': 'https://evil.example/hook'})
    assert len(discord._alarm_queue) == 1


def test_testalarm_karte():
    [body] = discord.alarm_payloads([{'type': 'test', 'room': 'K7M2QX', 'incident': 'test', 'creator': 'Anna',
                                      'webhook': HOOK, 'at': NOW}])
    [card] = body['embeds']
    assert card['title'] == '✅ Testalarm' and 'K7M2QX' in card['description']
    assert card['footer']['text'] == 'Gesendet von Anna'
