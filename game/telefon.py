"""Telefon: Leitstelle und Gruppenführer rufen zu einem Einsatz simulierte Gesprächspartner an.

Rückfragen beim Anrufer (Lage, Personen, Zufahrt), Aufträge an Polizei, Stadtwerke, Krankenhaus, Objekt-
verantwortliche und Kreisbrandmeister. Die Antworten richten sich nach der Einsatzart und bleiben je Einsatz
gleich (Zufall mit dem Einsatz als Startwert). Aufträge erscheinen zusätzlich im Funk- und Meldungsprotokoll.
"""
import random
import time

from game import einsaetze

PAUSE = 3          # Sekunden je Spieler zwischen zwei Anrufen
VERLAUF_MAX = 12   # gespeicherte Anrufe je Einsatz

# kontakt: (Name, Symbol, {frage: (Fragetext, Auftrag?)})
KONTAKTE = {
    'anrufer': ('Anrufer (Rückruf)', '📱', {
        'lage': ('Was sehen Sie gerade?', False),
        'personen': ('Sind Personen in Gefahr oder verletzt?', False),
        'zugang': ('Wo genau ist es, wie kommen wir hin?', False),
    }),
    'polizei': ('Polizei', '🚓', {
        'sperren': ('Bitte Straße sperren und Verkehr regeln', True),
        'unterstuetzung': ('Bitte Streife zur Einsatzstelle (Absperrung, Ermittlung)', True),
    }),
    'stadtwerke': ('Stadtwerke Westbummeln (Bereitschaft)', '⚡', {
        'strom': ('Bitte Strom im Gebäude/Bereich abschalten', True),
        'gas': ('Bitte Gaszufuhr absperren', True),
        'wasser': ('Bitte Wasserdruck im Netz erhöhen (Löschwasser)', True),
    }),
    'krankenhaus': ('Kreiskrankenhaus · Zentrale Notaufnahme', '🏥', {
        'anmelden': ('Patient voranmelden', True),
        'kapazitaet': ('Wie viele Patienten können Sie aufnehmen?', False),
    }),
    'objekt': ('Hausverwaltung / Objektverantwortlicher', '🔑', {
        'schluessel': ('Bitte mit Schlüssel zur Einsatzstelle kommen', True),
        'auskunft': ('Was ist im Gebäude? Besonderheiten?', False),
    }),
    'kbm': ('Kreisbrandmeister (Rufbereitschaft)', '📟', {
        'lage': ('Lagemeldung durchgeben', True),
        'kraefte': ('Überörtliche Kräfte anfragen', True),
    }),
}

# Rückfragen beim Anrufer je Kategorie der Einsatzart (einsaetze.KATALOG)
_LAGE = {
    'brand': ['Es qualmt immer stärker, jetzt sieht man auch Flammen!', 'Der Rauch ist schwarz und kommt oben raus.',
              'Ich sehe Flammen, es wird nicht weniger.'],
    'bma': ['Hier piept die Anlage im Flur, Rauch sehe ich aber nicht.', 'Es riecht ein bisschen verbrannt, '
            'sonst sehe ich nichts.', 'Die Hupen laufen, die Leute gehen gerade raus.'],
    'th': ['Es ist unverändert, wir warten draußen.', 'Es wird nicht schlimmer, aber allein schaffen wir das nicht.',
           'Hier stehen schon ein paar Schaulustige rum.'],
    'vu': ['Zwei Autos sind ineinander, eins steht quer auf der Fahrbahn.', 'Es läuft etwas aus, '
           'riecht nach Benzin.', 'Die Leute stehen am Rand, ein Auto qualmt etwas.'],
    'rd': ['Er ist wach, aber ganz blass und schwitzt.', 'Es geht ihr schlechter, sie redet kaum noch.',
           'Er sitzt jetzt, ist aber ganz durcheinander.'],
}
_PERSONEN = {
    'gebaeude_mig': 'Ja! Im zweiten Stock ist noch jemand, wir hören Rufe am Fenster!',
    'vu_p': 'Ja, ein Fahrer ist eingeklemmt und kommt nicht raus! Er ist ansprechbar.',
    'manv': 'Ja, viele! Im Bus sind bestimmt zwanzig Leute, einige bluten.',
    'abc': 'Zwei Arbeiter klagen über Augenbrennen und Husten.',
    'p_tuer': 'Die alte Dame da drin antwortet nur ganz leise, wir kommen nicht rein.',
    'rd_rea': 'Er atmet nicht! Mein Nachbar drückt schon auf die Brust.',
    'rd_geburt': 'Die Wehen kommen jetzt alle zwei Minuten!',
    'vu': 'Ja, eine Frau sitzt noch im Auto und hat Schmerzen am Nacken.',
}
_PERSONEN_ALLGEMEIN = {
    'brand': ['Nein, alle sind draußen – soweit ich weiß.', 'Ich glaube, alle sind raus, sicher bin ich nicht.'],
    'bma': ['Nein, das Gebäude wird gerade geräumt.'],
    'th': ['Nein, verletzt ist niemand.'],
    'vu': ['Einer hat Schmerzen am Nacken, läuft aber herum.', 'Eine Frau sitzt noch im Auto und hat Schmerzen.'],
    'rd': ['Nur er, sonst niemand.', 'Ich bin bei ihr, sonst ist niemand verletzt.'],
}
_ZUGANG = ['Kommen Sie von der Hauptstraße, ich stehe an der Einfahrt und winke.',
           'Die Hausnummer ist schlecht zu sehen – ich schalte das Licht an und warte vorne.',
           'Fahren Sie bis zum Ende durch, die Zufahrt ist frei.', 'Hinter dem Haus, über den Hof. Das Tor ist offen.']


def kontakte():
    """Liste für das Frontend."""
    return [{'key': key, 'name': name, 'icon': icon,
             'fragen': [{'key': f, 'text': text, 'auftrag': auftrag} for f, (text, auftrag) in fragen.items()]}
            for key, (name, icon, fragen) in KONTAKTE.items()]


def _rng(inc, kontakt, frage):
    return random.Random(f'{inc["id"]}:{kontakt}:{frage}')


def antwort(inc, kontakt, frage):
    """Antworttext des Gesprächspartners."""
    kind = einsaetze.art(inc)
    kategorie = einsaetze.KATALOG[kind][1]
    gross = einsaetze.KATALOG[kind][2] == einsaetze.GROSS
    rng = _rng(inc, kontakt, frage)
    ort = inc.get('address') or 'Einsatzstelle'
    if kontakt == 'anrufer':
        if frage == 'lage':
            return rng.choice(_LAGE[kategorie])
        if frage == 'personen':
            return _PERSONEN.get(kind) or rng.choice(_PERSONEN_ALLGEMEIN[kategorie])
        return rng.choice(_ZUGANG)
    if kontakt == 'polizei':
        minuten = rng.randint(4, 12)
        if frage == 'sperren':
            return f'Verstanden, wir sperren die {ort}. Streife ist in etwa {minuten} Minuten vor Ort.'
        return f'Geht klar, eine Streife fährt zur {ort}, Ankunft in etwa {minuten} Minuten.'
    if kontakt == 'stadtwerke':
        minuten = rng.randint(15, 35)
        if frage == 'wasser':
            return 'Wir fahren den Druck im Netz hoch, in etwa fünf Minuten haben Sie mehr Wasser am Hydranten.'
        was = 'den Strom' if frage == 'strom' else 'das Gas'
        return f'Bereitschaftsdienst ist informiert und kommt in etwa {minuten} Minuten, um {was} abzuschalten.'
    if kontakt == 'krankenhaus':
        if frage == 'anmelden':
            raum = 'Schockraum ist frei' if kategorie in ('vu', 'rd') and gross else 'Notaufnahme ist bereit'
            return f'Danke für die Voranmeldung – {raum}, bringen Sie den Patienten.'
        frei = rng.randint(2, 4) if gross else rng.randint(3, 6)
        return f'Wir können gerade {frei} Patienten aufnehmen, davon einen im Schockraum.'
    if kontakt == 'objekt':
        if frage == 'schluessel':
            return f'Ich mache mich auf den Weg zur {ort}, in etwa {rng.randint(10, 20)} Minuten bin ich da.'
        return rng.choice(['Im Keller lagern Farben und Lacke, oben sind Wohnungen.',
                           'Es ist ein normales Wohnhaus, Gasanschluss im Keller.',
                           'Im Erdgeschoss ist ein Laden, die Wohnungen darüber sind bewohnt.'])
    if frage == 'kraefte':
        if gross:
            return 'Verstanden, ich fordere Kräfte aus dem Kreis an und komme selbst zur Einsatzstelle.'
        return 'Das schaffen Ihre Kräfte vor Ort. Melden Sie sich, wenn die Lage größer wird.'
    return 'Danke für die Lagemeldung, ich bin informiert.' + (' Ich komme zur Einsatzstelle.' if gross else '')


def anrufen(r, p, inc, kontakt, frage, now):
    """Führt den Anruf aus, speichert ihn am Einsatz und gibt den Verlaufseintrag zurück."""
    if kontakt not in KONTAKTE:
        raise ValueError('Unbekannter Gesprächspartner')
    name, icon, fragen = KONTAKTE[kontakt]
    if frage not in fragen:
        raise ValueError('Unbekannte Frage')
    if now - p.get('anruf_at', -PAUSE) < PAUSE:
        raise ValueError('Die Leitung ist noch belegt – einen Moment bitte')
    p['anruf_at'] = now
    text, auftrag = fragen[frage]
    eintrag = {'zeit': time.strftime('%H:%M:%S'), 'von': p['name'], 'kontakt': kontakt, 'name': name, 'icon': icon,
               'frage': text, 'antwort': antwort(inc, kontakt, frage), 'auftrag': auftrag}
    inc['anrufe'] = [*inc.get('anrufe', []), eintrag][-VERLAUF_MAX:]
    return eintrag


# ------------------------------------------------------------------ Übungsnotrufe
# Sitzt ein Spieler in der Leitstelle, entstehen Einsätze nicht von selbst: Notrufe gehen ein. Die Leitstelle nimmt
# an, wählt vorbereitete Fragen (die Antwort entsteht erst beim Fragen, im Zustand steht nur Gefragtes), notiert und
# legt aus dem Gespräch den Einsatz an. Das Gespräch landet im Verlauf („Einsatztagebuch“) des Einsatzes.
NOTRUF_LEITUNGEN = 5      # höchstens so viele Notrufe gleichzeitig
NOTRUF_WARTEN = 120       # Sekunden Klingeln, dann legt der Anrufer auf
NOTRUF_BEHALTEN = 10      # beendete Notrufe in der Liste (für den Verlauf)
FEHLANRUF_ANTEIL = .1     # Anteil Fehlanrufe (Hosentasche, verwählt): richtig ist Auflegen
NOTIZ_MAX = 500

NOTRUF_FRAGEN = {
    'wo': 'Wo genau ist der Notfallort?',
    'was': 'Was ist passiert?',
    'personen': 'Sind Personen verletzt oder in Gefahr?',
    'gefahr': 'Gibt es Gefahren – Rauch, Gas, Strom, Verkehr?',
    'wer': 'Wie ist Ihr Name, und wo sind Sie gerade?',
}
NAMEN = ['Petra Schulz', 'Ahmet Yilmaz', 'Jürgen Becker', 'Lena Hoffmann', 'Marco Rossi', 'Sabine Krüger',
         'Tim Wagner', 'Olga Petrowa', 'Heinz Lehmann', 'Mia Schneider', 'Karl Weber', 'Aylin Demir']
_ORT_DETAIL = ['direkt vor Hausnummer {n}', 'Hausnummer {n}, hinten im Hof', 'an der Ecke, Hausnummer {n}',
               'gegenüber vom Bäcker, Nummer {n}', 'Hausnummer {n}, das gelbe Haus']
# kind → (was der Anrufer sagt, kurzes Meldebild für das Einsatzformular)
NOTRUF_WAS = {
    'p_tuer': ('Meine Nachbarin macht nicht auf, ich höre sie drinnen leise rufen!', 'Person hinter Tür'),
    'tuer': ('Ich habe mich ausgesperrt, auf dem Herd steht noch ein Topf.', 'Türöffnung'),
    'trage': ('Mein Mann ist zu schwer, wir bekommen ihn nicht die Treppe runter.', 'Tragehilfe'),
    'oel': ('Hier ist eine lange Ölspur auf der Straße, die Autos rutschen!', 'Ölspur'),
    'bma': ('Bei uns im Betrieb ist die Brandmeldeanlage losgegangen.', 'Brandmeldeanlage ausgelöst'),
    'rauchmelder': ('In der Wohnung nebenan piept seit Minuten ein Rauchmelder.', 'Heimrauchmelder'),
    'wasser': ('Bei uns läuft Wasser aus der Decke, der Keller steht schon unter Wasser!', 'Wasserschaden'),
    'baum': ('Ein Baum ist umgestürzt und liegt quer über der Straße.', 'Baum auf Fahrbahn'),
    'muell': ('Hier brennt eine Mülltonne!', 'Mülltonne brennt'),
    'klein': ('Hier brennt eine Hecke, das Feuer ist noch klein.', 'Kleinbrand'),
    'gas': ('Im Treppenhaus riecht es ganz stark nach Gas!', 'Gasgeruch'),
    'tier': ('Eine Katze sitzt seit Stunden oben im Baum und kommt nicht runter.', 'Tier in Notlage'),
    'veg': ('Die Böschung an der Straße brennt!', 'Böschungsbrand'),
    'fahrzeugbrand': ('Ein Auto brennt auf dem Parkplatz, da kommen Flammen aus der Motorhaube!', 'Pkw-Brand'),
    'kamin': ('Aus unserem Schornstein schlagen Funken und Flammen!', 'Kaminbrand'),
    'vu': ('Hier sind zwei Autos zusammengestoßen, eine Frau hat Schmerzen.', 'Verkehrsunfall mit Verletzten'),
    'vu_ohne': ('Zwei Autos sind aneinander, verletzt ist keiner, aber es läuft was aus.', 'Verkehrsunfall'),
    'gebaeude': ('Aus einer Wohnung im ersten Stock kommt dichter Rauch!', 'Wohnungsbrand'),
    'gebaeude_mig': ('Es brennt im Haus, und oben am Fenster ruft noch jemand!', 'Wohnungsbrand, Person in Gefahr'),
    'dachstuhl': ('Der Dachstuhl brennt, die Flammen schlagen schon durchs Dach!', 'Dachstuhlbrand'),
    'gewerbe': ('Die Lagerhalle hier brennt, riesige Rauchwolke!', 'Brand Lagerhalle'),
    'wald': ('Am Waldrand brennt es auf großer Fläche, der Wind treibt es weiter!', 'Waldbrand'),
    'vu_p': ('Unfall! Ein Auto ist gegen den Baum, der Fahrer ist eingeklemmt!', 'VU, Person eingeklemmt'),
    'abc': ('Ein Lkw hat Fässer verloren, da läuft eine stinkende Flüssigkeit aus!', 'Gefahrgutunfall'),
    'manv': ('Ein Bus ist umgekippt, hier sind ganz viele Verletzte!', 'Busunfall, viele Verletzte'),
    'rd_int': ('Meinem Vater geht es schlecht, er ist ganz blass und schwitzt.', 'Internistischer Notfall'),
    'rd_atem': ('Meine Mutter bekommt keine Luft mehr!', 'Atemnot'),
    'rd_krampf': ('Mein Sohn krampft, er zuckt am ganzen Körper!', 'Krampfanfall'),
    'rd_zucker': ('Mein Mann ist Diabetiker und ganz verwirrt, er zittert.', 'Unterzuckerung'),
    'rd_na': ('Hier liegt ein Mann auf dem Boden und reagiert nicht!', 'Bewusstlose Person'),
    'rd_brust': ('Ich habe starke Schmerzen in der Brust, es zieht in den linken Arm.', 'Brustschmerz'),
    'rd_rea': ('Mein Mann ist umgefallen und atmet nicht mehr!', 'Reanimation'),
    'rd_schlag': ('Meine Frau kann plötzlich nicht mehr richtig sprechen, der Mund hängt!', 'Verdacht Schlaganfall'),
    'rd_sturz': ('Meine Oma ist gestürzt und kommt nicht mehr hoch, die Hüfte tut weh.', 'Sturz'),
    'rd_schnitt': ('Ich habe mich mit dem Messer tief geschnitten, es blutet stark.', 'Schnittverletzung'),
    'rd_trauma': ('Ein Arbeiter ist vom Gerüst gefallen, bestimmt fünf Meter!', 'Sturz aus großer Höhe'),
    'rd_geburt': ('Meine Frau bekommt das Baby, die Wehen sind ganz kurz hintereinander!', 'Einsetzende Geburt'),
    'rd_gyn': ('Ich bin schwanger und blute plötzlich stark.', 'Blutung in der Schwangerschaft'),
    'rd_kind': ('Mein Kind ist vom Klettergerüst gefallen und weint, der Arm ist ganz schief.', 'Verletztes Kind'),
    'rd_kind_na': ('Mein Baby atmet ganz schwer und pfeift beim Atmen!', 'Kind mit Atemnot'),
}
_GEFAHR_ART = {
    'gas': 'Es riecht im ganzen Haus nach Gas, die Leute stehen schon draußen.',
    'oel': 'Ja, die Autos rutschen, eins ist schon fast in den Graben.',
    'baum': 'Der Baum hängt in der Stromleitung, glaube ich.',
    'wasser': 'Das Wasser steht schon am Stromkasten im Keller!',
    'abc': 'Ja, es stinkt beißend, mir brennen die Augen.',
    'vu_ohne': 'Es läuft Öl oder Benzin aus, der Verkehr staut sich.',
    'vu': 'Es läuft etwas aus, und hinten staut sich der Verkehr.',
    'vu_p': 'Das Auto qualmt vorne ein bisschen!',
    'manv': 'Der Bus liegt auf der Seite, es riecht nach Diesel.',
}
_GEFAHR_KATEGORIE = {
    'brand': ['Der Rauch zieht schon ins Treppenhaus.', 'Es wird immer mehr Rauch, die Flammen werden größer.'],
    'bma': ['Rauch sehe ich keinen, nur die Hupen laufen.'],
    'th': ['Nein, eine Gefahr sehe ich nicht.'],
    'vu': ['Der Verkehr staut sich, es ist unübersichtlich.'],
    'rd': ['Nein, Gefahr gibt es hier keine.'],
}
FEHL_ANTWORT = {
    'wo': 'Hallo? … Oh! Entschuldigung, das Handy hat in der Hosentasche gewählt.',
    'was': 'Nichts, gar nichts – ich habe mich verwählt, tut mir leid.',
    'personen': 'Nein, hier ist alles in Ordnung.',
    'gefahr': 'Nein, wirklich, es ist nichts passiert.',
    'wer': 'Ich bin {name} … ich lege jetzt auf, Entschuldigung!',
}


def _notruf_rng(n, frage):
    return random.Random(f'{n["seed"]}:{frage}')


def notruf_antwort(n, frage):
    """Antwort des Anrufers; Fehlanruf, wenn kind None ist."""
    rng = _notruf_rng(n, frage)
    if n['kind'] is None:
        return FEHL_ANTWORT[frage].format(name=n['name'])
    kind = n['kind']
    kategorie = einsaetze.KATALOG[kind][1]
    if frage == 'wo':
        return f'{n["ort"]}, ' + rng.choice(_ORT_DETAIL).format(n=rng.randint(2, 48)) + '!'
    if frage == 'was':
        return NOTRUF_WAS.get(kind, ('Hier ist etwas passiert, kommen Sie schnell!', ''))[0]
    if frage == 'personen':
        return _PERSONEN.get(kind) or rng.choice(_PERSONEN_ALLGEMEIN[kategorie])
    if frage == 'gefahr':
        return _GEFAHR_ART.get(kind) or rng.choice(_GEFAHR_KATEGORIE[kategorie])
    return f'Mein Name ist {n["name"]}. ' + rng.choice(['Ich stehe direkt davor.', 'Ich bin gleich nebenan.',
                                                          'Ich warte vorne an der Straße und winke.'])


def notruf_neu(r, szenario, rng, now):
    """Neuer klingelnder Notruf aus einem KI-Szenario (Titel, Ort, x, y)."""
    title, ort, x, y = szenario
    aktiv = [n for n in r.get('notrufe', []) if n['state'] != 'beendet']
    frei = [nr for nr in range(1, NOTRUF_LEITUNGEN + 1) if nr not in {n['leitung'] for n in aktiv}]
    fehl = rng.random() < FEHLANRUF_ANTEIL
    n = {'id': f'{rng.getrandbits(32):08x}', 'state': 'klingelt', 'seit': now, 'zeit': time.strftime('%H:%M:%S'),
         'leitung': frei[0], 'kind': None if fehl else einsaetze.einordnen(title), 'title': title, 'ort': ort,
         'pos': [x, y], 'seed': rng.getrandbits(32), 'name': rng.choice(NAMEN), 'antworten': [], 'bei': None}
    r['notrufe'] = [*r.get('notrufe', []), n]
    return n


def notruf_finden(r, notruf_id, *states):
    n = next((n for n in r.get('notrufe', []) if n['id'] == str(notruf_id or '')), None)
    if not n or (states and n['state'] not in states):
        raise ValueError('Der Notruf ist nicht mehr in der Leitung')
    return n


def notruf_beenden(r, n, ergebnis, now):
    n.update(state='beendet', ergebnis=ergebnis, ende=now)
    beendet = [x for x in r['notrufe'] if x['state'] == 'beendet']
    weg = {id(x) for x in beendet[:-NOTRUF_BEHALTEN]}
    r['notrufe'] = [x for x in r['notrufe'] if id(x) not in weg]


def notruf_annehmen(r, pid, notruf_id, now):
    n = notruf_finden(r, notruf_id, 'klingelt')
    if any(x['state'] == 'gespraech' and x['bei'] == pid for x in r.get('notrufe', [])):
        raise ValueError('Du führst schon ein Gespräch – erst den Einsatz anlegen oder auflegen')
    n.update(state='gespraech', bei=pid, angenommen=now)
    return n


def notruf_fragen(r, pid, notruf_id, frage):
    n = notruf_finden(r, notruf_id, 'gespraech')
    if n['bei'] != pid:
        raise ValueError('Dieses Gespräch führt jemand anderes')
    if frage not in NOTRUF_FRAGEN:
        raise ValueError('Unbekannte Frage')
    if not any(a['frage'] == frage for a in n['antworten']):
        n['antworten'].append({'frage': frage, 'text': NOTRUF_FRAGEN[frage], 'antwort': notruf_antwort(n, frage),
                               'zeit': time.strftime('%H:%M:%S')})
    return n


def notruf_ins_tagebuch(n, inc, von, notiz):
    """Gespräch und Notiz als Verlauf an den neuen Einsatz."""
    eintraege = [{'zeit': a['zeit'], 'von': von, 'kontakt': 'notruf', 'name': f'Notruf · {n["name"]}', 'icon': '🚨',
                  'frage': a['text'], 'antwort': a['antwort'], 'auftrag': False} for a in n['antworten']]
    notiz = str(notiz or '').strip()[:NOTIZ_MAX]
    if notiz:
        eintraege.append({'zeit': time.strftime('%H:%M:%S'), 'von': von, 'kontakt': 'notiz', 'name': 'Notiz',
                          'icon': '📝', 'frage': 'Gesprächsnotiz', 'antwort': notiz, 'auftrag': False})
    inc['anrufe'] = [*inc.get('anrufe', []), *eintraege][-VERLAUF_MAX:]
    if any(a['frage'] == 'wer' for a in n['antworten']):
        inc['melder'] = n['name']


def notrufe_snapshot(r, now, spieler):
    """Laufende Notrufe für das Frontend – ohne Szenario, nur was gefragt wurde."""
    liste = []
    for n in r.get('notrufe', []):
        if n['state'] == 'beendet':
            continue
        gefragt = {a['frage'] for a in n['antworten']}
        eintrag = {'id': n['id'], 'state': n['state'], 'zeit': n['zeit'], 'seit': n['seit'], 'leitung': n['leitung'],
                   'bei': n['bei'], 'bei_name': spieler.get(n['bei']), 'antworten': n['antworten']}
        if 'wo' in gefragt and n['kind'] is not None:
            eintrag['ort'] = n['ort']
        if 'was' in gefragt and n['kind'] is not None:
            eintrag['meldebild'] = NOTRUF_WAS.get(n['kind'], ('', ''))[1]
        if 'wer' in gefragt:
            eintrag['name'] = n['name']
        liste.append(eintrag)
    return liste
