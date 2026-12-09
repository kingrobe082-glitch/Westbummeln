'use strict';
// Raumeinstellungen für die Raumverwaltung: KI & Einsätze, AAO, Stichworte, Fahrzeuge, Funkkanäle, Wetter, Discord.
// Gespeichert wird über die Aktion „settings“ (game/engine.py, _settings); nur die Raumverwaltung darf das.
// Die Fenster-Inhalte werden beim Öffnen und nach dem Speichern neu gezeichnet, nicht bei jeder Abfrage,
// damit Eingaben nicht verloren gehen.
const WBEinstellungen = (() => {
  const $ = id => document.getElementById(id);
  const escape = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const WETTER = ['Sonnig', 'Bewölkt', 'Regen', 'Nebel', 'Windig'];
  // AAO-Stichworte (templates/index.html, json_script „aaoData“): erst beim Öffnen lesen, das Datenelement
  // steht im HTML hinter diesem Skript.
  let AAO = null;
  const aaoListe = () => {
    if (!AAO) { try { AAO = JSON.parse($('aaoData').textContent); } catch { AAO = []; } }
    return AAO;
  };
  let tab = 'ki', aaoKey = '', query = '';

  const modal = () => $('settingsModal');
  const isOpen = () => !modal().classList.contains('hidden');

  function open() {
    modal().classList.remove('hidden');
    document.body.classList.add('settingsOpen');
    draw();
    modal().querySelector('.settingsTabs button[aria-selected="true"]')?.focus();
  }

  function close() {
    modal().classList.add('hidden');
    document.body.classList.remove('settingsOpen');
    $('openSettings')?.focus();
  }

  // Ergebnis im Fenster zeigen (die Meldung oben auf der Seite liegt hinter dem Fenster).
  async function save(data) {
    $('notice').textContent = '';
    await send('settings', data);
    const fehler = $('notice').textContent;
    const box = $('settingsNotice');
    box.textContent = fehler || '✓ Gespeichert';
    box.classList.toggle('error', Boolean(fehler));
    if (isOpen() && !fehler) draw();
  }

  // ------------------------------------------------------------ KI & Einsätze
  // Häufigkeit neuer Einsätze: Reglerstufen wie engine.EINSATZ_HAEUFIGKEITEN.
  const RATE = [[0.5, 'Sehr selten'], [0.75, 'Selten'], [1, 'Normal'], [1.5, 'Oft'], [2, 'Sehr oft']];
  const STUFE = {voll: 'volle KI (1 Spieler)', schwach: 'abgeschwächt (2–4 Spieler: KI wartet länger)',
                 aus: 'keine KI (ab 5 Spielern)'};

  function drawKi() {
    const s = state || {};
    const idx = Math.max(0, RATE.findIndex(([w]) => w === (s.einsatz_haeufigkeit ?? 1)));
    const vol = $('volume')?.value ?? 55;
    const lsBesetzt = s.ai_dispatcher === false;
    return `<h3>Neue Einsätze</h3>
      <p class="small">Solange niemand die Leitstelle besetzt, entstehen neue Einsätze automatisch.${lsBesetzt ? ' <b>Gerade besetzt ein Spieler die Leitstelle – er legt Einsätze selbst an.</b>' : ''}</p>
      <div class="row"><button type="button" id="kiPause" aria-pressed="${s.einsatz_pause ? 'true' : 'false'}">${s.einsatz_pause ? '▶ Einsätze fortsetzen' : '⏸ Neue Einsätze pausieren'}</button>
        <span class="small">${s.einsatz_pause ? 'Pausiert – laufende Einsätze gehen weiter.' : 'Läuft.'}</span></div>
      <label class="settingsLabel">Häufigkeit: <b id="kiRateText">${RATE[idx][1]}</b>
        <input id="kiRate" type="range" min="0" max="${RATE.length - 1}" step="1" value="${idx}" aria-valuetext="${RATE[idx][1]}"></label>
      <h3>KI</h3>
      <p class="small">Die KI springt nur ein, solange niemand den Platz besetzt. Jetzt: <b>${escape(STUFE[s.ki_stufe] || STUFE.voll)}</b>.</p>
      <label class="settingsCheck"><input type="checkbox" id="kiLs" ${s.ki_leitstelle !== false ? 'checked' : ''}> KI-Leitstelle alarmiert neue Einsätze (sonst nur anlegen)</label>
      <label class="settingsCheck"><input type="checkbox" id="kiNotrufe" ${s.notrufe_an !== false ? 'checked' : ''}> Übungsnotrufe: Sitzt ein Spieler in der Leitstelle, klingeln Notrufe – annehmen, abfragen, Einsatz anlegen</label>
      <label class="settingsCheck"><input type="checkbox" id="kiGf" ${s.ki_gf !== false ? 'checked' : ''}> KI-Gruppenführer übernehmen unbesetzte Fahrzeuge an der Einsatzstelle</label>
      <label class="settingsCheck"><input type="checkbox" id="kiSpieler" ${s.ki_nach_spielern !== false ? 'checked' : ''}> KI nach Spielerzahl: ab 2 Spielern abgeschwächt, ab 5 Spielern aus</label>
      <h3>Lautstärke</h3>
      <p class="small">Nur für dich, in diesem Browser gespeichert (gleich dem Regler oben).</p>
      <label class="settingsLabel">Lautstärke: <b id="kiVolText">${vol} %</b>
        <input id="kiVolume" type="range" min="0" max="100" value="${vol}"></label>`;
  }

  function bindKi() {
    $('kiPause')?.addEventListener('click', () => save({kind: 'pause', paused: !state?.einsatz_pause}));
    const rate = $('kiRate');
    rate?.addEventListener('input', () => {
      $('kiRateText').textContent = RATE[rate.value][1];
      rate.setAttribute('aria-valuetext', RATE[rate.value][1]);
    });
    rate?.addEventListener('change', () => save({kind: 'ki', haeufigkeit: RATE[rate.value][0]}));
    $('kiLs')?.addEventListener('change', e => save({kind: 'ki', ki_leitstelle: e.target.checked}));
    $('kiNotrufe')?.addEventListener('change', e => save({kind: 'ki', notrufe_an: e.target.checked}));
    $('kiGf')?.addEventListener('change', e => save({kind: 'ki', ki_gf: e.target.checked}));
    $('kiSpieler')?.addEventListener('change', e => save({kind: 'ki', ki_nach_spielern: e.target.checked}));
    const vol = $('kiVolume');
    vol?.addEventListener('input', () => {
      $('kiVolText').textContent = `${vol.value} %`;
      setVolume(vol.value);
    });
  }

  // Lautstärke: Regler in der Kopfzeile (app.js, fme.js lesen ihn) und hier; im Browser gemerkt.
  const VOLUME_KEY = 'wb_volume';
  function setVolume(value) {
    const header = $('volume');
    if (header) header.value = value;
    try { localStorage.setItem(VOLUME_KEY, String(value)); } catch { /* Speicher gesperrt */ }
  }
  function initVolume() {
    const header = $('volume');
    if (!header) return;
    try {
      const saved = localStorage.getItem(VOLUME_KEY);
      if (saved !== null && saved !== '' && !Number.isNaN(Number(saved))) header.value = saved;
    } catch { /* Speicher gesperrt */ }
    header.addEventListener('input', () => {
      setVolume(header.value);
      if (isOpen() && tab === 'ki' && $('kiVolume')) { $('kiVolume').value = header.value; $('kiVolText').textContent = `${header.value} %`; }
    });
  }

  // ------------------------------------------------------------ AAO
  // Eigene Stichworte (state.stichworte_eigen) stehen als eigene Gruppe in der Auswahl; „＋ Neues eigenes
  // Stichwort“ öffnet ein leeres Formular. Gespeichert über settings/stichwort_eigen (game/engine.py).
  const NEU = '__neu';
  const kompakt = t => String(t || '').replace(/\s/g, '').toUpperCase();

  function drawAao() {
    const eigen = state?.aao_eigen || {};
    const eigene = state?.stichworte_eigen || {};
    const groups = {};
    const AAO = aaoListe();
    aaoKey = aaoKey || AAO[0]?.key || '';
    if (aaoKey !== NEU && !AAO.some(x => x.key === aaoKey) && !eigene[aaoKey]) aaoKey = AAO[0]?.key || '';
    for (const s of AAO) (groups[s.gruppe] ||= []).push(s);
    const options = Object.entries(groups).map(([gruppe, list]) => `<optgroup label="${escape(gruppe)}">` +
      list.map(s => `<option value="${escape(s.key)}" ${s.key === aaoKey ? 'selected' : ''}>${eigen[s.key] ? '✏️ ' : ''}${escape(s.key)} · ${escape(s.name)}</option>`).join('') +
      '</optgroup>').join('') +
      `<optgroup label="Eigene Stichworte">${Object.entries(eigene).map(([key, d]) =>
        `<option value="${escape(key)}" ${key === aaoKey ? 'selected' : ''}>⭐ ${escape(key)} · ${escape(d.name)}</option>`).join('')}
        <option value="${NEU}" ${aaoKey === NEU ? 'selected' : ''}>＋ Neues eigenes Stichwort …</option></optgroup>`;
    if (aaoKey === NEU || eigene[aaoKey]) return drawEigenes(options, aaoKey === NEU ? null : aaoKey, eigene[aaoKey]);
    const s = AAO.find(x => x.key === aaoKey) || AAO[0];
    if (!s) return '<p class="small">Keine AAO geladen.</p>';
    const changed = Object.keys(eigen);
    return `<p class="small">Welche Fahrzeuge die Leitstelle und die KI-Leitstelle je Stichwort alarmieren – nur für diesen Raum.</p>
      <label class="settingsLabel">Stichwort<select id="aaoSelect">${options}</select></label>
      <p class="small">${escape(s.beschreibung || '')}${s.basis ? ` · baut auf <b>${escape(s.basis)}</b> auf (dessen Fahrzeuge kommen dazu)` : ''}</p>
      <label class="settingsLabel">Alarmierung${eigen[s.key] ? ' <span class="badgeEigen">angepasst</span>' : ''}
        <textarea id="aaoText" rows="4" spellcheck="false">${escape(eigen[s.key] || s.alarm)}</textarea></label>
      <p class="small settingsHelp">Form: <code>Einheit: Anzahl Typ, Anzahl Typ; Einheit: …</code> · Einheiten: <code>zuständig</code>, <code>LZ1</code>–<code>LZ6</code>, <code>alle LZ</code>, <code>LZ1 oder LZ6</code> (nächstes) · Typgruppe <code>1 HLF/LF</code>, <code>1 DLK</code> · Sonderfall <code>(LZ6: TLF 16/25)</code> · nur bei Bedarf <code>[Grund]</code></p>
      <p class="small">Standard: <code>${escape(s.alarm || '– (keine Feuerwehr)')}</code>${s.meldungen?.includes('Rettungsdienst') ? ' · Rettungsdienst (RTW/NEF) alarmiert die Leitstelle dazu.' : ''}</p>
      <div class="row"><button type="button" id="aaoSave">Speichern</button><button type="button" id="aaoReset" ${eigen[s.key] ? '' : 'disabled'}>Auf Standard zurücksetzen</button></div>
      ${changed.length ? `<p class="small">Angepasst: ${changed.map(k => `<b>${escape(k)}</b>`).join(', ')}</p>` : ''}`;
  }

  function drawEigenes(options, key, d) {
    d = d || {name: '', beschreibung: '', alarm: '', wie: 'B 1', rtw: 0, nef: 0};
    const arten = aaoListe().filter(s => s.art).map(s =>
      `<option value="${escape(s.key)}" ${s.key === d.wie ? 'selected' : ''}>${escape(s.key)} · ${escape(s.name)}</option>`).join('');
    const zahl = (id, wert, max, label) => `<label class="settingsLabel eigenZahl">${label}<input id="${id}" type="number" min="0" max="${max}" value="${wert}"></label>`;
    return `<p class="small">Eigene Stichworte gelten nur in diesem Raum (und in deinen neuen Räumen). Die Leitstelle wählt sie wie jedes andere Stichwort; die KI-Leitstelle erzeugt sie nicht von selbst.</p>
      <label class="settingsLabel">Stichwort<select id="aaoSelect">${options}</select></label>
      <div class="eigenGrid">
        <label class="settingsLabel">Stichwort (Kürzel)<input id="eKey" maxlength="16" value="${escape(key || '')}" ${key ? 'readonly' : ''} placeholder="z. B. BMA E oder TH Tür" autocomplete="off" spellcheck="false"></label>
        <label class="settingsLabel">Name / Meldebild<input id="eName" maxlength="40" value="${escape(d.name)}" placeholder="z. B. Brandmeldeanlage Altenheim"></label>
      </div>
      <label class="settingsLabel">Beschreibung (optional)<input id="eBeschreibung" maxlength="120" value="${escape(d.beschreibung)}"></label>
      <label class="settingsLabel">Einsatz läuft ab wie<select id="eWie">${arten}</select></label>
      <label class="settingsLabel">Alarmierung (AAO)<textarea id="eAlarm" rows="3" spellcheck="false" placeholder="zuständig: 1 HLF 20, 1 LF 20; LZ1: 1 DLK 23/12">${escape(d.alarm)}</textarea></label>
      <p class="small settingsHelp">Form: <code>Einheit: Anzahl Typ, Anzahl Typ; Einheit: …</code> · Einheiten: <code>zuständig</code>, <code>LZ1</code>–<code>LZ6</code>, <code>alle LZ</code>, <code>LZ1 oder LZ6</code> · <code>LZ5: alle</code> = ganzer Zug · leer = nur Rettungsdienst</p>
      <div class="row">${zahl('eRtw', d.rtw, 5, 'RTW')}${zahl('eNef', d.nef, 2, 'NEF')}</div>
      <div class="row"><button type="button" id="eSave">${key ? 'Speichern' : 'Stichwort anlegen'}</button>
        ${key ? '<button type="button" id="eDelete" class="danger">Löschen</button>' : ''}</div>`;
  }

  function bindEigenes() {
    $('eSave')?.addEventListener('click', async () => {
      const stichwort = $('eKey').value.trim();
      await save({kind: 'stichwort_eigen', stichwort, name: $('eName').value, beschreibung: $('eBeschreibung').value,
                  wie: $('eWie').value, alarm: $('eAlarm').value, rtw: Number($('eRtw').value) || 0, nef: Number($('eNef').value) || 0});
      if ($('settingsNotice').classList.contains('error')) return;
      aaoKey = Object.keys(state?.stichworte_eigen || {}).find(k => kompakt(k) === kompakt(stichwort)) || aaoKey;
      draw();
    });
    $('eDelete')?.addEventListener('click', async () => {
      if (!confirm(`Eigenes Stichwort „${aaoKey}“ löschen?`)) return;
      const key = aaoKey;
      aaoKey = '';
      await save({kind: 'stichwort_eigen', stichwort: key, loeschen: true});
    });
  }

  function bindAao() {
    $('aaoSelect')?.addEventListener('change', e => { aaoKey = e.target.value; $('settingsNotice').textContent = ''; draw(); });
    bindEigenes();
    $('aaoSave')?.addEventListener('click', () => save({kind: 'aao', stichwort: aaoKey, alarm: $('aaoText').value}));
    $('aaoReset')?.addEventListener('click', () => save({kind: 'aao', stichwort: aaoKey, alarm: ''}));
  }

  // ------------------------------------------------------------ Stichworte (Häufigkeit für die KI-Leitstelle)
  const HAEUFIGKEIT = [[0, 'Aus'], [0.5, 'Selten'], [1, 'Normal'], [2, 'Oft'], [4, 'Sehr oft']];
  let KI = null;
  const kiListe = () => {
    if (!KI) { try { KI = JSON.parse($('kiStichwortData').textContent); } catch { KI = []; } }
    return KI;
  };
  let faktoren = null;  // Entwurf bis „Speichern“

  function drawStichworte() {
    const liste = kiListe();
    if (!liste.length) return '<p class="small">Keine Stichworte geladen.</p>';
    faktoren = faktoren || {...(state?.stichwort_faktor || {})};
    const f = key => faktoren[key] ?? 1;
    const summe = liste.reduce((s, e) => s + e.gewicht * f(e.key), 0);
    const rows = liste.map(e => {
      const anteil = summe ? Math.round(100 * e.gewicht * f(e.key) / summe) : 0;
      return `<div class="settingsStichwort${f(e.key) === 0 ? ' off' : ''}">
        <div><b>${escape(e.key)}</b> · ${escape(e.name)}<div class="small">${escape(e.beispiele.join(', '))}</div></div>
        <span class="small swAnteil" title="Anteil an neuen KI-Einsätzen">${f(e.key) === 0 ? '–' : `≈ ${anteil} %`}</span>
        <select class="swFaktor" data-key="${escape(e.key)}" aria-label="Häufigkeit ${escape(e.key)}">
          ${HAEUFIGKEIT.map(([wert, text]) => `<option value="${wert}" ${wert === f(e.key) ? 'selected' : ''}>${text}</option>`).join('')}
        </select></div>`;
    }).join('');
    const geaendert = liste.some(e => f(e.key) !== 1);
    return `<p class="small">Welche Einsätze die KI-Leitstelle in diesem Raum erzeugt und wie oft. Einsätze, die die Leitstelle selbst anlegt, sind davon nicht betroffen.</p>
      <div class="settingsStichworte">${rows}</div>
      <div class="row"><button type="button" id="swSave">Speichern</button>
        <button type="button" id="swReset" ${geaendert ? '' : 'disabled'}>Alle auf Normal</button>
        <button type="button" id="swDiscard">Verwerfen</button></div>`;
  }

  function bindStichworte() {
    modal().querySelectorAll('.swFaktor').forEach(select => select.addEventListener('change', () => {
      faktoren[select.dataset.key] = Number(select.value);
      draw();
    }));
    $('swSave')?.addEventListener('click', async () => {
      const entwurf = faktoren;
      faktoren = null;
      await save({kind: 'stichworte', faktoren: entwurf});
      if ($('settingsNotice').classList.contains('error')) { faktoren = entwurf; draw(); }
    });
    $('swReset')?.addEventListener('click', () => { faktoren = {}; draw(); });
    $('swDiscard')?.addEventListener('click', () => { faktoren = null; draw(); });
  }

  // ------------------------------------------------------------ Fahrzeuge
  // Eigene Fahrzeuge (ID „EIGEN-…“): anlegen mit Typ, Löschzug und Funkrufname; löschen, wenn frei auf der Wache.
  let FLOTTE = null;
  const flotte = () => {
    if (!FLOTTE) { try { FLOTTE = JSON.parse($('flotte-daten').textContent); } catch { FLOTTE = {einheiten: [], typen: []}; } }
    return FLOTTE;
  };
  const istEigen = v => String(v.id).startsWith('EIGEN-');

  function drawNeuesFahrzeug() {
    const f = flotte();
    const zuege = f.einheiten.filter(e => /^LZ\d$/.test(e.id));
    return `<details class="eigenFahrzeug"><summary>＋ Eigenes Fahrzeug in Dienst stellen</summary>
      <div class="eigenGrid">
        <label class="settingsLabel">Typ<select id="nfTyp">${(f.typen || []).map(t => `<option value="${escape(t.typ)}">${escape(t.typ)} (${t.sitze} Sitze)</option>`).join('')}</select></label>
        <label class="settingsLabel">Wache<select id="nfEinheit">${zuege.map(e => `<option value="${escape(e.id)}">${escape(e.id.replace('LZ', 'LZ '))} · ${escape(e.name)}</option>`).join('')}</select></label>
      </div>
      <label class="settingsLabel">Funkrufname<input id="nfCall" maxlength="55" placeholder="z. B. Florian Westbummeln 5 HLF 20-2"></label>
      <p class="small">RTW und NEF fahren für den Rettungsdienst und stehen immer an der Rettungswache Nordwest.</p>
      <div class="row"><button type="button" id="nfSave">In Dienst stellen</button></div></details>`;
  }

  function drawFahrzeuge() {
    const q = query.trim().toLowerCase();
    const list = (state?.vehicles || []).filter(v => !q || `${v.call} ${v.kind || ''}`.toLowerCase().includes(q));
    const rows = list.slice(0, 150).map(v => {
      const kfz = (v.seats || 0) > 0;
      return `<div class="settingsVehicle" data-vehicle="${escape(v.id)}">
        <input class="vCall" value="${escape(v.call)}" maxlength="55" aria-label="Funkrufname ${escape(v.call)}">
        ${kfz ? `<input class="vSeats" type="number" min="1" max="12" value="${v.seats}" aria-label="Sitzplätze">` : '<span class="small">Anhänger</span>'}
        <span class="vButtons">${istEigen(v) ? '<span class="badgeEigen">eigen</span>' : ''}<button type="button" class="vSave">Speichern</button>${istEigen(v) ? '<button type="button" class="vDelete danger">Löschen</button>' : ''}</span></div>`;
    }).join('');
    return `<p class="small">Funkrufname und Sitzplätze je Fahrzeug, nur für diesen Raum.</p>
      ${drawNeuesFahrzeug()}
      <input id="vehSettingsSearch" placeholder="Suchen, z. B. HLF oder Altstadt" value="${escape(query)}" aria-label="Fahrzeug suchen">
      <div class="settingsVehicles">${rows || '<p class="small">Kein Fahrzeug gefunden.</p>'}</div>
      ${list.length > 150 ? `<p class="small">${list.length - 150} weitere – bitte die Suche eingrenzen.</p>` : ''}`;
  }

  function bindFahrzeuge() {
    const search = $('vehSettingsSearch');
    search?.addEventListener('input', () => {
      query = search.value;
      const pos = search.selectionStart;
      draw();
      const again = $('vehSettingsSearch');
      again.focus();
      again.setSelectionRange(pos, pos);
    });
    modal().querySelectorAll('.settingsVehicle .vSave').forEach(button => button.addEventListener('click', () => {
      const row = button.closest('.settingsVehicle');
      save({kind: 'vehicle', vehicle: row.dataset.vehicle, call: row.querySelector('.vCall').value,
            seats: row.querySelector('.vSeats') ? Number(row.querySelector('.vSeats').value) : 0});
    }));
    modal().querySelectorAll('.settingsVehicle .vDelete').forEach(button => button.addEventListener('click', () => {
      const row = button.closest('.settingsVehicle');
      if (confirm(`Fahrzeug „${row.querySelector('.vCall').value}“ außer Dienst stellen (löschen)?`)) {
        save({kind: 'fahrzeug_loeschen', vehicle: row.dataset.vehicle});
      }
    }));
    $('nfSave')?.addEventListener('click', async () => {
      await save({kind: 'fahrzeug_neu', typ: $('nfTyp').value, einheit: $('nfEinheit').value, call: $('nfCall').value});
      if (!$('settingsNotice').classList.contains('error')) { query = ''; draw(); }
    });
  }

  // ------------------------------------------------------------ Funkkanäle
  let kanaele = null;
  function drawFunk() {
    kanaele = kanaele || [...(state?.channels || [])];
    return `<p class="small">Kanäle für den Sprechfunk in diesem Raum (1–8).</p>
      <div id="channelList">${kanaele.map((c, i) => `<div class="row"><input class="chName" data-i="${i}" value="${escape(c)}" maxlength="35" aria-label="Kanal ${i + 1}">
        <button type="button" class="chDel" data-i="${i}" ${kanaele.length <= 1 ? 'disabled' : ''} aria-label="Kanal entfernen">Entfernen</button></div>`).join('')}</div>
      <div class="row"><button type="button" id="chAdd" ${kanaele.length >= 8 ? 'disabled' : ''}>Kanal hinzufügen</button>
        <button type="button" id="chSave">Speichern</button><button type="button" id="chReset">Verwerfen</button></div>`;
  }

  function bindFunk() {
    modal().querySelectorAll('.chName').forEach(input => input.addEventListener('input', () => { kanaele[input.dataset.i] = input.value; }));
    modal().querySelectorAll('.chDel').forEach(b => b.addEventListener('click', () => { kanaele.splice(Number(b.dataset.i), 1); draw(); }));
    $('chAdd')?.addEventListener('click', () => { kanaele.push(`Kanal ${kanaele.length + 1}`); draw(); });
    $('chSave')?.addEventListener('click', async () => {
      await save({kind: 'channels', channels: kanaele.map(c => c.trim())});
      kanaele = null;
      draw();
    });
    $('chReset')?.addEventListener('click', () => { kanaele = null; draw(); });
  }

  // ------------------------------------------------------------ Wetter
  function drawWetter() {
    const mode = state?.weather_mode || 'auto', weather = state?.weather || 'Sonnig';
    return `<p class="small">Wetter beeinflusst Fahrzeit und Arbeitstempo. „Automatisch“ wechselt es alle zweieinhalb Minuten.</p>
      <label class="settingsCheck"><input type="radio" name="wMode" value="auto" ${mode === 'auto' ? 'checked' : ''}> Automatisch wechseln</label>
      <label class="settingsCheck"><input type="radio" name="wMode" value="manual" ${mode === 'manual' ? 'checked' : ''}> Fest einstellen</label>
      <label class="settingsLabel">Wetter<select id="wSelect">${WETTER.map(w => `<option ${w === weather ? 'selected' : ''}>${w}</option>`).join('')}</select></label>
      <p class="small">Aktuell: <b>${escape(weather)}</b> · Fahrzeit ca. ${state?.travel_time || 12} s · Arbeitstempo ${Math.round((state?.work_factor || 1) * 100)} %</p>
      <div class="row"><button type="button" id="wSave">Speichern</button></div>`;
  }

  function bindWetter() {
    $('wSave')?.addEventListener('click', () => save({
      kind: 'weather', mode: modal().querySelector('input[name="wMode"]:checked')?.value || 'auto', weather: $('wSelect').value}));
  }

  // ------------------------------------------------------------ Spieler & Rollen (nur Admins)
  // Rolle „Leitstelle“ an Spieler dieses Raums vergeben. Der Server (/konten, moderation.roles) prüft es erneut.
  const isAdmin = () => typeof siteRole !== 'undefined' && siteRole === 'admin';

  function drawSpieler() {
    return `<h3>Rolle „Leitstelle“</h3>
      <p class="small">Die Leitstelle besetzen dürfen nur Spieler mit dieser Rolle und Admins. Die Rolle gilt für das Konto, also in allen Räumen. Alle Konten findest du unter <button type="button" id="spielerAlle">⚙️ Verwaltung</button>.</p>
      <div id="spielerListe" class="onlinePlayers kontenList"><p class="small">Lade Spieler …</p></div>`;
  }

  function spielerZeile(a) {
    const rolle = a.dispatch ? '<span class="pill green">Leitstelle</span>' : '';
    const knopf = a.canDispatchRole
      ? `<button type="button" data-rolle="${a.dispatch ? '' : '1'}">${a.dispatch ? 'Leitstelle-Rolle entziehen' : 'Leitstelle-Rolle geben'}</button>`
      : `<span class="small">${a.role === 'Admin' ? 'Admin – darf die Leitstelle immer besetzen' : ''}</span>`;
    return `<div class="onlinePlayer" data-name="${escape(a.name)}"><b>${escape(a.name)}</b> <span class="pill">${escape(a.role)}</span>${rolle}<div class="kontenActions">${knopf}</div></div>`;
  }

  async function ladeSpieler() {
    const liste = $('spielerListe');
    const namen = [...new Set((state?.players || []).map(p => p.name).filter(Boolean))];
    if (!liste) return;
    if (!namen.length) { liste.innerHTML = '<p class="small">Keine Spieler im Raum.</p>'; return; }
    try {
      const response = await fetch('/konten?namen=' + encodeURIComponent(namen.join(',')), {cache: 'no-store'});
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || 'Serverfehler (' + response.status + ').');
      if (tab !== 'spieler' || !isOpen()) return;
      liste.innerHTML = data.accounts.map(spielerZeile).join('') || '<p class="small">Keine Konten gefunden.</p>';
    } catch (error) {
      liste.innerHTML = `<p class="small error">${escape(error.message)}</p>`;
    }
  }

  function bindSpieler() {
    $('spielerAlle')?.addEventListener('click', () => { close(); $('openAdmin')?.click(); });
    $('spielerListe')?.addEventListener('click', async e => {
      const button = e.target.closest('[data-rolle]');
      if (!button) return;
      const name = button.closest('[data-name]').dataset.name;
      const box = $('settingsNotice');
      button.disabled = true;
      try {
        const response = await fetch('/konten', {method: 'POST', cache: 'no-store',
          headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrfToken()},
          body: JSON.stringify({action: 'dispatch', name, on: button.dataset.rolle === '1'})});
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || 'Serverfehler (' + response.status + ').');
        box.textContent = '✓ ' + data.message;
        box.classList.remove('error');
      } catch (error) {
        box.textContent = error.message;
        box.classList.add('error');
      }
      ladeSpieler();
    });
    ladeSpieler();
  }

  // ------------------------------------------------------------ Zeichnen
  const PANES = {ki: [drawKi, bindKi], aao: [drawAao, bindAao], stichworte: [drawStichworte, bindStichworte], fahrzeuge: [drawFahrzeuge, bindFahrzeuge], funk: [drawFunk, bindFunk],
                 wetter: [drawWetter, bindWetter], spieler: [drawSpieler, bindSpieler]};

  function draw() {
    const spielerTab = modal().querySelector('.settingsTabs button[data-tab="spieler"]');
    spielerTab?.classList.toggle('hidden', !isAdmin());
    if (tab === 'spieler' && !isAdmin()) tab = 'ki';
    modal().querySelectorAll('.settingsTabs button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === tab)));
    const pane = $('settingsPane'), discord = $('discordAlarmBox');
    if (tab === 'discord') {
      pane.innerHTML = '';
      discord.classList.remove('inactiveTab');
      return;
    }
    discord.classList.add('inactiveTab');
    const [drawPane, bind] = PANES[tab];
    pane.innerHTML = drawPane();
    bind();
  }

  function init() {
    initVolume();
    $('openSettings')?.addEventListener('click', open);
    $('settingsClose')?.addEventListener('click', close);
    modal()?.addEventListener('click', e => { if (e.target === modal()) close(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && isOpen()) close(); });
    modal()?.querySelectorAll('.settingsTabs button').forEach(b => b.addEventListener('click', () => {
      tab = b.dataset.tab;
      $('settingsNotice').textContent = '';
      draw();
    }));
  }

  // Raumverwaltung verloren (z. B. übertragen) → Fenster zu.
  function sync(isOwner) {
    $('openSettings')?.classList.toggle('hidden', !isOwner);
    if (!isOwner && isOpen()) close();
  }

  init();
  return {open, close, sync, draw, isOpen};
})();
