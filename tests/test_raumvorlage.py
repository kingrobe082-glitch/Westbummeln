"""Raumeinstellungen am Konto merken und in neue eigene Räume übernehmen (game/raumvorlage.py)."""
from accounts.models import User
from game import engine, raumvorlage, rooms

HOOK = 'https://discord.com/api/webhooks/123456789012345678/abcdefghijklmnopqrstuvwxyz_ABCDEF-123'


def test_export_nur_abweichungen_und_wieder_anwenden():
    r = engine.new_room('A')
    assert raumvorlage.exportieren(r) == {}
    r['aao'] = {'B 1': 'LZ1: 2 HLF 20'}
    r['stichwort_faktor'] = {'B 1': 0, 'TH 1': 2}
    r['channels'] = ['Leitstelle', 'Kanal 2']
    r['weather_mode'], r['weather'] = 'manual', 'Regen'
    vid = next(iter(r['vehicles']))
    r['vehicles'][vid]['call'] = 'Florian Test 1'
    r['discord_alarm_webhook'] = HOOK
    daten = raumvorlage.exportieren(r)
    assert set(daten) == {'aao', 'stichwort_faktor', 'channels', 'weather', 'vehicles', 'discord_alarm_webhook'}
    neu = engine.new_room('B')
    assert raumvorlage.anwenden(neu, daten)
    assert raumvorlage.exportieren(neu) == daten
    assert neu['weather_mode'] == 'manual' and neu['fleet_rev'] == 2


def test_ungueltiges_faellt_still_weg():
    r = engine.new_room('A')
    daten = {'aao': {'B 1': 'LZ9: 1 Raumschiff', 'X 9': 'LZ1: 1 HLF 20'}, 'stichwort_faktor': {'B 1': 3},
             'channels': ['', ''], 'weather': 'Hagel', 'vehicles': {'gibtsnicht': {'call': 'x'}},
             'discord_alarm_webhook': 'https://example.com/hook', 'roles': {'gf': 'ja'}}
    assert raumvorlage.anwenden(r, daten) is False
    assert raumvorlage.exportieren(r) == {}
    assert raumvorlage.anwenden(r, None) is False


def test_neuer_eigener_raum_uebernimmt_einstellungen(player):
    player.create()
    assert player.api('settings', kind='weather', mode='manual', weather='Nebel').status_code == 200
    assert player.api('settings', kind='stichworte', faktoren={'B 1': 0}).status_code == 200
    gespeichert = User.objects.get(username='Florian1').raum_einstellungen
    assert gespeichert == {'weather': 'Nebel', 'stichwort_faktor': {'B 1': 0}}
    player.api('leave_room')
    rooms.rooms.clear()  # alter Raum ist weg (30 min leer)
    state = player.create()
    r = rooms.rooms[player.room]
    assert r['weather'] == 'Nebel' and r['weather_mode'] == 'manual'
    assert state['stichwort_faktor'] == {'B 1': 0}
    assert any('gespeicherten Raumeinstellungen' in m['message'] for m in r['radio'])


def test_fehlgeschlagene_einstellung_aendert_nichts(player):
    player.create()
    assert player.api('settings', kind='weather', mode='quatsch', weather='Nebel').status_code == 400
    assert User.objects.get(username='Florian1').raum_einstellungen == {}


def test_mitspieler_und_oeffentlicher_raum_speichern_nichts(player, game_client):
    player.create()
    second = game_client()
    second.account('register', name='Zweite', password='Funkgeraet-42')
    second.room = player.room
    second.join()
    assert second.api('settings', kind='weather', mode='manual', weather='Regen').status_code == 400
    assert User.objects.get(username='Zweite').raum_einstellungen == {}


def test_export_enthaelt_raumeinstellungen(player):
    player.create()
    player.api('settings', kind='weather', mode='manual', weather='Nebel')
    data = player.client.get('/account/export').json()
    assert data['konto']['raumeinstellungen'] == {'weather': 'Nebel'}


def test_alte_rd_schalter_werden_auf_die_rd_stichwoerter_verteilt():
    r = engine.new_room('A')
    assert raumvorlage.anwenden(r, {'stichwort_faktor': {'RD': 0, 'RD 2': 2, 'B 1': 2}})
    rd = {k: f for k, f in r['stichwort_faktor'].items() if k != 'B 1'}
    assert rd == {'INTERN 1': 0, 'CHRG 1': 0, 'GYN 1': 0, 'KIND 1': 0,
                  'INTERN 2': 2, 'CHRG 2': 2, 'GYN 2': 2, 'KIND 2': 2}
