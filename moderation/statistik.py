"""Nutzungsstatistik für Admins: Wie kommt das Spiel an?

Zwei Quellen:
- Konten (rückwirkend): Registrierungen je Tag, Anmeldeart, letzte Anmeldung, laufende Sperren.
- Tageszeilen (Nutzungstag, ab Einführung dieser Statistik): aktive Konten, höchste Zahl gleichzeitig
  online, Raumbeitritte, neue Räume, Einsätze von Spielern und der KI. Die Spiellogik zählt in
  game.statistik; speichern() schreibt höchstens einmal pro SPEICHERN_ALLE Sekunden (nach einer Anfrage).

Aktive Konten je Tag: Die Konto-IDs des Tages liegen nur im Speicher. Nach einem Neustart zählt der Tag neu
weiter, gespeichert bleibt der höhere Wert – die Zahl kann dann etwas zu niedrig sein, nie zu hoch.
"""
import threading
import time
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from game import rooms
from game import statistik as zaehler
from moderation.bans import local_time
from moderation.models import Ban, Nutzungstag

SPEICHERN_ALLE = 60
TAGE = 30

_lock = threading.Lock()
_zuletzt = None
_tag = None
_tag_konten = set()


def heute():
    return local_time(timezone.now()).date()


def _online_konten():
    now = time.time()
    with rooms.lock:
        return {p['account'] for r in rooms.rooms.values() for p in r['players'].values()
                if now - p['last'] <= rooms.engine.OFFLINE_TIMEOUT and p['account'] is not None}


def speichern(force=False, now=None):
    """Zähler in die Tageszeile von heute übernehmen (ohne Aktivität nur mit force). True, wenn geschrieben wurde."""
    global _zuletzt, _tag, _tag_konten
    now = time.monotonic() if now is None else now
    with _lock:
        if not force and _zuletzt is not None and now - _zuletzt < SPEICHERN_ALLE:
            return False
        _zuletzt = now
        datum = heute()
        if datum != _tag:
            _tag, _tag_konten = datum, set()
        werte, konten = zaehler.abholen()
        online = _online_konten()
        _tag_konten |= konten | online
        aktive = len(_tag_konten)
    if not any(werte.values()) and not aktive and not force:
        return False  # nichts los: keine Datenbankanfrage
    with transaction.atomic():
        tag, _ = Nutzungstag.objects.select_for_update().get_or_create(datum=datum)
        Nutzungstag.objects.filter(pk=tag.pk).update(**{f: F(f) + werte.get(f, 0) for f in zaehler.FELDER})
        tag.refresh_from_db()
        tag.aktive_konten = max(tag.aktive_konten, aktive)
        tag.spitze_online = max(tag.spitze_online, len(online))
        tag.save(update_fields=['aktive_konten', 'spitze_online'])
    return True


def zuruecksetzen():
    """Zähler und Tagesstand im Speicher leeren (für Tests)."""
    global _zuletzt, _tag, _tag_konten
    zaehler.abholen()
    with _lock:
        _zuletzt, _tag, _tag_konten = None, None, set()


def _anteil(teil, ganz):
    return round(100 * teil / ganz) if ganz else 0


def bericht(tage=TAGE):
    """Alle Zahlen für die Statistik-Ansicht. Keine Namen, keine Konto-IDs."""
    speichern(force=True)
    jetzt = timezone.now()
    letzter = heute()
    erster = letzter - timedelta(days=tage - 1)
    users = get_user_model().objects.all()
    gesamt = users.count()

    neu = dict.fromkeys((erster + timedelta(days=i) for i in range(tage)), 0)
    for joined in users.filter(date_joined__gte=jetzt - timedelta(days=tage + 1)).values_list('date_joined', flat=True):
        datum = local_time(joined).date()
        if datum in neu:
            neu[datum] += 1
    zeilen = {t.datum: t for t in Nutzungstag.objects.filter(datum__gte=erster)}
    verlauf = []
    for datum, anzahl in neu.items():
        tag = zeilen.get(datum)
        verlauf.append({
            'datum': datum.isoformat(),
            'neueKonten': anzahl,
            'aktiveKonten': tag.aktive_konten if tag else None,
            'spitzeOnline': tag.spitze_online if tag else None,
            'beitritte': tag.beitritte if tag else None,
            'raeume': tag.raeume if tag else None,
            'einsaetzeSpieler': tag.einsaetze_spieler if tag else None,
            'einsaetzeKi': tag.einsaetze_ki if tag else None,
        })

    angemeldet = users.exclude(last_login=None)
    wieder = angemeldet.filter(last_login__gte=F('date_joined') + timedelta(days=1)).count()
    erfasst = Nutzungstag.objects.order_by('datum').values_list('datum', flat=True).first()
    return {
        'konten': {
            'gesamt': gesamt,
            'neu7': users.filter(date_joined__gte=jetzt - timedelta(days=7)).count(),
            'neu30': users.filter(date_joined__gte=jetzt - timedelta(days=30)).count(),
            'angemeldet7': angemeldet.filter(last_login__gte=jetzt - timedelta(days=7)).count(),
            'angemeldet30': angemeldet.filter(last_login__gte=jetzt - timedelta(days=30)).count(),
            'wiedergekommen': wieder,
            'wiedergekommenProzent': _anteil(wieder, gesamt),
            'passwort': users.exclude(password__startswith='!').count(),
            'google': users.exclude(google_sub=None).count(),
            'discord': users.exclude(discord_sub=None).count(),
            'gesperrt': Ban.objects.active().values('user').distinct().count(),
        },
        'jetzt': rooms.activity(),
        'verlauf': verlauf,
        'erfasstSeit': erfasst.isoformat() if erfasst else None,
    }
