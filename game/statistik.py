"""Zähler für die Nutzungsstatistik (ohne Django, damit engine und rooms sie direkt aufrufen können).

Die Spiellogik zählt hier nur hoch; moderation.statistik holt die Werte etwa einmal pro Minute ab und
addiert sie in die Tageszeile (moderation.models.Nutzungstag). Konto-IDs bleiben nur im Speicher, um
aktive Konten je Tag einmal zu zählen; gespeichert wird nur die Anzahl.
"""
import threading
from collections import Counter

FELDER = ('beitritte', 'raeume', 'einsaetze_spieler', 'einsaetze_ki')

_lock = threading.Lock()
_zaehler = Counter()
_konten = set()


def zaehle(feld, anzahl=1):
    with _lock:
        _zaehler[feld] += anzahl


def konto_aktiv(account_id):
    if account_id is None:
        return
    with _lock:
        _konten.add(account_id)


def abholen():
    """(Zähler seit dem letzten Abholen, Konten seit dem letzten Abholen) und leeren."""
    with _lock:
        zaehler, konten = dict(_zaehler), set(_konten)
        _zaehler.clear()
        _konten.clear()
    return zaehler, konten
