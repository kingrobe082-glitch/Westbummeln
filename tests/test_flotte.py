"""Echte Flotte der FF Westbummeln (game/flotte.py): Bestand, Rufnamen, Gespanne, Migration alter Räume."""
import json
import re
from collections import Counter

import pytest

from game import engine, flotte, persistence, rooms, strassen

NOW = 1_000_000.0

# Fahrzeugliste der FF Westbummeln (Stand 05.12.2026): sechs Löschzüge, FTZ und Gerätehäuser aufgelöst.
_GRUND = {'HLF 20': 1, 'LF 20': 1, 'KdoW': 1, 'MTF': 1}
LISTE = {
    'LZ1': {**_GRUND, 'FwAnh': 1, 'DLK 23/12': 1, 'ELW 1': 1, 'RW': 1, 'GW-L1': 1, 'GW-L2': 1, 'WLF': 1,
            'AB-Küche': 1, 'Anh Kühlung': 1},
    'LZ2': {**_GRUND, 'FwAnh': 1, 'DLK 18/12': 1, 'GW-Dekon P': 1, 'GW-Dekon G': 1, 'GW-Mess': 1, 'GW-A/S': 1},
    'LZ3': {**_GRUND, 'FwAnh': 1, 'ELW 2': 1, 'KRAD': 2},
    'LZ4': {**_GRUND, 'FwAnh': 1, 'SW 2000': 1, 'TLF-W': 2, 'LF 20 KatS': 1},
    'LZ5': {**_GRUND, 'FwAnh E-Mobil': 1, 'GW-L2': 1, 'NEA 200': 1},
    'LZ6': {'TLF 16/25': 1, 'TSF': 1, 'KdoW Drohne': 1, 'MTF': 1, 'FwAnh': 1, 'ELW 1': 1, 'DLK 12/9-LF': 1,
            'RW-L': 1, 'WLF-K': 1, 'WLF': 1, 'AB-Wasser': 1, 'AB-Rüst': 1, 'AB-G': 1, 'AB-Mulde': 1,
            'AB-Aufenthalt': 1},
}


@pytest.fixture
def room():
    r = engine.new_room('WB')
    r['weather_mode'] = 'manual'
    return r


def join(r, account, name='Spieler'):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


def leitstelle(r):
    """Leitstelle plus zweiter Spieler (Mehrspieler: unbesetzte Fahrzeuge nur bei Bedarf laut Stichwort)."""
    ls = join(r, 1, 'Leitstelle')
    act(r, ls, 1, 'take_ls')
    gf = join(r, 2, 'GF')
    return ls, gf


def incident(r, ls, title='B3 · Großbrand', address='Marktplatz'):
    act(r, ls, 1, 'incident', title=title, address=address)
    return r['incidents'][-1]


# ------------------------------------------------------------------ Bestand und Rufnamen

def test_bestand_je_einheit_wie_in_der_liste():
    for einheit, bestand in LISTE.items():
        assert Counter(f['typ'] for f in flotte.fahrzeuge_der_einheit(einheit)) == bestand, einheit
    assert len(flotte.FAHRZEUGE) == sum(sum(b.values()) for b in LISTE.values()) == 62
    assert set(flotte.EINHEITEN) == set(LISTE)
    assert flotte.AB_POOL == 'LZ6'


def test_einheiten_laut_liste():
    e = flotte.EINHEITEN
    assert [e[f'LZ{n}']['name'] for n in range(1, 7)] == [
        'LZ 1 Stadtmitte', 'LZ 2 Altstadt', 'LZ 3 Süd', 'LZ 4 Nord', 'LZ 5 West', 'LZ 6 Ost']
    assert [e[f'LZ{n}']['fachgebiet'] for n in range(1, 7)] == [
        'Logistik / Verpflegung', 'Dekon / Messen', 'Führung', 'Vegetation', 'Notstrom', 'Wechsellader']
    assert [e[f'LZ{n}']['standort_nr'] for n in range(1, 7)] == [1, 2, 3, 4, 5, 6]


def test_rufnamen_nach_schema_und_eindeutig():
    schema = re.compile(r'Florian Westbummeln (\d+) (\S.*)-(\d+)')
    rufnamen = [f['rufname'] for f in flotte.FAHRZEUGE]
    assert len(set(rufnamen)) == len(rufnamen)
    assert len({f['id'] for f in flotte.FAHRZEUGE}) == len(rufnamen)
    for f in flotte.FAHRZEUGE:
        match = schema.fullmatch(f['rufname'])
        assert match, f['rufname']
        assert int(match.group(1)) == flotte.EINHEITEN[f['einheit']]['standort_nr']
        assert re.fullmatch(r'[A-Za-z0-9-]+', f['id']), f['id']


def test_rufnamen_wie_im_funkrufnamen_verzeichnis():
    ruf = {f['id']: f['rufname'] for f in flotte.FAHRZEUGE}
    assert ruf['LZ1-HLF20-1'] == 'Florian Westbummeln 1 HLF 20-1'
    assert ruf['LZ1-DLK2312-1'] == 'Florian Westbummeln 1 DLK-1'
    assert ruf['LZ2-DLK1812-1'] == 'Florian Westbummeln 2 DLK-1'
    assert ruf['LZ6-DLK129-LF-1'] == 'Florian Westbummeln 6 DLK-1'
    assert ruf['LZ2-GW-AS-1'] == 'Florian Westbummeln 2 GW-A/S-1'
    assert ruf['LZ3-KRAD-2'] == 'Florian Westbummeln 3 KRAD-2'
    assert ruf['LZ4-LF20KatS-1'] == 'Florian Westbummeln 4 LF 20 KatS-1'
    assert ruf['LZ5-FwAnhE-Mobil-1'] == 'Florian Westbummeln 5 FwAnh-1'
    assert ruf['LZ5-NEA200-1'] == 'Florian Westbummeln 5 NEA200-1'
    assert ruf['LZ6-TLF1625-1'] == 'Florian Westbummeln 6 TLF-1'
    assert ruf['LZ6-KdoWDrohne-1'] == 'Florian Westbummeln 6 KdoW-1'
    assert ruf['LZ6-AB-Ruest-1'] == 'Florian Westbummeln 6 AB-Rüst-1'


def test_hilfsfunktionen():
    assert {f['id'] for f in flotte.mit_faehigkeit('hubrettung')} == {'LZ1-DLK2312-1', 'LZ2-DLK1812-1',
                                                                      'LZ6-DLK129-LF-1'}
    assert [f['id'] for f in flotte.mit_faehigkeit('drohne', 'LZ6')] == ['LZ6-KdoWDrohne-1']
    assert flotte.zugfahrzeug_fuer('LZ1-AnhKuehlung-1')['id'] == 'LZ1-GW-L1-1'
    assert flotte.zugfahrzeug_fuer('LZ1-AB-Kueche-1')['id'] == 'LZ1-WLF-1'
    assert flotte.zugfahrzeug_fuer('LZ1-AB-Kueche-1', frei=lambda vid: vid != 'LZ1-WLF-1')['id'] == 'LZ6-WLF-1'
    assert flotte.zugfahrzeug_fuer('LZ6-AB-Ruest-1', frei=lambda vid: vid != 'LZ6-WLF-1')['id'] == 'LZ6-WLF-K-1'
    assert flotte.zugfahrzeug_fuer('LZ5-NEA200-1')['id'] == 'LZ5-GW-L2-1'
    assert flotte.zugfahrzeug_fuer('LZ5-NEA200-1', frei=lambda vid: False) is None
    assert flotte.zugfahrzeug_fuer('LZ1-HLF20-1') is None  # Kfz brauchen keins
    for f in flotte.FAHRZEUGE:
        if flotte.kategorie(f['id']) != flotte.KFZ:
            assert flotte.zugfahrzeuge_fuer(f['id']), f['id']


def test_jede_einheit_erreicht_die_karte(room):
    """Jede Wache liegt am Straßennetz und ist kein Einsatzort."""
    for kennung, pos in engine.BASE.items():
        assert not engine.safe_location(pos), kennung
        route = strassen.route(pos, engine.locate('Marktplatz'))
        assert strassen.distance(route[0], route[1]) < .08, kennung  # kurze Zufahrt zur nächsten Straße


# ------------------------------------------------------------------ GF und Gespanne

def test_gf_uebernimmt_jedes_kfz_aber_keinen_anhaenger(room):
    gf = join(room, 2)
    for v in list(room['vehicles'].values()):
        if engine.is_kfz(v):
            act(room, gf, 2, 'claim', vehicle=v['id'])
            assert v['owner'] == gf
        else:
            with pytest.raises(ValueError, match='Zugfahrzeug'):
                act(room, gf, 2, 'claim', vehicle=v['id'])
    assert room['players'][gf]['vehicle'] == 'RD-NEF-1'  # das letzte Kfz der Flotte


def test_abrollbehaelter_faehrt_mit_wlf_als_gespann(room):
    ls, gf = leitstelle(room)
    act(room, gf, 2, 'claim', vehicle='LZ6-WLF-K-1')
    inc = incident(room, ls)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ6-AB-Wasser-1')
    ab, wlf = room['vehicles']['LZ6-AB-Wasser-1'], room['vehicles']['LZ6-WLF-K-1']
    # Das Spielerfahrzeug wird bevorzugt, obwohl LZ6-WLF-1 auch frei wäre.
    assert inc['assigned'] == ['LZ6-WLF-K-1', 'LZ6-AB-Wasser-1']
    assert wlf['towing'] == ab['id'] and ab['towed_by'] == wlf['id']
    assert room['radio'][-1]['message'].startswith('Alarm Florian Westbummeln 6 WLF-K-1 mit Florian Westbummeln 6 '
                                                   'AB-Wasser-1')
    # Spieler-WLF wartet auf Status 3 – der AB rückt nicht allein mit KI-Besatzung aus.
    engine.update(room, NOW + 5)
    assert ab['phase'] == wlf['phase'] == 'wache' and ab['incident'] == wlf['incident'] == inc['id']
    act(room, gf, 2, 'status', now=NOW + 5, status=3)
    assert ab['phase'] == wlf['phase'] == 'anfahrt' and ab['status'] == 3
    assert ab['phase_route'] == wlf['phase_route'] and ab['phase_until'] == wlf['phase_until']
    # Im Snapshot hängt der AB am WLF: keine eigene Route.
    shown = {v['id']: v for v in engine.snapshot(room, NOW)['vehicles']}
    assert 'phase_route' not in shown[ab['id']] and shown[ab['id']]['towed_by'] == wlf['id']

    engine.update(room, wlf['phase_until'])
    assert ab['phase'] == wlf['phase'] == 'vorort' and ab['status'] == 4
    act(room, gf, 2, 'status', now=wlf['phase_until'], status=4)
    act(room, ls, 1, 'close', now=wlf['phase_until'] + 1, incident=inc['id'])
    # Spielerfahrzeug wartet frei an der Einsatzstelle (#44); der AB fährt nicht allein heim.
    engine.update(room, wlf['phase_until'] + 2)
    assert ab['phase'] == wlf['phase'] == 'vorort' and wlf['towing'] == ab['id']
    act(room, gf, 2, 'return_home', now=wlf['phase_until'] + 3)
    assert ab['phase'] == wlf['phase'] == 'rueckfahrt' and ab['phase_route'] == wlf['phase_route']
    engine.update(room, wlf['phase_until'])
    assert ab['phase'] == wlf['phase'] == 'wache'
    assert wlf['towing'] is None and ab['towed_by'] is None and ab['status'] == 2 and ab['incident'] is None


def test_einsatz_beendet_bevor_spieler_ausrueckt_loest_gespann(room):
    ls, gf = leitstelle(room)
    act(room, gf, 2, 'claim', vehicle='LZ1-GW-L1-1')
    inc = incident(room, ls)
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ1-AnhKuehlung-1')
    act(room, ls, 1, 'close', incident=inc['id'])
    hlf, anh = room['vehicles']['LZ1-GW-L1-1'], room['vehicles']['LZ1-AnhKuehlung-1']
    assert hlf['towing'] is None and anh['towed_by'] is None
    assert hlf['incident'] is None and anh['incident'] is None and engine._free(anh)


def test_ohne_freies_zugfahrzeug_kein_alarm(room):
    ls, gf = leitstelle(room)
    inc = incident(room, ls)
    for wlf in ('LZ1-WLF-1', 'LZ6-WLF-1', 'LZ6-WLF-K-1'):
        room['vehicles'][wlf]['status'] = 6
    with pytest.raises(ValueError, match='Kein freies Zugfahrzeug'):
        act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ1-AB-Kueche-1')
    assert inc['assigned'] == [] and room['vehicles']['LZ1-AB-Kueche-1']['phase'] == 'wache'


def test_abrollbehaelter_mit_wlf_von_lz6(room):
    """Ist der WLF des eigenen LZ weg, holt ein WLF von LZ 6 den AB an dessen Wache ab und bringt ihn zurück."""
    ls, gf = leitstelle(room)
    inc = incident(room, ls, address='Werkstraße')
    room['vehicles']['LZ1-WLF-1']['status'] = 6
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ1-AB-Kueche-1')
    ab, wlf = room['vehicles']['LZ1-AB-Kueche-1'], room['vehicles']['LZ6-WLF-1']
    assert wlf['towing'] == ab['id']
    lz1 = list(engine.BASE['LZ1'])
    assert wlf['phase_route'][0] == list(engine.BASE['LZ6']) and lz1 in wlf['phase_route']
    engine.update(room, wlf['phase_until'])
    act(room, ls, 1, 'close', now=wlf['phase_until'], incident=inc['id'])
    # Rückfahrt: der AB fährt zur LZ-1-Wache, der WLF über LZ 1 zurück zu LZ 6.
    assert ab['phase_route'][-1] == lz1 and wlf['phase_route'][-1] == list(engine.BASE['LZ6'])
    assert ab['phase_until'] < wlf['phase_until']
    engine.update(room, ab['phase_until'])
    assert ab['phase'] == 'wache' and wlf['phase'] == 'rueckfahrt' and wlf['towing'] is None
    engine.update(room, wlf['phase_until'])
    assert wlf['phase'] == 'wache' and wlf['status'] == 2


def test_zugfahrzeug_waehlbar(room):
    ls, gf = leitstelle(room)
    inc = incident(room, ls)
    with pytest.raises(ValueError, match='nur mit GW-L1 oder GW-L2 oder MTF'):
        act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ1-AnhKuehlung-1', zug='LZ1-KdoW-1')
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ1-AnhKuehlung-1', zug='LZ1-MTF-1')
    assert room['vehicles']['LZ1-MTF-1']['towing'] == 'LZ1-AnhKuehlung-1'


def test_anhaenger_zaehlen_nicht_als_fahrzeug_laut_stichwort(room):
    ls, gf = leitstelle(room)
    inc = incident(room, ls, title='TH · P Tür (Person hinter Tür)')  # Bedarf 2: Löschfahrzeug + RTW
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ1-AnhKuehlung-1')
    assert engine.ai_crew_block(room, inc) == ''  # nur das Zugfahrzeug zählt, der Anhänger nicht
    act(room, ls, 1, 'dispatch', incident=inc['id'], vehicle='LZ1-HLF20-1')
    assert engine.ai_crew_block(room, inc).startswith('Bedarf gedeckt')


def test_ki_alarmiert_naechstes_loeschfahrzeug(room):
    gf = join(room, 2)
    room['incidents'].append(engine.new_incident('F1 · Kleinbrand', 'Werkstraße', engine.locate('Werkstraße'),
                                                 'Test', NOW))
    engine.run_ai(room, NOW)
    # Nach AAO (B 1) rückt der zuständige LZ aus: Werkstraße gehört zu LZ 3 (game/aao.py EINSATZBEREICHE).
    assert room['incidents'][0]['assigned'] == ['LZ3-HLF20-1']
    assert room['players'][gf]['vehicle'] is None


# ------------------------------------------------------------------ Snapshot

def test_snapshot_schickt_feste_felder_nur_einmal(room):
    gf = join(room, 2)
    full = engine.snapshot(room, NOW)
    assert full['fleet_full'] and full['vehicles'][0]['call'] == 'Florian Westbummeln 1 HLF 20-1'
    lean = act(room, gf, 2, 'state', fleet_rev=full['fleet_rev'])['state']
    assert not lean['fleet_full']
    assert lean['vehicles'][0] == {'id': 'LZ1-HLF20-1', 'status': 2, 'phase': 'wache'}
    assert len(json.dumps(lean)) < len(json.dumps(full)) / 2
    # Neuer Rufname: das Frontend bekommt die festen Felder wieder.
    room['admin'] = gf
    after = act(room, gf, 2, 'settings', fleet_rev=full['fleet_rev'], kind='vehicle', vehicle='LZ1-HLF20-1',
                call='HLF Mitte', seats=9)['state']
    assert after['fleet_full'] and after['vehicles'][0]['call'] == 'HLF Mitte'


# ------------------------------------------------------------------ Gespeicherte Räume (alte Flotte)

def alter_raum():
    """Raum, wie ihn die alte Flotte (6 Wachen × HLF 20, KdoW, LF 20) gespeichert hat."""
    r = engine.new_room('ALT')
    vehicles = {}
    for unit, pos in enumerate([(.235, .55), (.466, .51), (.565, .215), (.827, .46), (.548, .80), (.276, .15)],
                               start=1):
        for kind in ('HLF 20', 'KdoW', 'LF 20'):
            vid = f'WB-{unit}-{kind.replace(" ", "")}'
            vehicles[vid] = {'id': vid, 'call': f'Florian WB {unit} {kind}', 'unit': unit, 'kind': kind,
                             'seats': 9, 'base': list(pos), 'owner': None, 'status': 2, 'incident': None,
                             'phase': 'wache', 'phase_at': 0}
    vehicles['WB-9-Drehleiter'] = {**vehicles['WB-1-KdoW'], 'id': 'WB-9-Drehleiter'}
    r['vehicles'] = vehicles
    r.pop('fleet_rev')
    pid = 'spieler-ben'
    r['players'][pid] = {'id': pid, 'account': 2, 'name': 'Ben', 'vehicle': 'WB-1-HLF20', 'role': 'gf',
                         'last': NOW}
    v = vehicles['WB-1-HLF20']
    route = [[.235, .55], [.3, .55], [.41, .65]]
    v.update(owner=pid, status=3, incident='abc', phase='anfahrt', phase_at=NOW, phase_until=NOW + 12,
             phase_from=route[0], phase_to=route[-1], phase_route=route)
    inc = engine.new_incident('F2 · Wohnungsbrand', 'Marktplatz', [.41, .65], 'Anna', NOW)
    inc.update(id='abc', assigned=['WB-1-HLF20', 'WB-9-Drehleiter'])
    inc['sections']['Hauptabschnitt']['vehicles'] = ['WB-1-HLF20', 'WB-9-Drehleiter']
    r['incidents'].append(inc)
    return r


def speichern_laden(r, now=NOW):
    text = json.dumps({'version': persistence.VERSION, 'saved_at': now, 'rooms': {r['code']: r}, 'closed': {}})
    loaded, _ = persistence.parse(text, now)
    return loaded[r['code']]


def test_alter_raum_wird_auf_neue_flotte_umgestellt(caplog):
    r = speichern_laden(alter_raum())
    assert list(r['vehicles']) == [f['id'] for f in engine.FLEET]
    v = r['vehicles']['LZ5-HLF20-1']  # alte Wache 1 = heute LZ 5 West, gleiche Position
    assert v['owner'] == 'spieler-ben' and v['phase'] == 'anfahrt' and v['incident'] == 'abc'
    assert v['call'] == 'Florian Westbummeln 5 HLF 20-1' and v['unit'] == 'LZ5' and v['kategorie'] == 'kfz'
    assert r['players']['spieler-ben']['vehicle'] == 'LZ5-HLF20-1'
    inc = r['incidents'][0]
    assert inc['assigned'] == ['LZ5-HLF20-1']  # unbekanntes Fahrzeug fällt weg
    assert inc['sections']['Hauptabschnitt']['vehicles'] == ['LZ5-HLF20-1']
    assert r['fleet_rev'] == 1
    assert 'Flotte umgestellt' in caplog.text and 'WB-9-Drehleiter' in caplog.text
    # Das Spiel läuft weiter: Ankunft, Rückfahrt zur neuen Wache. Die KI-Leitstelle pausiert, sonst
    # alarmiert sie Bens frei stehendes Fahrzeug von der Einsatzstelle aus gleich weiter (Alarm aus Status 1).
    r['ai_last'] = NOW + 10_000
    engine.update(r, NOW + 12)
    assert v['phase'] == 'vorort'
    engine._finish_incident(r, inc, NOW + 13, 'beendet')
    engine.update(r, NOW + 13 + engine.RETURN_DELAY)  # Ben meldet sich nicht: Rückfahrt von selbst
    engine.update(r, v['phase_until'])
    assert v['phase'] == 'wache' and v['incident'] is None  # Status 2 gibt Ben selbst


def test_raum_mit_neuer_flotte_bleibt_unveraendert():
    r = engine.new_room('NEU')
    r['vehicles']['LZ1-HLF20-1']['call'] = 'Eigener Rufname'
    loaded = speichern_laden(json.loads(json.dumps(r)))
    assert loaded['fleet_rev'] == r['fleet_rev']
    assert loaded['vehicles']['LZ1-HLF20-1']['call'] == 'Eigener Rufname'


def test_kaputte_fahrzeuge_ergeben_frische_flotte(caplog):
    r = alter_raum()
    r['vehicles'] = ['kein', 'dict']
    r = speichern_laden(r)
    assert len(r['vehicles']) == 66 and all(v['phase'] == 'wache' for v in r['vehicles'].values())
    assert r['players']['spieler-ben']['vehicle'] is None and r['players']['spieler-ben']['role'] == 'none'
    assert r['incidents'][0]['assigned'] == []
    assert 'frische Flotte' in caplog.text


def test_alter_raum_ueber_die_datei(settings, tmp_path, monkeypatch):
    """Ganzer Weg wie beim Deploy: alte Datei liegt da, Server startet, Raum ist umgestellt."""
    path = tmp_path / 'rooms.json'
    settings.ROOM_STATE_FILE = str(path)
    monkeypatch.setattr(persistence, '_loaded', False)
    r = alter_raum()
    r.update(owner_account=1, owner_name='Anna', permanent=False, banned=[], kicked={}, last_seen=NOW)
    path.write_text(json.dumps({'version': persistence.VERSION, 'saved_at': NOW, 'rooms': {'ALT': r},
                                'closed': {}}), encoding='utf-8')
    assert persistence.load(NOW) == 1
    assert rooms.rooms['ALT']['players']['spieler-ben']['vehicle'] == 'LZ5-HLF20-1'


# ------------------------------------------------------------------ Rollen aus dem Einsatzkatalog (#53/#54)

def test_rollen_der_flotte():
    rolle = {k: t['rolle'] for k, t in flotte.TYPEN.items()}
    assert {k for k, r in rolle.items() if r == 'fw'} == {'HLF 20', 'LF 20', 'LF 20 KatS', 'TLF 16/25', 'TSF'}
    assert rolle['DLK 23/12'] == rolle['DLK 18/12'] == rolle['DLK 12/9-LF'] == 'dlk'
    assert rolle['ELW 1'] == rolle['ELW 2'] == 'elw'
    assert rolle['RTW'] == 'rtw' and rolle['NEF'] == 'nef'
    assert rolle['KdoW'] == rolle['TLF-W'] == rolle['AB-Wasser'] == 'kdow'  # KI alarmiert sie nicht von selbst


def test_raum_mit_flotte_bis_12_2026_wird_umgestellt():
    """Räume mit FTZ und Gerätehäusern: Nachfolger in derselben Einheit übernehmen Besatzung und Einsatz."""
    r = engine.new_room('FTZ')
    vorlage = r['vehicles']['LZ2-HLF20-1']
    alt = {}
    for vid, kind, unit in (('LZ2-MLF-1', 'MLF', 'LZ2'), ('LZ6-KdoWLage-1', 'KdoW Lage', 'LZ6'),
                            ('FTZ-ELW1-1', 'ELW 1', 'FTZ'), ('GH3-LF10-1', 'LF 10', 'GH3')):
        alt[vid] = {**vorlage, 'id': vid, 'kind': kind, 'unit': unit}
    r['vehicles'] = alt
    r['players']['p1'] = {'id': 'p1', 'account': 2, 'name': 'Ben', 'vehicle': 'LZ2-MLF-1', 'role': 'gf', 'last': NOW}
    alt['LZ2-MLF-1']['owner'] = 'p1'
    renamed, removed, added = engine.sync_fleet(r)
    assert sorted(renamed) == ['LZ2-MLF-1', 'LZ6-KdoWLage-1']
    assert sorted(removed) == ['FTZ-ELW1-1', 'GH3-LF10-1']
    assert r['players']['p1']['vehicle'] == 'LZ2-HLF20-1' and r['vehicles']['LZ2-HLF20-1']['owner'] == 'p1'
    assert r['vehicles']['LZ2-HLF20-1']['kind'] == 'HLF 20'
    assert list(r['vehicles']) == [f['id'] for f in engine.FLEET]


def test_ki_schickt_drehleiter_und_rettungsdienst_der_flotte(room):
    join(room, 2)  # allein im Raum: KI-Leitstelle mit KI-Besatzungen
    room['ai_last'] = NOW  # keinen eigenen KI-Einsatz anlegen
    inc = engine.new_incident('F2 · Gebäudebrand', 'Marktplatz', engine.locate('Marktplatz'), 'Test', NOW)
    room['incidents'].append(inc)
    for t in range(0, 60, 4):
        engine.run_ai(room, NOW + t)
    roles = [engine.rolle(room['vehicles'][vid]) for vid in inc['assigned']]
    # Allein ohne eigenes Fahrzeug alarmiert die KI nach AAO B 2 (game/aao.py): zuständiger LZ 1 mit HLF 20,
    # LF 20 und KdoW, dazu seine DLK 23/12 und seinen ELW 1; dazu der RTW der Einsatzart.
    assert roles.count('fw') == 2 and roles.count('dlk') == 1 and roles.count('rtw') == 1
    assert roles.count('elw') == 1 and roles.count('kdow') == 1
    dlk = next(vid for vid in inc['assigned'] if engine.rolle(room['vehicles'][vid]) == 'dlk')
    assert dlk.startswith('LZ1-DLK2312')
