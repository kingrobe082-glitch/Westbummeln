from game import engine


def kdows(r):
    return [v for v in r['vehicles'].values() if v['kind'] in ('KdoW', 'KdoW Drohne')]


def test_kdow_hat_drei_sitze():
    r = engine.new_room('KDOW01', seed=1)
    assert kdows(r)
    assert all(v['seats'] == 3 for v in kdows(r))


def test_gespeicherter_raum_mit_altem_standard_wird_umgestellt():
    r = engine.new_room('KDOW02', seed=1)
    alle = kdows(r)
    for v in alle:
        v['seats'] = 4
    alle[0]['seats'] = 2  # selbst eingestellt: bleibt
    del r['sitze_stand']
    engine.sync_fleet(r)
    assert alle[0]['seats'] == 2
    assert all(v['seats'] == 3 for v in alle[1:])
    assert r['sitze_stand'] == engine.SITZE_STAND


def test_umstellung_nur_einmal():
    r = engine.new_room('KDOW03', seed=1)
    v = kdows(r)[0]
    v['seats'] = 4  # nach der Umstellung bewusst wieder 4
    engine.sync_fleet(r)
    assert v['seats'] == 4


def test_tlf_haben_sechs_sitze():
    r = engine.new_room('TLF001', seed=1)
    tlf = [v for v in r['vehicles'].values() if v['kind'].startswith('TLF')]
    assert tlf
    assert all(v['seats'] == 6 for v in tlf)


def test_gespeicherter_tlf_w_wird_umgestellt():
    r = engine.new_room('TLF002', seed=1)
    tlfw = [v for v in r['vehicles'].values() if v['kind'] == 'TLF-W']
    for v in tlfw:
        v['seats'] = 3
    del r['sitze_stand']
    engine.sync_fleet(r)
    assert all(v['seats'] == 6 for v in tlfw)
