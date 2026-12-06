"""Einsatzbereiche neu berechnen: je Einsatzort die zwei Löschzüge mit der kürzesten Fahrt.

Aufruf im Projektordner:  .venv\\Scripts\\python tools\\einsatzbereiche.py
Gibt die Tabelle für game/aao.py (EINSATZBEREICHE) und eine lesbare Übersicht aus. Mit Fahrzeit nach Straßenart
(strassen.plan, ab PR #42), sonst nach Weglänge (strassen.route).

Ausgleich: Jeder Löschzug bekommt mindestens MINDEST Orte. Ein Löschzug mit zu wenigen Orten übernimmt Orte, bei
denen er höchstens TOLERANZ Sekunden langsamer ist als der schnellste – aber nur von einem Löschzug, der dann
noch mehr Orte hat als er. Der bisher zuständige Löschzug wird dort Nachbar.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from game import aao, engine, strassen  # noqa: E402

try:  # Wachen-Standorte der echten Flotte, sonst die alten aus der Spiellogik
    from game import flotte  # noqa: E402
    STANDORTE = {e: d['pos'] for e, d in flotte.EINHEITEN.items() if e in aao.LOESCHZUEGE}
except ImportError:
    STANDORTE = {f'LZ{n}': pos for n, pos in engine.BASE.items()}


def fahrt(start, ziel):
    if hasattr(strassen, 'plan'):
        return strassen.plan(start, ziel)[1][-1], 's'
    return strassen.length(strassen.route(start, ziel)), ' Einheiten'


MINDEST = 3
TOLERANZ = 1.5


def ausgleichen(zeiten, tabelle):
    """Orte an Löschzüge mit zu wenigen Orten abgeben (siehe Modulbeschreibung). Ändert tabelle."""
    def anzahl(lz):
        return sum(1 for zust, _ in tabelle.values() if zust == lz)

    for lz in sorted(STANDORTE):
        while anzahl(lz) < MINDEST:
            kandidaten = sorted(
                (zeiten[name][lz] - zeiten[name][zust], name) for name, (zust, _) in tabelle.items()
                if zust != lz and zeiten[name][lz] - zeiten[name][zust] <= TOLERANZ
                and anzahl(zust) - 1 > anzahl(lz))
            if not kandidaten:
                break
            name = kandidaten[0][1]
            tabelle[name] = (lz, tabelle[name][0])


def main():
    zeilen, tabelle, zeiten = [], {}, {}
    for name, x, y in engine.PLACES:
        zeiten[name] = {lz: fahrt(pos, (x, y))[0] for lz, pos in STANDORTE.items()}
        werte = sorted((t, lz) for lz, t in zeiten[name].items())
        tabelle[name] = (werte[0][1], werte[1][1])
    ausgleichen(zeiten, tabelle)
    for name, (lz1, lz2) in tabelle.items():
        zeilen.append(f'| {name} | {aao.kurz(lz1)} ({zeiten[name][lz1]:.1f}) '
                      f'| {aao.kurz(lz2)} ({zeiten[name][lz2]:.1f}) |')
    print('EINSATZBEREICHE = {')
    for name, (lz1, lz2) in tabelle.items():
        print(f"    '{name}': ('{lz1}', '{lz2}'),")
    print('}\n')
    print('| Ort | zuständig | Nachbar |\n|---|---|---|')
    print('\n'.join(zeilen))
    if tabelle != aao.EINSATZBEREICHE:
        print('\nAchtung: weicht von game/aao.py ab.')


if __name__ == '__main__':
    main()
