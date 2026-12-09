// Modulare Ansicht: Jedes Panel ist ein Modul. Je Rolle (Leitstelle, Gruppenführer, ohne Rolle) lassen sich
// Module ein-/ausblenden, verschieben, in der Größe ändern und einklappen – über das Fenster „Ansicht“ oder
// direkt auf dem Bildschirm („Anordnen“: Überschrift ziehen = verschieben, Ecke ziehen = Breite/Höhe).
// Die Breite rastet in einem 12-Spalten-Raster ein. Gespeichert nur in diesem Browser (localStorage).
// Ohne eigene Einstellung bleibt die Standard-Ansicht; auf schmalen Bildschirmen zählt nur die Reihenfolge.
const WBModule = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const KEY = 'wb.module.';
  const SPALTEN = 12, MIN_SPALTEN = 2, MIN_HOEHE = 80;
  // id, Name, Rollen, Pflicht (nicht ausblendbar)
  const MODULE = [
    ['rolesPanel', 'Raum und Rolle', ['ls', 'gf', 'frei'], true],
    ['dashboard', 'Lage', ['ls'], false],
    ['notrufPanel', 'Notrufe', ['ls'], false],
    ['controlPanel', 'Mein Fahrzeug', ['gf'], false],
    ['mapPanel', 'Einsatzkarte', ['ls', 'gf', 'frei'], false],
    ['incidentsPanel', 'Einsätze und Disposition', ['ls', 'gf', 'frei'], false],
    ['vehiclesPanel', 'Fahrzeuge', ['gf', 'frei'], false],
    ['sectionsPanel', 'Einsatzabschnitte', ['ls', 'gf', 'frei'], false],
    ['voicePanel', 'Sprachfunk', ['ls', 'gf', 'frei'], false],
    ['radioPanel', 'Funkverkehr', ['ls', 'gf', 'frei'], false],
  ];
  const NAME = Object.fromEntries(MODULE.map(m => [m[0], m[1]]));
  const ROLLE_NAME = {ls: 'Leitstelle', gf: 'Gruppenführer', frei: 'ohne Rolle'};
  const BREITEN = [[3, 'Viertel'], [4, 'Drittel'], [6, 'Hälfte'], [8, 'zwei Drittel'], [12, 'volle Breite']];
  const desktop = window.matchMedia('(min-width: 851px)');
  let rolle = null, angewandt = '', anordnen = false;

  const lesen = r => { try { return JSON.parse(localStorage.getItem(KEY + r) || 'null'); } catch { return null; } };
  const schreiben = (r, cfg) => { try { cfg ? localStorage.setItem(KEY + r, JSON.stringify(cfg)) : localStorage.removeItem(KEY + r); } catch { /* gesperrt */ } };
  const module = r => MODULE.filter(m => m[2].includes(r) && $(m[0]));
  const ganzzahl = (v, min, max) => Math.max(min, Math.min(max, Math.round(Number(v) || 0)));

  function standardSpalten(id) {
    if (id === 'mapPanel') return 8;
    if (id === 'incidentsPanel') return document.body.classList.contains('gf-mode') ? 12 : 4;
    if (['controlPanel', 'vehiclesPanel'].includes(id)) return 4;
    return 12;
  }

  function config(r) {
    const cfg = lesen(r);
    const ids = module(r).map(m => m[0]);
    if (!cfg) return {eigen: false, reihe: ids, aus: [], spalten: {}, hoehe: {}, zu: []};
    const reihe = [...(cfg.reihe || []).filter(id => ids.includes(id)), ...ids.filter(id => !(cfg.reihe || []).includes(id))];
    const spalten = {}, hoehe = {};
    for (const [id, n] of Object.entries(cfg.spalten || {})) if (NAME[id]) spalten[id] = ganzzahl(n, MIN_SPALTEN, SPALTEN);
    for (const [id, h] of Object.entries(cfg.hoehe || {})) if (NAME[id]) hoehe[id] = ganzzahl(h, MIN_HOEHE, 3000);
    // ältere Einstellung „breit/schmal“ übernehmen
    for (const [id, b] of Object.entries(cfg.breit || {})) if (NAME[id] && !spalten[id]) spalten[id] = b === 'breit' ? 12 : 4;
    return {eigen: true, reihe, aus: cfg.aus || [], spalten, hoehe, zu: cfg.zu || []};
  }

  function aktuelleRolle() {
    if (typeof state === 'undefined' || !state || typeof me === 'undefined' || !me) return null;
    if (state.dispatcher === me) return 'ls';
    return state.players.find(p => p.id === me)?.vehicle ? 'gf' : 'frei';
  }

  // Einklapp-Knopf in jede Modul-Überschrift, Größen-Ecke für den Anordnen-Modus
  for (const [id, name] of MODULE) {
    const el = $(id);
    const h = el?.querySelector(':scope > h2');
    if (!h || h.querySelector('.modulZu')) continue;
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'modulZu';
    b.dataset.modulzu = id;
    b.setAttribute('aria-label', `${name} ein- oder ausklappen`);
    b.textContent = '▾';
    h.appendChild(b);
    const g = document.createElement('div');
    g.className = 'modulGroesse';
    g.dataset.groesse = id;
    g.title = 'Ziehen: Breite und Höhe ändern · Doppelklick: Standardgröße';
    g.innerHTML = '<span class="modulMass"></span>';
    el.appendChild(g);
  }

  function apply() {
    const r = aktuelleRolle();
    const cfg = r ? config(r) : null;
    const sig = r ? JSON.stringify([r, cfg, desktop.matches, document.body.classList.contains('gf-mode')]) : '';
    if (sig === angewandt) return;
    angewandt = sig;
    rolle = r;
    if (!r && anordnen) beenden();
    for (const [id] of MODULE) {
      const el = $(id);
      if (!el) continue;
      el.classList.remove('modulAus', 'modulEingeklappt', 'modulFesteHoehe');
      el.style.order = '';
      el.style.gridColumn = '';
      el.style.height = '';
      el.querySelector('.modulZu')?.setAttribute('aria-expanded', 'true');
    }
    document.body.classList.toggle('moduleEigen', Boolean(cfg?.eigen));
    if (!cfg) return;
    cfg.reihe.forEach((id, i) => {
      const el = $(id);
      if (cfg.eigen) el.style.order = String(i - 20);
      if (cfg.aus.includes(id)) el.classList.add('modulAus');
      if (cfg.eigen && desktop.matches) {
        const n = cfg.spalten[id] || standardSpalten(id);
        el.style.gridColumn = `span ${n}`;
        el.querySelector('.modulMass').textContent = `${n}/${SPALTEN}`;
        if (cfg.hoehe[id]) {
          el.style.height = `${cfg.hoehe[id]}px`;
          el.classList.add('modulFesteHoehe');
        }
      }
      if (cfg.zu.includes(id)) {
        el.classList.add('modulEingeklappt');
        el.querySelector('.modulZu')?.setAttribute('aria-expanded', 'false');
      }
    });
  }
  desktop.addEventListener?.('change', () => { angewandt = ''; apply(); });

  function aendern(fn) {
    const r = rolle || aktuelleRolle();
    if (!r) return;
    const cfg = config(r);
    fn(cfg);
    schreiben(r, {reihe: cfg.reihe, aus: cfg.aus, spalten: cfg.spalten, hoehe: cfg.hoehe, zu: cfg.zu});
    angewandt = '';
    apply();
    renderListe();
  }

  // ---------------------------------------------------------------- Anordnen direkt auf dem Bildschirm
  const leiste = document.createElement('div');
  leiste.id = 'modulLeiste';
  leiste.className = 'modulLeiste hidden';
  leiste.setAttribute('role', 'region');
  leiste.setAttribute('aria-label', 'Module anordnen');
  leiste.innerHTML = `<span><b>✋ Anordnen</b> · Überschrift ziehen = verschieben<span class="nurDesktop"> · Ecke ↘ ziehen = Breite und Höhe · Doppelklick auf die Ecke = Standardgröße</span></span>
    <span class="modulLeisteKnoepfe"><button type="button" id="modulLeisteListe">🧩 Liste</button>
    <button type="button" id="modulLeisteReset">Zurücksetzen</button>
    <button type="button" id="modulLeisteFertig" class="primary">Fertig</button></span>`;
  document.body.appendChild(leiste);

  function starten() {
    if (!(rolle || aktuelleRolle())) return;
    if (isOpen()) close();
    aendern(() => {}); // macht die Ansicht „eigen“: 12-Spalten-Raster aktiv
    anordnen = true;
    document.body.classList.add('moduleAnordnen');
    leiste.classList.remove('hidden');
    $('modulLeisteFertig').focus();
  }
  function beenden() {
    anordnen = false;
    document.body.classList.remove('moduleAnordnen');
    leiste.classList.add('hidden');
    ziehen = null;
  }
  $('modulLeisteFertig').onclick = beenden;
  $('modulLeisteListe').onclick = () => open();
  $('modulLeisteReset').onclick = () => zuruecksetzen();

  let ziehen = null; // {art:'schieben'|'groesse', id, el, ...}
  const main = () => document.querySelector('main');

  function spaltenBreite() {
    const m = main(), cs = getComputedStyle(m);
    const innen = m.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    const gap = parseFloat(cs.columnGap) || 0;
    return {spalte: (innen + gap) / SPALTEN, gap};
  }

  const sichtbar = p => p && p.id !== ziehen.id && NAME[p.id] && !p.classList.contains('hidden') && !p.classList.contains('modulAus');
  // Modul unter dem Zeiger; über einer Lücke das nächstgelegene Modul
  function zielUnter(x, y) {
    for (const el of document.elementsFromPoint(x, y)) {
      const p = el.closest?.('main > .panel');
      if (sichtbar(p)) return p;
    }
    let best = null, abstand = Infinity;
    for (const [id] of MODULE) {
      const p = $(id);
      if (!sichtbar(p)) continue;
      const r = p.getBoundingClientRect();
      const dx = Math.max(r.left - x, 0, x - r.right), dy = Math.max(r.top - y, 0, y - r.bottom);
      const d = Math.hypot(dx, dy);
      if (d < abstand) { abstand = d; best = p; }
    }
    return abstand < 200 ? best : null;
  }
  function markieren(ziel, vor) {
    document.querySelectorAll('.modulZielVor,.modulZielNach').forEach(e => e.classList.remove('modulZielVor', 'modulZielNach'));
    if (ziel) ziel.classList.add(vor ? 'modulZielVor' : 'modulZielNach');
  }

  document.addEventListener('pointerdown', e => {
    if (!anordnen || e.button > 0) return;
    const ecke = e.target.closest('.modulGroesse');
    const kopf = e.target.closest('main > .panel > h2');
    if (ecke && desktop.matches) {
      const el = $(ecke.dataset.groesse), r = el.getBoundingClientRect();
      ziehen = {art: 'groesse', id: el.id, el, x0: e.clientX, y0: e.clientY, links: r.left, oben: r.top, h0: r.height, hoeheGeaendert: false};
    } else if (kopf && !e.target.closest('button,input,select,a') && NAME[kopf.parentElement.id]) {
      const el = kopf.parentElement;
      ziehen = {art: 'schieben', id: el.id, el, x0: e.clientX, y0: e.clientY, ziel: null, vor: true};
      el.classList.add('modulGezogen');
    } else {
      return;
    }
    e.preventDefault();
    e.target.setPointerCapture?.(e.pointerId);
  });

  document.addEventListener('pointermove', e => {
    if (!ziehen) return;
    if (ziehen.art === 'groesse') {
      const {spalte, gap} = spaltenBreite();
      const n = ganzzahl((e.clientX - ziehen.links + gap) / spalte, MIN_SPALTEN, SPALTEN);
      ziehen.el.style.gridColumn = `span ${n}`;
      ziehen.n = n;
      ziehen.el.querySelector('.modulMass').textContent = `${n}/${SPALTEN}`;
      if (Math.abs(e.clientY - ziehen.y0) > 8) ziehen.hoeheGeaendert = true;
      if (ziehen.hoeheGeaendert) {
        ziehen.h = Math.max(MIN_HOEHE, Math.round(e.clientY - ziehen.oben));
        ziehen.el.style.height = `${ziehen.h}px`;
        ziehen.el.classList.add('modulFesteHoehe');
      }
      return;
    }
    ziehen.el.style.transform = `translate(${e.clientX - ziehen.x0}px, ${e.clientY - ziehen.y0}px)`;
    const ziel = zielUnter(e.clientX, e.clientY);
    let vor = true;
    if (ziel) {
      const r = ziel.getBoundingClientRect();
      const schmal = r.width < main().clientWidth * 0.6;
      if (e.clientX > r.right) vor = false;
      else if (e.clientX < r.left) vor = true;
      else vor = schmal ? e.clientX < r.left + r.width / 2 : e.clientY < r.top + r.height / 2;
    }
    ziehen.ziel = ziel;
    ziehen.vor = vor;
    markieren(ziel, vor);
    // am Rand mitscrollen
    if (e.clientY < 40) window.scrollBy(0, -16);
    else if (e.clientY > window.innerHeight - 40) window.scrollBy(0, 16);
  });

  function loslassen() {
    if (!ziehen) return;
    const z = ziehen;
    ziehen = null;
    if (z.art === 'groesse') {
      aendern(cfg => {
        if (z.n) cfg.spalten[z.id] = z.n;
        if (z.hoeheGeaendert && z.h) cfg.hoehe[z.id] = z.h;
      });
      return;
    }
    z.el.classList.remove('modulGezogen');
    z.el.style.transform = '';
    markieren(null);
    if (!z.ziel) return;
    aendern(cfg => {
      cfg.reihe = cfg.reihe.filter(id => id !== z.id);
      const i = cfg.reihe.indexOf(z.ziel.id);
      cfg.reihe.splice(z.vor ? i : i + 1, 0, z.id);
    });
  }
  document.addEventListener('pointerup', loslassen);
  document.addEventListener('pointercancel', loslassen);
  document.addEventListener('dblclick', e => {
    const ecke = anordnen && e.target.closest('.modulGroesse');
    if (ecke) aendern(cfg => { delete cfg.spalten[ecke.dataset.groesse]; delete cfg.hoehe[ecke.dataset.groesse]; });
  });

  // ---------------------------------------------------------------- Fenster „Ansicht“
  const modal = document.createElement('div');
  modal.id = 'moduleModal';
  modal.className = 'settingsModal hidden';
  modal.setAttribute('role', 'dialog');
  modal.setAttribute('aria-modal', 'true');
  modal.setAttribute('aria-labelledby', 'moduleTitle');
  modal.innerHTML = `<div class="settingsCard moduleCard"><div class="settingsHead"><h2 id="moduleTitle">🧩 Ansicht</h2>
    <button type="button" id="moduleClose" aria-label="Ansicht schließen">×</button></div>
    <button type="button" id="moduleAnordnen" class="primary moduleAnordnenKnopf">✋ Direkt auf dem Bildschirm anordnen</button>
    <p class="small" id="moduleRolle"></p>
    <ol id="moduleListe" class="moduleListe"></ol>
    <div class="row"><button type="button" id="moduleReset">Standard-Ansicht wiederherstellen</button></div></div>`;
  document.body.appendChild(modal);

  function renderListe() {
    if (modal.classList.contains('hidden')) return;
    const r = rolle || aktuelleRolle();
    if (!r) { $('moduleRolle').textContent = 'Erst einem Raum beitreten.'; $('moduleListe').innerHTML = ''; return; }
    const cfg = config(r);
    $('moduleRolle').innerHTML = `Ansicht für <b>${ROLLE_NAME[r]}</b> – gilt nur in diesem Browser. Ziehen oder Pfeile zum Verschieben.`;
    $('moduleListe').innerHTML = cfg.reihe.map((id, i) => {
      const pflicht = MODULE.find(m => m[0] === id)[3];
      const n = cfg.spalten[id];
      const optionen = [['', 'Breite: Standard'], ...BREITEN.map(([w, t]) => [w, `${t} (${w}/12)`])];
      if (n && !BREITEN.some(([w]) => w === n)) optionen.push([n, `eigene (${n}/12)`]);
      return `<li draggable="true" data-modul="${esc(id)}" class="${cfg.aus.includes(id) ? 'aus' : ''}">
        <span class="moduleGriff" aria-hidden="true">⠿</span>
        <label class="moduleAn"><input type="checkbox" data-an="${esc(id)}" ${cfg.aus.includes(id) ? '' : 'checked'} ${pflicht ? 'disabled title="Immer sichtbar"' : ''}> ${esc(NAME[id])}</label>
        <select data-breite="${esc(id)}" aria-label="Breite von ${esc(NAME[id])}">
          ${optionen.map(([w, t]) => `<option value="${w}" ${String(n || '') === String(w) ? 'selected' : ''}>${t}</option>`).join('')}</select>
        ${cfg.hoehe[id] ? `<button type="button" class="small" data-hoeheweg="${esc(id)}" title="Feste Höhe ${cfg.hoehe[id]} px entfernen">Höhe: auto</button>` : ''}
        <label class="small moduleAn"><input type="checkbox" data-zu="${esc(id)}" ${cfg.zu.includes(id) ? 'checked' : ''}> eingeklappt</label>
        <span class="modulePfeile"><button type="button" data-hoch="${esc(id)}" ${i ? '' : 'disabled'} aria-label="${esc(NAME[id])} nach oben">▲</button>
        <button type="button" data-runter="${esc(id)}" ${i < cfg.reihe.length - 1 ? '' : 'disabled'} aria-label="${esc(NAME[id])} nach unten">▼</button></span></li>`;
    }).join('');
  }

  const schieben = (cfg, id, ziel) => {
    const i = cfg.reihe.indexOf(id);
    if (i < 0 || ziel < 0 || ziel >= cfg.reihe.length) return;
    cfg.reihe.splice(i, 1);
    cfg.reihe.splice(ziel, 0, id);
  };
  const umschalten = (liste, id, an) => (an ? [...new Set([...liste, id])] : liste.filter(x => x !== id));

  modal.addEventListener('click', e => {
    if (e.target === modal) return close();
    const h = e.target.closest('[data-hoch]'), d = e.target.closest('[data-runter]'), w = e.target.closest('[data-hoeheweg]');
    if (h) aendern(cfg => schieben(cfg, h.dataset.hoch, cfg.reihe.indexOf(h.dataset.hoch) - 1));
    if (d) aendern(cfg => schieben(cfg, d.dataset.runter, cfg.reihe.indexOf(d.dataset.runter) + 1));
    if (w) aendern(cfg => { delete cfg.hoehe[w.dataset.hoeheweg]; });
  });
  modal.addEventListener('change', e => {
    const t = e.target;
    if (t.dataset.an) aendern(cfg => { cfg.aus = umschalten(cfg.aus, t.dataset.an, !t.checked); });
    if (t.dataset.zu) aendern(cfg => { cfg.zu = umschalten(cfg.zu, t.dataset.zu, t.checked); });
    if (t.dataset.breite) aendern(cfg => { if (!t.value) delete cfg.spalten[t.dataset.breite]; else cfg.spalten[t.dataset.breite] = Number(t.value); });
  });
  let gezogen = null;
  modal.addEventListener('dragstart', e => { gezogen = e.target.closest('[data-modul]')?.dataset.modul; e.dataTransfer?.setData('text/plain', gezogen || ''); });
  modal.addEventListener('dragover', e => { if (gezogen) e.preventDefault(); });
  modal.addEventListener('drop', e => {
    const ziel = e.target.closest('[data-modul]')?.dataset.modul;
    if (!gezogen || !ziel || ziel === gezogen) return;
    e.preventDefault();
    const id = gezogen;
    aendern(cfg => schieben(cfg, id, cfg.reihe.indexOf(ziel)));
    gezogen = null;
  });

  function zuruecksetzen() {
    const r = rolle || aktuelleRolle();
    if (!r) return;
    schreiben(r, null);
    angewandt = '';
    apply();
    renderListe();
    if (anordnen) aendern(() => {}); // im Anordnen-Modus bleibt das Raster aktiv
  }
  $('moduleReset').onclick = zuruecksetzen;
  $('moduleAnordnen').onclick = starten;

  function open() {
    rolle = aktuelleRolle();
    modal.classList.remove('hidden');
    renderListe();
    modal.querySelector('input,button')?.focus();
  }
  function close() {
    modal.classList.add('hidden');
    (anordnen ? $('modulLeisteFertig') : $('moduleOpen'))?.focus();
  }
  const isOpen = () => !modal.classList.contains('hidden');
  $('moduleClose').onclick = close;
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (isOpen()) close();
    else if (anordnen) beenden();
  });
  // Einklappen direkt an der Überschrift
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-modulzu]');
    if (b) { e.stopPropagation(); aendern(cfg => { cfg.zu = umschalten(cfg.zu, b.dataset.modulzu, !cfg.zu.includes(b.dataset.modulzu)); }); }
  });
  $('moduleOpen')?.addEventListener('click', open);

  return {apply, open, close, isOpen, anordnen: starten, fertig: beenden, istAnordnen: () => anordnen};
})();
