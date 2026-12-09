"""Telefon: Rückfragen und Aufträge zu einem Einsatz (Aktion „anruf“)."""
import pytest

from game import engine, telefon

NOW = 1_000_000.0


def join(r, account, name):
    return engine.handle(r, {'action': 'join'}, account, name, False, NOW)['id']


def act(r, pid, account, action, now=NOW, **data):
    return engine.handle(r, {'action': action, 'id': pid, **data}, account, 'x', False, now)


@pytest.fixture
def raum():
    r = engine.new_room('TEL000')
    r['weather_mode'] = 'manual'
    r['ai_last'] = 10 ** 12
    ls, gf, gast = join(r, 1, 'Anna'), join(r, 2, 'Ben'), join(r, 3, 'Cleo')
    act(r, ls, 1, 'take_ls')
    act(r, gf, 2, 'claim', vehicle='LZ3-HLF20-1')
    act(r, ls, 1, 'incident', title='B 2 Y · Wohnungsbrand', address='Hauptstraße', vehicles=['LZ3-HLF20-1'])
    return r, ls, gf, gast, r['incidents'][-1]


def test_rueckfrage_beim_anrufer(raum):
    r, ls, _, _, inc = raum
    radio = len(r['radio'])
    state = act(r, ls, 1, 'anruf', incident=inc['id'], kontakt='anrufer', frage='personen')['state']
    anruf = inc['anrufe'][-1]
    assert anruf['von'] == 'Anna' and anruf['name'] == 'Anrufer (Rückruf)'
    assert 'zweiten Stock' in anruf['antwort']  # B 2 Y: Menschenleben in Gefahr
    assert next(i for i in state['incidents'] if i['id'] == inc['id'])['anrufe'][-1] == anruf
    assert len(r['radio']) == radio  # Rückfragen stehen nicht im Funkprotokoll


def test_auftrag_an_die_polizei_steht_im_protokoll(raum):
    r, ls, _, _, inc = raum
    act(r, ls, 1, 'anruf', incident=inc['id'], kontakt='polizei', frage='sperren')
    eintrag = r['radio'][-1]
    assert eintrag['kind'] == 'telefon' and 'Polizei' in eintrag['message'] and 'Hauptstraße' in eintrag['message']


def test_gf_des_einsatzes_darf_telefonieren_andere_nicht(raum):
    r, _, gf, gast, inc = raum
    act(r, gf, 2, 'anruf', incident=inc['id'], kontakt='stadtwerke', frage='strom')
    assert inc['anrufe'][-1]['von'] == 'Ben'
    with pytest.raises(ValueError, match='Telefonieren können'):
        act(r, gast, 3, 'anruf', incident=inc['id'], kontakt='anrufer', frage='lage')


def test_pause_zwischen_anrufen_und_pruefung(raum):
    r, ls, _, _, inc = raum
    act(r, ls, 1, 'anruf', incident=inc['id'], kontakt='anrufer', frage='lage')
    with pytest.raises(ValueError, match='belegt'):
        act(r, ls, 1, 'anruf', now=NOW + 1, incident=inc['id'], kontakt='anrufer', frage='zugang')
    later = NOW + telefon.PAUSE
    with pytest.raises(ValueError, match='Gesprächspartner'):
        act(r, ls, 1, 'anruf', now=later, incident=inc['id'], kontakt='papst', frage='lage')
    with pytest.raises(ValueError, match='Frage'):
        act(r, ls, 1, 'anruf', now=later, incident=inc['id'], kontakt='polizei', frage='lage')
    with pytest.raises(ValueError, match='nicht verfügbar'):
        act(r, ls, 1, 'anruf', now=later, incident='gibtsnicht', kontakt='anrufer', frage='lage')


def test_verlauf_ist_begrenzt_und_antworten_bleiben_gleich(raum):
    r, ls, _, _, inc = raum
    for n in range(telefon.VERLAUF_MAX + 3):
        act(r, ls, 1, 'anruf', now=NOW + n * telefon.PAUSE, incident=inc['id'], kontakt='anrufer', frage='lage')
    assert len(inc['anrufe']) == telefon.VERLAUF_MAX
    assert len({a['antwort'] for a in inc['anrufe']}) == 1


@pytest.mark.parametrize('kontakt', telefon.KONTAKTE)
def test_alle_fragen_haben_antworten_fuer_alle_einsatzarten(kontakt):
    from game import einsaetze
    for kind in einsaetze.KATALOG:
        inc = {'id': 'x', 'kind': kind, 'title': einsaetze.KATALOG[kind][0], 'address': 'Marktplatz'}
        for frage in telefon.KONTAKTE[kontakt][2]:
            assert telefon.antwort(inc, kontakt, frage)


def test_kontakte_fuer_das_frontend():
    liste = telefon.kontakte()
    assert [k['key'] for k in liste][:2] == ['anrufer', 'polizei']
    assert all(k['fragen'] for k in liste)


def test_stadtwerke_antworten_grammatisch():
    inc = {'id': 'x', 'kind': 'gebaeude', 'title': 'B 2 · Gebäudebrand', 'address': 'Marktplatz'}
    assert 'um den Strom abzuschalten' in telefon.antwort(inc, 'stadtwerke', 'strom')
    assert 'um das Gas abzuschalten' in telefon.antwort(inc, 'stadtwerke', 'gas')
