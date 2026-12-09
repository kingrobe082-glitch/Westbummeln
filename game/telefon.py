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
