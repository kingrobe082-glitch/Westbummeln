// Patientenmonitor (Minispiel) für RTW und NEF; die Leitstelle legt Patienten an und stellt den Monitor ein.
// Werte und Kurven sind erfunden und vereinfacht – keine medizinische Anwendung.
const WBMonitor = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const OPT = JSON.parse($('monitorData')?.textContent || '{"massnahmen":[],"messungen":{},"zustaende":{}}');
  const TON_KEY = 'wbMonitorTon';
  const GESCHLECHT = {m: 'männlich', w: 'weiblich', d: 'divers'};
  let incidentId = null, patientId = null, busy = false, raf = null, neuModus = false;

  const modal = document.createElement('div');
  modal.id = 'monitorModal';
  modal.className = 'settingsModal hidden';
  modal.setAttribute('role', 'dialog');
  modal.setAttribute('aria-modal', 'true');
  modal.setAttribute('aria-labelledby', 'monitorTitle');
  modal.innerHTML = `<div class="settingsCard monitorCard"><div class="settingsHead"><h2 id="monitorTitle">🩺 Patienten</h2>
    <button type="button" id="monitorClose" aria-label="Monitor schließen">×</button></div>
    <p id="monitorEinsatz" class="small"></p>
    <div id="monitorPatienten" class="monitorPatienten" role="tablist" aria-label="Patienten"></div>
    <div id="monitorLs" class="monitorLs hidden"></div>
    <div id="monitorInhalt"></div>
    <p class="small monitorHinweis">Minispiel: Werte und Kurven sind erfunden und vereinfacht – keine medizinische Anwendung.</p></div>`;
  document.body.appendChild(modal);

  const hatState = () => typeof state !== 'undefined' && state;
  const istLs = () => hatState() && typeof me !== 'undefined' && state.dispatcher === me;
  const einsatz = () => (hatState() ? state.incidents.find(i => i.id === incidentId) : null);
  const patient = () => (einsatz()?.patienten || []).find(p => p.id === patientId);
  const isOpen = () => !modal.classList.contains('hidden');
  const tonAn = () => localStorage.getItem(TON_KEY) === '1';

  async function senden(action, data) {
    if (busy) return null;
    busy = true;
    $('monitorFehler') && ($('monitorFehler').textContent = '');
    try {
      const x = await api(action, {incident: incidentId, ...data});
      if (x.state) { setState(x.state); render(); }
      return x;
    } catch (e) {
      if ($('monitorFehler')) $('monitorFehler').textContent = e.message;
      else notice(e.message);
      return null;
    } finally {
      busy = false;
      renderAll();
    }
  }

  // ---------------------------------------------------------------- Leitstelle: Patient anlegen/einstellen
  function zustandOptionen(aktuell) {
    return Object.entries(OPT.zustaende).map(([k, n]) => `<option value="${esc(k)}" ${k === aktuell ? 'selected' : ''}>${esc(n)}</option>`).join('');
  }

  function renderLs() {
    const box = $('monitorLs');
    if (!istLs()) { box.classList.add('hidden'); box.innerHTML = ''; return; }
    if (box.contains(document.activeElement) && box.dataset.fuer === (neuModus ? 'neu' : patientId)) return;  // nicht beim Tippen überschreiben
    const p = neuModus ? null : patient();
    box.dataset.fuer = neuModus ? 'neu' : patientId || '';
    box.classList.remove('hidden');
    box.innerHTML = `<h3>${p ? 'Leitstelle: Patient und Monitor einstellen' : 'Leitstelle: neuen Patienten anlegen'}</h3>
      <div class="monitorLsGrid">
      <label class="settingsLabel">Name<input id="mpName" maxlength="40" value="${esc(p?.name || '')}" placeholder="z. B. Fahrerin Pkw"></label>
      <label class="settingsLabel">Alter<input id="mpAlter" type="number" min="0" max="120" value="${esc(p?.alter ?? '')}"></label>
      <label class="settingsLabel">Geschlecht<select id="mpGeschlecht"><option value="">–</option>${Object.entries(GESCHLECHT).map(([k, n]) => `<option value="${k}" ${p?.geschlecht === k ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
      <label class="settingsLabel">Zustand am Monitor<select id="mpZustand">${zustandOptionen(p?.zustand || 'stabil')}</select></label></div>
      <div class="row"><button type="button" id="mpSpeichern" class="danger">${p ? 'Übernehmen' : 'Patient anlegen'}</button>
      ${p ? '<button type="button" id="mpLoeschen">Patient entfernen</button>' : '<button type="button" id="mpAbbrechen">Abbrechen</button>'}</div>`;
    $('mpSpeichern').onclick = async () => {
      const daten = {name: $('mpName').value, alter: $('mpAlter').value, geschlecht: $('mpGeschlecht').value, zustand: $('mpZustand').value};
      if (p) { await senden('patient_einstellen', {patient: p.id, ...daten}); return; }
      const vorher = new Set((einsatz()?.patienten || []).map(x => x.id));
      if (await senden('patient_neu', daten)) {
        neuModus = false;
        patientId = (einsatz()?.patienten || []).find(x => !vorher.has(x.id))?.id || patientId;
        $('monitorLs').dataset.fuer = '';
        renderAll();
      }
    };
    $('mpLoeschen')?.addEventListener('click', async () => {
      if (!confirm(`${p.name} entfernen?`)) return;
      if (await senden('patient_loeschen', {patient: p.id})) { patientId = null; renderAll(); }
    });
    $('mpAbbrechen')?.addEventListener('click', () => { neuModus = false; box.dataset.fuer = ''; renderAll(); });
  }

  // ---------------------------------------------------------------- Monitor
  function renderPatienten() {
    const liste = einsatz()?.patienten || [];
    if (!neuModus && !liste.some(p => p.id === patientId)) patientId = liste[0]?.id || null;
    if (!liste.length && istLs()) neuModus = true;
    $('monitorPatienten').innerHTML = liste.map(p => `<button type="button" role="tab" data-mpatient="${esc(p.id)}" aria-selected="${!neuModus && p.id === patientId}"
      class="${!neuModus && p.id === patientId ? 'active' : ''}">${esc(p.name)}${p.transportfaehig ? ' ✅' : ''}</button>`).join('')
      + (istLs() ? `<button type="button" data-mneu class="${neuModus ? 'active' : ''}">＋ Patient</button>` : '')
      + (!liste.length && !istLs() ? '<span class="small">Noch kein Patient angelegt.</span>' : '');
  }

  function renderInhalt() {
    const p = neuModus ? null : patient(), inc = einsatz();
    const box = $('monitorInhalt');
    if (!p) { box.innerHTML = ''; stopKurve(); return; }
    const w = p.werte, m = p.messung;
    const laeuft = new Set(p.laufend), erledigt = new Set(p.erledigt);
    const knopf = x => {
      const an = laeuft.has(x.key), fertig = erledigt.has(x.key);
      const gesperrt = x.gruppe === 'na' && !inc?.notarzt;
      return `<button type="button" data-mm="${esc(x.key)}" data-mart="${an ? 'stopp' : 'start'}" class="${an ? 'laeuft' : ''} ${fertig ? 'fertig' : ''}"
        ${fertig || gesperrt ? 'disabled' : ''} title="${gesperrt ? 'Erst mit Notarzt (NEF vor Ort)' : ''}">${an ? '⏹ ' : fertig ? '✓ ' : ''}${esc(x.name.replace('Notarzt: ', ''))}${an ? ' (läuft)' : ''}</button>`;
    };
    const stamm = [p.alter != null ? `${p.alter} J.` : '', GESCHLECHT[p.geschlecht] || ''].filter(Boolean).join(', ');
    box.innerHTML = `<div class="monitorKopf"><b>${esc(p.name)}</b>${stamm ? ` · ${esc(stamm)}` : ''}
      ${istLs() ? `<span class="small"> · eingestellt: ${esc(p.zustand_name)}</span>` : ''}
      <span class="monitorTransport ${p.transportfaehig ? 'ok' : ''}">${p.transportfaehig ? '✅ transportfähig' : '⚠️ nicht transportfähig'}</span></div>
      <div class="monitorSchirm" aria-label="Patientenmonitor">
        <canvas id="monitorKurve" width="640" height="150" aria-hidden="true"></canvas>
        <div class="monitorWerte">
          <div class="mw hf"><span>HF</span><b id="mwHf"></b><i>/min</i></div>
          <div class="mw spo2"><span>SpO₂</span><b id="mwSpo2"></b><i>%</i></div>
          <div class="mw af"><span>AF</span><b id="mwAf"></b><i>/min</i></div>
          <div class="mw rr"><span>RR</span><b>${esc(m.rr?.wert.replace(' mmHg', '') || '--/--')}</b><i>${m.rr ? esc(m.rr.zeit) : 'mmHg'}</i></div>
          <div class="mw bz"><span>BZ</span><b>${esc(m.bz?.wert.replace(' mg/dl', '') || '---')}</b><i>${m.bz ? esc(m.bz.zeit) : 'mg/dl'}</i></div>
        </div>
        <div class="monitorRhythmus" id="mwRhythmus"></div>
      </div>
      <p id="monitorFehler" class="monitorFehler" role="status"></p>
      <div class="monitorAktionen">
        <div><h3>Messen</h3>${Object.entries(OPT.messungen).map(([k, n]) => `<button type="button" data-messen="${esc(k)}">${esc(n)}</button>`).join('')}
          <h3>Defibrillator</h3><button type="button" id="monitorSchock" class="danger">⚡ Schock abgeben</button>
          <span class="small">${p.schocks ? `${p.schocks} Schock${p.schocks > 1 ? 's' : ''} abgegeben` : ''}</span>
          <label class="small monitorTon"><input type="checkbox" id="monitorTon" ${tonAn() ? 'checked' : ''}> Monitor-Töne</label></div>
        <div><h3>RTW-Maßnahmen</h3>${OPT.massnahmen.filter(x => x.gruppe === 'rtw').map(knopf).join('')}</div>
        <div><h3>Notarzt ${inc?.notarzt ? '(NEF vor Ort)' : '– erst mit NEF vor Ort'}</h3>${OPT.massnahmen.filter(x => x.gruppe === 'na').map(knopf).join('')}</div>
      </div>
      <h3>Verlauf</h3><div class="monitorVerlauf">${p.verlauf.slice().reverse().map(v => `<div><span class="small">${esc(v.zeit)} · ${esc(v.von)}</span> ${esc(v.text)}</div>`).join('') || '<span class="small">Noch nichts gemessen oder behandelt.</span>'}</div>`;
    werteAnzeigen(p);
    startKurve();
  }

  const RHYTHMUS = {sr: 'Sinusrhythmus', st: 'Sinustachykardie', ste: 'Sinusrhythmus, ST-Hebung',
                    vf: 'KAMMERFLIMMERN – Alarm', cpr: 'Herzdruckmassage – Artefakte'};
  function werteAnzeigen(p) {
    const w = p?.werte;
    if (!w || !$('mwHf')) return;
    $('mwHf').textContent = w.rhythmus === 'vf' || w.rhythmus === 'cpr' ? '---' : w.hf;
    $('mwSpo2').textContent = w.spo2 || '--';
    $('mwAf').textContent = w.af || '--';
    $('mwRhythmus').textContent = RHYTHMUS[w.rhythmus] || '';
    $('mwRhythmus').classList.toggle('alarm', w.rhythmus === 'vf');
  }

  function renderAll() {
    if (!isOpen()) return;
    const inc = einsatz();
    if (!inc || inc.closed) { $('monitorEinsatz').textContent = 'Der Einsatz ist beendet.'; $('monitorInhalt').innerHTML = ''; stopKurve(); return; }
    $('monitorEinsatz').textContent = `${inc.title} · ${inc.address}`;
    renderPatienten();
    renderLs();
    // Monitor nicht bei jedem Abfragen neu aufbauen, wenn sich nichts geändert hat (Kurve läuft weiter)
    const p = neuModus ? null : patient();
    const sig = JSON.stringify([patientId, neuModus, p && {...p, werte: p.werte.rhythmus}, inc.notarzt, istLs()]);
    if (sig !== $('monitorInhalt').dataset.sig) {
      $('monitorInhalt').dataset.sig = sig;
      renderInhalt();
    } else {
      werteAnzeigen(p);
    }
  }

  // ---------------------------------------------------------------- EKG- und Pleth-Kurve
  let x = 0, letzterT = 0, phase = 0, plethPhase = 0, letzterSchlag = 0, altE = null, altP = null;
  function ekg(r, ph, t) {
    if (r === 'vf') return .35 * Math.sin(t * 23) + .25 * Math.sin(t * 37 + 1) + .15 * Math.sin(t * 61);
    if (r === 'cpr') return .8 * Math.sin(ph * Math.PI * 2) ** 8 - .1;
    let y = 0;
    y += .12 * Math.exp(-(((ph - .12) / .03) ** 2));          // P
    y -= .12 * Math.exp(-(((ph - .23) / .008) ** 2));         // Q
    y += 1.0 * Math.exp(-(((ph - .25) / .011) ** 2));         // R
    y -= .25 * Math.exp(-(((ph - .275) / .01) ** 2));         // S
    if (r === 'ste') y += .22 * (ph > .28 && ph < .42 ? 1 : 0); // ST-Hebung
    y += .28 * Math.exp(-(((ph - .45) / .05) ** 2));          // T
    return y;
  }
  function zeichne(t) {
    const c = $('monitorKurve'), p = patient();
    if (!c || !p) { raf = null; return; }
    const ctx = c.getContext('2d'), w = p.werte;
    const dt = letzterT ? Math.min(.1, (t - letzterT) / 1000) : 0;
    letzterT = t;
    const hf = w.rhythmus === 'cpr' ? 110 : w.hf || 0;
    const schritt = 110 * dt;
    const vorher = phase;
    phase += hf ? dt * hf / 60 : 0;
    plethPhase += hf ? dt * hf / 60 : 0;
    if (hf && Math.floor(phase) > Math.floor(vorher) && w.rhythmus !== 'vf' && tonAn() && typeof beep === 'function' && t - letzterSchlag > 250) {
      beep(700 + (w.spo2 - 85) * 12, .06, 0, 'sine', .06);
      letzterSchlag = t;
    }
    const n = Math.max(1, Math.round(schritt));
    ctx.lineWidth = 2;
    for (let i = 0; i < n; i++) {
      const xx = (x + i) % c.width;
      if (xx === 0) { altE = altP = null; }
      ctx.fillStyle = '#000';
      ctx.fillRect(xx + 1, 0, 10, c.height);
      const anteil = (n - 1 - i) / n * (hf ? dt * hf / 60 : 0);
      const ph = ((phase - anteil) % 1 + 1) % 1, ppl = ((plethPhase - anteil) % 1 + 1) % 1;
      const yE = 55 - 38 * ekg(w.rhythmus, ph, t / 1000 + i / 200);
      const yP = w.spo2 ? 132 - 20 * (Math.exp(-(((ppl - .3) / .12) ** 2)) + .35 * Math.exp(-(((ppl - .55) / .06) ** 2))) : 132;
      ctx.strokeStyle = w.rhythmus === 'vf' ? '#ff5a5a' : '#3ef07a';
      ctx.beginPath(); ctx.moveTo(xx - 1, altE ?? yE); ctx.lineTo(xx, yE); ctx.stroke();
      ctx.strokeStyle = '#4fd8ff';
      ctx.beginPath(); ctx.moveTo(xx - 1, altP ?? yP); ctx.lineTo(xx, yP); ctx.stroke();
      altE = yE; altP = yP;
    }
    x = (x + n) % c.width;
    if (w.rhythmus === 'vf' && tonAn() && typeof beep === 'function' && t - letzterSchlag > 1200) {
      beep(960, .25, 0, 'square', .05);
      letzterSchlag = t;
    }
    raf = requestAnimationFrame(zeichne);
  }
  function startKurve() {
    const c = $('monitorKurve');
    if (!c) return;
    c.getContext('2d').fillRect(0, 0, c.width, c.height);
    x = 0;
    letzterT = 0;
    altE = altP = null;
    if (!raf) raf = requestAnimationFrame(zeichne);
  }
  function stopKurve() { if (raf) cancelAnimationFrame(raf); raf = null; }

  // ---------------------------------------------------------------- Öffnen, Klicks
  function open(id) {
    incidentId = id;
    patientId = null;
    neuModus = false;
    $('monitorInhalt').dataset.sig = '';
    $('monitorLs').dataset.fuer = '';
    modal.classList.remove('hidden');
    renderAll();
  }
  function close() {
    modal.classList.add('hidden');
    stopKurve();
    document.querySelector(`[data-monitor="${CSS.escape(incidentId || '')}"]`)?.focus();
  }

  modal.addEventListener('click', e => {
    if (e.target === modal) return close();
    const t = e.target.closest('[data-mpatient]');
    if (t) { patientId = t.dataset.mpatient; neuModus = false; $('monitorLs').dataset.fuer = ''; return renderAll(); }
    if (e.target.closest('[data-mneu]')) { neuModus = true; $('monitorLs').dataset.fuer = ''; return renderAll(); }
    const p = patient();
    if (!p) return;
    const mess = e.target.closest('[data-messen]');
    if (mess) return senden('patient', {patient: p.id, art: 'messen', was: mess.dataset.messen});
    const mm = e.target.closest('[data-mm]');
    if (mm) return senden('patient', {patient: p.id, art: mm.dataset.mart, massnahme: mm.dataset.mm});
    if (e.target.closest('#monitorSchock')) {
      if (tonAn() && typeof beep === 'function') { beep(1200, .5, 0, 'sawtooth', .04); }
      return senden('patient', {patient: p.id, art: 'schock'});
    }
  });
  modal.addEventListener('change', e => {
    if (e.target.id === 'monitorTon') localStorage.setItem(TON_KEY, e.target.checked ? '1' : '0');
  });
  $('monitorClose').onclick = close;
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && isOpen()) close(); });
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-monitor]');
    if (b) open(b.dataset.monitor);
  });

  return {open, close, isOpen, render: renderAll};
})();
