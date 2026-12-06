'use strict';
// Zoom und Verschieben der Einsatzkarte: Mausrad, Tasten (+ − ⟲), Ziehen, Doppelklick, Zwei-Finger-Zoom, Vollbild.
// Gezoomt wird #mapStage (Kartenbild, Wetter, Pins) über Breite/Höhe/Position statt transform: So bleiben
// Pins und Fahrzeuge gleich groß und ihre Positionen in % stimmen weiter. Danach ordnet WBFahrzeuge.layout
// die Fahrzeuge neu an (ihre Versätze sind in Pixeln).
const WBZoom = (() => {
  const MIN = 1, MAX = 5, STEP = 1.35, DRAG = 6;
  // Sichtbarer Ausschnitt des Kartenbildes (Anteile): ohne die gedruckte Legende links und ohne den
  // Rahmen mit den Planquadrat-Zahlen oben/unten und den Buchstaben links/rechts. Das Bild selbst bleibt
  // unverändert, damit alle Positionen (Einsatzorte, Wachen, Straßen) in % weiter stimmen.
  // Seitenverhältnis des Ausschnitts: (1514 − 310) / (985 − 28) = 1.258 (.map in app.css).
  const CROP = {x0: 310 / 1536, y0: 28 / 1024, x1: 1514 / 1536, y1: 985 / 1024};
  const CW = CROP.x1 - CROP.x0, CH = CROP.y1 - CROP.y0;
  const map = document.getElementById('map');
  const stage = document.getElementById('mapStage');
  const img = stage?.querySelector('img');
  let z = 1, x = 0, y = 0;            // Zoomstufe, Verschiebung des Bildausschnitts in px (bezogen auf die Stufe)
  const pointers = new Map();
  let drag = null, pinch = null, dragged = false;

  // Grundfläche des Bildes in der Karte: normal die ganze Karte, im Vollbild seitenrichtig eingepasst.
  function base() {
    const W = map.clientWidth, H = map.clientHeight;
    const full = document.fullscreenElement === map || map.classList.contains('mapMax');
    if (!full || !img?.naturalWidth) return {W, H, ox: 0, oy: 0};
    const ratio = (img.naturalWidth * CW) / (img.naturalHeight * CH);
    const w = Math.min(W, H * ratio), h = w / ratio;
    return {W: w, H: h, ox: (W - w) / 2, oy: (H - h) / 2};
  }

  function apply() {
    if (!stage) return;
    const b = base();
    x = Math.min(Math.max(0, x), b.W * (z - 1));
    y = Math.min(Math.max(0, y), b.H * (z - 1));
    const sw = b.W * z / CW, sh = b.H * z / CH;
    stage.style.width = `${sw}px`;
    stage.style.height = `${sh}px`;
    const left = b.ox - CROP.x0 * sw - x, top = b.oy - CROP.y0 * sh - y;
    stage.style.left = `${left}px`;
    stage.style.top = `${top}px`;
    // Nur den Kartenausschnitt zeigen (im Vollbild sonst Rahmenreste in den freien Streifen).
    const l = b.ox - left, t = b.oy - top;
    stage.style.clipPath = `inset(${t}px ${sw - l - b.W}px ${sh - t - b.H}px ${l}px)`;
    map.classList.toggle('zoomed', z > 1.01);
    map.style.setProperty('--zoom', z.toFixed(2));
    const level = document.getElementById('mapZoomLevel');
    if (level) level.textContent = `${Math.round(z * 100)} %`;
    if (typeof WBFahrzeuge !== 'undefined') WBFahrzeuge.layout(document.getElementById('markers'));
  }

  // Zoomen um einen Punkt (px in der Karte), der dabei an seiner Stelle bleibt.
  function zoomAt(factor, px, py) {
    const b = base();
    const next = Math.min(MAX, Math.max(MIN, z * factor));
    if (next === z) return;
    const fx = px - b.ox, fy = py - b.oy;
    x = (x + fx) * (next / z) - fx;
    y = (y + fy) * (next / z) - fy;
    z = next;
    apply();
  }

  function center(factor) {
    zoomAt(factor, map.clientWidth / 2, map.clientHeight / 2);
  }

  function reset() {
    z = 1; x = 0; y = 0;
    apply();
  }

  // Einen Kartenpunkt (Anteile 0–1) in die Mitte holen, z. B. einen Einsatz.
  function focus(pos, level = Math.max(z, 2)) {
    const b = base();
    z = Math.min(MAX, level);
    x = (pos[0] - CROP.x0) / CW * b.W * z - b.W / 2;
    y = (pos[1] - CROP.y0) / CH * b.H * z - b.H / 2;
    apply();
  }

  const local = event => {
    const r = map.getBoundingClientRect();
    return [event.clientX - r.left, event.clientY - r.top];
  };
  const onControl = event => event.target.closest?.('.mapZoom, #vehicleInfo');

  map.addEventListener('wheel', event => {
    if (onControl(event)) return;
    event.preventDefault();
    const [px, py] = local(event);
    zoomAt(event.deltaY < 0 ? STEP : 1 / STEP, px, py);
  }, {passive: false});

  map.addEventListener('dblclick', event => {
    if (onControl(event) || event.target.closest('.pin')) return;
    const [px, py] = local(event);
    zoomAt(STEP * STEP, px, py);
  });

  map.addEventListener('pointerdown', event => {
    if (onControl(event) || (event.pointerType === 'mouse' && event.button !== 0)) return;
    pointers.set(event.pointerId, local(event));
    dragged = false;
    if (pointers.size === 1) drag = {start: local(event), x, y, id: event.pointerId};
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      pinch = {dist: Math.hypot(a[0] - b[0], a[1] - b[1]), z};
      drag = null;
    }
  });

  map.addEventListener('pointermove', event => {
    if (!pointers.has(event.pointerId)) return;
    pointers.set(event.pointerId, local(event));
    if (pinch && pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      const dist = Math.hypot(a[0] - b[0], a[1] - b[1]);
      zoomAt((pinch.z * dist / pinch.dist) / z, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      dragged = true;
      return;
    }
    if (!drag || z <= 1.01) return;
    const [px, py] = local(event);
    if (!dragged && Math.hypot(px - drag.start[0], py - drag.start[1]) < DRAG) return;
    if (!dragged) {
      dragged = true;
      map.setPointerCapture(event.pointerId);
      map.classList.add('dragging');
    }
    x = drag.x - (px - drag.start[0]);
    y = drag.y - (py - drag.start[1]);
    apply();
  });

  const end = event => {
    pointers.delete(event.pointerId);
    if (pointers.size < 2) pinch = null;
    if (!pointers.size) {
      drag = null;
      map.classList.remove('dragging');
    }
  };
  map.addEventListener('pointerup', end);
  map.addEventListener('pointercancel', end);
  // Nach dem Ziehen keinen Klick auf einen Pin auslösen.
  map.addEventListener('click', event => {
    if (dragged) {
      event.stopPropagation();
      event.preventDefault();
      dragged = false;
    }
  }, true);

  // Vollbild; wo der Browser es nicht erlaubt (z. B. iPhone), füllt die Karte stattdessen das Fenster.
  function maximize(on) {
    map.classList.toggle('mapMax', on);
    document.body.classList.toggle('mapMaxOpen', on);
    requestAnimationFrame(apply);
  }

  function fullscreen() {
    if (document.fullscreenElement === map) return void document.exitFullscreen?.();
    if (map.classList.contains('mapMax')) return maximize(false);
    if (!map.requestFullscreen) return maximize(true);
    map.requestFullscreen().catch(() => maximize(true));
  }

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && map.classList.contains('mapMax')) maximize(false);
  });

  document.getElementById('mapZoomIn')?.addEventListener('click', () => center(STEP));
  document.getElementById('mapZoomOut')?.addEventListener('click', () => center(1 / STEP));
  document.getElementById('mapZoomReset')?.addEventListener('click', reset);
  document.getElementById('mapFullscreen')?.addEventListener('click', fullscreen);
  document.addEventListener('fullscreenchange', () => requestAnimationFrame(apply));
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(() => apply()).observe(map);
  img?.addEventListener('load', apply);
  apply();

  return {zoomAt, center, reset, focus, apply, get level() { return z; }};
})();
