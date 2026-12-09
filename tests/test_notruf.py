"""Übungsnotrufe: Mit Spieler in der Leitstelle klingeln Notrufe; annehmen, abfragen, Einsatz anlegen."""
import pytest

from game import einsaetze, engine, telefon

NOW = 1_000_000.0


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


@pytest.fixture
def raum():
    r = engine.new_room('NOT000')
    r['weather_mode'] = 'manual'
    ls, gf = join(r, 1, 'Anna'), join(r, 2, 'Ben')
    act(r, ls, 1, 'take_ls')
    return r, ls, gf


def klingeln(r, now=NOW + engine.NOTRUF_ERSTER + 1):
    engine.update(r, NOW)
    engine.update(r, now)
    rufe = [n for n in r['notrufe'] if n['state'] == 'klingelt']
    assert rufe
    return rufe[-1]


def echter_notruf(r):
    n = klingeln(r)
    if n['kind'] is None:  # Fehlanruf ausgelost: für den Test zum echten Notruf machen
        n.update(kind='gebaeude_mig', title='B 2 Y · Gebäudebrand MiG (Menschenleben in Gefahr)')
    return n


def test_notruf_klingelt_nur_mit_spieler_in_der_leitstelle(raum):
    r, ls, _ = raum
    n = klingeln(r)
    assert n['leitung'] == 1 and not r['incidents']  # keine Einsätze von selbst
    act(r, ls, 1, 'leave_ls')
    engine.update(r, NOW + 30)
    assert n['state'] == 'beendet'
    assert not engine.notrufe_aktiv(r)


def test_snapshot_verraet_das_szenario_nicht(raum):
    r, ls, _ = raum
    n = echter_notruf(r)
    snap = engine.snapshot(r, NOW + 20)['notrufe'][0]
    assert 'kind' not in snap and 'title' not in snap and 'ort' not in snap and 'pos' not in snap
    act(r, ls, 1, 'notruf_annehmen', notruf=n['id'])
    state = act(r, ls, 1, 'notruf_frage', notruf=n['id'], frage='wo')['state']
    snap = state['notrufe'][0]
    assert snap['state'] == 'gespraech' and snap['ort'] == n['ort'] and snap['bei_name'] == 'Anna'
    assert snap['antworten'][0]['antwort'].startswith(n['ort'])
    assert 'meldebild' not in snap


def test_aus_dem_notruf_den_einsatz_anlegen(raum):
    r, ls, _ = raum
    n = echter_notruf(r)
    act(r, ls, 1, 'notruf_annehmen', notruf=n['id'])
    for frage in ('wo', 'was', 'personen', 'wer'):
        act(r, ls, 1, 'notruf_frage', notruf=n['id'], frage=frage)
    act(r, ls, 1, 'notruf_frage', notruf=n['id'], frage='wo')  # doppelt fragen ändert nichts
    assert len(n['antworten']) == 4
    act(r, ls, 1, 'incident', title='B 2 Y · Wohnungsbrand', address=n['ort'], vehicles=[], notruf=n['id'],
        notiz='Person am Fenster 2. OG')
    inc = r['incidents'][-1]
    assert n['state'] == 'beendet' and n['ergebnis'] == 'einsatz'
    assert [a['kontakt'] for a in inc['anrufe']] == ['notruf'] * 4 + ['notiz']
    assert inc['anrufe'][-1]['antwort'] == 'Person am Fenster 2. OG' and inc['melder'] == n['name']
    assert not engine.snapshot(r, NOW + 30)['notrufe']


def test_nur_ein_gespraech_gleichzeitig_und_nur_die_leitstelle(raum):
    r, ls, gf = raum
    erster = klingeln(r)
    zweiter = telefon.notruf_neu(r, ('B 1 · Kleinbrand', 'Marktplatz', .5, .5), __import__('random').Random(1), NOW)
    assert zweiter['leitung'] == 2
    with pytest.raises(ValueError, match='nur die Leitstelle'):
        act(r, gf, 2, 'notruf_annehmen', notruf=erster['id'])
    act(r, ls, 1, 'notruf_annehmen', notruf=erster['id'])
    with pytest.raises(ValueError, match='schon ein Gespräch'):
        act(r, ls, 1, 'notruf_annehmen', notruf=zweiter['id'])
    act(r, ls, 1, 'notruf_auflegen', notruf=erster['id'])
    assert erster['ergebnis'] == 'aufgelegt' and r['radio'][-1]['kind'] == 'telefon'
    act(r, ls, 1, 'notruf_annehmen', notruf=zweiter['id'])
    with pytest.raises(ValueError, match='nicht mehr in der Leitung'):
        act(r, ls, 1, 'notruf_frage', notruf=erster['id'], frage='wo')


def test_nicht_angenommener_notruf_legt_auf(raum):
    r, _, _ = raum
    n = klingeln(r)
    engine.update(r, n['seit'] + telefon.NOTRUF_WARTEN + 1)
    assert n['state'] == 'beendet' and n['ergebnis'] == 'nicht_angenommen'
    assert 'nicht angenommen' in r['radio'][-1]['message']


def test_hoechstens_fuenf_leitungen_und_pause(raum):
    r, _, _ = raum
    engine.update(r, NOW)
    t = NOW
    for _ in range(20):
        t += engine.NOTRUF_ABSTAND[1] + 1
        for n in r.get('notrufe', []):
            n['seit'] = t  # nicht auflegen lassen
        engine.update(r, t)
    assert len([n for n in r['notrufe'] if n['state'] != 'beendet']) == telefon.NOTRUF_LEITUNGEN
    r['einsatz_pause'] = True
    assert not engine.notrufe_aktiv(r)


def test_notrufe_abschaltbar(raum):
    r, ls, _ = raum
    act(r, ls, 1, 'settings', kind='ki', notrufe_an=False)
    engine.update(r, NOW)
    engine.update(r, NOW + 500)
    assert not r.get('notrufe') and engine.snapshot(r, NOW)['notrufe_an'] is False


@pytest.mark.parametrize('kind', [k for k, e in einsaetze.KATALOG.items() if e[7]])
def test_jede_ki_einsatzart_hat_einen_notruftext(kind):
    assert kind in telefon.NOTRUF_WAS
    n = {'kind': kind, 'ort': 'Marktplatz', 'seed': 7, 'name': 'Petra Schulz'}
    for frage in telefon.NOTRUF_FRAGEN:
        assert telefon.notruf_antwort(n, frage)


def test_fehlanruf():
    n = {'kind': None, 'ort': 'Marktplatz', 'seed': 7, 'name': 'Tim Wagner'}
    assert 'verwählt' in telefon.notruf_antwort(n, 'was')
    assert 'Tim Wagner' in telefon.notruf_antwort(n, 'wer')
