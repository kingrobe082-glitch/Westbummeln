// Telefon der Leitstelle.
// 1. Übungsnotrufe: Sitzt ein Spieler in der Leitstelle, klingeln Notrufe (Leiste über dem Einsatzformular).
//    Annehmen, vorbereitete Fragen stellen, Notizen machen und aus dem Gespräch den Einsatz anlegen.
// 2. Rückfragen und Aufträge zu einem Einsatz („📞 Telefon“ am Einsatz): Anrufer, Polizei, Stadtwerke …
// Sprachfunktion: Frage ins Mikrofon sprechen (Spracherkennung des Browsers), Antworten werden vorgelesen.
const WBTelefon = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const KONTAKTE = JSON.parse($('telefonData')?.textContent || '[]');
  const NOTRUF_FRAGEN = JSON.parse($('notrufFragenData')?.textContent || '{}');
  const KLINGELN_MS = 1400;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const VORLESEN_KEY = 'wbTelefonVorlesen';
  // modus: 'einsatz' (Rückfragen zu incidentId) oder 'notruf' (Gespräch notrufId)
  let modus = 'einsatz', incidentId = null, notrufId = null, kontakt = null, busy = false, rec = null;
  let pending = null;  // {notruf, notiz, leitung}: Einsatz wird gerade aus einem Notruf angelegt
  const notizen = {};  // Notizen je Notruf, bis der Einsatz angelegt ist

  // ---------------------------------------------------------------- Spracherkennung (Schlüsselwörter)
  const KONTAKT_WORTE = [
    ['polizei', /polizei|streife|absperr|sperr/],
    ['stadtwerke', /stadtwerk|energie|strom|gas(?!t)|wasserdruck|druck im netz|versorger/],
    ['krankenhaus', /krankenhaus|klinik|notaufnahme|schockraum|kapazit|betten|anmeld/],
    ['objekt', /hausverwalt|hausmeister|verwaltung|objekt|schlüssel|schluessel|eigentümer|besitzer/],
    ['kbm', /kreisbrandmeister|\bkbm\b|überörtlich|ueberoertlich|verstärkung|lagemeldung/],
    ['anrufer', /anrufer|melder|rückruf|zurückrufen|zurueckrufen/],
  ];
  const FRAGE_WORTE = {
    anrufer: [['personen', /person|mensch|verletzt|jemand|leute|kind|drin|eingeschlossen/],
              ['zugang', /\bwo\b|zufahrt|weg|hinkommen|einfahrt|anfahrt|hausnummer|eingang/],
              ['lage', /.*/]],
    polizei: [['sperren', /sperr|verkehr|straße|strasse/], ['unterstuetzung', /.*/]],
    stadtwerke: [['strom', /strom|elektr/], ['gas', /gas/], ['wasser', /wasser|druck|löschwasser/]],
    krankenhaus: [['anmelden', /anmeld|patient|bringen|kommen|voranmeld/], ['kapazitaet', /.*/]],
    objekt: [['schluessel', /schlüssel|schluessel|aufschließ|aufschliess|kommen|zugang/], ['auskunft', /.*/]],
    kbm: [['kraefte', /kräfte|kraefte|verstärkung|anforder|nachforder|überörtlich|hilfe/], ['lage', /.*/]],
  };
  const NOTRUF_WORTE = [
    ['wer', /name|heißen|heissen|\bwer\b|rückruf|nummer/],
    ['personen', /person|mensch|verletzt|jemand|leute|wie viele|eingeschlossen|drin/],
    ['gefahr', /gefahr|rauch|gas|strom|verkehr|ausbreit|explo/],
    ['wo', /\bwo\b|adresse|straße|strasse|\bort\b|hausnummer|wohin/],
    ['was', /\bwas\b|passiert|\blos\b|notfall|geschehen|brennt/],
  ];
  function erkennen(text, aktuell) {
    const t = String(text || '').toLowerCase();
    const k = KONTAKT_WORTE.find(([, re]) => re.test(t))?.[0] || aktuell || 'anrufer';
    const f = (FRAGE_WORTE[k] || []).find(([, re]) => re.test(t))?.[0] || null;
    return {kontakt: k, frage: f};
  }
  const erkennenNotruf = text => NOTRUF_WORTE.find(([, re]) => re.test(String(text || '').toLowerCase()))?.[0] || null;

  // ---------------------------------------------------------------- Ton und Stimme
  function freizeichen(ms) {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = ctx.createOscillator(), gain = ctx.createGain();
      osc.frequency.value = 425;
      gain.gain.value = 0.08;
      osc.connect(gain).connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + Math.min(ms, 1000) / 1000);
      osc.onended = () => ctx.close();
    } catch (e) { /* ohne Ton */ }
  }
  const vorlesenAn = () => localStorage.getItem(VORLESEN_KEY) !== '0';
  const STIMME = {anrufer: [1.15, 1.05], notruf: [1.2, 1.12], polizei: [0.9, 1], stadtwerke: [0.95, 1],
                  krankenhaus: [1.1, 1], objekt: [0.85, 0.95], kbm: [0.8, 0.95]};
  function vorlesen(text, wer) {
    if (!vorlesenAn() || !window.speechSynthesis) return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'de-DE';
    const stimme = speechSynthesis.getVoices().find(v => v.lang?.toLowerCase().startsWith('de'));
    if (stimme) u.voice = stimme;
    [u.pitch, u.rate] = STIMME[wer] || [1, 1];
    speechSynthesis.speak(u);
  }

  // ---------------------------------------------------------------- Fenster
  const modal = document.createElement('div');
  modal.id = 'telefonModal';
  modal.className = 'settingsModal hidden';
  modal.setAttribute('role', 'dialog');
  modal.setAttribute('aria-modal', 'true');
  modal.setAttribute('aria-labelledby', 'telefonTitle');
  modal.innerHTML = `<div class="settingsCard telefonCard"><div class="settingsHead"><h2 id="telefonTitle">📞 Telefon</h2>
    <button type="button" id="telefonClose" aria-label="Telefon schließen">×</button></div>
    <p id="telefonEinsatz" class="small telefonEinsatz"></p>
    <div class="telefonSprache"><button type="button" id="telefonMikro" title="Spracherkennung des Browsers: In Chrome und Edge geht die Aufnahme dafür an den Browser-Hersteller (Google bzw. Microsoft).">🎙️ Sprechen</button>
    <label class="small"><input type="checkbox" id="telefonVorlesen"> Antworten vorlesen</label>
    <span id="telefonHoert" class="small telefonHoert" aria-live="polite"></span></div>
    <div id="telefonKontaktBody"><div class="telefonGrid"><div id="telefonKontakte" class="telefonKontakte" role="list" aria-label="Gesprächspartner"></div>
    <div class="telefonGespraech"><div id="telefonFragen" class="telefonFragen"></div>
    <div id="telefonAntwort" class="telefonAntwort" aria-live="polite"></div></div></div>
    <h3>Gespräche zu diesem Einsatz</h3><div id="telefonVerlauf" class="telefonVerlauf"></div></div>
    <div id="telefonNotrufBody" class="hidden"><div class="telefonGrid"><div id="notrufFragen" class="telefonFragen"></div>
    <div class="telefonGespraech"><div id="notrufGespraech" class="notrufGespraech" aria-live="polite"></div>
    <label class="settingsLabel">Notiz (kommt ins Einsatztagebuch)<textarea id="notrufNotiz" rows="3" maxlength="500" placeholder="z. B. Person am Fenster 2. OG, Zufahrt über den Hof"></textarea></label>
    <div class="row notrufAktionen"><button type="button" id="notrufEinsatz" class="danger">🚒 Einsatz anlegen</button>
    <button type="button" id="notrufAuflegen">Auflegen (kein Einsatz)</button></div></div></div></div></div>`;
  document.body.appendChild(modal);

  // Eigenes Modul „Notrufe“ (nur Leitstelle), vor „Einsätze und Disposition“
  const panel = document.createElement('section');
  panel.id = 'notrufPanel';
  panel.className = 'panel wide hidden';
  panel.innerHTML = '<h2>Notrufe</h2>';
  const leiste = document.createElement('div');
  leiste.id = 'notrufLeiste';
  leiste.className = 'notrufLeiste';
  leiste.setAttribute('aria-live', 'polite');
  panel.appendChild(leiste);
  const hinweis = document.createElement('div');
  hinweis.id = 'notrufHinweis';
  hinweis.className = 'notrufHinweis hidden';
  const form = $('aaoForm');
  $('incidentsPanel')?.before(panel);
  form?.insertBefore(hinweis, form.firstChild);

  const hatState = () => typeof state !== 'undefined' && state;
  const istLs = () => hatState() && typeof me !== 'undefined' && state.dispatcher === me;
  const einsatz = () => (hatState() ? state.incidents.find(i => i.id === incidentId) : null);
  const notrufe = () => (hatState() ? state.notrufe || [] : []);
  const notruf = id => notrufe().find(n => n.id === (id ?? notrufId));
  const isOpen = () => !modal.classList.contains('hidden');
  const uhr = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
  const jetzt = () => (typeof serverNow === 'function' ? serverNow() : Date.now() / 1000);

  function zeigeModus(m) {
    modus = m;
    $('telefonKontaktBody').classList.toggle('hidden', m !== 'einsatz');
    $('telefonNotrufBody').classList.toggle('hidden', m !== 'notruf');
  }

  // ---------------------------------------------------------------- Rückfragen zum Einsatz
  function renderKontakte() {
    $('telefonKontakte').innerHTML = KONTAKTE.map(k => `<button type="button" role="listitem" data-kontakt="${esc(k.key)}"
      class="${k.key === kontakt ? 'active' : ''}" aria-pressed="${k.key === kontakt}"><span aria-hidden="true">${esc(k.icon)}</span> ${esc(k.name)}</button>`).join('');
    const k = KONTAKTE.find(x => x.key === kontakt);
    $('telefonFragen').innerHTML = k
      ? `<p class="small">Was möchtest du ${esc(k.name)} fragen oder sagen?</p>` + k.fragen.map(f => `<button type="button"
          data-frage="${esc(f.key)}" ${busy ? 'disabled' : ''}>${f.auftrag ? '📋 ' : '❓ '}${esc(f.text)}</button>`).join('')
      : '<p class="small">Wähle links, wen du anrufen möchtest.</p>';
  }

  function renderVerlauf() {
    const inc = einsatz();
    $('telefonEinsatz').textContent = inc ? `${inc.title} · ${inc.address}` : 'Einsatz ist beendet.';
    const anrufe = (inc?.anrufe || []).slice().reverse();
    $('telefonVerlauf').innerHTML = anrufe.length ? anrufe.map(a => `<div class="item"><span class="small">${esc(a.zeit)} · ${esc(a.von)} → ${esc(a.icon)} ${esc(a.name)}</span>
      <div><b>${esc(a.frage)}</b></div><div class="telefonZitat">„${esc(a.antwort)}“</div></div>`).join('')
      : '<p class="small">Noch keine Gespräche.</p>';
  }

  async function anrufen(frage, gesprochen = '') {
    if (busy || !kontakt) return;
    const k = KONTAKTE.find(x => x.key === kontakt), f = k.fragen.find(x => x.key === frage);
    busy = true;
    renderKontakte();
    $('telefonAntwort').innerHTML = `<div class="telefonKlingelt">📞 Es klingelt bei ${esc(k.name)} …</div>`;
    freizeichen(KLINGELN_MS);
    const warten = new Promise(r => setTimeout(r, KLINGELN_MS));
    try {
      const x = await api('anruf', {incident: incidentId, kontakt, frage});
      await warten;
      if (x.state) { setState(x.state); render(); }
      const last = (einsatz()?.anrufe || []).filter(a => a.kontakt === kontakt).pop();
      $('telefonAntwort').innerHTML = `<div class="telefonFrage">Du: ${gesprochen ? `„${esc(gesprochen)}“ → ` : ''}${esc(f.text)}</div>
        <div class="telefonZitat"><b>${esc(k.icon)} ${esc(k.name)}:</b> „${esc(last?.antwort || '…')}“</div>`;
      if (last) vorlesen(last.antwort, kontakt);
    } catch (e) {
      await warten;
      $('telefonAntwort').innerHTML = `<div class="telefonFehler">${esc(e.message)}</div>`;
    } finally {
      busy = false;
      renderKontakte();
      renderVerlauf();
    }
  }

  function open(id) {
    incidentId = id;
    kontakt = kontakt || 'anrufer';
    zeigeModus('einsatz');
    $('telefonTitle').textContent = '📞 Telefon';
    $('telefonAntwort').innerHTML = '';
    oeffnen();
    renderKontakte();
    renderVerlauf();
    modal.querySelector('[data-kontakt].active, [data-kontakt]')?.focus();
  }

  // ---------------------------------------------------------------- Notruf-Gespräch
  function renderNotruf() {
    const n = notruf();
    if (!n) {
      $('telefonEinsatz').textContent = 'Das Gespräch ist beendet.';
      $('notrufFragen').innerHTML = '';
      $('notrufEinsatz').disabled = $('notrufAuflegen').disabled = true;
      return;
    }
    $('notrufEinsatz').disabled = $('notrufAuflegen').disabled = busy;
    $('telefonTitle').textContent = `🚨 Notruf · Leitung ${n.leitung}`;
    $('telefonEinsatz').textContent = `Im Gespräch seit ${n.zeit}${n.name ? ' · Anrufer: ' + n.name : ''}`;
    const gefragt = new Set(n.antworten.map(a => a.frage));
    $('notrufFragen').innerHTML = '<p class="small">Frage den Anrufer ab:</p>' + Object.entries(NOTRUF_FRAGEN).map(([key, text]) =>
      `<button type="button" data-notruffrage="${esc(key)}" class="${gefragt.has(key) ? 'gefragt' : ''}" ${busy || gefragt.has(key) ? 'disabled' : ''}>${gefragt.has(key) ? '✓ ' : '❓ '}${esc(text)}</button>`).join('');
    $('notrufGespraech').innerHTML = n.antworten.length
      ? n.antworten.map(a => `<div class="telefonFrage">Du: ${esc(a.text)}</div><div class="telefonZitat">„${esc(a.antwort)}“</div>`).join('')
      : '<div class="telefonZitat">„Notruf Feuerwehr und Rettungsdienst?“ – „Hallo? Bitte, Sie müssen kommen!“</div>';
  }

  async function notrufFrage(frage, gesprochen = '') {
    const n = notruf();
    if (busy || !n) return;
    busy = true;
    renderNotruf();
    try {
      const x = await api('notruf_frage', {notruf: n.id, frage});
      if (x.state) { setState(x.state); render(); }
      const a = notruf()?.antworten.find(y => y.frage === frage);
      if (a) vorlesen(a.antwort, 'notruf');
      $('telefonHoert').textContent = gesprochen ? `„${gesprochen}“` : '';
    } catch (e) {
      $('telefonHoert').textContent = e.message;
    } finally {
      busy = false;
      renderNotruf();
      $('notrufGespraech').scrollTop = $('notrufGespraech').scrollHeight;
    }
  }

  function openNotruf(id) {
    notrufId = id;
    zeigeModus('notruf');
    $('notrufNotiz').value = notizen[id] || '';
    oeffnen();
    renderNotruf();
    modal.querySelector('[data-notruffrage]:not([disabled])')?.focus();
  }

  async function annehmen(id) {
    try {
      const x = await api('notruf_annehmen', {notruf: id});
      if (x.state) { setState(x.state); render(); }
      openNotruf(id);
      vorlesen('Hallo? Bitte, Sie müssen kommen!', 'notruf');
    } catch (e) {
      notice(e.message);
    }
  }

  async function auflegen() {
    const n = notruf();
    if (!n) return;
    try {
      const x = await api('notruf_auflegen', {notruf: n.id});
      if (x.state) { setState(x.state); render(); }
      delete notizen[n.id];
      close();
    } catch (e) {
      $('telefonHoert').textContent = e.message;
    }
  }

  function einsatzAnlegen() {
    const n = notruf();
    if (!n) return;
    notizen[n.id] = $('notrufNotiz').value;
    pending = {notruf: n.id, leitung: n.leitung};
    close();
    const adresse = $('address'), titel = $('title');
    if (n.ort && [...adresse.options].some(o => o.value === n.ort)) adresse.value = n.ort;
    if (n.meldebild && !titel.value) titel.value = n.meldebild;
    adresse.dispatchEvent(new Event('change'));
    renderHinweis();
    form?.scrollIntoView({behavior: 'smooth', block: 'start'});
    $('stichwort')?.focus();
  }

  function renderHinweis() {
    const n = pending && notruf(pending.notruf);
    if (pending && !n) pending = null;
    hinweis.classList.toggle('hidden', !pending);
    hinweis.innerHTML = pending ? `🚨 Einsatz aus dem Notruf auf Leitung ${esc(pending.leitung)}: Stichwort wählen, prüfen und alarmieren.
      <button type="button" data-zumnotruf="${esc(pending.notruf)}">Zurück zum Gespräch</button>` : '';
  }

  // ---------------------------------------------------------------- Notruf-Leiste
  function renderLeiste() {
    const liste = istLs() ? notrufe() : [];
    panel.classList.toggle('hidden', !istLs());
    panel.classList.toggle('klingelt', liste.some(n => n.state === 'klingelt'));
    if (!liste.length) {
      leiste.innerHTML = `<p class="small notrufFrei">${state?.notrufe_an === false || state?.einsatz_pause
        ? 'Übungsnotrufe sind aus (Raumeinstellungen bzw. Pause).' : 'Alle Leitungen frei – der nächste Notruf kommt bestimmt.'}</p>`;
      return;
    }
    const t = jetzt();
    leiste.innerHTML = liste.map(n => {
      const meins = n.bei === me;
      const knopf = n.state === 'klingelt'
        ? `<button type="button" class="danger" data-annehmen="${esc(n.id)}">📞 Annehmen</button>`
        : meins ? `<button type="button" data-zumnotruf="${esc(n.id)}">Zum Gespräch</button>` : '';
      const text = n.state === 'klingelt' ? `klingelt · ${uhr(Math.max(0, t - n.seit))}`
        : meins ? 'im Gespräch' : `im Gespräch bei ${esc(n.bei_name || 'jemand anderem')}`;
      return `<div class="notrufZeile" data-state="${esc(n.state)}"><span>🚨 <b>Notruf · Leitung ${esc(n.leitung)}</b> · ${text}</span>${knopf}</div>`;
    }).join('');
  }

  function renderAll() {
    renderLeiste();
    renderHinweis();
    if (!isOpen()) return;
    if (modus === 'notruf') renderNotruf();
  }

  // Klingeln, solange ein Notruf auf Annahme wartet (Ton nur, wenn „Ton: an“)
  setInterval(() => {
    if (istLs() && notrufe().some(n => n.state === 'klingelt')) {
      if (typeof beep === 'function') { beep(425, .9, 0, 'sine', .12); beep(425, .9, 1.4, 'sine', .12); }
      renderLeiste();
    }
  }, 4000);

  // ---------------------------------------------------------------- Mikrofon
  function mikroAnzeigen(an) {
    const b = $('telefonMikro');
    b.classList.toggle('sending', an);
    b.textContent = an ? '🎙️ Ich höre zu … (Klick zum Abbrechen)' : '🎙️ Sprechen';
  }

  function hoeren() {
    if (rec) { rec.abort(); return; }
    if (!SR) {
      $('telefonHoert').textContent = 'Spracheingabe kann dieser Browser nicht (geht in Chrome und Edge) – klicke die Fragen an.';
      return;
    }
    if (busy) return;
    window.speechSynthesis?.cancel();
    rec = new SR();
    rec.lang = 'de-DE';
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    let fertig = false;
    rec.onresult = e => {
      const text = [...e.results].map(r => r[0].transcript).join(' ').trim();
      $('telefonHoert').textContent = `„${text}“`;
      if (e.results[e.results.length - 1].isFinal && !fertig) { fertig = true; verarbeiten(text); }
    };
    rec.onerror = e => {
      $('telefonHoert').textContent = e.error === 'not-allowed' || e.error === 'service-not-allowed'
        ? 'Mikrofon ist nicht erlaubt – bitte im Browser freigeben.'
        : e.error === 'no-speech' ? 'Nichts gehört – bitte noch einmal.' : 'Nicht verstanden – bitte noch einmal.';
    };
    rec.onend = () => { rec = null; mikroAnzeigen(false); };
    mikroAnzeigen(true);
    $('telefonHoert').textContent = modus === 'notruf'
      ? 'Sprich deine Frage, z. B. „Wo genau ist das?“ oder „Ist jemand verletzt?“'
      : 'Sprich deine Frage, z. B. „Polizei, bitte Straße sperren“.';
    rec.start();
  }

  function verarbeiten(text) {
    if (modus === 'notruf') {
      const frage = erkennenNotruf(text);
      if (!frage) { $('telefonHoert').textContent = `„${text}“ – das habe ich nicht verstanden. Frag z. B. „Was ist passiert?“`; return; }
      notrufFrage(frage, text);
      return;
    }
    const treffer = erkennen(text, kontakt);
    kontakt = treffer.kontakt;
    renderKontakte();
    if (!treffer.frage) {
      $('telefonHoert').textContent = `„${text}“ – das habe ich nicht verstanden. Sag z. B. „Strom abschalten“.`;
      return;
    }
    anrufen(treffer.frage, text);
  }

  // ---------------------------------------------------------------- Öffnen, schließen, Klicks
  function oeffnen() {
    $('telefonHoert').textContent = SR ? '' : 'Spracheingabe geht in Chrome und Edge; hier bitte die Fragen anklicken.';
    $('telefonVorlesen').checked = vorlesenAn();
    modal.classList.remove('hidden');
  }

  function close() {
    rec?.abort();
    window.speechSynthesis?.cancel();
    if (modus === 'notruf' && notrufId) notizen[notrufId] = $('notrufNotiz').value;
    modal.classList.add('hidden');
    if (modus === 'einsatz') document.querySelector(`[data-telefon="${CSS.escape(incidentId || '')}"]`)?.focus();
  }

  modal.addEventListener('click', event => {
    if (event.target === modal) return close();
    const k = event.target.closest('[data-kontakt]');
    if (k) { kontakt = k.dataset.kontakt; $('telefonAntwort').innerHTML = ''; renderKontakte(); return; }
    const f = event.target.closest('[data-frage]');
    if (f) return anrufen(f.dataset.frage);
    const nf = event.target.closest('[data-notruffrage]');
    if (nf) notrufFrage(nf.dataset.notruffrage);
  });
  $('telefonClose').onclick = close;
  $('telefonMikro').onclick = hoeren;
  $('notrufEinsatz').onclick = einsatzAnlegen;
  $('notrufAuflegen').onclick = auflegen;
  $('notrufNotiz').oninput = e => { if (notrufId) notizen[notrufId] = e.target.value; };
  $('telefonVorlesen').onchange = e => {
    localStorage.setItem(VORLESEN_KEY, e.target.checked ? '1' : '0');
    if (!e.target.checked) window.speechSynthesis?.cancel();
  };
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && isOpen()) close(); });
  document.addEventListener('click', event => {
    const b = event.target.closest('[data-telefon]');
    if (b) return open(b.dataset.telefon);
    const a = event.target.closest('[data-annehmen]');
    if (a) return annehmen(a.dataset.annehmen);
    const z = event.target.closest('[data-zumnotruf]');
    if (z) openNotruf(z.dataset.zumnotruf);
  });

  // Für aao.js: Daten des Notrufs beim Anlegen mitschicken, danach aufräumen.
  function notrufDaten() {
    if (!pending || !notruf(pending.notruf)) { pending = null; return {}; }
    return {notruf: pending.notruf, notiz: notizen[pending.notruf] || ''};
  }
  function notrufFertig() {
    if (pending) delete notizen[pending.notruf];
    pending = null;
    renderHinweis();
  }

  return {open, close, isOpen, erkennen, erkennenNotruf, render: renderAll, notrufDaten, notrufFertig,
          kontakte: () => KONTAKTE};
})();
