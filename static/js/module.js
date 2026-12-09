// Modulare Ansicht: Jedes Panel ist ein Modul. Je Rolle (Leitstelle, Gruppenführer, ohne Rolle) lassen sich
// Module ein-/ausblenden, verschieben (Pfeile oder Ziehen), schmal oder breit stellen und einklappen.
// Gespeichert nur in diesem Browser (localStorage). Ohne eigene Einstellung bleibt die Standard-Ansicht.
const WBModule = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const KEY = 'wb.module.';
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
  const ROLLE_NAME = {ls: 'Leitstelle', gf: 'Gruppenführer', frei: 'ohne Rolle'};
  let rolle = null, angewandt = '';

  const lesen = r => { try { return JSON.parse(localStorage.getItem(KEY + r) || 'null'); } catch { return null; } };
  const schreiben = (r, cfg) => { try { cfg ? localStorage.setItem(KEY + r, JSON.stringify(cfg)) : localStorage.removeItem(KEY + r); } catch { /* gesperrt */ } };
  const module = r => MODULE.filter(m => m[2].includes(r) && $(m[0]));

  function config(r) {
    const cfg = lesen(r);
    const ids = module(r).map(m => m[0]);
    if (!cfg) return {eigen: false, reihe: ids, aus: [], breit: {}, zu: []};
    const reihe = [...cfg.reihe.filter(id => ids.includes(id)), ...ids.filter(id => !cfg.reihe.includes(id))];
    return {eigen: true, reihe, aus: cfg.aus || [], breit: cfg.breit || {}, zu: cfg.zu || []};
  }

  function aktuelleRolle() {
    if (typeof state === 'undefined' || !state || typeof me === 'undefined' || !me) return null;
    if (state.dispatcher === me) return 'ls';
    return state.players.find(p => p.id === me)?.vehicle ? 'gf' : 'frei';
  }

  // Einklapp-Knopf in jede Modul-Überschrift
  for (const [id, name] of MODULE) {
    const h = $(id)?.querySelector(':scope > h2');
    if (!h || h.querySelector('.modulZu')) continue;
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'modulZu';
    b.dataset.modulzu = id;
    b.setAttribute('aria-label', `${name} ein- oder ausklappen`);
    b.textContent = '▾';
    h.appendChild(b);
  }

  function apply() {
    const r = aktuelleRolle();
    const cfg = r ? config(r) : null;
    const sig = r ? JSON.stringify([r, cfg]) : '';
    if (sig === angewandt) return;
    angewandt = sig;
    rolle = r;
    for (const [id] of MODULE) {
      const el = $(id);
      if (!el) continue;
      el.classList.remove('modulAus', 'modulEingeklappt');
      el.style.order = '';
      el.style.gridColumn = '';
      el.querySelector('.modulZu')?.setAttribute('aria-expanded', 'true');
    }
    document.body.classList.toggle('moduleEigen', Boolean(cfg?.eigen));
    if (!cfg) return;
    cfg.reihe.forEach((id, i) => {
      const el = $(id);
      if (cfg.eigen) el.style.order = String(i - 20);
      if (cfg.aus.includes(id)) el.classList.add('modulAus');
      if (cfg.breit[id] === 'breit') el.style.gridColumn = '1 / -1';
      if (cfg.breit[id] === 'schmal') el.style.gridColumn = 'auto';
      if (cfg.zu.includes(id)) {
        el.classList.add('modulEingeklappt');
        el.querySelector('.modulZu')?.setAttribute('aria-expanded', 'false');
      }
    });
  }

  function aendern(fn) {
    const r = rolle || aktuelleRolle();
    if (!r) return;
    const cfg = config(r);
    fn(cfg);
    schreiben(r, {reihe: cfg.reihe, aus: cfg.aus, breit: cfg.breit, zu: cfg.zu});
    angewandt = '';
    apply();
    renderListe();
  }

  // ---------------------------------------------------------------- Fenster „Ansicht“
  const modal = document.createElement('div');
  modal.id = 'moduleModal';
  modal.className = 'settingsModal hidden';
  modal.setAttribute('role', 'dialog');
  modal.setAttribute('aria-modal', 'true');
  modal.setAttribute('aria-labelledby', 'moduleTitle');
  modal.innerHTML = `<div class="settingsCard moduleCard"><div class="settingsHead"><h2 id="moduleTitle">🧩 Ansicht</h2>
    <button type="button" id="moduleClose" aria-label="Ansicht schließen">×</button></div>
    <p class="small" id="moduleRolle"></p>
    <ol id="moduleListe" class="moduleListe"></ol>
    <div class="row"><button type="button" id="moduleReset">Standard-Ansicht wiederherstellen</button></div></div>`;
  document.body.appendChild(modal);

  function renderListe() {
    if (modal.classList.contains('hidden')) return;
    const r = rolle || aktuelleRolle();
    if (!r) { $('moduleRolle').textContent = 'Erst einem Raum beitreten.'; $('moduleListe').innerHTML = ''; return; }
    const cfg = config(r);
    const namen = Object.fromEntries(MODULE.map(m => [m[0], m]));
    $('moduleRolle').innerHTML = `Ansicht für <b>${ROLLE_NAME[r]}</b> – gilt nur in diesem Browser. Ziehen oder Pfeile zum Verschieben.`;
    $('moduleListe').innerHTML = cfg.reihe.map((id, i) => {
      const [, name, , pflicht] = namen[id];
      const breite = cfg.breit[id] || 'standard';
      return `<li draggable="true" data-modul="${esc(id)}" class="${cfg.aus.includes(id) ? 'aus' : ''}">
        <span class="moduleGriff" aria-hidden="true">⠿</span>
        <label class="moduleAn"><input type="checkbox" data-an="${esc(id)}" ${cfg.aus.includes(id) ? '' : 'checked'} ${pflicht ? 'disabled title="Immer sichtbar"' : ''}> ${esc(name)}</label>
        <select data-breite="${esc(id)}" aria-label="Breite von ${esc(name)}">
          <option value="standard" ${breite === 'standard' ? 'selected' : ''}>Breite: Standard</option>
          <option value="schmal" ${breite === 'schmal' ? 'selected' : ''}>schmal</option>
          <option value="breit" ${breite === 'breit' ? 'selected' : ''}>volle Breite</option></select>
        <label class="small moduleAn"><input type="checkbox" data-zu="${esc(id)}" ${cfg.zu.includes(id) ? 'checked' : ''}> eingeklappt</label>
        <span class="modulePfeile"><button type="button" data-hoch="${esc(id)}" ${i ? '' : 'disabled'} aria-label="${esc(name)} nach oben">▲</button>
        <button type="button" data-runter="${esc(id)}" ${i < cfg.reihe.length - 1 ? '' : 'disabled'} aria-label="${esc(name)} nach unten">▼</button></span></li>`;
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
    const h = e.target.closest('[data-hoch]'), d = e.target.closest('[data-runter]');
    if (h) aendern(cfg => schieben(cfg, h.dataset.hoch, cfg.reihe.indexOf(h.dataset.hoch) - 1));
    if (d) aendern(cfg => schieben(cfg, d.dataset.runter, cfg.reihe.indexOf(d.dataset.runter) + 1));
  });
  modal.addEventListener('change', e => {
    const t = e.target;
    if (t.dataset.an) aendern(cfg => { cfg.aus = umschalten(cfg.aus, t.dataset.an, !t.checked); });
    if (t.dataset.zu) aendern(cfg => { cfg.zu = umschalten(cfg.zu, t.dataset.zu, t.checked); });
    if (t.dataset.breite) aendern(cfg => { if (t.value === 'standard') delete cfg.breit[t.dataset.breite]; else cfg.breit[t.dataset.breite] = t.value; });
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
  $('moduleReset').onclick = () => {
    const r = rolle || aktuelleRolle();
    if (!r) return;
    schreiben(r, null);
    angewandt = '';
    apply();
    renderListe();
  };

  function open() {
    rolle = aktuelleRolle();
    modal.classList.remove('hidden');
    renderListe();
    modal.querySelector('input,button')?.focus();
  }
  function close() {
    modal.classList.add('hidden');
    $('moduleOpen')?.focus();
  }
  const isOpen = () => !modal.classList.contains('hidden');
  $('moduleClose').onclick = close;
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && isOpen()) close(); });
  // Einklappen direkt an der Überschrift
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-modulzu]');
    if (b) { e.stopPropagation(); aendern(cfg => { cfg.zu = umschalten(cfg.zu, b.dataset.modulzu, !cfg.zu.includes(b.dataset.modulzu)); }); }
  });
  $('moduleOpen')?.addEventListener('click', open);

  return {apply, open, close, isOpen};
})();
