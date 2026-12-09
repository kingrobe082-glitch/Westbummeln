'use strict';
// Tastenkürzel fürs Spiel und Tastenbilder fürs Stream Deck.
// Jede Taste klickt nur einen Knopf, den es im Spiel ohnehin gibt (gleiche Rechte, gleiche Sperren).
// Ein Stream Deck schickt sie mit der Aktion „Tastenkombination“ (Hotkey) an das Browserfenster.
// Beim Tippen in Eingabefeldern und mit Strg/Alt/Win sind die Kürzel aus.
const WBTasten = (() => {
  const $ = id => document.getElementById(id);
  const click = el => { if (el && !el.disabled && el.offsetParent !== null) { el.click(); return true; } return false; };

  // key: Taste (event.key, klein), label: großes Zeichen auf dem Tastenbild, caption: Beschreibung
  // (icon: abweichender Text fürs Tastenbild, z. B. mit Trennstrich), color: Farbe des Tastenbilds.
  const KEYS = [
    {group: 'Gruppenführer', key: '1', label: '1', caption: 'Frei über Funk', color: '#2f7d32', run: () => status(1)},
    {group: 'Gruppenführer', key: '2', label: '2', caption: 'Auf Wache', color: '#2f7d32', run: () => status(2)},
    {group: 'Gruppenführer', key: '3', label: '3', caption: 'Anfahrt', color: '#b26a00', run: () => status(3)},
    {group: 'Gruppenführer', key: '4', label: '4', caption: 'Einsatzstelle', color: '#b3261e', run: () => status(4)},
    {group: 'Gruppenführer', key: '5', label: '5', caption: 'Sprechwunsch', color: '#1565c0', run: () => status(5)},
    {group: 'Gruppenführer', key: '6', label: '6', caption: 'Nicht einsatzbereit', color: '#5f6368', run: () => status(6)},
    {group: 'Gruppenführer', key: 'q', label: 'Q', caption: 'Melder quittieren', color: '#c79a00', run: () => click($('fmeAcknowledge'))},
    {group: 'Leitstelle', key: 'j', label: 'J', caption: 'Sprechaufforderung', icon: 'Sprech- aufforderung', color: '#1565c0',
      run: () => click(document.querySelector('[data-speak]'))},
    {group: 'Leitstelle', key: 'n', label: 'N', caption: 'Neuer Einsatz', color: '#8c1512', run: newIncident},
    {group: 'Leitstelle', key: 'a', label: 'A', caption: 'Alarmieren', color: '#b3261e', run: () => click($('create'))},
    {group: 'Leitstelle', key: 'p', label: 'P', caption: 'Einsätze pausieren', color: '#5f6368', run: () => click($('pauseIncidents'))},
    {group: 'Alle', key: 'f', label: 'F', caption: 'Funk senden an/aus', color: '#6a1b9a', run: radio},
    {group: 'Alle', key: 'k', label: 'K', caption: 'Karte Vollbild', color: '#00695c', run: () => click($('mapFullscreen'))},
    {group: 'Alle', key: 'm', label: 'M', caption: 'Ton an/aus', color: '#37474f', run: () => click($('soundToggle'))},
    {group: 'Alle', key: 'h', label: 'H', caption: 'Tastenhilfe', color: '#37474f', run: () => open()},
  ];
  const BY_KEY = new Map(KEYS.map(k => [k.key, k]));

  function status(n) {
    return click(document.querySelector(`#statuses [data-status="${n}"]`));
  }

  function newIncident() {
    const select = $('stichwort');
    if (!select || select.offsetParent === null) return false;
    select.scrollIntoView({behavior: 'smooth', block: 'center'});
    select.focus();
    return true;
  }

  // Funk: Stream-Deck-Tasten schicken nur „gedrückt und losgelassen“, darum hier umschalten statt halten.
  let sending = false;
  function radio() {
    if (typeof voicePtt !== 'function' || typeof voiceStream === 'undefined' || !voiceStream) return false;
    sending = !sending;
    voicePtt(sending);
    return true;
  }

  function typing(target) {
    return target instanceof HTMLElement
      && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName));
  }

  document.addEventListener('keydown', event => {
    if (event.ctrlKey || event.altKey || event.metaKey || event.repeat || typing(event.target)) return;
    if (!document.getElementById('adminModal')?.classList.contains('hidden')) return;
    if (document.body.classList.contains('tutorialOpen')) return;
    if (typeof WBTelefon !== 'undefined' && WBTelefon.isOpen()) return;
    if (typeof WBMonitor !== 'undefined' && WBMonitor.isOpen()) return;
    if (typeof WBModule !== 'undefined' && WBModule.isOpen()) return;
    if (event.key === '?') { event.preventDefault(); open(); return; }
    const entry = BY_KEY.get(event.key.toLowerCase());
    if (!entry || isOpen() && entry.key !== 'h') return;
    if (entry.run() !== false) event.preventDefault();
  });

  // ------------------------------------------------------------------ Hilfe und Tastenbilder

  const SIZE = 144;  // Stream Deck MK.2/XL: 144 × 144 px (kleinere Geräte skalieren selbst)

  function draw(entry) {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = SIZE;
    const g = canvas.getContext('2d');
    g.fillStyle = '#11161d';
    g.fillRect(0, 0, SIZE, SIZE);
    g.fillStyle = entry.color;
    g.fillRect(0, 0, SIZE, 14);
    g.fillRect(0, SIZE - 46, SIZE, 46);
    g.fillStyle = '#fff';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.font = 'bold 64px system-ui, Arial, sans-serif';
    g.fillText(entry.label, SIZE / 2, 58);
    const words = (entry.icon || entry.caption).split(' ');
    const lines = [];
    for (const word of words) {
      const last = lines[lines.length - 1];
      g.font = 'bold 17px system-ui, Arial, sans-serif';
      if (last && g.measureText(last + ' ' + word).width < SIZE - 12) lines[lines.length - 1] = last + ' ' + word;
      else lines.push(word);
    }
    const shown = lines.slice(0, 2);
    shown.forEach((line, i) => g.fillText(line, SIZE / 2, SIZE - 23 + (i - (shown.length - 1) / 2) * 19));
    return canvas;
  }

  function fileName(entry) {
    return `westbummeln-${entry.label.toLowerCase()}-${entry.caption.toLowerCase()
      .replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss').replace(/[^a-z0-9]+/g, '-')
      .replace(/^-|-$/g, '')}.png`;
  }

  function download(entry) {
    const link = document.createElement('a');
    link.download = fileName(entry);
    link.href = draw(entry).toDataURL('image/png');
    link.click();
  }

  let built = false;
  function build() {
    if (built) return;
    built = true;
    const table = $('keysTable');
    const groups = [...new Set(KEYS.map(k => k.group))];
    table.innerHTML = groups.map(group => `<h3>${group}</h3><div class="keysList">`
      + KEYS.filter(k => k.group === group).map(k => `<div><kbd>${k.label}</kbd> ${k.caption}</div>`).join('')
      + '</div>').join('');
    const icons = $('keysIcons');
    for (const entry of KEYS) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'keyIcon';
      button.title = `${fileName(entry)} herunterladen`;
      button.setAttribute('aria-label', `Tastenbild ${entry.label} ${entry.caption} herunterladen`);
      button.append(draw(entry));
      button.onclick = () => download(entry);
      icons.append(button);
    }
  }

  const isOpen = () => !$('keysModal').classList.contains('hidden');
  function open() {
    build();
    $('keysModal').classList.remove('hidden');
    document.body.classList.add('settingsOpen');
    $('keysClose').focus();
  }
  function close() {
    $('keysModal').classList.add('hidden');
    document.body.classList.remove('settingsOpen');
    $('keysHelp').focus();
  }

  $('keysHelp').onclick = open;
  $('keysClose').onclick = close;
  $('keysModal').addEventListener('click', event => { if (event.target === $('keysModal')) close(); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape' && isOpen()) close(); });
  $('keysDownloadAll').onclick = async () => {
    for (const entry of KEYS) {
      download(entry);
      await new Promise(resolve => setTimeout(resolve, 250));
    }
  };

  return {KEYS, open, close};
})();
