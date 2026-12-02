'use strict';
// Einsätze auf der Einsatzkarte: Pin mit Symbol und Name, Farbe nach Lage, Fortschrittsbalken,
// brennende Feuer (Größe nach Brandgröße und Löschfortschritt) und bei VU P-Klemmt eine Unfallszene.
// Daten (Symbol, Kategorie, Brandgröße) kommen vom Server (game/einsaetze.py, Felder im Einsatz).
// Die Pins bleiben zwischen zwei Abfragen bestehen (game.js, mapPin); hier nur Inhalt und Klassen.
const WBEinsatz = (() => {
  const escape = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const LAGE = {wartet: 'noch kein Fahrzeug', anfahrt: 'Anfahrt', arbeit: 'wird abgearbeitet'};
  let ready = false;

  // wartet = noch kein Fahrzeug unterwegs, anfahrt = Fahrzeuge unterwegs, arbeit = vor Ort / Maßnahmen laufen
  function lage(inc, vehicles) {
    const mine = vehicles.filter(v => v.incident === inc.id && inc.assigned.includes(v.id));
    if (inc.working || mine.some(v => v.phase === 'vorort')) return 'arbeit';
    if (mine.some(v => v.phase === 'anfahrt')) return 'anfahrt';
    return 'wartet';
  }

  // Kurzname auf dem Pin: Stichwort ohne Kennung vor dem „·“, z. B. „Gebäudebrand“.
  function name(inc) {
    const text = String(inc.title || '').split('·').pop().trim();
    return text.length > 24 ? text.slice(0, 23) + '…' : text;
  }

  // Brandgröße 0–3, wird mit dem Löschfortschritt kleiner.
  function fireLevel(inc) {
    return Number(inc.fire || 0) * (1 - Math.min(100, inc.progress || 0) / 100);
  }

  function classes(inc, vehicles, selected) {
    const state = lage(inc, vehicles);
    return `pin inc inc-${state} cat-${inc.category || 'th'} size-${inc.size || 'klein'}` +
      `${fireLevel(inc) > 0.05 ? ' burning' : ''}${selected ? ' selected' : ''}`;
  }

  // Fester Inhalt eines Pins (ändert sich nur, wenn sich Stichwort oder Art ändern).
  function inner(inc) {
    const fire = Number(inc.fire || 0) > 0
      ? '<span class="inc-fire" aria-hidden="true"><span class="smoke s1"></span><span class="smoke s2"></span>' +
        '<span class="smoke s3"></span><span class="flame fl1">🔥</span><span class="flame fl2">🔥</span>' +
        '<span class="flame fl3">🔥</span></span>' : '';
    const crash = inc.kind === 'vu_p'
      ? '<span class="inc-crash" aria-hidden="true"><span class="car car-a">🚗</span><span class="car car-b">🚙</span>' +
        '<span class="boom">💥</span><span class="sos">SOS</span><span class="blue b1"></span><span class="blue b2"></span></span>' : '';
    return `${fire}${crash}<span class="inc-badge"><span class="inc-icon">${escape(inc.icon || '❗')}</span>` +
      `<span class="inc-name">${escape(name(inc))}</span></span><span class="inc-bar"><span></span></span>`;
  }

  // Pin aktualisieren; pin.dataset.inner merkt sich den Inhalt, damit Animationen weiterlaufen.
  function update(pin, inc, vehicles, selected) {
    const html = inner(inc);
    if (pin.dataset.inner !== html) {
      pin.innerHTML = html;
      pin.dataset.inner = html;
    }
    const fresh = pin.classList.contains('inc-new');
    pin.className = classes(inc, vehicles, selected) + (fresh ? ' inc-new' : '');
    pin.style.setProperty('--f', fireLevel(inc).toFixed(2));
    pin.style.setProperty('--p', String(Math.round(inc.progress || 0)));
    const label = `${inc.title} – ${inc.address} (${LAGE[lage(inc, vehicles)]})`;
    pin.title = label;
    pin.setAttribute('aria-label', `Einsatz ${label}`);
  }

  // Neu erzeugter Pin: poppt sichtbar auf (nicht beim ersten Laden des Raums).
  function created(pin) {
    if (!ready) return;
    pin.classList.add('inc-new');
    pin.addEventListener('animationend', event => {
      if (event.animationName === 'inc-pop') pin.classList.remove('inc-new');
    });
  }

  // Nach dem ersten Zeichnen aufrufen: ab dann poppen neue Einsätze auf.
  function drawn() {
    ready = true;
  }

  function count(incidents) {
    return incidents.filter(i => !i.closed).length;
  }

  return {lage, classes, inner, update, created, drawn, count};
})();
