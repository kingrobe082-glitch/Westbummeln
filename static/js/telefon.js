// Telefon: Rückfragen und Aufträge zu einem Einsatz (Anrufer, Polizei, Stadtwerke, Krankenhaus …).
// Der Knopf „📞 Telefon“ steht an jedem offenen Einsatz für die Leitstelle und die Gruppenführer des Einsatzes.
// Sprachfunktion: Frage ins Mikrofon sprechen (Spracherkennung des Browsers), Antworten werden vorgelesen.
const WBTelefon = (() => {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const KONTAKTE = JSON.parse($('telefonData')?.textContent || '[]');
  const KLINGELN_MS = 1400;
  let incidentId = null, kontakt = null, busy = false, last = null, rec = null;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const VORLESEN_KEY = 'wbTelefonVorlesen';

  // Gesprochenen Satz einem Gesprächspartner und einer Frage zuordnen (Schlüsselwörter, erstes Muster gewinnt).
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
  function erkennen(text, aktuell) {
    const t = String(text || '').toLowerCase();
    const k = KONTAKT_WORTE.find(([, re]) => re.test(t))?.[0] || aktuell || 'anrufer';
    const f = (FRAGE_WORTE[k] || []).find(([, re]) => re.test(t))?.[0] || null;
    return {kontakt: k, frage: f};
  }

  // Freizeichen (425 Hz) während es klingelt
  function klingeln(ms) {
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
  const STIMME = {anrufer: [1.15, 1.05], polizei: [0.9, 1], stadtwerke: [0.95, 1], krankenhaus: [1.1, 1],
                  objekt: [0.85, 0.95], kbm: [0.8, 0.95]};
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
    $('telefonHoert').textContent = 'Sprich deine Frage, z. B. „Polizei, bitte Straße sperren“.';
    rec.start();
  }

  function verarbeiten(text) {
    const treffer = erkennen(text, kontakt);
    kontakt = treffer.kontakt;
    renderKontakte();
    if (!treffer.frage) {
      $('telefonHoert').textContent = `„${text}“ – das habe ich nicht verstanden. Sag z. B. „Strom abschalten“.`;
      return;
    }
    anrufen(treffer.frage, text);
  }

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
    <div class="telefonGrid"><div id="telefonKontakte" class="telefonKontakte" role="list" aria-label="Gesprächspartner"></div>
    <div class="telefonGespraech"><div id="telefonFragen" class="telefonFragen"></div>
    <div id="telefonAntwort" class="telefonAntwort" aria-live="polite"></div></div></div>
    <h3>Gespräche zu diesem Einsatz</h3><div id="telefonVerlauf" class="telefonVerlauf"></div></div>`;
  document.body.appendChild(modal);

  const einsatz = () => (typeof state !== 'undefined' && state ? state.incidents.find(i => i.id === incidentId) : null);
  const isOpen = () => !modal.classList.contains('hidden');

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
    klingeln(KLINGELN_MS);
    const warten = new Promise(r => setTimeout(r, KLINGELN_MS));
    try {
      const x = await api('anruf', {incident: incidentId, kontakt, frage});
      await warten;
      if (x.state) { setState(x.state); render(); }
      const inc = einsatz();
      last = (inc?.anrufe || []).filter(a => a.kontakt === kontakt).pop();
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
    $('telefonAntwort').innerHTML = '';
    $('telefonHoert').textContent = SR ? '' : 'Spracheingabe geht in Chrome und Edge; hier bitte die Fragen anklicken.';
    $('telefonVorlesen').checked = vorlesenAn();
    renderKontakte();
    renderVerlauf();
    modal.classList.remove('hidden');
    modal.querySelector('[data-kontakt].active, [data-kontakt]')?.focus();
  }

  function close() {
    rec?.abort();
    window.speechSynthesis?.cancel();
    modal.classList.add('hidden');
    document.querySelector(`[data-telefon="${CSS.escape(incidentId || '')}"]`)?.focus();
  }

  modal.addEventListener('click', event => {
    if (event.target === modal) return close();
    const k = event.target.closest('[data-kontakt]');
    if (k) { kontakt = k.dataset.kontakt; $('telefonAntwort').innerHTML = ''; renderKontakte(); return; }
    const f = event.target.closest('[data-frage]');
    if (f) anrufen(f.dataset.frage);
  });
  $('telefonClose').onclick = close;
  $('telefonMikro').onclick = hoeren;
  $('telefonVorlesen').onchange = e => {
    localStorage.setItem(VORLESEN_KEY, e.target.checked ? '1' : '0');
    if (!e.target.checked) window.speechSynthesis?.cancel();
  };
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && isOpen()) close(); });
  document.addEventListener('click', event => {
    const b = event.target.closest('[data-telefon]');
    if (b) open(b.dataset.telefon);
  });

  return {open, close, isOpen, erkennen, kontakte: () => KONTAKTE};
})();
