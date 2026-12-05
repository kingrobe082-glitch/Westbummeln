'use strict';
// Raumeinstellungen für die Raumverwaltung: AAO, Stichworte, Fahrzeuge, Funkkanäle, Wetter, Discord.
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
  let tab = 'aao', aaoKey = '', query = '';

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

  // ------------------------------------------------------------ AAO
  function drawAao() {
    const eigen = state?.aao_eigen || {};
    const groups = {};
    const AAO = aaoListe();
    aaoKey = aaoKey || AAO[0]?.key || '';
    for (const s of AAO) (groups[s.gruppe] ||= []).push(s);
    const options = Object.entries(groups).map(([gruppe, list]) => `<optgroup label="${escape(gruppe)}">` +
      list.map(s => `<option value="${escape(s.key)}" ${s.key === aaoKey ? 'selected' : ''}>${eigen[s.key] ? '✏️ ' : ''}${escape(s.key)} · ${escape(s.name)}</option>`).join('') +
      '</optgroup>').join('');
    const s = AAO.find(x => x.key === aaoKey) || AAO[0];
    if (!s) return '<p class="small">Keine AAO geladen.</p>';
    const changed = Object.keys(eigen);
    return `<p class="small">Welche Fahrzeuge die Leitstelle und die KI-Leitstelle je Stichwort alarmieren – nur für diesen Raum.</p>
      <label class="settingsLabel">Stichwort<select id="aaoSelect">${options}</select></label>
      <p class="small">${escape(s.beschreibung || '')}${s.basis ? ` · baut auf <b>${escape(s.basis)}</b> auf (dessen Fahrzeuge kommen dazu)` : ''}</p>
      <label class="settingsLabel">Alarmierung${eigen[s.key] ? ' <span class="badgeEigen">angepasst</span>' : ''}
        <textarea id="aaoText" rows="4" spellcheck="false">${escape(eigen[s.key] || s.alarm)}</textarea></label>
      <p class="small settingsHelp">Form: <code>Einheit: Anzahl Typ, Anzahl Typ; Einheit: …</code> · Einheiten: <code>zuständig</code>, <code>LZ1</code>–<code>LZ6</code>, <code>alle LZ</code>, <code>LZ1 oder LZ6</code> (nächstes) · Typgruppe <code>1 HLF/LF</code>, <code>1 DLK</code> · Sonderfall <code>(LZ6: TLF 16/25)</code> · nur bei Bedarf <code>[Grund]</code></p>
      <p class="small">Standard: <code>${escape(s.alarm)}</code></p>
      <div class="row"><button type="button" id="aaoSave">Speichern</button><button type="button" id="aaoReset" ${eigen[s.key] ? '' : 'disabled'}>Auf Standard zurücksetzen</button></div>
      ${changed.length ? `<p class="small">Angepasst: ${changed.map(k => `<b>${escape(k)}</b>`).join(', ')}</p>` : ''}`;
  }

  function bindAao() {
    $('aaoSelect')?.addEventListener('change', e => { aaoKey = e.target.value; draw(); });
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
  function drawFahrzeuge() {
    const q = query.trim().toLowerCase();
    const list = (state?.vehicles || []).filter(v => !q || `${v.call} ${v.kind || ''}`.toLowerCase().includes(q));
    const rows = list.slice(0, 150).map(v => {
      const kfz = (v.seats || 0) > 0;
      return `<div class="settingsVehicle" data-vehicle="${escape(v.id)}">
        <input class="vCall" value="${escape(v.call)}" maxlength="55" aria-label="Funkrufname ${escape(v.call)}">
        ${kfz ? `<input class="vSeats" type="number" min="1" max="12" value="${v.seats}" aria-label="Sitzplätze">` : '<span class="small">Anhänger</span>'}
        <button type="button" class="vSave">Speichern</button></div>`;
    }).join('');
    return `<p class="small">Funkrufname und Sitzplätze je Fahrzeug, nur für diesen Raum.</p>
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

  // ------------------------------------------------------------ Zeichnen
  const PANES = {aao: [drawAao, bindAao], stichworte: [drawStichworte, bindStichworte], fahrzeuge: [drawFahrzeuge, bindFahrzeuge], funk: [drawFunk, bindFunk],
                 wetter: [drawWetter, bindWetter]};

  function draw() {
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
  return {open, close, sync, draw};
})();
