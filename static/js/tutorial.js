'use strict';
// Geführtes Tutorial: hebt Schritt für Schritt die echten Bedienelemente hervor und erklärt sie.
// Start über „🎓 Tutorial“ in der Kopfzeile; beim ersten Betreten eines Raums einmal angeboten (localStorage).
// Schritte, deren Element gerade nicht sichtbar ist (andere Rolle, noch nicht im Raum), werden übersprungen.
const WBTutorial = (() => {
  const $ = id => document.getElementById(id);
  const SEEN_KEY = 'wbTutorialGesehen';

  // Auf der Startseite (noch kein Raum)
  const START = [
    {sel: '#login h2', title: 'Willkommen bei Westbummeln',
      text: 'Westbummeln ist ein Feuerwehr-Planspiel für mehrere Spieler: Eine <b>Leitstelle</b> nimmt Notrufe an und alarmiert nach der AAO, <b>Gruppenführer</b> fahren mit ihren Fahrzeugen zum Einsatz. Dieses Tutorial zeigt dir die wichtigsten Stellen.'},
    {sel: '#accountControls', title: 'Anmelden',
      text: 'Zum Spielen brauchst du ein Konto: anmelden, ein neues Konto anlegen oder mit Discord/Google anmelden.'},
    {sel: '#roomListBox', title: 'Deine Räume',
      text: 'Hier stehen Räume, in denen du schon warst. Mit „Zurück in den Raum“ geht es direkt weiter.'},
    {sel: '#createRoom', title: 'Eigenen Raum anlegen',
      text: 'Ein eigener Raum gehört dir: Du bist die Raumverwaltung und kannst AAO, Stichworte, Fahrzeuge und mehr einstellen. Den Raumcode gibst du an Mitspieler weiter.'},
    {sel: '#room', title: 'Raum beitreten',
      text: 'Hast du einen Raumcode bekommen? Hier eingeben und „Beitreten“ drücken.'},
    {sel: '#publicRoomRow', title: 'Öffentlicher Raum',
      text: 'Der öffentliche Raum ist immer offen – ideal, um einfach mitzuspielen.'},
    {sel: '#keysHelp', title: 'Tastenkürzel',
      text: 'Fast alles geht auch per Taste (z. B. Status 1–6) – auf Wunsch sogar mit einem Stream Deck. Im Raum startest du das Tutorial noch einmal: dann zeigt es dir das Spiel selbst.'},
  ];

  // Im Spielraum
  const RAUM = [
    {sel: '#rolesPanel', title: 'Raum und Rolle',
      text: 'Oben siehst du den Raumcode (zum Weitergeben) und wer den Raum verwaltet. Hier wählst du deine Rolle.'},
    {sel: '#takeLs', title: 'Leitstelle',
      text: 'Die <b>Leitstelle</b> gibt es einmal je Raum. Sie legt Einsätze an, alarmiert Fahrzeuge und führt den Funk. Besetzen dürfen sie Spieler mit der Rolle „Leitstelle“ und Admins. Ist sie frei, übernimmt eine KI-Leitstelle.'},
    {sel: '#goGf', title: 'Gruppenführer',
      text: 'Als <b>Gruppenführer (GF)</b> übernimmst du ein Fahrzeug aus der Fahrzeugliste, fährst zu Einsätzen und meldest deinen Status.'},
    {sel: '#openSettings', title: 'Raumeinstellungen',
      text: 'Als Raumverwaltung stellst du hier KI, AAO, eigene Stichworte, Fahrzeuge, Funkkanäle, Wetter und Discord ein.'},
    {sel: '#dashboard', title: 'Lage',
      text: 'Die Lage auf einen Blick: offene Einsätze, freie Fahrzeuge, Fahrzeuge auf Anfahrt und am Einsatzort.'},
    {sel: '#mapPanel', title: 'Einsatzkarte',
      text: 'Die Karte zeigt Einsätze und Fahrzeuge live. Zoomen mit Mausrad oder zwei Fingern, ein Klick auf ein Fahrzeug zeigt Details.'},
    {sel: '#aaoForm', title: 'Neuer Einsatz nach AAO', rolle: 'Leitstelle',
      text: 'Nur für die Leitstelle: <b>Stichwort</b> wählen (z. B. B 2 · Mittelbrand), <b>Einsatzort</b> und Meldebild eintragen. Der Vorschlag zeigt die Fahrzeuge laut AAO – mit einem Klick alarmieren.'},
    {sel: '#incidents', title: 'Einsätze',
      text: 'Alle laufenden Einsätze mit Fortschritt und alarmierten Fahrzeugen. Die Leitstelle kann hier nachalarmieren und das Stichwort hoch- oder herabstufen.'},
    {sel: '#vehiclesPanel', title: 'Fahrzeuge', rolle: 'Leitstelle oder Gruppenführer',
      text: 'Alle Fahrzeuge der Löschzüge mit Status. Als GF übernimmst du hier dein Fahrzeug, die Leitstelle sieht, wer frei ist.'},
    {sel: '#controlPanel', title: 'Mein Fahrzeug', rolle: 'Gruppenführer',
      text: 'Als GF meldest du hier deinen Status: <b>3</b> = Einsatz übernommen (losfahren), <b>4</b> = am Einsatzort, <b>1</b> = frei über Funk, <b>2</b> = auf der Wache, <b>5</b> = Sprechwunsch, <b>6</b> = nicht einsatzbereit.'},
    {sel: '#sectionsPanel', title: 'Einsatzabschnitte',
      text: 'Bei großen Lagen teilt die Einsatzleitung die Fahrzeuge in Abschnitte auf.'},
    {sel: '#radioPanel', title: 'Funkverkehr',
      text: 'Alle Meldungen und Funksprüche. Hier kannst du selbst einen Funkspruch schreiben.'},
    {sel: '#voicePanel', title: 'Sprachfunk',
      text: 'Freiwillig: echter Sprechfunk über das Mikrofon, mit Kanälen und Sprechtaste.'},
    {sel: '#keysHelp', title: 'Fertig!',
      text: 'Das war die Runde. Tastenkürzel findest du unter „⌨ Tasten“, das Tutorial jederzeit wieder unter „🎓 Tutorial“. Viel Spaß im Einsatz!'},
  ];

  let steps = [], index = 0, box = null, spot = null;

  const inRoom = () => typeof state !== 'undefined' && state && !$('rolesPanel')?.classList.contains('hidden');

  function visible(el) {
    if (!el || el.closest('.hidden')) return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function build() {
    spot = document.createElement('div');
    spot.className = 'tutorialSpot';
    box = document.createElement('div');
    box.className = 'tutorialBox';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-labelledby', 'tutorialTitle');
    document.body.append(spot, box);
    box.addEventListener('click', e => {
      const action = e.target.closest('[data-tut]')?.dataset.tut;
      if (action === 'next') go(1);
      else if (action === 'back') go(-1);
      else if (action === 'close') close();
    });
  }

  function place() {
    const step = steps[index];
    const el = step && document.querySelector(step.sel);
    if (!el) return;
    const w = Math.min(380, innerWidth - 24);
    if (!visible(el)) {
      // Teil einer anderen Rolle: Erklärung in der Bildmitte; der Lichtkegel schrumpft auf null (nur abdunkeln)
      spot.classList.add('leer');
      Object.assign(spot.style, {top: '50%', left: '50%', width: '0px', height: '0px'});
      Object.assign(box.style, {top: `${Math.max(12, (innerHeight - box.offsetHeight) / 2)}px`,
        left: `${(innerWidth - w) / 2}px`, width: `${w}px`});
      return;
    }
    spot.classList.remove('leer');
    const r = el.getBoundingClientRect();
    const pad = 6;
    Object.assign(spot.style, {top: `${r.top - pad}px`, left: `${r.left - pad}px`,
      width: `${r.width + 2 * pad}px`, height: `${Math.min(r.height, innerHeight - 20) + 2 * pad}px`});
    // Erklärfeld unter dem Element, sonst darüber, sonst unten im Bild
    const h = box.offsetHeight;
    let top = r.bottom + 14;
    if (top + h > innerHeight - 8) top = r.top - h - 14;
    if (top < 8) top = innerHeight - h - 12;
    const left = Math.max(12, Math.min(r.left, innerWidth - w - 12));
    Object.assign(box.style, {top: `${top}px`, left: `${left}px`, width: `${w}px`});
  }

  function show() {
    const step = steps[index];
    const el = document.querySelector(step.sel);
    if (visible(el)) el.scrollIntoView({block: 'center', behavior: 'instant'});
    const andereRolle = !visible(el) && step.rolle
      ? `<p class="small tutorialRolle">Das siehst du als ${step.rolle}.</p>` : '';
    const last = index === steps.length - 1;
    box.innerHTML = `<div class="tutorialHead"><span class="small">${index + 1} / ${steps.length}</span>
        <button type="button" data-tut="close" aria-label="Tutorial beenden">×</button></div>
      <h3 id="tutorialTitle">${step.title}</h3><p>${step.text}</p>${andereRolle}
      <div class="row"><button type="button" data-tut="back" ${index ? '' : 'disabled'}>Zurück</button>
        <button type="button" data-tut="next" class="primary">${last ? 'Fertig' : 'Weiter'}</button></div>`;
    place();
    box.querySelector('[data-tut="next"]').focus();
  }

  function go(delta) {
    const next = index + delta;
    if (next >= steps.length) return close();
    if (next < 0) return;
    index = next;
    show();
  }

  function start() {
    // Schritte, deren Element gerade zu sehen ist; Rollen-Schritte (rolle) auch sonst, dann in der Bildmitte
    steps = (inRoom() ? RAUM : START).filter(s => document.querySelector(s.sel)
      && (visible(document.querySelector(s.sel)) || s.rolle));
    if (!steps.length) return;
    closeOffer();
    if (!box) build();
    index = 0;
    document.body.classList.add('tutorialOpen');
    spot.hidden = box.hidden = false;
    show();
    if (inRoom()) markSeen();
  }

  function close() {
    if (!box || box.hidden) return;
    spot.hidden = box.hidden = true;
    document.body.classList.remove('tutorialOpen');
    $('tutorialStart')?.focus();
  }

  const isOpen = () => Boolean(box && !box.hidden);

  function markSeen() {
    try { localStorage.setItem(SEEN_KEY, '1'); } catch { /* Speicher gesperrt */ }
  }
  function seen() {
    try { return localStorage.getItem(SEEN_KEY) === '1'; } catch { return true; }
  }

  // Beim ersten Betreten eines Raums: kleines Angebot statt sofort loszulegen.
  let offered = false;
  function maybeOffer() {
    if (offered || seen() || !inRoom()) return;
    offered = true;
    const offer = document.createElement('div');
    offer.id = 'tutorialOffer';
    offer.className = 'tutorialOffer';
    offer.setAttribute('role', 'dialog');
    offer.setAttribute('aria-label', 'Tutorial anbieten');
    offer.innerHTML = '<b>Neu hier?</b> <span>Eine kurze Tour zeigt dir Rollen, Karte, Alarmierung und Status.</span>'
      + '<div class="row"><button type="button" class="primary" data-offer="go">🎓 Tour starten</button>'
      + '<button type="button" data-offer="no">Nein, danke</button></div>';
    offer.addEventListener('click', e => {
      const what = e.target.closest('[data-offer]')?.dataset.offer;
      if (what === 'go') start();
      else if (what === 'no') { markSeen(); closeOffer(); }
    });
    document.body.append(offer);
  }
  function closeOffer() { $('tutorialOffer')?.remove(); }

  $('tutorialStart')?.addEventListener('click', start);
  document.addEventListener('keydown', e => {
    if (!isOpen()) return;
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowRight') { e.preventDefault(); go(1); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); go(-1); }
  });
  addEventListener('resize', () => { if (isOpen()) place(); });
  addEventListener('scroll', () => { if (isOpen()) place(); }, true);

  return {start, close, isOpen, maybeOffer};
})();
